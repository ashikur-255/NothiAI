"""Extracted invoice listing, inspection, and manual review/correction endpoints."""
from __future__ import annotations

import csv
import io
import json
import math
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import ADMIN_ROLES, REVIEW_ROLES, get_current_user, require_roles
from app.database.connection import get_db
from app.models.base import IssueStatus
from app.models.user import User
from app.schemas.common import MessageResponse, PaginatedResponse
from app.schemas.invoice import (
    DuplicateMatchOut,
    InvoiceCorrectionOut,
    InvoiceDetailOut,
    InvoicePatch,
    InvoiceSummaryOut,
    LineItemOut,
    ValidationIssueOut,
)
from app.services import invoice_service, validation_service
from app.utils.financial_calc import evaluate_invoice_calculations
from app.utils.invoice_pdf import render_corrected_invoice_pdf
from app.utils.normalization import decimal_to_str
from app.utils.storage import safe_filename

router = APIRouter(prefix="/invoices", tags=["Invoices"])


def _to_detail(db: Session, inv, doc_name: str | None) -> InvoiceDetailOut:
    user_ids = {c.corrected_by_id for c in inv.corrections if c.corrected_by_id}
    user_names = (
        dict(db.execute(select(User.id, User.full_name).where(User.id.in_(user_ids))).all()) if user_ids else {}
    )
    open_errors = sum(1 for i in inv.validation_issues if i.status == IssueStatus.OPEN.value)
    calc = evaluate_invoice_calculations(
        subtotal=inv.subtotal,
        tax=inv.tax,
        other_charges=inv.other_charges,
        discount=inv.discount,
        line_items=inv.line_items,
        currency=inv.currency,
    )
    dup_refs = validation_service.find_duplicate_matches(db, inv)
    return InvoiceDetailOut(
        id=inv.id,
        document_id=inv.document_id,
        document_name=doc_name,
        source_type=inv.source_type,
        source_page_start=inv.source_page_start,
        source_page_end=inv.source_page_end,
        source_reference=inv.source_reference,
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
        is_credit_note=inv.is_credit_note,
        extraction_provider=inv.extraction_provider,
        extraction_model=inv.extraction_model,
        prompt_version=inv.prompt_version,
        overall_confidence=inv.overall_confidence,
        field_confidence=inv.field_confidence,
        field_sources=inv.field_sources,
        uncertain_fields=inv.uncertain_fields,
        extraction_warnings=inv.extraction_warnings,
        original_values=inv.original_values,
        review_status=inv.review_status,
        validation_status=inv.validation_status,
        is_duplicate=inv.is_duplicate,
        duplicate_of_id=inv.duplicate_of_id,
        validation_error_count=open_errors,
        reviewed_by_id=inv.reviewed_by_id,
        reviewed_at=inv.reviewed_at,
        calculated_subtotal=calc.calculated_subtotal,
        calculated_total=calc.calculated_total,
        subtotal_manual_override=calc.subtotal_manual_override,
        subtotal_discrepancy=calc.subtotal_discrepancy,
        duplicate_matches=[
            DuplicateMatchOut(
                invoice_id=d.invoice_id,
                document_id=d.document_id,
                document_name=d.document_name,
                file_type=d.file_type,
                source_type=d.source_type,
                match_kind=d.match_kind,
                total=d.total,
                currency=d.currency,
                created_at=d.created_at,
            )
            for d in dup_refs
        ],
        created_at=inv.created_at,
        updated_at=inv.updated_at,
        line_items=[LineItemOut.model_validate(li) for li in inv.line_items],
        validation_issues=[
            ValidationIssueOut.model_validate(vi).model_copy(
                update={"invoice_number": inv.invoice_number, "document_name": doc_name}
            )
            for vi in inv.validation_issues
        ],
        corrections=[
            InvoiceCorrectionOut.model_validate(c).model_copy(
                update={"corrected_by_name": user_names.get(c.corrected_by_id)}
            )
            for c in inv.corrections
        ],
    )


