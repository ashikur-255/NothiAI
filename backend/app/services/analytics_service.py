"""Real measured dashboard statistics, analytics metrics, audit logs and system info."""
from __future__ import annotations

from collections import defaultdict
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.types import pgvector_enabled_for_dialect, utcnow
from app.models.audit_log import AuditLog
from app.models.base import DocumentStatus, InvoiceReviewStatus, IssueStatus
from app.models.document import Document
from app.models.invoice import Invoice, InvoiceCorrection
from app.models.processing_job import ProcessingJob
from app.models.user import User
from app.models.validation import ValidationIssue
from app.models.verification import CrossVerification
from app.processors.ocr_processor import ocr_engine_name


def get_dashboard_summary(db: Session) -> dict:
    doc_counts = dict(db.execute(select(Document.status, func.count(Document.id)).group_by(Document.status)).all())
    total_docs = sum(doc_counts.values())
    succeeded_docs = doc_counts.get(DocumentStatus.COMPLETED.value, 0) + doc_counts.get(DocumentStatus.NEEDS_REVIEW.value, 0)
    processing_docs = (
        doc_counts.get(DocumentStatus.UPLOADED.value, 0)
        + doc_counts.get(DocumentStatus.QUEUED.value, 0)
        + doc_counts.get(DocumentStatus.PROCESSING.value, 0)
        + doc_counts.get(DocumentStatus.VALIDATING.value, 0)
    )
    failed_docs = doc_counts.get(DocumentStatus.FAILED.value, 0)

    total_invoices = db.scalar(select(func.count(Invoice.id))) or 0
    pending_reviews = (
        db.scalar(
            select(func.count(Invoice.id)).where(
                Invoice.review_status.in_([InvoiceReviewStatus.NEEDS_REVIEW.value, InvoiceReviewStatus.PENDING.value])
            )
        )
        or 0
    )
    open_validation_errors = (
        db.scalar(select(func.count(ValidationIssue.id)).where(ValidationIssue.status == IssueStatus.OPEN.value)) or 0
    )
    duplicate_invoices = db.scalar(select(func.count(Invoice.id)).where(Invoice.is_duplicate.is_(True))) or 0

    # Daily volume over last 14 days
    since = utcnow() - timedelta(days=13)
    recent_docs_for_chart = db.scalars(select(Document).where(Document.created_at >= since)).all()
    buckets: dict[str, dict[str, int]] = defaultdict(lambda: {"completed": 0, "needs_review": 0, "failed": 0, "processing": 0, "total": 0})
    for d in recent_docs_for_chart:
        day = d.created_at.strftime("%Y-%m-%d")
        buckets[day]["total"] += 1
        if d.status == DocumentStatus.COMPLETED.value:
            buckets[day]["completed"] += 1
        elif d.status == DocumentStatus.NEEDS_REVIEW.value:
            buckets[day]["needs_review"] += 1
        elif d.status == DocumentStatus.FAILED.value:
            buckets[day]["failed"] += 1
        else:
            buckets[day]["processing"] += 1
    chart = []
    for i in range(14):
        day = (since + timedelta(days=i)).strftime("%Y-%m-%d")
        chart.append({"date": day, **buckets[day]})

    # Validation summary by category
    val_by_cat = [
        {"category": cat, "count": cnt}
        for cat, cnt in db.execute(
            select(ValidationIssue.category, func.count(ValidationIssue.id))
            .where(ValidationIssue.status == IssueStatus.OPEN.value)
            .group_by(ValidationIssue.category)
        ).all()
    ]

    recent_uploads = [
        {
            "id": d.id,
            "original_filename": d.original_filename,
            "file_type": d.file_type,
            "file_size": d.file_size,
            "status": d.status,
            "processing_time_ms": d.processing_time_ms,
            "created_at": d.created_at.isoformat(),
        }
        for d in db.scalars(select(Document).order_by(Document.created_at.desc()).limit(6)).all()
    ]

    recent_jobs = [
        {
            "id": j.id,
            "document_id": j.document_id,
            "document_name": fname,
            "status": j.status,
            "progress": j.progress,
            "current_step": j.current_step,
            "created_at": j.created_at.isoformat(),
        }
        for j, fname in db.execute(
            select(ProcessingJob, Document.original_filename)
            .join(Document, Document.id == ProcessingJob.document_id)
            .order_by(ProcessingJob.created_at.desc())
            .limit(6)
        ).all()
    ]

    recent_verifications = []
    cvs = db.scalars(select(CrossVerification).order_by(CrossVerification.created_at.desc()).limit(5)).all()
    doc_ids = {cid for cv in cvs for cid in (cv.source_document_id, cv.target_document_id)}
    doc_names = dict(db.execute(select(Document.id, Document.original_filename).where(Document.id.in_(doc_ids))).all()) if doc_ids else {}
    for cv in cvs:
        recent_verifications.append(
            {
                "id": cv.id,
                "verification_type": cv.verification_type,
                "source_document_id": cv.source_document_id,
                "target_document_id": cv.target_document_id,
                "source_document_name": doc_names.get(cv.source_document_id),
                "target_document_name": doc_names.get(cv.target_document_id),
                "status": cv.status,
                "match_score": cv.match_score,
                "created_at": cv.created_at.isoformat(),
            }
        )

    return {
        "counts": {
            "total_documents": total_docs,
            "successfully_processed": succeeded_docs,
            "processing": processing_docs,
            "failed_documents": failed_docs,
            "pending_reviews": pending_reviews,
            "total_invoices": total_invoices,
            "validation_errors": open_validation_errors,
            "duplicate_invoices": duplicate_invoices,
        },
        "processing_chart": chart,
        "validation_summary": val_by_cat,
        "recent_uploads": recent_uploads,
        "recent_activity": recent_jobs,
        "recent_verifications": recent_verifications,
    }


