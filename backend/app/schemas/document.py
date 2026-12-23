"""Document upload, listing, page and result schemas."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    original_filename: str
    file_type: str
    mime_type: str
    extension: str
    file_size: int
    sha256: str
    status: str
    page_count: int | None = None
    is_scanned: bool
    ocr_used: bool
    processing_started_at: datetime | None = None
    processing_completed_at: datetime | None = None
    processing_time_ms: int | None = None
    error_code: str | None = None
    error_message: str | None = None
    warnings: list[str] | None = None
    metadata: dict[str, Any] | None = Field(default=None, validation_alias="doc_metadata")
    uploaded_by_id: int | None = None
    created_at: datetime
    updated_at: datetime


class DocumentUploadItem(BaseModel):
    filename: str
    status: str  # queued | duplicate | rejected
    document: DocumentOut | None = None
    job_id: int | None = None
    duplicate_of_id: int | None = None
    error: str | None = None


class DocumentUploadResponse(BaseModel):
    uploaded: int
    duplicates: int
    rejected: int
    items: list[DocumentUploadItem]


class DocumentStatusOut(BaseModel):
    document_id: int
    status: str
    page_count: int | None = None
    processing_time_ms: int | None = None
    error_code: str | None = None
    error_message: str | None = None
    job_id: int | None = None
    job_status: str | None = None
    progress: int = 0
    current_step: str | None = None
    attempts: int = 0
    max_attempts: int = 3


class DocumentPageOut(BaseModel):
    id: int
    page_number: int
    label: str | None = None
    width: float | None = None
    height: float | None = None
    extraction_method: str
    ocr_confidence: float | None = None
    text_length: int
    table_count: int
    text: str = ""
    tables: list[Any] | None = None
