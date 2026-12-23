"""Processor registry: pick the right engine for a file type."""
from __future__ import annotations

from app.core.exceptions import ProcessingError
from app.processors.base import ProcessedDocument, ProgressCallback
from app.processors.csv_processor import CSVProcessor
from app.processors.excel_processor import ExcelProcessor
from app.processors.image_processor import ImageProcessor
from app.processors.pdf_processor import PDFProcessor


def process_bytes(file_type: str, data: bytes, *, extension: str = "", progress: ProgressCallback | None = None) -> ProcessedDocument:
    if file_type == "pdf":
        return PDFProcessor().process(data, progress=progress)
    if file_type == "image":
        return ImageProcessor().process(data, progress=progress)
    if file_type == "excel":
        return ExcelProcessor().process(data, progress=progress, extension=extension)
    if file_type == "csv":
        return CSVProcessor().process(data, progress=progress)
    raise ProcessingError(f"Unsupported file type: {file_type}", code="unsupported_type")
