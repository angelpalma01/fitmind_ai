"""
app/routers/routers.py
=======================
Todos los endpoints de la API FitMind organizados por módulo.

Cada router agrupa endpoints relacionados con un prefijo y tag.
Los tags aparecen en la documentación Swagger /docs para organizar visualmente.

Patrón de cada endpoint:
  1. Recibe el request (body validado por Pydantic)
  2. Extrae el user_id del JWT (Depends(get_current_user))
  3. Llama al Service correspondiente
  4. Devuelve el resultado con el schema de respuesta

Los errores los lanza el Service con HTTPException.
FastAPI los captura y devuelve el JSON de error automáticamente.
"""

from __future__ import annotations

from datetime import date
from typing import Optional

import httpx                               # Cliente HTTP async para llamar al microservicio IA
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.core.config import settings
from app.core.security import get_current_user, require_trainer
from app.schemas.schemas import (
    RegisterRequest, LoginRequest, TokenResponse, RefreshRequest,
    LogoutRequest, MessageResponse,
    ProfileUpdate, UserOut, ChangePasswordRequest,
    FoodLogCreate, FoodLogUpdate, FoodLogOut, FoodLogSummary,
    ExerciseLogCreate, ExerciseLogOut, ExerciseDaySummary,
    WeightLogCreate, WeightLogOut,
    DashboardOut, HistorialDia,
    WeeklyPlanCreate, WeeklyPlanOut,
    InviteCodeOut, UseInviteCodeRequest, ClientOut, AssignPlanRequest, ClientDetailOut,
    ChatSessionOut,
)
from app.services import services
from app.repositories import trainer_repo, fitness_repo


# ══════════════════════════════════════════════════════════════════════════════
# AUTH — Registro, login, refresh y logout
# ══════════════════════════════════════════════════════════════════════════════

auth_router = APIRouter(prefix="/auth", tags=["Autenticación"])


@auth_router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar nuevo usuario",
    description="Crea una cuenta nueva y devuelve tokens JWT. El `rol` puede ser 'usuario' o 'entrenador'.",
)
async def register(body: RegisterRequest):
    """
    Registra un nuevo usuario en FitMind.
    Devuelve access_token + refresh_token listos para usar.
    """
    return await services.register_user(
        email=body.email,
        password=body.password,
        nombre=body.nombre,
        rol=body.rol,
    )


@auth_router.post(
    "/login",
    response_model=TokenResponse,
    summary="Iniciar sesión",
    description="Autentica al usuario con email y contraseña. Devuelve access_token (15 min) y refresh_token (7 días).",
)
async def login(body: LoginRequest):
    """
    Inicia sesión y devuelve los tokens JWT.
    El frontend debe guardar el refresh_token de forma segura (httpOnly cookie o storage).
    """
    return await services.login_user(body.email, body.password)


@auth_router.post(
    "/refresh",
    response_model=dict,
    summary="Renovar access token",
    description="Usa el refresh_token para obtener un nuevo access_token sin hacer login de nuevo.",
)
async def refresh(body: RefreshRequest):
    """
    Renueva el access token cuando expira (cada 15 minutos).
    El frontend debe llamar este endpoint automáticamente al recibir 401.
    """
    return await services.refresh_access_token(body.refresh_token)


@auth_router.post(
    "/logout",
    response_model=MessageResponse,
    summary="Cerrar sesión",
    description="Revoca el refresh_token. El access_token sigue válido hasta que expire (máx 15 min).",
)
async def logout(body: LogoutRequest):
    """
    Cierra la sesión revocando el refresh token.
    El access token expirará solo, no se puede invalidar (por diseño de JWT).
    """
    await services.logout_user(body.refresh_token)
    return {"message": "Sesión cerrada correctamente."}


# ══════════════════════════════════════════════════════════════════════════════
# USERS — Perfil del usuario autenticado
# ══════════════════════════════════════════════════════════════════════════════

users_router = APIRouter(prefix="/users", tags=["Perfil de usuario"])


@users_router.get(
    "/me",
    response_model=UserOut,
    summary="Ver mi perfil",
    description="Devuelve el perfil completo del usuario autenticado incluyendo condiciones médicas.",
)
async def get_me(current_user: dict = Depends(get_current_user)):
    """Obtiene el perfil del usuario autenticado."""
    return await services.get_my_profile(current_user["user_id"])


