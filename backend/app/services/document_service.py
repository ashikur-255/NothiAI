"""Document upload, listing, retrieval, preview rendering, reprocessing, and deletion."""
from __future__ import annotations

import io
from PIL import Image
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.core.exceptions import FileValidationError, NotFoundError
from app.models.base import DocumentStatus
from app.models.document import Document, DocumentPage, ExtractedText
from app.models.processing_job import ProcessingJob
from app.processors.pdf_processor import render_page_png
from app.repositories.audit_repository import record_audit
from app.schemas.document import DocumentOut, DocumentPageOut, DocumentStatusOut, DocumentUploadItem, DocumentUploadResponse
from app.services.job_service import enqueue_document_job
from app.utils.file_validation import validate_upload
from app.utils.storage import build_upload_key, get_storage, safe_filename


def upload_files(
    db: Session,
    files: list[tuple[str, bytes]],
    *,
    user_id: int | None = None,
    ip: str | None = None,
) -> DocumentUploadResponse:
    if not files:
        raise FileValidationError("No files provided")
    if len(files) > settings.MAX_FILES_PER_UPLOAD:
        raise FileValidationError(f"At most {settings.MAX_FILES_PER_UPLOAD} files can be uploaded per request")

    storage = get_storage()
    items: list[DocumentUploadItem] = []
    uploaded = duplicates = rejected = 0

    for raw_name, data in files:
        clean_name = safe_filename(raw_name or "upload")
        try:
            detected = validate_upload(clean_name, data, settings.max_upload_bytes)
        except FileValidationError as exc:
            rejected += 1
            items.append(DocumentUploadItem(filename=clean_name, status="rejected", error=exc.message))
            continue

        existing = db.scalar(select(Document).where(Document.sha256 == detected.sha256))
        if existing is not None:
            duplicates += 1
            items.append(
                DocumentUploadItem(
                    filename=clean_name,
                    status="duplicate",
                    document=DocumentOut.model_validate(existing),
                    duplicate_of_id=existing.id,
                    error=f"Duplicate file detected (matches document #{existing.id}: {existing.original_filename})",
                )
            )
            continue

        storage_key = build_upload_key(detected.extension)
        storage.put(storage_key, data)
        doc = Document(
            original_filename=clean_name,
            storage_key=storage_key,
            file_type=detected.file_type,
            mime_type=detected.mime_type,
            extension=detected.extension,
            file_size=detected.size,
            sha256=detected.sha256,
            status=DocumentStatus.UPLOADED.value,
            uploaded_by_id=user_id,
        )
        db.add(doc)
        db.flush()
        record_audit(
            db,
            action="document.upload",
            entity_type="document",
            entity_id=doc.id,
            user_id=user_id,
            details={"filename": clean_name, "file_type": detected.file_type, "size": detected.size},
            ip_address=ip,
        )
        db.commit()
        db.refresh(doc)

        job = enqueue_document_job(db, doc, job_type="process", user_id=user_id, ip=ip)
        db.refresh(doc)
        uploaded += 1
        items.append(
            DocumentUploadItem(
                filename=clean_name,
                status="queued",
                document=DocumentOut.model_validate(doc),
                job_id=job.id,
            )
        )

    return DocumentUploadResponse(uploaded=uploaded, duplicates=duplicates, rejected=rejected, items=items)


