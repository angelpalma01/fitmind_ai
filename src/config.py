"""
Configuración central de FitMind IA.

Todas las variables de entorno se leen desde .env y se validan con pydantic-settings.
Importar `settings` desde cualquier módulo para acceder a la configuración.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict
from functools import lru_cache


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        
    )

    # LLM
    groq_api_key: str
    groq_model: str = "llama-3.3-70b-versatile"
    
    # Voz — Speech-to-Text (Groq Whisper)        
    stt_model: str = "whisper-large-v3-turbo"     #   modelo de Whisper en Groq
    stt_language: str = "es"                      #   forzar transcripción en español
    
    stt_max_size_mb: int = 25  
    # Base de datos PostgreSQL
    database_url: str

    # Redis
    redis_url: str = "redis://localhost:6379"

    # JWT
    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    jwt_access_expire_minutes: int = 15
    jwt_refresh_expire_days: int = 7

    # Embeddings
    embedding_model: str = "intfloat/multilingual-e5-base"

    # RAG
    rag_top_k: int = 5
    rag_similarity_threshold: float = 0.35

    # Caché semántico
    cache_ttl_seconds: int = 3600
    cache_similarity_threshold: float = 0.95

    # Ventana de contexto
    max_history_turns: int = 20
    max_tokens_context: int = 6000


@lru_cache
def get_settings() -> Settings:
    """Instancia única de settings (singleton con lru_cache)."""
    return Settings()


settings = get_settings()