@users_router.put(
    "/me",
    response_model=UserOut,
    summary="Actualizar mi perfil",
    description="Actualiza datos del perfil. Solo se modifican los campos enviados. Al cambiar condiciones médicas, los guardrails de la IA se actualizan automáticamente.",
)
async def update_me(
    body: ProfileUpdate,
    current_user: dict = Depends(get_current_user),
):
    """
    Actualiza los campos del perfil enviados en el body.
    Los campos no enviados permanecen sin cambios.
    """
    # Convertir el schema a dict, excluyendo los campos que son None (no enviados)
    fields = body.model_dump(exclude_none=True)
    return await services.update_my_profile(current_user["user_id"], fields)


@users_router.post(
    "/me/change-password",
    response_model=MessageResponse,
    summary="Cambiar contraseña",
    description="Cambia la contraseña. Requiere la contraseña actual. Cierra todas las sesiones abiertas.",
)
async def change_password(
    body: ChangePasswordRequest,
    current_user: dict = Depends(get_current_user),
):
    """Cambia la contraseña y revoca todos los refresh tokens del usuario."""
    await services.change_password(
        current_user["user_id"],
        body.password_actual,
        body.password_nuevo,
    )
    return {"message": "Contraseña actualizada. Por seguridad, inicia sesión de nuevo."}


# ══════════════════════════════════════════════════════════════════════════════
# NUTRITION — Registro de comidas
# ══════════════════════════════════════════════════════════════════════════════

nutrition_router = APIRouter(prefix="/nutrition", tags=["Nutrición"])


@nutrition_router.post(
    "/food",
    response_model=FoodLogOut,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar alimento",
    description="Registra un alimento consumido. Si no se envía `fecha`, usa la fecha actual.",
)
async def create_food_log(
    body: FoodLogCreate,
    current_user: dict = Depends(get_current_user),
):
    """Registra un alimento en el log diario del usuario."""
    return await services.log_food(current_user["user_id"], body.model_dump())


@nutrition_router.get(
    "/food/today",
    response_model=FoodLogSummary,
    summary="Ver comidas de hoy",
    description="Devuelve la lista de alimentos registrados hoy y los totales de macronutrientes.",
)
async def get_food_today(current_user: dict = Depends(get_current_user)):
    """Obtiene el resumen nutricional del día actual."""
    return await services.get_food_day(current_user["user_id"], date.today())


@nutrition_router.get(
    "/food",
    response_model=FoodLogSummary,
    summary="Ver comidas por fecha",
    description="Devuelve los alimentos registrados en una fecha específica. Formato: YYYY-MM-DD",
)
async def get_food_by_date(
    fecha: date = Query(description="Fecha a consultar (YYYY-MM-DD)"),
    current_user: dict = Depends(get_current_user),
):
    """Obtiene el resumen nutricional de una fecha específica."""
    return await services.get_food_day(current_user["user_id"], fecha)


@nutrition_router.put(
    "/food/{log_id}",
    response_model=FoodLogOut,
    summary="Editar registro de comida",
    description="Actualiza la cantidad de un alimento. Las calorías se recalculan proporcionalmente.",
)
async def update_food_log(
    log_id: str,
    body: FoodLogUpdate,
    current_user: dict = Depends(get_current_user),
):
    """Actualiza la cantidad de un registro de comida existente."""
    return await services.edit_food_log(current_user["user_id"], log_id, body.cantidad_g)


@nutrition_router.delete(
    "/food/{log_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eliminar registro de comida",
    description="Elimina un alimento del log. Solo el dueño puede eliminarlo.",
)
async def delete_food_log(
    log_id: str,
    current_user: dict = Depends(get_current_user),
):
    """Elimina un registro de comida del log diario."""
    await services.remove_food_log(current_user["user_id"], log_id)


@nutrition_router.get(
    "/history",
    response_model=list[HistorialDia],
    summary="Historial de calorías",
    description="Resumen de calorías consumidas y quemadas de los últimos N días (máx 30).",
)
async def get_nutrition_history(
    dias: int = Query(default=7, ge=1, le=30, description="Número de días a consultar"),
    current_user: dict = Depends(get_current_user),
):
    """Devuelve el resumen diario de los últimos N días."""
    historial = await fitness_repo.get_food_history(current_user["user_id"], dias)
    return [{"fecha": r["fecha"], "calorias_consumidas": float(r["total_calorias"]), "calorias_quemadas": 0.0, "balance": 0.0} for r in historial]


