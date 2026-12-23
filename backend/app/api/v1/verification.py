"""Cross-document verification endpoints (PDF-to-PDF and PDF-to-Excel/CSV)."""
from __future__ import annotations

import math

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import ADMIN_ROLES, VERIFICATION_ROLES, get_current_user, require_roles
from app.database.connection import get_db
from app.models.document import Document
from app.models.user import User
from app.schemas.common import MessageResponse, PaginatedResponse
from app.schemas.invoice import VerificationCreate, VerificationOut, VerificationResultOut
from app.services import verification_service

router = APIRouter(prefix="/verifications", tags=["Cross-Document Verification"])


def _enrich(db: Session, cvs: list) -> list[VerificationOut]:
    doc_ids = {cid for cv in cvs for cid in (cv.source_document_id, cv.target_document_id)}
    names = dict(db.execute(select(Document.id, Document.original_filename).where(Document.id.in_(doc_ids))).all()) if doc_ids else {}
    return [
        VerificationOut(
            id=cv.id,
            verification_type=cv.verification_type,
            source_document_id=cv.source_document_id,
            target_document_id=cv.target_document_id,
            source_document_name=names.get(cv.source_document_id),
            target_document_name=names.get(cv.target_document_id),
            status=cv.status,
            match_score=cv.match_score,
            summary=cv.summary,
            notes=cv.notes,
            created_by_id=cv.created_by_id,
            created_at=cv.created_at,
            results=[VerificationResultOut.model_validate(r) for r in cv.results],
        )
        for cv in cvs
    ]


@router.get("", response_model=PaginatedResponse[VerificationOut])
def list_verifications(
    verification_type: str | None = Query(default=None),
    status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows, total = verification_service.list_verifications(
        db, verification_type=verification_type, status=status, page=page, page_size=page_size
    )
    return PaginatedResponse(
        items=_enrich(db, rows),
        total=total,
        page=page,
        page_size=page_size,
        pages=max(1, math.ceil(total / page_size)),
    )


@router.post("", response_model=VerificationOut, status_code=201)
def create_verification(
    payload: VerificationCreate,
    request: Request,
    user: User = Depends(require_roles(*VERIFICATION_ROLES)),
    db: Session = Depends(get_db),
):
    ip = request.client.host if request.client else None
    cv = verification_service.run_verification(
        db,
        source_document_id=payload.source_document_id,
        target_document_id=payload.target_document_id,
        verification_type=payload.verification_type,
        notes=payload.notes,
        user_id=user.id,
        ip=ip,
    )
    return _enrich(db, [cv])[0]


@router.get("/{verification_id}", response_model=VerificationOut)
def get_verification(verification_id: int, _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    cv = verification_service.get_verification(db, verification_id)
    return _enrich(db, [cv])[0]


@router.delete("/{verification_id}", response_model=MessageResponse)
def delete_verification(
    verification_id: int,
    request: Request,
    user: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
):
    ip = request.client.host if request.client else None
    verification_service.delete_verification(db, verification_id, user_id=user.id, ip=ip)
    return MessageResponse(message=f"Verification report {verification_id} deleted")
