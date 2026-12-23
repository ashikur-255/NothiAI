"""Extraction service: orchestrates processors, spreadsheet ledger parsing, AI extraction,
database persistence, financial validation, and embedding indexing.
"""
from __future__ import annotations

from collections import OrderedDict
from decimal import Decimal
from typing import Callable

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.ai.extraction_engine import (
    DocumentSegment,
    ExtractionEngine,
    MAX_SEGMENT_PAGES,
    SegmentPage,
    _HEADER_STRONG,
    _TOTAL_LINE,
    extract_document_segments,
)
from app.ai.heuristic_extractor import find_invoice_number
from app.core.config import settings
from app.core.logging import get_logger
from app.models.document import Document, DocumentChunk, DocumentPage, ExtractedText
from app.models.invoice import Invoice
from app.models.line_item import InvoiceLineItem
from app.processors import process_bytes
from app.processors.base import PageContent, ProcessedDocument, TabularSheet
from app.processors.pdf_processor import PDFProcessor, page_text_with_tables, pdf_metadata
from app.processors.tabular import is_invoice_ledger, map_columns
from app.schemas.extraction import ExtractedInvoice, ExtractedLineItem
from app.search.embeddings import chunk_text, embed_texts
from app.services.validation_service import validate_invoice
from app.utils.normalization import (
    clean_text,
    decimal_to_str,
    normalize_currency,
    normalize_invoice_number,
    normalize_name,
    parse_date,
    to_decimal,
)
from app.utils.storage import get_storage

logger = get_logger(__name__)

ProgressFn = Callable[[int, str], None]


def extract_invoices_from_sheet(sheet: TabularSheet) -> list[ExtractedInvoice]:
    """Deterministically parse invoice records from an invoice-ledger spreadsheet/CSV sheet.

    Supports both one-row-per-invoice ledgers and multi-row-per-invoice tables (grouped by
    normalized invoice number, where each row contributes a line item).
    """
    mapping = map_columns(sheet.headers)
    if not is_invoice_ledger(mapping):
        return []
    grouped: OrderedDict[str, list[tuple[int, dict]]] = OrderedDict()
    for idx, row in enumerate(sheet.rows, start=sheet.header_row_index + 2):
        inv_raw = row.get(mapping["invoice_number"])
        key = normalize_invoice_number(inv_raw)
        if not key:
            continue
        grouped.setdefault(key, []).append((idx, row))

    invoices: list[ExtractedInvoice] = []
    for _norm_key, group in grouped.items():
        first_row_num, first = group[0]
        last_row_num = group[-1][0]

        def val(field_name: str, row: dict = first):
            col = mapping.get(field_name)
            return row.get(col) if col else None

        inv_no = clean_text(val("invoice_number"))
        inv_date = parse_date(val("invoice_date"))
        supplier = clean_text(val("supplier_name"))
        customer = clean_text(val("customer_name"))
        currency = normalize_currency(val("currency"))
        subtotal = to_decimal(val("subtotal"))
        tax = to_decimal(val("tax"))
        discount = to_decimal(val("discount"))
        other = to_decimal(val("other_charges"))
        total = to_decimal(val("total"))

        line_items: list[ExtractedLineItem] = []
        has_line_cols = any(k in mapping for k in ("description", "quantity", "unit_price", "line_total"))
        if has_line_cols:
            for li_idx, (_rnum, row) in enumerate(group, start=1):
                desc = clean_text(val("description", row))
                qty = to_decimal(val("quantity", row))
                price = to_decimal(val("unit_price", row))
                ltax = to_decimal(val("line_tax", row))
                ltot = to_decimal(val("line_total", row))
                if any(x is not None for x in (desc, qty, price, ltot)):
                    line_items.append(
                        ExtractedLineItem(
                            line_number=li_idx,
                            description=desc,
                            quantity=qty,
                            unit_price=price,
                            tax=ltax,
                            line_total=ltot,
                            confidence=1.0,
                            source_page=sheet.page_number,
                        )
                    )
        # If multi-row invoice and header amounts weren't repeated as totals, sum line totals only if header total absent?
        # Rule: never invent missing values — keep null if missing in sheet.
        if len(group) > 1 and total is not None:
            # Check if rows carry per-line totals in the 'total' column instead of repeated invoice total
            totals_in_group = [to_decimal(val("total", r)) for _, r in group]
            if len({t for t in totals_in_group if t is not None}) > 1:
                total = sum((t for t in totals_in_group if t is not None), Decimal(0))
                if subtotal is not None:
                    subs = [to_decimal(val("subtotal", r)) for _, r in group]
                    if len({s for s in subs if s is not None}) > 1:
                        subtotal = sum((s for s in subs if s is not None), Decimal(0))
                if tax is not None:
                    taxes = [to_decimal(val("tax", r)) for _, r in group]
                    if len({t for t in taxes if t is not None}) > 1:
                        tax = sum((t for t in taxes if t is not None), Decimal(0))

        ref = f"{sheet.name}!row {first_row_num}" if first_row_num == last_row_num else f"{sheet.name}!rows {first_row_num}-{last_row_num}"
        field_conf = {
            f: (1.0 if locals_val is not None else None)
            for f, locals_val in (
                ("invoice_number", inv_no),
                ("invoice_date", inv_date),
                ("supplier_name", supplier),
                ("customer_name", customer),
                ("subtotal", subtotal),
                ("tax", tax),
                ("discount", discount),
                ("other_charges", other),
                ("total", total),
                ("currency", currency),
            )
        }
        invoices.append(
            ExtractedInvoice(
                document_type="invoice",
                invoice_number=inv_no,
                invoice_date=inv_date,
                supplier_name=supplier,
                customer_name=customer,
                subtotal=subtotal,
                tax=tax,
                discount=abs(discount) if discount is not None and discount < 0 else discount,
                other_charges=other,
                total=total,
                currency=currency,
                line_items=line_items,
                field_confidence=field_conf,
                field_sources={f: sheet.page_number for f, c in field_conf.items() if c is not None},
                provider="tabular",
                model="ledger-parser-v1",
                source_page_start=sheet.page_number,
                source_page_end=sheet.page_number,
                source_reference=ref,
                source_type="spreadsheet",
            )
        )
    return invoices


