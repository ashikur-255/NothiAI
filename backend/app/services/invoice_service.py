"""Invoice listing, inspection, manual review/correction with audit history, and revalidation."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import NotFoundError, PermissionDeniedError
from app.core.security import APPROVE_ROLES
from app.database.types import utcnow
from app.models.base import DocumentStatus
from app.models.document import Document
from app.models.invoice import Invoice, InvoiceCorrection
from app.models.line_item import InvoiceLineItem
from app.models.user import User
from app.repositories.audit_repository import record_audit
from app.schemas.invoice import InvoicePatch
from app.services.validation_service import validate_invoice
from app.utils.normalization import decimal_to_str, normalize_currency, normalize_invoice_number, normalize_name

EDITABLE_FIELDS = (
    "invoice_number",
    "invoice_date",
    "supplier_name",
    "customer_name",
    "subtotal",
    "tax",
    "discount",
    "other_charges",
    "total",
    "currency",
    "is_credit_note",
    "review_status",
)


def _fmt(val) -> str | None:
    if val is None:
        return None
    if isinstance(val, Decimal):
        return decimal_to_str(val)
    if isinstance(val, date):
        return val.isoformat()
    return str(val)


def list_invoices(
    db: Session,
    *,
    document_id: int | None = None,
    supplier: str | None = None,
    currency: str | None = None,
    validation_status: str | None = None,
    review_status: str | None = None,
    is_duplicate: bool | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[tuple[Invoice, str | None]], int]:
    stmt = (
        select(Invoice, Document.original_filename)
        .join(Document, Document.id == Invoice.document_id)
        .options(joinedload(Invoice.validation_issues))
    )
    count_stmt = select(func.count(Invoice.id))
    if document_id is not None:
        stmt = stmt.where(Invoice.document_id == document_id)
        count_stmt = count_stmt.where(Invoice.document_id == document_id)
    if supplier:
        like = f"%{supplier.strip().lower()}%"
        stmt = stmt.where(func.lower(Invoice.supplier_name).like(like))
        count_stmt = count_stmt.where(func.lower(Invoice.supplier_name).like(like))
    if currency:
        stmt = stmt.where(func.upper(Invoice.currency) == currency.strip().upper())
        count_stmt = count_stmt.where(func.upper(Invoice.currency) == currency.strip().upper())
    if validation_status:
        stmt = stmt.where(Invoice.validation_status == validation_status)
        count_stmt = count_stmt.where(Invoice.validation_status == validation_status)
    if review_status:
        stmt = stmt.where(Invoice.review_status == review_status)
        count_stmt = count_stmt.where(Invoice.review_status == review_status)
    if is_duplicate is not None:
        stmt = stmt.where(Invoice.is_duplicate == is_duplicate)
        count_stmt = count_stmt.where(Invoice.is_duplicate == is_duplicate)
    if search:
        like = f"%{search.strip().lower()}%"
        cond = (
            func.lower(Invoice.invoice_number).like(like)
            | func.lower(Invoice.supplier_name).like(like)
            | func.lower(Invoice.customer_name).like(like)
        )
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    total = db.scalar(count_stmt) or 0
    rows = db.execute(
        stmt.order_by(Invoice.created_at.desc(), Invoice.id.desc()).offset((page - 1) * page_size).limit(page_size)
    ).unique().all()
    return [(r[0], r[1]) for r in rows], total


def get_invoice(db: Session, invoice_id: int) -> tuple[Invoice, str | None]:
    row = db.execute(
        select(Invoice, Document.original_filename)
        .join(Document, Document.id == Invoice.document_id)
        .options(
            joinedload(Invoice.line_items),
            joinedload(Invoice.validation_issues),
            joinedload(Invoice.corrections),
        )
        .where(Invoice.id == invoice_id)
    ).unique().first()
    if row is None:
        raise NotFoundError("Invoice not found")
    return row[0], row[1]


def update_invoice(
    db: Session,
    invoice_id: int,
    payload: InvoicePatch,
    *,
    user: User,
    ip: str | None = None,
) -> tuple[Invoice, str | None]:
    inv, doc_name = get_invoice(db, invoice_id)
    data = payload.model_dump(exclude_unset=True)
    if (
        "review_status" in data
        and data["review_status"] in ("approved", "rejected")
        and data["review_status"] != inv.review_status
        and user.role not in {r.value for r in APPROVE_ROLES}
    ):
        raise PermissionDeniedError("Only Admin or Finance Manager can approve or reject invoices")
    reason = data.pop("reason", None)
    line_items_patch = data.pop("line_items", None)

    changed_fields: dict[str, list[str | None]] = {}
    for field_name in EDITABLE_FIELDS:
        if field_name not in data:
            continue
        new_val = data[field_name]
        if field_name == "currency" and new_val is not None:
            new_val = normalize_currency(new_val) or new_val.upper()[:3]
        old_val = getattr(inv, field_name)
        if _fmt(old_val) != _fmt(new_val):
            setattr(inv, field_name, new_val)
            db.add(
                InvoiceCorrection(
                    invoice_id=inv.id,
                    field_name=field_name,
                    old_value=_fmt(old_val),
                    new_value=_fmt(new_val),
                    reason=reason,
                    corrected_by_id=user.id,
                )
            )
            changed_fields[field_name] = [_fmt(old_val), _fmt(new_val)]

    if "invoice_number" in changed_fields:
        inv.invoice_number_normalized = normalize_invoice_number(inv.invoice_number)
    if "supplier_name" in changed_fields:
        inv.supplier_normalized = normalize_name(inv.supplier_name)

    if line_items_patch is not None:
        existing_by_id = {li.id: li for li in inv.line_items}
        kept_ids: set[int] = set()
        new_items: list[InvoiceLineItem] = []
        for idx, item_data in enumerate(line_items_patch, start=1):
            lid = item_data.get("id")
            if lid and lid in existing_by_id:
                li = existing_by_id[lid]
                kept_ids.add(lid)
                li.line_number = idx
                for fname in ("description", "quantity", "unit_price", "tax", "line_total"):
                    if fname in item_data and _fmt(getattr(li, fname)) != _fmt(item_data[fname]):
                        old_v = _fmt(getattr(li, fname))
                        setattr(li, fname, item_data[fname])
                        db.add(
                            InvoiceCorrection(
                                invoice_id=inv.id,
                                line_item_id=li.id,
                                field_name=f"line_{idx}.{fname}",
                                old_value=old_v,
                                new_value=_fmt(item_data[fname]),
                                reason=reason,
                                corrected_by_id=user.id,
                            )
                        )
                        changed_fields[f"line_{idx}.{fname}"] = [old_v, _fmt(item_data[fname])]
            else:
                li = InvoiceLineItem(
                    invoice_id=inv.id,
                    line_number=idx,
                    description=item_data.get("description"),
                    quantity=item_data.get("quantity"),
                    unit_price=item_data.get("unit_price"),
                    tax=item_data.get("tax"),
                    line_total=item_data.get("line_total"),
                    confidence=1.0,
                )
                new_items.append(li)
                db.add(
                    InvoiceCorrection(
                        invoice_id=inv.id,
                        field_name=f"line_{idx}",
                        old_value=None,
                        new_value=f"{li.description or ''} ({_fmt(li.line_total)})",
                        reason=reason,
                        corrected_by_id=user.id,
                    )
                )
                changed_fields[f"line_{idx}"] = [None, "added"]
        for lid, li in existing_by_id.items():
            if lid not in kept_ids:
                db.add(
                    InvoiceCorrection(
                        invoice_id=inv.id,
                        field_name=f"line_{li.line_number}",
                        old_value=f"{li.description or ''} ({_fmt(li.line_total)})",
                        new_value=None,
                        reason=reason,
                        corrected_by_id=user.id,
                    )
                )
                db.delete(li)
                changed_fields[f"line_{li.line_number}_deleted"] = [li.description, None]
        for li in new_items:
            inv.line_items.append(li)

    # Clear uncertain flags for manually corrected fields (including line_items when any line was edited)
    if inv.uncertain_fields:
        cleared = set(changed_fields.keys())
        if any(k.startswith("line_") for k in changed_fields):
            cleared.add("line_items")
        if payload.review_status == "approved":
            # Finance Manager / Admin sign-off explicitly reviews uncertain OCR flags (math/duplicate checks still run!)
            inv.uncertain_fields = []
        elif cleared:
            inv.uncertain_fields = [f for f in inv.uncertain_fields if f not in cleared]

    inv.reviewed_by_id = user.id
    inv.reviewed_at = utcnow()
    db.flush()

    # Re-run financial validation with updated values (preserves legitimate duplicate warnings & manual override checks)
    db.refresh(inv)
    validate_invoice(db, inv)
    if payload.review_status is not None:
        inv.review_status = payload.review_status

    # Sync parent document status so All Documents & Document Details stay aligned with corrected state
    doc = db.get(Document, inv.document_id)
    if doc is not None and doc.status in (DocumentStatus.COMPLETED.value, DocumentStatus.NEEDS_REVIEW.value):
        doc_invoices = list(db.scalars(select(Invoice).where(Invoice.document_id == doc.id)).all())
        needs_rev = any(
            i.validation_status in ("errors", "warnings") or i.review_status == "needs_review"
            for i in doc_invoices
        )
        doc.status = DocumentStatus.NEEDS_REVIEW.value if needs_rev else DocumentStatus.COMPLETED.value

    record_audit(
        db,
        action="invoice.update",
        entity_type="invoice",
        entity_id=inv.id,
        user_id=user.id,
        details={"changed": changed_fields, "reason": reason},
        ip_address=ip,
    )
    db.commit()
    return get_invoice(db, invoice_id)


def delete_invoice(db: Session, invoice_id: int, *, user_id: int | None = None, ip: str | None = None) -> None:
    inv, doc_name = get_invoice(db, invoice_id)
    inv_no = inv.invoice_number
    db.delete(inv)
    record_audit(
        db,
        action="invoice.delete",
        entity_type="invoice",
        entity_id=invoice_id,
        user_id=user_id,
        details={"invoice_number": inv_no, "document_name": doc_name},
        ip_address=ip,
    )
    db.commit()
