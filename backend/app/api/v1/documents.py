"""Document upload, retrieval, pages, preview image, results, and reprocess endpoints."""
from __future__ import annotations

import math

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.security import MANAGER_ROLES, WRITE_ROLES, get_current_user, require_roles
from app.database.connection import get_db
from app.models.base import IssueStatus
from app.models.user import User
from app.schemas.common import MessageResponse, PaginatedResponse
from app.schemas.document import DocumentOut, DocumentPageOut, DocumentStatusOut, DocumentUploadResponse
from app.schemas.invoice import InvoiceDetailOut, LineItemOut, ProcessingJobOut, ValidationIssueOut
from app.services import document_service, invoice_service, job_service
from app.utils.storage import get_storage

router = APIRouter(prefix="/documents", tags=["Documents"])


def _ip(req: Request) -> str | None:
    return req.client.host if req.client else None


@router.post("/upload", response_model=DocumentUploadResponse, status_code=201)
async def upload_documents(
    request: Request,
    files: list[UploadFile] = File(...),
    user: User = Depends(require_roles(*WRITE_ROLES)),
    db: Session = Depends(get_db),
):
    payloads: list[tuple[str, bytes]] = []
    for f in files:
        content = await f.read()
        payloads.append((f.filename or "upload", content))
    return document_service.upload_files(db, payloads, user_id=user.id, ip=_ip(request))


@router.get("", response_model=PaginatedResponse[DocumentOut])
def list_documents(
    file_type: str | None = Query(default=None),
    status: str | None = Query(default=None),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows, total = document_service.list_documents(
        db, file_type=file_type, status=status, search=search, page=page, page_size=page_size
    )
    return PaginatedResponse(
        items=[DocumentOut.model_validate(d) for d in rows],
        total=total,
        page=page,
        page_size=page_size,
        pages=max(1, math.ceil(total / page_size)),
    )


@router.get("/{document_id}", response_model=DocumentOut)
def get_document(document_id: int, _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return DocumentOut.model_validate(document_service.get_document(db, document_id))


@router.get("/{document_id}/status", response_model=DocumentStatusOut)
def get_document_status(document_id: int, _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return document_service.get_document_status(db, document_id)


@router.get("/{document_id}/pages", response_model=PaginatedResponse[DocumentPageOut])
def get_document_pages(
    document_id: int,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items, total = document_service.get_document_pages(db, document_id, page=page, page_size=page_size)
    return PaginatedResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        pages=max(1, math.ceil(total / page_size)),
    )


@router.get("/{document_id}/results")
def get_document_results(document_id: int, _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = document_service.get_document(db, document_id)
    status_info = document_service.get_document_status(db, document_id)
    inv_rows, _ = invoice_service.list_invoices(db, document_id=document_id, page=1, page_size=500)
    detailed_invoices = []
    for inv, doc_name in inv_rows:
        full_inv, _ = invoice_service.get_invoice(db, inv.id)
        open_err_count = sum(1 for i in full_inv.validation_issues if i.status == IssueStatus.OPEN.value)
        detailed_invoices.append(
            InvoiceDetailOut(
                id=full_inv.id,
                document_id=full_inv.document_id,
                document_name=doc_name,
                source_type=full_inv.source_type,
                source_page_start=full_inv.source_page_start,
                source_page_end=full_inv.source_page_end,
                source_reference=full_inv.source_reference,
                invoice_number=full_inv.invoice_number,
                invoice_date=full_inv.invoice_date,
                supplier_name=full_inv.supplier_name,
                customer_name=full_inv.customer_name,
                subtotal=full_inv.subtotal,
                tax=full_inv.tax,
                discount=full_inv.discount,
                other_charges=full_inv.other_charges,
                total=full_inv.total,
                currency=full_inv.currency,
                is_credit_note=full_inv.is_credit_note,
                extraction_provider=full_inv.extraction_provider,
                extraction_model=full_inv.extraction_model,
                prompt_version=full_inv.prompt_version,
                overall_confidence=full_inv.overall_confidence,
                field_confidence=full_inv.field_confidence,
                field_sources=full_inv.field_sources,
                uncertain_fields=full_inv.uncertain_fields,
                extraction_warnings=full_inv.extraction_warnings,
                original_values=full_inv.original_values,
                review_status=full_inv.review_status,
                validation_status=full_inv.validation_status,
                is_duplicate=full_inv.is_duplicate,
                duplicate_of_id=full_inv.duplicate_of_id,
                validation_error_count=open_err_count,
                reviewed_by_id=full_inv.reviewed_by_id,
                reviewed_at=full_inv.reviewed_at,
                created_at=full_inv.created_at,
                updated_at=full_inv.updated_at,
                line_items=[LineItemOut.model_validate(li) for li in full_inv.line_items],
                validation_issues=[
                    ValidationIssueOut.model_validate(vi).model_copy(
                        update={"invoice_number": full_inv.invoice_number, "document_name": doc_name}
                    )
                    for vi in full_inv.validation_issues
                ],
                corrections=[],
            )
        )
    jobs, _ = job_service.list_jobs(db, document_id=document_id, page=1, page_size=20)
    return {
        "document": DocumentOut.model_validate(doc),
        "status": status_info,
        "invoices": detailed_invoices,
        "jobs": [
            ProcessingJobOut.model_validate(j).model_copy(update={"document_name": fname}) for j, fname in jobs
        ],
    }


@router.get("/{document_id}/file")
def download_document_file(document_id: int, _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = document_service.get_document(db, document_id)
    data = get_storage().get(doc.storage_key)
    return Response(
        content=data,
        media_type=doc.mime_type,
        headers={"Content-Disposition": f'inline; filename="{doc.original_filename}"'},
    )


@router.get("/{document_id}/pages/{page_number}/image")
def get_page_image(
    document_id: int,
    page_number: int,
    zoom: float = Query(default=1.5, ge=0.25, le=3.5),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    png, mime = document_service.render_document_page_image(db, document_id, page_number, zoom=zoom)
    return Response(content=png, media_type=mime, headers={"Cache-Control": "private, max-age=300"})


@router.post("/{document_id}/reprocess", response_model=ProcessingJobOut)
def reprocess_document(
    document_id: int,
    request: Request,
    user: User = Depends(require_roles(*WRITE_ROLES)),
    db: Session = Depends(get_db),
):
    doc = document_service.get_document(db, document_id)
    job = job_service.enqueue_document_job(db, doc, job_type="reprocess", user_id=user.id, ip=_ip(request))
    return ProcessingJobOut.model_validate(job).model_copy(update={"document_name": doc.original_filename})


@router.delete("/{document_id}", response_model=MessageResponse)
def delete_document(
    document_id: int,
    request: Request,
    user: User = Depends(require_roles(*MANAGER_ROLES)),
    db: Session = Depends(get_db),
):
    document_service.delete_document(db, document_id, user_id=user.id, ip=_ip(request))
    return MessageResponse(message=f"Document {document_id} deleted")
