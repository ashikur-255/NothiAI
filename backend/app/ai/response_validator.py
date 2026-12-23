"""Parse, validate (Pydantic) and ground model output against the source text.

Grounding is the anti-hallucination step: every extracted value must be traceable to the source
text. Values that cannot be found are kept (never silently changed) but flagged as uncertain and
their confidence is capped, which routes the invoice to manual review.
"""
from __future__ import annotations

import json
import re
from decimal import Decimal

from pydantic import ValidationError

from app.schemas.extraction import (
    AMOUNT_FIELDS,
    INVOICE_FIELDS,
    ExtractedInvoice,
    ExtractedLineItem,
    LLMInvoiceResponse,
)
from app.utils.financial_calc import calculate_grand_total, calculate_line_total, calculate_subtotal
from app.utils.normalization import (
    amounts_equal,
    clean_text,
    normalize_currency,
    normalize_invoice_number,
    normalize_name,
    parse_date,
    to_decimal,
)

UNGROUNDED_CONFIDENCE_CAP = 0.4
# Match individual numeric tokens cleanly WITHOUT merging adjacent table columns across spaces/newlines.
_NUM_IN_TEXT = re.compile(
    r"\(?-?\d{1,3}(?:,\d{3})+(?:\.\d{1,4})?\)?"
    r"|\(?-?\d{1,3}(?:\.\d{3})+(?:,\d{1,4})?\)?"
    r"|\(?-?\d+(?:[.,]\d{1,4})?\)?"
)


class ResponseValidationError(Exception):
    pass


def parse_json_payload(raw: str) -> dict:
    if raw is None:
        raise ResponseValidationError("Empty response")
    text = raw.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        text = fence.group(1).strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise ResponseValidationError("Response does not contain a JSON object")
        try:
            data = json.loads(text[start : end + 1])
        except json.JSONDecodeError as exc:
            raise ResponseValidationError(f"Malformed JSON: {exc.msg} at position {exc.pos}") from exc
    if not isinstance(data, dict):
        raise ResponseValidationError("Top-level JSON value must be an object")
    return data


def validate_response(data: dict) -> LLMInvoiceResponse:
    try:
        return LLMInvoiceResponse.model_validate(data)
    except ValidationError as exc:
        errors = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()[:10])
        raise ResponseValidationError(f"Schema validation failed: {errors}") from exc


def _numbers_in_text(text: str) -> set[Decimal]:
    found: set[Decimal] = set()
    for token in _NUM_IN_TEXT.findall(text):
        d = to_decimal(token)
        if d is not None:
            found.add(abs(d).quantize(Decimal("0.01")))
    # Also handle European single-space thousands grouping like "1 250.00" or "1 250,00" on a single line
    for token in re.findall(r"(?<!\d)\d{1,3}(?: \d{3})+(?:[.,]\d{1,4})?(?!\d)", text):
        d = to_decimal(token)
        if d is not None:
            found.add(abs(d).quantize(Decimal("0.01")))
    return found


def _digits_only(value: Decimal) -> str:
    return re.sub(r"\D", "", format(abs(value).normalize(), "f"))


def _looks_like_ocr_digit_insertion(extracted: Decimal, expected: Decimal) -> bool:
    """Detect common OCR errors like inserting/dropping a digit (e.g. 195.00 -> 1905.00 or 19500)."""
    if expected == 0 or extracted == 0:
        return False
    ratio = max(abs(extracted), abs(expected)) / min(abs(extracted), abs(expected))
    if ratio >= Decimal("5"):
        return True
    d1, d2 = _digits_only(extracted), _digits_only(expected)
    if abs(len(d1) - len(d2)) == 1:
        shorter, longer = (d1, d2) if len(d1) < len(d2) else (d2, d1)
        it = iter(longer)
        if all(ch in it for ch in shorter):
            return True
    return False


