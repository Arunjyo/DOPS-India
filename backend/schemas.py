"""
Pydantic schemas for request/response validation
"""
from pydantic import BaseModel, EmailStr, Field
from typing import Optional, List, Dict, Any
from datetime import datetime
from models import UserRole, AlertLevel, AlertStatus, ModelType


# ── Auth ───────────────────────────────────────────────────────────────────────
class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: Dict[str, Any]


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class RefreshRequest(BaseModel):
    refresh_token: str


# ── Users ──────────────────────────────────────────────────────────────────────
class UserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    email: EmailStr
    password: str = Field(..., min_length=8)
    role: UserRole = UserRole.viewer
    organization: Optional[str] = None


class UserUpdate(BaseModel):
    username: Optional[str] = None
    email: Optional[EmailStr] = None
    role: Optional[UserRole] = None
    organization: Optional[str] = None
    is_active: Optional[bool] = None


class UserResponse(BaseModel):
    id: int
    username: str
    email: str
    role: UserRole
    organization: Optional[str]
    is_active: bool
    last_login: Optional[datetime]
    created_at: datetime

    class Config:
        from_attributes = True


# ── Data ───────────────────────────────────────────────────────────────────────
class DataQualityResponse(BaseModel):
    completeness: float
    accuracy: float
    timeliness: float
    total_records: int
    issues: List[str]


class ValidationResponse(BaseModel):
    valid: bool
    rows_valid: int
    rows_invalid: int
    errors: List[str]
    warnings: List[str]


# ── Models ─────────────────────────────────────────────────────────────────────
class TrainRequest(BaseModel):
    model_config = {'protected_namespaces': ()}
    model_type: ModelType
    disease_id: int
    hyperparameters: Optional[Dict[str, Any]] = {}
    location_ids: Optional[List[int]] = None


class TrainJobResponse(BaseModel):
    job_id: str
    status: str
    message: str


class TrainStatusResponse(BaseModel):
    model_config = {'protected_namespaces': ()}
    job_id: str
    status: str
    progress: int
    logs: Optional[str]
    model_id: Optional[int]


class ModelResponse(BaseModel):
    id: int
    name: str
    type: ModelType
    disease_id: int
    hyperparameters: Optional[Dict]
    metrics: Optional[Dict]
    feature_importance: Optional[Dict]
    is_production: bool
    created_at: datetime

    class Config:
        from_attributes = True


# ── Predictions ────────────────────────────────────────────────────────────────
class PredictionRequest(BaseModel):
    model_config = {'protected_namespaces': ()}
    disease_id: int
    location_ids: Optional[List[int]] = None
    horizon_weeks: int = Field(default=1, ge=1, le=4)
    model_id: Optional[int] = None


class PredictionResponse(BaseModel):
    id: int
    disease_id: int
    location_id: int
    state_code: Optional[str] = None
    state_name: Optional[str] = None
    target_date: datetime
    horizon_weeks: int
    predicted_cases: float
    outbreak_probability: float
    confidence_lower: float
    confidence_upper: float
    created_at: datetime

    class Config:
        from_attributes = True


class MapDataPoint(BaseModel):
    state_code: str
    state_name: str
    latitude: float
    longitude: float
    outbreak_probability: float
    predicted_cases: float
    alert_level: str


# ── Alerts ─────────────────────────────────────────────────────────────────────
class AlertResponse(BaseModel):
    id: int
    alert_level: AlertLevel
    message: str
    recommended_actions: Optional[str]
    status: AlertStatus
    sent_at: datetime
    acknowledged_at: Optional[datetime]

    class Config:
        from_attributes = True


class ThresholdUpdate(BaseModel):
    disease_id: int
    low_threshold: float = Field(ge=0, le=1)
    medium_threshold: float = Field(ge=0, le=1)
    high_threshold: float = Field(ge=0, le=1)
    critical_threshold: float = Field(ge=0, le=1)


# ── Audit ──────────────────────────────────────────────────────────────────────
class AuditLogResponse(BaseModel):
    id: int
    user_id: int
    action: str
    resource: Optional[str]
    details: Optional[str]
    ip_address: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True
