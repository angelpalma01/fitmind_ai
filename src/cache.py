"""
Caché semántico de dos niveles para FitMind IA.

Nivel 1 — Redis (caché exacto por hash):
    Ultra rápido (<5ms). Para preguntas idénticas o normalizadas.

Nivel 2 — PostgreSQL + pgvector (caché semántico):
    Para preguntas semánticamente equivalentes (>0.95 similitud coseno).
    ~20-50ms. Evita llamadas al LLM para variaciones de la misma pregunta.

La clave de caché incluye SIEMPRE el user_id para evitar que un usuario
vea respuestas de otro (aislamiento de tenant).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from datetime import datetime, timezone, timedelta
from typing import Optional

import redis.asyncio as aioredis

from src.config import settings
from src.database import get_conn
from src.rag import embed_query

# ---------------------------------------------------------------------------
# Cliente Redis (singleton)
# ---------------------------------------------------------------------------
_redis: aioredis.Redis | None = None


def get_redis() -> aioredis.Redis:
    global _redis
    if _redis is None:
        _redis = aioredis.from_url(
            settings.redis_url,
            encoding="utf-8",
            decode_responses=True,
        )
    return _redis


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _normalize(text: str) -> str:
    """Normaliza la pregunta para mejorar los hits de caché exacto."""
    return text.lower().strip()


def _hash(user_id: str, text: str) -> str:
    """SHA256 del par (user_id, texto normalizado)."""
    payload = f"{user_id}::{_normalize(text)}"
    return hashlib.sha256(payload.encode()).hexdigest()


def _redis_key(user_id: str, text: str) -> str:
    return f"cache:{user_id}:{_hash(user_id, text)}"


# ---------------------------------------------------------------------------
# Nivel 1: Redis (hit exacto)
# ---------------------------------------------------------------------------
async def get_from_redis(user_id: str, question: str) -> Optional[str]:
    """Busca en Redis por hash exacto. Devuelve la respuesta o None."""
    try:
        redis = get_redis()
        key = _redis_key(user_id, question)
        return await redis.get(key)
    except Exception:
        return None  # Redis caído no bloquea al usuario


async def set_in_redis(user_id: str, question: str, answer: str) -> None:
    """Guarda en Redis con TTL configurable."""
    try:
        redis = get_redis()
        key = _redis_key(user_id, question)
        await redis.setex(key, settings.cache_ttl_seconds, answer)
    except Exception:
        pass  # Redis caído no bloquea al usuario


# ---------------------------------------------------------------------------
# Nivel 2: pgvector (hit semántico)
# ---------------------------------------------------------------------------
async def get_from_pgvector(user_id: str, question: str) -> Optional[str]:
    loop = asyncio.get_event_loop()
    embedding = await loop.run_in_executor(None, embed_query, question)
    embedding_str = "[" + ",".join(str(x) for x in embedding) + "]"
    now = datetime.now(timezone.utc)

    async with get_conn() as conn:
        row = await conn.fetchrow(
            """
            SELECT respuesta,
                   1 - (question_embedding <=> $1::vector) AS similarity
            FROM semantic_cache
            WHERE user_id = $2
              AND expira_en > $3
              AND 1 - (question_embedding <=> $1::vector) >= $4
            ORDER BY question_embedding <=> $1::vector
            LIMIT 1
            """,
            embedding_str,
            user_id,
            now,
            settings.cache_similarity_threshold,
        )

    if row:
        return row["respuesta"]
    return None


async def set_in_pgvector(user_id: str, question: str, answer: str) -> None:
    loop = asyncio.get_event_loop()
    embedding = await loop.run_in_executor(None, embed_query, question)
    embedding_str = "[" + ",".join(str(x) for x in embedding) + "]"
    question_hash = _hash(user_id, question)
    expira_en = datetime.now(timezone.utc) + timedelta(seconds=settings.cache_ttl_seconds)

    async with get_conn() as conn:
        await conn.execute(
            """
            INSERT INTO semantic_cache
                (user_id, question_hash, question_embedding, respuesta, expira_en)
            VALUES ($1, $2, $3::vector, $4, $5)
            ON CONFLICT DO NOTHING
            """,
            user_id,
            question_hash,
            embedding_str,
            answer,
            expira_en,
        )


# ---------------------------------------------------------------------------
# API pública del caché (combina ambos niveles)
# ---------------------------------------------------------------------------
async def cache_get(user_id: str, question: str) -> Optional[str]:
    """
    Busca una respuesta cacheada en ambos niveles.

    Orden: Redis (exacto, ~5ms) → pgvector (semántico, ~30ms) → None (miss).
    """
    # Nivel 1: Redis
    hit = await get_from_redis(user_id, question)
    if hit:
        return hit

    # Nivel 2: pgvector
    hit = await get_from_pgvector(user_id, question)
    if hit:
        # Propagar a Redis para acelerar el siguiente hit
        await set_in_redis(user_id, question, hit)
        return hit

    return None


async def cache_set(user_id: str, question: str, answer: str) -> None:
    """
    Guarda la respuesta en ambos niveles de caché en paralelo.
    Solo para preguntas de conocimiento (RAG), no para function calls.
    """
    await asyncio.gather(
        set_in_redis(user_id, question, answer),
        set_in_pgvector(user_id, question, answer),
        return_exceptions=True,  # Fallo silencioso si Redis o PG no responden
    )


async def cache_invalidate_user(user_id: str) -> None:
    """
    Invalida todo el caché de un usuario (p. ej. cuando cambia su perfil).
    Llama a esta función en PUT /users/me para que el próximo chat use datos frescos.
    """
    # Borrar de pgvector
    async with get_conn() as conn:
        await conn.execute(
            "DELETE FROM semantic_cache WHERE user_id = $1",
            user_id,
        )

    # Borrar de Redis con patrón (si Redis lo soporta)
    try:
        redis = get_redis()
        pattern = f"cache:{user_id}:*"
        keys = await redis.keys(pattern)
        if keys:
            await redis.delete(*keys)
    except Exception:
        pass