def _alnum(text: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", text.upper())


class Grounder:
    def __init__(self, source_text: str):
        self.text = source_text or ""
        self._alnum = _alnum(self.text)
        self._numbers: set[Decimal] | None = None
        self._norm_text = normalize_name(self.text) or ""

    @property
    def numbers(self) -> set[Decimal]:
        if self._numbers is None:
            self._numbers = _numbers_in_text(self.text)
        return self._numbers

    def has_amount(self, value: Decimal) -> bool:
        return abs(value).quantize(Decimal("0.01")) in self.numbers

    def has_identifier(self, value: str) -> bool:
        token = _alnum(value)
        return bool(token) and token in self._alnum

    def has_name(self, value: str) -> bool:
        norm = normalize_name(value)
        if not norm:
            return False
        if norm in self._norm_text:
            return True
        tokens = [t for t in norm.split() if len(t) > 2]
        if not tokens:
            return False
        hits = sum(1 for t in tokens if t in self._norm_text)
        return hits / len(tokens) >= 0.6

    def has_date(self, raw: str | None, parsed) -> bool:
        if raw and _alnum(raw) and _alnum(raw) in self._alnum:
            return True
        if parsed is None:
            return False
        candidates = {
            parsed.strftime(fmt)
            for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%d.%m.%Y", "%d-%m-%Y", "%m-%d-%Y", "%Y/%m/%d", "%d/%m/%y", "%m/%d/%y")
        }
        candidates |= {parsed.strftime("%B %d, %Y"), parsed.strftime("%b %d, %Y"), parsed.strftime("%d %B %Y"), parsed.strftime("%d %b %Y")}
        candidates |= {c.replace(" 0", " ") for c in candidates}
        return any(_alnum(c) in self._alnum for c in candidates)


def normalize_and_ground(
    response: LLMInvoiceResponse,
    source_text: str,
    *,
    provider: str,
    model: str | None,
    prompt_version: str | None,
    page_start: int | None,
    page_end: int | None,
    ground: bool = True,
) -> ExtractedInvoice:
    g = Grounder(source_text)
    result = ExtractedInvoice(
        document_type=response.document_type,
        provider=provider,
        model=model,
        prompt_version=prompt_version,
        source_page_start=page_start,
        source_page_end=page_end,
        is_credit_note=response.document_type == "credit_note",
    )
    uncertain = {f for f in response.uncertain_fields if f in INVOICE_FIELDS or f == "line_items"}

    for name in INVOICE_FIELDS:
        fv = getattr(response, name)
        raw = fv.value
        result.raw_values[name] = raw
        result.field_sources[name] = fv.page
        conf = fv.confidence if fv.confidence is not None else (0.7 if raw is not None else None)
        value = None
        grounded = True
        if raw is not None:
            if name in AMOUNT_FIELDS:
                value = to_decimal(raw)
                if value is None:
                    result.warnings.append(f"{name}: invalid numeric value '{raw}'")
                    uncertain.add(name)
                elif ground:
                    grounded = g.has_amount(value)
            elif name == "invoice_date":
                value = parse_date(raw)
                if value is None:
                    result.warnings.append(f"invoice_date: unparseable date '{raw}'")
                    uncertain.add(name)
                elif ground:
                    grounded = g.has_date(raw, value)
            elif name == "currency":
                value = normalize_currency(raw)
                if value is None:
                    result.warnings.append(f"currency: unrecognized currency '{raw}'")
                    uncertain.add(name)
            elif name == "invoice_number":
                value = clean_text(raw)
                if ground and value:
                    grounded = g.has_identifier(value)
            else:
                value = clean_text(raw)
                if ground and value:
                    grounded = g.has_name(value)
        if value is not None and not grounded:
            uncertain.add(name)
            conf = min(conf or UNGROUNDED_CONFIDENCE_CAP, UNGROUNDED_CONFIDENCE_CAP)
            result.warnings.append(f"{name}: value '{raw}' was not found in the source text (possible hallucination)")
        setattr(result, name, value)
        result.field_confidence[name] = round(conf, 3) if (conf is not None and value is not None) else None

    for idx, li in enumerate(response.line_items, start=1):
        item = ExtractedLineItem(
            line_number=idx,
            description=clean_text(li.description),
            quantity=to_decimal(li.quantity),
            unit_price=to_decimal(li.unit_price),
            tax=to_decimal(li.tax),
            line_total=to_decimal(li.line_total),
            confidence=li.confidence if li.confidence is not None else 0.7,
            source_page=li.page,
        )
        for fname in ("quantity", "unit_price", "tax", "line_total"):
            raw = getattr(li, fname)
            if raw is not None and getattr(item, fname) is None:
                result.warnings.append(f"line {idx} {fname}: invalid numeric value '{raw}'")
                uncertain.add("line_items")
        if ground:
            desc_ok = g.has_name(item.description) if item.description else False
            price_ok = g.has_amount(item.unit_price) if item.unit_price is not None else False
            total_ok = g.has_amount(item.line_total) if item.line_total is not None else False
            # Reject completely ungrounded phantom LLM line items (neither description nor amounts in source text)
            if provider not in ("heuristic", "tabular") and not desc_ok and not price_ok and not total_ok:
                result.warnings.append(
                    f"line {idx}: dropped ungrounded line item '{item.description or ''}' (not found in source text)"
                )
                uncertain.add("line_items")
                continue
            if item.description and not desc_ok:
                item.confidence = min(item.confidence or 0.4, UNGROUNDED_CONFIDENCE_CAP)
                uncertain.add("line_items")
                result.warnings.append(f"line {idx}: description '{item.description}' not found in source text")
            if item.line_total is not None and not total_ok:
                item.confidence = min(item.confidence or 0.4, UNGROUNDED_CONFIDENCE_CAP)
                uncertain.add("line_items")
                result.warnings.append(f"line {idx}: line_total {item.line_total} not found in source text")
            # Cross-check line item arithmetic without silently overwriting
            expected_lt = calculate_line_total(item.quantity, item.unit_price, result.currency)
            if expected_lt is not None and item.line_total is not None:
                if not amounts_equal(expected_lt, item.line_total, abs_tol=Decimal("0.02")):
                    uncertain.add("line_items")
                    result.warnings.append(
                        f"line {idx}: suspicious line total ({item.line_total}) vs qty × unit_price ({expected_lt})"
                    )
        if any(getattr(item, f) is not None for f in ("description", "quantity", "unit_price", "line_total")):
            result.line_items.append(item)
    for i, item in enumerate(result.line_items, start=1):
        item.line_number = i

    # Cross-check extracted header amounts against line items to flag suspicious OCR misreads (never silently overwrite!)
    calc_sub = calculate_subtotal(result.line_items, result.currency)
    if result.subtotal is not None and calc_sub is not None:
        if not amounts_equal(result.subtotal, calc_sub, abs_tol=Decimal("0.02")):
            uncertain.add("subtotal")
            if _looks_like_ocr_digit_insertion(result.subtotal, calc_sub):
                result.warnings.append(
                    f"subtotal: suspicious OCR amount ({result.subtotal}) diverges sharply from line-item sum ({calc_sub}); flagged for review"
                )
            else:
                result.warnings.append(
                    f"subtotal: extracted value ({result.subtotal}) does not match line-item sum ({calc_sub})"
                )
    base_sub = result.subtotal if result.subtotal is not None else calc_sub
    calc_tot = calculate_grand_total(base_sub, result.tax, result.other_charges, result.discount, result.currency)
    if result.total is not None and calc_tot is not None:
        if not amounts_equal(result.total, calc_tot, abs_tol=Decimal("0.02")):
            uncertain.add("total")
            if _looks_like_ocr_digit_insertion(result.total, calc_tot):
                result.warnings.append(
                    f"total: suspicious OCR amount ({result.total}) diverges sharply from calculated total ({calc_tot}); flagged for review"
                )

    if result.invoice_number:
        result.raw_values["invoice_number_normalized"] = normalize_invoice_number(result.invoice_number)
    result.uncertain_fields = sorted(uncertain)
    return result
