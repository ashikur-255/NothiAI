"""Cross-document verification service supporting all document & spreadsheet comparison modes."""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.ai.extraction_engine import ai_match_candidates
from app.core.config import settings
from app.core.exceptions import AppError, NotFoundError
from app.engines.verification_engine import LineView, RecordView, VerificationConfig, VerificationEngine
from app.models.document import Document
from app.models.invoice import Invoice
from app.models.verification import CrossVerification, VerificationResult
from app.repositories.audit_repository import record_audit

SUPPORTED_MODES: dict[str, tuple[str, str]] = {
    "pdf_to_pdf": ("pdf", "pdf"),
    "pdf_to_excel": ("pdf", "excel"),
    "pdf_to_csv": ("pdf", "csv"),
    "excel_to_excel": ("excel", "excel"),
    "csv_to_excel": ("csv", "excel"),
    "excel_to_csv": ("excel", "csv"),
    "csv_to_csv": ("csv", "csv"),
    "excel_to_pdf": ("excel", "pdf"),
    "csv_to_pdf": ("csv", "pdf"),
}

MODE_LABELS: dict[str, str] = {
    "pdf_to_pdf": "PDF to PDF",
    "pdf_to_excel": "PDF to Excel",
    "pdf_to_csv": "PDF to CSV",
    "excel_to_excel": "Excel to Excel",
    "csv_to_excel": "CSV to Excel",
    "excel_to_csv": "Excel to CSV",
    "csv_to_csv": "CSV to CSV",
    "excel_to_pdf": "Excel to PDF",
    "csv_to_pdf": "CSV to PDF",
}


def _canonical_doc_kind(file_type: str) -> str:
    ft = (file_type or "").strip().lower()
    if ft in ("pdf", "image"):
        return "pdf"
    if ft in ("excel", "csv"):
        return ft
    raise AppError(
        f"Unsupported document type '{file_type}' for cross-document verification.",
        status_code=422,
    )


def resolve_verification_mode(src_file_type: str, tgt_file_type: str, requested_mode: str) -> str:
    """Resolve and strictly validate the comparison mode against actual source and target file types.

    Never silently substitutes another mode when an explicit incompatible mode is requested.
    """
    src_kind = _canonical_doc_kind(src_file_type)
    tgt_kind = _canonical_doc_kind(tgt_file_type)
    detected = f"{src_kind}_to_{tgt_kind}"

    req = (requested_mode or "auto").strip().lower()
    if req == "auto":
        if detected not in SUPPORTED_MODES:
            raise AppError(
                f"Comparison between {src_file_type.upper()} and {tgt_file_type.upper()} is not supported.",
                status_code=422,
            )
        return detected

    if req not in SUPPORTED_MODES:
        supported_list = ", ".join(MODE_LABELS.values())
        raise AppError(
            f"Unsupported comparison mode '{requested_mode}'. Supported modes: {supported_list}.",
            status_code=422,
        )

    expected_src, expected_tgt = SUPPORTED_MODES[req]
    if (src_kind, tgt_kind) != (expected_src, expected_tgt):
        suggested_label = MODE_LABELS.get(detected, detected)
        req_label = MODE_LABELS.get(req, req)
        raise AppError(
            f"Comparison mode '{req_label}' does not match the selected documents "
            f"({src_file_type.upper()} vs {tgt_file_type.upper()}). "
            f"Select '{suggested_label}' or 'Auto-detect'.",
            status_code=422,
        )
    return req


def _records_for_document(db: Session, document_id: int) -> list[RecordView]:
    invoices = (
        db.scalars(
            select(Invoice)
            .options(joinedload(Invoice.line_items))
            .where(Invoice.document_id == document_id)
            .order_by(Invoice.id.asc())
        )
        .unique()
        .all()
    )
    return [
        RecordView(
            id=inv.id,
            invoice_number=inv.invoice_number,
            invoice_date=inv.invoice_date,
            supplier_name=inv.supplier_name,
            customer_name=inv.customer_name,
            subtotal=inv.subtotal,
            tax=inv.tax,
            discount=inv.discount,
            other_charges=inv.other_charges,
            total=inv.total,
            currency=inv.currency,
            reference=inv.source_reference or f"invoice-{inv.id}",
            line_items=[
                LineView(
                    description=li.description,
                    quantity=li.quantity,
                    unit_price=li.unit_price,
                    tax=li.tax,
                    line_total=li.line_total,
                )
                for li in inv.line_items
            ],
        )
        for inv in invoices
    ]


