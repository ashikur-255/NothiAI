"""Deterministic rule-based invoice extractor.

Used when no LLM provider is configured, or as a fallback when the LLM fails. It only reads values
that are explicitly labelled in the text (regex + layout rules) and never computes missing values.
Output uses the same `LLMInvoiceResponse` contract so it flows through the same validation and
grounding path as the LLM output.
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Any

from app.processors.tabular import map_columns
from app.schemas.extraction import FieldValue, LLMInvoiceResponse, LLMLineItem
from app.utils.normalization import CURRENCY_SYMBOLS, ISO_CURRENCIES, to_decimal

LABEL_CONF = 0.85
WEAK_CONF = 0.5

_AMOUNT = r"\(?-?\s*(?:[A-Z]{3}\s*)?[$€£¥₹৳]?\s*-?\d[\d,]*(?:\.\d+)?\)?(?:\s*[A-Z]{3})?"
_AMOUNT_RE = re.compile(
    r"\(?-?\s*[$€£¥₹৳]?\s*(?:\d{1,3}(?:[,.]\d{3})+(?:[.,]\d{1,4})?|\d+(?:[.,]\d{1,4})?)\)?"
)

_DATE_PATTERNS = [
    r"\d{4}-\d{1,2}-\d{1,2}",
    r"\d{1,2}[/.\-]\d{1,2}[/.\-]\d{2,4}",
    r"\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]{3,9}\.?,?\s+\d{4}",
    r"[A-Za-z]{3,9}\.?\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4}",
]
_DATE_RE = "(" + "|".join(_DATE_PATTERNS) + ")"

_INVOICE_NO_RE = re.compile(
    r"(?:invoice|inv|bill|receipt|credit\s*note)\s*(?:no\.?|number|num\.?|#|id)?\s*[:#.\-]?\s*(?:no\.?\s*)?[:#]?\s*"
    r"([A-Z0-9][A-Z0-9\-/_.]{1,40})",
    re.I,
)
_DATE_LABEL_RE = re.compile(
    r"(?:invoice\s*date|date\s*of\s*issue|issue\s*date|issued(?:\s*on)?|bill\s*date|receipt\s*date|date)\s*[:\-]?\s*" + _DATE_RE,
    re.I,
)

_LABELS: dict[str, list[str]] = {
    "subtotal": [r"sub[\s\-]?total", r"net\s+(?:amount|total)", r"amount\s+before\s+tax", r"total\s+excl(?:\.|uding)?\s+(?:tax|vat)", r"taxable\s+amount"],
    "tax": [r"(?:sales\s+)?tax(?:\s+amount)?(?:\s*\(?\d+(?:\.\d+)?\s*%\)?)?", r"vat(?:\s*\(?\d+(?:\.\d+)?\s*%\)?)?", r"gst(?:\s*\(?\d+(?:\.\d+)?\s*%\)?)?", r"total\s+tax"],
    "discount": [r"discount"],
    "other_charges": [r"shipping(?:\s*(?:&|and)\s*handling)?", r"freight", r"delivery(?:\s+charges?)?", r"handling", r"other\s+charges"],
    "total": [r"grand\s+total", r"total\s+due", r"amount\s+due", r"balance\s+due", r"invoice\s+total", r"total\s+amount", r"total\s+incl(?:\.|uding)?\s+(?:tax|vat)", r"total"],
}
_TOTAL_PRIORITY = ["grand\\s+total", "total\\s+due", "amount\\s+due", "invoice\\s+total", "total\\s+amount", "total\\s+incl", "balance\\s+due", "total"]
_EXCLUDE = {
    "tax": re.compile(
        r"sub[\s\-]?total|(?:tax|vat|gst)\s*(?:bin|id|no|number|reg|registration|invoice|act)|excl|before\s+tax|incl|total\s+(?:due|amount)|grand",
        re.I,
    ),
    "total": re.compile(r"sub[\s\-]?total|total\s+tax|total\s+excl|tax\s+total|qty|quantity|items?\s+total", re.I),
    "subtotal": re.compile(r"^$"),
    "discount": re.compile(r"^$"),
    "other_charges": re.compile(r"delivery\s*(?:address|date|note|to|location|challan|time|status)", re.I),
}

_SUPPLIER_LABEL = re.compile(r"^\s*(?:from|supplier|vendor|seller|issued\s+by|sold\s+by|company)\s*[:\-]\s*(.*)$", re.I)
_CUSTOMER_LABEL = re.compile(r"^\s*(?:bill(?:ed)?\s+to|invoice\s+to|sold\s+to|customer(?:\s+name)?|client|buyer|ship\s+to)\s*[:\-]?\s*(.*)$", re.I)
_SKIP_NAME = re.compile(
    r"^(?:tax\s+)?invoice\b|^receipt\b|^page\s+\d|^date\b|^invoice\s*(?:no|number|#)|^\d|^tel|^phone|^fax|^email|^e-mail|^www\.|^http|@|^vat|^tax\s*id|^address",
    re.I,
)


def _prep(text: str) -> list[str]:
    lines = []
    for raw in text.splitlines():
        line = raw.replace("\u00a0", " ")
        if " | " in line:  # spreadsheet rendering "Label | Value | ..."
            first, _, rest = line.partition(" | ")
            line = f"{first}: {rest.replace(' | ', '   ')}"
        line = re.sub(r"[ \t]+", " ", line).strip()
        if line and not line.startswith("--- Page"):
            lines.append(line)
    return lines


def _page_of(text: str, needle: str) -> int | None:
    idx = text.find(needle)
    if idx < 0:
        return None
    markers = list(re.finditer(r"--- Page (\d+) ---", text[: idx + 1]))
    return int(markers[-1].group(1)) if markers else None


def _last_amount(s: str) -> str | None:
    s = re.sub(r"\d+(?:\.\d+)?\s*%", " ", s)  # drop percentages (tax rates)
    matches = [m.group(0).strip() for m in _AMOUNT_RE.finditer(s)]
    matches = [m for m in matches if any(ch.isdigit() for ch in m)]
    return matches[-1] if matches else None


def _find_invoice_number(lines: list[str]) -> str | None:
    for line in lines[:80]:
        if re.search(r"due\s+date|po\s*(?:no|number|#)|order\s*(?:no|number|#)|tax\s*(?:id|reg)", line, re.I) and not re.search(r"invoice\s*(?:no|number|#)", line, re.I):
            continue
        for m in _INVOICE_NO_RE.finditer(line):
            token = m.group(1).strip(".-/_:")
            if not any(ch.isdigit() for ch in token):
                continue
            if re.fullmatch(_DATE_RE, token):
                continue
            if token.lower() in {"date", "number", "no"}:
                continue
            return token
    return None


def find_invoice_number(text: str) -> str | None:
    return _find_invoice_number(_prep(text))


def _find_date(lines: list[str]) -> str | None:
    best = None
    for line in lines[:100]:
        if re.search(r"\bdue\b|delivery|ship(?:ped|ping)?\s+date|period|order\s+date", line, re.I):
            continue
        m = _DATE_LABEL_RE.search(line)
        if m:
            if re.search(r"invoice\s*date|issue", line, re.I):
                return m.group(1)
            best = best or m.group(1)
    return best


def _find_amounts(lines: list[str]) -> dict[str, tuple[str, str]]:
    found: dict[str, tuple[str, str]] = {}
    total_candidates: list[tuple[int, str, str]] = []
    for i, line in enumerate(lines):
        low = line.lower()
        for field, patterns in _LABELS.items():
            if field == "total":
                continue
            if field in found:
                continue
            for pat in patterns:
                if re.match(rf"^\s*(?:less\s+)?{pat}\b", low) and not _EXCLUDE[field].search(low.split(":")[0] if field == "tax" else low):
                    amount = _last_amount(line[len(re.match(rf'^\s*(?:less\s+)?{pat}', low).group(0)):])
                    if amount is None and i + 1 < len(lines):
                        amount = _last_amount(lines[i + 1]) if re.fullmatch(_AMOUNT, lines[i + 1].strip()) else None
                    if amount is not None:
                        found[field] = (amount, line)
                    break
        if re.search(r"\btotal\b|amount\s+due|balance\s+due", low) and not _EXCLUDE["total"].search(low):
            label_match = None
            for prio, pat in enumerate(_TOTAL_PRIORITY):
                if re.search(rf"\b{pat}", low):
                    label_match = prio
                    break
            if label_match is not None:
                amount = _last_amount(line)
                if amount is None and i + 1 < len(lines) and re.fullmatch(_AMOUNT, lines[i + 1].strip()):
                    amount = lines[i + 1].strip()
                if amount is not None:
                    total_candidates.append((label_match, amount, line))
    if total_candidates:
        total_candidates.sort(key=lambda t: t[0])
        _, amount, line = total_candidates[0]
        found["total"] = (amount, line)
    return found


def _find_currency(text: str) -> str | None:
    codes = Counter(c for c in re.findall(r"\b([A-Z]{3})\b", text) if c in ISO_CURRENCIES)
    if codes:
        return codes.most_common(1)[0][0]
    symbols = Counter(code for sym, code in CURRENCY_SYMBOLS.items() if len(sym) == 1 for _ in range(text.count(sym)))
    if symbols:
        return symbols.most_common(1)[0][0]
    return None


def _next_name_line(lines: list[str], start: int) -> str | None:
    for line in lines[start : start + 4]:
        candidate = re.split(r"\s{3,}|:\s", line)[0].strip(" :-")
        if candidate and not _SKIP_NAME.search(candidate) and re.search(r"[A-Za-z]{2,}", candidate):
            return candidate
    return None


def _find_parties(lines: list[str]) -> tuple[tuple[str | None, float], tuple[str | None, float]]:
    supplier: tuple[str | None, float] = (None, 0.0)
    customer: tuple[str | None, float] = (None, 0.0)
    for i, line in enumerate(lines[:120]):
        if supplier[0] is None:
            m = _SUPPLIER_LABEL.match(line)
            if m:
                value = m.group(1).strip() or _next_name_line(lines, i + 1)
                if value:
                    supplier = (re.split(r"\s{3,}", value)[0].strip(), LABEL_CONF)
        if customer[0] is None:
            m = _CUSTOMER_LABEL.match(line)
            if m:
                value = m.group(1).strip()
                value = re.split(r"\s{3,}", value)[0].strip() if value else None
                if not value or _SKIP_NAME.search(value):
                    value = _next_name_line(lines, i + 1)
                if value:
                    customer = (value, LABEL_CONF)
    if supplier[0] is None:
        # Unlabelled: issuing company is conventionally the first prominent name line at the top.
        for line in lines[:8]:
            candidate = re.split(r"\s{3,}", line)[0].strip()
            if _CUSTOMER_LABEL.match(candidate):
                break
            if candidate and not _SKIP_NAME.search(candidate) and re.search(r"[A-Za-z]{3,}", candidate) and len(candidate) <= 80:
                supplier = (candidate, WEAK_CONF)
                break
    return supplier, customer


_LINE_RE_5 = re.compile(rf"^(?P<desc>.+?)\s+(?P<qty>\d+(?:[.,]\d+)?)\s+(?P<price>{_AMOUNT})\s+(?P<tax>{_AMOUNT})\s+(?P<total>{_AMOUNT})$")
_LINE_RE_4 = re.compile(rf"^(?P<desc>.+?)\s+(?P<qty>\d+(?:[.,]\d+)?)\s+(?P<price>{_AMOUNT})\s+(?P<total>{_AMOUNT})$")
_STOP_LINES = re.compile(r"^\s*(sub[\s\-]?total|total|tax|vat|gst|discount|shipping|amount\s+due|balance|notes?|terms|payment)\b", re.I)
_HEADER_LINE = re.compile(r"\b(description|item|product|service|details)\b.*\b(qty|quantity|units?|hours?)\b", re.I)


def _line_items_from_tables(tables: list[tuple[int, list[list[Any]]]]) -> list[LLMLineItem]:
    items: list[LLMLineItem] = []
    for page, table in tables:
        if not table or len(table) < 2:
            continue
        header = [str(c or "").strip() for c in table[0]]
        mapping = map_columns(header)
        if "description" not in mapping or not ({"quantity", "line_total", "total", "unit_price"} & set(mapping)):
            continue
        idx = {k: header.index(v) for k, v in mapping.items()}
        total_key = "line_total" if "line_total" in idx else ("total" if "total" in idx else None)
        for row in table[1:]:
            cells = [str(c).strip() if c is not None else None for c in row]
            desc = cells[idx["description"]] if idx["description"] < len(cells) else None
            if not desc or _STOP_LINES.match(desc):
                continue
            def cell(key):
                j = idx.get(key)
                return cells[j] if j is not None and j < len(cells) else None
            item = LLMLineItem(
                description=desc.replace("\n", " "),
                quantity=cell("quantity"),
                unit_price=cell("unit_price"),
                tax=cell("line_tax") or cell("tax"),
                line_total=cell(total_key) if total_key else None,
                page=page,
                confidence=0.8,
            )
            if item.quantity or item.line_total or item.unit_price:
                items.append(item)
        if items:
            break
    return items


def _line_items_from_text(lines: list[str], page_lookup) -> list[LLMLineItem]:
    items: list[LLMLineItem] = []
    in_table = False
    for line in lines:
        if _HEADER_LINE.search(line):
            in_table = True
            continue
        if not in_table:
            continue
        if _STOP_LINES.match(line):
            if items:
                break
            continue
        m = _LINE_RE_5.match(line) or _LINE_RE_4.match(line)
        if not m:
            continue
        gd = m.groupdict()
        desc = gd["desc"].strip(" -|:")
        if not re.search(r"[A-Za-z]", desc):
            continue
        items.append(
            LLMLineItem(
                description=desc,
                quantity=gd["qty"],
                unit_price=gd["price"],
                tax=gd.get("tax"),
                line_total=gd["total"],
                page=page_lookup(line),
                confidence=0.7,
            )
        )
    return items


def heuristic_extract(text: str, tables: list[tuple[int, list[list[Any]]]] | None = None) -> LLMInvoiceResponse:
    lines = _prep(text)
    lowered = text.lower()

    def fv(value: str | None, conf: float, needle: str | None = None) -> FieldValue:
        if value is None:
            return FieldValue()
        return FieldValue(value=value, confidence=conf, page=_page_of(text, needle or value))

    inv_no = _find_invoice_number(lines)
    date_raw = _find_date(lines)
    amounts = _find_amounts(lines)
    currency = _find_currency(text)
    (supplier, s_conf), (customer, c_conf) = _find_parties(lines)

    def amount_field(name: str) -> FieldValue:
        if name not in amounts:
            return FieldValue()
        value, line = amounts[name]
        return FieldValue(value=value, confidence=LABEL_CONF, page=_page_of(text, line.split(" ")[0]))

    items = _line_items_from_tables(tables or []) or _line_items_from_text(lines, lambda ln: _page_of(text, ln[:25]))
    doc_type = "credit_note" if "credit note" in lowered else ("receipt" if "receipt" in lowered and "invoice" not in lowered else "invoice")
    if not any([inv_no, amounts, items]) and "invoice" not in lowered and "receipt" not in lowered:
        doc_type = "other"
    uncertain = []
    if supplier and s_conf < LABEL_CONF:
        uncertain.append("supplier_name")
    if date_raw and re.fullmatch(r"\d{1,2}[/.\-]\d{1,2}[/.\-]\d{2,4}", date_raw):
        a, b = re.split(r"[/.\-]", date_raw)[:2]
        if int(a) <= 12 and int(b) <= 12 and a != b:
            uncertain.append("invoice_date")  # day/month order ambiguous
    # Discount is printed as a positive number on invoices but reduces the total; keep sign as printed.
    resp = LLMInvoiceResponse(
        document_type=doc_type,
        invoice_number=fv(inv_no, LABEL_CONF),
        invoice_date=fv(date_raw, LABEL_CONF if date_raw else 0),
        supplier_name=fv(supplier, s_conf),
        customer_name=fv(customer, c_conf),
        subtotal=amount_field("subtotal"),
        tax=amount_field("tax"),
        discount=amount_field("discount"),
        other_charges=amount_field("other_charges"),
        total=amount_field("total"),
        currency=FieldValue(value=currency, confidence=0.8 if currency else None),
        line_items=items,
        uncertain_fields=uncertain,
        notes="rule-based extraction",
    )
    # Discounts are subtracted in validation; normalize a printed negative discount to its magnitude.
    if resp.discount.value:
        d = to_decimal(resp.discount.value)
        if d is not None and d < 0:
            resp.discount.value = str(abs(d))
    return resp
