"""
app/core/security.py
====================
Todo lo relacionado con seguridad en FitMind API:
  - Hashear y verificar contraseñas con bcrypt
  - Crear access tokens (JWT de 15 min) y refresh tokens (JWT de 7 días)
  - Dependencia FastAPI get_current_user para proteger endpoints con JWT

Conceptos clave:
  - bcrypt: algoritmo de hashing que aplica salt automático y es lento a propósito
    (dificulta ataques de fuerza bruta). Cost factor=12 = ~250ms por hash.
  - JWT: JSON Web Token = header.payload.signature en base64. El payload contiene
    el user_id (campo 'sub') y la expiración. Se firma con JWT_SECRET_KEY.
  - Access token: vida corta (15 min). Se envía en cada request.
  - Refresh token: vida larga (7 días). Solo se usa para obtener nuevo access token.
"""

from __future__ import annotations

import hashlib                              # Para hashear refresh tokens antes de guardarlos
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt             # Librería para crear y verificar JWT
from passlib.context import CryptContext   # Wrapper de bcrypt

from app.core.config import settings

# ── Configuración de bcrypt ────────────────────────────────────────────────────
# CryptContext maneja el hashing. schemes=["bcrypt"] usa bcrypt.
# deprecated="auto" actualiza hashes viejos automáticamente si cambia el algoritmo.
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# ── Bearer token extractor ─────────────────────────────────────────────────────
# HTTPBearer lee el header "Authorization: Bearer <token>" automáticamente
_bearer = HTTPBearer(auto_error=True)


# ──────────────────────────────────────────────────────────────────────────────
# CONTRASEÑAS
# ──────────────────────────────────────────────────────────────────────────────

def hash_password(password: str) -> str:
    """
    Convierte una contraseña en texto plano a un hash bcrypt seguro.
    El salt se genera automáticamente y se incluye en el hash resultante.
    Ejemplo: "miPassword123" → "$2b$12$randomSalt...hashResultante"

    Args:
        password: Contraseña en texto plano del usuario.

    Returns:
        String con el hash bcrypt listo para guardar en la base de datos.
    """
    return pwd_context.hash(password)  # Genera salt + hashea en un paso


def verify_password(plain: str, hashed: str) -> bool:
    """
    Verifica que una contraseña en texto plano coincida con su hash bcrypt.
    Extrae el salt del hash guardado, hashea el texto plano y los compara.

    Args:
        plain:  Contraseña que el usuario escribió en el login.
        hashed: Hash guardado en la base de datos.

    Returns:
        True si coinciden, False si no.
    """
    return pwd_context.verify(plain, hashed)  # verify extrae el salt del hash


# ──────────────────────────────────────────────────────────────────────────────
# TOKENS JWT
# ──────────────────────────────────────────────────────────────────────────────

def create_access_token(user_id: str, rol: str) -> str:
    """
    Genera un JWT de corta duración (access token) para autenticar requests.

    El payload contiene:
      - sub: user_id (estándar JWT para el "sujeto" del token)
      - rol: "usuario" o "entrenador" (para autorización)
      - type: "access" (para diferenciarlo del refresh token)
      - exp: timestamp de expiración (15 min desde ahora)

    Args:
        user_id: UUID del usuario como string.
        rol:     Rol del usuario ("usuario" o "entrenador").

    Returns:
        JWT firmado como string.
    """
    # Calculamos cuándo expira: ahora + 15 minutos (en UTC para evitar problemas de zona horaria)
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=settings.jwt_access_expire_minutes
    )

    payload = {
        "sub": user_id,    # subject — identificador del usuario
        "rol": rol,        # para control de acceso basado en roles
        "type": "access",  # para rechazar refresh tokens usados como access tokens
        "exp": expire,     # JWT estándar — jose lo verifica automáticamente
    }

    # jwt.encode firma el payload con la clave secreta usando el algoritmo HS256
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def create_refresh_token(user_id: str) -> str:
    """
    Genera un JWT de larga duración (refresh token) para renovar el access token.

    Este token SOLO sirve para llamar a POST /auth/refresh.
    Si se usa en otro endpoint, será rechazado por el type check.

    Args:
        user_id: UUID del usuario como string.

    Returns:
        JWT firmado como string.
    """
    expire = datetime.now(timezone.utc) + timedelta(
        days=settings.jwt_refresh_expire_days
    )

    payload = {
        "sub": user_id,
        "type": "refresh",  # Marca especial para que NO sirva como access token
        "exp": expire,
    }

    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def hash_token(token: str) -> str:
    """
    Genera un hash SHA-256 del refresh token para guardarlo en la base de datos.

    NO guardamos el refresh token en texto plano en la DB — si la DB se filtra,
    los refresh tokens no sirven porque están hasheados.

    Args:
        token: Refresh token JWT en texto plano.

    Returns:
        Hash SHA-256 como string hexadecimal.
    """
    return hashlib.sha256(token.encode()).hexdigest()


