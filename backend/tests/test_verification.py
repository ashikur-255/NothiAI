"""Tests for cross-document verification (PDF-to-PDF and PDF-to-Excel)."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.engines.verification_engine import LineView, RecordView, VerificationEngine


def _rec(inv_no="INV-100", total="660.00", tax="60.00", sub="600.00", supplier="Acme Industrial Supplies Ltd.", dt=date(2026, 3, 15), rec_id=1):
    return RecordView(
        id=rec_id,
        invoice_number=inv_no,
        invoice_date=dt,
        supplier_name=supplier,
        customer_name="Horizon Manufacturing Corp.",
        subtotal=Decimal(sub),
        tax=Decimal(tax),
        total=Decimal(total),
        currency="USD",
        line_items=[LineView(description="Precision Bearings", quantity=Decimal("10"), unit_price=Decimal("25"), line_total=Decimal("250"))],
    )


def test_pdf_to_pdf_exact_match():
    outcome = VerificationEngine().verify([_rec(rec_id=1)], [_rec(supplier="Acme Industrial Supplies Limited", rec_id=2)])
    assert outcome.status == "match"
    assert outcome.match_score == 100.0


def test_pdf_to_pdf_detects_amount_mismatch():
    outcome = VerificationEngine().verify([_rec(total="660.00")], [_rec(total="690.00", rec_id=2)])
    assert outcome.status == "mismatch"
    total_rows = [c for c in outcome.comparisons if c.field_name == "total"]
    assert total_rows and total_rows[0].status == "mismatch"
    assert total_rows[0].difference == "30"


def test_pdf_to_excel_matching_and_missing_records():
    pdf_records = [_rec(inv_no="INV-100", rec_id=1), _rec(inv_no="INV-999", total="120.00", sub="100.00", tax="20.00", rec_id=2)]
    excel_records = [
        _rec(inv_no="INV-100", rec_id=10),
        _rec(inv_no="INV-200", total="500.00", sub="450.00", tax="50.00", rec_id=11),
    ]
    # Ledgers often omit line items
    for r in excel_records:
        r.line_items = []
    outcome = VerificationEngine().verify(pdf_records, excel_records)
    assert outcome.status == "missing"
    assert outcome.summary["missing_in_target"] == 1
    assert outcome.summary["target_only"] == 1


def test_ai_assisted_matching_invoked_only_on_ambiguous_candidates():
    called = {"count": 0}

    def fake_resolver(src, cands):
        called["count"] += 1
        return 1, 0.88, "Matched on supplier variant"

    src = RecordView(id=1, invoice_number=None, invoice_date=date(2026, 3, 15), supplier_name="Acme", total=Decimal("500.00"), currency="USD")
    c1 = RecordView(id=2, invoice_number="A-1", invoice_date=date(2026, 3, 15), supplier_name="Acme North", total=Decimal("500.00"), currency="USD")
    c2 = RecordView(id=3, invoice_number="A-2", invoice_date=date(2026, 3, 15), supplier_name="Acme South", total=Decimal("500.00"), currency="USD")
    outcome = VerificationEngine(ai_resolver=fake_resolver).verify([src], [c1, c2])
    assert called["count"] == 1
    assert outcome.status in ("requires_manual_review", "missing")
