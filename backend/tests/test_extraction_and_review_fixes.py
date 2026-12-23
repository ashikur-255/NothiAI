"""Comprehensive automated tests for NothiAI extraction, financial calculations,
Review/Edit persistence, manual subtotal override, validation refresh, duplicate classification,
original file immutability, and OCR suspicious-amount detection.
"""
from __future__ import annotations

import hashlib
from decimal import Decimal
import json

from fastapi.testclient import TestClient

from app.ai.extraction_engine import DocumentSegment, ExtractionEngine, SegmentPage
from app.ai.response_validator import Grounder, normalize_and_ground, validate_response
from app.engines.validation_engine import LineData
from app.utils.financial_calc import (
    calculate_grand_total,
    calculate_line_total,
    calculate_subtotal,
    evaluate_invoice_calculations,
)
from tests.conftest import make_digital_pdf, make_excel_workbook, make_invoice_image

NST_204_LINES = [
    "NORTHSTAR TRADING",
    "SAMPLE SCANNED INVOICE",
    "Invoice No: NST-2026-204",
    "Invoice Date: 2026-12-18",
    "Supplier: Northstar Trading Co.",
    "Customer: NothiAI Demo Company",
    "Currency: USD",
    "Description   Qty   Unit Price   Amount",
    "Wireless Keyboard   2   35.00   70.00",
    "USB-C Hub   1   80.00   80.00",
    "Laptop Stand   1   45.00   45.00",
    "Subtotal:   195.00",
    "Tax (10%):   19.50",
    "TOTAL:   214.50",
]
NST_204_TEXT = "\n".join(NST_204_LINES)


def test_decimal_financial_calculations_and_rounding():
    # 1. Quantity × unit price
    assert calculate_line_total(Decimal("2"), Decimal("35.00"), "USD") == Decimal("70.00")
    assert calculate_line_total(Decimal("3"), Decimal("19.99"), "USD") == Decimal("59.97")
    # 4. Currency-safe ROUND_HALF_UP rounding & zero floating-point drift
    assert calculate_line_total(Decimal("1"), Decimal("1.005"), "USD") == Decimal("1.01")
    assert calculate_line_total(Decimal("1"), Decimal("100.5"), "JPY") == Decimal("101")
    assert calculate_line_total(Decimal("1"), Decimal("1.2345"), "KWD") == Decimal("1.235")

    # 2. Subtotal calculation
    lines = [
        LineData(1, "Wireless Keyboard", Decimal("2"), Decimal("35.00"), None, Decimal("70.00")),
        LineData(2, "USB-C Hub", Decimal("1"), Decimal("80.00"), None, Decimal("80.00")),
        LineData(3, "Laptop Stand", Decimal("1"), Decimal("45.00"), None, Decimal("45.00")),
    ]
    sub = calculate_subtotal(lines, "USD")
    assert sub == Decimal("195.00")

    # 3. Tax, additional charges, discount, and grand total
    assert calculate_grand_total(sub, Decimal("19.50"), None, None, "USD") == Decimal("214.50")
    assert calculate_grand_total(Decimal("0.10"), Decimal("0.20"), Decimal("0.00"), Decimal("0.00"), "USD") == Decimal("0.30")
    assert calculate_grand_total(Decimal("195.00"), Decimal("19.50"), Decimal("10.00"), Decimal("5.00"), "USD") == Decimal("219.50")

    # 6. Manual subtotal override detection
    summary_override = evaluate_invoice_calculations(
        subtotal=Decimal("210.00"),
        tax=Decimal("19.50"),
        other_charges=None,
        discount=None,
        line_items=lines,
        currency="USD",
    )
    assert summary_override.calculated_subtotal == Decimal("195.00")
    assert summary_override.subtotal_manual_override is True
    assert summary_override.subtotal_discrepancy == Decimal("15.00")
    assert summary_override.calculated_total == Decimal("229.50")