# ══════════════════════════════════════════════════════════════════════════════
# EXERCISE — Registro de entrenamiento
# ══════════════════════════════════════════════════════════════════════════════

exercise_router = APIRouter(prefix="/exercise", tags=["Ejercicio"])


@exercise_router.post(
    "/",
    response_model=ExerciseLogOut,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar ejercicio",
    description="Registra un ejercicio realizado. Para fuerza: series + reps. Para cardio: duración en minutos.",
)
async def create_exercise_log(
    body: ExerciseLogCreate,
    current_user: dict = Depends(get_current_user),
):
    """Registra un ejercicio en el log diario."""
    return await services.log_exercise(current_user["user_id"], body.model_dump())


@exercise_router.get(
    "/today",
    response_model=ExerciseDaySummary,
    summary="Ver ejercicios de hoy",
    description="Devuelve los ejercicios registrados hoy y el total de calorías quemadas.",
)
async def get_exercises_today(current_user: dict = Depends(get_current_user)):
    """Obtiene el resumen de ejercicios del día actual."""
    return await services.get_exercise_day(current_user["user_id"], date.today())


@exercise_router.get(
    "/",
    response_model=ExerciseDaySummary,
    summary="Ver ejercicios por fecha",
    description="Devuelve los ejercicios registrados en una fecha específica.",
)
async def get_exercises_by_date(
    fecha: date = Query(description="Fecha a consultar (YYYY-MM-DD)"),
    current_user: dict = Depends(get_current_user),
):
    """Obtiene el resumen de ejercicios de una fecha específica."""
    return await services.get_exercise_day(current_user["user_id"], fecha)


@exercise_router.delete(
    "/{log_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eliminar registro de ejercicio",
    description="Elimina un ejercicio del log. Solo el dueño puede eliminarlo.",
)
async def delete_exercise_log(
    log_id: str,
    current_user: dict = Depends(get_current_user),
):
    """Elimina un registro de ejercicio."""
    await services.remove_exercise_log(current_user["user_id"], log_id)


# ══════════════════════════════════════════════════════════════════════════════
# WEIGHT — Historial de peso
# ══════════════════════════════════════════════════════════════════════════════

weight_router = APIRouter(prefix="/weight", tags=["Historial de peso"])


@weight_router.post(
    "/",
    response_model=WeightLogOut,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar peso",
    description="Agrega una nueva entrada al historial de peso. También actualiza el peso del perfil.",
)
async def create_weight_log(
    body: WeightLogCreate,
    current_user: dict = Depends(get_current_user),
):
    """Registra el peso actual y actualiza el perfil del usuario."""
    return await services.log_weight(current_user["user_id"], body.peso_kg, body.fecha or date.today())


@weight_router.get(
    "/history",
    response_model=list[WeightLogOut],
    summary="Historial de peso",
    description="Devuelve el historial de pesadas de los últimos N días para graficar el progreso.",
)
async def get_weight_history(
    dias: int = Query(default=30, ge=1, le=365),
    current_user: dict = Depends(get_current_user),
):
    """Devuelve el historial de peso del usuario."""
    return await fitness_repo.get_weight_history(current_user["user_id"], dias)


# ══════════════════════════════════════════════════════════════════════════════
# DASHBOARD — Resumen general del día
# ══════════════════════════════════════════════════════════════════════════════

dashboard_router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@dashboard_router.get(
    "/",
    response_model=DashboardOut,
    summary="Dashboard del día",
    description="Resumen completo del día: calorías consumidas, quemadas, balance, TMB y alertas.",
)
async def get_dashboard(current_user: dict = Depends(get_current_user)):
    """
    Pantalla principal del usuario.
    Incluye alerta de meseta si lleva 14 días sin cambio de peso.
    """
    return await services.get_dashboard(current_user["user_id"])


# ══════════════════════════════════════════════════════════════════════════════
# PLANS — Planes semanales
# ══════════════════════════════════════════════════════════════════════════════

plans_router = APIRouter(prefix="/plans", tags=["Planes semanales"])


@plans_router.post(
    "/",
    response_model=WeeklyPlanOut,
    status_code=status.HTTP_201_CREATED,
    summary="Crear plan semanal",
    description="Crea un plan alimentario o de entrenamiento. Desactiva automáticamente el plan anterior del mismo tipo.",
)
async def create_plan(
    body: WeeklyPlanCreate,
    current_user: dict = Depends(get_current_user),
):
    """Crea un plan semanal para el usuario autenticado."""
    return await fitness_repo.create_weekly_plan(
        user_id=current_user["user_id"],
        tipo=body.tipo,
        contenido=body.contenido,
        titulo=body.titulo,
        assigned_by=None,  # Autoasignado (no viene de un entrenador)
    )


