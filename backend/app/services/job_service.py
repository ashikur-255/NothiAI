"""Background processing job management: enqueue, deduplicate active jobs, retry, list."""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import ConflictError, NotFoundError
from app.database.types import utcnow
from app.models.base import ACTIVE_JOB_STATUSES, DocumentStatus, JobStatus
from app.models.document import Document
from app.models.processing_job import ProcessingJob
from app.repositories.audit_repository import record_audit
from app.workers.document_tasks import dispatch_job


def _recover_stale_jobs(db: Session, document_id: int) -> None:
    cutoff = utcnow() - timedelta(seconds=settings.JOB_STALE_AFTER_SECONDS)
    stale = db.scalars(
        select(ProcessingJob).where(
            ProcessingJob.document_id == document_id,
            ProcessingJob.status.in_(ACTIVE_JOB_STATUSES),
            ProcessingJob.updated_at < cutoff,
        )
    ).all()
    for job in stale:
        job.status = JobStatus.FAILED.value
        job.error_message = "Worker timed out (stale job recovered)"
        job.completed_at = utcnow()


def enqueue_document_job(
    db: Session,
    document: Document,
    *,
    job_type: str = "process",
    user_id: int | None = None,
    ip: str | None = None,
) -> ProcessingJob:
    _recover_stale_jobs(db, document.id)
    active = db.scalar(
        select(ProcessingJob).where(
            ProcessingJob.document_id == document.id,
            ProcessingJob.status.in_(ACTIVE_JOB_STATUSES),
        )
    )
    if active is not None:
        raise ConflictError(f"Document {document.id} already has an active processing job (#{active.id})")

    job = ProcessingJob(
        document_id=document.id,
        job_type=job_type,
        status=JobStatus.QUEUED.value,
        progress=0,
        current_step="Queued for processing",
        max_attempts=settings.JOB_MAX_ATTEMPTS,
        created_by_id=user_id,
    )
    document.status = DocumentStatus.QUEUED.value
    document.error_code = None
    document.error_message = None
    db.add(job)
    db.flush()
    record_audit(
        db,
        action=f"job.{job_type}",
        entity_type="processing_job",
        entity_id=job.id,
        user_id=user_id,
        details={"document_id": document.id},
        ip_address=ip,
    )
    db.commit()
    db.refresh(job)
    dispatch_job(job.id, db=db)
    db.refresh(job)
    return job


def retry_job(db: Session, job_id: int, *, user_id: int | None = None, ip: str | None = None) -> ProcessingJob:
    job = db.get(ProcessingJob, job_id)
    if job is None:
        raise NotFoundError("Processing job not found")
    doc = db.get(Document, job.document_id)
    if doc is None:
        raise NotFoundError("Associated document not found")
    return enqueue_document_job(db, doc, job_type="reprocess", user_id=user_id, ip=ip)


def list_jobs(
    db: Session,
    *,
    status: str | None = None,
    document_id: int | None = None,
    page: int = 1,
    page_size: int = 25,
) -> tuple[list[tuple[ProcessingJob, str | None]], int]:
    stmt = select(ProcessingJob, Document.original_filename).join(Document, Document.id == ProcessingJob.document_id)
    count_stmt = select(func.count(ProcessingJob.id))
    if status:
        stmt = stmt.where(ProcessingJob.status == status)
        count_stmt = count_stmt.where(ProcessingJob.status == status)
    if document_id:
        stmt = stmt.where(ProcessingJob.document_id == document_id)
        count_stmt = count_stmt.where(ProcessingJob.document_id == document_id)
    total = db.scalar(count_stmt) or 0
    rows = db.execute(
        stmt.order_by(ProcessingJob.created_at.desc(), ProcessingJob.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return [(r[0], r[1]) for r in rows], total


def get_job(db: Session, job_id: int) -> tuple[ProcessingJob, str | None]:
    row = db.execute(
        select(ProcessingJob, Document.original_filename)
        .join(Document, Document.id == ProcessingJob.document_id)
        .where(ProcessingJob.id == job_id)
    ).first()
    if row is None:
        raise NotFoundError("Processing job not found")
    return row[0], row[1]
