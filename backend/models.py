"""
SQLAlchemy ORM Models - Disease Outbreak Prediction System
"""
from sqlalchemy import (
    Column, Integer, String, Float, Boolean, DateTime, Text,
    ForeignKey, JSON, Enum as SAEnum
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from database import Base
import enum


class UserRole(str, enum.Enum):
    admin = "admin"
    epidemiologist = "epidemiologist"
    viewer = "viewer"


class AlertLevel(str, enum.Enum):
    low = "low"
    medium = "medium"
    high = "high"
    critical = "critical"


class AlertStatus(str, enum.Enum):
    active = "active"
    acknowledged = "acknowledged"
    resolved = "resolved"


class ModelType(str, enum.Enum):
    lstm = "lstm"
    random_forest = "random_forest"
    ensemble = "ensemble"


# ── Users ──────────────────────────────────────────────────────────────────────
class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    email = Column(String(100), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(SAEnum(UserRole), default=UserRole.viewer, nullable=False)
    organization = Column(String(100))
    is_active = Column(Boolean, default=True)
    last_login = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    audit_logs = relationship("AuditLog", back_populates="user")


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    action = Column(String(100), nullable=False)
    resource = Column(String(100))
    details = Column(Text)
    ip_address = Column(String(45))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User", back_populates="audit_logs")


# ── Reference Data ─────────────────────────────────────────────────────────────
class Disease(Base):
    __tablename__ = "diseases"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, nullable=False)
    transmission_type = Column(String(100))
    incubation_days = Column(Integer)
    description = Column(Text)

    case_surveillance = relationship("CaseSurveillance", back_populates="disease")
    ml_models = relationship("MLModel", back_populates="disease")
    predictions = relationship("Prediction", back_populates="disease")


class Location(Base):
    __tablename__ = "locations"
    id = Column(Integer, primary_key=True, index=True)
    state_code = Column(String(10), nullable=False)
    state_name = Column(String(100), nullable=False)
    district_name = Column(String(100))
    latitude = Column(Float)
    longitude = Column(Float)
    population = Column(Integer)

    case_surveillance = relationship("CaseSurveillance", back_populates="location")
    environmental_data = relationship("EnvironmentalData", back_populates="location")
    predictions = relationship("Prediction", back_populates="location")


# ── Surveillance & Environmental ───────────────────────────────────────────────
class CaseSurveillance(Base):
    __tablename__ = "case_surveillance"
    id = Column(Integer, primary_key=True, index=True)
    disease_id = Column(Integer, ForeignKey("diseases.id"), nullable=False)
    location_id = Column(Integer, ForeignKey("locations.id"), nullable=False)
    report_date = Column(DateTime(timezone=True), nullable=False)
    case_count = Column(Integer, default=0)
    death_count = Column(Integer, default=0)
    hospitalized_count = Column(Integer, default=0)
    source = Column(String(100))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    disease = relationship("Disease", back_populates="case_surveillance")
    location = relationship("Location", back_populates="case_surveillance")


class EnvironmentalData(Base):
    __tablename__ = "environmental_data"
    id = Column(Integer, primary_key=True, index=True)
    location_id = Column(Integer, ForeignKey("locations.id"), nullable=False)
    measurement_date = Column(DateTime(timezone=True), nullable=False)
    temperature = Column(Float)
    rainfall = Column(Float)
    humidity = Column(Float)
    wind_speed = Column(Float)
    vegetation_index = Column(Float)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    location = relationship("Location", back_populates="environmental_data")


# ── ML Models & Predictions ────────────────────────────────────────────────────
class MLModel(Base):
    __tablename__ = "ml_models"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    type = Column(SAEnum(ModelType), nullable=False)
    disease_id = Column(Integer, ForeignKey("diseases.id"), nullable=False)
    hyperparameters = Column(JSON)
    metrics = Column(JSON)          # rmse, mae, accuracy, f1_score
    feature_importance = Column(JSON)
    mlflow_run_id = Column(String(100))
    is_production = Column(Boolean, default=False)
    file_path = Column(String(255))
    created_by = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    disease = relationship("Disease", back_populates="ml_models")
    predictions = relationship("Prediction", back_populates="model")


class TrainingJob(Base):
    __tablename__ = "training_jobs"
    id = Column(Integer, primary_key=True, index=True)
    job_id = Column(String(50), unique=True, nullable=False)
    model_type = Column(SAEnum(ModelType), nullable=False)
    disease_id = Column(Integer, ForeignKey("diseases.id"))
    status = Column(String(20), default="pending")   # pending, running, completed, failed
    progress = Column(Integer, default=0)
    logs = Column(Text)
    result_model_id = Column(Integer, ForeignKey("ml_models.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    completed_at = Column(DateTime(timezone=True))


class Prediction(Base):
    __tablename__ = "predictions"
    id = Column(Integer, primary_key=True, index=True)
    model_id = Column(Integer, ForeignKey("ml_models.id"), nullable=False)
    disease_id = Column(Integer, ForeignKey("diseases.id"), nullable=False)
    location_id = Column(Integer, ForeignKey("locations.id"), nullable=False)
    target_date = Column(DateTime(timezone=True), nullable=False)
    horizon_weeks = Column(Integer, default=1)
    predicted_cases = Column(Float)
    outbreak_probability = Column(Float)
    confidence_lower = Column(Float)
    confidence_upper = Column(Float)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    model = relationship("MLModel", back_populates="predictions")
    disease = relationship("Disease", back_populates="predictions")
    location = relationship("Location", back_populates="predictions")
    alerts = relationship("Alert", back_populates="prediction")


class Alert(Base):
    __tablename__ = "alerts"
    id = Column(Integer, primary_key=True, index=True)
    prediction_id = Column(Integer, ForeignKey("predictions.id"), nullable=True)
    disease_id = Column(Integer, ForeignKey("diseases.id"))
    location_id = Column(Integer, ForeignKey("locations.id"))
    alert_level = Column(SAEnum(AlertLevel), nullable=False)
    message = Column(Text, nullable=False)
    recommended_actions = Column(Text)
    status = Column(SAEnum(AlertStatus), default=AlertStatus.active)
    sent_at = Column(DateTime(timezone=True), server_default=func.now())
    acknowledged_at = Column(DateTime(timezone=True))
    acknowledged_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    resolved_at = Column(DateTime(timezone=True))

    prediction = relationship("Prediction", back_populates="alerts")


class AlertThreshold(Base):
    __tablename__ = "alert_thresholds"
    id = Column(Integer, primary_key=True, index=True)
    disease_id = Column(Integer, ForeignKey("diseases.id"), nullable=False)
    low_threshold = Column(Float, default=0.25)
    medium_threshold = Column(Float, default=0.50)
    high_threshold = Column(Float, default=0.75)
    critical_threshold = Column(Float, default=0.90)
    updated_by = Column(Integer, ForeignKey("users.id"))
    updated_at = Column(DateTime(timezone=True), server_default=func.now())


class DataUpload(Base):
    __tablename__ = "data_uploads"
    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String(255), nullable=False)
    file_type = Column(String(20))
    disease_id = Column(Integer, ForeignKey("diseases.id"))
    rows_processed = Column(Integer, default=0)
    rows_failed = Column(Integer, default=0)
    status = Column(String(20), default="processing")
    validation_report = Column(JSON)
    uploaded_by = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
