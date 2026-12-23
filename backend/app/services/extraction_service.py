"""Extraction service: orchestrates processors, spreadsheet ledger parsing, AI extraction,
database persistence, financial validation, and embedding indexing.
"""
from __future__ import annotations

from collections import OrderedDict
from decimal import Decimal
from typing import Callable

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.ai.extraction_engine import ExtractionEngine, SegmentPage, extract_document_segments
from app.core.config import settings
from app.core.logging import get_logger
from app.models.document import Document, DocumentChunk, DocumentPage, ExtractedText
from app.models.invoice import Invoice
from app.models.line_item import InvoiceLineItem
from app.processors import process_bytes
from app.processors.base import PageContent, ProcessedDocument, TabularSheet
from app.processors.pdf_processor import PDFProcessor, finalize_pdf_flags, page_text_with_tables, pdf_metadata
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


def process_and_extract_document(
    db: Session,
    document: Document,
    *,
    progress: ProgressFn | None = None,
    engine: ExtractionEngine | None = None,
) -> list[Invoice]:
    """Full processing pipeline for a persisted Document:
    1. Clear prior derived records (idempotent reprocessing)
    2. Run file processor (batched for large PDFs) and persist pages + extracted text
    3. Extract structured invoice(s) via tabular parser or AI/heuristic extraction
    4. Persist invoices + line items + original snapshot
    5. Run financial validation engine on every invoice
    6. Chunk & embed extracted text for semantic search
    """
    def report(pct: int, step: str) -> None:
        if progress:
            progress(pct, step)

    storage = get_storage()
    data = storage.get(document.storage_key)

    # Clear prior derived artifacts before reprocessing
    db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document.id))
    db.execute(delete(Invoice).where(Invoice.document_id == document.id))
    db.execute(delete(DocumentPage).where(DocumentPage.document_id == document.id))
    db.flush()

    report(10, "Extracting document pages")
    processed: ProcessedDocument
    if document.file_type == "pdf":
        pdf_proc = PDFProcessor()
        total_pages = pdf_proc.page_count(data)
        processed = ProcessedDocument(file_type="pdf", page_count=total_pages)
        processed.metadata.update(pdf_metadata(data))
        batch_size = max(1, settings.PAGE_BATCH_SIZE)
        for batch_start in range(0, total_pages, batch_size):
            batch_end = min(batch_start + batch_size, total_pages)
            for page in pdf_proc.iter_pages(data, start=batch_start, end=batch_end):
                processed.pages.append(page)
                _persist_page(db, document.id, page)
            db.flush()
            pct = 10 + int(45 * (batch_end / max(total_pages, 1)))
            report(pct, f"Processed pages {batch_start + 1}-{batch_end} of {total_pages}")
        finalize_pdf_flags(processed)
    else:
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
    saved_invoices: list[Invoice] = []
    for ext in extracted_list:
        inv = Invoice(
            document_id=document.id,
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
        saved_invoices.append(inv)

    report(92, "Indexing document for search")
    _index_chunks(db, document.id, processed.pages)
    document.warnings = warnings or None
    db.flush()
    return saved_invoices