def decode_token(token: str) -> dict:
    """
    Decodifica y verifica un JWT.

    Verifica automáticamente:
      - La firma (con jwt_secret_key)
      - La expiración (campo 'exp')
      - El algoritmo

    Args:
        token: JWT a decodificar.

    Returns:
        Payload del JWT como diccionario.

    Raises:
        JWTError: Si el token es inválido, expirado o mal formado.
    """
    return jwt.decode(
        token,
        settings.jwt_secret_key,
        algorithms=[settings.jwt_algorithm],
    )


# ──────────────────────────────────────────────────────────────────────────────
# DEPENDENCIAS FASTAPI
# ──────────────────────────────────────────────────────────────────────────────

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(_bearer),
) -> dict:
    """
    Dependencia FastAPI que extrae y valida el JWT del header Authorization.

    Se usa en endpoints protegidos con: user = Depends(get_current_user)

    Flujo:
      1. HTTPBearer extrae el token del header "Authorization: Bearer <token>"
      2. Decodificamos y verificamos el JWT
      3. Verificamos que sea un access token (no refresh)
      4. Devolvemos el payload para que el endpoint lo use

    Args:
        credentials: Inyectado automáticamente por FastAPI desde el header.

    Returns:
        Dict con "user_id" (str UUID) y "rol" (str).

    Raises:
        HTTPException 401: Token inválido, expirado o de tipo incorrecto.
    """
    # Error estándar para no dar pistas sobre qué falló exactamente
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Token inválido o expirado. Inicia sesión de nuevo.",
        headers={"WWW-Authenticate": "Bearer"},  # Estándar RFC 6750
    )

    try:
        # Extraemos el token string del objeto HTTPAuthorizationCredentials
        payload = decode_token(credentials.credentials)

        # Verificamos que sea access token, no refresh token
        if payload.get("type") != "access":
            raise credentials_exception

        # Extraemos el user_id del campo estándar 'sub'
        user_id: Optional[str] = payload.get("sub")
        if not user_id:
            raise credentials_exception

        # Devolvemos lo mínimo necesario para los endpoints
        return {"user_id": user_id, "rol": payload.get("rol", "usuario")}

    except JWTError:
        # JWTError cubre: token expirado, firma inválida, mal formado
        raise credentials_exception


async def require_trainer(
    current_user: dict = Depends(get_current_user),
) -> dict:
    """
    Dependencia que verifica que el usuario sea entrenador.

    Se usa en endpoints exclusivos de entrenadores:
        trainer = Depends(require_trainer)

    Args:
        current_user: Inyectado por get_current_user.

    Returns:
        El mismo dict del usuario si es entrenador.

    Raises:
        HTTPException 403: Si el usuario no tiene rol de entrenador.
    """
    if current_user["rol"] != "entrenador":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Esta acción requiere permisos de entrenador.",
        )
    return current_user
