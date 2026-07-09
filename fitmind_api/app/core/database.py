"""
app/core/database.py
====================
Gestión del pool de conexiones a PostgreSQL para la API FastAPI.

Usa asyncpg, el driver más rápido de Python para PostgreSQL.
El pool mantiene entre 2 y 10 conexiones abiertas y las reutiliza,
evitando el costo de abrir/cerrar una conexión en cada request.

Flujo de uso:
    1. init_pool()   → llamado en el startup de FastAPI (lifespan)
    2. get_conn()    → context manager usado en repositories y services
    3. close_pool()  → llamado en el shutdown de FastAPI (lifespan)
"""

from __future__ import annotations

import asyncpg                             # Driver PostgreSQL async más rápido
from contextlib import asynccontextmanager # Para el context manager get_conn
from typing import AsyncGenerator          # Tipo de retorno del generator

from app.core.config import settings       # Variables de entorno

# Variable global del pool — None hasta que se llame init_pool()
_pool: asyncpg.Pool | None = None


async def init_pool() -> None:
    """
    Crea el pool de conexiones al arrancar la app.

    min_size=2  → siempre hay 2 conexiones listas (evita latencia del primer request)
    max_size=10 → máximo 10 conexiones simultáneas (suficiente para desarrollo)
    command_timeout=30 → si una query tarda más de 30s, lanza error (evita bloqueos)
    """
    global _pool
    _pool = await asyncpg.create_pool(
        dsn=settings.database_url,  # URL de conexión del .env
        min_size=2,
        max_size=10,
        command_timeout=30,
        statement_cache_size=100,   # Cachea las queries preparadas para mayor velocidad
    )


async def close_pool() -> None:
    """
    Cierra todas las conexiones del pool al apagar la app.
    Garantiza que no queden conexiones huérfanas en PostgreSQL.
    """
    global _pool
    if _pool:
        await _pool.close()  # Espera a que terminen las queries en curso
        _pool = None


@asynccontextmanager
async def get_conn() -> AsyncGenerator[asyncpg.Connection, None]:
    """
    Context manager que provee una conexión del pool.

    Uso típico en un repository:
        async with get_conn() as conn:
            row = await conn.fetchrow("SELECT * FROM users WHERE id = $1", user_id)

    El '$1' es un placeholder parametrizado — NUNCA interpolar valores directamente
    en el string SQL (previene inyección SQL).

    Al salir del bloque 'with', la conexión se devuelve automáticamente al pool.
    """
    if _pool is None:
        # Esto no debería pasar, pero es un guardrail por si acaso
        raise RuntimeError("Pool no inicializado. Revisa el lifespan de FastAPI.")

    async with _pool.acquire() as conn:  # Toma una conexión disponible del pool
        yield conn                        # La presta al código dentro del 'with'
        # Al terminar el 'with', asyncpg devuelve la conexión al pool automáticamente