@plans_router.get(
    "/active/{tipo}",
    response_model=Optional[WeeklyPlanOut],
    summary="Ver plan activo",
    description="Devuelve el plan activo del usuario. `tipo` puede ser 'alimentario' o 'entrenamiento'.",
)
async def get_active_plan(
    tipo: str,
    current_user: dict = Depends(get_current_user),
):
    """Obtiene el plan activo del usuario por tipo."""
    if tipo not in ("alimentario", "entrenamiento"):
        raise HTTPException(status_code=400, detail="Tipo debe ser 'alimentario' o 'entrenamiento'.")
    return await fitness_repo.get_active_plan(current_user["user_id"], tipo)


@plans_router.get(
    "/",
    response_model=list[WeeklyPlanOut],
    summary="Ver todos los planes",
    description="Devuelve el historial completo de planes del usuario (activos e inactivos).",
)
async def get_all_plans(current_user: dict = Depends(get_current_user)):
    """Lista todos los planes del usuario."""
    return await fitness_repo.get_all_plans(current_user["user_id"])


# ══════════════════════════════════════════════════════════════════════════════
# TRAINER — Módulo B2B del entrenador
# ══════════════════════════════════════════════════════════════════════════════

trainer_router = APIRouter(prefix="/trainer", tags=["Panel del entrenador (B2B)"])


@trainer_router.post(
    "/invite",
    response_model=InviteCodeOut,
    status_code=status.HTTP_201_CREATED,
    summary="Generar código de invitación",
    description="Genera un código único (válido 48h) para vincular a un nuevo cliente.",
)
async def create_invite(trainer: dict = Depends(require_trainer)):
    """
    El entrenador genera un código para compartir con su cliente.
    El cliente usa ese código en POST /trainer/join para vincularse.
    """
    return await trainer_repo.create_invite_code(trainer["user_id"])


@trainer_router.post(
    "/join",
    response_model=MessageResponse,
    summary="Unirse a un entrenador",
    description="El usuario ingresa el código de invitación para vincularse con su entrenador.",
)
async def join_trainer(
    body: UseInviteCodeRequest,
    current_user: dict = Depends(get_current_user),
):
    """
    El usuario acepta la invitación del entrenador.
    Solo usuarios con rol 'usuario' pueden unirse (no otro entrenador).
    """
    if current_user["rol"] == "entrenador":
        raise HTTPException(status_code=400, detail="Los entrenadores no pueden vincularse a otro entrenador.")

    result = await trainer_repo.use_invite_code(body.codigo, current_user["user_id"])
    if not result:
        raise HTTPException(status_code=404, detail="Código inválido, ya usado o expirado.")

    return {"message": "¡Te vinculaste con tu entrenador correctamente!"}


@trainer_router.get(
    "/clients",
    response_model=list[ClientOut],
    summary="Ver mis clientes",
    description="Lista todos los clientes activos del entrenador con su porcentaje de adherencia.",
)
async def get_clients(trainer: dict = Depends(require_trainer)):
    """Devuelve la lista de clientes del entrenador."""
    return await services.get_my_clients(trainer["user_id"])


@trainer_router.get(
    "/clients/{client_id}",
    response_model=ClientDetailOut,
    summary="Detalle de un cliente",
    description="Perfil completo del cliente + resumen del día + planes activos + adherencia.",
)
async def get_client_detail(
    client_id: str,
    trainer: dict = Depends(require_trainer),
):
    """Detalle completo de un cliente específico del entrenador."""
    return await services.get_client_detail(trainer["user_id"], client_id)


@trainer_router.get(
    "/clients/{client_id}/nutrition",
    summary="Ver nutrición de un cliente",
    description="Accede al registro de comidas de un cliente. Solo el entrenador vinculado puede verlo.",
)
async def get_client_nutrition(
    client_id: str,
    fecha: date = Query(default=None, description="Fecha a consultar. Default: hoy."),
    trainer: dict = Depends(require_trainer),
):
    """Ve el log de comidas de un cliente."""
    # SEGURIDAD: verificar que el cliente pertenece al entrenador
    if not await trainer_repo.is_client_of_trainer(trainer["user_id"], client_id):
        raise HTTPException(status_code=403, detail="No tienes acceso a este cliente.")

    target_date = fecha or date.today()
    return await services.get_food_day(client_id, target_date)