def get_analytics_metrics(db: Session) -> dict:
    """Compute real measured system metrics directly from stored records — zero fabricated numbers."""
    total_docs = db.scalar(select(func.count(Document.id))) or 0
    succeeded = (
        db.scalar(
            select(func.count(Document.id)).where(
                Document.status.in_([DocumentStatus.COMPLETED.value, DocumentStatus.NEEDS_REVIEW.value])
            )
        )
        or 0
    )
    failed = db.scalar(select(func.count(Document.id)).where(Document.status == DocumentStatus.FAILED.value)) or 0
    doc_success_rate = round((succeeded / total_docs) * 100, 2) if total_docs else None
    failure_rate = round((failed / total_docs) * 100, 2) if total_docs else None

    times = [
        t
        for t in db.scalars(select(Document.processing_time_ms).where(Document.processing_time_ms.is_not(None))).all()
        if t is not None
    ]
    avg_ms = round(sum(times) / len(times), 1) if times else None
    p95_ms = sorted(times)[int(0.95 * (len(times) - 1))] if times else None

    # Measured field extraction accuracy on reviewed/approved invoices based on human corrections:
    # For every reviewed invoice (approved or corrected), 8 core fields are evaluated;
    # any core field that was NOT corrected by a human counts as correctly extracted.
    core_fields = ("invoice_number", "invoice_date", "supplier_name", "customer_name", "subtotal", "tax", "total", "currency")
    reviewed_invoices = db.scalars(
        select(Invoice).where(Invoice.reviewed_at.is_not(None))
    ).all()
    evaluated_fields = 0
    correct_fields = 0
    if reviewed_invoices:
        inv_ids = [i.id for i in reviewed_invoices]
        corrected_pairs = set(
            db.execute(
                select(InvoiceCorrection.invoice_id, InvoiceCorrection.field_name).where(
                    InvoiceCorrection.invoice_id.in_(inv_ids),
                    InvoiceCorrection.field_name.in_(core_fields),
                )
            ).all()
        )
        for inv in reviewed_invoices:
            for f in core_fields:
                evaluated_fields += 1
                if (inv.id, f) not in corrected_pairs:
                    correct_fields += 1
    field_accuracy_pct = round((correct_fields / evaluated_fields) * 100, 2) if evaluated_fields else None

    # Average extraction confidence across all invoices
    avg_conf = db.scalar(select(func.avg(Invoice.overall_confidence)).where(Invoice.overall_confidence.is_not(None)))
    avg_confidence_pct = round(float(avg_conf) * 100, 2) if avg_conf is not None else None

    by_file_type = [
        {"file_type": ft, "count": cnt, "avg_ms": round(float(avg_t), 1) if avg_t is not None else None}
        for ft, cnt, avg_t in db.execute(
            select(Document.file_type, func.count(Document.id), func.avg(Document.processing_time_ms)).group_by(Document.file_type)
        ).all()
    ]
    by_validation_rule = [
        {"rule_code": code, "severity": sev, "count": cnt}
        for code, sev, cnt in db.execute(
            select(ValidationIssue.rule_code, ValidationIssue.severity, func.count(ValidationIssue.id))
            .group_by(ValidationIssue.rule_code, ValidationIssue.severity)
            .order_by(func.count(ValidationIssue.id).desc())
            .limit(12)
        ).all()
    ]
    by_provider = [
        {"provider": prov or "unknown", "count": cnt}
        for prov, cnt in db.execute(select(Invoice.extraction_provider, func.count(Invoice.id)).group_by(Invoice.extraction_provider)).all()
    ]
    by_verification_status = [
        {"status": st, "count": cnt}
        for st, cnt in db.execute(select(CrossVerification.status, func.count(CrossVerification.id)).group_by(CrossVerification.status)).all()
    ]

    return {
        "document_success_rate_pct": doc_success_rate,
        "failure_rate_pct": failure_rate,
        "total_documents": total_docs,
        "succeeded_documents": succeeded,
        "failed_documents": failed,
        "avg_processing_time_ms": avg_ms,
        "p95_processing_time_ms": p95_ms,
        "field_extraction_accuracy_pct": field_accuracy_pct,
        "evaluated_fields_count": evaluated_fields,
        "reviewed_invoices_count": len(reviewed_invoices),
        "avg_extraction_confidence_pct": avg_confidence_pct,
        "by_file_type": by_file_type,
        "by_validation_rule": by_validation_rule,
        "by_provider": by_provider,
        "by_verification_status": by_verification_status,
    }


