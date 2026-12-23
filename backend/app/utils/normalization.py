"""Deterministic normalization helpers used by processors, extraction, validation and verification."""
from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from dateutil import parser as date_parser

CURRENCY_SYMBOLS: dict[str, str] = {
    "$": "USD",
    "US$": "USD",
    "€": "EUR",
    "£": "GBP",
    "¥": "JPY",
    "₹": "INR",
    "৳": "BDT",
    "₩": "KRW",
    "₽": "RUB",
    "₺": "TRY",
    "₫": "VND",
    "₱": "PHP",
    "C$": "CAD",
    "A$": "AUD",
    "R$": "BRL",
    "CHF": "CHF",
    "Tk": "BDT",
}

ISO_CURRENCIES = {
    "USD", "EUR", "GBP", "JPY", "INR", "BDT", "CAD", "AUD", "CHF", "CNY", "SEK", "NOK", "DKK", "NZD",
    "SGD", "HKD", "KRW", "RUB", "TRY", "BRL", "MXN", "ZAR", "AED", "SAR", "PKR", "LKR", "MYR", "THB",
    "IDR", "PHP", "VND", "PLN", "CZK", "HUF", "ILS", "EGP", "NGN", "KES", "QAR", "KWD", "BHD", "OMR",
}

# Minor-unit precision per currency (ISO 4217); default 2.
CURRENCY_DECIMALS: dict[str, int] = {"JPY": 0, "KRW": 0, "VND": 0, "IDR": 0, "KWD": 3, "BHD": 3, "OMR": 3}

_COMPANY_SUFFIXES = {
    "inc", "incorporated", "ltd", "limited", "llc", "plc", "corp", "corporation", "co", "company", "gmbh",
    "sa", "ag", "bv", "pvt", "private", "lp", "llp", "pte", "pty", "sarl", "srl", "oy", "ab", "the",
}

_NUMBER_CLEAN = re.compile(r"[^\d,.\-()]")


def to_decimal(value: Any) -> Decimal | None:
    """Parse a monetary/numeric value robustly. Returns None when it cannot be parsed.

    Handles: 1,234.56 | 1.234,56 | (123.45) | -123 | $1,234 | 1 234,50 | '12.5%' (-> 12.5) | 123-.
    """
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, Decimal):
        return value if value.is_finite() else None
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):  # NaN / inf
            return None
        return Decimal(str(value))
    text = str(value).strip()
    if not text or text.lower() in {"nan", "none", "null", "n/a", "na", "-", "--", ""}:
        return None
    negative = False
    if text.startswith("(") and text.endswith(")"):
        negative = True
        text = text[1:-1]
    text = text.replace("\u2212", "-").replace(" ", "").replace("\u00a0", "").replace("'", "")
    if text.endswith("-") and not text.startswith("-"):
        negative = True
        text = text[:-1]
    if text.upper().endswith("CR"):
        negative = True
        text = text[:-2]
    cleaned = _NUMBER_CLEAN.sub("", text)
    if cleaned.startswith("(") and cleaned.endswith(")"):
        negative = True
    cleaned = cleaned.replace("(", "").replace(")", "")
    if cleaned.startswith("-"):
        negative = not negative if negative else True
        cleaned = cleaned[1:]
    cleaned = cleaned.replace("-", "")
    if not cleaned or not any(ch.isdigit() for ch in cleaned):
        return None
    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")  # European 1.234,56
        else:
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        parts = cleaned.split(",")
        if len(parts) == 2 and len(parts[1]) in (1, 2):
            cleaned = cleaned.replace(",", ".")  # decimal comma 12,50
        else:
            cleaned = cleaned.replace(",", "")
    elif cleaned.count(".") > 1:
        parts = cleaned.split(".")
        cleaned = "".join(parts[:-1]) + "." + parts[-1] if len(parts[-1]) in (1, 2) else "".join(parts)
    try:
        result = Decimal(cleaned)
    except InvalidOperation:
        return None
    if not result.is_finite():
        return None
    return -result if negative else result


def quantize_money(value: Decimal | None, currency: str | None = None) -> Decimal | None:
    if value is None:
        return None
    places = CURRENCY_DECIMALS.get((currency or "").upper(), 2)
    exp = Decimal(1).scaleb(-places)
    return value.quantize(exp, rounding=ROUND_HALF_UP)


def decimal_to_str(value: Decimal | None) -> str | None:
    if value is None:
        return None
    normalized = value.normalize()
    text = format(normalized, "f")
    return text


def parse_date(value: Any, *, dayfirst: bool | None = None) -> date | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not text or text.lower() in {"nan", "nat", "none", "null"}:
        return None
    # ISO first (unambiguous)
    m = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})", text)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    try:
        df = dayfirst
        if df is None:
            # Heuristic: if the first numeric component > 12 it must be the day.
            m2 = re.match(r"^(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2,4})$", text)
            df = bool(m2 and int(m2.group(1)) > 12)
        parsed = date_parser.parse(text, dayfirst=df, fuzzy=True, default=datetime(1900, 1, 1))
    except (ValueError, OverflowError, TypeError):
        return None
    if parsed.year < 1950 or parsed.year > 2100:
        return None
    return parsed.date()


def normalize_invoice_number(value: Any) -> str | None:
    if value is None:
        return None
    text = unicodedata.normalize("NFKC", str(value)).upper().strip()
    text = re.sub(r"^(INVOICE|INV|NO|NUMBER|#)[\s.:#\-]*", "", text)
    text = re.sub(r"[^A-Z0-9]", "", text)
    # Leading zeros on purely numeric parts are not significant for matching.
    if text.isdigit():
        text = text.lstrip("0") or "0"
    return text or None


def normalize_name(value: Any) -> str | None:
    if value is None:
        return None
    text = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode("ascii").lower()
    text = text.replace("&", " and ")
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    tokens = [t for t in text.split() if t not in _COMPANY_SUFFIXES]
    result = " ".join(tokens).strip()
    return result or None


def normalize_currency(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    upper = text.upper()
    if upper in ISO_CURRENCIES:
        return upper
    for symbol, code in sorted(CURRENCY_SYMBOLS.items(), key=lambda kv: -len(kv[0])):
        if text == symbol or upper == symbol.upper():
            return code
    m = re.search(r"\b([A-Z]{3})\b", upper)
    if m and m.group(1) in ISO_CURRENCIES:
        return m.group(1)
    for symbol, code in sorted(CURRENCY_SYMBOLS.items(), key=lambda kv: -len(kv[0])):
        if len(symbol) == 1 and symbol in text:
            return code
    return None


def detect_currencies_in_text(text: str) -> set[str]:
    found: set[str] = set()
    for code in re.findall(r"\b([A-Z]{3})\b", text):
        if code in ISO_CURRENCIES:
            found.add(code)
    for symbol, code in CURRENCY_SYMBOLS.items():
        if len(symbol) == 1 and symbol in text:
            found.add(code)
    return found


def amounts_equal(a: Decimal | None, b: Decimal | None, *, abs_tol: Decimal, pct_tol: Decimal = Decimal("0")) -> bool:
    if a is None or b is None:
        return False
    diff = abs(a - b)
    allowed = max(abs_tol, max(abs(a), abs(b)) * pct_tol)
    return diff <= allowed


def clean_text(value: Any) -> str | None:
    if value is None:
        return None
    text = re.sub(r"\s+", " ", str(value)).strip()
    return text or None
