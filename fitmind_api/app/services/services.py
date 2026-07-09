"""
app/services/services.py
=========================
Capa de lógica de negocio de FitMind API.

Los Services orquestan los Repositories y aplican las reglas de negocio.
Los Routers llaman a los Services — nunca acceden directamente a la DB.

Arquitectura en capas:
  Router (HTTP) → Service (lógica) → Repository (SQL) → PostgreSQL

Por qué separar Services de Repositories:
  - Los Services pueden llamar a varios Repositories en una sola operación
  - Las validaciones de negocio están en un solo lugar
  - Los Repositories son reutilizables entre Services
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Optional

from fastapi import HTTPException, status

from app.core.security import (
    hash_password,
    verify_password,
    create_access_token,
    create_refresh_token,
    hash_token,
)
from app.repositories import user_repo, fitness_repo, trainer_repo


# ══════════════════════════════════════════════════════════════════════════════
# AUTH SERVICE
# ══════════════════════════════════════════════════════════════════════════════

async def register_user(email: str, password: str, nombre: str, rol: str) -> dict:
    """
    Registra un nuevo usuario.

    Pasos:
      1. Verifica que el email no esté registrado (evitar duplicados)
      2. Hashea la contraseña con bcrypt
      3. Crea el usuario en la base de datos
      4. Genera access + refresh tokens
      5. Guarda el refresh token (hash) en la DB

    Args:
        email, password, nombre, rol: Datos del nuevo usuario.

    Returns:
        Dict con access_token, refresh_token, token_type y rol.

    Raises:
        HTTPException 409: Si el email ya está registrado.
    """
    # Paso 1: Verificar email único
    existing = await user_repo.get_user_by_email(email)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Este email ya está registrado. ¿Quieres iniciar sesión?",
        )

    # Paso 2: Hashear contraseña
    password_hash = hash_password(password)

    # Paso 3: Crear usuario en DB
    user = await user_repo.create_user(email, password_hash, nombre, rol)

    # Paso 4: Generar tokens
    access_token = create_access_token(str(user["id"]), user["rol"])
    refresh_token = create_refresh_token(str(user["id"]))

    # Paso 5: Guardar hash del refresh token
    expira_en = datetime.now(timezone.utc) + timedelta(days=7)
    await user_repo.save_refresh_token(str(user["id"]), hash_token(refresh_token), expira_en)

    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "rol": user["rol"],
    }


async def login_user(email: str, password: str) -> dict:
    """
    Autentica un usuario y devuelve tokens JWT.

    Pasos:
      1. Buscar el usuario por email
      2. Verificar la contraseña con bcrypt
      3. Generar nuevos tokens
      4. Guardar el hash del refresh token

    Raises:
        HTTPException 401: Si las credenciales son incorrectas.
        (No especificamos si fue email o contraseña — evita enumeration attacks)
    """
    user = await user_repo.get_user_by_email(email)

    # Verificamos usuario Y contraseña — mensaje genérico para no revelar si el email existe
    if not user or not verify_password(password, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email o contraseña incorrectos.",
        )

    access_token = create_access_token(str(user["id"]), user["rol"])
    refresh_token = create_refresh_token(str(user["id"]))

    expira_en = datetime.now(timezone.utc) + timedelta(days=7)
    await user_repo.save_refresh_token(str(user["id"]), hash_token(refresh_token), expira_en)

    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "rol": user["rol"],
    }


async def refresh_access_token(refresh_token: str) -> dict:
    """
    Renueva el access token usando un refresh token válido.

    Pasos:
      1. Buscar el hash del refresh token en la DB (válido + no revocado)
      2. Verificar la firma y expiración del JWT
      3. Generar nuevo access token
      4. NO cambiamos el refresh token (rolling refresh opcional aquí)

    Raises:
        HTTPException 401: Si el refresh token no es válido o está revocado.
    """
    from app.core.security import decode_token
    from jose import JWTError

    token_hash = hash_token(refresh_token)
    token_record = await user_repo.get_refresh_token(token_hash)

    if not token_record:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token inválido o expirado. Inicia sesión de nuevo.",
        )

    try:
        payload = decode_token(refresh_token)
        # Verificar que sea refresh token, no access token reutilizado
        if payload.get("type") != "refresh":
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token inválido.")
        user_id = payload.get("sub")
    except JWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token expirado.")

    # Obtener el perfil actualizado (rol puede haber cambiado)
    user = await user_repo.get_user_by_id(user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Usuario no encontrado.")

    new_access = create_access_token(str(user["id"]), user["rol"])
    return {"access_token": new_access, "token_type": "bearer"}


async def logout_user(refresh_token: str) -> None:
    """
    Revoca el refresh token del usuario (cierre de sesión).

    Aunque el access token siga válido 15 min, el usuario no podrá
    renovarlo cuando expire, forzando un nuevo login.

    Si el token no existe, no lanzamos error (idempotente).
    """
    token_hash = hash_token(refresh_token)
    await user_repo.revoke_refresh_token(token_hash)


# ══════════════════════════════════════════════════════════════════════════════
# USER SERVICE
# ══════════════════════════════════════════════════════════════════════════════

async def get_my_profile(user_id: str) -> dict:
    """
    Obtiene el perfil del usuario autenticado.

    Raises:
        HTTPException 404: Si el usuario no existe (raro, pero posible).
    """
    user = await user_repo.get_user_by_id(user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuario no encontrado.")
    return user


async def update_my_profile(user_id: str, fields: dict) -> dict:
    """
    Actualiza campos del perfil del usuario autenticado.

    Si el usuario actualiza condiciones médicas (HTA, DM2, etc.),
    los guardrails de la IA se actualizarán automáticamente en el
    próximo chat porque el agente lee el perfil en cada sesión.

    Args:
        user_id: UUID del usuario autenticado.
        fields:  Dict con los campos a actualizar (solo los que cambien).

    Returns:
        Perfil actualizado.
    """
    if not fields:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No se enviaron campos para actualizar.",
        )

    updated = await user_repo.update_user_profile(user_id, fields)
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuario no encontrado.")
    return updated


async def change_password(user_id: str, password_actual: str, password_nuevo: str) -> None:
    """
    Cambia la contraseña del usuario verificando la contraseña actual.

    Después de cambiar la contraseña, revocamos TODOS los refresh tokens
    activos del usuario para cerrar todas las sesiones abiertas.

    Raises:
        HTTPException 401: Si la contraseña actual es incorrecta.
    """
    user = await user_repo.get_user_by_id(user_id)
    if not user or not verify_password(password_actual, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="La contraseña actual es incorrecta.",
        )

    new_hash = hash_password(password_nuevo)
    await user_repo.update_password(user_id, new_hash)
    # Revocar todas las sesiones abiertas (el usuario tendrá que volver a loguearse)
    await user_repo.revoke_all_user_tokens(user_id)


# ══════════════════════════════════════════════════════════════════════════════
# NUTRITION SERVICE
# ══════════════════════════════════════════════════════════════════════════════

async def log_food(user_id: str, data: dict) -> dict:
    """
    Registra un alimento consumido con validación de calorías coherentes.

    Guardrail de coherencia: si las calorías son 0 para un alimento sólido
    con cantidad > 10g, rechazamos el registro para evitar errores.
    """
    calorias = data.get("calorias", 0)
    cantidad_g = data.get("cantidad_g", 0)

    if calorias == 0 and cantidad_g > 10:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Las calorías no pueden ser 0 para un alimento con cantidad mayor a 10g. Verifica el valor.",
        )

    return await fitness_repo.create_food_log(
        user_id=user_id,
        alimento=data["alimento"],
        cantidad_g=cantidad_g,
        calorias=calorias,
        proteinas_g=data.get("proteinas_g", 0),
        carbohidratos_g=data.get("carbohidratos_g", 0),
        grasas_g=data.get("grasas_g", 0),
        fecha=data.get("fecha", date.today()),
    )


async def get_food_day(user_id: str, fecha: date) -> dict:
    """Obtiene resumen nutricional y lista de comidas de un día."""
    summary = await fitness_repo.get_food_summary_by_date(user_id, fecha)
    comidas = await fitness_repo.get_food_logs_by_date(user_id, fecha)
    return {
        "fecha": fecha,
        "total_calorias": float(summary["total_calorias"]),
        "total_proteinas_g": float(summary["total_proteinas_g"]),
        "total_carbohidratos_g": float(summary["total_carbohidratos_g"]),
        "total_grasas_g": float(summary["total_grasas_g"]),
        "comidas": comidas,
    }


async def edit_food_log(user_id: str, log_id: str, nueva_cantidad_g: float) -> dict:
    """
    Actualiza la cantidad de un registro de comida.
    Recalcula las calorías proporcionalmente al cambio de cantidad.
    """
    existing = await fitness_repo.get_food_log_by_id(log_id, user_id)
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Registro no encontrado.")

    # Recalcular calorías proporcionalmente: nueva_cal = (kcal_original / cant_original) * nueva_cant
    factor = nueva_cantidad_g / float(existing["cantidad_g"])
    nuevas_calorias = round(float(existing["calorias"]) * factor, 2)

    updated = await fitness_repo.update_food_log(log_id, user_id, nueva_cantidad_g, nuevas_calorias)
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No se pudo actualizar.")
    return updated


async def remove_food_log(user_id: str, log_id: str) -> None:
    """Elimina un registro de comida verificando propiedad."""
    deleted = await fitness_repo.delete_food_log(log_id, user_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Registro no encontrado.")


# ══════════════════════════════════════════════════════════════════════════════
# EXERCISE SERVICE
# ══════════════════════════════════════════════════════════════════════════════

async def log_exercise(user_id: str, data: dict) -> dict:
    """Registra un ejercicio realizado."""
    return await fitness_repo.create_exercise_log(
        user_id=user_id,
        ejercicio=data["ejercicio"],
        series=data.get("series", 0),
        repeticiones=data.get("repeticiones", 0),
        duracion_min=data.get("duracion_min", 0.0),
        calorias_quemadas=data.get("calorias_quemadas", 0.0),
        fecha=data.get("fecha", date.today()),
    )


async def get_exercise_day(user_id: str, fecha: date) -> dict:
    """Obtiene resumen y lista de ejercicios de un día."""
    summary = await fitness_repo.get_exercise_summary_by_date(user_id, fecha)
    ejercicios = await fitness_repo.get_exercise_logs_by_date(user_id, fecha)
    return {
        "fecha": fecha,
        "total_calorias_quemadas": float(summary["total_calorias_quemadas"]),
        "ejercicios": ejercicios,
    }


async def remove_exercise_log(user_id: str, log_id: str) -> None:
    """Elimina un registro de ejercicio verificando propiedad."""
    deleted = await fitness_repo.delete_exercise_log(log_id, user_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Registro no encontrado.")


# ══════════════════════════════════════════════════════════════════════════════
# WEIGHT SERVICE
# ══════════════════════════════════════════════════════════════════════════════

async def log_weight(user_id: str, peso_kg: float, fecha: date) -> dict:
    """
    Registra el peso y actualiza el campo peso_kg del perfil del usuario.
    El perfil siempre refleja el último peso registrado.
    """
    entry = await fitness_repo.create_weight_log(user_id, peso_kg, fecha)
    # Actualizar perfil para que la IA siempre tenga el peso actual
    await user_repo.update_user_profile(user_id, {"peso_kg": peso_kg})
    return entry


# ══════════════════════════════════════════════════════════════════════════════
# DASHBOARD SERVICE
# ══════════════════════════════════════════════════════════════════════════════

async def get_dashboard(user_id: str) -> dict:
    """
    Construye el resumen del día para la pantalla principal.

    Hace varias queries en paralelo para minimizar la latencia total.
    (asyncio.gather ejecuta todas las coroutines simultáneamente)
    """
    import asyncio

    hoy = date.today()
    user = await user_repo.get_user_by_id(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado.")

    # Ejecutar queries en paralelo (no secuencial) para mayor velocidad
    food_summary, exercise_summary, alerta_meseta = await asyncio.gather(
        fitness_repo.get_food_summary_by_date(user_id, hoy),
        fitness_repo.get_exercise_summary_by_date(user_id, hoy),
        fitness_repo.check_weight_plateau(user_id),
    )

    # Calcular TMB con Mifflin-St Jeor
    peso = float(user.get("peso_kg") or 70)
    altura = float(user.get("altura_cm") or 170)
    edad = int(user.get("edad") or 30)
    sexo = user.get("sexo") or "masculino"

    if sexo == "femenino":
        tmb = (10 * peso) + (6.25 * altura) - (5 * edad) - 161
    else:
        tmb = (10 * peso) + (6.25 * altura) - (5 * edad) + 5

    # Guardrail hipotiroidismo: reducir TMB 15%
    if user.get("tiene_hipotiroidismo"):
        tmb *= 0.85

    cal_consumidas = float(food_summary["total_calorias"])
    cal_quemadas = float(exercise_summary["total_calorias_quemadas"])

    return {
        "fecha": hoy,
        "calorias_consumidas": round(cal_consumidas, 1),
        "proteinas_g": round(float(food_summary["total_proteinas_g"]), 1),
        "carbohidratos_g": round(float(food_summary["total_carbohidratos_g"]), 1),
        "grasas_g": round(float(food_summary["total_grasas_g"]), 1),
        "calorias_quemadas": round(cal_quemadas, 1),
        "ejercicios_registrados": int(exercise_summary["total_ejercicios"]),
        "balance_calorico": round(cal_consumidas - cal_quemadas, 1),
        "tmb_estimada": round(tmb, 1),
        "objetivo": user.get("objetivo"),
        "alerta_meseta": alerta_meseta,
    }


# ══════════════════════════════════════════════════════════════════════════════
# TRAINER SERVICE
# ══════════════════════════════════════════════════════════════════════════════

async def get_my_clients(trainer_id: str) -> list[dict]:
    """Devuelve la lista de clientes activos del entrenador con adherencia."""
    clients = await trainer_repo.get_trainer_clients(trainer_id)

    # Agregar adherencia a cada cliente
    for client in clients:
        client["dias_con_registro_ultimo_mes"] = await trainer_repo.get_client_adherence(
            str(client["id"]), dias=30
        )

    return clients


async def get_client_detail(trainer_id: str, client_id: str) -> dict:
    """
    Devuelve el detalle completo de un cliente.

    Verifica primero que el cliente pertenezca al entrenador (seguridad).
    """
    # SEGURIDAD: verificar que el cliente pertenece al entrenador
    if not await trainer_repo.is_client_of_trainer(trainer_id, client_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No tienes acceso a este cliente.",
        )

    import asyncio
    hoy = date.today()

    # Obtener datos en paralelo
    perfil, food_summary, exercise_summary, plan_ali, plan_ent, ultimo_peso, adherencia = (
        await asyncio.gather(
            user_repo.get_user_by_id(client_id),
            fitness_repo.get_food_summary_by_date(client_id, hoy),
            fitness_repo.get_exercise_summary_by_date(client_id, hoy),
            fitness_repo.get_active_plan(client_id, "alimentario"),
            fitness_repo.get_active_plan(client_id, "entrenamiento"),
            fitness_repo.get_last_weight(client_id),
            trainer_repo.get_client_adherence(client_id, dias=30),
        )
    )

    if not perfil:
        raise HTTPException(status_code=404, detail="Cliente no encontrado.")

    return {
        "perfil": perfil,
        "calorias_hoy": float(food_summary["total_calorias"]),
        "ejercicios_hoy": int(exercise_summary["total_ejercicios"]),
        "plan_alimentario_activo": plan_ali,
        "plan_entrenamiento_activo": plan_ent,
        "ultimo_peso": ultimo_peso,
        "adherencia_porcentaje": adherencia,
    }


async def assign_plan_to_client(
    trainer_id: str,
    client_id: str,
    tipo: str,
    contenido,
    titulo: Optional[str],
) -> dict:
    """
    El entrenador asigna un plan a un cliente.
    Verifica que el cliente pertenezca al entrenador antes de asignar.
    """
    if not await trainer_repo.is_client_of_trainer(trainer_id, client_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No tienes acceso a este cliente.",
        )

    return await fitness_repo.create_weekly_plan(
        user_id=client_id,
        tipo=tipo,
        contenido=contenido,
        titulo=titulo,
        assigned_by=trainer_id,  # Registramos quién asignó el plan
    )


async def unlink_my_client(trainer_id: str, client_id: str) -> None:
    """Desvincula un cliente del entrenador."""
    if not await trainer_repo.is_client_of_trainer(trainer_id, client_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Este cliente no está vinculado a ti.",
        )
    await trainer_repo.unlink_client(trainer_id, client_id)
