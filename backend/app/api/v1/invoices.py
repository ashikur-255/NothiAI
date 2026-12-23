"""Extracted invoice listing, inspection, and manual review/correction endpoints."""
from __future__ import annotations

import math

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import ADMIN_ROLES, REVIEW_ROLES, get_current_user, require_roles
from app.database.connection import get_db
from app.models.base import IssueStatus
from app.models.user import User
from app.schemas.common import MessageResponse, PaginatedResponse
from app.schemas.invoice import (
    InvoiceCorrectionOut,
    InvoiceDetailOut,
    InvoicePatch,
    InvoiceSummaryOut,
    LineItemOut,
    ValidationIssueOut,
)
from app.services import invoice_service, validation_service

router = APIRouter(prefix="/invoices", tags=["Invoices"])


def _to_detail(db: Session, inv, doc_name: str | None) -> InvoiceDetailOut:
    user_ids = {c.corrected_by_id for c in inv.corrections if c.corrected_by_id}
    user_names = (
        dict(db.execute(select(User.id, User.full_name).where(User.id.in_(user_ids))).all()) if user_ids else {}
    )
    open_errors = sum(1 for i in inv.validation_issues if i.status == IssueStatus.OPEN.value)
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
