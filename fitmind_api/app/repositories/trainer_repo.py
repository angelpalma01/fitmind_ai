"""
app/repositories/trainer_repo.py
==================================
Capa de acceso a datos para el módulo B2B del entrenador:
  - trainer_clients      (relación entrenador ↔ cliente)
  - trainer_invite_codes (códigos de invitación)

El entrenador solo puede ver datos de sus propios clientes.
Cada query valida la relación trainer_id → client_id para evitar
que un entrenador acceda a datos de clientes de otro entrenador.
"""

from __future__ import annotations

import secrets                    # Para generar códigos de invitación aleatorios
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from app.core.database import get_conn


async def create_invite_code(trainer_id: str, horas_validez: int = 48) -> dict:
    """
    Genera un código de invitación único para que un usuario se vincule al entrenador.

    secrets.token_urlsafe(8) genera 8 bytes aleatorios en base64url → ~11 caracteres.
    Es criptográficamente seguro (a diferencia de random.choice).

    Args:
        trainer_id:    UUID del entrenador que genera el código.
        horas_validez: Horas hasta que expire (default 48 horas).

    Returns:
        Dict con el código y su fecha de expiración.
    """
    codigo = secrets.token_urlsafe(8).upper()  # Ej: "AB3XQ9ZK2"
    expira_en = datetime.now(timezone.utc) + timedelta(hours=horas_validez)

    async with get_conn() as conn:
        row = await conn.fetchrow(
            """
            INSERT INTO trainer_invite_codes (trainer_id, codigo, expira_en)
            VALUES ($1, $2, $3)
            RETURNING codigo, expira_en
            """,
            trainer_id, codigo, expira_en,
        )
    return dict(row)


async def get_valid_invite_code(codigo: str) -> Optional[dict]:
    """
    Busca un código de invitación válido (no usado y no expirado).

    Args:
        codigo: El código que el usuario ingresó.

    Returns:
        Dict con trainer_id y datos del código, o None si no es válido.
    """
    async with get_conn() as conn:
        row = await conn.fetchrow(
            """
            SELECT * FROM trainer_invite_codes
            WHERE codigo = $1
              AND usado = FALSE
              AND expira_en > $2
            """,
            codigo.upper().strip(),          # Normalizamos a mayúsculas
            datetime.now(timezone.utc),
        )
    return dict(row) if row else None


async def use_invite_code(codigo: str, client_id: str) -> Optional[dict]:
    """
    Marca un código como usado y crea la relación entrenador ↔ cliente.

    Usa una transacción para que ambas operaciones sean atómicas:
    Si el INSERT falla, el UPDATE también se revierte.

    Args:
        codigo:    El código de invitación.
        client_id: UUID del usuario que acepta la invitación.

    Returns:
        Dict con la relación creada, o None si el código no era válido.
    """
    invite = await get_valid_invite_code(codigo)
    if not invite:
        return None

    async with get_conn() as conn:
        async with conn.transaction():  # Transacción atómica
            # 1. Marcar código como usado
            await conn.execute(
                "UPDATE trainer_invite_codes SET usado = TRUE WHERE codigo = $1",
                codigo.upper(),
            )
            # 2. Crear la relación (ON CONFLICT DO NOTHING evita duplicados)
            row = await conn.fetchrow(
                """
                INSERT INTO trainer_clients (trainer_id, client_id)
                VALUES ($1, $2)
                ON CONFLICT (trainer_id, client_id) DO UPDATE SET activo = TRUE
                RETURNING *
                """,
                invite["trainer_id"], client_id,
            )
    return dict(row) if row else None


async def get_trainer_clients(trainer_id: str) -> list[dict]:
    """
    Devuelve la lista de clientes activos del entrenador con datos de perfil.

    JOIN entre trainer_clients y users para obtener el perfil de cada cliente
    en una sola query (evitar N+1 queries).
    """
    async with get_conn() as conn:
        rows = await conn.fetch(
            """
            SELECT
                u.id, u.nombre, u.email, u.objetivo, u.peso_kg, u.altura_cm,
                tc.vinculado_en
            FROM trainer_clients tc
            JOIN users u ON u.id = tc.client_id
            WHERE tc.trainer_id = $1
              AND tc.activo = TRUE
              AND u.activo = TRUE
            ORDER BY u.nombre ASC
            """,
            trainer_id,
        )
    return [dict(r) for r in rows]


async def is_client_of_trainer(trainer_id: str, client_id: str) -> bool:
    """
    Verifica que el cliente esté vinculado al entrenador.

    CRÍTICO para seguridad: antes de que el entrenador acceda a datos
    de un cliente, siempre llamar a esta función.

    Args:
        trainer_id: UUID del entrenador.
        client_id:  UUID del cliente que quiere ver.

    Returns:
        True si el cliente pertenece a este entrenador, False si no.
    """
    async with get_conn() as conn:
        exists = await conn.fetchval(
            """
            SELECT EXISTS(
                SELECT 1 FROM trainer_clients
                WHERE trainer_id = $1 AND client_id = $2 AND activo = TRUE
            )
            """,
            trainer_id, client_id,
        )
    return bool(exists)


async def unlink_client(trainer_id: str, client_id: str) -> bool:
    """
    Desvincula un cliente del entrenador (soft delete de la relación).

    No borramos el registro para mantener historial.

    Args:
        trainer_id: UUID del entrenador.
        client_id:  UUID del cliente a desvincular.

    Returns:
        True si se desvinculó, False si no existía la relación.
    """
    async with get_conn() as conn:
        result = await conn.execute(
            "UPDATE trainer_clients SET activo = FALSE WHERE trainer_id = $1 AND client_id = $2",
            trainer_id, client_id,
        )
    return result == "UPDATE 1"


async def get_client_adherence(client_id: str, dias: int = 30) -> float:
    """
    Calcula el porcentaje de adherencia del cliente en los últimos N días.

    Adherencia = días con al menos un registro (comida o ejercicio) / total días * 100

    Args:
        client_id: UUID del cliente.
        dias:      Número de días a evaluar (default 30).

    Returns:
        Float entre 0.0 y 100.0 representando el porcentaje de adherencia.
    """
    fecha_inicio = date.today() - timedelta(days=dias - 1)

    async with get_conn() as conn:
        # Contar días únicos con al menos un registro de comida O ejercicio
        dias_con_registro = await conn.fetchval(
            """
            SELECT COUNT(DISTINCT fecha) FROM (
                SELECT fecha FROM food_logs WHERE user_id = $1 AND fecha >= $2
                UNION
                SELECT fecha FROM exercise_logs WHERE user_id = $1 AND fecha >= $2
            ) AS registros
            """,
            client_id, fecha_inicio,
        )

    # Porcentaje: días con registro / días totales * 100
    return round((int(dias_con_registro) / dias) * 100, 1)