def test_grounder_tabular_columns_and_nst204_extraction():
    # Regression test: tabular multi-space columns MUST NOT merge into one unparseable number
    g = Grounder(NST_204_TEXT)
    for expected in ("2", "35.00", "70.00", "80.00", "45.00", "195.00", "19.50", "214.50"):
        assert g.has_amount(Decimal(expected)), f"Grounder missed {expected} in tabular OCR text"

    # Extract NST-2026-204 via ExtractionEngine (deterministic heuristic)
    engine = ExtractionEngine(llm_client=None)
    seg = DocumentSegment(page_start=1, page_end=1, pages=[SegmentPage(page_number=1, text=NST_204_TEXT)])
    ext = engine.extract_segment(seg, document_name="02_scanned_invoice_NST-2026-204.png")

    assert ext.invoice_number == "NST-2026-204"
    assert str(ext.invoice_date) == "2026-12-18"
    assert ext.supplier_name == "Northstar Trading Co."
    assert ext.customer_name == "NothiAI Demo Company"
    assert ext.currency == "USD"
    assert ext.subtotal == Decimal("195.00")
    assert ext.tax == Decimal("19.50")
    assert ext.total == Decimal("214.50")
    assert len(ext.line_items) == 3
    assert [li.description for li in ext.line_items] == ["Wireless Keyboard", "USB-C Hub", "Laptop Stand"]
    assert [li.line_total for li in ext.line_items] == [Decimal("70.00"), Decimal("80.00"), Decimal("45.00")]
    assert not any("not found in source text" in w for w in ext.warnings)
    assert "line_items" not in ext.uncertain_fields


def test_suspicious_ocr_amount_and_hallucinated_line_item_guard():
    # Simulated LLM response with hallucinated "Mouse" item + OCR-misread subtotal 1905.00
    bad_llm = validate_response(
        {
            "document_type": "invoice",
            "invoice_number": {"value": "NST-2026-204", "confidence": 0.98, "page": 1},
            "invoice_date": {"value": "2026-12-18", "confidence": 0.98, "page": 1},
            "supplier_name": {"value": "Northstar Trading Co.", "confidence": 0.98, "page": 1},
            "customer_name": {"value": "NothiAI Demo Company", "confidence": 0.98, "page": 1},
            "subtotal": {"value": "1905.00", "confidence": 0.90, "page": 1},
            "tax": {"value": "19.50", "confidence": 0.98, "page": 1},
            "total": {"value": "214.50", "confidence": 0.98, "page": 1},
            "currency": {"value": "USD", "confidence": 1.0, "page": 1},
            "line_items": [
                {"description": "Wireless Keyboard", "quantity": "2", "unit_price": "35.00", "line_total": "70.00", "page": 1},
                {"description": "USB-C Hub", "quantity": "1", "unit_price": "80.00", "line_total": "80.00", "page": 1},
                {"description": "Laptop Stand", "quantity": "1", "unit_price": "45.00", "line_total": "45.00", "page": 1},
                # Phantom hallucinated line item that does NOT exist in NST_204_TEXT
                {"description": "Mouse", "quantity": "2", "unit_price": "55.00", "line_total": "110.00", "page": 1},
            ],
            "uncertain_fields": [],
        }
    )
    ext = normalize_and_ground(
        bad_llm,
        NST_204_TEXT,
        provider="openai",
        model="gpt-4.1-mini",
        prompt_version="invoice-extraction-v1",
        page_start=1,
        page_end=1,
    )
    # Hallucinated "Mouse" MUST be dropped (never invented into the final invoice)
    assert len(ext.line_items) == 3
    assert all("mouse" not in (li.description or "").lower() for li in ext.line_items)
    assert any("dropped ungrounded line item" in w for w in ext.warnings)
    # Suspicious 1905.00 subtotal MUST NOT be silently overwritten, MUST be flagged uncertain with warning
    assert ext.subtotal == Decimal("1905.00")
    assert "subtotal" in ext.uncertain_fields
    assert any("suspicious OCR amount" in w or "not found in the source text" in w for w in ext.warnings)


