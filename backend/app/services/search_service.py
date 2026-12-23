"""Unified document & invoice search service: keyword, semantic (pgvector / cosine), and hybrid."""
from __future__ import annotations

import re
from datetime import date
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.database.types import pgvector_enabled_for_dialect
from app.models.document import Document, DocumentChunk, ExtractedText
from app.models.invoice import Invoice
from app.schemas.invoice import SearchHitOut
from app.search.embeddings import cosine_similarity, embed_texts
from app.utils.normalization import to_decimal


def _make_snippet(text: str, query: str, max_len: int = 220) -> str:
    clean = re.sub(r"\s+", " ", (text or "")).strip()
    if not clean:
        return ""
    if not query:
        return clean[:max_len] + ("..." if len(clean) > max_len else "")
    tokens = [t for t in re.split(r"\s+", query.strip().lower()) if len(t) >= 2]
    low = clean.lower()
    pos = -1
    for tok in tokens:
        idx = low.find(tok)
        if idx >= 0:
            pos = idx
            break
    if pos < 0:
        return clean[:max_len] + ("..." if len(clean) > max_len else "")
    start = max(0, pos - 60)
    end = min(len(clean), start + max_len)
    prefix = "..." if start > 0 else ""
    suffix = "..." if end < len(clean) else ""
    return f"{prefix}{clean[start:end]}{suffix}"


