"""
app/repositories/fitness_repo.py
=================================
Capa de acceso a datos para las tablas de fitness:
  - food_logs        (registro de comidas)
  - exercise_logs    (registro de ejercicios)
  - weight_logs      (historial de peso)
  - weekly_plans     (planes asignados o creados)

Todas las funciones son async y usan placeholders parametrizados ($1, $2...)
para prevenir inyección SQL.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Optional
from uuid import UUID

from app.core.database import get_conn


# ══════════════════════════════════════════════════════════════════════════════
# FOOD LOGS — Registro de comidas
# ══════════════════════════════════════════════════════════════════════════════

async def create_food_log(
    user_id: str,
    alimento: str,
    cantidad_g: float,
    calorias: float,
    proteinas_g: float,
    carbohidratos_g: float,
    grasas_g: float,
    fecha: date,
) -> dict:
    """
    Inserta un registro de comida en food_logs.
    La hora se toma automáticamente de CURRENT_TIME en PostgreSQL.
    """
    async with get_conn() as conn:
        row = await conn.fetchrow(
            """
            INSERT INTO food_logs
                (user_id, alimento, cantidad_g, calorias,
                 proteinas_g, carbohidratos_g, grasas_g, fecha)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
            RETURNING *, hora::text AS hora_str
            """,
            user_id, alimento, cantidad_g, calorias,
            proteinas_g, carbohidratos_g, grasas_g, fecha,
        )
    return dict(row)


async def get_food_logs_by_date(user_id: str, fecha: date) -> list[dict]:
    """
    Devuelve todos los alimentos registrados por el usuario en una fecha.
    Ordenados por hora (primero el desayuno, último la cena).
    """
    async with get_conn() as conn:
        rows = await conn.fetch(
            """
            SELECT *, hora::text AS hora_str
            FROM food_logs
            WHERE user_id = $1 AND fecha = $2
            ORDER BY hora
            """,
            user_id, fecha,
        )
    return [dict(r) for r in rows]


async def get_food_log_by_id(log_id: str, user_id: str) -> Optional[dict]:
    """
    Busca un registro de comida por ID, validando que pertenezca al usuario.
    La validación de user_id en el WHERE previene que un usuario vea datos de otro.
    """
    async with get_conn() as conn:
        row = await conn.fetchrow(
            "SELECT *, hora::text AS hora_str FROM food_logs WHERE id = $1 AND user_id = $2",
            log_id, user_id,
        )
    return dict(row) if row else None


async def update_food_log(log_id: str, user_id: str, nueva_cantidad_g: float, nuevas_calorias: float) -> Optional[dict]:
    """
    Actualiza cantidad y calorías de un registro de comida.
    Solo el dueño puede modificarlo (user_id en el WHERE).
    """
    async with get_conn() as conn:
        row = await conn.fetchrow(
            """
            UPDATE food_logs
            SET cantidad_g = $1, calorias = $2
            WHERE id = $3 AND user_id = $4
            RETURNING *, hora::text AS hora_str
            """,
            nueva_cantidad_g, nuevas_calorias, log_id, user_id,
        )
    return dict(row) if row else None


async def delete_food_log(log_id: str, user_id: str) -> bool:
    """
    Elimina un registro de comida. Solo el dueño puede eliminarlo.
    Devuelve True si se eliminó, False si no existía o no pertenece al usuario.
    """
    async with get_conn() as conn:
        result = await conn.execute(
            "DELETE FROM food_logs WHERE id = $1 AND user_id = $2",
            log_id, user_id,
        )
    return result == "DELETE 1"


async def get_food_summary_by_date(user_id: str, fecha: date) -> dict:
    """
    Calcula los totales de macronutrientes de un día con una sola query agregada.
    SUM con COALESCE(..., 0) devuelve 0 en lugar de NULL si no hay registros.
    """
    async with get_conn() as conn:
        row = await conn.fetchrow(
            """
            SELECT
                COALESCE(SUM(calorias), 0)        AS total_calorias,
                COALESCE(SUM(proteinas_g), 0)     AS total_proteinas_g,
                COALESCE(SUM(carbohidratos_g), 0) AS total_carbohidratos_g,
                COALESCE(SUM(grasas_g), 0)        AS total_grasas_g
            FROM food_logs
            WHERE user_id = $1 AND fecha = $2
            """,
            user_id, fecha,
        )
    return dict(row)


async def get_food_history(user_id: str, dias: int = 7) -> list[dict]:
    """
    Devuelve el resumen diario de calorías consumidas en los últimos N días.
    Usa GROUP BY fecha para agregar todos los alimentos de cada día.
    """
    fecha_inicio = date.today() - timedelta(days=dias - 1)
    async with get_conn() as conn:
        rows = await conn.fetch(
            """
            SELECT
                fecha,
                COALESCE(SUM(calorias), 0) AS total_calorias
            FROM food_logs
            WHERE user_id = $1 AND fecha >= $2
            GROUP BY fecha
            ORDER BY fecha DESC
            """,
            user_id, fecha_inicio,
        )
    return [dict(r) for r in rows]


# ══════════════════════════════════════════════════════════════════════════════
# EXERCISE LOGS — Registro de ejercicios
# ══════════════════════════════════════════════════════════════════════════════

async def create_exercise_log(
    user_id: str,
    ejercicio: str,
    series: int,
    repeticiones: int,
    duracion_min: float,
    calorias_quemadas: float,
    fecha: date,
) -> dict:
    """Inserta un registro de ejercicio en exercise_logs."""
    async with get_conn() as conn:
        row = await conn.fetchrow(
            """
            INSERT INTO exercise_logs
                (user_id, ejercicio, series, repeticiones,
                 duracion_min, calorias_quemadas, fecha)
            VALUES ($1, $2, $3, $4, $5, $6, $7)
            RETURNING *
            """,
            user_id, ejercicio, series, repeticiones,
            duracion_min, calorias_quemadas, fecha,
        )
    return dict(row)


async def get_exercise_logs_by_date(user_id: str, fecha: date) -> list[dict]:
    """Devuelve todos los ejercicios registrados en una fecha."""
    async with get_conn() as conn:
        rows = await conn.fetch(
            "SELECT * FROM exercise_logs WHERE user_id = $1 AND fecha = $2 ORDER BY creado_en",
            user_id, fecha,
        )
    return [dict(r) for r in rows]


async def get_exercise_log_by_id(log_id: str, user_id: str) -> Optional[dict]:
    """Busca un ejercicio por ID validando propiedad del usuario."""
    async with get_conn() as conn:
        row = await conn.fetchrow(
            "SELECT * FROM exercise_logs WHERE id = $1 AND user_id = $2",
            log_id, user_id,
        )
    return dict(row) if row else None


async def delete_exercise_log(log_id: str, user_id: str) -> bool:
    """Elimina un registro de ejercicio. Solo el dueño puede eliminarlo."""
    async with get_conn() as conn:
        result = await conn.execute(
            "DELETE FROM exercise_logs WHERE id = $1 AND user_id = $2",
            log_id, user_id,
        )
    return result == "DELETE 1"


async def get_exercise_summary_by_date(user_id: str, fecha: date) -> dict:
    """Calcula totales de calorías quemadas y cuenta ejercicios del día."""
    async with get_conn() as conn:
        row = await conn.fetchrow(
            """
            SELECT
                COALESCE(SUM(calorias_quemadas), 0) AS total_calorias_quemadas,
                COUNT(*) AS total_ejercicios
            FROM exercise_logs
            WHERE user_id = $1 AND fecha = $2
            """,
            user_id, fecha,
        )
    return dict(row)


# ══════════════════════════════════════════════════════════════════════════════
# WEIGHT LOGS — Historial de peso
# ══════════════════════════════════════════════════════════════════════════════

async def create_weight_log(user_id: str, peso_kg: float, fecha: date) -> dict:
    """Inserta una entrada en el historial de peso."""
    async with get_conn() as conn:
        row = await conn.fetchrow(
            "INSERT INTO weight_logs (user_id, peso_kg, fecha) VALUES ($1, $2, $3) RETURNING *",
            user_id, peso_kg, fecha,
        )
    return dict(row)


async def get_weight_history(user_id: str, dias: int = 30) -> list[dict]:
    """
    Devuelve el historial de peso de los últimos N días.
    Ordenado de más antiguo a más reciente para graficar el progreso.
    """
    fecha_inicio = date.today() - timedelta(days=dias - 1)
    async with get_conn() as conn:
        rows = await conn.fetch(
            "SELECT * FROM weight_logs WHERE user_id = $1 AND fecha >= $2 ORDER BY fecha ASC",
            user_id, fecha_inicio,
        )
    return [dict(r) for r in rows]


async def get_last_weight(user_id: str) -> Optional[float]:
    """Obtiene el último peso registrado del usuario."""
    async with get_conn() as conn:
        val = await conn.fetchval(
            "SELECT peso_kg FROM weight_logs WHERE user_id = $1 ORDER BY fecha DESC, creado_en DESC LIMIT 1",
            user_id,
        )
    return float(val) if val else None


async def check_weight_plateau(user_id: str) -> bool:
    """
    Detecta si el usuario lleva 14+ días sin cambio significativo de peso.

    Algoritmo:
      1. Obtiene el peso de hace 14 días y el peso más reciente
      2. Si la diferencia es menor a 0.5 kg → hay meseta (plateau)
      3. Si no hay datos suficientes → no hay meseta (False)

    Returns:
        True si detecta meseta, False si no.
    """
    async with get_conn() as conn:
        # Peso de hace 14 días o más
        peso_anterior = await conn.fetchval(
            """
            SELECT peso_kg FROM weight_logs
            WHERE user_id = $1 AND fecha <= $2
            ORDER BY fecha DESC LIMIT 1
            """,
            user_id,
            date.today() - timedelta(days=14),
        )
        # Peso más reciente
        peso_actual = await conn.fetchval(
            "SELECT peso_kg FROM weight_logs WHERE user_id = $1 ORDER BY fecha DESC LIMIT 1",
            user_id,
        )

    if not peso_anterior or not peso_actual:
        return False  # Sin datos suficientes, no se puede determinar meseta

    # Meseta si la diferencia absoluta es menor a 0.5 kg en 14 días
    return abs(float(peso_actual) - float(peso_anterior)) < 0.5


# ══════════════════════════════════════════════════════════════════════════════
# WEEKLY PLANS — Planes semanales
# ══════════════════════════════════════════════════════════════════════════════

async def create_weekly_plan(
    user_id: str,
    tipo: str,
    contenido: Any,
    titulo: Optional[str],
    assigned_by: Optional[str],
) -> dict:
    """
    Crea un plan semanal, desactivando primero cualquier plan anterior del mismo tipo.
    Garantiza que solo haya UN plan activo por tipo por usuario.

    Usamos una transacción para que ambas operaciones (desactivar + crear)
    sean atómicas — si una falla, la otra también se revierte.
    """
    import json
    contenido_json = json.dumps(contenido) if not isinstance(contenido, str) else contenido

    async with get_conn() as conn:
        # Transacción: desactivar viejo + insertar nuevo son una sola operación atómica
        async with conn.transaction():
            # Desactivar planes anteriores del mismo tipo para este usuario
            await conn.execute(
                "UPDATE weekly_plans SET activo = FALSE WHERE user_id = $1 AND tipo = $2",
                user_id, tipo,
            )
            # Insertar el nuevo plan activo
            row = await conn.fetchrow(
                """
                INSERT INTO weekly_plans (user_id, tipo, titulo, contenido, assigned_by)
                VALUES ($1, $2, $3, $4::jsonb, $5)
                RETURNING *
                """,
                user_id, tipo, titulo, contenido_json, assigned_by,
            )
    return dict(row)


async def get_active_plan(user_id: str, tipo: str) -> Optional[dict]:
    """Devuelve el plan activo de un usuario por tipo."""
    async with get_conn() as conn:
        row = await conn.fetchrow(
            "SELECT * FROM weekly_plans WHERE user_id = $1 AND tipo = $2 AND activo = TRUE ORDER BY creado_en DESC LIMIT 1",
            user_id, tipo,
        )
    return dict(row) if row else None


async def get_all_plans(user_id: str) -> list[dict]:
    """Devuelve todos los planes (activos e históricos) del usuario."""
    async with get_conn() as conn:
        rows = await conn.fetch(
            "SELECT * FROM weekly_plans WHERE user_id = $1 ORDER BY creado_en DESC",
            user_id,
        )
    return [dict(r) for r in rows]
