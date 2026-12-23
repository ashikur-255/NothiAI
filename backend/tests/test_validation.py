"""Tests for the deterministic financial validation engine."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.engines.validation_engine import (
    DuplicateRef,
    FinancialValidationEngine,
    InvoiceData,
    LineData,
    summarize,
)


def _valid_invoice() -> InvoiceData:
    return InvoiceData(
        invoice_number="INV-100",
        invoice_date=date(2026, 3, 15),
        supplier_name="Acme Corp",
        customer_name="Horizon LLC",
        subtotal=Decimal("200.00"),
        tax=Decimal("20.00"),
        total=Decimal("220.00"),
        currency="USD",
        line_items=[
            LineData(line_number=1, description="Widget A", quantity=Decimal("4"), unit_price=Decimal("25.00"), line_total=Decimal("100.00")),
            LineData(line_number=2, description="Widget B", quantity=Decimal("2"), unit_price=Decimal("50.00"), line_total=Decimal("100.00")),
        ],
    )


def test_valid_invoice_has_no_issues():
    issues = FinancialValidationEngine().validate(_valid_invoice())
    assert issues == []
    assert summarize(issues) == "valid"


def test_missing_fields_detected():
    issues = FinancialValidationEngine().validate(InvoiceData())
    codes = {i.rule_code for i in issues}
    assert {"MISSING_INVOICE_NUMBER", "MISSING_INVOICE_DATE", "MISSING_SUPPLIER", "MISSING_TOTAL"} <= codes
    assert summarize(issues) == "errors"


def test_line_item_subtotal_and_total_mismatches():
    inv = _valid_invoice()
    inv.line_items[0].line_total = Decimal("110.00")  # should be 100
    inv.total = Decimal("250.00")  # should be 220
    issues = FinancialValidationEngine().validate(inv)
    codes = {i.rule_code for i in issues}
    assert "LINE_ITEM_CALCULATION" in codes
    assert "SUBTOTAL_MISMATCH" in codes
    assert "TOTAL_MISMATCH" in codes
    # Source values are NEVER modified
    assert inv.total == Decimal("250.00")


def test_discount_and_other_charges_formula():
    inv = _valid_invoice()
    inv.discount = Decimal("15.00")
    inv.other_charges = Decimal("5.00")
    inv.total = Decimal("210.00")  # 200 + 20 + 5 - 15
    assert FinancialValidationEngine().validate(inv) == []


def test_negative_amounts_flagged_unless_credit_note():
    inv = _valid_invoice()
    inv.total = Decimal("-220.00")
    inv.subtotal = Decimal("-200.00")
    inv.tax = Decimal("-20.00")
    inv.line_items = []
    issues = FinancialValidationEngine().validate(inv)
    assert any(i.rule_code == "NEGATIVE_AMOUNT" for i in issues)

    inv.is_credit_note = True
    cn_issues = FinancialValidationEngine().validate(inv)
    assert not any(i.rule_code == "NEGATIVE_AMOUNT" for i in cn_issues)


def test_currency_inconsistency_and_duplicate_detection():
    inv = _valid_invoice()
    inv.currencies_in_text = {"USD", "EUR"}
    issues = FinancialValidationEngine().validate(
        inv, duplicates=[DuplicateRef(invoice_id=1, document_id=1, document_name="old.pdf")]
    )
    codes = {i.rule_code for i in issues}
    assert "CURRENCY_INCONSISTENT" in codes
    assert "DUPLICATE_INVOICE" in codes
