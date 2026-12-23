"""Cross-document verification service (PDF-to-PDF and PDF-to-Excel/CSV)."""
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

    if verification_type == "auto":
        if tgt_doc.file_type in ("excel", "csv") or src_doc.file_type in ("excel", "csv"):
            vtype = "pdf_to_excel"
        else:
            vtype = "pdf_to_pdf"
    else:
        vtype = verification_type

    sources = _records_for_document(db, source_document_id)
    targets = _records_for_document(db, target_document_id)

    ai_resolver = None
    if settings.AI_ASSISTED_MATCHING and settings.llm_enabled:
        def _resolve(src_rec: RecordView, cands: list[RecordView]):
            return ai_match_candidates(src_rec.as_dict(), [c.as_dict() for c in cands])
        ai_resolver = _resolve

    cfg = VerificationConfig(report_target_only=(vtype == "pdf_to_pdf" or len(targets) <= 50))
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
        details={"type": vtype, "source": source_document_id, "target": target_document_id, "status": cv.status},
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
