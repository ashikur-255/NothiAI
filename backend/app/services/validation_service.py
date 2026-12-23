"""Financial validation service: orchestrates DB duplicate lookups and ValidationIssue persistence."""
from __future__ import annotations

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.core.exceptions import NotFoundError
from app.database.types import utcnow
from app.engines.validation_engine import (
    DuplicateRef,
    FinancialValidationEngine,
    InvoiceData,
    LineData,
    ValidationRules,
    summarize,
)
from app.models.base import InvoiceReviewStatus, IssueStatus
from app.models.document import Document, ExtractedText
from app.models.invoice import Invoice
from app.models.validation import ValidationIssue
from app.models.verification import CrossVerification
from app.repositories.audit_repository import record_audit
from app.utils.normalization import detect_currencies_in_text


def find_duplicate_matches(db: Session, invoice: Invoice) -> list[DuplicateRef]:
    """Find matching invoices across all documents and classify them cleanly:
    - same_document: repeated invoice record inside the same uploaded document
    - cross_verification_pair: counterpart record in a verified document pair or ledger spreadsheet
    - duplicate_source_document: duplicate invoice appearing in another uploaded source document
    """
    if not settings.DUPLICATE_CHECK_ENABLED or not invoice.invoice_number_normalized:
        return []
    stmt = (
        select(Invoice, Document.original_filename, Document.file_type)
        .join(Document, Document.id == Invoice.document_id)
        .where(
            Invoice.id != invoice.id,
            Invoice.invoice_number_normalized == invoice.invoice_number_normalized,
        )
    )
    if invoice.supplier_normalized:
        stmt = stmt.where(Invoice.supplier_normalized == invoice.supplier_normalized)
    rows = db.execute(stmt.order_by(Invoice.id.asc()).limit(15)).all()
    if not rows:
        return []

    # Check which other document IDs are actively linked via CrossVerification with this document
    other_doc_ids = {inv.document_id for inv, _, _ in rows if inv.document_id != invoice.document_id}
    verified_doc_ids: set[int] = set()
    if other_doc_ids:
        ver_rows = db.execute(
            select(CrossVerification.source_document_id, CrossVerification.target_document_id).where(
                or_(
                    CrossVerification.source_document_id == invoice.document_id,
                    CrossVerification.target_document_id == invoice.document_id,
                )
            )
        ).all()
        for src_id, tgt_id in ver_rows:
            verified_doc_ids.add(tgt_id if src_id == invoice.document_id else src_id)

    matches: list[DuplicateRef] = []
    for inv, fname, ftype in rows:
        if inv.document_id == invoice.document_id:
            kind = "same_document"
        elif inv.source_type != invoice.source_type or inv.document_id in verified_doc_ids:
            kind = "cross_verification_pair"
        else:
            kind = "duplicate_source_document"
        matches.append(
            DuplicateRef(
                invoice_id=inv.id,
                document_id=inv.document_id,
                document_name=fname,
                file_type=ftype,
                source_type=inv.source_type,
                match_kind=kind,
                total=inv.total,
                currency=inv.currency,
                created_at=inv.created_at,
            )
        )
    return matches


def _find_duplicates(db: Session, invoice: Invoice) -> list[DuplicateRef]:
    return find_duplicate_matches(db, invoice)


def _page_currencies(db: Session, invoice: Invoice) -> set[str]:
    stmt = select(ExtractedText.content).where(ExtractedText.document_id == invoice.document_id)
    if invoice.source_page_start is not None:
        stmt = stmt.where(ExtractedText.page_number >= invoice.source_page_start)
    if invoice.source_page_end is not None:
        stmt = stmt.where(ExtractedText.page_number <= invoice.source_page_end)
    texts = db.scalars(stmt).all()
    if not texts:
        return set()
    return detect_currencies_in_text("\n".join(texts))