def _snapshot_original(ext: ExtractedInvoice) -> dict:
    return {
        "invoice_number": ext.invoice_number,
        "invoice_date": ext.invoice_date.isoformat() if ext.invoice_date else None,
        "supplier_name": ext.supplier_name,
        "customer_name": ext.customer_name,
        "subtotal": decimal_to_str(ext.subtotal),
        "tax": decimal_to_str(ext.tax),
        "discount": decimal_to_str(ext.discount),
        "other_charges": decimal_to_str(ext.other_charges),
        "total": decimal_to_str(ext.total),
        "currency": ext.currency,
        "line_items": [
            {
                "line_number": li.line_number,
                "description": li.description,
                "quantity": decimal_to_str(li.quantity),
                "unit_price": decimal_to_str(li.unit_price),
                "tax": decimal_to_str(li.tax),
                "line_total": decimal_to_str(li.line_total),
            }
            for li in ext.line_items
        ],
    }


def _persist_page(db: Session, document_id: int, page: PageContent) -> DocumentPage:
    dp = DocumentPage(
        document_id=document_id,
        page_number=page.page_number,
        label=page.label,
        width=page.width,
        height=page.height,
        extraction_method=page.method,
        ocr_confidence=page.confidence,
        text_length=len(page.text or ""),
        table_count=len(page.tables or []),
    )
    db.add(dp)
    db.flush()
    db.add(
        ExtractedText(
            document_id=document_id,
            page_id=dp.id,
            page_number=page.page_number,
            content=page.text or "",
            method=page.method,
            confidence=page.confidence,
            tables=page.tables or None,
        )
    )
    return dp


def _index_chunks(db: Session, document_id: int, pages: list[PageContent]) -> None:
    pending: list[tuple[int, int, str]] = []
    for p in pages:
        for idx, piece in enumerate(chunk_text(p.text)):
            pending.append((p.page_number, idx, piece))
    if not pending:
        return
    # Batch embeddings (max 64 per request)
    batch_size = 64
    for start in range(0, len(pending), batch_size):
        batch = pending[start : start + batch_size]
        vectors, model_name = embed_texts([t for _, _, t in batch])
        for (page_num, chunk_idx, text), vec in zip(batch, vectors):
            db.add(
                DocumentChunk(
                    document_id=document_id,
                    page_number=page_num,
                    chunk_index=chunk_idx,
                    content=text,
                    embedding=vec,
                    embedding_model=model_name,
                )
            )