def run_verification(
    db: Session,
    *,
    source_document_id: int,
    target_document_id: int,
    verification_type: str = "auto",
    notes: str | None = None,
    user_id: int | None = None,
    ip: str | None = None,
) -> CrossVerification:
    if source_document_id == target_document_id:
        raise AppError("Source and target documents must be different", status_code=422)
    src_doc = db.get(Document, source_document_id)
    tgt_doc = db.get(Document, target_document_id)
    if src_doc is None:
        raise NotFoundError(f"Source document {source_document_id} not found")
    if tgt_doc is None:
        raise NotFoundError(f"Target document {target_document_id} not found")

    vtype = resolve_verification_mode(src_doc.file_type, tgt_doc.file_type, verification_type)
    sources = _records_for_document(db, source_document_id)
    targets = _records_for_document(db, target_document_id)

    ai_resolver = None
    if settings.AI_ASSISTED_MATCHING and settings.llm_enabled:
        def _resolve(src_rec: RecordView, cands: list[RecordView]):
            return ai_match_candidates(src_rec.as_dict(), [c.as_dict() for c in cands])
        ai_resolver = _resolve

    cfg = VerificationConfig(report_target_only=True)
    engine = VerificationEngine(config=cfg, ai_resolver=ai_resolver)
    outcome = engine.verify(sources, targets)

    cv = CrossVerification(
        verification_type=vtype,
        source_document_id=source_document_id,
        target_document_id=target_document_id,
        status=outcome.status,
        match_score=outcome.match_score,
        summary=outcome.summary,
        notes=notes,
        created_by_id=user_id,
    )
    for comp in outcome.comparisons:
        cv.results.append(
            VerificationResult(
                record_key=comp.record_key,
                source_invoice_id=comp.source_id,
                target_invoice_id=comp.target_id,
                scope=comp.scope,
                field_name=comp.field_name,
                source_value=comp.source_value,
                target_value=comp.target_value,
                status=comp.status,
                difference=comp.difference,
                similarity=comp.similarity,
                note=comp.note,
            )
        )
    db.add(cv)
    db.flush()
    record_audit(
        db,
        action="verification.create",
        entity_type="cross_verification",
        entity_id=cv.id,
        user_id=user_id,
        details={
            "type": vtype,
            "source": source_document_id,
            "target": target_document_id,
            "status": cv.status,
            "matched_count": outcome.summary.get("matched_count", 0),
            "mismatched_count": outcome.summary.get("mismatched_count", 0),
            "missing_count": outcome.summary.get("missing_count", 0),
        },
        ip_address=ip,
    )
    db.commit()
    db.refresh(cv)
    return cv


def list_verifications(
    db: Session, *, verification_type: str | None = None, status: str | None = None, page: int = 1, page_size: int = 20
) -> tuple[list[CrossVerification], int]:
    stmt = select(CrossVerification).options(joinedload(CrossVerification.results))
    count_stmt = select(func.count(CrossVerification.id))
    if verification_type:
        stmt = stmt.where(CrossVerification.verification_type == verification_type)
        count_stmt = count_stmt.where(CrossVerification.verification_type == verification_type)
    if status:
        stmt = stmt.where(CrossVerification.status == status)
        count_stmt = count_stmt.where(CrossVerification.status == status)
    total = db.scalar(count_stmt) or 0
    rows = (
        db.scalars(stmt.order_by(CrossVerification.created_at.desc()).offset((page - 1) * page_size).limit(page_size))
        .unique()
        .all()
    )
    return list(rows), total


def get_verification(db: Session, verification_id: int) -> CrossVerification:
    cv = db.scalar(
        select(CrossVerification)
        .options(joinedload(CrossVerification.results))
        .where(CrossVerification.id == verification_id)
    )
    if cv is None:
        raise NotFoundError("Verification report not found")
    return cv


def delete_verification(db: Session, verification_id: int, *, user_id: int | None = None, ip: str | None = None) -> None:
    cv = get_verification(db, verification_id)
    vtype = cv.verification_type
    db.delete(cv)
    record_audit(
        db,
        action="verification.delete",
        entity_type="cross_verification",
        entity_id=verification_id,
        user_id=user_id,
        details={"verification_type": vtype},
        ip_address=ip,
    )
    db.commit()