def get_system_config_info(db: Session) -> dict:
    dialect = db.bind.dialect.name if db.bind is not None else "unknown"
    pgvector_active = pgvector_enabled_for_dialect(db.bind.dialect) if db.bind is not None else False
    return {
        "environment": settings.ENVIRONMENT,
        "database_dialect": f"{dialect} ({'pgvector' if pgvector_active else 'json-cosine'})" if dialect == "postgresql" else dialect,
        "task_backend": settings.TASK_BACKEND,
        "ocr_engine": ocr_engine_name(),
        "llm_provider": settings.LLM_PROVIDER,
        "llm_configured": settings.llm_enabled,
        "llm_model": settings.LLM_MODEL or "default",
        "heuristic_fallback": settings.HEURISTIC_FALLBACK,
        "embedding_provider": settings.EMBEDDING_PROVIDER,
        "embedding_dim": settings.EMBEDDING_DIM,
        "max_upload_size_mb": settings.MAX_UPLOAD_SIZE_MB,
        "amount_tolerance_abs": settings.AMOUNT_TOLERANCE_ABS,
        "amount_tolerance_pct": settings.AMOUNT_TOLERANCE_PCT,
    }


def list_audit_logs(db: Session, *, page: int = 1, page_size: int = 30) -> tuple[list[tuple[AuditLog, str | None]], int]:
    total = db.scalar(select(func.count(AuditLog.id))) or 0
    rows = db.execute(
        select(AuditLog, User.email)
        .outerjoin(User, User.id == AuditLog.user_id)
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return [(r[0], r[1]) for r in rows], total
