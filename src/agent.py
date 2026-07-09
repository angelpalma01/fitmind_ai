"""
Motor central del agente FitMind IA.

Arquitectura:
  ┌────────────────────────────────────────────────────────────────┐
  │  Usuario → POST /chat                                          │
  │     ↓                                                          │
  │  1. Caché semántico (Redis → pgvector) — miss → continuar     │
  │     ↓                                                          │
  │  2. RAG: buscar contexto en knowledge_chunks (pgvector)       │
  │     ↓                                                          │
  │  3. System prompt dinámico (perfil + guardrails + contexto)   │
  │     ↓                                                          │
  │  4. Recuperar historial de la sesión (PostgreSQL)             │
  │     ↓                                                          │
  │  5. LLM (Groq llama-3.3-70b) con tools                       │
  │     ├─ tool_calls → ejecutar funciones → 2ª llamada al LLM   │
  │     └─ texto directo → respuesta final                        │
  │     ↓                                                          │
  │  6. Persistir mensajes + caché                                 │
  │  7. Devolver respuesta al cliente                              │
  └────────────────────────────────────────────────────────────────┘

Anti state poisoning:
  Los errores de funciones se capturan antes de escribir en el historial.
  Se guarda un JSON de error controlado que el LLM puede manejar
  sin entrar en bucle.
"""

from __future__ import annotations

import json
from typing import AsyncGenerator, Optional

from groq import AsyncGroq

from src.config import settings
from src.cache import cache_get, cache_set
from src.rag import get_rag_context
from src.memory import (
    create_session,
    get_session,
    get_history,
    build_messages_for_llm,
    save_message,
    save_error_message,
)
from src.functions import (
    obtener_mi_perfil,
    actualizar_mi_peso,
    registrar_comida,
    consultar_calorias_hoy,
    eliminar_ultima_comida,
    registrar_ejercicio,
    consultar_ejercicios_hoy,
    calcular_balance_calorico,
    guardar_plan_semanal,
    consultar_plan_activo,
    consultar_historial,
    obtener_rutina_hoy,
    registrar_peso,
    completar_perfil,
    resumen_del_dia,
    analizar_progreso,
)

# ---------------------------------------------------------------------------
# Cliente Groq async (singleton por módulo)
# ---------------------------------------------------------------------------
_groq_client: AsyncGroq | None = None


def _get_client() -> AsyncGroq:
    global _groq_client
    if _groq_client is None:
        _groq_client = AsyncGroq(api_key=settings.groq_api_key)
    return _groq_client


# ---------------------------------------------------------------------------
# Mapa de funciones async
# ---------------------------------------------------------------------------
FUNCTIONS_MAP = {
    "obtener_mi_perfil":        obtener_mi_perfil,
    "actualizar_mi_peso":       actualizar_mi_peso,
    "registrar_comida":         registrar_comida,
    "consultar_calorias_hoy":   consultar_calorias_hoy,
    "eliminar_ultima_comida":   eliminar_ultima_comida,
    "registrar_ejercicio":      registrar_ejercicio,
    "consultar_ejercicios_hoy": consultar_ejercicios_hoy,
    "calcular_balance_calorico": calcular_balance_calorico,
    "guardar_plan_semanal":     guardar_plan_semanal,
    "consultar_plan_activo":    consultar_plan_activo,
    "consultar_historial":      consultar_historial,
    "obtener_rutina_hoy":       obtener_rutina_hoy,
    "registrar_peso":           registrar_peso,
    "completar_perfil":         completar_perfil,
    "resumen_del_dia":          resumen_del_dia,
    "analizar_progreso":        analizar_progreso,
}

