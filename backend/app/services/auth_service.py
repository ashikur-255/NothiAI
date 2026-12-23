"""Authentication and user management service."""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import AuthenticationError, ConflictError, NotFoundError, PermissionDeniedError
from app.core.security import Role, create_access_token, hash_password, verify_password
from app.database.types import utcnow
from app.models.user import User
from app.repositories.audit_repository import record_audit
from app.schemas.auth import AdminUserCreate, PasswordChange, TokenResponse, UserLogin, UserOut, UserRegister, UserUpdate


def register_user(db: Session, payload: UserRegister, *, ip: str | None = None, acting_user: User | None = None) -> TokenResponse:
    if not settings.ALLOW_REGISTRATION and (acting_user is None or acting_user.role != Role.ADMIN.value):
        raise PermissionDeniedError("Self-registration is disabled")
    email = payload.email.strip().lower()
    existing = db.scalar(select(User).where(func.lower(User.email) == email))
    if existing is not None:
        raise ConflictError("An account with this email already exists")

    user_count = db.scalar(select(func.count(User.id))) or 0
    if user_count == 0:
        # First registered account automatically becomes Admin so a fresh instance can be administered.
        role = Role.ADMIN.value
    elif acting_user is not None and acting_user.role == Role.ADMIN.value and payload.role:
        role = payload.role
    else:
        # Every self-registered user defaults strictly to Viewer (read-only); only an Admin can promote their role.
        role = Role.VIEWER.value

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        role=role,
        is_active=True,
        last_login_at=utcnow(),
    )
    db.add(user)
    db.flush()
    record_audit(db, action="user.register", entity_type="user", entity_id=user.id, user_id=acting_user.id if acting_user else user.id, details={"role": role}, ip_address=ip)
    db.commit()
    db.refresh(user)
    token, expires_in = create_access_token(user.id, user.role, user.token_version)
    return TokenResponse(access_token=token, expires_in=expires_in, user=UserOut.model_validate(user))


def create_user_by_admin(db: Session, payload: AdminUserCreate, *, acting_user: User, ip: str | None = None) -> User:
    email = payload.email.strip().lower()
    existing = db.scalar(select(User).where(func.lower(User.email) == email))
    if existing is not None:
        raise ConflictError("An account with this email already exists")

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        role=payload.role,
        is_active=payload.is_active,
    )
    db.add(user)
    db.flush()
    record_audit(
        db,
        action="user.create",
        entity_type="user",
        entity_id=user.id,
        user_id=acting_user.id,
        details={"email": email, "role": user.role, "is_active": user.is_active},
        ip_address=ip,
    )
    db.commit()
    db.refresh(user)
    return user


def authenticate_user(db: Session, payload: UserLogin, *, ip: str | None = None) -> TokenResponse:
    email = payload.email.strip().lower()
    user = db.scalar(select(User).where(func.lower(User.email) == email))
    if user is None or not verify_password(payload.password, user.hashed_password):
        raise AuthenticationError("Invalid email or password")
    if not user.is_active:
        raise AuthenticationError("Account is disabled")
    user.last_login_at = utcnow()
    record_audit(db, action="user.login", entity_type="user", entity_id=user.id, user_id=user.id, ip_address=ip)
    db.commit()
    db.refresh(user)
    token, expires_in = create_access_token(user.id, user.role, user.token_version)
    return TokenResponse(access_token=token, expires_in=expires_in, user=UserOut.model_validate(user))


def logout_user(db: Session, user: User, *, ip: str | None = None) -> None:
    user.token_version += 1
    record_audit(db, action="user.logout", entity_type="user", entity_id=user.id, user_id=user.id, ip_address=ip)
    db.commit()


def change_password(db: Session, user: User, payload: PasswordChange, *, ip: str | None = None) -> None:
    if not verify_password(payload.current_password, user.hashed_password):
        raise AuthenticationError("Current password is incorrect")
    user.hashed_password = hash_password(payload.new_password)
    user.token_version += 1
    record_audit(db, action="user.password_change", entity_type="user", entity_id=user.id, user_id=user.id, ip_address=ip)
    db.commit()


def list_users(db: Session) -> list[User]:
    return list(db.scalars(select(User).order_by(User.created_at.desc())).all())


def update_user(db: Session, target_id: int, payload: UserUpdate, *, acting_user: User, ip: str | None = None) -> User:
    target = db.get(User, target_id)
    if target is None:
        raise NotFoundError("User not found")
    changes = {}
    if payload.full_name is not None:
        changes["full_name"] = [target.full_name, payload.full_name.strip()]
        target.full_name = payload.full_name.strip()
    if payload.role is not None:
        if target.id == acting_user.id and payload.role != Role.ADMIN.value:
            raise PermissionDeniedError("Admins cannot demote themselves")
        changes["role"] = [target.role, payload.role]
        target.role = payload.role
    if payload.is_active is not None:
        if target.id == acting_user.id and not payload.is_active:
            raise PermissionDeniedError("Admins cannot deactivate themselves")
        changes["is_active"] = [target.is_active, payload.is_active]
        target.is_active = payload.is_active
        if not payload.is_active:
            target.token_version += 1
    record_audit(db, action="user.update", entity_type="user", entity_id=target.id, user_id=acting_user.id, details=changes, ip_address=ip)
    db.commit()
    db.refresh(target)
    return target


def delete_user(db: Session, target_id: int, *, acting_user: User, ip: str | None = None) -> None:
    target = db.get(User, target_id)
    if target is None:
        raise NotFoundError("User not found")
    if target.id == acting_user.id:
        raise PermissionDeniedError("Admins cannot delete their own account")
    if target.role == Role.ADMIN.value:
        active_admins = db.scalar(
            select(func.count(User.id)).where(User.role == Role.ADMIN.value, User.is_active.is_(True))
        ) or 0
        if active_admins <= 1 and target.is_active:
            raise PermissionDeniedError("Cannot delete the last remaining active Admin")
    email = target.email
    role = target.role
    db.delete(target)
    record_audit(
        db,
        action="user.delete",
        entity_type="user",
        entity_id=target_id,
        user_id=acting_user.id,
        details={"email": email, "role": role},
        ip_address=ip,
    )
    db.commit()
