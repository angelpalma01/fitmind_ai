"""
Router de Voz IA de FitMind — convierte audio del usuario en texto y lo
pasa por el mismo agente de chat que ya funciona (src.agent.chat).

Endpoint:
    POST /chat/voice    — Subir un audio, recibir transcripción + respuesta de la IA

CÓMO FUNCIONA (para que veas dónde se conecta con tu código existente):
    1. El usuario sube un archivo de audio (grabado en el navegador, ej. .webm o .m4a).
    2. Se transcribe con Groq Whisper (mismo GROQ_API_KEY que ya usas en agent.py,
       NO necesitas librerías nuevas, el SDK `groq` ya las soporta).
    3. El texto transcrito se pasa SIN MODIFICAR a `get_or_create_session()` y
       `chat()` — las mismas funciones que usa tu endpoint de texto en
       router_chat.py. Por eso la IA responde exactamente igual (RAG, caché,
       funciones, guardrails, todo se mantiene intacto).
    4. Se devuelve la transcripción + la respuesta de la IA, para que el
       frontend pueda mostrar "Tú dijiste: ..." y luego la respuesta.

NOTA SOBRE EL IDIOMA:
    Whisper transcribe perfecto en español (forzamos language="es" en la
    config). La respuesta de la IA sale en texto, igual que siempre.
    La voz de SALIDA (que la IA te conteste hablando) no está incluida aquí
    por decisión tuya — Groq TTS solo tiene voces en inglés/árabe. Cuando
    quieras agregarlo después, este mismo router es donde se ampliaría.
"""

from __future__ import annotations

from groq import AsyncGroq
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, status
from pydantic import BaseModel
from typing import Optional

from src.config import settings
from src.agent import chat, get_or_create_session
from src.functions import obtener_mi_perfil
from src.auth_dep import get_current_user_id  # misma auth que el chat de texto

router = APIRouter(prefix="/chat/voice", tags=["Voz IA"])


# ---------------------------------------------------------------------------
# Formatos de audio que acepta Groq Whisper
# (si subes algo fuera de esta lista, Groq lo rechaza)
# ---------------------------------------------------------------------------
FORMATOS_PERMITIDOS = {"flac", "mp3", "mp4", "mpeg", "mpga", "m4a", "ogg", "wav", "webm"}


# ---------------------------------------------------------------------------
# Cliente Groq dedicado para audio (singleton igual que en agent.py,
# pero separado para no tocar agent.py). Usa el MISMO GROQ_API_KEY.
# ---------------------------------------------------------------------------
_groq_audio_client: AsyncGroq | None = None


def _get_audio_client() -> AsyncGroq:
    global _groq_audio_client
    if _groq_audio_client is None:
        _groq_audio_client = AsyncGroq(api_key=settings.groq_api_key)
    return _groq_audio_client


# ---------------------------------------------------------------------------
# Schema de respuesta
# ---------------------------------------------------------------------------
class VoiceChatResponse(BaseModel):
    session_id: str
    transcription: str   # lo que el usuario dijo (texto transcrito)
    response: str         # lo que respondió la IA (igual que en /chat normal)


# ---------------------------------------------------------------------------
# Endpoint principal
# ---------------------------------------------------------------------------
@router.post("", response_model=VoiceChatResponse)
async def send_voice_message(
    audio: UploadFile = File(..., description="Archivo de audio (webm, m4a, mp3, wav, ogg...)"),
    session_id: Optional[str] = Form(None),
    user_id: str = Depends(get_current_user_id),
) -> VoiceChatResponse:
    """
    Recibe un audio, lo transcribe y lo procesa con el agente de FitMind IA.

    Es el equivalente a POST /chat pero la entrada es voz en vez de texto.
    A partir del paso de transcripción, todo el flujo es IDÉNTICO al chat
    de texto: misma sesión, mismo perfil, mismo RAG, misma memoria.
    """
    # ── Validar extensión del archivo ────────────────────────────────────
    extension = (audio.filename or "").split(".")[-1].lower()
    if extension not in FORMATOS_PERMITIDOS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Formato de audio no soportado: '{extension}'. "
                   f"Permitidos: {', '.join(sorted(FORMATOS_PERMITIDOS))}.",
        )

    # ── Leer bytes del audio y validar tamaño ────────────────────────────
    audio_bytes = await audio.read()
    max_bytes = settings.stt_max_size_mb * 1024 * 1024
    if len(audio_bytes) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"El audio supera el límite de {settings.stt_max_size_mb} MB.",
        )
    if len(audio_bytes) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El audio llegó vacío.",
        )

    # ── Transcribir con Groq Whisper ──────────────────────────────────────
    client = _get_audio_client()
    try:
        transcription = await client.audio.transcriptions.create(
            file=(audio.filename, audio_bytes),
            model=settings.stt_model,          # "whisper-large-v3-turbo"
            language=settings.stt_language,    # "es"
            response_format="json",
            temperature=0.0,
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"No se pudo transcribir el audio. Error: {e}",
        )

    texto_transcrito = (transcription.text or "").strip()

    if not texto_transcrito:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No se detectó voz en el audio. Intenta grabar de nuevo.",
        )

    # ── A PARTIR DE AQUÍ: exactamente el mismo flujo que /chat de texto ──
    # (idéntico a send_message() en router_chat.py)
    session_id_final = await get_or_create_session(user_id, session_id)
    perfil = await obtener_mi_perfil(user_id)

    respuesta = await chat(
        user_id=user_id,
        session_id=session_id_final,
        message=texto_transcrito,
        perfil=perfil,
    )

    return VoiceChatResponse(
        session_id=session_id_final,
        transcription=texto_transcrito,
        response=respuesta,
    )