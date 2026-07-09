"""
app/core/config.py
==================
Configuración central de la API FitMind.

Lee todas las variables del archivo .env y las expone como atributos tipados.
Se usa en cualquier módulo con: from app.core.config import settings

El decorador @lru_cache garantiza que solo se instancie UNA VEZ en todo
el ciclo de vida del servidor (patrón Singleton).
"""

from functools import lru_cache          # Para crear singleton de configuración
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Clase que mapea las variables del .env a atributos Python tipados.
    Pydantic valida automáticamente los tipos al arrancar la app.
    Si falta una variable obligatoria, lanza un error claro en el startup.
    """

    model_config = SettingsConfigDict(
        env_file=".env",               # Lee el archivo .env en el directorio raíz
        env_file_encoding="utf-8",     # Codificación del archivo
        case_sensitive=False,          # DATABASE_URL == database_url == DataBase_Url
    )

    # ── Conexión a PostgreSQL ──────────────────────────────────────────────────
    # Formato: postgresql://usuario:password@host:puerto/nombre_db
    database_url: str

    # ── JWT — Autenticación ────────────────────────────────────────────────────
    # CRÍTICO: debe ser la MISMA clave que en el servicio de IA
    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    jwt_access_expire_minutes: int = 15      # Access token: 15 minutos
    jwt_refresh_expire_days: int = 7         # Refresh token: 7 días

    # ── Servicio de IA ─────────────────────────────────────────────────────────
    # URL del microservicio FitMind IA (corre en puerto 8001 por defecto)
    ai_service_url: str = "http://localhost:8001"

    # ── Ambiente ───────────────────────────────────────────────────────────────
    environment: str = "development"

    @property
    def is_production(self) -> bool:
        """True si estamos en producción. Útil para configurar CORS, logs, etc."""
        return self.environment == "production"


@lru_cache  # Singleton: la instancia se crea una sola vez y se reutiliza
def get_settings() -> Settings:
    """Devuelve la instancia única de configuración."""
    return Settings()


# Instancia global para importar directamente
settings = get_settings()
