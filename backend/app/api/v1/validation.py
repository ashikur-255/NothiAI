"""Validation errors endpoints."""
from __future__ import annotations

import math

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.core.security import REVIEW_ROLES, get_current_user, require_roles
from app.database.connection import get_db
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.invoice import ValidationIssueOut, ValidationIssueResolve
from app.services import validation_service

router = APIRouter(prefix="/validation-errors", tags=["Validation"])


@router.get("", response_model=PaginatedResponse[ValidationIssueOut])
def list_validation_errors(
    severity: str | None = Query(default=None),
    status: str | None = Query(default=None),
    category: str | None = Query(default=None),
    invoice_id: int | None = Query(default=None),
    document_id: int | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows, total = validation_service.list_validation_errors(
        db,
        severity=severity,
        status=status,
        category=category,
        invoice_id=invoice_id,
        document_id=document_id,
        page=page,
        page_size=page_size,
    )
    items = [
        ValidationIssueOut.model_validate(issue).model_copy(
            update={"invoice_number": inv_no, "document_name": doc_name}
        )
        for issue, inv_no, doc_name in rows
    ]
    return PaginatedResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        pages=max(1, math.ceil(total / page_size)),
    )


@router.patch("/{issue_id}", response_model=ValidationIssueOut)
def resolve_validation_error(
    issue_id: int,
    payload: ValidationIssueResolve,
    request: Request,
    user: User = Depends(require_roles(*REVIEW_ROLES)),
    db: Session = Depends(get_db),
):
    ip = request.client.host if request.client else None
    issue = validation_service.resolve_validation_issue(
        db,
        issue_id,
        status=payload.status,
        resolution_note=payload.resolution_note,
        user_id=user.id,
        ip=ip,
    )
    return ValidationIssueOut.model_validate(issue)