def list_documents(
    db: Session,
    *,
    file_type: str | None = None,
    status: str | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Document], int]:
    stmt = select(Document)
    count_stmt = select(func.count(Document.id))
    if file_type:
        stmt = stmt.where(Document.file_type == file_type)
        count_stmt = count_stmt.where(Document.file_type == file_type)
    if status:
        stmt = stmt.where(Document.status == status)
        count_stmt = count_stmt.where(Document.status == status)
    if search:
        like = f"%{search.strip().lower()}%"
        stmt = stmt.where(func.lower(Document.original_filename).like(like))
        count_stmt = count_stmt.where(func.lower(Document.original_filename).like(like))
    total = db.scalar(count_stmt) or 0
    rows = db.scalars(stmt.order_by(Document.created_at.desc(), Document.id.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return list(rows), total


def get_document(db: Session, document_id: int) -> Document:
    doc = db.get(Document, document_id)
    if doc is None:
        raise NotFoundError("Document not found")
    return doc


def get_document_status(db: Session, document_id: int) -> DocumentStatusOut:
    doc = get_document(db, document_id)
    job = db.scalar(
        select(ProcessingJob)
        .where(ProcessingJob.document_id == document_id)
        .order_by(ProcessingJob.created_at.desc(), ProcessingJob.id.desc())
        .limit(1)
    )
    return DocumentStatusOut(
        document_id=doc.id,
        status=doc.status,
        page_count=doc.page_count,
        processing_time_ms=doc.processing_time_ms,
        error_code=doc.error_code,
        error_message=doc.error_message,
        job_id=job.id if job else None,
        job_status=job.status if job else None,
        progress=job.progress if job else (100 if doc.status in ("completed", "needs_review") else 0),
        current_step=job.current_step if job else None,
        attempts=job.attempts if job else 0,
        max_attempts=job.max_attempts if job else settings.JOB_MAX_ATTEMPTS,
    )


def get_document_pages(
    db: Session, document_id: int, *, page: int = 1, page_size: int = 20
) -> tuple[list[DocumentPageOut], int]:
    get_document(db, document_id)
    total = db.scalar(select(func.count(DocumentPage.id)).where(DocumentPage.document_id == document_id)) or 0
    pages = (
        db.scalars(
            select(DocumentPage)
            .options(joinedload(DocumentPage.extracted_texts))
            .where(DocumentPage.document_id == document_id)
            .order_by(DocumentPage.page_number.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .unique()
        .all()
    )
    out = []
    for p in pages:
        et: ExtractedText | None = p.extracted_texts[0] if p.extracted_texts else None
        out.append(
            DocumentPageOut(
                id=p.id,
                page_number=p.page_number,
                label=p.label,
                width=p.width,
                height=p.height,
                extraction_method=p.extraction_method,
                ocr_confidence=p.ocr_confidence,
                text_length=p.text_length,
                table_count=p.table_count,
                text=et.content if et else "",
                tables=et.tables if et else None,
            )
        )
    return out, total


def render_document_page_image(db: Session, document_id: int, page_number: int, *, zoom: float = 1.5) -> tuple[bytes, str]:
    doc = get_document(db, document_id)
    storage = get_storage()
    if doc.file_type == "pdf":
        return render_page_png(storage.path_for(doc.storage_key), page_number, zoom=zoom), "image/png"
    data = storage.get(doc.storage_key)
    if doc.file_type == "image":
        with Image.open(io.BytesIO(data)) as img:
            frames = getattr(img, "n_frames", 1) or 1
            if page_number < 1 or page_number > frames:
                raise NotFoundError("Page out of range")
            img.seek(page_number - 1)
            frame = img.convert("RGB")
            if zoom != 1.0:
                zoom = max(0.25, min(zoom, 3.0))
                frame = frame.resize((max(1, int(frame.width * zoom)), max(1, int(frame.height * zoom))), Image.LANCZOS)
            buf = io.BytesIO()
            frame.save(buf, format="PNG")
            return buf.getvalue(), "image/png"
    raise NotFoundError("Visual preview is only available for PDF and image documents")


def delete_document(db: Session, document_id: int, *, user_id: int | None = None, ip: str | None = None) -> None:
    doc = get_document(db, document_id)
    key = doc.storage_key
    name = doc.original_filename
    db.delete(doc)
    record_audit(
        db,
        action="document.delete",
        entity_type="document",
        entity_id=document_id,
        user_id=user_id,
        details={"filename": name},
        ip_address=ip,
    )
    db.commit()
    get_storage().delete(key)