def _persist_extracted_invoice(db: Session, document_id: int, ext: ExtractedInvoice) -> Invoice:
    inv = Invoice(
        document_id=document_id,
        source_type=ext.source_type,
        source_page_start=ext.source_page_start,
        source_page_end=ext.source_page_end,
        source_reference=ext.source_reference,
        invoice_number=ext.invoice_number,
        invoice_number_normalized=normalize_invoice_number(ext.invoice_number),
        invoice_date=ext.invoice_date,
        supplier_name=ext.supplier_name,
        supplier_normalized=normalize_name(ext.supplier_name),
        customer_name=ext.customer_name,
        subtotal=ext.subtotal,
        tax=ext.tax,
        discount=ext.discount,
        other_charges=ext.other_charges,
        total=ext.total,
        currency=ext.currency,
        is_credit_note=ext.is_credit_note,
        extraction_provider=ext.provider,
        extraction_model=ext.model,
        prompt_version=ext.prompt_version,
        overall_confidence=ext.overall_confidence,
        field_confidence=ext.field_confidence,
        field_sources=ext.field_sources,
        uncertain_fields=ext.uncertain_fields,
        extraction_warnings=ext.warnings,
        original_values=_snapshot_original(ext),
    )
    for li in ext.line_items:
        inv.line_items.append(
            InvoiceLineItem(
                line_number=li.line_number,
                description=li.description,
                quantity=li.quantity,
                unit_price=li.unit_price,
                tax=li.tax,
                line_total=li.line_total,
                confidence=li.confidence,
                source_page=li.source_page,
            )
        )
    db.add(inv)
    db.flush()
    validate_invoice(db, inv)
    return inv


