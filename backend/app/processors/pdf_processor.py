"""PDF processing with PyMuPDF (text, rendering) and pdfplumber (tables).

* Digital pages: native text extraction (reading order sorted).
* Scanned pages (little/no text layer): rendered at OCR_DPI and passed through OCR.
* Large (~1,000-page) PDFs: accepts a file path so PyMuPDF reads lazily from disk without
  loading the full binary into RAM. `iter_pages` streams one page at a time over a single open
  document handle, and `pdfplumber` is opened lazily and closed immediately after
  TABLE_EXTRACTION_MAX_PAGES.
"""
from __future__ import annotations

import io
from pathlib import Path
from typing import Iterator

from PIL import Image

from app.core.config import settings
from app.core.exceptions import ProcessingError
from app.core.logging import get_logger
from app.processors.base import PageContent, ProcessedDocument, ProgressCallback, table_to_text
from app.processors.image_processor import ocr_pil_image

logger = get_logger(__name__)

INVOICE_HINTS = ("invoice", "total", "qty", "quantity", "amount", "subtotal", "tax", "price", "bill")
PDFSource = bytes | str | Path


def _open(source: PDFSource):
    import pymupdf

    try:
        if isinstance(source, (str, Path)):
            doc = pymupdf.open(str(source))
        else:
            doc = pymupdf.open(stream=source, filetype="pdf")
    except Exception as exc:
        raise ProcessingError(f"PDF is corrupted or unreadable: {exc}", code="corrupted_file") from exc
    if doc.needs_pass and not doc.authenticate(""):
        doc.close()
        raise ProcessingError("PDF is password-protected/encrypted", code="encrypted_pdf")
    if doc.page_count == 0:
        doc.close()
        raise ProcessingError("PDF contains no pages", code="corrupted_file")
    if doc.page_count > settings.MAX_PDF_PAGES:
        doc.close()
        raise ProcessingError(
            f"PDF has {doc.page_count} pages, exceeding MAX_PDF_PAGES={settings.MAX_PDF_PAGES}", code="too_many_pages"
        )
    return doc


def pdf_metadata(source: PDFSource) -> dict:
    with _open(source) as doc:
        meta = {k: v for k, v in (doc.metadata or {}).items() if v}
        meta["page_count"] = doc.page_count
        meta["encrypted"] = bool(doc.is_encrypted)
        return meta


class PDFProcessor:
    def __init__(self, *, extract_tables: bool = True, ocr_enabled: bool = True):
        self.extract_tables = extract_tables
        self.ocr_enabled = ocr_enabled

    def page_count(self, source: PDFSource) -> int:
        with _open(source) as doc:
            return doc.page_count

    def iter_pages(self, source: PDFSource, start: int = 0, end: int | None = None) -> Iterator[PageContent]:
        """Yield PageContent for pages [start, end) (0-based indices) over a single open handle."""
        import pymupdf

        doc = _open(source)
        plumber = None
        plumber_attempted = False
        try:
            end = doc.page_count if end is None else min(end, doc.page_count)
            for index in range(start, end):
                try:
                    page = doc.load_page(index)
                    text = page.get_text("text", sort=True) or ""
                    width, height = float(page.rect.width), float(page.rect.height)
                except Exception as exc:
                    logger.warning("Page %s unreadable: %s", index + 1, exc)
                    yield PageContent(page_number=index + 1, text="", method="error", confidence=0.0)
                    continue
                method, confidence = "text", None
                if len(text.strip()) < settings.MIN_TEXT_CHARS_PER_PAGE and self.ocr_enabled:
                    zoom = settings.OCR_DPI / 72.0
                    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), colorspace=pymupdf.csGRAY, alpha=False)
                    image = Image.frombytes("L", (pix.width, pix.height), pix.samples)
                    result, _steps = ocr_pil_image(image)
                    if len(result.text.strip()) > len(text.strip()):
                        text, method, confidence = result.text, "ocr", result.confidence
                tables: list = []
                if self.extract_tables and method == "text" and index < settings.TABLE_EXTRACTION_MAX_PAGES:
                    lowered = text.lower()
                    if any(h in lowered for h in INVOICE_HINTS):
                        if not plumber_attempted:
                            plumber_attempted = True
                            try:
                                import pdfplumber

                                plumber = (
                                    pdfplumber.open(str(source))
                                    if isinstance(source, (str, Path))
                                    else pdfplumber.open(io.BytesIO(source))
                                )
                            except Exception as exc:
                                logger.warning("pdfplumber could not open PDF: %s", exc)
                        if plumber is not None:
                            try:
                                raw_tables = plumber.pages[index].extract_tables() or []
                                tables = [
                                    [[(c.strip() if isinstance(c, str) else c) for c in row] for row in t]
                                    for t in raw_tables
                                    if t and len(t) >= 2
                                ]
                            except Exception as exc:
                                logger.debug("Table extraction failed on page %s: %s", index + 1, exc)
                elif plumber is not None and index >= settings.TABLE_EXTRACTION_MAX_PAGES:
                    # Release pdfplumber memory once past the table extraction threshold.
                    plumber.close()
                    plumber = None

                yield PageContent(
                    page_number=index + 1,
                    text=text,
                    method=method,
                    confidence=confidence,
                    tables=tables,
                    width=width,
                    height=height,
                )
        finally:
            if plumber is not None:
                plumber.close()
            doc.close()

    def process(self, source: PDFSource, *, progress: ProgressCallback | None = None) -> ProcessedDocument:
        total = self.page_count(source)
        result = ProcessedDocument(file_type="pdf", page_count=total)
        result.metadata.update(pdf_metadata(source))
        for page in self.iter_pages(source):
            result.pages.append(page)
            if progress:
                progress(page.page_number, total, f"Page {page.page_number}/{total}")
        finalize_pdf_flags(result)
        return result


def finalize_pdf_flags(result: ProcessedDocument) -> None:
    ocr_pages = [p for p in result.pages if p.method == "ocr"]
    error_pages = [p.page_number for p in result.pages if p.method == "error"]
    result.ocr_used = bool(ocr_pages)
    result.is_scanned = bool(result.pages) and len(ocr_pages) >= max(1, len(result.pages) // 2)
    if error_pages:
        result.warnings.append(f"Unreadable pages: {error_pages[:20]}")
    empty = [p.page_number for p in result.pages if not p.text.strip() and p.method != "error"]
    if empty:
        result.warnings.append(f"Pages with no extractable text: {empty[:20]}")


def page_text_with_tables(page: PageContent) -> str:
    if not page.tables:
        return page.text
    parts = [page.text]
    for i, table in enumerate(page.tables, start=1):
        parts.append(f"[Table {i}]\n{table_to_text(table)}")
    return "\n".join(parts)


def render_page_png(source: PDFSource, page_number: int, zoom: float = 1.5) -> bytes:
    import pymupdf

    with _open(source) as doc:
        if page_number < 1 or page_number > doc.page_count:
            raise ProcessingError("Page out of range", code="page_out_of_range")
        page = doc.load_page(page_number - 1)
        zoom = max(0.25, min(zoom, 4.0))
        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
        return pix.tobytes("png")
