"""Authentication & user management endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.core.security import ADMIN_ROLES, get_current_user, require_roles
from app.database.connection import get_db
from app.models.user import User
from app.schemas.auth import PasswordChange, TokenResponse, UserLogin, UserOut, UserRegister, UserUpdate
from app.schemas.common import MessageResponse
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.post("/register", response_model=TokenResponse, status_code=201)
def register(payload: UserRegister, request: Request, db: Session = Depends(get_db)):
    return auth_service.register_user(db, payload, ip=_client_ip(request))


@router.post("/login", response_model=TokenResponse)
def login(payload: UserLogin, request: Request, db: Session = Depends(get_db)):
    return auth_service.authenticate_user(db, payload, ip=_client_ip(request))


@router.post("/token", response_model=TokenResponse, include_in_schema=False)
def login_oauth_form(request: Request, form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    return auth_service.authenticate_user(db, UserLogin(email=form.username, password=form.password), ip=_client_ip(request))


@router.post("/logout", response_model=MessageResponse)
def logout(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    auth_service.logout_user(db, user, ip=_client_ip(request))
    return MessageResponse(message="Logged out successfully")


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return UserOut.model_validate(user)


@router.post("/change-password", response_model=MessageResponse)
def change_password(
    payload: PasswordChange, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    auth_service.change_password(db, user, payload, ip=_client_ip(request))
    return MessageResponse(message="Password updated. Please sign in again.")


@router.get("/users", response_model=list[UserOut])
def list_users(_admin: User = Depends(require_roles(*ADMIN_ROLES)), db: Session = Depends(get_db)):
    return [UserOut.model_validate(u) for u in auth_service.list_users(db)]


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(
    user_id: int,
    payload: UserUpdate,
    request: Request,
    admin: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
):
    updated = auth_service.update_user(db, user_id, payload, acting_user=admin, ip=_client_ip(request))
    return UserOut.model_validate(updated)