def validate_invoice(db: Session, invoice: Invoice, *, rules: ValidationRules | None = None) -> list[ValidationIssue]:
    """Run financial validation on an invoice, replace its open/old validation issues, and update status."""
    db.flush()
    duplicates = _find_duplicates(db, invoice)
    currencies_in_text = _page_currencies(db, invoice) if invoice.source_type == "document" else set()
    inv_data = InvoiceData(
        invoice_number=invoice.invoice_number,
        invoice_date=invoice.invoice_date,
        supplier_name=invoice.supplier_name,
        customer_name=invoice.customer_name,
        subtotal=invoice.subtotal,
        tax=invoice.tax,
        discount=invoice.discount,
        other_charges=invoice.other_charges,
        total=invoice.total,
        currency=invoice.currency,
        is_credit_note=invoice.is_credit_note,
        line_items=[
            LineData(
                line_number=li.line_number,
                description=li.description,
                quantity=li.quantity,
                unit_price=li.unit_price,
                tax=li.tax,
                line_total=li.line_total,
            )
            for li in invoice.line_items
        ],
        field_confidence=invoice.field_confidence or {},
        uncertain_fields=invoice.uncertain_fields or [],
        extraction_warnings=invoice.extraction_warnings or [],
        currencies_in_text=currencies_in_text,
    )
    engine = FinancialValidationEngine(rules=rules)
    issues = engine.validate(inv_data, duplicates=duplicates)

    # Remove previous OPEN issues on revalidation; keep manually resolved/ignored history.
    db.execute(
        delete(ValidationIssue).where(
            ValidationIssue.invoice_id == invoice.id,
            ValidationIssue.status == IssueStatus.OPEN.value,
        )
    )
    db.flush()
    db.expire(invoice, ["validation_issues"])
    created: list[ValidationIssue] = []
    for issue in issues:
        row = ValidationIssue(
            invoice_id=invoice.id,
            document_id=invoice.document_id,
            rule_code=issue.rule_code,
            category=issue.category,
            field_name=issue.field_name,
            expected_value=issue.expected_value,
            actual_value=issue.actual_value,
            difference=issue.difference,
            severity=issue.severity,
            message=issue.message,
            status=IssueStatus.OPEN.value,
        )
        db.add(row)
        created.append(row)

    actual_dups = [d for d in duplicates if d.match_kind != "cross_verification_pair"]
    invoice.is_duplicate = bool(actual_dups)
    invoice.duplicate_of_id = actual_dups[0].invoice_id if actual_dups else None
    invoice.validation_status = summarize(issues)
    if invoice.review_status != InvoiceReviewStatus.APPROVED.value:
        if invoice.validation_status in ("errors", "warnings") or invoice.uncertain_fields:
            invoice.review_status = InvoiceReviewStatus.NEEDS_REVIEW.value
        else:
            invoice.review_status = InvoiceReviewStatus.PENDING.value
    db.flush()
    return created


def list_validation_errors(
    db: Session,
    *,
    severity: str | None = None,
    status: str | None = None,
    category: str | None = None,
    invoice_id: int | None = None,
    document_id: int | None = None,
    page: int = 1,
    page_size: int = 25,
) -> tuple[list[tuple[ValidationIssue, str | None, str | None]], int]:
    stmt = (
        select(ValidationIssue, Invoice.invoice_number, Document.original_filename)
        .join(Invoice, Invoice.id == ValidationIssue.invoice_id)
        .join(Document, Document.id == ValidationIssue.document_id)
    )
    count_stmt = select(func.count(ValidationIssue.id))
    for col, val in (
        (ValidationIssue.severity, severity),
        (ValidationIssue.status, status),
        (ValidationIssue.category, category),
        (ValidationIssue.invoice_id, invoice_id),
        (ValidationIssue.document_id, document_id),
    ):
        if val is not None:
            stmt = stmt.where(col == val)
            count_stmt = count_stmt.where(col == val)
    total = db.scalar(count_stmt) or 0
    rows = db.execute(
        stmt.order_by(ValidationIssue.created_at.desc(), ValidationIssue.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return [(r[0], r[1], r[2]) for r in rows], total


def resolve_validation_issue(
    db: Session,
    issue_id: int,
    *,
    status: str,
    resolution_note: str | None,
    user_id: int,
    ip: str | None = None,
) -> ValidationIssue:
    issue = db.get(ValidationIssue, issue_id)
    if issue is None:
        raise NotFoundError("Validation issue not found")
    issue.status = status
    issue.resolution_note = resolution_note
    if status in (IssueStatus.RESOLVED.value, IssueStatus.IGNORED.value):
        issue.resolved_by_id = user_id
        issue.resolved_at = utcnow()
    else:
        issue.resolved_by_id = None
        issue.resolved_at = None

    # Recompute invoice validation_status from remaining open issues
    inv = db.scalar(select(Invoice).options(joinedload(Invoice.validation_issues)).where(Invoice.id == issue.invoice_id))
    if inv is not None:
        open_issues = [i for i in inv.validation_issues if i.status == IssueStatus.OPEN.value]
        if any(i.severity == "error" for i in open_issues):
            inv.validation_status = "errors"
        elif any(i.severity == "warning" for i in open_issues):
            inv.validation_status = "warnings"
        else:
            inv.validation_status = "valid"

    record_audit(
        db,
        action="validation_issue.resolve",
        entity_type="validation_issue",
        entity_id=issue.id,
        user_id=user_id,
        details={"status": status, "note": resolution_note},
        ip_address=ip,
    )
    db.commit()
    db.refresh(issue)
    return issue
