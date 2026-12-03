from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime

from database import get_db
from models import User, Alert, AlertStatus, AlertThreshold
from auth import get_current_user, require_epidemiologist
from schemas import AlertResponse, ThresholdUpdate

router = APIRouter()


@router.get("", response_model=List[AlertResponse])
def list_alerts(
    status: Optional[str] = Query(None),
    disease_id: Optional[int] = Query(None),
    limit: int = Query(50, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Alert)
    if status:
        q = q.filter(Alert.status == status)
    if disease_id:
        q = q.filter(Alert.disease_id == disease_id)
    return q.order_by(Alert.sent_at.desc()).limit(limit).all()


@router.post("/{alert_id}/acknowledge")
def acknowledge_alert(
    alert_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    alert = db.query(Alert).filter(Alert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    if alert.status != AlertStatus.active:
        raise HTTPException(status_code=400, detail="Alert is not in active state")
    alert.status = AlertStatus.acknowledged
    alert.acknowledged_at = datetime.utcnow()
    alert.acknowledged_by = current_user.id
    db.commit()
    return {"message": "Alert acknowledged", "alert_id": alert_id}


@router.post("/{alert_id}/resolve")
def resolve_alert(
    alert_id: int,
    current_user: User = Depends(require_epidemiologist),
    db: Session = Depends(get_db),
):
    alert = db.query(Alert).filter(Alert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    alert.status = AlertStatus.resolved
    alert.resolved_at = datetime.utcnow()
    db.commit()
    return {"message": "Alert resolved", "alert_id": alert_id}


@router.put("/thresholds")
def update_thresholds(
    payload: ThresholdUpdate,
    current_user: User = Depends(require_epidemiologist),
    db: Session = Depends(get_db),
):
    threshold = db.query(AlertThreshold).filter(
        AlertThreshold.disease_id == payload.disease_id
    ).first()
    if not threshold:
        threshold = AlertThreshold(disease_id=payload.disease_id)
        db.add(threshold)

    threshold.low_threshold = payload.low_threshold
    threshold.medium_threshold = payload.medium_threshold
    threshold.high_threshold = payload.high_threshold
    threshold.critical_threshold = payload.critical_threshold
    threshold.updated_by = current_user.id
    db.commit()
    return {"message": "Thresholds updated successfully"}


@router.get("/thresholds/{disease_id}")
def get_thresholds(disease_id: int, current_user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    t = db.query(AlertThreshold).filter(AlertThreshold.disease_id == disease_id).first()
    if not t:
        return {"disease_id": disease_id, "low": 0.25, "medium": 0.50, "high": 0.75, "critical": 0.90}
    return {"disease_id": disease_id, "low": t.low_threshold, "medium": t.medium_threshold,
            "high": t.high_threshold, "critical": t.critical_threshold}
