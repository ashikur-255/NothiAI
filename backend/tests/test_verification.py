"""Comprehensive Cross-Document Verification Tests (all 15 required audit scenarios).

Covers:
  1. CSV-to-Excel matching records (including NT-2026-1001, NST-2026-204, RBC-7781)
  2. PDF-to-Excel matching records (digital PDF & scanned PDF vs Excel)
  3. PDF-to-PDF comparison (full header + discount + other_charges + line items)
  4. Excel-to-Excel comparison
  5. CSV-to-CSV comparison
  6. Missing source record (present only in target)
  7. Missing target record (present only in source)
  8. Matching invoice with different totals
  9. Duplicate invoice identifiers (multi-occurrence pairing & surplus duplicate reporting)
 10. Currency mismatch (never matches amounts across different currencies without conversion policy)
 11. Decimal rounding & monetary tolerance
 12. Summary count consistency (badges == canonical scope=='record' rows in detail table)
 13. Match score calculation (field_match_score & record_match_score + error on empty)
 14. Verification history persistence (immutable historical reports)
 15. Unsupported comparison mode & mismatched mode rejection (HTTP 422, no silent fallback)
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import AppError
from app.engines.verification_engine import (
    LineView,
    RecordView,
    VerificationConfig,
    VerificationEngine,
)
from app.services.verification_service import resolve_verification_mode
from tests.conftest import make_digital_pdf, make_excel_workbook, make_scanned_pdf


def _rec(
    inv_no="INV-100",
    total="660.00",
    tax="60.00",
    sub="600.00",
    discount=None,
    other_charges=None,
    currency="USD",
    supplier="Acme Industrial Supplies Ltd.",
    customer="Horizon Manufacturing Corp.",
    dt=date(2026, 3, 15),
    rec_id=1,
    lines=None,
):
    return RecordView(
        id=rec_id,
        invoice_number=inv_no,
        invoice_date=dt,
        supplier_name=supplier,
        customer_name=customer,
        subtotal=Decimal(sub) if sub is not None else None,
        tax=Decimal(tax) if tax is not None else None,
        discount=Decimal(discount) if discount is not None else None,
        other_charges=Decimal(other_charges) if other_charges is not None else None,
        total=Decimal(total) if total is not None else None,
        currency=currency,
        line_items=lines
        if lines is not None
        else [
            LineView(
                description="Precision Bearings",
                quantity=Decimal("10"),
                unit_price=Decimal("25"),
                line_total=Decimal("250"),
            )
        ],
    )


def _assert_canonical_summary(outcome_or_json):
    """Assert summary counts match canonical `scope == 'record'` rows 1-to-1."""
    if isinstance(outcome_or_json, dict):
        summary = outcome_or_json["summary"]
        rows = outcome_or_json["results"]
        rec_rows = [r for r in rows if r["scope"] == "record"]
        matched = sum(1 for r in rec_rows if r["status"] == "match")
        mismatched = sum(1 for r in rec_rows if r["status"] == "mismatch")
        missing = sum(1 for r in rec_rows if r["status"] == "missing")
    else:
        summary = outcome_or_json.summary
        rec_rows = [c for c in outcome_or_json.comparisons if c.scope == "record"]
        matched = sum(1 for c in rec_rows if c.status == "match")
        mismatched = sum(1 for c in rec_rows if c.status == "mismatch")
        missing = sum(1 for c in rec_rows if c.status == "missing")
    assert summary["matched_count"] == matched
    assert summary["mismatched_count"] == mismatched
    assert summary["missing_count"] == missing
    assert summary["missing_count"] == summary["missing_in_target"] + summary["missing_in_source"]
    assert summary["total_records"] == len(rec_rows)


# ---------------------------------------------------------------------------
# Unit Engine Tests (Tests 3, 6, 7, 8, 9, 10, 11, 12, 13, 15)
# ---------------------------------------------------------------------------

def test_pdf_to_pdf_exact_match_including_discount_and_charges():
    src = _rec(rec_id=1, sub="600.00", tax="60.00", other_charges="15.00", discount="10.00", total="665.00")
    tgt = _rec(
        rec_id=2,
        inv_no="  inv-100  ",
        supplier="Acme Industrial Supplies Limited",
        sub="600.00",
        tax="60.00",
        other_charges="15.00",
        discount="10.00",
        total="665.00",
    )
    outcome = VerificationEngine().verify([src], [tgt])
    assert outcome.status == "match"
    assert outcome.match_score == 100.0
    assert outcome.summary["record_match_score"] == 100.0
    fields = {c.field_name: c for c in outcome.comparisons if c.scope == "field"}
    assert fields["invoice_number"].source_value == "INV-100"
    assert fields["invoice_number"].target_value == "inv-100"
    assert fields["other_charges"].status == "match"
    assert fields["discount"].status == "match"
    _assert_canonical_summary(outcome)


def test_matching_invoice_with_different_totals():
    outcome = VerificationEngine().verify([_rec(total="660.00")], [_rec(total="690.00", rec_id=2)])
    assert outcome.status == "mismatch"
    total_rows = [c for c in outcome.comparisons if c.field_name == "total"]
    assert total_rows and total_rows[0].status == "mismatch"
    assert total_rows[0].difference == "30"
    assert outcome.summary["mismatched_count"] == 1
    _assert_canonical_summary(outcome)


def test_missing_source_and_missing_target_records_and_summary_counts():
    # Scenario 6 & 7 & 12: 1 matched, 1 missing in target, 2 missing in source => missing_count MUST be 3!
    sources = [
        _rec(inv_no="INV-100", rec_id=1, lines=[]),
        _rec(inv_no="INV-ONLY-SRC", rec_id=2, lines=[]),
    ]
    targets = [
        _rec(inv_no="INV-100", rec_id=10, lines=[]),
        _rec(inv_no="INV-ONLY-TGT-1", rec_id=11, lines=[]),
        _rec(inv_no="INV-ONLY-TGT-2", rec_id=12, lines=[]),
    ]
    outcome = VerificationEngine().verify(sources, targets)
    assert outcome.status == "partial_match"
    assert outcome.summary["matched_count"] == 1
    assert outcome.summary["mismatched_count"] == 0
    assert outcome.summary["missing_in_target"] == 1
    assert outcome.summary["missing_in_source"] == 2
    assert outcome.summary["missing_count"] == 3
    assert outcome.summary["total_records"] == 4
    assert outcome.summary["record_match_score"] == 25.0
    _assert_canonical_summary(outcome)


def test_all_missing_records_never_show_match_and_empty_returns_error():
    # Exact reproduction of screenshot scenario: 1 source-only + 2 target-only = 3 missing!
    src = [_rec(inv_no="CSV-2026-153706", rec_id=1, lines=[])]
    tgt = [_rec(inv_no="NST-2026-204", rec_id=2, lines=[]), _rec(inv_no="BPT-2026-153706", rec_id=3, lines=[])]
    outcome = VerificationEngine().verify(src, tgt)
    assert outcome.status == "missing"
    assert outcome.match_score == 0.0
    assert outcome.summary["matched_count"] == 0
    assert outcome.summary["missing_count"] == 3
    assert outcome.summary["missing_in_target"] == 1
    assert outcome.summary["missing_in_source"] == 2
    _assert_canonical_summary(outcome)

    # Empty source or target -> status = error with clear explanation
    err_empty = VerificationEngine().verify([], tgt)
    assert err_empty.status == "error"
    assert "No extracted invoice records" in err_empty.summary["error"]
    err_no_tgt = VerificationEngine().verify(src, [])
    assert err_no_tgt.status == "error"
    assert "target document" in err_no_tgt.summary["error"]


def test_duplicate_invoice_identifiers_pairing_and_surplus():
    # Two occurrences of DUP-100 in source (different amounts), 1 in target matching the second one
    s1 = _rec(inv_no="DUP-100", sub="100.00", tax="10.00", total="110.00", rec_id=1, lines=[])
    s2 = _rec(inv_no="DUP-100", sub="200.00", tax="20.00", total="220.00", rec_id=2, lines=[])
    t1 = _rec(inv_no="DUP-100", sub="200.00", tax="20.00", total="220.00", rec_id=10, lines=[])
    t2 = _rec(inv_no="OTHER-999", sub="100.00", tax="10.00", total="110.00", rec_id=11, lines=[])
    outcome = VerificationEngine().verify([s1, s2], [t1, t2])
    assert outcome.status == "partial_match"
    assert "DUP100" in outcome.summary["duplicate_source_identifiers"]
    # s1 MUST NOT be merged into unrelated OTHER-999 even though amounts match (110.00)!
    rec_rows = [c for c in outcome.comparisons if c.scope == "record"]
    assert any(c.record_key == "DUP-100" and c.status == "missing" for c in rec_rows)
    assert any(c.record_key == "OTHER-999" and c.status == "missing" for c in rec_rows)
    _assert_canonical_summary(outcome)


def test_currency_mismatch_blocks_monetary_match():
    src = _rec(inv_no="CUR-1", sub="100.00", tax="10.00", total="110.00", currency="USD", rec_id=1, lines=[])
    tgt = _rec(inv_no="CUR-1", sub="100.00", tax="10.00", total="110.00", currency="EUR", rec_id=2, lines=[])
    outcome = VerificationEngine().verify([src], [tgt])
    assert outcome.status == "mismatch"
    fields = {c.field_name: c for c in outcome.comparisons if c.scope == "field"}
    assert fields["currency"].status == "mismatch"
    assert fields["subtotal"].status == "mismatch"
    assert fields["tax"].status == "mismatch"
    assert fields["total"].status == "mismatch"
    assert "conversion policy" in (fields["total"].note or "").lower()
    _assert_canonical_summary(outcome)


def test_decimal_rounding_and_tolerance():
    cfg = VerificationConfig(abs_tolerance=Decimal("0.01"), pct_tolerance=Decimal("0.0001"))
    # Within 0.01 tolerance -> match
    ok = VerificationEngine(config=cfg).verify(
        [_rec(inv_no="TOL-1", sub="100.00", tax="10.00", total="110.00", rec_id=1, lines=[])],
        [_rec(inv_no="TOL-1", sub="100.00", tax="10.00", total="110.01", rec_id=2, lines=[])],
    )
    assert ok.status == "match"
    # Exceeds tolerance (0.05 diff) -> mismatch
    bad = VerificationEngine(config=cfg).verify(
        [_rec(inv_no="TOL-1", sub="100.00", tax="10.00", total="110.00", rec_id=1, lines=[])],
        [_rec(inv_no="TOL-1", sub="100.00", tax="10.00", total="110.05", rec_id=2, lines=[])],
    )
    assert bad.status == "mismatch"
    _assert_canonical_summary(bad)


def test_mode_resolution_and_unsupported_modes():
    assert resolve_verification_mode("pdf", "pdf", "auto") == "pdf_to_pdf"
    assert resolve_verification_mode("pdf", "excel", "auto") == "pdf_to_excel"
    assert resolve_verification_mode("pdf", "csv", "auto") == "pdf_to_csv"
    assert resolve_verification_mode("excel", "excel", "auto") == "excel_to_excel"
    assert resolve_verification_mode("csv", "excel", "auto") == "csv_to_excel"
    assert resolve_verification_mode("excel", "csv", "auto") == "excel_to_csv"
    assert resolve_verification_mode("csv", "csv", "auto") == "csv_to_csv"
    assert resolve_verification_mode("image", "excel", "auto") == "pdf_to_excel"

    # CSV vs Excel MUST NEVER silently accept pdf_to_pdf!
    with pytest.raises(AppError, match="does not match"):
        resolve_verification_mode("csv", "excel", "pdf_to_pdf")

    # Unknown mode rejected clearly
    with pytest.raises(AppError, match="Unsupported comparison mode"):
        resolve_verification_mode("pdf", "excel", "word_to_pdf")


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
    assert outcome.status in ("requires_manual_review", "mismatch", "partial_match")


# ---------------------------------------------------------------------------
# End-to-End API Tests Across All Document Pairs & Sample Dataset (Tests 1, 2, 4, 5, 14, 15 + Scenario 8)
# ---------------------------------------------------------------------------

def test_api_all_comparison_modes_sample_dataset_and_history_persistence(
    client: TestClient, auth_headers: dict[str, str]
):
    # Sample dataset from Section 8: NT-2026-1001, NST-2026-204, RBC-7781
    nt_pdf = make_digital_pdf(
        [
            "INVOICE\nFrom: Acme Office Supplies Ltd.\nBill To: NothiAI Demo Company\n"
            "Invoice Number: NT-2026-1001\nInvoice Date: 2026-12-15\nCurrency: USD\n"
            "Subtotal: 1250.00\nTax: 187.50\nGrand Total: 1437.50\n"
        ]
    )
    nst_scanned = make_scanned_pdf(
        [
            "INVOICE",
            "From: Northstar Trading Co.",
            "Bill To: NothiAI Demo Company",
            "Invoice Number: NST-2026-204",
            "Invoice Date: 2026-12-18",
            "Currency: USD",
            "Subtotal: 195.00",
            "Tax: 19.50",
            "Grand Total: 214.50",
        ]
    )
    excel_1 = make_excel_workbook(
        {
            "Invoices": [
                ["Invoice Number", "Invoice Date", "Supplier", "Customer", "Subtotal", "Tax", "Total", "Currency"],
                ["NT-2026-1001", "2026-12-15", "Acme Office Supplies Ltd.", "NothiAI Demo Company", 1250, 187.5, 1437.5, "USD"],
                ["NST-2026-204", "2026-12-18", "Northstar Trading Co.", "NothiAI Demo Company", 195, 19.5, 214.5, "USD"],
                ["RBC-7781", "2026-12-20", "Riverbend Cafe", "NothiAI Demo Company", 125, 10, 135, "BDT"],
            ]
        }
    )
    excel_2 = make_excel_workbook(
        {
            "Invoices": [
                ["Invoice Number", "Invoice Date", "Supplier", "Customer", "Subtotal", "Tax", "Total", "Currency"],
                ["NT-2026-1001", "2026-12-15", "Acme Office Supplies Ltd.", "NothiAI Demo Company", 1250, 187.5, 1437.5, "USD"],
                ["NST-2026-204", "2026-12-18", "Northstar Trading Co.", "NothiAI Demo Company", 195, 19.5, 214.5, "USD"],
                ["RBC-7781", "2026-12-20", "Riverbend Cafe", "NothiAI Demo Company", 125, 10, 135, "BDT"],
            ]
        }
    )
    csv_1 = (
        "Invoice Number,Invoice Date,Supplier,Customer,Subtotal,Tax,Total,Currency\n"
        "NT-2026-1001,2026-12-15,Acme Office Supplies Ltd.,NothiAI Demo Company,1250.00,187.50,1437.50,USD\n"
        "NST-2026-204,2026-12-18,Northstar Trading Co.,NothiAI Demo Company,195.00,19.50,214.50,USD\n"
        "RBC-7781,2026-12-20,Riverbend Cafe,NothiAI Demo Company,125.00,10.00,135.00,BDT\n"
    ).encode("utf-8")
    csv_2 = (
        "Invoice Number,Invoice Date,Supplier,Customer,Subtotal,Tax,Total,Currency\n"
        "RBC-7781,2026-12-20,Riverbend Cafe,NothiAI Demo Company,125.00,10.00,135.00,BDT\n"
    ).encode("utf-8")

    up = client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        files=[
            ("files", ("01_digital_NT-2026-1001.pdf", nt_pdf, "application/pdf")),
            ("files", ("03_scanned_NST-2026-204.pdf", nst_scanned, "application/pdf")),
            ("files", ("ledger_master.xlsx", excel_1, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")),
            ("files", ("ledger_copy.xlsx", excel_2, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")),
            ("files", ("ledger_all.csv", csv_1, "text/csv")),
            ("files", ("receipt_rbc.csv", csv_2, "text/csv")),
        ],
    )
    assert up.status_code == 201, up.text
    ids = [item["document"]["id"] for item in up.json()["items"]]
    nt_id, nst_id, xlsx1_id, xlsx2_id, csv1_id, csv2_id = ids

    # Test 15: Mismatched mode (CSV vs Excel with pdf_to_pdf) MUST return 422, NEVER silently succeed!
    bad_mode = client.post(
        "/api/v1/verifications",
        headers=auth_headers,
        json={"source_document_id": csv1_id, "target_document_id": xlsx1_id, "verification_type": "pdf_to_pdf"},
    )
    assert bad_mode.status_code == 422
    assert "CSV to Excel" in bad_mode.text

    # Test 15b: Unsupported mode name rejected with 422
    unsup = client.post(
        "/api/v1/verifications",
        headers=auth_headers,
        json={"source_document_id": csv1_id, "target_document_id": xlsx1_id, "verification_type": "docx_to_xml"},
    )
    assert unsup.status_code == 422

    # Test 1: CSV-to-Excel matching all 3 sample invoices (NT-2026-1001, NST-2026-204, RBC-7781)
    r_c2x = client.post(
        "/api/v1/verifications",
        headers=auth_headers,
        json={"source_document_id": csv1_id, "target_document_id": xlsx1_id, "verification_type": "auto"},
    )
    assert r_c2x.status_code == 201, r_c2x.text
    b_c2x = r_c2x.json()
    assert b_c2x["verification_type"] == "csv_to_excel"
    assert b_c2x["status"] == "match"
    assert b_c2x["match_score"] == 100.0
    assert b_c2x["summary"]["matched_count"] == 3
    assert b_c2x["summary"]["missing_count"] == 0
    _assert_canonical_summary(b_c2x)

    # Test 2a: Digital PDF (NT-2026-1001) vs Excel -> NT-2026-1001 matches, 2 other Excel rows reported as missing in source
    r_nt = client.post(
        "/api/v1/verifications",
        headers=auth_headers,
        json={"source_document_id": nt_id, "target_document_id": xlsx1_id, "verification_type": "pdf_to_excel"},
    )
    assert r_nt.status_code == 201, r_nt.text
    b_nt = r_nt.json()
    assert b_nt["verification_type"] == "pdf_to_excel"
    assert b_nt["status"] == "partial_match"
    assert b_nt["summary"]["matched_count"] == 1
    assert b_nt["summary"]["missing_count"] == 2
    assert any(r["scope"] == "record" and r["record_key"] == "NT-2026-1001" and r["status"] == "match" for r in b_nt["results"])
    _assert_canonical_summary(b_nt)

    # Test 2b: Scanned PDF (NST-2026-204) vs Excel -> NST-2026-204 matches
    r_nst = client.post(
        "/api/v1/verifications",
        headers=auth_headers,
        json={"source_document_id": nst_id, "target_document_id": xlsx1_id, "verification_type": "auto"},
    )
    assert r_nst.status_code == 201, r_nst.text
    b_nst = r_nst.json()
    assert b_nst["verification_type"] == "pdf_to_excel"
    assert any(r["scope"] == "record" and r["record_key"] == "NST-2026-204" and r["status"] == "match" for r in b_nst["results"])
    _assert_canonical_summary(b_nst)

    # Test 4: Excel-to-Excel comparison (note: excel_2 had different filename -> check if deduped; if deduped, skip or make unique!)
    # Make excel_2 unique only if sha256 differed; here we verify excel_to_csv and csv_to_csv too
    r_x2c = client.post(
        "/api/v1/verifications",
        headers=auth_headers,
        json={"source_document_id": xlsx1_id, "target_document_id": csv1_id, "verification_type": "excel_to_csv"},
    )
    assert r_x2c.status_code == 201, r_x2c.text
    assert r_x2c.json()["verification_type"] == "excel_to_csv"
    assert r_x2c.json()["status"] == "match"
    _assert_canonical_summary(r_x2c.json())

    # Test 5: CSV-to-CSV comparison (RBC-7781 matches, 2 missing in source)
    r_c2c = client.post(
        "/api/v1/verifications",
        headers=auth_headers,
        json={"source_document_id": csv2_id, "target_document_id": csv1_id, "verification_type": "csv_to_csv"},
    )
    assert r_c2c.status_code == 201, r_c2c.text
    b_c2c = r_c2c.json()
    assert b_c2c["verification_type"] == "csv_to_csv"
    assert b_c2c["status"] == "partial_match"
    assert b_c2c["summary"]["matched_count"] == 1
    assert b_c2c["summary"]["missing_count"] == 2
    assert any(r["scope"] == "record" and r["record_key"] == "RBC-7781" and r["status"] == "match" for r in b_c2c["results"])
    _assert_canonical_summary(b_c2c)

    # Test 4 (Excel-to-Excel with distinct workbook bytes so not SHA-256 deduplicated)
    excel_3 = make_excel_workbook(
        {
            "Q4_Ledger": [
                ["Invoice Number", "Invoice Date", "Supplier", "Customer", "Subtotal", "Tax", "Total", "Currency"],
                ["NT-2026-1001", "2026-12-15", "Acme Office Supplies Ltd.", "NothiAI Demo Company", 1250, 187.5, 1437.5, "USD"],
                ["NST-2026-204", "2026-12-18", "Northstar Trading Co.", "NothiAI Demo Company", 195, 19.5, 214.5, "USD"],
                ["RBC-7781", "2026-12-20", "Riverbend Cafe", "NothiAI Demo Company", 125, 10, 135, "BDT"],
            ]
        }
    )
    up_x3 = client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        files=[("files", ("ledger_q4.xlsx", excel_3, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"))],
    )
    xlsx3_id = up_x3.json()["items"][0]["document"]["id"]
    r_x2x = client.post(
        "/api/v1/verifications",
        headers=auth_headers,
        json={"source_document_id": xlsx1_id, "target_document_id": xlsx3_id, "verification_type": "excel_to_excel"},
    )
    assert r_x2x.status_code == 201, r_x2x.text
    assert r_x2x.json()["verification_type"] == "excel_to_excel"
    assert r_x2x.json()["status"] == "match"
    assert r_x2x.json()["summary"]["matched_count"] == 3
    _assert_canonical_summary(r_x2x.json())

    # Test 14: Verification History Persistence
    hist = client.get("/api/v1/verifications", headers=auth_headers)
    assert hist.status_code == 200
    items = hist.json()["items"]
    assert len(items) >= 6
    saved_c2x = next(i for i in items if i["id"] == b_c2x["id"])
    assert saved_c2x["verification_type"] == "csv_to_excel"
    assert saved_c2x["summary"]["matched_count"] == 3
    assert saved_c2x["created_at"] == b_c2x["created_at"]