@trainer_router.get(
    "/clients/{client_id}/exercise",
    summary="Ver ejercicios de un cliente",
    description="Accede al registro de ejercicios de un cliente.",
)
async def get_client_exercise(
    client_id: str,
    fecha: date = Query(default=None),
    trainer: dict = Depends(require_trainer),
):
    """Ve los ejercicios registrados por un cliente."""
    if not await trainer_repo.is_client_of_trainer(trainer["user_id"], client_id):
        raise HTTPException(status_code=403, detail="No tienes acceso a este cliente.")

    return await services.get_exercise_day(client_id, fecha or date.today())


@trainer_router.post(
    "/clients/{client_id}/plans",
    response_model=WeeklyPlanOut,
    status_code=status.HTTP_201_CREATED,
    summary="Asignar plan a cliente",
    description="El entrenador asigna un plan alimentario o de entrenamiento a uno de sus clientes.",
)
async def assign_plan(
    client_id: str,
    body: AssignPlanRequest,
    trainer: dict = Depends(require_trainer),
):
    """Asigna un plan semanal al cliente especificado."""
    return await services.assign_plan_to_client(
        trainer_id=trainer["user_id"],
        client_id=client_id,
        tipo=body.tipo,
        contenido=body.contenido,
        titulo=body.titulo,
    )


@trainer_router.delete(
    "/clients/{client_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Desvincular cliente",
    description="Desvincula a un cliente del entrenador. Los datos del cliente se conservan.",
)
async def unlink_client(
    client_id: str,
    trainer: dict = Depends(require_trainer),
):
    """Desvincula un cliente del entrenador."""
    await services.unlink_my_client(trainer["user_id"], client_id)


# ══════════════════════════════════════════════════════════════════════════════
# CHAT — Proxy al microservicio de IA
# ══════════════════════════════════════════════════════════════════════════════

chat_router = APIRouter(prefix="/chat", tags=["Chat con IA FitMind"])

# NOTA: el envío de mensajes de texto (POST /chat) y de voz (POST /chat/voice)
# se implementan directamente en main.py, porque necesitan acceder al Request
# crudo para extraer el JWT y reenviarlo tal cual al microservicio de IA.
# Aquí solo quedan los endpoints que SÍ pueden resolverse con Depends normal.


@chat_router.get(
    "/sessions",
    response_model=list[ChatSessionOut],
    summary="Listar sesiones de chat",
    description="Devuelve el historial de conversaciones del usuario, ordenadas por más reciente.",
)
async def get_chat_sessions(request: Request, current_user: dict = Depends(get_current_user)):
    """
    Lista las sesiones de chat del usuario desde el microservicio de IA.
    El frontend puede mostrar un historial de conversaciones.
    """
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(
                f"{settings.ai_service_url}/chat/sessions",
                # El microservicio de IA valida con JWT (Authorization: Bearer),
                # NO con un header x-user-id — hay que reenviar el token tal cual.
                headers={"Authorization": request.headers.get("Authorization", "")},
            )
            response.raise_for_status()
            data = response.json()
            return data.get("sessions", [])
    except Exception:
        return []  # Si la IA no responde, devolvemos lista vacía (no rompemos la app)


@chat_router.delete(
    "/sessions/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eliminar sesión de chat",
    description="Elimina una conversación y todos sus mensajes del historial.",
)
async def delete_chat_session(
    session_id: str,
    request: Request,
    current_user: dict = Depends(get_current_user),
):
    """Elimina una sesión de chat del microservicio de IA."""
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.delete(
                f"{settings.ai_service_url}/chat/sessions/{session_id}",
                # Igual que en get_chat_sessions: reenviar el JWT, no un x-user-id
                headers={"Authorization": request.headers.get("Authorization", "")},
            )
            if response.status_code == 404:
                raise HTTPException(status_code=404, detail="Sesión no encontrada.")
            response.raise_for_status()  # 401/500 del microservicio deben propagarse, no fingir éxito
    except HTTPException:
        raise
    except httpx.HTTPStatusError:
        raise HTTPException(status_code=502, detail="Error del servicio de IA al eliminar la sesión.")
    except Exception:
        raise HTTPException(status_code=503, detail="Servicio de IA no disponible.")