def search_documents(
    db: Session,
    *,
    q: str = "",
    mode: str = "hybrid",  # keyword | semantic | hybrid
    file_type: str | None = None,
    status: str | None = None,
    supplier: str | None = None,
    currency: str | None = None,
    validation_status: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    min_total: Decimal | None = None,
    max_total: Decimal | None = None,
    sort_by: str = "relevance",  # relevance | date | total | newest
    sort_dir: str = "desc",
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[SearchHitOut], int]:
    query_str = (q or "").strip()
    hits_by_key: dict[tuple[int, int | None], SearchHitOut] = {}

    def _base_doc_filters(stmt):
        if file_type:
            stmt = stmt.where(Document.file_type == file_type)
        if status:
            stmt = stmt.where(Document.status == status)
        return stmt

    def _base_inv_filters(stmt):
        if supplier:
            stmt = stmt.where(func.lower(Invoice.supplier_name).contains(supplier.strip().lower()))
        if currency:
            stmt = stmt.where(func.upper(Invoice.currency) == currency.strip().upper())
        if validation_status:
            stmt = stmt.where(Invoice.validation_status == validation_status)
        if date_from:
            stmt = stmt.where(Invoice.invoice_date >= date_from)
        if date_to:
            stmt = stmt.where(Invoice.invoice_date <= date_to)
        if min_total is not None:
            stmt = stmt.where(Invoice.total >= min_total)
        if max_total is not None:
            stmt = stmt.where(Invoice.total <= max_total)
        return stmt

    has_inv_filters = any(
        x is not None and x != "" for x in (supplier, currency, validation_status, date_from, date_to, min_total, max_total)
    )

    # 1. Keyword search across Invoices and Documents + ExtractedText
    if mode in ("keyword", "hybrid") or not query_str:
        inv_stmt = select(Invoice, Document).join(Document, Document.id == Invoice.document_id)
        inv_stmt = _base_doc_filters(inv_stmt)
        inv_stmt = _base_inv_filters(inv_stmt)
        if query_str:
            like = f"%{query_str.lower()}%"
            conds = [
                func.lower(Invoice.invoice_number).like(like),
                func.lower(Invoice.supplier_name).like(like),
                func.lower(Invoice.customer_name).like(like),
                func.lower(Document.original_filename).like(like),
                func.lower(Invoice.currency).like(like),
            ]
            num_val = to_decimal(query_str)
            if num_val is not None:
                conds.append(Invoice.total == num_val)
            inv_stmt = inv_stmt.where(or_(*conds))
        for inv, doc in db.execute(inv_stmt.limit(500)).all():
            score = 1.0
            if query_str:
                ql = query_str.lower()
                if inv.invoice_number and ql in inv.invoice_number.lower():
                    score = 1.0 if inv.invoice_number.lower() == ql else 0.92
                elif inv.supplier_name and ql in inv.supplier_name.lower():
                    score = 0.85
                elif inv.customer_name and ql in inv.customer_name.lower():
                    score = 0.8
                elif ql in doc.original_filename.lower():
                    score = 0.78
                else:
                    score = 0.72
            snippet = f"Invoice {inv.invoice_number or 'N/A'} · Supplier: {inv.supplier_name or 'N/A'} · Customer: {inv.customer_name or 'N/A'} · Total: {inv.total or 'N/A'} {inv.currency or ''}".strip()
            hits_by_key[(doc.id, inv.id)] = SearchHitOut(
                document_id=doc.id,
                document_name=doc.original_filename,
                file_type=doc.file_type,
                document_status=doc.status,
                invoice_id=inv.id,
                invoice_number=inv.invoice_number,
                invoice_date=inv.invoice_date,
                supplier_name=inv.supplier_name,
                customer_name=inv.customer_name,
                total=inv.total,
                currency=inv.currency,
                validation_status=inv.validation_status,
                page_number=inv.source_page_start,
                snippet=snippet,
                score=round(score, 4),
                match_type="keyword",
            )

        # Also search full extracted text for documents when query_str is provided and no invoice-only filter excludes them
        if query_str and not has_inv_filters:
            txt_stmt = select(ExtractedText, Document).join(Document, Document.id == ExtractedText.document_id)
            txt_stmt = _base_doc_filters(txt_stmt)
            like = f"%{query_str.lower()}%"
            txt_stmt = txt_stmt.where(
                or_(func.lower(ExtractedText.content).like(like), func.lower(Document.original_filename).like(like))
            )
            seen_docs = {doc_id for doc_id, _ in hits_by_key}
            for et, doc in db.execute(txt_stmt.limit(300)).all():
                if doc.id in seen_docs:
                    continue
                seen_docs.add(doc.id)
                hits_by_key[(doc.id, None)] = SearchHitOut(
                    document_id=doc.id,
                    document_name=doc.original_filename,
                    file_type=doc.file_type,
                    document_status=doc.status,
                    page_number=et.page_number,
                    snippet=_make_snippet(et.content, query_str),
                    score=0.68,
                    match_type="keyword",
                )

    # 2. Semantic search via embeddings (pgvector on PostgreSQL, cosine similarity in Python on SQLite)
    if query_str and mode in ("semantic", "hybrid"):
        q_vecs, _ = embed_texts([query_str])
        if q_vecs:
            q_vec = q_vecs[0]
            chunk_stmt = select(DocumentChunk, Document).join(Document, Document.id == DocumentChunk.document_id)
            chunk_stmt = _base_doc_filters(chunk_stmt)
            if has_inv_filters:
                sub = _base_inv_filters(select(Invoice.document_id)).distinct()
                chunk_stmt = chunk_stmt.where(Document.id.in_(sub))

            use_pgvector_sql = db.bind is not None and pgvector_enabled_for_dialect(db.bind.dialect)
            best_by_doc: dict[int, tuple[float, DocumentChunk, Document]] = {}
            if use_pgvector_sql:
                distance = DocumentChunk.embedding.cosine_distance(q_vec)
                rows = db.execute(
                    chunk_stmt.where(DocumentChunk.embedding.is_not(None))
                    .add_columns(distance.label("dist"))
                    .order_by(distance.asc())
                    .limit(100)
                ).all()
                for chunk, doc, dist in rows:
                    sim = max(0.0, 1.0 - float(dist))
                    if doc.id not in best_by_doc or sim > best_by_doc[doc.id][0]:
                        best_by_doc[doc.id] = (sim, chunk, doc)
            else:
                rows = db.execute(chunk_stmt.where(DocumentChunk.embedding.is_not(None)).limit(2000)).all()
                for chunk, doc in rows:
                    if chunk.embedding is None:
                        continue
                    sim = cosine_similarity(q_vec, chunk.embedding)
                    if sim < 0.08:
                        continue
                    if doc.id not in best_by_doc or sim > best_by_doc[doc.id][0]:
                        best_by_doc[doc.id] = (sim, chunk, doc)

            for doc_id, (sim, chunk, doc) in best_by_doc.items():
                existing_keys = [k for k in hits_by_key if k[0] == doc_id]
                if existing_keys:
                    for k in existing_keys:
                        hit = hits_by_key[k]
                        hit.score = round(min(1.0, max(hit.score, sim) + 0.1 * min(hit.score, sim)), 4)
                        hit.match_type = "hybrid"
                else:
                    inv = db.scalar(select(Invoice).where(Invoice.document_id == doc_id).order_by(Invoice.id.asc()).limit(1))
                    hits_by_key[(doc_id, inv.id if inv else None)] = SearchHitOut(
                        document_id=doc.id,
                        document_name=doc.original_filename,
                        file_type=doc.file_type,
                        document_status=doc.status,
                        invoice_id=inv.id if inv else None,
                        invoice_number=inv.invoice_number if inv else None,
                        invoice_date=inv.invoice_date if inv else None,
                        supplier_name=inv.supplier_name if inv else None,
                        customer_name=inv.customer_name if inv else None,
                        total=inv.total if inv else None,
                        currency=inv.currency if inv else None,
                        validation_status=inv.validation_status if inv else None,
                        page_number=chunk.page_number,
                        snippet=_make_snippet(chunk.content, query_str),
                        score=round(sim, 4),
                        match_type="semantic",
                    )

    results = list(hits_by_key.values())
    reverse = sort_dir.lower() != "asc"
    if sort_by == "date":
        results.sort(key=lambda h: (h.invoice_date or date.min, h.score), reverse=reverse)
    elif sort_by == "total":
        results.sort(key=lambda h: (h.total if h.total is not None else Decimal("-999999999"), h.score), reverse=reverse)
    elif sort_by == "newest":
        results.sort(key=lambda h: (h.document_id, h.invoice_id or 0), reverse=reverse)
    else:
        results.sort(key=lambda h: (h.score, h.document_id), reverse=reverse)

    total = len(results)
    start = (page - 1) * page_size
    return results[start : start + page_size], total
