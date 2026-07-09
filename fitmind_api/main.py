"""
main.py
========
Punto de entrada principal de la API FitMind.

Arrancar con:
    uvicorn main:app --reload --port 8000

O en producción:
    uvicorn main:app --host 0.0.0.0 --port 8000 --workers 4

Puertos del ecosistema:
    :8000 → FitMind API  (este archivo)
    :8001 → FitMind IA   (microservicio de inteligencia artificial)
"""

from contextlib import asynccontextmanager

import httpx
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.core.database import close_pool, init_pool
from app.core.security import get_current_user
from app.routers.routers import (
    auth_router,
    chat_router,
    dashboard_router,
    exercise_router,
    nutrition_router,
    plans_router,
    trainer_router,
    users_router,
    weight_router,
)
from app.schemas.schemas import ChatRequest, ChatResponse


# ──────────────────────────────────────────────────────────────────────────────
# LIFESPAN — Inicialización y cierre de recursos
# ──────────────────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Gestiona el ciclo de vida de la aplicación.

    STARTUP (al arrancar):
      1. Abre el pool de conexiones a PostgreSQL (2-10 conexiones async)
         para que estén listas antes del primer request.

    SHUTDOWN (al apagar con Ctrl+C o señal de sistema):
      1. Cierra el pool limpiamente — espera a que terminen las queries en curso.
    """
    print("🚀 Iniciando FitMind API...")

    # Crear el pool de conexiones async a PostgreSQL
    # Esto se ejecuta UNA SOLA VEZ al arrancar, no en cada request
    await init_pool()
    print("✅ Pool de conexiones PostgreSQL inicializado (2-10 conexiones).")
    print(f"🤖 Servicio de IA configurado en: {settings.ai_service_url}")
    print("💪 FitMind API lista en http://localhost:8000\n")

    yield  # La app corre aquí — todo lo de arriba es startup, todo lo de abajo es shutdown

    # Cerrar el pool al apagar
    await close_pool()
    print("👋 Pool PostgreSQL cerrado correctamente.")


# ──────────────────────────────────────────────────────────────────────────────
# INSTANCIA DE FASTAPI
# ──────────────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="FitMind API",
    description="""
## API REST del ecosistema FitMind 💪

### Módulos disponibles:
- **Autenticación**: Registro, login, renovación de tokens y logout
- **Perfil**: Ver y editar el perfil del usuario con condiciones médicas
- **Nutrición**: Registrar comidas, ver macros del día e historial calórico
- **Ejercicio**: Registrar entrenamientos y ver resúmenes del día
- **Peso**: Historial de pesadas para graficar el progreso
- **Dashboard**: Resumen completo del día (calorías, balance, TMB, alertas)
- **Planes**: Planes semanales alimentarios y de entrenamiento
- **Entrenador (B2B)**: Panel para nutriólogos y entrenadores físicos
- **Chat IA**: Conversación con el agente FitMind IA

### Autenticación:
Todos los endpoints (excepto `/auth/register` y `/auth/login`) requieren:
```
Authorization: Bearer <access_token>
```
""",
    version="1.0.0",
    lifespan=lifespan,
    # URLs de la documentación automática
    docs_url="/docs",        # Swagger UI interactivo
    redoc_url="/redoc",      # ReDoc (versión más limpia para leer)
    openapi_url="/openapi.json",  # Schema OpenAPI 3.0 en JSON
)


# ──────────────────────────────────────────────────────────────────────────────
# MIDDLEWARE — CORS
# ──────────────────────────────────────────────────────────────────────────────

# CORS permite que el frontend (en otro dominio/puerto) haga requests a esta API
app.add_middleware(
    CORSMiddleware,
    # En desarrollo: permite cualquier origen
    # En producción: cambiar a ["https://fitmind.app", "https://www.fitmind.app"]
    allow_origins=["*"] if not settings.is_production else ["https://fitmind.app"],
    allow_credentials=True,   # Permite enviar cookies y headers de autenticación
    allow_methods=["*"],      # GET, POST, PUT, DELETE, OPTIONS, etc.
    allow_headers=["*"],      # Authorization, Content-Type, etc.
)


# ──────────────────────────────────────────────────────────────────────────────
# MANEJADOR GLOBAL DE ERRORES
# ──────────────────────────────────────────────────────────────────────────────

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """
    Captura cualquier excepción no manejada y devuelve un JSON limpio.
    Evita que el servidor revele tracebacks internos al cliente.
    En producción, estos errores se deben loggear a un sistema externo.
    """
    # Re-lanzar HTTPException para que FastAPI la maneje normalmente
    if isinstance(exc, HTTPException):
        raise exc

    print(f"ERROR no manejado en {request.url}: {exc}")  # Log interno
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Error interno del servidor. El equipo ha sido notificado."},
    )


# ──────────────────────────────────────────────────────────────────────────────
# REGISTRO DE ROUTERS
# ──────────────────────────────────────────────────────────────────────────────

# Cada router agrupa endpoints relacionados con su prefijo
app.include_router(auth_router)        # /auth/...
app.include_router(users_router)       # /users/...
app.include_router(nutrition_router)   # /nutrition/...
app.include_router(exercise_router)    # /exercise/...
app.include_router(weight_router)      # /weight/...
app.include_router(dashboard_router)   # /dashboard/...
app.include_router(plans_router)       # /plans/...
app.include_router(trainer_router)     # /trainer/...
app.include_router(chat_router)        # /chat/...


# ──────────────────────────────────────────────────────────────────────────────
# ENDPOINT DE CHAT CON TOKEN COMPLETO (override del router)
# ──────────────────────────────────────────────────────────────────────────────
# El router de chat necesita acceder al token crudo para reenviarlo al servicio de IA.
# FastAPI no pasa el Request automáticamente en Depends, así que lo registramos aquí.

@app.post(
    "/chat",
    response_model=ChatResponse,
    tags=["Chat con IA FitMind"],
    summary="Enviar mensaje a la IA (endpoint principal)",
    description="""