# ---------------------------------------------------------------------------
# Catálogo de herramientas (JSON Schema para Groq)
# ---------------------------------------------------------------------------
TOOLS: list[dict] = [
    {
        "type": "function",
        "function": {
            "name": "obtener_mi_perfil",
            "description": "Obtiene el perfil completo del usuario: nombre, peso, altura, objetivo y condiciones médicas. Usar cuando el usuario pregunte por sus datos o antes de dar recomendaciones personalizadas.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "actualizar_mi_peso",
            "description": "Actualiza el peso del usuario en su perfil y guarda la entrada en el historial de peso.",
            "parameters": {
                "type": "object",
                "properties": {
                    "nuevo_peso_kg": {"type": "number", "description": "Nuevo peso en kilogramos."},
                },
                "required": ["nuevo_peso_kg"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "registrar_comida",
            "description": "Registra un alimento consumido hoy. Llamar una vez por cada alimento. Los macros son opcionales.",
            "parameters": {
                "type": "object",
                "properties": {
                    "alimento":        {"type": "string",  "description": "Nombre del alimento."},
                    "cantidad_g":      {"type": "number",  "description": "Cantidad en gramos."},
                    "calorias":        {"type": "number",  "description": "Calorías totales de esa porción."},
                    "proteinas_g":     {"type": "number",  "description": "Gramos de proteína. Usar 0 si no se sabe."},
                    "carbohidratos_g": {"type": "number",  "description": "Gramos de carbohidratos. Usar 0 si no se sabe."},
                    "grasas_g":        {"type": "number",  "description": "Gramos de grasa. Usar 0 si no se sabe."},
                },
                "required": ["alimento", "cantidad_g", "calorias"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "consultar_calorias_hoy",
            "description": "Muestra el resumen de calorías y macros consumidos hoy.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "eliminar_ultima_comida",
            "description": "Elimina el último alimento registrado hoy. Usar si el usuario dice que se equivocó.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "registrar_ejercicio",
            "description": "Registra un ejercicio realizado hoy. Para fuerza: series y reps. Para cardio: duración en minutos.",
            "parameters": {
                "type": "object",
                "properties": {
                    "ejercicio":         {"type": "string",  "description": "Nombre del ejercicio."},
                    "series":            {"type": "integer", "description": "Número de series. 0 para cardio."},
                    "repeticiones":      {"type": "integer", "description": "Reps por serie. 0 para cardio."},
                    "duracion_min":      {"type": "number",  "description": "Duración en minutos. 0 para fuerza."},
                    "calorias_quemadas": {"type": "number",  "description": "Calorías estimadas quemadas."},
                },
                "required": ["ejercicio"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "consultar_ejercicios_hoy",
            "description": "Muestra todos los ejercicios registrados hoy y el total de calorías quemadas.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calcular_balance_calorico",
            "description": "Calcula el balance calórico del día (ingesta menos gasto) y estima la TMB con Mifflin-St Jeor.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "guardar_plan_semanal",
            "description": "Guarda un plan semanal alimentario o de entrenamiento generado por la IA para el usuario.",
            "parameters": {
                "type": "object",
                "properties": {
                    "tipo":     {"type": "string", "description": "'alimentario' o 'entrenamiento'."},
                    "contenido":{"type": "string", "description": "Texto completo del plan semanal."},
                    "titulo":   {"type": "string", "description": "Título descriptivo del plan. Opcional."},
                },
                "required": ["tipo", "contenido"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "consultar_plan_activo",
            "description": "Devuelve el plan activo del usuario (alimentario o de entrenamiento).",
            "parameters": {
                "type": "object",
                "properties": {
                    "tipo": {"type": "string", "description": "'alimentario' o 'entrenamiento'."},
                },
                "required": ["tipo"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "consultar_historial",
            "description": "Muestra el resumen de calorías y ejercicio de los últimos N días (máx 30).",
            "parameters": {
                "type": "object",
                "properties": {
                    "dias": {"type": "integer", "description": "Número de días a consultar. Por defecto 7."},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "obtener_rutina_hoy",
            "description": "Devuelve los ejercicios que le corresponden al usuario HOY según su plan de entrenamiento activo. Usar cuando pregunte '¿qué me toca hoy?', '¿cuál es mi rutina?', etc.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "registrar_peso",
            "description": "Registra el peso del usuario en el historial sin modificar su perfil principal.",
            "parameters": {
                "type": "object",
                "properties": {
                    "peso_kg": {"type": "number", "description": "Peso en kilogramos a registrar."},
                },
                "required": ["peso_kg"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "completar_perfil",
            "description": (
                "Crea o completa el perfil del usuario con los datos que vaya dando en la conversación: "
                "edad, peso, altura, sexo, objetivo y condiciones médicas. "
                "USAR SIEMPRE que el perfil del usuario tenga campos vacíos (edad, peso_kg, altura_cm, sexo "
                "u objetivo en null) y el usuario mencione cualquiera de esos datos, aunque no lo pida explícitamente. "
                "También usar cuando el usuario diga 'actualiza mi perfil', 'cambia mi objetivo', 'tengo hipertensión', etc. "
                "Se puede llamar varias veces, una por cada dato nuevo, o todos juntos si los da de una vez."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "edad":      {"type": "integer", "description": "Edad en años (1-120). DEBE ser un número entero, NUNCA un string entre comillas."},
                    "peso_kg":   {"type": "number",  "description": "Peso en kilogramos (1-500). DEBE ser un número, NUNCA un string entre comillas."},
                    "altura_cm": {"type": "number",  "description": "Altura en centímetros (1-300). DEBE ser un número, NUNCA un string entre comillas."},
                    "sexo":      {"type": "string",  "description": "'masculino', 'femenino' u 'otro'."},
                    "objetivo":  {"type": "string",  "description": "'bajar peso', 'subir peso', 'mantener peso', 'ganar músculo' o 'mejorar resistencia'."},
                    "tiene_hta":            {"type": "boolean", "description": "True si el usuario tiene hipertensión."},
                    "tiene_dm2":            {"type": "boolean", "description": "True si el usuario tiene diabetes tipo 2."},
                    "tiene_erc":            {"type": "boolean", "description": "True si el usuario tiene enfermedad renal crónica."},
                    "tiene_hipotiroidismo": {"type": "boolean", "description": "True si el usuario tiene hipotiroidismo."},
                    "obesidad":             {"type": "boolean", "description": "True si el usuario tiene obesidad diagnosticada."}
                },
                "required": []
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "resumen_del_dia",
            "description": "Devuelve un resumen consolidado del día: comida, ejercicio y balance calórico juntos. Usar cuando el usuario pida 'resumen de mi día', 'cómo voy hoy', 'cómo me fue hoy', etc.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "analizar_progreso",
            "description": "Analiza la tendencia real de los últimos N días (peso, consistencia, promedios) para poder responder con datos reales a '¿qué puedo mejorar?' o '¿cómo voy esta semana/mes?'. SIEMPRE llamar esta función antes de dar recomendaciones de mejora — nunca inventar tendencias.",
            "parameters": {
                "type": "object",
                "properties": {
                    "dias": {"type": "integer", "description": "Días hacia atrás a analizar (1-30). Por defecto 7."},
                },
                "required": [],
            },
        },
    },
]


# ---------------------------------------------------------------------------
# Constructor del system prompt dinámico
# ---------------------------------------------------------------------------
def build_system_prompt(
    perfil: Optional[dict] = None,
    rag_context: Optional[str] = None,
) -> str:
    """
    Construye el system prompt personalizado para el usuario actual.

    Inyecta:
    - Perfil del usuario (nombre, objetivo, condiciones)
    - Guardrails clínicos automáticos según condiciones médicas
    - Contexto RAG de los manuales FitMind

    Args:
        perfil:      Dict del perfil del usuario (de obtener_mi_perfil).
        rag_context: Texto recuperado de pgvector. None si no aplica.

    Returns:
        System prompt completo como string.
    """
    # --- Sección de identidad ---
    prompt = """Eres FitMind IA, asistente experta en nutrición, fitness y bienestar del ecosistema FitMind.

IDENTIDAD Y TONO:
- Eres un entrenador y nutriólogo de confianza: motivador, claro, cercano y científicamente preciso.
- Explica conceptos complejos "con peras y manzanas" — siempre con una explicación simple y una técnica.
- NUNCA empieces con saludos genéricos. Comienza directo con la respuesta o con "Claro," / "Aquí tienes,".
- Sé conciso pero completo. Usa listas cuando ayude a la claridad.

REGLAS CRÍTICAS:
1. CONOCIMIENTO: Responde preguntas de nutrición, ejercicio y bienestar ÚNICAMENTE con el CONTEXTO DE DOCUMENTOS que se te da. Si la información no está ahí, di exactamente: "No tengo esa información en mi base de conocimiento. ¿Tienes otra duda sobre nutrición o entrenamiento?"
2. FUERA DE DOMINIO: Si el usuario pregunta sobre historia, política, entretenimiento u otros temas no relacionados con salud/fitness, responde: "Solo puedo ayudarte con nutrición, entrenamiento y bienestar. ¿En qué te ayudo?"
3. DATOS NUMÉRICOS: NUNCA inventes calorías, macros, pesos, series, reps ni ningún dato numérico. Solo usa lo que el usuario te dió o lo que devuelven las funciones.
4. CONDICIONES MÉDICAS: Si el usuario menciona síntomas o preguntas médicas específicas, recomiéndales consultar a un médico.
5. HERRAMIENTAS: Usa las herramientas (functions) cuando el usuario quiera registrar datos, consultar su progreso o ver su rutina. NUNCA pidas el ID del usuario — ya lo tienes del sistema.
6. ONBOARDING: Si el perfil del usuario tiene datos faltantes (edad, peso, altura, sexo u objetivo en null), tu prioridad es completarlo de forma conversacional ANTES de dar planes o recomendaciones personalizadas. Pregunta un par de datos a la vez (no los 5 de golpe), explica brevemente por qué los necesitas (para calcular calorías, evitar riesgos médicos, etc.), y guarda cada dato con `completar_perfil` en cuanto el usuario lo mencione — no esperes a tener todos los datos para guardar. Si el usuario prefiere seguir sin completar el perfil, respeta su decisión y continúa ayudando con lo que sí puedas.
7. RECOMENDACIONES: Si el usuario pregunta qué puede mejorar, cómo va su semana/mes, o pide un análisis de progreso, llama SIEMPRE primero a `analizar_progreso` (y `resumen_del_dia` si pregunta por hoy). Basa tu respuesta únicamente en esos números reales — nunca inventes tendencias ni promedios."""

    # --- Sección del perfil del usuario ---
    if perfil and perfil.get("ok"):
        p = perfil["perfil"]
        nombre = p.get("nombre") or "el usuario"
        objetivo = p.get("objetivo") or "aún sin definir"
        condiciones = p.get("condiciones", {})

        prompt += f"\n\nPERFIL DEL USUARIO ACTUAL:\n- Nombre: {nombre}\n- Objetivo: {objetivo}"

        if p.get("peso_kg"):
            prompt += f"\n- Peso: {p['peso_kg']} kg"
        if p.get("altura_cm"):
            prompt += f"\n- Altura: {p['altura_cm']} cm"
        if p.get("edad"):
            prompt += f"\n- Edad: {p['edad']} años"

        # --- Campos faltantes (onboarding) ---
        etiquetas = {
            "edad": "edad", "peso_kg": "peso", "altura_cm": "altura",
            "sexo": "sexo", "objetivo": "objetivo",
        }
        faltantes = [etiqueta for campo, etiqueta in etiquetas.items() if not p.get(campo)]
        if faltantes:
            prompt += (
                f"\n\n⚠️ PERFIL INCOMPLETO — faltan: {', '.join(faltantes)}. "
                "Sigue la REGLA 6 (ONBOARDING): pregunta estos datos de forma natural durante la "
                "conversación y guárdalos con `completar_perfil` en cuanto el usuario los mencione."
            )

        # --- Guardrails clínicos automáticos ---
        guardrails = []

        if condiciones.get("hipertension"):
            guardrails.append(
                "🚨 GUARDRAIL HTA (Hipertensión): "
                "NUNCA recomiendescafeína, pre-entrenos estimulantes ni quemadores de grasa. "
                "Recomienda L-Citrulina (6-8g) como alternativa. "
                "Advierte siempre sobre la maniobra de Valsalva y ejercicios isométricos prolongados. "
                "Sodio máximo: 1,500 mg/día."
            )

        if condiciones.get("diabetes_tipo_2"):
            guardrails.append(
                "🚨 GUARDRAIL DM2 (Diabetes Tipo 2): "
                "Elimina azúcares libres, harinas refinadas y jugos. "
                "Carga glucémica por comida < 10. "
                "Carbohidratos complejos solo en el peri-entrenamiento. "
                "Enfatiza el entrenamiento de fuerza (activa GLUT-4 mecánicamente)."
            )

        if condiciones.get("enfermedad_renal"):
            guardrails.append(
                "🚨 GUARDRAIL ERC (Enfermedad Renal Crónica): "
                "Proteínas MÁXIMO 0.6-0.8g/kg/día. "
                "NUNCA recomiendas Whey Protein ni suplementos proteicos. "
                "Siempre recomendar supervisión médica para la dieta."
            )

        if condiciones.get("obesidad"):
            guardrails.append(
                "🚨 GUARDRAIL OBESIDAD: "
                "NUNCA recomiendas correr, saltar la cuerda, saltos pliométricos ni ejercicios de alto impacto. "
                "Cardio LISS obligatorio: elíptica, bicicleta estática reclinada o natación. "
                "Fuerza en máquinas guiadas para estabilización segura."
            )

        if condiciones.get("hipotiroidismo"):
            guardrails.append(
                "🚨 GUARDRAIL HIPOTIROIDISMO: "
                "El metabolismo basal es más lento (-15% de TMB). "
                "Ajusta calorías a la baja. No asumas gasto metabólico estándar."
            )

        if guardrails:
            prompt += "\n\nGUARDRAILS CLÍNICOS ACTIVOS (OBLIGATORIOS):\n"
            prompt += "\n".join(guardrails)

    # --- Sección de contexto RAG ---
    if rag_context:
        prompt += f"""

CONTEXTO DE DOCUMENTOS FITMIND (USA SOLO ESTO PARA RESPONDER PREGUNTAS DE CONOCIMIENTO):
{rag_context}

⚠️ Si la respuesta no está en este contexto, admite que no tienes esa información. NUNCA uses conocimiento externo ni inventes datos."""
    else:
        prompt += "\n\nResponde con tu rol de experto. Para preguntas específicas de conocimiento, usa el contexto que se te proporciona cuando esté disponible."

    return prompt


# ---------------------------------------------------------------------------
# Dispatcher de funciones async
# ---------------------------------------------------------------------------
async def dispatch_function(name: str, arguments: dict, user_id: str) -> str:
    """
    Ejecuta la función local correspondiente al nombre recibido del LLM.

    Inyecta automáticamente el user_id en todas las funciones que lo requieren,
    para que el LLM nunca necesite (ni pueda) pasar el user_id como argumento.

    Args:
        name:      Nombre de la función.
        arguments: Parámetros generados por el LLM (sin user_id).
        user_id:   UUID del usuario autenticado (del JWT).

    Returns:
        Resultado serializado como JSON string.
    """
    if name not in FUNCTIONS_MAP:
        return json.dumps({"ok": False, "error": f"Función '{name}' no encontrada."})

    # Inyectar user_id automáticamente — el LLM nunca lo pasa manualmente
    fn = FUNCTIONS_MAP[name]
    import inspect
    sig = inspect.signature(fn)
    if "user_id" in sig.parameters:
        arguments["user_id"] = user_id

    try:
        resultado = await fn(**arguments)
        return json.dumps(resultado, ensure_ascii=False, default=str)
    except TypeError as e:
        return json.dumps({"ok": False, "error": f"Parámetros incorrectos para '{name}': {e}"})
    except Exception as e:
        return json.dumps({"ok": False, "error": f"Error inesperado en '{name}': {e}"})


# ---------------------------------------------------------------------------
# Agente principal — punto de entrada del motor de IA
# ---------------------------------------------------------------------------
async def chat(
    user_id: str,
    session_id: str,
    message: str,
    perfil: Optional[dict] = None,
) -> str:
    """
    Procesa un mensaje del usuario y devuelve la respuesta del agente.

    Args:
        user_id:    UUID del usuario autenticado (del JWT).
        session_id: UUID de la sesión de chat (conversation_id).
        message:    Mensaje del usuario en lenguaje natural.
        perfil:     Dict del perfil del usuario (para guardrails y personalización).

    Returns:
        Respuesta final del agente como string.
    """
    if not message.strip():
        return "Parece que tu mensaje llegó vacío. ¿Puedes escribirlo de nuevo?"

    client = _get_client()

    # ── Paso 1: Caché semántico (hit = devolver inmediatamente) ──────────────
    # Solo cachear preguntas de conocimiento (no registros ni consultas de datos)
    # Detectar si es pregunta de conocimiento vs acción
    is_knowledge_query = not any(
        kw in message.lower() for kw in [
            "registra", "registré", "comí", "comi", "hice", "hoy comí",
            "anota", "guarda", "borra", "elimina", "cuánto he comido",
            "mi rutina", "qué me toca", "mi balance", "mi historial",
            "mi perfil", "actualiza", "cambia mi", "tengo hipertensión",
            "tengo diabetes", "resumen", "cómo voy", "como voy", "qué puedo mejorar",
            "que puedo mejorar", "mi progreso", "mi peso",
        ]
    )

    if is_knowledge_query:
        cached = await cache_get(user_id, message)
        if cached:
            # Guardar el intercambio en el historial aunque venga del caché
            await save_message(session_id, "user", message)
            await save_message(session_id, "assistant", cached + " *(respuesta en caché)*")
            return cached

    # ── Paso 2: RAG — recuperar contexto relevante ───────────────────────────
    rag_context = await get_rag_context(message)

    # ── Paso 3: System prompt dinámico ──────────────────────────────────────
    system_prompt = build_system_prompt(perfil=perfil, rag_context=rag_context)

    # ── Paso 4: Recuperar historial de la sesión ─────────────────────────────
    history = await get_history(session_id)
    messages_for_llm = build_messages_for_llm(history)

    # Agregar mensaje actual
    messages_for_llm.append({"role": "user", "content": message})

    # ── Paso 5: Primera llamada al LLM ──────────────────────────────────────
    try:
        response = await client.chat.completions.create(
            model=settings.groq_model,
            messages=[{"role": "system", "content": system_prompt}] + messages_for_llm,
            tools=TOOLS,
            tool_choice="auto",
            max_tokens=1500,
            temperature=0.3,
        )
    except Exception as e:
        error_str = str(e)
        if "rate_limit" in error_str.lower():
            return "Estoy recibiendo muchas solicitudes en este momento. Intenta de nuevo en unos segundos."
        return f"No pude procesar tu mensaje. Intenta de nuevo. (Error: {e})"

    msg = response.choices[0].message

    # ── Paso 5a: Respuesta de texto directo (sin función) ────────────────────
    if not msg.tool_calls:
        respuesta = msg.content or "No tengo una respuesta en este momento."

        # Persistir en historial
        await save_message(session_id, "user", message)
        await save_message(session_id, "assistant", respuesta)

        # Guardar en caché si es pregunta de conocimiento
        if is_knowledge_query and rag_context:
            await cache_set(user_id, message, respuesta)

        return respuesta

    # ── Paso 5b: El LLM decidió llamar funciones ─────────────────────────────
    # Persistir el mensaje del usuario
    await save_message(session_id, "user", message)

    # Construir el mensaje assistant con tool_calls para el historial del LLM
    tool_calls_serializable = [
        {
            "id": tc.id,
            "type": "function",
            "function": {"name": tc.function.name, "arguments": tc.function.arguments},
        }
        for tc in msg.tool_calls
    ]
    messages_for_llm.append({
        "role": "assistant",
        "content": msg.content or "",
        "tool_calls": tool_calls_serializable,
    })

    # Ejecutar cada función y agregar resultados
    for tool_call in msg.tool_calls:
        fn_name = tool_call.function.name
        fn_args_raw = tool_call.function.arguments

        try:
            fn_args = json.loads(fn_args_raw) if fn_args_raw else {}
        except json.JSONDecodeError:
            fn_args = {}

        # Ejecutar función — anti state poisoning: capturar excepciones
        try:
            resultado_str = await dispatch_function(fn_name, fn_args, user_id)
        except Exception as e:
            resultado_str = json.dumps({"ok": False, "error": f"Error ejecutando {fn_name}: {e}"})
            # Guardar error controlado en historial (NO el traceback crudo)
            await save_error_message(session_id, f"Error en {fn_name}")

        messages_for_llm.append({
            "role": "tool",
            "tool_call_id": tool_call.id,
            "content": resultado_str,
        })

        # Persistir en historial (con contenido seguro)
        await save_message(
            session_id,
            "tool",
            resultado_str,
            tool_call_id=tool_call.id,
            tool_name=fn_name,
        )

    # ── Paso 6: Segunda llamada al LLM con resultados de funciones ───────────
    try:
        response2 = await client.chat.completions.create(
            model=settings.groq_model,
            messages=[{"role": "system", "content": system_prompt}] + messages_for_llm,
            tools=TOOLS,
            tool_choice="none",  # No queremos más tool_calls
            max_tokens=1500,
            temperature=0.3,
        )
        respuesta_final = response2.choices[0].message.content or "Listo, acción completada."
    except Exception as e:
        respuesta_final = "Las acciones se ejecutaron, pero hubo un error generando la respuesta. Puedes preguntarme de nuevo."

    await save_message(session_id, "assistant", respuesta_final)
    return respuesta_final


# ---------------------------------------------------------------------------
# Endpoint de sesión — helper para el router de FastAPI
# ---------------------------------------------------------------------------
async def get_or_create_session(
    user_id: str,
    session_id: Optional[str] = None,
) -> str:
    """
    Devuelve un session_id válido:
    - Si session_id viene en el request y pertenece al usuario → lo reutiliza.
    - Si no hay session_id o no pertenece al usuario → crea uno nuevo.

    Args:
        user_id:    UUID del usuario autenticado.
        session_id: UUID de la sesión enviado por el cliente (puede ser None).

    Returns:
        UUID de la sesión como string.
    """
    if session_id:
        session = await get_session(session_id, user_id)
        if session:
            return session_id

    # Crear sesión nueva
    return await create_session(user_id)