def _stream_process_pdf(
    db: Session,
    document: Document,
    file_path,
    *,
    engine: ExtractionEngine,
    report: ProgressFn,
) -> list[Invoice]:
    """Stream a PDF page-by-page from disk with bounded memory (handles ~1,000-page PDFs safely).

    Pages, extracted text, semantic chunks, and closed invoice segments are persisted incrementally
    every PAGE_BATCH_SIZE pages rather than holding the full document in memory.
    """
    pdf_proc = PDFProcessor()
    meta = pdf_metadata(file_path)
    total_pages = int(meta["page_count"])
    document.page_count = total_pages
    document.doc_metadata = meta

    batch_size = max(1, settings.PAGE_BATCH_SIZE)
    batch_pages: list[PageContent] = []
    ocr_count = 0
    error_pages: list[int] = []
    empty_pages: list[int] = []
    warnings: list[str] = []
    saved_invoices: list[Invoice] = []
    current_segment: DocumentSegment | None = None

    def flush_segment(seg: DocumentSegment) -> None:
        ext = engine.extract_segment(seg, document_name=document.original_filename)
        if ext.has_content and ext.document_type != "other":
            saved_invoices.append(_persist_extracted_invoice(db, document.id, ext))
        else:
            warnings.append(f"No invoice data found on pages {seg.page_start}-{seg.page_end}")

    for page in pdf_proc.iter_pages(file_path):
        _persist_page(db, document.id, page)
        batch_pages.append(page)
        if page.method == "ocr":
            ocr_count += 1
        elif page.method == "error":
            error_pages.append(page.page_number)
        elif not page.text.strip():
            empty_pages.append(page.page_number)

        # Incremental segmentation: hold at most MAX_SEGMENT_PAGES in RAM
        text = page_text_with_tables(page)
        if text.strip():
            number = find_invoice_number(text)
            norm = normalize_invoice_number(number)
            top = "\n".join(text.strip().splitlines()[:12])
            strong_header = bool(_HEADER_STRONG.search(top))
            starts_new = (
                current_segment is None
                or (norm and current_segment.invoice_number and norm != normalize_invoice_number(current_segment.invoice_number))
                or (not norm and strong_header and current_segment.has_total)
                or (len(current_segment.pages) >= MAX_SEGMENT_PAGES)
            )
            if starts_new:
                if current_segment is not None:
                    flush_segment(current_segment)
                current_segment = DocumentSegment(
                    page_start=page.page_number, page_end=page.page_number, invoice_number=number
                )
            current_segment.pages.append(SegmentPage(page_number=page.page_number, text=text, tables=page.tables))
            current_segment.page_end = page.page_number
            if not current_segment.invoice_number and number:
                current_segment.invoice_number = number
            if _TOTAL_LINE.search(text):
                current_segment.has_total = True

        if len(batch_pages) >= batch_size:
            _index_chunks(db, document.id, batch_pages)
            db.flush()
            batch_pages.clear()
            pct = 10 + int(82 * (page.page_number / max(total_pages, 1)))
            report(pct, f"Streamed & indexed {page.page_number}/{total_pages} pages")

    if batch_pages:
        _index_chunks(db, document.id, batch_pages)
        db.flush()
        batch_pages.clear()
    if current_segment is not None:
        report(92, "Finalizing last invoice segment")
        flush_segment(current_segment)

    document.ocr_used = ocr_count > 0
    document.is_scanned = total_pages > 0 and ocr_count >= max(1, total_pages // 2)
    if error_pages:
        warnings.append(f"Unreadable pages: {error_pages[:20]}")
    if empty_pages:
        warnings.append(f"Pages with no extractable text: {empty_pages[:20]}")
    document.warnings = warnings or None
    db.flush()
    return saved_invoices


def process_and_extract_document(
    db: Session,
    document: Document,
    *,
    progress: ProgressFn | None = None,
    engine: ExtractionEngine | None = None,
) -> list[Invoice]:
    """Full processing pipeline for a persisted Document:
    1. Clear prior derived records (idempotent reprocessing)
    2. Stream PDF from disk (bounded memory) or run image/Excel/CSV processor
    3. Extract structured invoice(s) via tabular parser or AI/heuristic extraction
    4. Persist invoices + line items + original snapshot + run financial validation
    5. Chunk & embed extracted text for semantic search
    """
    def report(pct: int, step: str) -> None:
        if progress:
            progress(pct, step)

    storage = get_storage()

    # Clear prior derived artifacts before reprocessing
    db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document.id))
    db.execute(delete(Invoice).where(Invoice.document_id == document.id))
    db.execute(delete(DocumentPage).where(DocumentPage.document_id == document.id))
    db.flush()

    report(10, "Extracting document pages")
    if document.file_type == "pdf":
        file_path = storage.path_for(document.storage_key)
        return _stream_process_pdf(db, document, file_path, engine=engine or ExtractionEngine(), report=report)

    data = storage.get(document.storage_key)

    def _proc_progress(done: int, total: int, msg: str) -> None:
        pct = 10 + int(45 * (done / max(total, 1)))
        report(pct, msg)

    processed = process_bytes(document.file_type, data, extension=document.extension, progress=_proc_progress)
    for page in processed.pages:
        _persist_page(db, document.id, page)
    db.flush()

    document.page_count = processed.page_count or len(processed.pages)
    document.is_scanned = processed.is_scanned
    document.ocr_used = processed.ocr_used
    document.doc_metadata = processed.metadata
    warnings = list(processed.warnings)

    report(60, "Extracting structured invoice data")
    extracted_list: list[ExtractedInvoice] = []
    if document.file_type in ("excel", "csv") and processed.sheets:
        non_ledger_pages: list[SegmentPage] = []
        for sheet, page in zip(processed.sheets, processed.pages):
            ledger_invoices = extract_invoices_from_sheet(sheet)
            if ledger_invoices:
                extracted_list.extend(ledger_invoices)
            else:
                non_ledger_pages.append(SegmentPage(page_number=page.page_number, text=page.text, tables=page.tables))
        if non_ledger_pages:
            segs, seg_warns = extract_document_segments(
                non_ledger_pages, document_name=document.original_filename, engine=engine
            )
            extracted_list.extend(segs)
            warnings.extend(seg_warns)
    else:
        seg_pages = [
            SegmentPage(page_number=p.page_number, text=page_text_with_tables(p), tables=p.tables)
            for p in processed.pages
        ]
        extracted_list, seg_warns = extract_document_segments(
            seg_pages,
            document_name=document.original_filename,
            engine=engine,
            progress=lambda done, tot, msg: report(60 + int(20 * done / max(tot, 1)), msg),
        )
        warnings.extend(seg_warns)

    report(82, "Persisting and validating invoices")
    saved_invoices = [_persist_extracted_invoice(db, document.id, ext) for ext in extracted_list]

    report(92, "Indexing document for search")
    _index_chunks(db, document.id, processed.pages)
    document.warnings = warnings or None
    db.flush()
    return saved_invoices