def test_end_to_end_review_edit_override_duplicates_and_pdf_immutability(
    client: TestClient, auth_headers: dict[str, str]
):
    # Upload scanned PNG + digital PDF of NST-2026-204 + Excel ledger for cross-verification pair
    png_bytes = make_invoice_image(NST_204_LINES, fmt="PNG")
    pdf_bytes = make_digital_pdf([NST_204_TEXT])
    pdf_sha = hashlib.sha256(pdf_bytes).hexdigest()
    excel_bytes = make_excel_workbook(
        {
            "Ledger": [
                ["Invoice Number", "Invoice Date", "Supplier", "Customer", "Subtotal", "Tax", "Total", "Currency"],
                ["NST-2026-204", "2026-12-18", "Northstar Trading Co.", "NothiAI Demo Company", 195, 19.5, 214.5, "USD"],
            ]
        }
    )

    up = client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        files=[
            ("files", ("02_scanned_invoice_NST-2026-204.png", png_bytes, "image/png")),
            ("files", ("03_scanned_invoice_NST-2026-204.pdf", pdf_bytes, "application/pdf")),
            ("files", ("northstar_ledger.xlsx", excel_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")),
        ],
    )
    assert up.status_code == 201, up.text
    doc_png_id = up.json()["items"][0]["document"]["id"]
    doc_pdf_id = up.json()["items"][1]["document"]["id"]

    res_pdf = client.get(f"/api/v1/documents/{doc_pdf_id}/results", headers=auth_headers).json()
    assert len(res_pdf["invoices"]) == 1
    inv = res_pdf["invoices"][0]
    inv_id = inv["id"]

    # Verify extracted sample values
    assert inv["invoice_number"] == "NST-2026-204"
    assert Decimal(inv["subtotal"]) == Decimal("195.00")
    assert Decimal(inv["tax"]) == Decimal("19.50")
    assert Decimal(inv["total"]) == Decimal("214.50")
    assert len(inv["line_items"]) == 3
    assert inv["subtotal_manual_override"] is False

    # 12. Duplicate classification: PNG is duplicate_source_document; Excel ledger is cross_verification_pair
    match_kinds = {m["match_kind"] for m in inv["duplicate_matches"]}
    assert "duplicate_source_document" in match_kinds
    assert "cross_verification_pair" in match_kinds
    assert any(i["rule_code"] == "DUPLICATE_INVOICE" for i in inv["validation_issues"])

    # 7. Invalid numeric input rejected with 422
    bad_num = client.patch(f"/api/v1/invoices/{inv_id}", headers=auth_headers, json={"subtotal": "not-a-number"})
    assert bad_num.status_code == 422

    # 5 & 6. Add line item + Manual subtotal override (does not silently replace user value, triggers validation)
    override_patch = client.patch(
        f"/api/v1/invoices/{inv_id}",
        headers=auth_headers,
        json={
            "subtotal": "250.00",
            "total": "269.50",
            "reason": "Testing manual subtotal override",
            "line_items": [
                {"description": "Wireless Keyboard", "quantity": "2", "unit_price": "35.00", "line_total": "70.00"},
                {"description": "USB-C Hub", "quantity": "1", "unit_price": "80.00", "line_total": "80.00"},
                {"description": "Laptop Stand", "quantity": "1", "unit_price": "45.00", "line_total": "45.00"},
                {"description": "Surge Protector", "quantity": "1", "unit_price": "25.00", "line_total": "25.00"},
            ],
        },
    )
    assert override_patch.status_code == 200, override_patch.text
    ov = override_patch.json()
    assert Decimal(ov["subtotal"]) == Decimal("250.00")  # preserved, never overwritten!
    assert Decimal(ov["calculated_subtotal"]) == Decimal("220.00")
    assert ov["subtotal_manual_override"] is True
    assert Decimal(ov["subtotal_discrepancy"]) == Decimal("30.00")
    assert any(i["rule_code"] == "SUBTOTAL_MISMATCH" and i["status"] == "open" for i in ov["validation_issues"])
    # Legitimate duplicate warning MUST remain present after unrelated edits!
    assert any(i["rule_code"] == "DUPLICATE_INVOICE" and i["status"] == "open" for i in ov["validation_issues"])

    # 5, 8, 10, 11. Remove extra line item & restore exact reconciled totals -> SUBTOTAL_MISMATCH clears, audit persists
    fix_patch = client.patch(
        f"/api/v1/invoices/{inv_id}",
        headers=auth_headers,
        json={
            "customer_name": "NothiAI Demo Company",
            "subtotal": "195.00",
            "tax": "19.50",
            "other_charges": "0.00",
            "discount": "0.00",
            "total": "214.50",
            "review_status": "approved",
            "reason": "Reconciled to original scanned invoice",
            "line_items": [
                {"description": "Wireless Keyboard", "quantity": "2", "unit_price": "35.00", "line_total": "70.00"},
                {"description": "USB-C Hub", "quantity": "1", "unit_price": "80.00", "line_total": "80.00"},
                {"description": "Laptop Stand", "quantity": "1", "unit_price": "45.00", "line_total": "45.00"},
            ],
        },
    )
    assert fix_patch.status_code == 200, fix_patch.text
    fixed = fix_patch.json()
    assert Decimal(fixed["subtotal"]) == Decimal("195.00")
    assert Decimal(fixed["total"]) == Decimal("214.50")
    assert len(fixed["line_items"]) == 3
    assert fixed["subtotal_manual_override"] is False
    open_codes = {i["rule_code"] for i in fixed["validation_issues"] if i["status"] == "open"}
    assert "SUBTOTAL_MISMATCH" not in open_codes
    assert "TOTAL_MISMATCH" not in open_codes
    assert "DUPLICATE_INVOICE" in open_codes  # duplicate warning still preserved!
    assert len(fixed["corrections"]) >= 2
    assert Decimal(fixed["original_values"]["subtotal"]) == Decimal("195")

    # 13. Original PDF file MUST be 100% immutable (byte-for-byte identical SHA-256)
    dl = client.get(f"/api/v1/documents/{doc_pdf_id}/file", headers=auth_headers)
    assert dl.status_code == 200
    assert hashlib.sha256(dl.content).hexdigest() == pdf_sha

    # Explicit Export Corrected Invoice (JSON & CSV) works cleanly
    exp_json = client.get(f"/api/v1/invoices/{inv_id}/export?format=json", headers=auth_headers)
    assert exp_json.status_code == 200
    exp_body = json.loads(exp_json.content)
    assert exp_body["original_source_immutable"] is True
    assert Decimal(exp_body["invoice"]["subtotal"]) == Decimal("195.00")

    exp_csv = client.get(f"/api/v1/invoices/{inv_id}/export?format=csv", headers=auth_headers)
    assert exp_csv.status_code == 200 and b"NST-2026-204" in exp_csv.content

    exp_pdf = client.get(f"/api/v1/invoices/{inv_id}/export?format=pdf", headers=auth_headers)
    assert exp_pdf.status_code == 200
    assert exp_pdf.headers.get("content-type") == "application/pdf"
    assert exp_pdf.content.startswith(b"%PDF-")
    import pymupdf
    pdf_doc = pymupdf.open(stream=exp_pdf.content, filetype="pdf")
    pdf_text = "\n".join(p.get_text("text") for p in pdf_doc)
    pdf_doc.close()
    assert "NST-2026-204" in pdf_text
    assert "195.00" in pdf_text and "19.50" in pdf_text and "214.50" in pdf_text
    assert "Wireless Keyboard" in pdf_text and "USB-C Hub" in pdf_text and "Laptop Stand" in pdf_text
    assert doc_png_id != doc_pdf_id
