"""
app/schemas/schemas.py
======================
Todos los modelos Pydantic v2 de la API FitMind.

Los schemas tienen dos roles:
  - REQUEST  → validan y parsean el JSON que envía el frontend
  - RESPONSE → definen exactamente qué campos devuelve la API (nunca más)

Convención de nombres:
  - XxxCreate  → datos para crear un recurso (POST)
  - XxxUpdate  → datos para actualizar (PUT/PATCH), campos opcionales
  - XxxOut     → datos que devuelve la API (nunca incluye password_hash)
  - XxxResponse → respuesta final del endpoint (envuelve XxxOut + metadata)
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator


# ══════════════════════════════════════════════════════════════════════════════
# AUTH
# ══════════════════════════════════════════════════════════════════════════════

class RegisterRequest(BaseModel):
    """Datos necesarios para registrar un nuevo usuario."""
    email: EmailStr                              # Pydantic valida formato email
    password: str = Field(min_length=8)          # Mínimo 8 caracteres
    nombre: str = Field(min_length=2, max_length=100)
    rol: str = Field(default="usuario")

    @field_validator("rol")
    @classmethod
    def validate_rol(cls, v: str) -> str:
        """Solo permite roles válidos del sistema."""
        if v not in ("usuario", "entrenador"):
            raise ValueError("El rol debe ser 'usuario' o 'entrenador'.")
        return v

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        """La contraseña debe tener al menos una letra y un número."""
        if not any(c.isalpha() for c in v):
            raise ValueError("La contraseña debe contener al menos una letra.")
        if not any(c.isdigit() for c in v):
            raise ValueError("La contraseña debe contener al menos un número.")
        return v


class LoginRequest(BaseModel):
    """Credenciales de inicio de sesión."""
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    """Respuesta de login con ambos tokens."""
    access_token: str        # JWT de 15 min — se envía en cada request
    refresh_token: str       # JWT de 7 días — solo para renovar el access token
    token_type: str = "bearer"
    rol: str                 # "usuario" o "entrenador" — el frontend puede redirigir al panel correcto


class RefreshRequest(BaseModel):
    """Solicitud de renovación del access token."""
    refresh_token: str


class LogoutRequest(BaseModel):
    """Solicitud de cierre de sesión (revoca el refresh token)."""
    refresh_token: str


# ══════════════════════════════════════════════════════════════════════════════
# USUARIOS / PERFIL
# ══════════════════════════════════════════════════════════════════════════════

class ProfileUpdate(BaseModel):
    """
    Campos actualizables del perfil de usuario.
    Todos opcionales — se actualiza solo lo que viene en el request.
    """
    nombre: Optional[str] = Field(default=None, min_length=2, max_length=100)
    edad: Optional[int] = Field(default=None, ge=1, le=120)
    peso_kg: Optional[float] = Field(default=None, gt=0, le=500)
    altura_cm: Optional[float] = Field(default=None, gt=0, le=300)
    sexo: Optional[str] = None
    objetivo: Optional[str] = None

    # Condiciones médicas (guardrails de la IA)
    tiene_hta: Optional[bool] = None
    tiene_dm2: Optional[bool] = None
    tiene_erc: Optional[bool] = None
    tiene_hipotiroidismo: Optional[bool] = None
    obesidad: Optional[bool] = None

    @field_validator("sexo")
    @classmethod
    def validate_sexo(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in ("masculino", "femenino", "otro"):
            raise ValueError("Sexo debe ser 'masculino', 'femenino' u 'otro'.")
        return v

    @field_validator("objetivo")
    @classmethod
    def validate_objetivo(cls, v: Optional[str]) -> Optional[str]:
        validos = {"bajar peso", "subir peso", "mantener peso", "ganar músculo", "mejorar resistencia"}
        if v is not None and v not in validos:
            raise ValueError(f"Objetivo inválido. Opciones: {', '.join(validos)}")
        return v


class UserOut(BaseModel):
    """Perfil de usuario que devuelve la API. NUNCA incluye password_hash."""
    id: UUID
    email: str
    nombre: str
    rol: str
    edad: Optional[int] = None
    peso_kg: Optional[float] = None
    altura_cm: Optional[float] = None
    sexo: Optional[str] = None
    objetivo: Optional[str] = None
    tiene_hta: bool
    tiene_dm2: bool
    tiene_erc: bool
    tiene_hipotiroidismo: bool
    obesidad: bool
    creado_en: datetime
    actualizado_en: datetime


class ChangePasswordRequest(BaseModel):
    """Cambio de contraseña — requiere la contraseña actual para confirmar identidad."""
    password_actual: str
    password_nuevo: str = Field(min_length=8)

    @field_validator("password_nuevo")
    @classmethod
    def validate_nueva(cls, v: str) -> str:
        if not any(c.isalpha() for c in v):
            raise ValueError("La nueva contraseña debe tener al menos una letra.")
        if not any(c.isdigit() for c in v):
            raise ValueError("La nueva contraseña debe tener al menos un número.")
        return v


# ══════════════════════════════════════════════════════════════════════════════
# NUTRICIÓN — Registro de comidas
# ══════════════════════════════════════════════════════════════════════════════

class FoodLogCreate(BaseModel):
    """Datos para registrar un alimento consumido."""
    alimento: str = Field(min_length=1, max_length=200)
    cantidad_g: float = Field(gt=0, description="Cantidad en gramos")
    calorias: float = Field(ge=0, le=5000, description="Calorías de la porción")
    proteinas_g: float = Field(default=0.0, ge=0)
    carbohidratos_g: float = Field(default=0.0, ge=0)
    grasas_g: float = Field(default=0.0, ge=0)
    fecha: Optional[date] = None  # None = fecha de hoy

    @model_validator(mode="after")
    def set_fecha_default(self) -> "FoodLogCreate":
        """Si no se envía fecha, usar la fecha actual."""
        if self.fecha is None:
            self.fecha = date.today()
        return self


class FoodLogUpdate(BaseModel):
    """Actualizar solo la cantidad (las calorías se recalculan proporcionalmente)."""
    cantidad_g: float = Field(gt=0)


class FoodLogOut(BaseModel):
    """Registro de comida que devuelve la API."""
    id: UUID
    alimento: str
    cantidad_g: float
    calorias: float
    proteinas_g: float
    carbohidratos_g: float
    grasas_g: float
    fecha: date
    hora: str  # "HH:MM:SS"
    creado_en: datetime


class FoodLogSummary(BaseModel):
    """Resumen nutricional de un día."""
    fecha: date
    total_calorias: float
    total_proteinas_g: float
    total_carbohidratos_g: float
    total_grasas_g: float
    comidas: list[FoodLogOut]


# ══════════════════════════════════════════════════════════════════════════════
# EJERCICIO — Registro de entrenamiento
# ══════════════════════════════════════════════════════════════════════════════

class ExerciseLogCreate(BaseModel):
    """Datos para registrar un ejercicio realizado."""
    ejercicio: str = Field(min_length=1, max_length=200)
    series: int = Field(default=0, ge=0)
    repeticiones: int = Field(default=0, ge=0)
    duracion_min: float = Field(default=0.0, ge=0)
    calorias_quemadas: float = Field(default=0.0, ge=0)
    fecha: Optional[date] = None  # None = fecha de hoy

    @model_validator(mode="after")
    def validate_series_or_duracion(self) -> "ExerciseLogCreate":
        """Debe tener series/reps (fuerza) O duración (cardio), no puede ser todo en 0."""
        if self.series == 0 and self.repeticiones == 0 and self.duracion_min == 0:
            raise ValueError("Indica series/repeticiones (fuerza) o duración en minutos (cardio).")
        if self.fecha is None:
            self.fecha = date.today()
        return self


class ExerciseLogOut(BaseModel):
    """Registro de ejercicio que devuelve la API."""
    id: UUID
    ejercicio: str
    series: int
    repeticiones: int
    duracion_min: float
    calorias_quemadas: float
    completado: bool
    fecha: date
    creado_en: datetime


class ExerciseDaySummary(BaseModel):
    """Resumen de ejercicios de un día."""
    fecha: date
    total_calorias_quemadas: float
    ejercicios: list[ExerciseLogOut]


# ══════════════════════════════════════════════════════════════════════════════
# PESO — Historial de progreso
# ══════════════════════════════════════════════════════════════════════════════

class WeightLogCreate(BaseModel):
    """Registrar una pesada en el historial."""
    peso_kg: float = Field(gt=0, le=500)
    fecha: Optional[date] = None  # None = hoy

    @model_validator(mode="after")
    def set_fecha(self) -> "WeightLogCreate":
        if self.fecha is None:
            self.fecha = date.today()
        return self


class WeightLogOut(BaseModel):
    """Entrada del historial de peso."""
    id: UUID
    peso_kg: float
    fecha: date
    creado_en: datetime


# ══════════════════════════════════════════════════════════════════════════════
# DASHBOARD — Resumen general
# ══════════════════════════════════════════════════════════════════════════════

class DashboardOut(BaseModel):
    """Resumen del día para la pantalla principal del usuario."""
    fecha: date
    # Nutrición
    calorias_consumidas: float
    proteinas_g: float
    carbohidratos_g: float
    grasas_g: float
    # Ejercicio
    calorias_quemadas: float
    ejercicios_registrados: int
    # Balance
    balance_calorico: float       # consumidas - quemadas
    tmb_estimada: float           # Mifflin-St Jeor
    objetivo: Optional[str]       # "bajar peso", "ganar músculo", etc.
    # Alertas
    alerta_meseta: bool = False   # True si lleva 14 días sin cambio de peso


# ══════════════════════════════════════════════════════════════════════════════
# PLANES SEMANALES
# ══════════════════════════════════════════════════════════════════════════════

class WeeklyPlanCreate(BaseModel):
    """Crear un plan semanal (alimentario o de entrenamiento)."""
    tipo: str
    titulo: Optional[str] = None
    contenido: Any = Field(description="JSON libre con el contenido del plan")

    @field_validator("tipo")
    @classmethod
    def validate_tipo(cls, v: str) -> str:
        if v not in ("alimentario", "entrenamiento"):
            raise ValueError("Tipo debe ser 'alimentario' o 'entrenamiento'.")
        return v


class WeeklyPlanOut(BaseModel):
    """Plan semanal que devuelve la API."""
    id: UUID
    tipo: str
    titulo: Optional[str]
    contenido: Any
    activo: bool
    assigned_by: Optional[UUID]   # UUID del entrenador si fue asignado
    creado_en: datetime


# ══════════════════════════════════════════════════════════════════════════════
# ENTRENADOR — Módulo B2B
# ══════════════════════════════════════════════════════════════════════════════

class InviteCodeOut(BaseModel):
    """Código de invitación generado por un entrenador."""
    codigo: str
    expira_en: datetime


class UseInviteCodeRequest(BaseModel):
    """Un usuario acepta la invitación de un entrenador."""
    codigo: str


class ClientOut(BaseModel):
    """Vista del cliente desde el panel del entrenador."""
    id: UUID
    nombre: str
    email: str
    objetivo: Optional[str]
    peso_kg: Optional[float]
    altura_cm: Optional[float]
    vinculado_en: datetime
    # Resumen de adherencia
    dias_con_registro_ultimo_mes: Optional[int] = None


class AssignPlanRequest(BaseModel):
    """El entrenador asigna un plan a un cliente."""
    client_id: UUID
    tipo: str
    titulo: Optional[str] = None
    contenido: Any

    @field_validator("tipo")
    @classmethod
    def validate_tipo(cls, v: str) -> str:
        if v not in ("alimentario", "entrenamiento"):
            raise ValueError("Tipo debe ser 'alimentario' o 'entrenamiento'.")
        return v


class ClientDetailOut(BaseModel):
    """Detalle completo de un cliente para el panel del entrenador."""
    perfil: UserOut
    calorias_hoy: float
    ejercicios_hoy: int
    plan_alimentario_activo: Optional[WeeklyPlanOut]
    plan_entrenamiento_activo: Optional[WeeklyPlanOut]
    ultimo_peso: Optional[float]
    adherencia_porcentaje: float   # % de días con registro en los últimos 30 días


# ══════════════════════════════════════════════════════════════════════════════
# CHAT — Integración con el microservicio IA
# ══════════════════════════════════════════════════════════════════════════════

class ChatRequest(BaseModel):
    """Mensaje enviado al agente FitMind IA."""
    message: str = Field(min_length=1, max_length=2000)
    session_id: Optional[str] = None   # None = crear nueva sesión


class ChatResponse(BaseModel):
    """Respuesta del agente FitMind IA."""
    session_id: str     # UUID de la sesión (nuevo o existente)
    response: str       # Respuesta en texto del agente
    from_cache: bool = False


class ChatSessionOut(BaseModel):
    """Sesión de chat listada en el historial."""
    id: str
    titulo: str
    creado_en: datetime
    ultimo_mensaje: datetime


# ══════════════════════════════════════════════════════════════════════════════
# RESPUESTAS GENÉRICAS
# ══════════════════════════════════════════════════════════════════════════════

class MessageResponse(BaseModel):
    """Respuesta simple con un mensaje de confirmación."""
    message: str


class HistorialDia(BaseModel):
    """Resumen de un día en el historial."""
    fecha: date
    calorias_consumidas: float
    calorias_quemadas: float
    balance: float
