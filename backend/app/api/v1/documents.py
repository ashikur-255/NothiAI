"""Document upload, retrieval, pages, preview image, results, and reprocess endpoints."""
from __future__ import annotations

import math

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.v1.invoices import _to_detail
from app.core.config import settings
from app.core.security import MANAGER_ROLES, WRITE_ROLES, get_current_user, require_roles
from app.database.connection import get_db
from app.models.user import User
from app.schemas.common import MessageResponse, PaginatedResponse
from app.schemas.document import DocumentOut, DocumentPageOut, DocumentStatusOut, DocumentUploadResponse
from app.schemas.invoice import ProcessingJobOut
from app.services import document_service, invoice_service, job_service
from app.utils.storage import get_storage, safe_filename

CHUNK_BYTES = 1024 * 1024  # 1 MB streaming read cap


async def _read_bounded(upload: UploadFile, max_bytes: int) -> bytes:
    """Read an UploadFile in chunks, stopping immediately if it exceeds max_bytes to prevent OOM DoS."""
    buf = bytearray()
    limit = max_bytes + 1
    while len(buf) < limit:
        chunk = await upload.read(min(CHUNK_BYTES, limit - len(buf)))
        if not chunk:
            break
        buf.extend(chunk)
    return bytes(buf)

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
    max_bytes = settings.max_upload_bytes
    for f in files:
        content = await _read_bounded(f, max_bytes)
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
    for inv, _doc_name in inv_rows:
        full_inv, doc_name = invoice_service.get_invoice(db, inv.id)
        detailed_invoices.append(_to_detail(db, full_inv, doc_name))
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
    fname = safe_filename(doc.original_filename).replace('"', "")
    return Response(
        content=data,
        media_type=doc.mime_type,
        headers={
            "Content-Disposition": f'attachment; filename="{fname}"',
            "X-Content-Type-Options": "nosniff",
        },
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
