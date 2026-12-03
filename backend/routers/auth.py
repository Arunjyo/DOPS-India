from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from datetime import datetime

from database import get_db
from models import User, AuditLog
from auth import (
    verify_password, hash_password, create_access_token,
    create_refresh_token, decode_token, get_current_user
)
from schemas import LoginRequest, TokenResponse, ForgotPasswordRequest, RefreshRequest, UserCreate

router = APIRouter()


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email, User.is_active == True).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    user.last_login = datetime.utcnow()
    db.add(AuditLog(user_id=user.id, action="LOGIN",
                    ip_address=request.client.host if request.client else None))
    db.commit()

    token_data = {"sub": str(user.id), "role": user.role.value}
    return TokenResponse(
        access_token=create_access_token(token_data),
        refresh_token=create_refresh_token(token_data),
        user={"id": user.id, "username": user.username,
              "email": user.email, "role": user.role.value,
              "organization": user.organization},
    )


@router.post("/refresh")
def refresh_token(payload: RefreshRequest):
    data = decode_token(payload.refresh_token)
    if data.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="Invalid refresh token")
    new_token = create_access_token({"sub": data["sub"], "role": data["role"]})
    return {"access_token": new_token, "token_type": "bearer"}


@router.post("/logout")
def logout(request: Request, current_user: User = Depends(get_current_user),
           db: Session = Depends(get_db)):
    db.add(AuditLog(user_id=current_user.id, action="LOGOUT",
                    ip_address=request.client.host if request.client else None))
    db.commit()
    return {"message": "Logged out successfully"}


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email).first()
    # Always return success to prevent email enumeration
    return {"message": "If that email exists, a reset link has been sent."}


@router.post("/register", response_model=dict)
def register_first_admin(payload: UserCreate, db: Session = Depends(get_db)):
    """Only used to seed the first admin account."""
    if db.query(User).count() > 0:
        raise HTTPException(status_code=403, detail="Registration is admin-only after initial setup")
    user = User(
        username=payload.username,
        email=payload.email,
        password_hash=hash_password(payload.password),
        role=payload.role,
        organization=payload.organization,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return {"message": "Admin account created", "id": user.id}