Envía un mensaje al agente FitMind IA y recibe su respuesta.

Este endpoint actúa como proxy inteligente:
1. Valida tu JWT
2. Reenvía el mensaje al microservicio de IA con tu token
3. La IA usa tu token para identificarte y acceder a tus datos

**Ejemplos de mensajes:**
- "¿Qué me toca entrenar hoy?"
- "Comí 200g de pollo a la plancha"
- "¿Cuántas calorías llevo hoy?"
- "¿Cuánta proteína debo tomar para ganar músculo?"
- "Registra 3 series de sentadillas con 80kg"
""",
)
async def chat_proxy(
    body: ChatRequest,
    request: Request,                              # Request completo para extraer el token
    current_user: dict = Depends(get_current_user),  # Valida el JWT
):
    """
    Proxy principal del chat.

    Extrae el token del header Authorization y lo reenvía al microservicio
    de IA para que el agente pueda identificar al usuario y ejecutar
    funciones sobre sus datos (registrar comidas, ver rutina, etc.)
    """
    # Extraer el token del header Authorization: Bearer <token>
    auth_header = request.headers.get("Authorization", "")
    token = auth_header.replace("Bearer ", "").strip()

    if not token:
        raise HTTPException(status_code=401, detail="Token no encontrado en el request.")

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            # Reenviar al microservicio de IA con el token original del usuario
            ai_response = await client.post(
                f"{settings.ai_service_url}/chat",
                json={
                    "message": body.message,
                    "session_id": body.session_id,
                },
                headers={
                    "Authorization": f"Bearer {token}",  # El mismo token JWT del usuario
                    "Content-Type": "application/json",
                },
            )
            ai_response.raise_for_status()
            return ai_response.json()

    except httpx.TimeoutException:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="El servicio de IA tardó demasiado en responder. Intenta de nuevo.",
        )
    except httpx.HTTPStatusError as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Error del servicio de IA ({e.response.status_code}).",
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="El servicio de IA no está disponible. Intenta más tarde.",
        )


# ──────────────────────────────────────────────────────────────────────────────
# ENDPOINT DE CHAT POR VOZ (proxy multipart al microservicio de IA)
# ──────────────────────────────────────────────────────────────────────────────
# Igual que /chat de texto, pero reenvía un archivo de audio (multipart/form-data)
# en vez de JSON. FastAPI/httpx no permiten mezclar UploadFile con un router
# normal de forma limpia, así que se registra aquí igual que /chat.

@app.post(
    "/chat/voice",
    tags=["Chat con IA FitMind"],
    summary="Enviar un mensaje de voz a la IA",
    description="""
Sube un audio grabado en el navegador (webm, m4a, mp3, wav, ogg...) y la IA:
1. Lo transcribe con Whisper (en el microservicio de IA)
2. Procesa el texto transcrito exactamente igual que el chat de texto
3. Devuelve la transcripción + la respuesta del agente

Requiere el mismo JWT que el resto de los endpoints.
""",
)
async def chat_voice_proxy(
    request: Request,
    audio: UploadFile = File(..., description="Archivo de audio grabado"),
    session_id: str | None = Form(None),
    current_user: dict = Depends(get_current_user),
):
    """
    Proxy del chat de voz.

    Lee el audio recibido y lo reenvía como multipart/form-data al
    microservicio de IA (puerto 8001), junto con el JWT del usuario.
    """
    auth_header = request.headers.get("Authorization", "")
    token = auth_header.replace("Bearer ", "").strip()

    if not token:
        raise HTTPException(status_code=401, detail="Token no encontrado en el request.")

    audio_bytes = await audio.read()
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="El audio llegó vacío.")

    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            # Timeout más alto que el chat de texto: transcripción + LLM tardan más
            files = {
                "audio": (
                    audio.filename or "grabacion.webm",
                    audio_bytes,
                    audio.content_type or "audio/webm",
                )
            }
            data = {"session_id": session_id} if session_id else {}

            ai_response = await client.post(
                f"{settings.ai_service_url}/chat/voice",
                files=files,
                data=data,
                headers={"Authorization": f"Bearer {token}"},
            )
            ai_response.raise_for_status()
            return ai_response.json()

    except httpx.TimeoutException:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="El servicio de IA tardó demasiado en responder. Intenta de nuevo.",
        )
    except httpx.HTTPStatusError as e:
        # Reenviar el detalle original si el microservicio de IA devolvió uno
        # (ej. "Formato de audio no soportado", "No se detectó voz en el audio")
        try:
            detail = e.response.json().get("detail", f"Error del servicio de IA ({e.response.status_code}).")
        except Exception:
            detail = f"Error del servicio de IA ({e.response.status_code})."
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=detail)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="El servicio de IA no está disponible. Intenta más tarde.",
        )


# ──────────────────────────────────────────────────────────────────────────────
# HEALTH CHECK
# ──────────────────────────────────────────────────────────────────────────────

@app.get("/health", tags=["Sistema"], summary="Estado del servicio")
async def health():
    """
    Verifica que la API está corriendo.
    Útil para monitoreo, Docker healthchecks y balanceadores de carga.
    """
    return {
        "status": "ok",
        "service": "FitMind API",
        "version": "1.0.0",
        "docs": "/docs",
    }


@app.get("/", tags=["Sistema"], summary="Información de la API")
async def root():
    """Página raíz con información básica de la API."""
    return {
        "name": "FitMind API",
        "version": "1.0.0",
        "docs": "/docs",
        "redoc": "/redoc",
        "health": "/health",
    }