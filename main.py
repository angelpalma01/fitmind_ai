"""
Punto de entrada principal de FitMind IA — servidor FastAPI.

Arrancar con:
    uvicorn main:app --reload --port 8001

O en producción:
    uvicorn main:app --host 0.0.0.0 --port 8001 --workers 2
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.database import init_pool, close_pool
from src.rag import _get_model  # Precarga el modelo de embeddings en startup
from src.router_chat import router as chat_router
from src.router_voice import router as voice_router 

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Inicializa recursos al arrancar y los libera al apagar.

    Startup:
      1. Pool de conexiones a PostgreSQL (2-10 conexiones)
      2. Modelo de embeddings multilingual-e5-base (carga en RAM una sola vez)

    Shutdown:
      1. Cierra el pool de conexiones limpiamente
    """
    print("🚀 Iniciando FitMind IA...")

    # 1. Pool de conexiones async
    await init_pool()
    print("✅ Pool PostgreSQL inicializado.")

    # 2. Precargar modelo de embeddings (evita cold start en el primer request)
    _get_model()
    print("✅ Modelo de embeddings cargado.")

    print("💪 FitMind IA lista.\n")
    yield

    # Shutdown
    await close_pool()
    print("👋 Pool PostgreSQL cerrado.")


app = FastAPI(
    title="FitMind IA",
    description="Motor de inteligencia artificial para el ecosistema FitMind.",
    version="2.0.0",
    lifespan=lifespan,
)

# CORS — permitir peticiones del frontend de tu compañera
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # En producción: ["https://fitmind.app"]
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Routers
app.include_router(chat_router)
app.include_router(voice_router)  

@app.get("/health")
async def health():
    """Endpoint de salud para verificar que el servicio está activo."""
    return {"status": "ok", "service": "FitMind IA", "version": "2.0.0"}