@router.get("", response_model=PaginatedResponse[InvoiceSummaryOut])
def list_invoices(
    document_id: int | None = Query(default=None),
    supplier: str | None = Query(default=None),
    currency: str | None = Query(default=None),
    validation_status: str | None = Query(default=None),
    review_status: str | None = Query(default=None),
    is_duplicate: bool | None = Query(default=None),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows, total = invoice_service.list_invoices(
        db,
        document_id=document_id,
        supplier=supplier,
        currency=currency,
        validation_status=validation_status,
        review_status=review_status,
        is_duplicate=is_duplicate,
        search=search,
        page=page,
        page_size=page_size,
    )
    items = []
    for inv, doc_name in rows:
        open_errors = sum(1 for i in inv.validation_issues if i.status == IssueStatus.OPEN.value)
        items.append(
            InvoiceSummaryOut.model_validate(inv).model_copy(
                update={"document_name": doc_name, "validation_error_count": open_errors}
            )
        )
    return PaginatedResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        pages=max(1, math.ceil(total / page_size)),
    )


@router.get("/{invoice_id}", response_model=InvoiceDetailOut)
def get_invoice(invoice_id: int, _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    inv, doc_name = invoice_service.get_invoice(db, invoice_id)
    return _to_detail(db, inv, doc_name)


@router.get("/{invoice_id}/export")
def export_corrected_invoice(
    invoice_id: int,
    format: Literal["json", "csv", "pdf"] = Query(default="json"),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Explicitly export corrected structured invoice data (JSON, CSV, or printable PDF).
    Never modifies or replaces the original uploaded file.
    """
    inv, doc_name = invoice_service.get_invoice(db, invoice_id)
    detail = _to_detail(db, inv, doc_name)
    slug = safe_filename(inv.invoice_number or f"invoice_{inv.id}")
    if format == "pdf":
        pdf_bytes = render_corrected_invoice_pdf(detail)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="{slug}_updated.pdf"',
                "X-Content-Type-Options": "nosniff",
            },
        )
    if format == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["Section", "Field / Line #", "Description", "Quantity", "Unit Price", "Tax", "Amount", "Currency"])
        writer.writerow(["Header", "Invoice Number", detail.invoice_number or "", "", "", "", "", detail.currency or ""])
        writer.writerow(["Header", "Invoice Date", str(detail.invoice_date or ""), "", "", "", "", ""])
        writer.writerow(["Header", "Supplier", detail.supplier_name or "", "", "", "", "", ""])
        writer.writerow(["Header", "Customer", detail.customer_name or "", "", "", "", "", ""])
        for li in detail.line_items:
            writer.writerow([
                "Line Item",
                li.line_number,
                li.description or "",
                decimal_to_str(li.quantity) or "",
                decimal_to_str(li.unit_price) or "",
                decimal_to_str(li.tax) or "",
                decimal_to_str(li.line_total) or "",
                detail.currency or "",
            ])
        writer.writerow(["Totals", "Subtotal", "Manual Override" if detail.subtotal_manual_override else "Calculated", "", "", "", decimal_to_str(detail.subtotal) or "", detail.currency or ""])
        writer.writerow(["Totals", "Tax", "", "", "", "", decimal_to_str(detail.tax) or "", detail.currency or ""])
        writer.writerow(["Totals", "Additional Charges", "", "", "", "", decimal_to_str(detail.other_charges) or "", detail.currency or ""])
        writer.writerow(["Totals", "Discount", "", "", "", "", decimal_to_str(detail.discount) or "", detail.currency or ""])
        writer.writerow(["Totals", "Grand Total", "", "", "", "", decimal_to_str(detail.total) or "", detail.currency or ""])
        return Response(
            content=buf.getvalue().encode("utf-8"),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{slug}_corrected.csv"'},
        )
    payload = {
        "export_type": "corrected_structured_invoice",
        "original_source_immutable": True,
        "source_document": {"id": detail.document_id, "filename": detail.document_name},
        "invoice": detail.model_dump(mode="json"),
    }
    return Response(
        content=json.dumps(payload, indent=2).encode("utf-8"),
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{slug}_corrected.json"'},
    )


@router.delete("/{invoice_id}", response_model=MessageResponse)
def delete_invoice(
    invoice_id: int,
    request: Request,
    user: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
):
    ip = request.client.host if request.client else None
    invoice_service.delete_invoice(db, invoice_id, user_id=user.id, ip=ip)
    return MessageResponse(message=f"Invoice {invoice_id} deleted")


@router.patch("/{invoice_id}", response_model=InvoiceDetailOut)
def patch_invoice(
    invoice_id: int,
    payload: InvoicePatch,
    request: Request,
    user: User = Depends(require_roles(*REVIEW_ROLES)),
    db: Session = Depends(get_db),
):
    ip = request.client.host if request.client else None
    inv, doc_name = invoice_service.update_invoice(db, invoice_id, payload, user=user, ip=ip)
    return _to_detail(db, inv, doc_name)


@router.post("/{invoice_id}/revalidate", response_model=InvoiceDetailOut)
def revalidate_invoice(
    invoice_id: int,
    _user: User = Depends(require_roles(*REVIEW_ROLES)),
    db: Session = Depends(get_db),
):
    inv, doc_name = invoice_service.get_invoice(db, invoice_id)
    validation_service.validate_invoice(db, inv)
    db.commit()
    inv, doc_name = invoice_service.get_invoice(db, invoice_id)
    return _to_detail(db, inv, doc_name)


@router.get("/{invoice_id}/export")
def export_corrected_invoice(
    invoice_id: int,
    format: Literal["json", "csv", "pdf"] = Query(default="json"),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Explicitly export corrected structured invoice data (JSON, CSV, or printable PDF).
    Never modifies or replaces the original uploaded file.
    """
    inv, doc_name = invoice_service.get_invoice(db, invoice_id)
    detail = _to_detail(db, inv, doc_name)
    slug = safe_filename(inv.invoice_number or f"invoice_{inv.id}")
    if format == "pdf":
        pdf_bytes = render_corrected_invoice_pdf(detail)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="{slug}_updated.pdf"',
                "X-Content-Type-Options": "nosniff",
            },
        )
    if format == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["Section", "Field / Line #", "Description", "Quantity", "Unit Price", "Tax", "Amount", "Currency"])
        writer.writerow(["Header", "Invoice Number", detail.invoice_number or "", "", "", "", "", detail.currency or ""])
        writer.writerow(["Header", "Invoice Date", str(detail.invoice_date or ""), "", "", "", "", ""])
        writer.writerow(["Header", "Supplier", detail.supplier_name or "", "", "", "", "", ""])
        writer.writerow(["Header", "Customer", detail.customer_name or "", "", "", "", "", ""])
        for li in detail.line_items:
            writer.writerow([
                "Line Item",
                li.line_number,
                li.description or "",
                decimal_to_str(li.quantity) or "",
                decimal_to_str(li.unit_price) or "",
                decimal_to_str(li.tax) or "",
                decimal_to_str(li.line_total) or "",
                detail.currency or "",
            ])
        writer.writerow(["Totals", "Subtotal", "Manual Override" if detail.subtotal_manual_override else "Calculated", "", "", "", decimal_to_str(detail.subtotal) or "", detail.currency or ""])
        writer.writerow(["Totals", "Tax", "", "", "", "", decimal_to_str(detail.tax) or "", detail.currency or ""])
        writer.writerow(["Totals", "Additional Charges", "", "", "", "", decimal_to_str(detail.other_charges) or "", detail.currency or ""])
        writer.writerow(["Totals", "Discount", "", "", "", "", decimal_to_str(detail.discount) or "", detail.currency or ""])
        writer.writerow(["Totals", "Grand Total", "", "", "", "", decimal_to_str(detail.total) or "", detail.currency or ""])
        return Response(
            content=buf.getvalue().encode("utf-8"),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{slug}_corrected.csv"'},
        )
    payload = {
        "export_type": "corrected_structured_invoice",
        "original_source_immutable": True,
        "source_document": {"id": detail.document_id, "filename": detail.document_name},
        "invoice": detail.model_dump(mode="json"),
    }
    return Response(
        content=json.dumps(payload, indent=2).encode("utf-8"),
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{slug}_corrected.json"'},
    )


@router.delete("/{invoice_id}", response_model=MessageResponse)
def delete_invoice(
    invoice_id: int,
    request: Request,
    user: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
):
    ip = request.client.host if request.client else None
    invoice_service.delete_invoice(db, invoice_id, user_id=user.id, ip=ip)
    return MessageResponse(message=f"Invoice {invoice_id} deleted")
