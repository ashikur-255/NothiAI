"""Shared helpers for tabular data (Excel/CSV): header detection, cell normalization, column mapping."""
from __future__ import annotations

import math
import re
from datetime import date, datetime
from typing import Any

from app.utils.normalization import to_decimal

_NUMERIC_LIKE = re.compile(r"^[\s(\-+]*[$€£¥₹৳]?\s*[\d.,\s]+\s*[)%-]?\s*[A-Z]{0,3}$")


def is_empty(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    if isinstance(value, str) and not value.strip():
        return True
    try:
        import pandas as pd

        if value is pd.NaT:
            return True
    except Exception:  # pragma: no cover
        pass
    return False


def looks_numeric(value: Any) -> bool:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return not (isinstance(value, float) and math.isnan(value))
    if isinstance(value, str):
        return bool(_NUMERIC_LIKE.match(value.strip())) and any(c.isdigit() for c in value)
    return False


def normalize_cell(value: Any) -> Any:
    """Normalize a spreadsheet cell: empty -> None, numeric strings -> float, dates -> ISO string."""
    if is_empty(value):
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (datetime, date)):
        return value.date().isoformat() if isinstance(value, datetime) else value.isoformat()
    if hasattr(value, "isoformat") and hasattr(value, "year"):  # pandas Timestamp
        try:
            return value.date().isoformat()
        except Exception:
            return str(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if value.is_integer() and abs(value) < 1e15 else round(value, 6)
    text = str(value).strip()
    if looks_numeric(text) and not re.match(r"^0\d+$", text):  # keep zero-padded IDs as text
        dec = to_decimal(text)
        if dec is not None:
            f = float(dec)
            return int(f) if f.is_integer() and "." not in text and "," not in text else f
    return text


def detect_header_row(rows: list[list[Any]], max_scan: int = 25) -> int | None:
    """Return the index of the most plausible header row, or None if the table has no header."""
    if not rows:
        return None
    width = max((sum(not is_empty(c) for c in r) for r in rows[:max_scan]), default=0)
    if width == 0:
        return None
    best_idx, best_score = None, 0.0
    for idx, row in enumerate(rows[:max_scan]):
        cells = [c for c in row if not is_empty(c)]
        if len(cells) < max(2, int(width * 0.5)):
            continue
        texty = sum(1 for c in cells if isinstance(c, str) and not looks_numeric(c))
        unique_ratio = len({str(c).strip().lower() for c in cells}) / len(cells)
        text_ratio = texty / len(cells)
        # following row should contain data (some numerics) to confirm a header
        nxt = rows[idx + 1] if idx + 1 < len(rows) else []
        nxt_numeric = sum(1 for c in nxt if looks_numeric(c) or isinstance(c, (datetime, date)))
        score = text_ratio * unique_ratio + (0.2 if nxt_numeric else 0.0)
        if text_ratio >= 0.6 and score > best_score:
            best_idx, best_score = idx, score
            if score >= 1.0:
                break
    return best_idx


def make_headers(raw: list[Any]) -> list[str]:
    headers: list[str] = []
    seen: dict[str, int] = {}
    for i, h in enumerate(raw):
        name = re.sub(r"\s+", " ", str(h).strip()) if not is_empty(h) else f"column_{i + 1}"
        if name in seen:
            seen[name] += 1
            name = f"{name}_{seen[name]}"
        else:
            seen[name] = 1
        headers.append(name)
    return headers


# Column synonyms for invoice ledgers (lowercase, punctuation stripped)
COLUMN_SYNONYMS: dict[str, tuple[str, ...]] = {
    "invoice_number": ("invoice number", "invoice no", "invoice", "inv no", "inv number", "invoice id", "invoice num",
                       "bill no", "bill number", "document number", "doc no", "invoice #", "inv #", "reference", "ref"),
    "invoice_date": ("invoice date", "date", "inv date", "bill date", "document date", "issue date"),
    "supplier_name": ("supplier", "supplier name", "vendor", "vendor name", "seller", "from", "payee", "merchant"),
    "customer_name": ("customer", "customer name", "client", "client name", "buyer", "bill to", "sold to"),
    "subtotal": ("subtotal", "sub total", "net amount", "net", "amount before tax", "taxable amount", "net total"),
    "tax": ("tax", "vat", "gst", "tax amount", "vat amount", "sales tax", "total tax"),
    "total": ("total", "grand total", "total amount", "invoice total", "amount due", "gross amount", "gross", "amount"),
    "currency": ("currency", "ccy", "curr", "currency code"),
    "discount": ("discount", "discount amount"),
    "other_charges": ("shipping", "freight", "other charges", "handling", "delivery"),
    "description": ("description", "item", "item description", "product", "service", "details", "line description"),
    "quantity": ("quantity", "qty", "units", "count"),
    "unit_price": ("unit price", "price", "rate", "unit cost", "price per unit"),
    "line_tax": ("line tax", "item tax", "tax per line"),
    "line_total": ("line total", "line amount", "item total", "extended price", "ext price", "amount line"),
}


def _clean_header(h: str) -> str:
    return re.sub(r"[^a-z0-9#]+", " ", h.lower()).strip()


def map_columns(headers: list[str]) -> dict[str, str]:
    """Map canonical field -> actual header using exact synonym matching first, then containment."""
    cleaned = {h: _clean_header(h) for h in headers}
    mapping: dict[str, str] = {}
    used: set[str] = set()
    # pass 1: exact synonym
    for field, synonyms in COLUMN_SYNONYMS.items():
        for h, c in cleaned.items():
            if h not in used and c in synonyms:
                mapping[field] = h
                used.add(h)
                break
    # pass 2: containment (e.g. "Invoice No." / "Total (USD)")
    for field, synonyms in COLUMN_SYNONYMS.items():
        if field in mapping:
            continue
        for h, c in cleaned.items():
            if h in used:
                continue
            if any(re.search(rf"\b{re.escape(s)}\b", c) for s in synonyms if len(s) > 3):
                mapping[field] = h
                used.add(h)
                break
    return mapping


def is_invoice_ledger(mapping: dict[str, str]) -> bool:
    return "invoice_number" in mapping and any(k in mapping for k in ("total", "subtotal", "line_total"))
