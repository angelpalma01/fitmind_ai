"""
Router del chat de FitMind IA.

Endpoints:
    POST   /chat                    — Enviar mensaje y recibir respuesta
    GET    /chat/sessions           — Listar sesiones del usuario
    DELETE /chat/sessions/{id}      — Eliminar una sesión
"""

from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from src.agent import chat, get_or_create_session
from src.memory import list_sessions, delete_session
from src.functions import obtener_mi_perfil

# Importar dependencia de autenticación
# (la implementará el módulo de auth de la API FastAPI)
from src.auth_dep import get_current_user_id

router = APIRouter(prefix="/chat", tags=["Chat IA"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------
class ChatRequest(BaseModel):
    message: str
    session_id: Optional[str] = None  # None = crear nueva sesión


class ChatResponse(BaseModel):
    session_id: str
    response: str
    from_cache: bool = False


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
@router.post("", response_model=ChatResponse)
async def send_message(
    body: ChatRequest,
    user_id: str = Depends(get_current_user_id),
) -> ChatResponse:
    """
    Procesa un mensaje del usuario y devuelve la respuesta del agente FitMind.

    - Si `session_id` es None, crea una nueva sesión y la devuelve.
    - Si `session_id` pertenece al usuario, continúa la conversación.
    - Si `session_id` no existe o pertenece a otro usuario, crea una nueva (seguridad).

    El user_id viene del JWT — la IA nunca pregunta quién es el usuario.
    """
    if not body.message.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El mensaje no puede estar vacío.",
        )

    # Obtener o crear sesión
    session_id = await get_or_create_session(user_id, body.session_id)

    # Obtener perfil para guardrails y personalización
    perfil = await obtener_mi_perfil(user_id)

    # Procesar con el agente
    response = await chat(
        user_id=user_id,
        session_id=session_id,
        message=body.message,
        perfil=perfil,
    )

    return ChatResponse(
        session_id=session_id,
        response=response,
    )


@router.get("/sessions")
async def get_sessions(
    user_id: str = Depends(get_current_user_id),
):
    """Lista todas las sesiones de chat del usuario, ordenadas por más reciente."""
    sessions = await list_sessions(user_id)
    return {"sessions": sessions}


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_session(
    session_id: str,
    user_id: str = Depends(get_current_user_id),
):
    """
    Elimina una sesión de chat y todos sus mensajes.
    Solo el propietario puede eliminar su propia sesión.
    """
    deleted = await delete_session(session_id, user_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Sesión no encontrada o no tienes permisos para eliminarla.",
        )
