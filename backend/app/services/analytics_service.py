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


def get_analytics_metrics(db: Session, *, days: int | None = None, file_type: str | None = None) -> dict:
    """Compute real measured system metrics directly from stored records — zero fabricated numbers."""
    import statistics
    from decimal import Decimal

    since = utcnow() - timedelta(days=days - 1) if days and days > 0 else None

    doc_stmt = select(Document)
    if since is not None:
        doc_stmt = doc_stmt.where(Document.created_at >= since)
    if file_type:
        doc_stmt = doc_stmt.where(Document.file_type == file_type)
    docs = list(db.scalars(doc_stmt).all())
    doc_ids = [d.id for d in docs]

    total_docs = len(docs)
    succeeded = sum(1 for d in docs if d.status in (DocumentStatus.COMPLETED.value, DocumentStatus.NEEDS_REVIEW.value))
    failed = sum(1 for d in docs if d.status == DocumentStatus.FAILED.value)
    doc_success_rate = round((succeeded / total_docs) * 100, 2) if total_docs else None
    failure_rate = round((failed / total_docs) * 100, 2) if total_docs else None

    times = sorted(d.processing_time_ms for d in docs if d.processing_time_ms is not None)
    avg_ms = round(sum(times) / len(times), 1) if times else None
    median_ms = round(float(statistics.median(times)), 1) if times else None
    p95_ms = times[int(0.95 * (len(times) - 1))] if times else None

    ocr_times = [d.processing_time_ms for d in docs if d.ocr_used and d.processing_time_ms is not None]
    ocr_avg_ms = round(sum(ocr_times) / len(ocr_times), 1) if ocr_times else None
    ocr_docs_count = sum(1 for d in docs if d.ocr_used)

    # Invoices scoped to matching documents
    if doc_ids:
        invoices = list(db.scalars(select(Invoice).where(Invoice.document_id.in_(doc_ids))).all())
        issues = list(db.scalars(select(ValidationIssue).where(ValidationIssue.document_id.in_(doc_ids))).all())
    else:
        invoices = []
        issues = []

    core_fields = ("invoice_number", "invoice_date", "supplier_name", "customer_name", "subtotal", "tax", "total", "currency")
    reviewed_invoices = [i for i in invoices if i.reviewed_at is not None]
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

    confs = [float(i.overall_confidence) for i in invoices if i.overall_confidence is not None]
    avg_confidence_pct = round((sum(confs) / len(confs)) * 100, 2) if confs else None

    # Breakdown by file type
    ft_groups: dict[str, dict] = defaultdict(lambda: {"count": 0, "times": [], "pages": 0})
    for d in docs:
        g = ft_groups[d.file_type]
        g["count"] += 1
        g["pages"] += d.page_count or 0
        if d.processing_time_ms is not None:
            g["times"].append(d.processing_time_ms)
    by_file_type = [
        {
            "file_type": ft,
            "count": g["count"],
            "avg_ms": round(sum(g["times"]) / len(g["times"]), 1) if g["times"] else None,
            "pages_total": g["pages"],
        }
        for ft, g in sorted(ft_groups.items(), key=lambda kv: -kv[1]["count"])
    ]

    # Validation rule frequencies & health summary
    rule_counts: dict[tuple[str, str], int] = defaultdict(int)
    for iss in issues:
        rule_counts[(iss.rule_code, iss.severity)] += 1
    by_validation_rule = [
        {"rule_code": code, "severity": sev, "count": cnt}
        for (code, sev), cnt in sorted(rule_counts.items(), key=lambda kv: -kv[1])[:12]
    ]

    validation_health = {
        "valid": sum(1 for i in invoices if i.validation_status == "valid"),
        "warnings": sum(1 for i in invoices if i.validation_status == "warnings"),
        "errors": sum(1 for i in invoices if i.validation_status == "errors"),
        "open_issues": sum(1 for iss in issues if iss.status == IssueStatus.OPEN.value),
        "resolved_issues": sum(1 for iss in issues if iss.status == IssueStatus.RESOLVED.value),
    }
    review_funnel = {
        "approved": sum(1 for i in invoices if i.review_status == InvoiceReviewStatus.APPROVED.value),
        "needs_review": sum(1 for i in invoices if i.review_status == InvoiceReviewStatus.NEEDS_REVIEW.value),
        "pending": sum(1 for i in invoices if i.review_status == InvoiceReviewStatus.PENDING.value),
        "rejected": sum(1 for i in invoices if i.review_status == InvoiceReviewStatus.REJECTED.value),
    }

    # Financial volume by currency & top suppliers (avoid double-counting spreadsheet mirror rows if document invoices exist? Report all persisted invoices clearly)
    curr_totals: dict[str, dict] = defaultdict(lambda: {"total": Decimal(0), "tax": Decimal(0), "count": 0})
    supplier_stats: dict[str, dict] = defaultdict(lambda: {"count": 0, "total": Decimal(0), "currency": None, "inv_ids": set()})
    open_errors_by_inv: dict[int, int] = defaultdict(int)
    for iss in issues:
        if iss.status == IssueStatus.OPEN.value:
            open_errors_by_inv[iss.invoice_id] += 1

    for inv in invoices:
        cur = (inv.currency or "BDT").upper()
        curr_totals[cur]["count"] += 1
        if inv.total is not None:
            curr_totals[cur]["total"] += inv.total
        if inv.tax is not None:
            curr_totals[cur]["tax"] += inv.tax
        if inv.supplier_name:
            sg = supplier_stats[inv.supplier_name]
            sg["count"] += 1
            sg["inv_ids"].add(inv.id)
            sg["currency"] = sg["currency"] or cur
            if inv.total is not None:
                sg["total"] += inv.total

    financial_volume = [
        {
            "currency": cur,
            "total_amount": float(v["total"]),
            "total_tax": float(v["tax"]),
            "invoice_count": v["count"],
        }
        for cur, v in sorted(curr_totals.items(), key=lambda kv: -kv[1]["total"])
    ]
    top_suppliers = [
        {
            "supplier_name": name,
            "invoice_count": sg["count"],
            "total_amount": float(sg["total"]),
            "currency": sg["currency"] or "BDT",
            "open_issues": sum(open_errors_by_inv[iid] for iid in sg["inv_ids"]),
        }
        for name, sg in sorted(supplier_stats.items(), key=lambda kv: -kv[1]["total"])[:8]
    ]

    # Extraction providers
    prov_counts: dict[str, int] = defaultdict(int)
    for inv in invoices:
        prov_counts[inv.extraction_provider or "unknown"] += 1
    by_provider = [{"provider": p, "count": c} for p, c in sorted(prov_counts.items(), key=lambda kv: -kv[1])]

    # Cross-verifications
    cv_stmt = select(CrossVerification)
    if since is not None:
        cv_stmt = cv_stmt.where(CrossVerification.created_at >= since)
    cvs = list(db.scalars(cv_stmt).all())
    cv_counts: dict[str, int] = defaultdict(int)
    cv_scores = []
    for cv in cvs:
        cv_counts[cv.status] += 1
        if cv.match_score is not None:
            cv_scores.append(float(cv.match_score))
    by_verification_status = [{"status": st, "count": cnt} for st, cnt in sorted(cv_counts.items(), key=lambda kv: -kv[1])]
    avg_verification_score = round(sum(cv_scores) / len(cv_scores), 1) if cv_scores else None

    # Daily trend (last N days, default 14)
    span = min(days or 14, 30)
    trend_start = utcnow() - timedelta(days=span - 1)
    day_buckets: dict[str, dict] = defaultdict(lambda: {"documents": 0, "invoices": 0, "times": []})
    for d in docs:
        day = d.created_at.strftime("%Y-%m-%d")
        day_buckets[day]["documents"] += 1
        if d.processing_time_ms is not None:
            day_buckets[day]["times"].append(d.processing_time_ms)
    for inv in invoices:
        day = inv.created_at.strftime("%Y-%m-%d")
        day_buckets[day]["invoices"] += 1
    daily_trend = []
    for offset in range(span):
        day = (trend_start + timedelta(days=offset)).strftime("%Y-%m-%d")
        b = day_buckets[day]
        daily_trend.append(
            {
                "date": day,
                "documents": b["documents"],
                "invoices": b["invoices"],
                "avg_ms": round(sum(b["times"]) / len(b["times"]), 1) if b["times"] else 0,
            }
        )

    return {
        "document_success_rate_pct": doc_success_rate,
        "failure_rate_pct": failure_rate,
        "total_documents": total_docs,
        "succeeded_documents": succeeded,
        "failed_documents": failed,
        "total_invoices": len(invoices),
        "avg_processing_time_ms": avg_ms,
        "median_processing_time_ms": median_ms,
        "p95_processing_time_ms": p95_ms,
        "ocr_avg_ms": ocr_avg_ms,
        "ocr_documents_count": ocr_docs_count,
        "field_extraction_accuracy_pct": field_accuracy_pct,
        "evaluated_fields_count": evaluated_fields,
        "reviewed_invoices_count": len(reviewed_invoices),
        "avg_extraction_confidence_pct": avg_confidence_pct,
        "avg_verification_match_score_pct": avg_verification_score,
        "total_verifications": len(cvs),
        "financial_volume": financial_volume,
        "top_suppliers": top_suppliers,
        "validation_health": validation_health,
        "review_funnel": review_funnel,
        "daily_trend": daily_trend,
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
