"""
Gestión de memoria persistente de conversaciones.

Responsabilidades:
  - Crear / recuperar sesiones de chat por conversation_id (UUID)
  - Leer y escribir mensajes en chat_messages
  - Aplicar ventana deslizante para no desbordar el contexto del LLM
  - Prevenir state poisoning: los errores de tool_call no se persisten en el historial

Toda la lógica es async (asyncpg) para ser usada desde FastAPI.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from src.database import get_conn
from src.config import settings


# ---------------------------------------------------------------------------
# Tipos de mensajes válidos
# ---------------------------------------------------------------------------
VALID_ROLES = {"user", "assistant", "tool", "system"}


# ---------------------------------------------------------------------------
# Sesiones
# ---------------------------------------------------------------------------
async def create_session(user_id: str, titulo: str = "Nueva conversación") -> str:
    """
    Crea una nueva sesión de chat y devuelve su UUID como string.
    """
    session_id = str(uuid.uuid4())
    async with get_conn() as conn:
        await conn.execute(
            """
            INSERT INTO chat_sessions (id, user_id, titulo)
            VALUES ($1, $2, $3)
            """,
            session_id,
            user_id,
            titulo,
        )
    return session_id


async def get_session(session_id: str, user_id: str) -> Optional[dict]:
    """
    Devuelve la sesión si existe y pertenece al user_id indicado.
    Devuelve None si no existe o pertenece a otro usuario.
    """
    async with get_conn() as conn:
        row = await conn.fetchrow(
            """
            SELECT id, user_id, titulo, creado_en, ultimo_mensaje
            FROM chat_sessions
            WHERE id = $1 AND user_id = $2
            """,
            session_id,
            user_id,
        )
    return dict(row) if row else None


async def list_sessions(user_id: str) -> list[dict]:
    """Lista todas las sesiones de un usuario, ordenadas por más reciente."""
    async with get_conn() as conn:
        rows = await conn.fetch(
            """
            SELECT id, titulo, creado_en, ultimo_mensaje
            FROM chat_sessions
            WHERE user_id = $1
            ORDER BY ultimo_mensaje DESC
            LIMIT 50
            """,
            user_id,
        )
    return [dict(r) for r in rows]


async def delete_session(session_id: str, user_id: str) -> bool:
    """
    Elimina una sesión y todos sus mensajes (CASCADE).
    Devuelve True si existía y se eliminó, False si no existía.
    """
    async with get_conn() as conn:
        result = await conn.execute(
            "DELETE FROM chat_sessions WHERE id = $1 AND user_id = $2",
            session_id,
            user_id,
        )
    return result == "DELETE 1"


# ---------------------------------------------------------------------------
# Mensajes
# ---------------------------------------------------------------------------
async def save_message(
    session_id: str,
    role: str,
    content: str,
    tool_call_id: Optional[str] = None,
    tool_name: Optional[str] = None,
) -> None:
    """
    Persiste un mensaje en chat_messages y actualiza el timestamp de la sesión.

    Args:
        session_id:   UUID de la sesión.
        role:         "user", "assistant" o "tool".
        content:      Texto del mensaje.
        tool_call_id: ID del tool_call (solo para mensajes role="tool").
        tool_name:    Nombre de la función ejecutada (solo para role="tool").
    """
    if role not in VALID_ROLES:
        raise ValueError(f"Rol inválido '{role}'. Válidos: {VALID_ROLES}")

    async with get_conn() as conn:
        await conn.execute(
            """
            INSERT INTO chat_messages
                (session_id, role, content, tool_call_id, tool_name)
            VALUES ($1, $2, $3, $4, $5)
            """,
            session_id,
            role,
            content,
            tool_call_id,
            tool_name,
        )
        # Actualizar timestamp de la sesión
        await conn.execute(
            "UPDATE chat_sessions SET ultimo_mensaje = NOW() WHERE id = $1",
            session_id,
        )


async def save_error_message(session_id: str, error_detail: str) -> None:
    """
    Guarda un mensaje de error de tool_call de forma controlada.

    CRÍTICO — Anti state poisoning:
    En lugar de guardar el traceback crudo (que confundiría al LLM en el próximo
    turno), guardamos un mensaje estructurado que el LLM puede leer y manejar.
    El contenido comunica el fallo sin "envenenar" la memoria del agente.
    """
    safe_content = f'{{"ok": false, "error": "La función no pudo ejecutarse. {error_detail[:200]}"}}'
    async with get_conn() as conn:
        await conn.execute(
            """
            INSERT INTO chat_messages (session_id, role, content)
            VALUES ($1, 'tool', $2)
            """,
            session_id,
            safe_content,
        )


async def get_history(session_id: str) -> list[dict]:
    """
    Recupera el historial completo de una sesión como lista de mensajes.

    Aplica ventana deslizante: devuelve solo los últimos MAX_HISTORY_TURNS
    mensajes para no desbordar la ventana de contexto del LLM.

    Returns:
        Lista de dicts con keys: role, content, tool_call_id, tool_name.
        Ordenados de más antiguo a más reciente.
    """
    max_turns = settings.max_history_turns

    async with get_conn() as conn:
        rows = await conn.fetch(
            """
            SELECT role, content, tool_call_id, tool_name
            FROM (
                SELECT role, content, tool_call_id, tool_name, creado_en
                FROM chat_messages
                WHERE session_id = $1
                ORDER BY creado_en DESC
                LIMIT $2
            ) sub
            ORDER BY creado_en ASC
            """,
            session_id,
            max_turns * 2,  # *2 porque cada turno = 1 user + 1 assistant
        )

    return [dict(r) for r in rows]


def build_messages_for_llm(history: list[dict]) -> list[dict]:
    """
    Convierte el historial de la BD al formato de mensajes que espera la API de Groq.

    Maneja el formato especial de mensajes tool_call que Groq necesita.

    Args:
        history: Lista de dicts de get_history().

    Returns:
        Lista de mensajes en formato OpenAI/Groq.
    """
    messages = []
    for msg in history:
        role = msg["role"]
        content = msg["content"]

        if role == "tool":
            messages.append({
                "role": "tool",
                "tool_call_id": msg.get("tool_call_id") or "unknown",
                "content": content,
            })
        else:
            messages.append({"role": role, "content": content})

    return messages
