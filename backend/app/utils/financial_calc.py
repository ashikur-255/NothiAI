"""Deterministic Decimal financial calculation engine shared by extraction, review/edit, and validation.

All arithmetic uses Python `Decimal` with currency-aware `ROUND_HALF_UP` quantization
to guarantee zero floating-point drift and exact consistency with the frontend calculator.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Iterable, Protocol

from app.utils.normalization import CURRENCY_DECIMALS, amounts_equal, quantize_money


class LineItemLike(Protocol):
    quantity: Decimal | None
    unit_price: Decimal | None
    tax: Decimal | None
    line_total: Decimal | None


@dataclass(frozen=True)
class InvoiceCalculationSummary:
    calculated_subtotal: Decimal | None
    calculated_total: Decimal | None
    subtotal_manual_override: bool
    subtotal_discrepancy: Decimal | None


def currency_places(currency: str | None) -> int:
    return CURRENCY_DECIMALS.get((currency or "").upper(), 2)


def calculate_line_total(
    quantity: Decimal | None,
    unit_price: Decimal | None,
    currency: str | None = None,
) -> Decimal | None:
    """Compute quantity × unit_price rounded to currency precision (ROUND_HALF_UP)."""
    if quantity is None or unit_price is None:
        return None
    return quantize_money(quantity * unit_price, currency)


def calculate_subtotal(
    line_items: Iterable[LineItemLike],
    currency: str | None = None,
) -> Decimal | None:
    """Sum all valid line item totals (falling back to qty × unit_price if line_total is unset)."""
    totals: list[Decimal] = []
    for li in line_items:
        lt = li.line_total
        if lt is None and li.quantity is not None and li.unit_price is not None:
            lt = calculate_line_total(li.quantity, li.unit_price, currency)
        if lt is not None:
            totals.append(lt)
    if not totals:
        return None
    return quantize_money(sum(totals, Decimal(0)), currency)


def calculate_grand_total(
    subtotal: Decimal | None,
    tax: Decimal | None = None,
    other_charges: Decimal | None = None,
    discount: Decimal | None = None,
    currency: str | None = None,
) -> Decimal | None:
    """Compute subtotal + tax + other_charges - abs(discount) rounded to currency precision."""
    if subtotal is None:
        return None
    total = (
        subtotal
        + (tax or Decimal(0))
        + (other_charges or Decimal(0))
        - abs(discount or Decimal(0))
    )
    return quantize_money(total, currency)


def evaluate_invoice_calculations(
    *,
    subtotal: Decimal | None,
    tax: Decimal | None,
    other_charges: Decimal | None,
    discount: Decimal | None,
    line_items: Iterable[LineItemLike],
    currency: str | None = None,
) -> InvoiceCalculationSummary:
    """Evaluate calculated subtotal, calculated grand total, and manual subtotal override status."""
    calc_sub = calculate_subtotal(line_items, currency)
    base_sub = subtotal if subtotal is not None else calc_sub
    calc_total = calculate_grand_total(base_sub, tax, other_charges, discount, currency)

    is_override = False
    discrepancy: Decimal | None = None
    if subtotal is not None and calc_sub is not None:
        tol = Decimal(1).scaleb(-currency_places(currency))
        if not amounts_equal(subtotal, calc_sub, abs_tol=tol):
            is_override = True
            discrepancy = quantize_money(subtotal - calc_sub, currency)

    return InvoiceCalculationSummary(
        calculated_subtotal=calc_sub,
        calculated_total=calc_total,
        subtotal_manual_override=is_override,
        subtotal_discrepancy=discrepancy,
    )
