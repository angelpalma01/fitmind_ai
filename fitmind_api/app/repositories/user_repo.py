"""
app/repositories/user_repo.py
==============================
Capa de acceso a datos para la tabla 'users' y 'refresh_tokens'.

El patrón Repository encapsula todas las queries SQL en un solo lugar.
Los Services llaman a estas funciones — nunca escriben SQL directamente.

Ventajas:
  - Si cambias la base de datos, solo cambias este archivo
  - Las queries están aisladas y son fáciles de testear
  - No hay SQL esparcido por toda la app

Todas las funciones son async (usan asyncpg) para no bloquear el event loop.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from app.core.database import get_conn


# ──────────────────────────────────────────────────────────────────────────────
# USUARIOS
# ──────────────────────────────────────────────────────────────────────────────

async def create_user(
    email: str,
    password_hash: str,
    nombre: str,
    rol: str = "usuario",
) -> dict:
    """
    Inserta un nuevo usuario en la base de datos.

    $1, $2... son placeholders parametrizados de asyncpg — NUNCA
    concatenar strings en SQL (previene inyección SQL).

    RETURNING * devuelve la fila recién insertada, incluido el UUID
    generado automáticamente por uuid_generate_v4().

    Args:
        email:         Email único del usuario.
        password_hash: Hash bcrypt de la contraseña (NUNCA texto plano).
        nombre:        Nombre para mostrar.
        rol:           "usuario" o "entrenador".

    Returns:
        Dict con todos los campos del usuario recién creado.
    """
    async with get_conn() as conn:
        row = await conn.fetchrow(
            """
            INSERT INTO users (email, password_hash, nombre, rol)
            VALUES ($1, $2, $3, $4)
            RETURNING *
            """,
            email.lower().strip(),  # Normalizamos el email a minúsculas
            password_hash,
            nombre.strip(),
            rol,
        )
    return dict(row)


async def get_user_by_email(email: str) -> Optional[dict]:
    """
    Busca un usuario activo por su email.

    Usamos 'activo = TRUE' para excluir cuentas desactivadas.
    Devuelve None si no existe (el Service decide qué hacer con eso).

    Args:
        email: Email a buscar (se normaliza a minúsculas).

    Returns:
        Dict con todos los campos del usuario, o None si no existe.
    """
    async with get_conn() as conn:
        row = await conn.fetchrow(
            "SELECT * FROM users WHERE email = $1 AND activo = TRUE",
            email.lower().strip(),
        )
    return dict(row) if row else None


async def get_user_by_id(user_id: str) -> Optional[dict]:
    """
    Busca un usuario activo por su UUID.

    Args:
        user_id: UUID del usuario como string.

    Returns:
        Dict con todos los campos del usuario, o None si no existe.
    """
    async with get_conn() as conn:
        row = await conn.fetchrow(
            "SELECT * FROM users WHERE id = $1 AND activo = TRUE",
            user_id,
        )
    return dict(row) if row else None


async def update_user_profile(user_id: str, fields: dict) -> Optional[dict]:
    """
    Actualiza campos del perfil de usuario de forma dinámica.

    Construye el SET dinámicamente para actualizar SOLO los campos
    que vienen en el dict (no sobreescribir los que no cambian).

    Ejemplo: fields = {"peso_kg": 75.5, "objetivo": "bajar peso"}
    Genera:  SET peso_kg = $2, objetivo = $3 WHERE id = $1

    Args:
        user_id: UUID del usuario.
        fields:  Dict {campo: nuevo_valor}. Solo los campos a actualizar.

    Returns:
        Dict con el perfil actualizado, o None si el usuario no existe.
    """
    if not fields:
        # Si no hay nada que actualizar, devolvemos el perfil actual
        return await get_user_by_id(user_id)

    # Construir la cláusula SET dinámica: "campo1 = $2, campo2 = $3, ..."
    # Empezamos en $2 porque $1 es el user_id en el WHERE
    set_clauses = ", ".join(
        f"{col} = ${i + 2}" for i, col in enumerate(fields.keys())
    )
    values = list(fields.values())  # Valores en el mismo orden que las claves

    async with get_conn() as conn:
        row = await conn.fetchrow(
            f"UPDATE users SET {set_clauses} WHERE id = $1 AND activo = TRUE RETURNING *",
            user_id,
            *values,  # Desempaquetamos la lista como argumentos posicionales
        )
    return dict(row) if row else None


async def update_password(user_id: str, new_hash: str) -> bool:
    """
    Actualiza solo el hash de contraseña del usuario.

    Args:
        user_id:  UUID del usuario.
        new_hash: Nuevo hash bcrypt.

    Returns:
        True si se actualizó, False si el usuario no existe.
    """
    async with get_conn() as conn:
        result = await conn.execute(
            "UPDATE users SET password_hash = $1 WHERE id = $2 AND activo = TRUE",
            new_hash,
            user_id,
        )
    # asyncpg devuelve "UPDATE N" donde N es filas afectadas
    return result == "UPDATE 1"


async def deactivate_user(user_id: str) -> bool:
    """
    Desactiva un usuario (soft delete — no borra el registro).

    Preferimos soft delete para mantener historial y referencias de FK.

    Args:
        user_id: UUID del usuario.

    Returns:
        True si se desactivó, False si no existía.
    """
    async with get_conn() as conn:
        result = await conn.execute(
            "UPDATE users SET activo = FALSE WHERE id = $1",
            user_id,
        )
    return result == "UPDATE 1"


# ──────────────────────────────────────────────────────────────────────────────
# REFRESH TOKENS
# ──────────────────────────────────────────────────────────────────────────────

async def save_refresh_token(user_id: str, token_hash: str, expira_en: datetime) -> None:
    """
    Guarda el hash del refresh token en la base de datos.

    Guardamos el HASH (SHA-256), no el token original.
    Si la DB se filtra, los tokens no sirven porque están hasheados.

    Args:
        user_id:    UUID del usuario dueño del token.
        token_hash: SHA-256 del refresh token.
        expira_en:  Timestamp de expiración.
    """
    async with get_conn() as conn:
        await conn.execute(
            """
            INSERT INTO refresh_tokens (user_id, token_hash, expira_en)
            VALUES ($1, $2, $3)
            """,
            user_id,
            token_hash,
            expira_en,
        )


async def get_refresh_token(token_hash: str) -> Optional[dict]:
    """
    Busca un refresh token válido (no revocado y no expirado) por su hash.

    Args:
        token_hash: SHA-256 del token a buscar.

    Returns:
        Dict con los campos del token, o None si no existe/no es válido.
    """
    async with get_conn() as conn:
        row = await conn.fetchrow(
            """
            SELECT * FROM refresh_tokens
            WHERE token_hash = $1
              AND revocado = FALSE
              AND expira_en > $2
            """,
            token_hash,
            datetime.now(timezone.utc),  # Comparamos contra ahora en UTC
        )
    return dict(row) if row else None


async def revoke_refresh_token(token_hash: str) -> bool:
    """
    Marca un refresh token como revocado (logout).

    No borramos el registro — lo marcamos como revocado para poder
    detectar intentos de reutilización (replay attacks).

    Args:
        token_hash: SHA-256 del token a revocar.

    Returns:
        True si se revocó, False si no existía.
    """
    async with get_conn() as conn:
        result = await conn.execute(
            "UPDATE refresh_tokens SET revocado = TRUE WHERE token_hash = $1",
            token_hash,
        )
    return result == "UPDATE 1"


async def revoke_all_user_tokens(user_id: str) -> None:
    """
    Revoca TODOS los refresh tokens de un usuario.

    Útil cuando el usuario cambia su contraseña — invalida todas las
    sesiones abiertas en otros dispositivos.

    Args:
        user_id: UUID del usuario.
    """
    async with get_conn() as conn:
        await conn.execute(
            "UPDATE refresh_tokens SET revocado = TRUE WHERE user_id = $1",
            user_id,
        )
