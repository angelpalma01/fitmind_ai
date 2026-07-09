"""
Dependencia de autenticación para FastAPI.

Este archivo es el PUENTE entre la IA y la API FastAPI.
En la implementación final lo reemplazas con tu módulo de auth real.

Por ahora expone get_current_user_id() que:
  1. Lee el header Authorization: Bearer {token}
  2. Decodifica el JWT con la clave secreta
  3. Extrae el user_id (sub) del payload
  4. Lanza 401 si el token es inválido o expirado

NOTA: Este stub valida tokens reales con python-jose.
Para usarlo en el proyecto completo, asegúrate de que los tokens
los genera tu endpoint POST /auth/login con la misma JWT_SECRET_KEY.
"""

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

from src.config import settings

_bearer = HTTPBearer(auto_error=True)


async def get_current_user_id(
    credentials: HTTPAuthorizationCredentials = Depends(_bearer),
) -> str:
    """
    Dependencia FastAPI que extrae y valida el JWT del header Authorization.

    Returns:
        str: UUID del usuario autenticado (campo 'sub' del token).

    Raises:
        HTTPException 401: Si el token es inválido, expirado o mal formado.
    """
    token = credentials.credentials

    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
        user_id: str | None = payload.get("sub")

        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token inválido: falta el campo 'sub'.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        return user_id

    except JWTError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Token inválido o expirado: {e}",
            headers={"WWW-Authenticate": "Bearer"},
        ) from e
