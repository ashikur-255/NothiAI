"""Background document processing tasks (Celery in production, thread pool in local dev, sync in tests)."""
from __future__ import annotations

import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import ExtractionError, ProcessingError
from app.core.logging import get_logger
from app.database.connection import session_scope
from app.database.types import utcnow
from app.models.base import DocumentStatus, JobStatus
from app.models.document import Document
from app.models.processing_job import ProcessingJob
from app.services.extraction_service import process_and_extract_document
from app.workers.celery_app import celery_app

logger = get_logger(__name__)

_executor: ThreadPoolExecutor | None = None
_executor_lock = threading.Lock()


def _get_executor() -> ThreadPoolExecutor:
    global _executor
    with _executor_lock:
        if _executor is None:
            _executor = ThreadPoolExecutor(max_workers=settings.THREAD_WORKERS, thread_name_prefix="doc-worker")
        return _executor


def run_processing_job(job_id: int) -> dict:
    """Execute a single ProcessingJob end-to-end with progress updates, retries, and clean error capture."""
    started_monotonic = time.monotonic()

    with session_scope() as db:
        job = db.get(ProcessingJob, job_id)
        if job is None:
            logger.error("ProcessingJob %s not found", job_id)
            return {"status": "missing"}
        if job.status in (JobStatus.COMPLETED.value, JobStatus.CANCELLED.value):
            return {"status": job.status}
        doc = db.get(Document, job.document_id)
        if doc is None:
            job.status = JobStatus.FAILED.value
            job.error_message = "Associated document not found"
            job.completed_at = utcnow()
            return {"status": "failed"}

        now = utcnow()
        job.status = JobStatus.PROCESSING.value
        job.attempts += 1
        job.started_at = job.started_at or now
        job.heartbeat_at = now
        job.progress = 5
        job.current_step = "Starting document processing"
        job.error_message = None
        job.error_details = None

        doc.status = DocumentStatus.PROCESSING.value
        doc.processing_started_at = now
        doc.error_code = None
        doc.error_message = None

    def update_progress(pct: int, step: str, active_db: Session | None = None) -> None:
        if active_db is not None and active_db.bind is not None and active_db.bind.dialect.name == "sqlite":
            # SQLite allows only one concurrent writer; update progress on the active session.
            p_job = active_db.get(ProcessingJob, job_id)
            if p_job is not None:
                p_job.progress = max(p_job.progress, min(pct, 99))
                p_job.current_step = step[:128]
                p_job.heartbeat_at = utcnow()
                if pct >= 80 and p_job.status == JobStatus.PROCESSING.value:
                    p_job.status = JobStatus.VALIDATING.value
                    p_doc = active_db.get(Document, p_job.document_id)
                    if p_doc is not None:
                        p_doc.status = DocumentStatus.VALIDATING.value
            return
        # On PostgreSQL, the outer transaction holds a row lock on `documents` (never `processing_jobs`).
        # Update `processing_jobs` in an independent short transaction for live progress visibility,
        # and update `documents.status` on `active_db` to avoid self-deadlocking on the `documents` row.
        with session_scope() as p_db:
            p_job = p_db.get(ProcessingJob, job_id)
            if p_job is not None:
                p_job.progress = max(p_job.progress, min(pct, 99))
                p_job.current_step = step[:128]
                p_job.heartbeat_at = utcnow()
                if pct >= 80 and p_job.status == JobStatus.PROCESSING.value:
                    p_job.status = JobStatus.VALIDATING.value
        if active_db is not None and pct >= 80:
            p_doc = active_db.get(Document, doc_id)
            if p_doc is not None and p_doc.status == DocumentStatus.PROCESSING.value:
                p_doc.status = DocumentStatus.VALIDATING.value

    try:
        with session_scope() as db:
            job = db.get(ProcessingJob, job_id)
            doc_id = job.document_id
            doc = db.get(Document, doc_id)
            invoices = process_and_extract_document(
                db, doc, progress=lambda pct, step: update_progress(pct, step, db)
            )

            elapsed_ms = int((time.monotonic() - started_monotonic) * 1000)
            now = utcnow()
            needs_review = any(
                inv.validation_status in ("errors", "warnings") or inv.review_status == "needs_review"
                for inv in invoices
            ) or (not invoices)
            final_doc_status = DocumentStatus.NEEDS_REVIEW.value if needs_review else DocumentStatus.COMPLETED.value
            final_job_status = JobStatus.NEEDS_REVIEW.value if needs_review else JobStatus.COMPLETED.value

            doc.status = final_doc_status
            doc.processing_completed_at = now
            doc.processing_time_ms = elapsed_ms

            job.status = final_job_status
            job.progress = 100
            job.current_step = "Completed (review required)" if needs_review else "Completed"
            job.completed_at = now
            job.heartbeat_at = now
            return {"status": final_job_status, "invoices": len(invoices), "elapsed_ms": elapsed_ms}

    except (ProcessingError, ExtractionError, Exception) as exc:
        logger.exception("ProcessingJob %s failed: %s", job_id, exc)
        retryable = getattr(exc, "retryable", False)
        err_code = getattr(exc, "code", type(exc).__name__)
        elapsed_ms = int((time.monotonic() - started_monotonic) * 1000)
        with session_scope() as db:
            job = db.get(ProcessingJob, job_id)
            if job is not None:
                doc = db.get(Document, job.document_id)
                now = utcnow()
                job.status = JobStatus.FAILED.value
                job.current_step = "Failed"
                job.error_message = str(exc)[:2000]
                job.error_details = {"code": err_code, "type": type(exc).__name__, "retryable": retryable}
                job.completed_at = now
                job.heartbeat_at = now
                if doc is not None:
                    doc.status = DocumentStatus.FAILED.value
                    doc.error_code = str(err_code)[:64]
                    doc.error_message = str(exc)[:2000]
                    doc.processing_completed_at = now
                    doc.processing_time_ms = elapsed_ms
        if retryable:
            raise
        return {"status": "failed", "error": str(exc)}


@celery_app.task(bind=True, name="documents.process_job", max_retries=3, default_retry_delay=15)
def process_document_task(self, job_id: int) -> dict:
    try:
        return run_processing_job(job_id)
    except Exception as exc:
        if self.request.retries < self.max_retries:
            raise self.retry(exc=exc, countdown=15 * (2 ** self.request.retries))
        return {"status": "failed", "error": str(exc)}


def dispatch_job(job_id: int, db: Session | None = None) -> str:
    """Dispatch a job via Celery, local thread pool, or synchronously (tests)."""
    backend = settings.TASK_BACKEND
    if backend == "celery":
        try:
            async_res = process_document_task.delay(job_id)
            task_id = str(async_res.id)
            if db is not None:
                job = db.get(ProcessingJob, job_id)
                if job is not None:
                    job.task_id = task_id
                    db.commit()
            return task_id
        except Exception as exc:
            logger.warning("Celery broker unavailable (%s); falling back to local thread worker", exc)
            backend = "thread"

    task_id = f"{backend}-{uuid.uuid4().hex[:12]}"
    if db is not None:
        job = db.get(ProcessingJob, job_id)
        if job is not None:
            job.task_id = task_id
            db.commit()

    if backend == "sync":
        run_processing_job(job_id)
    else:
        _get_executor().submit(run_processing_job, job_id)
    return task_id
