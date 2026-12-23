"""Financial validation engine (pure, deterministic — no database or AI involved).

All arithmetic uses Decimal. Extracted source values are NEVER modified: the engine only reports
issues (expected vs actual) which are persisted as validation error records.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from app.core.config import settings
from app.utils.normalization import CURRENCY_DECIMALS, ISO_CURRENCIES, amounts_equal, decimal_to_str


@dataclass
class LineData:
    line_number: int
    description: str | None = None
    quantity: Decimal | None = None
    unit_price: Decimal | None = None
    tax: Decimal | None = None
    line_total: Decimal | None = None


@dataclass
class InvoiceData:
    invoice_number: str | None = None
    invoice_date: date | None = None
    supplier_name: str | None = None
    customer_name: str | None = None
    subtotal: Decimal | None = None
    tax: Decimal | None = None
    discount: Decimal | None = None
    other_charges: Decimal | None = None
    total: Decimal | None = None
    currency: str | None = None
    is_credit_note: bool = False
    line_items: list[LineData] = field(default_factory=list)
    field_confidence: dict[str, float | None] = field(default_factory=dict)
    uncertain_fields: list[str] = field(default_factory=list)
    extraction_warnings: list[str] = field(default_factory=list)
    currencies_in_text: set[str] = field(default_factory=set)


@dataclass
class Issue:
    rule_code: str
    category: str
    severity: str
    message: str
    field_name: str | None = None
    expected_value: str | None = None
    actual_value: str | None = None
    difference: str | None = None


@dataclass
class DuplicateRef:
    invoice_id: int
    document_id: int
    document_name: str | None = None
    file_type: str | None = None
    source_type: str = "document"
    match_kind: str = "duplicate_source_document"  # same_document | duplicate_source_document | cross_verification_pair
    total: Decimal | None = None
    currency: str | None = None
    created_at: object | None = None


@dataclass
class ValidationRules:
    """Configurable rules. `required_fields` maps field -> severity when missing."""

    required_fields: dict[str, str] = field(
        default_factory=lambda: {
            "invoice_number": "error",
            "invoice_date": "error",
            "supplier_name": "error",
            "customer_name": "warning",
            "subtotal": "warning",
            "tax": "warning",
            "total": "error",
            "currency": "warning",
        }
    )
    abs_tolerance: Decimal = field(default_factory=lambda: Decimal(str(settings.AMOUNT_TOLERANCE_ABS)))
    pct_tolerance: Decimal = field(default_factory=lambda: Decimal(str(settings.AMOUNT_TOLERANCE_PCT)))
    max_tax_rate: Decimal = field(default_factory=lambda: Decimal(str(settings.MAX_TAX_RATE)))
    low_confidence_threshold: float = field(default_factory=lambda: settings.LOW_CONFIDENCE_THRESHOLD)
    # Expected Total = Subtotal + Tax + Other Charges - Discount
    total_formula: str = "subtotal + tax + other_charges - discount"

    def tolerance_for(self, currency: str | None) -> Decimal:
        places = CURRENCY_DECIMALS.get((currency or "").upper(), 2)
        return max(self.abs_tolerance, Decimal(1).scaleb(-places))


FIELD_LABELS = {
    "invoice_number": "invoice number",
    "invoice_date": "invoice date",
    "supplier_name": "supplier",
    "customer_name": "customer",
    "subtotal": "subtotal",
    "tax": "tax",
    "total": "total",
    "currency": "currency",
}


def _s(v: Decimal | None) -> str | None:
    return decimal_to_str(v) if v is not None else None


class FinancialValidationEngine:
    def __init__(self, rules: ValidationRules | None = None):
        self.rules = rules or ValidationRules()

    def validate(self, inv: InvoiceData, duplicates: list[DuplicateRef] | None = None, today: date | None = None) -> list[Issue]:
        issues: list[Issue] = []
        issues += self._missing_fields(inv)
        issues += self._numeric_and_dates(inv, today or date.today())
        issues += self._negative_amounts(inv)
        issues += self._line_items(inv)
        issues += self._subtotal(inv)
        issues += self._tax(inv)
        issues += self._total(inv)
        issues += self._currency(inv)
        issues += self._duplicates(inv, duplicates or [])
        issues += self._confidence(inv)
        return issues

    # --- rules -----------------------------------------------------------------------------
    def _missing_fields(self, inv: InvoiceData) -> list[Issue]:
        out = []
        for name, severity in self.rules.required_fields.items():
            if getattr(inv, name) in (None, ""):
                out.append(
                    Issue(
                        rule_code=f"MISSING_{name.upper().replace('_NAME', '')}",
                        category="missing_field",
                        severity=severity,
                        field_name=name,
                        message=f"Missing {FIELD_LABELS.get(name, name)}",
                    )
                )
        return out

    def _numeric_and_dates(self, inv: InvoiceData, today: date) -> list[Issue]:
        out = []
        for w in inv.extraction_warnings:
            if "invalid numeric value" in w:
                fname = w.split(":")[0].strip()
                out.append(Issue("INVALID_NUMERIC", "format", "error", f"Invalid numeric value — {w}", field_name=fname.split(" ")[-1] if fname.startswith("line") else fname))
            elif "unparseable date" in w:
                out.append(Issue("INVALID_DATE", "format", "error", w, field_name="invoice_date"))
        if inv.invoice_date:
            if inv.invoice_date > today + timedelta(days=30):
                out.append(Issue("FUTURE_DATE", "format", "warning", "Invoice date is in the future", field_name="invoice_date", actual_value=inv.invoice_date.isoformat()))
            elif inv.invoice_date < date(1990, 1, 1):
                out.append(Issue("IMPLAUSIBLE_DATE", "format", "warning", "Invoice date is implausibly old", field_name="invoice_date", actual_value=inv.invoice_date.isoformat()))
        return out

    def _negative_amounts(self, inv: InvoiceData) -> list[Issue]:
        if inv.is_credit_note:
            return []
        out = []
        for name in ("subtotal", "tax", "total", "other_charges", "discount"):
            v = getattr(inv, name)
            if v is not None and v < 0:
                out.append(Issue("NEGATIVE_AMOUNT", "calculation", "error", f"Negative {name} on a non-credit-note invoice", field_name=name, actual_value=_s(v)))
        for li in inv.line_items:
            for name in ("quantity", "unit_price"):
                v = getattr(li, name)
                if v is not None and v < 0:
                    out.append(Issue("NEGATIVE_AMOUNT", "calculation", "warning", f"Line {li.line_number}: negative {name}", field_name=f"line_{li.line_number}.{name}", actual_value=_s(v)))
        return out

    def _line_items(self, inv: InvoiceData) -> list[Issue]:
        out = []
        tol = self.rules.tolerance_for(inv.currency)
        for li in inv.line_items:
            if li.quantity is None or li.unit_price is None or li.line_total is None:
                continue
            expected = li.quantity * li.unit_price
            ok = amounts_equal(expected, li.line_total, abs_tol=tol, pct_tol=self.rules.pct_tolerance)
            if not ok and li.tax is not None:
                ok = amounts_equal(expected + li.tax, li.line_total, abs_tol=tol, pct_tol=self.rules.pct_tolerance)
            if not ok:
                out.append(
                    Issue(
                        "LINE_ITEM_CALCULATION",
                        "calculation",
                        "error",
                        f"Line {li.line_number}: quantity × unit price ({_s(li.quantity)} × {_s(li.unit_price)}) does not equal line total",
                        field_name=f"line_{li.line_number}.line_total",
                        expected_value=_s(expected.quantize(Decimal('0.0001'))),
                        actual_value=_s(li.line_total),
                        difference=_s((li.line_total - expected).quantize(Decimal("0.0001"))),
                    )
                )
        return out

    def _line_sum(self, inv: InvoiceData) -> tuple[Decimal | None, Decimal | None]:
        """Return (sum of line totals, sum of line totals net of line tax) when computable."""
        if not inv.line_items or any(li.line_total is None for li in inv.line_items):
            return None, None
        gross = sum((li.line_total for li in inv.line_items), Decimal(0))
        net = None
        if all(li.tax is not None for li in inv.line_items):
            net = gross - sum((li.tax for li in inv.line_items), Decimal(0))
        return gross, net

    def _subtotal(self, inv: InvoiceData) -> list[Issue]:
        if inv.subtotal is None:
            return []
        gross, net = self._line_sum(inv)
        if gross is None:
            return []
        tol = self.rules.tolerance_for(inv.currency)
        if amounts_equal(gross, inv.subtotal, abs_tol=tol, pct_tol=self.rules.pct_tolerance):
            return []
        if net is not None and amounts_equal(net, inv.subtotal, abs_tol=tol, pct_tol=self.rules.pct_tolerance):
            return []
        return [
            Issue(
                "SUBTOTAL_MISMATCH",
                "calculation",
                "error",
                "Sum of line item totals does not equal the subtotal",
                field_name="subtotal",
                expected_value=_s(gross),
                actual_value=_s(inv.subtotal),
                difference=_s(inv.subtotal - gross),
            )
        ]

    def _tax(self, inv: InvoiceData) -> list[Issue]:
        out = []
        tol = self.rules.tolerance_for(inv.currency)
        if inv.tax is not None and inv.line_items and all(li.tax is not None for li in inv.line_items):
            line_tax = sum((li.tax for li in inv.line_items), Decimal(0))
            if line_tax != 0 and not amounts_equal(line_tax, inv.tax, abs_tol=tol, pct_tol=self.rules.pct_tolerance):
                out.append(
                    Issue("TAX_MISMATCH", "calculation", "error", "Sum of line item taxes does not equal the invoice tax",
                          field_name="tax", expected_value=_s(line_tax), actual_value=_s(inv.tax), difference=_s(inv.tax - line_tax))
                )
        if inv.tax is not None and inv.subtotal and inv.subtotal > 0 and inv.tax >= 0:
            rate = inv.tax / inv.subtotal
            if rate > self.rules.max_tax_rate:
                out.append(
                    Issue("TAX_RATE_IMPLAUSIBLE", "calculation", "warning",
                          f"Tax is {rate * 100:.1f}% of subtotal (exceeds {self.rules.max_tax_rate * 100:.0f}% limit)",
                          field_name="tax", actual_value=_s(inv.tax))
                )
        return out

    def _total(self, inv: InvoiceData) -> list[Issue]:
        if inv.total is None:
            return []
        base = inv.subtotal
        base_source = "subtotal"
        if base is None:
            gross, _ = self._line_sum(inv)
            base, base_source = gross, "sum of line items"
        if base is None:
            return []
        tax = inv.tax if inv.tax is not None else Decimal(0)
        expected = base + tax + (inv.other_charges or Decimal(0)) - abs(inv.discount or Decimal(0))
        tol = self.rules.tolerance_for(inv.currency)
        if amounts_equal(expected, inv.total, abs_tol=tol, pct_tol=self.rules.pct_tolerance):
            return []
        severity = "error" if inv.tax is not None else "warning"
        note = "" if inv.tax is not None else " (tax missing; assumed 0)"
        return [
            Issue(
                "TOTAL_MISMATCH",
                "calculation",
                severity,
                f"Total does not equal {base_source} + tax + other charges − discount{note}",
                field_name="total",
                expected_value=_s(expected),
                actual_value=_s(inv.total),
                difference=_s(inv.total - expected),
            )
        ]

    def _currency(self, inv: InvoiceData) -> list[Issue]:
        out = []
        if inv.currency and inv.currency.upper() not in ISO_CURRENCIES:
            out.append(Issue("CURRENCY_INVALID", "currency", "error", f"Unknown currency code '{inv.currency}'", field_name="currency", actual_value=inv.currency))
        others = {c for c in inv.currencies_in_text if c != (inv.currency or "").upper()}
        if inv.currency and others:
            out.append(
                Issue("CURRENCY_INCONSISTENT", "currency", "warning",
                      f"Document mentions other currencies ({', '.join(sorted(others))}) besides {inv.currency}",
                      field_name="currency", expected_value=inv.currency, actual_value=", ".join(sorted(others)))
            )
        elif not inv.currency and len(inv.currencies_in_text) > 1:
            out.append(Issue("CURRENCY_INCONSISTENT", "currency", "warning",
                             f"Multiple currencies detected ({', '.join(sorted(inv.currencies_in_text))}) and none extracted", field_name="currency"))
        return out

    def _duplicates(self, inv: InvoiceData, duplicates: list[DuplicateRef]) -> list[Issue]:
        # Only raise duplicate warnings for actual duplicates (not legitimate cross-verification ledger pairs)
        actual = [d for d in duplicates if d.match_kind != "cross_verification_pair"]
        if not actual:
            return []
        same_doc = [d for d in actual if d.match_kind == "same_document"]
        other_docs = [d for d in actual if d.match_kind != "same_document"]
        parts = []
        if same_doc:
            refs = ", ".join(f"#{d.invoice_id}" for d in same_doc[:5])
            parts.append(f"repeated record in same document ({refs})")
        if other_docs:
            refs = ", ".join(
                f"#{d.invoice_id}" + (f" ({d.document_name})" if d.document_name else "") for d in other_docs[:5]
            )
            parts.append(f"duplicate source document: {refs}")
        return [
            Issue(
                "DUPLICATE_INVOICE",
                "duplicate",
                "warning",
                f"Invoice {inv.invoice_number} from this supplier matches existing record — {'; '.join(parts)}",
                field_name="invoice_number",
                actual_value=inv.invoice_number,
            )
        ]

    def _confidence(self, inv: InvoiceData) -> list[Issue]:
        low = sorted(
            {k for k, v in inv.field_confidence.items() if v is not None and v < self.rules.low_confidence_threshold}
            | set(inv.uncertain_fields)
        )
        if not low:
            return []
        return [
            Issue("LOW_CONFIDENCE", "confidence", "warning",
                  f"Uncertain or low-confidence fields require manual review: {', '.join(low)}",
                  field_name=",".join(low)[:64])
        ]


def summarize(issues: list[Issue]) -> str:
    if any(i.severity == "error" for i in issues):
        return "errors"
    if any(i.severity == "warning" for i in issues):
        return "warnings"
    return "valid"
