"""
Disease Outbreak Prediction System - FastAPI Backend
Main application entry point
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager
import logging

from config import settings, DISEASES_CONFIG
from database import engine, Base, SessionLocal
from models import Disease, AlertThreshold
from routers import auth, data, models, predictions, alerts, users, reports

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def _sync_diseases():
    """Ensure all diseases from central config and default thresholds exist in DB."""
    db = SessionLocal()
    try:
        for item in DISEASES_CONFIG:
            existing = db.query(Disease).filter(Disease.id == item["id"]).first()
            if not existing:
                existing = db.query(Disease).filter(Disease.name == item["name"]).first()
            if not existing:
                d = Disease(
                    id=item["id"],
                    name=item["name"],
                    transmission_type=item["transmission_type"],
                    incubation_days=item["incubation_days"],
                    description=item["description"],
                )
                db.add(d)
                db.flush()
                disease_id = d.id
            else:
                disease_id = existing.id

            if not db.query(AlertThreshold).filter(AlertThreshold.disease_id == disease_id).first():
                db.add(AlertThreshold(disease_id=disease_id))
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.warning("Could not sync diseases on startup: %s", exc)
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: create tables and sync central diseases config
    Base.metadata.create_all(bind=engine)
    _sync_diseases()
    logger.info("Database tables created/verified")
    yield
    # Shutdown
    logger.info("Application shutting down")


app = FastAPI(
    title=settings.APP_NAME,
    description="ML-based infectious disease outbreak prediction system for India (DOPS India)",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers
app.include_router(auth.router, prefix="/api/auth", tags=["Authentication"])
app.include_router(data.router, prefix="/api/data", tags=["Data Management"])
app.include_router(models.router, prefix="/api/models", tags=["ML Models"])
app.include_router(predictions.router, prefix="/api/predictions", tags=["Predictions"])
app.include_router(alerts.router, prefix="/api/alerts", tags=["Alerts"])
app.include_router(users.router, prefix="/api/users", tags=["User Management"])
app.include_router(reports.router, prefix="/api/reports", tags=["Reports"])


@app.get("/api/health")
def health_check():
    return {"status": "healthy", "app": settings.APP_NAME}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
