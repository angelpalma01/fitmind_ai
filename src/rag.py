"""
Motor RAG (Retrieval-Augmented Generation) para FitMind.

Busca los fragmentos de conocimiento más relevantes en PostgreSQL + pgvector
y los devuelve como contexto para el LLM.

Toda la lógica es async para integrarse con FastAPI sin bloquear el event loop.
"""

from __future__ import annotations

import asyncio
from functools import lru_cache
from typing import Optional

import numpy as np
from sentence_transformers import SentenceTransformer

from src.config import settings
from src.database import get_conn


# ---------------------------------------------------------------------------
# Singleton del modelo de embeddings (se carga una sola vez)
# ---------------------------------------------------------------------------
@lru_cache(maxsize=1)
def _get_model() -> SentenceTransformer:
    """Carga el modelo de embeddings una sola vez en memoria."""
    return SentenceTransformer(
        settings.embedding_model,
        device="cpu",
    )


def embed_query(text: str) -> list[float]:
    """
    Genera el embedding de una consulta del usuario.

    Usa el prefijo "query: " requerido por multilingual-e5 para preguntas.
    (Los chunks se ingestaron con prefijo "passage: ")
    """
    model = _get_model()
    vec = model.encode(
        f"query: {text}",
        normalize_embeddings=True,
    )
    return vec.tolist()


# ---------------------------------------------------------------------------
# Búsqueda semántica en pgvector
# ---------------------------------------------------------------------------
async def search_knowledge(
    query: str,
    top_k: int | None = None,
    similarity_threshold: float | None = None,
) -> list[dict]:
    """
    Busca los chunks más relevantes para la consulta en knowledge_chunks.

    Args:
        query:                Texto de la pregunta del usuario.
        top_k:                Número máximo de resultados. Default: settings.rag_top_k.
        similarity_threshold: Mínimo de similitud coseno. Default: settings.rag_similarity_threshold.

    Returns:
        Lista de dicts con keys: manual_nombre, contenido, similarity.
        Lista vacía si no hay resultados por encima del threshold.
    """
    k = top_k or settings.rag_top_k
    threshold = similarity_threshold or settings.rag_similarity_threshold

    # Generar embedding en thread pool para no bloquear el event loop
    loop = asyncio.get_event_loop()
    embedding = await loop.run_in_executor(None, embed_query, query)

    # Convertir lista a string formato pgvector: [0.1, 0.2, ...]
    # asyncpg no acepta listas de Python directamente para columnas vector
    embedding_str = "[" + ",".join(str(x) for x in embedding) + "]"

    async with get_conn() as conn:
        rows = await conn.fetch(
            """
            SELECT
                manual_nombre,
                contenido,
                1 - (embedding <=> $1::vector) AS similarity
            FROM knowledge_chunks
            WHERE 1 - (embedding <=> $1::vector) >= $2
            ORDER BY embedding <=> $1::vector
            LIMIT $3
            """,
            embedding_str,
            threshold,
            k,
        )

    return [dict(r) for r in rows]


async def get_rag_context(query: str) -> Optional[str]:
    """
    Devuelve el contexto RAG como string listo para inyectar en el system prompt.

    Returns:
        String con los chunks relevantes separados por doble newline,
        o None si no se encontró contexto relevante.
    """
    chunks = await search_knowledge(query)
    if not chunks:
        return None

    parts = []
    for chunk in chunks:
        manual = chunk["manual_nombre"].replace("_", " ")
        parts.append(f"[{manual}]\n{chunk['contenido']}")

    return "\n\n---\n\n".join(parts)