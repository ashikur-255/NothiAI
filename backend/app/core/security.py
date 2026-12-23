"""Password hashing, JWT handling, authentication and role-based authorization dependencies."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Callable

import bcrypt
import jwt
from fastapi import Depends, Request
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import AuthenticationError, PermissionDeniedError
from app.database.connection import get_db


class Role(str, Enum):
    ADMIN = "admin"
    FINANCE_MANAGER = "finance_manager"
    REVIEWER = "reviewer"
    VIEWER = "viewer"


# Capability groups
WRITE_ROLES = (Role.ADMIN, Role.FINANCE_MANAGER, Role.REVIEWER)
REVIEW_ROLES = (Role.ADMIN, Role.FINANCE_MANAGER, Role.REVIEWER)
APPROVE_ROLES = (Role.ADMIN, Role.FINANCE_MANAGER)
VERIFICATION_ROLES = (Role.ADMIN, Role.FINANCE_MANAGER)
MANAGER_ROLES = (Role.ADMIN, Role.FINANCE_MANAGER)
ADMIN_ROLES = (Role.ADMIN,)

ROLE_PERMISSIONS: dict[str, dict[str, bool]] = {
    Role.ADMIN.value: {
        "view_workspace": True,
        "upload_documents": True,
        "reprocess_documents": True,
        "delete_documents": True,
        "edit_invoices": True,
        "approve_invoices": True,
        "delete_invoices": True,
        "resolve_validation": True,
        "run_verifications": True,
        "delete_verifications": True,
        "retry_jobs": True,
        "view_audit_logs": True,
        "view_system_config": True,
        "manage_users": True,
    },
    Role.FINANCE_MANAGER.value: {
        "view_workspace": True,
        "upload_documents": True,
        "reprocess_documents": True,
        "delete_documents": False,
        "edit_invoices": True,
        "approve_invoices": True,
        "delete_invoices": False,
        "resolve_validation": True,
        "run_verifications": True,
        "delete_verifications": False,
        "retry_jobs": True,
        "view_audit_logs": True,
        "view_system_config": True,
        "manage_users": False,
    },
    Role.REVIEWER.value: {
        "view_workspace": True,
        "upload_documents": True,
        "reprocess_documents": True,
        "delete_documents": False,
        "edit_invoices": True,
        "approve_invoices": False,
        "delete_invoices": False,
        "resolve_validation": True,
        "run_verifications": False,
        "delete_verifications": False,
        "retry_jobs": True,
        "view_audit_logs": False,
        "view_system_config": False,
        "manage_users": False,
    },
    Role.VIEWER.value: {
        "view_workspace": True,
        "upload_documents": False,
        "reprocess_documents": False,
        "delete_documents": False,
        "edit_invoices": False,
        "approve_invoices": False,
        "delete_invoices": False,
        "resolve_validation": False,
        "run_verifications": False,
        "delete_verifications": False,
        "retry_jobs": False,
        "view_audit_logs": False,
        "view_system_config": False,
        "manage_users": False,
    },
}


def get_role_permissions(role: str) -> dict[str, bool]:
    return dict(ROLE_PERMISSIONS.get(role, ROLE_PERMISSIONS[Role.VIEWER.value]))

oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{settings.API_V1_PREFIX}/auth/token", auto_error=False)


def hash_password(password: str) -> str:
    # bcrypt only uses the first 72 bytes; enforce at schema level too.
    return bcrypt.hashpw(password.encode("utf-8")[:72], bcrypt.gensalt(rounds=12)).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8")[:72], hashed.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def create_access_token(user_id: int, role: str, token_version: int, expires_minutes: int | None = None) -> tuple[str, int]:
    expire_minutes = expires_minutes or settings.ACCESS_TOKEN_EXPIRE_MINUTES
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "role": role,
        "ver": token_version,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=expire_minutes)).timestamp()),
        "jti": uuid.uuid4().hex,
        "type": "access",
    }
    token = jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return token, expire_minutes * 60


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except jwt.ExpiredSignatureError as exc:
        raise AuthenticationError("Token has expired") from exc
    except jwt.PyJWTError as exc:
        raise AuthenticationError("Invalid authentication token") from exc


def get_current_user(request: Request, token: str | None = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    from app.models.user import User  # local import to avoid cycles

    if not token:
        raise AuthenticationError("Not authenticated")
    payload = decode_token(token)
    if payload.get("type") != "access":
        raise AuthenticationError("Invalid token type")
    try:
        user_id = int(payload["sub"])
    except (KeyError, ValueError) as exc:
        raise AuthenticationError("Invalid token subject") from exc
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise AuthenticationError("User not found or inactive")
    if payload.get("ver") != user.token_version:
        raise AuthenticationError("Token has been revoked")
    request.state.user_id = user.id
    return user


def require_roles(*roles: Role) -> Callable:
    allowed = {r.value for r in roles}

    def dependency(user=Depends(get_current_user)):
        if user.role not in allowed:
            raise PermissionDeniedError("You do not have permission to perform this action")
        return user

    return dependency
