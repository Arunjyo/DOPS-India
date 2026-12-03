from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.orm import Session
from typing import List
import uuid
import pandas as pd
from datetime import datetime

from database import get_db
from models import (
    User,
    MLModel,
    TrainingJob,
    CaseSurveillance,
    EnvironmentalData,
    ModelType,
)
from auth import require_epidemiologist, get_current_user
from schemas import TrainRequest, TrainJobResponse, TrainStatusResponse, ModelResponse
from ml_pipeline import train_lstm, train_random_forest, train_ensemble

router = APIRouter()


def _run_training(job_id: str, payload: TrainRequest, user_id: int, db_url: str):
    """Background training task: merges surveillance + weather data per state & disease."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    engine = create_engine(db_url)
    SessionLocal = sessionmaker(bind=engine)
    db = SessionLocal()

    job = db.query(TrainingJob).filter(TrainingJob.job_id == job_id).first()
    if not job:
        db.close()
        return

    try:
        job.status = "running"
        job.progress = 10
        db.commit()

        case_q = db.query(CaseSurveillance).filter(
            CaseSurveillance.disease_id == payload.disease_id
        )
        if payload.location_ids:
            case_q = case_q.filter(CaseSurveillance.location_id.in_(payload.location_ids))
        case_rows = case_q.order_by(CaseSurveillance.report_date).all()

        env_q = db.query(EnvironmentalData)
        if payload.location_ids:
            env_q = env_q.filter(EnvironmentalData.location_id.in_(payload.location_ids))
        env_rows = env_q.order_by(EnvironmentalData.measurement_date).all()

        case_df = pd.DataFrame(
            [
                {
                    "report_date": pd.to_datetime(r.report_date).normalize(),
                    "location_id": r.location_id,
                    "case_count": r.case_count,
                    "death_count": r.death_count,
                }
                for r in case_rows
            ]
        )

        if env_rows and not case_df.empty:
            env_df = pd.DataFrame(
                [
                    {
                        "report_date": pd.to_datetime(e.measurement_date).normalize(),
                        "location_id": e.location_id,
                        "avg_temp": e.temperature,
                        "rainfall_mm": e.rainfall,
                        "humidity": e.humidity,
                    }
                    for e in env_rows
                ]
            )
            env_df = (
                env_df.groupby(["location_id", "report_date"], as_index=False)
                .mean(numeric_only=True)
            )
            df = case_df.merge(env_df, on=["location_id", "report_date"], how="left")
        else:
            df = case_df
            if not df.empty:
                df["avg_temp"] = 28.0
                df["rainfall_mm"] = 50.0
                df["humidity"] = 65.0

        job.progress = 35
        db.commit()

        hp = payload.hyperparameters or {}
        if payload.model_type == ModelType.lstm:
            metrics, path, extra = train_lstm(df, hp)
            fi = {}
        elif payload.model_type == ModelType.random_forest:
            metrics, path, fi = train_random_forest(df, hp)
            extra = hp
        else:
            metrics, path, fi = train_ensemble(df, hp)
            extra = hp

        job.progress = 85
        db.commit()

        model = MLModel(
            name=f"{payload.model_type.value.upper()}_{datetime.utcnow().strftime('%Y%m%d_%H%M')}",
            type=payload.model_type,
            disease_id=payload.disease_id,
            hyperparameters=extra or hp,
            metrics=metrics,
            feature_importance=fi or {},
            file_path=path,
            is_production=False,
            created_by=user_id,
        )
        db.add(model)
        db.flush()

        job.status = "completed"
        job.progress = 100
        job.result_model_id = model.id
        job.completed_at = datetime.utcnow()
        job.logs = (
            f"Trained per-state & per-disease model on {len(df)} records.\n"
            f"RMSE: {metrics.get('rmse', 0):.3f} | MAE: {metrics.get('mae', 0):.3f} | "
            f"Accuracy: {metrics.get('accuracy', 0):.2%} | F1: {metrics.get('f1_score', 0):.3f}"
        )
        db.commit()

    except Exception as e:
        job.status = "failed"
        job.logs = str(e)
        db.commit()
    finally:
        db.close()


@router.post("/train", response_model=TrainJobResponse)
def train_model(
    payload: TrainRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(require_epidemiologist),
    db: Session = Depends(get_db),
):
    from config import settings

    job_id = str(uuid.uuid4())
    job = TrainingJob(
        job_id=job_id,
        model_type=payload.model_type,
        disease_id=payload.disease_id,
        status="pending",
    )
    db.add(job)
    db.commit()

    background_tasks.add_task(
        _run_training, job_id, payload, current_user.id, settings.DATABASE_URL
    )
    return TrainJobResponse(
        job_id=job_id, status="pending", message="Training started in background"
    )


@router.get("/status/{job_id}", response_model=TrainStatusResponse)
def get_training_status(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = db.query(TrainingJob).filter(TrainingJob.job_id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return TrainStatusResponse(
        job_id=job.job_id,
        status=job.status,
        progress=job.progress,
        logs=job.logs,
        model_id=job.result_model_id,
    )


@router.get("", response_model=List[ModelResponse])
def list_models(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return db.query(MLModel).order_by(MLModel.created_at.desc()).all()


@router.post("/{model_id}/deploy")
def deploy_model(
    model_id: int,
    current_user: User = Depends(require_epidemiologist),
    db: Session = Depends(get_db),
):
    model = db.query(MLModel).filter(MLModel.id == model_id).first()
    if not model:
        raise HTTPException(status_code=404, detail="Model not found")
    db.query(MLModel).filter(
        MLModel.disease_id == model.disease_id, MLModel.is_production == True
    ).update({"is_production": False})
    model.is_production = True
    db.commit()
    return {"message": f"Model {model_id} deployed to production"}


@router.get("/{model_id}/performance")
def model_performance(
    model_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    model = db.query(MLModel).filter(MLModel.id == model_id).first()
    if not model:
        raise HTTPException(status_code=404, detail="Model not found")
    return {
        "model_id": model.id,
        "name": model.name,
        "type": model.type,
        "metrics": model.metrics,
        "feature_importance": model.feature_importance,
        "is_production": model.is_production,
    }
