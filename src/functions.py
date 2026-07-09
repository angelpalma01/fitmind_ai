"""
Catálogo de funciones locales para el agente FitMind.

DIFERENCIA CLAVE respecto a la versión anterior:
  - Todas las funciones son ASYNC (asyncpg, no sqlite3)
  - El user_id viene del JWT, nunca se pregunta al usuario
  - Incluye guardrails clínicos (HTA, DM2, ERC, obesidad)
  - Nuevas funciones: obtener_rutina_hoy, registrar_peso, consultar_progreso_peso

Funciones disponibles (16 en total):
    1.  obtener_mi_perfil          — Perfil del usuario autenticado
    2.  actualizar_mi_peso         — Actualizar peso actual y guardar en historial
    3.  registrar_comida           — Agregar alimento al log diario
    4.  consultar_calorias_hoy     — Ver ingesta del día
    5.  eliminar_ultima_comida     — Borrar el último alimento registrado
    6.  registrar_ejercicio        — Agregar ejercicio al log diario
    7.  consultar_ejercicios_hoy   — Ver ejercicios del día
    8.  calcular_balance_calorico  — Balance ingesta vs gasto + TMB Mifflin-St Jeor
    9.  guardar_plan_semanal       — Guardar plan alimentario o de entrenamiento
    10. consultar_plan_activo      — Ver plan activo (alimentario o entrenamiento)
    11. consultar_historial        — Resumen de los últimos N días
    12. obtener_rutina_hoy         — Qué ejercicios tocan hoy según el plan asignado
    13. registrar_peso             — Agregar entrada al historial de peso
    14. completar_perfil           — Onboarding: crea/completa el perfil conversando (NUEVA)
    15. resumen_del_dia            — Resumen consolidado de comida+ejercicio+balance (NUEVA)
    16. analizar_progreso          — Tendencia real de N días para dar recomendaciones (NUEVA)
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Optional

from src.database import get_conn


# ---------------------------------------------------------------------------
# Helper interno: verificar que el usuario existe
# ---------------------------------------------------------------------------
async def _get_user(conn, user_id: str) -> Optional[dict]:
    row = await conn.fetchrow(
        "SELECT * FROM users WHERE id = $1 AND activo = TRUE",
        user_id,
    )
    return dict(row) if row else None


# ---------------------------------------------------------------------------
# 1. OBTENER MI PERFIL
# ---------------------------------------------------------------------------
async def obtener_mi_perfil(user_id: str) -> dict:
    """
    Devuelve el perfil completo del usuario autenticado.

    Incluye condiciones médicas para que la IA pueda aplicar guardrails.

    Args:
        user_id (str): UUID del usuario (viene del JWT, no se pregunta).

    Returns:
        dict con nombre, edad, peso, altura, objetivo y condiciones médicas.
    """
    async with get_conn() as conn:
        perfil = await _get_user(conn, user_id)

    if not perfil:
        return {"ok": False, "error": "Usuario no encontrado."}

    return {
        "ok": True,
        "perfil": {
            "nombre": perfil["nombre"],
            "edad": perfil["edad"],
            "peso_kg": float(perfil["peso_kg"]) if perfil["peso_kg"] else None,
            "altura_cm": float(perfil["altura_cm"]) if perfil["altura_cm"] else None,
            "sexo": perfil["sexo"],
            "objetivo": perfil["objetivo"],
            "condiciones": {
                "hipertension": perfil["tiene_hta"],
                "diabetes_tipo_2": perfil["tiene_dm2"],
                "enfermedad_renal": perfil["tiene_erc"],
                "hipotiroidismo": perfil["tiene_hipotiroidismo"],
                "obesidad": perfil["obesidad"],
            },
        },
    }


# ---------------------------------------------------------------------------
# 2. ACTUALIZAR MI PESO
# ---------------------------------------------------------------------------
async def actualizar_mi_peso(user_id: str, nuevo_peso_kg: float) -> dict:
    """
    Actualiza el peso actual del usuario y registra la entrada en weight_logs.

    Args:
        user_id        (str):   UUID del usuario.
        nuevo_peso_kg  (float): Nuevo peso en kilogramos.

    Returns:
        dict con confirmación y el nuevo peso registrado.
    """
    if nuevo_peso_kg <= 0 or nuevo_peso_kg > 500:
        return {"ok": False, "error": "El peso debe estar entre 1 y 500 kg."}

    async with get_conn() as conn:
        perfil = await _get_user(conn, user_id)
        if not perfil:
            return {"ok": False, "error": "Usuario no encontrado."}

        # Actualizar perfil
        await conn.execute(
            "UPDATE users SET peso_kg = $1 WHERE id = $2",
            nuevo_peso_kg,
            user_id,
        )

        # Agregar al historial de peso
        await conn.execute(
            "INSERT INTO weight_logs (user_id, peso_kg) VALUES ($1, $2)",
            user_id,
            nuevo_peso_kg,
        )

    return {
        "ok": True,
        "mensaje": f"Peso actualizado a {nuevo_peso_kg} kg y guardado en tu historial.",
        "nuevo_peso_kg": nuevo_peso_kg,
    }


# ---------------------------------------------------------------------------
# 3. REGISTRAR COMIDA
# ---------------------------------------------------------------------------
async def registrar_comida(
    user_id: str,
    alimento: str,
    cantidad_g: float,
    calorias: float,
    proteinas_g: float = 0.0,
    carbohidratos_g: float = 0.0,
    grasas_g: float = 0.0,
) -> dict:
    """
    Registra un alimento consumido en el log diario del usuario.

    GUARDRAIL DM2: Si el usuario tiene diabetes tipo 2, la función advierte
    si el alimento tiene alta carga glucémica estimada (carbohidratos > 50g).

    Args:
        user_id         (str):   UUID del usuario (del JWT).
        alimento        (str):   Nombre del alimento.
        cantidad_g      (float): Cantidad consumida en gramos.
        calorias        (float): Calorías totales de la porción.
        proteinas_g     (float): Gramos de proteína. Opcional.
        carbohidratos_g (float): Gramos de carbohidratos. Opcional.
        grasas_g        (float): Gramos de grasa. Opcional.

    Returns:
        dict con registro_id, mensaje y advertencias clínicas si aplican.
    """
    if cantidad_g <= 0:
        return {"ok": False, "error": "La cantidad debe ser mayor a 0 gramos."}
    if calorias < 0 or calorias > 5000:
        return {"ok": False, "error": "Las calorías deben estar entre 0 y 5000."}
    if not alimento.strip():
        return {"ok": False, "error": "El nombre del alimento no puede estar vacío."}
    if any(v < 0 for v in [proteinas_g, carbohidratos_g, grasas_g]):
        return {"ok": False, "error": "Los macronutrientes no pueden ser negativos."}

    async with get_conn() as conn:
        perfil = await _get_user(conn, user_id)
        if not perfil:
            return {"ok": False, "error": "Usuario no encontrado."}

        row = await conn.fetchrow(
            """
            INSERT INTO food_logs
                (user_id, alimento, cantidad_g, calorias, proteinas_g, carbohidratos_g, grasas_g)
            VALUES ($1, $2, $3, $4, $5, $6, $7)
            RETURNING id
            """,
            user_id,
            alimento.strip(),
            cantidad_g,
            calorias,
            proteinas_g,
            carbohidratos_g,
            grasas_g,
        )

    resultado = {
        "ok": True,
        "registro_id": str(row["id"]),
        "mensaje": f"'{alimento}' registrado correctamente ({calorias} kcal).",
        "advertencias": [],
    }

    # Guardrail DM2
    if perfil["tiene_dm2"] and carbohidratos_g > 50:
        resultado["advertencias"].append(
            "⚠️ Alerta DM2: Este alimento tiene alto contenido de carbohidratos. "
            "Recuerda colocar los carbohidratos complejos cerca de tu entrenamiento."
        )

    return resultado


# ---------------------------------------------------------------------------
# 4. CONSULTAR CALORÍAS HOY
# ---------------------------------------------------------------------------
async def consultar_calorias_hoy(user_id: str) -> dict:
    """
    Devuelve el resumen nutricional del día actual del usuario.

    Args:
        user_id (str): UUID del usuario.

    Returns:
        dict con totales de calorías, macros y lista de alimentos consumidos hoy.
    """
    hoy = date.today().isoformat()

    async with get_conn() as conn:
        perfil = await _get_user(conn, user_id)
        if not perfil:
            return {"ok": False, "error": "Usuario no encontrado."}

        rows = await conn.fetch(
            """
            SELECT alimento, cantidad_g, calorias, proteinas_g,
                   carbohidratos_g, grasas_g, hora::text
            FROM food_logs
            WHERE user_id = $1 AND fecha = $2
            ORDER BY hora
            """,
            user_id,
            hoy,
        )

    comidas = [dict(r) for r in rows]
    return {
        "ok": True,
        "fecha": hoy,
        "total_calorias": round(sum(c["calorias"] for c in comidas), 1),
        "total_proteinas_g": round(sum(c["proteinas_g"] for c in comidas), 1),
        "total_carbohidratos_g": round(sum(c["carbohidratos_g"] for c in comidas), 1),
        "total_grasas_g": round(sum(c["grasas_g"] for c in comidas), 1),
        "comidas": comidas,
    }


# ---------------------------------------------------------------------------
# 5. ELIMINAR ÚLTIMA COMIDA
# ---------------------------------------------------------------------------
async def eliminar_ultima_comida(user_id: str) -> dict:
    """
    Elimina el último alimento registrado hoy por el usuario.

    Args:
        user_id (str): UUID del usuario.

    Returns:
        dict con el nombre del alimento eliminado o error si no hay registros hoy.
    """
    hoy = date.today().isoformat()

    async with get_conn() as conn:
        ultima = await conn.fetchrow(
            """
            SELECT id, alimento FROM food_logs
            WHERE user_id = $1 AND fecha = $2
            ORDER BY creado_en DESC LIMIT 1
            """,
            user_id,
            hoy,
        )

        if not ultima:
            return {"ok": False, "error": "No hay comidas registradas hoy para eliminar."}

        await conn.execute("DELETE FROM food_logs WHERE id = $1", ultima["id"])

    return {
        "ok": True,
        "eliminado": ultima["alimento"],
        "mensaje": f"Se eliminó '{ultima['alimento']}' del registro de hoy.",
    }


# ---------------------------------------------------------------------------
# 6. REGISTRAR EJERCICIO
# ---------------------------------------------------------------------------
async def registrar_ejercicio(
    user_id: str,
    ejercicio: str,
    series: int = 0,
    repeticiones: int = 0,
    duracion_min: float = 0.0,
    calorias_quemadas: float = 0.0,
) -> dict:
    """
    Registra un ejercicio realizado hoy por el usuario.

    GUARDRAIL OBESIDAD: Bloquea ejercicios de alto impacto articular si el
    usuario tiene obesidad registrada en su perfil.

    GUARDRAIL HTA: Advierte sobre la maniobra de Valsalva (contener la
    respiración) si el usuario tiene hipertensión.

    Args:
        user_id           (str):   UUID del usuario.
        ejercicio         (str):   Nombre del ejercicio.
        series            (int):   Número de series. 0 para cardio.
        repeticiones      (int):   Repeticiones por serie. 0 para cardio.
        duracion_min      (float): Duración en minutos. 0 para fuerza.
        calorias_quemadas (float): Calorías estimadas quemadas.

    Returns:
        dict con registro_id, mensaje y advertencias clínicas si aplican.
    """
    if not ejercicio.strip():
        return {"ok": False, "error": "El nombre del ejercicio no puede estar vacío."}
    if series == 0 and repeticiones == 0 and duracion_min == 0:
        return {"ok": False, "error": "Indica series/reps (fuerza) o duración en minutos (cardio)."}
    if calorias_quemadas < 0:
        return {"ok": False, "error": "Las calorías quemadas no pueden ser negativas."}

    # Guardrail obesidad: ejercicios de alto impacto bloqueados
    EJERCICIOS_IMPACTO = {
        "correr", "saltar la cuerda", "jump rope", "saltos pliométricos",
        "box jumps", "burpees", "jumping jacks", "saltar",
    }
    ejercicio_lower = ejercicio.lower()

    async with get_conn() as conn:
        perfil = await _get_user(conn, user_id)
        if not perfil:
            return {"ok": False, "error": "Usuario no encontrado."}

        if perfil["obesidad"]:
            for impacto in EJERCICIOS_IMPACTO:
                if impacto in ejercicio_lower:
                    return {
                        "ok": False,
                        "error": (
                            f"⚠️ Guardrail de seguridad: '{ejercicio}' implica alto impacto articular. "
                            "Para tu perfil se recomienda cardio LISS de bajo impacto: elíptica, "
                            "bicicleta estática reclinada o natación. Consulta a tu entrenador."
                        ),
                    }

        row = await conn.fetchrow(
            """
            INSERT INTO exercise_logs
                (user_id, ejercicio, series, repeticiones, duracion_min, calorias_quemadas)
            VALUES ($1, $2, $3, $4, $5, $6)
            RETURNING id
            """,
            user_id,
            ejercicio.strip(),
            series,
            repeticiones,
            duracion_min,
            calorias_quemadas,
        )

    resultado = {
        "ok": True,
        "registro_id": str(row["id"]),
        "mensaje": f"'{ejercicio}' registrado ({calorias_quemadas} kcal quemadas).",
        "advertencias": [],
    }

    # Guardrail HTA: advertir sobre Valsalva
    if perfil["tiene_hta"]:
        resultado["advertencias"].append(
            "⚠️ Alerta HTA: Recuerda exhalar continuamente durante la fase de esfuerzo. "
            "Nunca contengas la respiración (maniobra de Valsalva) — puede elevar "
            "peligrosamente tu presión arterial."
        )

    return resultado


# ---------------------------------------------------------------------------
# 7. CONSULTAR EJERCICIOS HOY
# ---------------------------------------------------------------------------
async def consultar_ejercicios_hoy(user_id: str) -> dict:
    """
    Devuelve todos los ejercicios registrados hoy y el total de calorías quemadas.

    Args:
        user_id (str): UUID del usuario.

    Returns:
        dict con lista de ejercicios y totales del día.
    """
    hoy = date.today().isoformat()

    async with get_conn() as conn:
        perfil = await _get_user(conn, user_id)
        if not perfil:
            return {"ok": False, "error": "Usuario no encontrado."}

        rows = await conn.fetch(
            """
            SELECT ejercicio, series, repeticiones, duracion_min, calorias_quemadas
            FROM exercise_logs
            WHERE user_id = $1 AND fecha = $2
            ORDER BY creado_en
            """,
            user_id,
            hoy,
        )

    ejercicios = [dict(r) for r in rows]
    return {
        "ok": True,
        "fecha": hoy,
        "total_calorias_quemadas": round(sum(e["calorias_quemadas"] for e in ejercicios), 1),
        "ejercicios": ejercicios,
    }


# ---------------------------------------------------------------------------
# 8. CALCULAR BALANCE CALÓRICO
# ---------------------------------------------------------------------------
async def calcular_balance_calorico(user_id: str) -> dict:
    """
    Calcula el balance calórico del día y la TMB estimada con Mifflin-St Jeor.

    GUARDRAIL HIPOTIROIDISMO: Aplica factor de corrección -15% a la TMB si el
    usuario tiene hipotiroidismo, ya que su metabolismo basal es más lento.

    Args:
        user_id (str): UUID del usuario.

    Returns:
        dict con TMB, calorías consumidas, quemadas, balance e interpretación.
    """
    hoy = date.today().isoformat()

    async with get_conn() as conn:
        perfil = await _get_user(conn, user_id)
        if not perfil:
            return {"ok": False, "error": "Usuario no encontrado."}

        row_comidas = await conn.fetchrow(
            "SELECT COALESCE(SUM(calorias), 0) AS total FROM food_logs WHERE user_id = $1 AND fecha = $2",
            user_id, hoy,
        )
        row_ejercicios = await conn.fetchrow(
            "SELECT COALESCE(SUM(calorias_quemadas), 0) AS total FROM exercise_logs WHERE user_id = $1 AND fecha = $2",
            user_id, hoy,
        )

    peso = float(perfil["peso_kg"] or 70)
    altura = float(perfil["altura_cm"] or 170)
    edad = int(perfil["edad"] or 30)
    sexo = perfil["sexo"] or "masculino"

    # Fórmula Mifflin-St Jeor
    if sexo == "femenino":
        tmb = (10 * peso) + (6.25 * altura) - (5 * edad) - 161
    else:
        tmb = (10 * peso) + (6.25 * altura) - (5 * edad) + 5

    # Guardrail hipotiroidismo: reducir TMB 15%
    if perfil["tiene_hipotiroidismo"]:
        tmb *= 0.85

    consumidas = round(float(row_comidas["total"]), 1)
    quemadas = round(float(row_ejercicios["total"]), 1)
    balance = round(consumidas - quemadas, 1)
    objetivo = perfil["objetivo"] or "mantener peso"

    if balance > 200:
        interpretacion = "Superávit calórico — favorable para ganar músculo o peso."
    elif balance < -200:
        interpretacion = "Déficit calórico — favorable para bajar grasa."
    else:
        interpretacion = "Balance equilibrado — adecuado para mantener peso."

    return {
        "ok": True,
        "tmb_estimada": round(tmb, 1),
        "calorias_consumidas": consumidas,
        "calorias_quemadas_ejercicio": quemadas,
        "balance": balance,
        "interpretacion": interpretacion,
        "objetivo_usuario": objetivo,
        "nota_hipotiroidismo": "TMB ajustada -15% por hipotiroidismo." if perfil["tiene_hipotiroidismo"] else None,
    }


# ---------------------------------------------------------------------------
# 9. GUARDAR PLAN SEMANAL
# ---------------------------------------------------------------------------
async def guardar_plan_semanal(
    user_id: str,
    tipo: str,
    contenido: str,
    titulo: str = "",
) -> dict:
    """
    Guarda un plan semanal alimentario o de entrenamiento para el usuario.

    Desactiva el plan anterior del mismo tipo antes de guardar el nuevo,
    para que solo haya un plan activo por tipo.

    Args:
        user_id   (str): UUID del usuario.
        tipo      (str): "alimentario" o "entrenamiento".
        contenido (str): Texto completo del plan.
        titulo    (str): Título descriptivo opcional.

    Returns:
        dict con plan_id y confirmación.
    """
    tipos_validos = {"alimentario", "entrenamiento"}
    if tipo.lower() not in tipos_validos:
        return {"ok": False, "error": f"Tipo inválido. Opciones: {', '.join(tipos_validos)}"}
    if not contenido.strip():
        return {"ok": False, "error": "El contenido del plan no puede estar vacío."}

    import json

    async with get_conn() as conn:
        # Desactivar plan anterior del mismo tipo
        await conn.execute(
            "UPDATE weekly_plans SET activo = FALSE WHERE user_id = $1 AND tipo = $2",
            user_id, tipo.lower(),
        )
        # Guardar nuevo plan
        row = await conn.fetchrow(
            """
            INSERT INTO weekly_plans (user_id, tipo, titulo, contenido)
            VALUES ($1, $2, $3, $4::jsonb)
            RETURNING id
            """,
            user_id,
            tipo.lower(),
            titulo or f"Plan {tipo} semanal",
            json.dumps({"texto": contenido}),
        )

    return {
        "ok": True,
        "plan_id": str(row["id"]),
        "mensaje": f"Plan '{tipo}' guardado correctamente.",
    }


# ---------------------------------------------------------------------------
# 10. CONSULTAR PLAN ACTIVO
# ---------------------------------------------------------------------------
async def consultar_plan_activo(user_id: str, tipo: str) -> dict:
    """
    Devuelve el plan activo (alimentario o de entrenamiento) del usuario.

    Args:
        user_id (str): UUID del usuario.
        tipo    (str): "alimentario" o "entrenamiento".

    Returns:
        dict con el contenido del plan activo o mensaje de que no existe.
    """
    tipos_validos = {"alimentario", "entrenamiento"}
    if tipo.lower() not in tipos_validos:
        return {"ok": False, "error": f"Tipo inválido. Opciones: {', '.join(tipos_validos)}"}

    async with get_conn() as conn:
        row = await conn.fetchrow(
            """
            SELECT id, titulo, contenido, creado_en
            FROM weekly_plans
            WHERE user_id = $1 AND tipo = $2 AND activo = TRUE
            ORDER BY creado_en DESC LIMIT 1
            """,
            user_id,
            tipo.lower(),
        )

    if not row:
        return {"ok": False, "error": f"No tienes un plan de {tipo} activo. Tu entrenador puede asignarte uno."}

    return {
        "ok": True,
        "plan_id": str(row["id"]),
        "titulo": row["titulo"],
        "contenido": row["contenido"],
        "creado_en": row["creado_en"].isoformat(),
    }


# ---------------------------------------------------------------------------
# 11. CONSULTAR HISTORIAL
# ---------------------------------------------------------------------------
async def consultar_historial(user_id: str, dias: int = 7) -> dict:
    """
    Devuelve el resumen diario de ingesta y ejercicio de los últimos N días.

    Args:
        user_id (str): UUID del usuario.
        dias    (int): Número de días a consultar (1-30). Por defecto 7.

    Returns:
        dict con lista de resúmenes diarios (fecha, calorías, balance).
    """
    if not (1 <= dias <= 30):
        return {"ok": False, "error": "El número de días debe estar entre 1 y 30."}

    async with get_conn() as conn:
        perfil = await _get_user(conn, user_id)
        if not perfil:
            return {"ok": False, "error": "Usuario no encontrado."}

        historial = []
        hoy = date.today()

        for i in range(dias):
            dia = (hoy - timedelta(days=i)).isoformat()

            cal = await conn.fetchval(
                "SELECT COALESCE(SUM(calorias), 0) FROM food_logs WHERE user_id = $1 AND fecha = $2",
                user_id, dia,
            )
            quemadas = await conn.fetchval(
                "SELECT COALESCE(SUM(calorias_quemadas), 0) FROM exercise_logs WHERE user_id = $1 AND fecha = $2",
                user_id, dia,
            )

            historial.append({
                "fecha": dia,
                "calorias_consumidas": round(float(cal), 1),
                "calorias_quemadas": round(float(quemadas), 1),
                "balance": round(float(cal) - float(quemadas), 1),
            })

    return {
        "ok": True,
        "dias_consultados": dias,
        "historial": historial,
    }


# ---------------------------------------------------------------------------
# 12. OBTENER RUTINA DE HOY
# ---------------------------------------------------------------------------
async def obtener_rutina_hoy(user_id: str) -> dict:
    """
    Devuelve los ejercicios que le corresponden al usuario hoy según su plan activo.

    Busca el plan de entrenamiento activo y extrae los ejercicios del día de la
    semana actual (lunes=0, domingo=6).

    Args:
        user_id (str): UUID del usuario.

    Returns:
        dict con los ejercicios del día o mensaje si no hay plan asignado.
    """
    import json
    from datetime import datetime

    async with get_conn() as conn:
        row = await conn.fetchrow(
            """
            SELECT titulo, contenido
            FROM weekly_plans
            WHERE user_id = $1 AND tipo = 'entrenamiento' AND activo = TRUE
            ORDER BY creado_en DESC LIMIT 1
            """,
            user_id,
        )

    if not row:
        return {
            "ok": False,
            "error": "No tienes un plan de entrenamiento activo. Pídele a tu entrenador que te asigne uno, o pídeme que te cree uno basado en tu objetivo.",
        }

    dia_semana = date.today().strftime("%A").lower()
    dias_es = {
        "monday": "lunes", "tuesday": "martes", "wednesday": "miércoles",
        "thursday": "jueves", "friday": "viernes",
        "saturday": "sábado", "sunday": "domingo",
    }
    dia_es = dias_es.get(dia_semana, dia_semana)

    contenido = row["contenido"]
    if isinstance(contenido, str):
        try:
            contenido = json.loads(contenido)
        except Exception:
            pass

    texto_plan = contenido.get("texto", str(contenido)) if isinstance(contenido, dict) else str(contenido)

    return {
        "ok": True,
        "dia_actual": dia_es,
        "plan_titulo": row["titulo"],
        "plan_completo": texto_plan,
        "mensaje": f"Aquí está tu plan de entrenamiento. El día de hoy es {dia_es}.",
    }


# ---------------------------------------------------------------------------
# 13. REGISTRAR PESO
# ---------------------------------------------------------------------------
async def registrar_peso(user_id: str, peso_kg: float) -> dict:
    """
    Agrega una nueva entrada al historial de peso del usuario.

    A diferencia de actualizar_mi_peso, esta función solo registra en
    weight_logs sin modificar el perfil principal.

    Args:
        user_id  (str):   UUID del usuario.
        peso_kg  (float): Peso registrado en kilogramos.

    Returns:
        dict con confirmación y el total de registros en el historial.
    """
    if peso_kg <= 0 or peso_kg > 500:
        return {"ok": False, "error": "El peso debe estar entre 1 y 500 kg."}

    async with get_conn() as conn:
        perfil = await _get_user(conn, user_id)
        if not perfil:
            return {"ok": False, "error": "Usuario no encontrado."}

        await conn.execute(
            "INSERT INTO weight_logs (user_id, peso_kg) VALUES ($1, $2)",
            user_id,
            peso_kg,
        )
        total = await conn.fetchval(
            "SELECT COUNT(*) FROM weight_logs WHERE user_id = $1",
            user_id,
        )

    return {
        "ok": True,
        "mensaje": f"Peso {peso_kg} kg registrado para hoy.",
        "total_registros_historial": int(total),
    }


# ---------------------------------------------------------------------------
# 14. COMPLETAR PERFIL (onboarding conversacional)
# ---------------------------------------------------------------------------
async def completar_perfil(
    user_id: str,
    edad: Optional[int] = None,
    peso_kg: Optional[float] = None,
    altura_cm: Optional[float] = None,
    sexo: Optional[str] = None,
    objetivo: Optional[str] = None,
    tiene_hta: Optional[bool] = None,
    tiene_dm2: Optional[bool] = None,
    tiene_erc: Optional[bool] = None,
    tiene_hipotiroidismo: Optional[bool] = None,
    obesidad: Optional[bool] = None,
) -> dict:
    """
    Crea/completa el perfil del usuario con los datos que va dando en la
    conversación (edad, peso, altura, sexo, objetivo, condiciones médicas).

    Esta es la función clave del ONBOARDING: el registro (email/password)
    ya se hizo en la app, pero el perfil llega "vacío". La IA usa esta
    función para ir guardando cada dato a medida que el usuario lo da,
    en lugar de pedirle que llene un formulario.

    Solo actualiza los campos que vengan con valor (no None); el resto del
    perfil se mantiene igual. Se puede llamar varias veces en la misma
    conversación (una vez por cada dato, o todos juntos si el usuario los
    da de una sola vez).

    Args:
        user_id (str): UUID del usuario (del JWT).
        edad (int, opcional): Edad en años (1-120).
        peso_kg (float, opcional): Peso en kilogramos (1-500).
        altura_cm (float, opcional): Altura en centímetros (1-300).
        sexo (str, opcional): 'masculino', 'femenino' u 'otro'.
        objetivo (str, opcional): 'bajar peso', 'subir peso', 'mantener peso',
            'ganar músculo' o 'mejorar resistencia'.
        tiene_hta, tiene_dm2, tiene_erc, tiene_hipotiroidismo, obesidad (bool, opcional):
            Condiciones médicas. Preguntar siempre de forma directa y sin
            alarmar, ya que activan guardrails de seguridad en la IA.

    Returns:
        dict con los campos que se actualizaron y confirmación.
    """
    sexos_validos = {"masculino", "femenino", "otro"}
    objetivos_validos = {
        "bajar peso","perder peso", "subir peso", "mantener peso",
        "ganar músculo", "mejorar resistencia", "ganar masa muscular" 
    }

    if sexo is not None and sexo.lower() not in sexos_validos:
        return {"ok": False, "error": f"Sexo inválido. Opciones: {', '.join(sexos_validos)}"}
    if objetivo is not None and objetivo.lower() not in objetivos_validos:
        return {"ok": False, "error": f"Objetivo inválido. Opciones: {', '.join(objetivos_validos)}"}
    if edad is not None and not (1 <= edad <= 120):
        return {"ok": False, "error": "La edad debe estar entre 1 y 120 años."}
    if peso_kg is not None and not (0 < peso_kg <= 500):
        return {"ok": False, "error": "El peso debe estar entre 1 y 500 kg."}
    if altura_cm is not None and not (0 < altura_cm <= 300):
        return {"ok": False, "error": "La altura debe estar entre 1 y 300 cm."}

    # Mapa ordenado de columna -> valor (whitelist fija, nunca viene del LLM como texto libre)
    campos = {
        "edad": edad,
        "peso_kg": peso_kg,
        "altura_cm": altura_cm,
        "sexo": sexo.lower() if sexo else None,
        "objetivo": objetivo.lower() if objetivo else None,
        "tiene_hta": tiene_hta,
        "tiene_dm2": tiene_dm2,
        "tiene_erc": tiene_erc,
        "tiene_hipotiroidismo": tiene_hipotiroidismo,
        "obesidad": obesidad,
    }
    actualizaciones = {k: v for k, v in campos.items() if v is not None}

    if not actualizaciones:
        return {"ok": False, "error": "No se recibió ningún dato nuevo para guardar en el perfil."}

    async with get_conn() as conn:
        perfil = await _get_user(conn, user_id)
        if not perfil:
            return {"ok": False, "error": "Usuario no encontrado."}

        set_clauses = [f"{campo} = ${i + 2}" for i, campo in enumerate(actualizaciones.keys())]
        valores = list(actualizaciones.values())
        query = f"UPDATE users SET {', '.join(set_clauses)} WHERE id = $1"
        await conn.execute(query, user_id, *valores)

        # Si llegó peso, también se guarda en el historial de peso
        if peso_kg is not None:
            await conn.execute(
                "INSERT INTO weight_logs (user_id, peso_kg) VALUES ($1, $2)",
                user_id, peso_kg,
            )

    return {
        "ok": True,
        "mensaje": "Perfil actualizado correctamente.",
        "campos_actualizados": list(actualizaciones.keys()),
    }


# ---------------------------------------------------------------------------
# 15. RESUMEN DEL DÍA (consolidado)
# ---------------------------------------------------------------------------
async def resumen_del_dia(user_id: str) -> dict:
    """
    Devuelve un resumen consolidado del día: comida + ejercicio + balance
    calórico en una sola llamada, en vez de tener que combinar
    consultar_calorias_hoy + consultar_ejercicios_hoy + calcular_balance_calorico.

    Usar cuando el usuario pida "resumen de mi día", "cómo voy hoy",
    "cómo me fue hoy", etc.

    Args:
        user_id (str): UUID del usuario.

    Returns:
        dict con nutrición, entrenamiento y balance del día.
    """
    comida = await consultar_calorias_hoy(user_id)
    ejercicio = await consultar_ejercicios_hoy(user_id)
    balance = await calcular_balance_calorico(user_id)

    if not comida.get("ok") or not ejercicio.get("ok") or not balance.get("ok"):
        return {"ok": False, "error": "No se pudo generar el resumen del día."}

    return {
        "ok": True,
        "fecha": comida["fecha"],
        "nutricion": {
            "comidas_registradas": len(comida["comidas"]),
            "total_calorias": comida["total_calorias"],
            "total_proteinas_g": comida["total_proteinas_g"],
            "total_carbohidratos_g": comida["total_carbohidratos_g"],
            "total_grasas_g": comida["total_grasas_g"],
        },
        "entrenamiento": {
            "ejercicios_registrados": len(ejercicio["ejercicios"]),
            "total_calorias_quemadas": ejercicio["total_calorias_quemadas"],
        },
        "balance": {
            "tmb_estimada": balance["tmb_estimada"],
            "balance_calorico": balance["balance"],
            "interpretacion": balance["interpretacion"],
        },
    }


# ---------------------------------------------------------------------------
# 16. ANALIZAR PROGRESO (tendencia real para recomendaciones)
# ---------------------------------------------------------------------------
async def analizar_progreso(user_id: str, dias: int = 7) -> dict:
    """
    Analiza la tendencia real de los últimos N días: cambio de peso,
    consistencia de registro, promedio de calorías consumidas/quemadas.

    Esta función existe para que la IA pueda responder "¿qué puedo
    mejorar?" o "¿cómo voy esta semana?" usando SOLO datos reales del
    usuario (nunca debe inventar promedios ni tendencias).

    Args:
        user_id (str): UUID del usuario.
        dias (int): Días hacia atrás a analizar (1-30). Por defecto 7.

    Returns:
        dict con métricas de tendencia listas para que la IA interprete
        (la IA da la recomendación en texto; esta función solo da los datos).
    """
    if not (1 <= dias <= 30):
        return {"ok": False, "error": "El número de días debe estar entre 1 y 30."}

    hoy = date.today()
    desde = hoy - timedelta(days=dias - 1)

    async with get_conn() as conn:
        perfil = await _get_user(conn, user_id)
        if not perfil:
            return {"ok": False, "error": "Usuario no encontrado."}

        cal_rows = await conn.fetch(
            """
            SELECT fecha, COALESCE(SUM(calorias), 0) AS cal
            FROM food_logs WHERE user_id = $1 AND fecha BETWEEN $2 AND $3
            GROUP BY fecha
            """,
            user_id, desde, hoy,
        )
        ej_rows = await conn.fetch(
            """
            SELECT fecha, COALESCE(SUM(calorias_quemadas), 0) AS quemadas, COUNT(*) AS n
            FROM exercise_logs WHERE user_id = $1 AND fecha BETWEEN $2 AND $3
            GROUP BY fecha
            """,
            user_id, desde, hoy,
        )
        peso_rows = await conn.fetch(
            """
            SELECT fecha, peso_kg FROM weight_logs
            WHERE user_id = $1 AND fecha BETWEEN $2 AND $3
            ORDER BY fecha
            """,
            user_id, desde, hoy,
        )

    dias_con_registro_comida = len(cal_rows)
    dias_con_entrenamiento = len(ej_rows)
    total_entrenamientos = int(sum(r["n"] for r in ej_rows)) if ej_rows else 0

    promedio_calorias = (
        round(sum(float(r["cal"]) for r in cal_rows) / dias_con_registro_comida, 1)
        if dias_con_registro_comida else None
    )
    promedio_quemadas = (
        round(sum(float(r["quemadas"]) for r in ej_rows) / dias_con_entrenamiento, 1)
        if dias_con_entrenamiento else None
    )

    cambio_peso_kg = None
    if len(peso_rows) >= 2:
        cambio_peso_kg = round(float(peso_rows[-1]["peso_kg"]) - float(peso_rows[0]["peso_kg"]), 2)

    return {
        "ok": True,
        "periodo_dias": dias,
        "dias_con_registro_comida": dias_con_registro_comida,
        "dias_con_entrenamiento": dias_con_entrenamiento,
        "total_entrenamientos_realizados": total_entrenamientos,
        "promedio_calorias_consumidas_dia": promedio_calorias,
        "promedio_calorias_quemadas_entrenamiento_dia": promedio_quemadas,
        "peso_inicial_kg": float(peso_rows[0]["peso_kg"]) if peso_rows else None,
        "peso_actual_kg": float(peso_rows[-1]["peso_kg"]) if peso_rows else None,
        "cambio_peso_kg": cambio_peso_kg,
        "objetivo_usuario": perfil["objetivo"],
    }