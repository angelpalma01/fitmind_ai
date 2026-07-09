"""
Capa de conexión a PostgreSQL.

Provee:
  - Pool async con asyncpg para la API FastAPI
  - Conexión síncrona con psycopg2 para scripts de ingesta (ingest_pdfs.py)
"""

from __future__ import annotations

import asyncpg
import psycopg2
import psycopg2.extras
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from src.config import settings

# ---------------------------------------------------------------------------
# Pool async (usado por FastAPI y el motor de IA)
# ---------------------------------------------------------------------------
_pool: asyncpg.Pool | None = None


async def init_pool() -> None:
    """
    Inicializa el pool de conexiones async. Llamar en el startup de FastAPI.
    Crea entre 2 y 10 conexiones reutilizables para manejar concurrencia.
    """
    global _pool
    _pool = await asyncpg.create_pool(
        dsn=settings.database_url,
        min_size=2,
        max_size=10,
        command_timeout=30,
        statement_cache_size=100,
    )


async def close_pool() -> None:
    """Cierra el pool de conexiones. Llamar en el shutdown de FastAPI."""
    global _pool
    if _pool:
        await _pool.close()
        _pool = None


@asynccontextmanager
async def get_conn() -> AsyncGenerator[asyncpg.Connection, None]:
    """
    Context manager que provee una conexión del pool.

    Uso:
        async with get_conn() as conn:
            rows = await conn.fetch("SELECT ...")
    """
    if _pool is None:
        raise RuntimeError(
            "El pool de conexiones no fue inicializado. "
            "Llama a init_pool() en el startup de la app."
        )
    async with _pool.acquire() as conn:
        yield conn


# ---------------------------------------------------------------------------
# Conexión síncrona (scripts de ingesta de PDFs, migraciones)
# ---------------------------------------------------------------------------
def get_sync_conn() -> psycopg2.extensions.connection:
    """
    Abre una conexión síncrona a PostgreSQL para scripts CLI.
    El llamador es responsable de cerrarla con conn.close().

    Returns:
        psycopg2 connection con cursor_factory=RealDictCursor (resultados como dicts).
    """
    conn = psycopg2.connect(
        settings.database_url,
        cursor_factory=psycopg2.extras.RealDictCursor,
    )
    return conn
