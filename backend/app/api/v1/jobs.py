"""Background processing job inspection and retry endpoints."""
from __future__ import annotations

import math

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.core.security import WRITE_ROLES, get_current_user, require_roles
from app.database.connection import get_db
from app.models.document import Document
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.invoice import ProcessingJobOut
from app.services import job_service

router = APIRouter(prefix="/jobs", tags=["Processing Jobs"])


@router.get("", response_model=PaginatedResponse[ProcessingJobOut])
def list_jobs(
    status: str | None = Query(default=None),
    document_id: int | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows, total = job_service.list_jobs(db, status=status, document_id=document_id, page=page, page_size=page_size)
    return PaginatedResponse(
        items=[ProcessingJobOut.model_validate(j).model_copy(update={"document_name": fname}) for j, fname in rows],
        total=total,
        page=page,
        page_size=page_size,
        pages=max(1, math.ceil(total / page_size)),
    )


@router.get("/{job_id}", response_model=ProcessingJobOut)
def get_job(job_id: int, _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    job, fname = job_service.get_job(db, job_id)
    return ProcessingJobOut.model_validate(job).model_copy(update={"document_name": fname})


@router.post("/{job_id}/retry", response_model=ProcessingJobOut)
def retry_job(
    job_id: int,
    request: Request,
    user: User = Depends(require_roles(*WRITE_ROLES)),
    db: Session = Depends(get_db),
):
    ip = request.client.host if request.client else None
    new_job = job_service.retry_job(db, job_id, user_id=user.id, ip=ip)
    doc = db.get(Document, new_job.document_id)
    return ProcessingJobOut.model_validate(new_job).model_copy(
        update={"document_name": doc.original_filename if doc else None}
    )
