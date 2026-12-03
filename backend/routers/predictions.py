from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Optional

from database import get_db
from models import User, Prediction, MLModel, Location, Alert, AlertThreshold, AlertLevel
from auth import require_epidemiologist, get_current_user
from schemas import PredictionRequest, PredictionResponse, MapDataPoint
from ml_pipeline import generate_predictions

router = APIRouter()


def _determine_alert_level(prob: float, thresholds) -> AlertLevel:
    if thresholds is None:
        if prob >= 0.90:
            return AlertLevel.critical
        if prob >= 0.75:
            return AlertLevel.high
        if prob >= 0.50:
            return AlertLevel.medium
        return AlertLevel.low
    if prob >= thresholds.critical_threshold:
        return AlertLevel.critical
    if prob >= thresholds.high_threshold:
        return AlertLevel.high
    if prob >= thresholds.medium_threshold:
        return AlertLevel.medium
    return AlertLevel.low


def _serialize_prediction(pred: Prediction, loc: Optional[Location]) -> PredictionResponse:
    return PredictionResponse(
        id=pred.id,
        disease_id=pred.disease_id,
        location_id=pred.location_id,
        state_code=loc.state_code if loc else None,
        state_name=loc.state_name if loc else None,
        target_date=pred.target_date,
        horizon_weeks=pred.horizon_weeks,
        predicted_cases=pred.predicted_cases,
        outbreak_probability=pred.outbreak_probability,
        confidence_lower=pred.confidence_lower,
        confidence_upper=pred.confidence_upper,
        created_at=pred.created_at,
    )


@router.post("/generate", response_model=List[PredictionResponse])
def generate(
    payload: PredictionRequest,
    current_user: User = Depends(require_epidemiologist),
    db: Session = Depends(get_db),
):
    model = None
    if payload.model_id:
        model = db.query(MLModel).filter(MLModel.id == payload.model_id).first()
    if not model:
        model = db.query(MLModel).filter(
            MLModel.disease_id == payload.disease_id, MLModel.is_production == True
        ).first()
    if not model:
        raise HTTPException(
            status_code=404,
            detail="No production model found for this disease. Train and deploy a model first.",
        )

    all_locs = db.query(Location).all()
    loc_by_id = {loc.id: loc for loc in all_locs}
    location_ids = payload.location_ids or [loc.id for loc in all_locs]

    raw = generate_predictions(model, location_ids, payload.horizon_weeks, db)
    thresholds = db.query(AlertThreshold).filter(
        AlertThreshold.disease_id == payload.disease_id
    ).first()

    saved = []
    for r in raw:
        pred = Prediction(
            model_id=model.id,
            disease_id=payload.disease_id,
            **r,
        )
        db.add(pred)
        db.flush()

        level = _determine_alert_level(r["outbreak_probability"], thresholds)
        if level in (AlertLevel.medium, AlertLevel.high, AlertLevel.critical):
            loc = loc_by_id.get(r["location_id"])
            db.add(
                Alert(
                    prediction_id=pred.id,
                    disease_id=payload.disease_id,
                    location_id=r["location_id"],
                    alert_level=level,
                    message=(
                        f"{level.value.upper()} outbreak risk detected in "
                        f"{loc.state_name if loc else 'Unknown'}. "
                        f"Predicted cases: {r['predicted_cases']:.0f}, "
                        f"Probability: {r['outbreak_probability']:.1%}"
                    ),
                    recommended_actions=_get_recommendations(level),
                )
            )
        saved.append(pred)

    db.commit()
    for p in saved:
        db.refresh(p)
    return [_serialize_prediction(p, loc_by_id.get(p.location_id)) for p in saved]


@router.get("", response_model=List[PredictionResponse])
def list_predictions(
    disease_id: Optional[int] = Query(None),
    location_id: Optional[int] = Query(None),
    horizon_weeks: Optional[int] = Query(None),
    limit: int = Query(100, le=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Prediction, Location).join(Location, Prediction.location_id == Location.id)
    if disease_id:
        q = q.filter(Prediction.disease_id == disease_id)
    if location_id:
        q = q.filter(Prediction.location_id == location_id)
    if horizon_weeks:
        q = q.filter(Prediction.horizon_weeks == horizon_weeks)
    rows = q.order_by(Prediction.created_at.desc()).limit(limit).all()
    return [_serialize_prediction(pred, loc) for pred, loc in rows]


@router.get("/map-data", response_model=List[MapDataPoint])
def map_data(
    disease_id: int = Query(...),
    horizon_weeks: int = Query(1),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    preds = (
        db.query(Prediction, Location)
        .join(Location, Prediction.location_id == Location.id)
        .filter(
            Prediction.disease_id == disease_id,
            Prediction.horizon_weeks == horizon_weeks,
        )
        .order_by(Prediction.created_at.desc())
        .limit(200)
        .all()
    )
    thresholds = db.query(AlertThreshold).filter(
        AlertThreshold.disease_id == disease_id
    ).first()

    seen = set()
    results = []
    for pred, loc in preds:
        if loc.state_code in seen:
            continue
        seen.add(loc.state_code)
        level = _determine_alert_level(pred.outbreak_probability, thresholds)
        results.append(
            MapDataPoint(
                state_code=loc.state_code,
                state_name=loc.state_name,
                latitude=loc.latitude or 20.5937,
                longitude=loc.longitude or 78.9629,
                outbreak_probability=pred.outbreak_probability,
                predicted_cases=pred.predicted_cases,
                alert_level=level.value,
            )
        )
    return results


@router.get("/{prediction_id}", response_model=PredictionResponse)
def get_prediction(
    prediction_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pred = db.query(Prediction).filter(Prediction.id == prediction_id).first()
    if not pred:
        raise HTTPException(status_code=404, detail="Prediction not found")
    loc = db.query(Location).filter(Location.id == pred.location_id).first()
    return _serialize_prediction(pred, loc)


def _get_recommendations(level: AlertLevel) -> str:
    recs = {
        AlertLevel.low: "Continue routine IDSP surveillance. No immediate action required.",
        AlertLevel.medium: "Increase surveillance frequency. Alert district health facilities. Prepare rapid response teams.",
        AlertLevel.high: "Activate state emergency response protocol. Deploy rapid response teams. Issue public health advisory.",
        AlertLevel.critical: "IMMEDIATE ACTION REQUIRED. Declare outbreak. Mobilize all resources. Notify IDSP / NCDC India and WHO.",
    }
    return recs.get(level, "Monitor situation closely.")
