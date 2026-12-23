"""Dashboard statistics, measured analytics, system settings info, and audit log endpoints."""
from __future__ import annotations

import math

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.security import MANAGER_ROLES, get_current_user, require_roles
from app.database.connection import get_db
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.invoice import AuditLogOut
from app.services import analytics_service

router = APIRouter(prefix="/analytics", tags=["Analytics & Dashboard"])


@router.get("/dashboard")
def dashboard_summary(_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return analytics_service.get_dashboard_summary(db)


@router.get("/metrics")
def analytics_metrics(
    days: int | None = Query(default=None, ge=1, le=365),
    file_type: str | None = Query(default=None),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return analytics_service.get_analytics_metrics(db, days=days, file_type=file_type)


@router.get("/system")
def system_info(_user: User = Depends(require_roles(*MANAGER_ROLES)), db: Session = Depends(get_db)):
    return analytics_service.get_system_config_info(db)


@router.get("/audit-logs", response_model=PaginatedResponse[AuditLogOut])
def audit_logs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
    _user: User = Depends(require_roles(*MANAGER_ROLES)),
    db: Session = Depends(get_db),
):
    rows, total = analytics_service.list_audit_logs(db, page=page, page_size=page_size)
    return PaginatedResponse(
        items=[AuditLogOut.model_validate(a).model_copy(update={"user_email": email}) for a, email in rows],
        total=total,
        page=page,
        page_size=page_size,
        pages=max(1, math.ceil(total / page_size)),
    )
