"""Tests for PDF processing: digital text, scanned PDF OCR, multi-page PDFs, corrupted/encrypted PDFs."""
from __future__ import annotations

import pytest

from app.core.exceptions import ProcessingError
from app.processors.pdf_processor import PDFProcessor, render_page_png
from tests.conftest import SAMPLE_INVOICE_2_TEXT, SAMPLE_INVOICE_TEXT, make_digital_pdf, make_scanned_pdf


def test_digital_pdf_text_extraction():
    pdf_bytes = make_digital_pdf([SAMPLE_INVOICE_TEXT])
    result = PDFProcessor().process(pdf_bytes)
    assert result.file_type == "pdf"
    assert result.page_count == 1
    assert result.is_scanned is False
    assert result.ocr_used is False
    assert "INV-2026-1001" in result.pages[0].text
    assert "Acme Industrial Supplies" in result.pages[0].text
    assert "$660.00" in result.pages[0].text


def test_multipage_pdf_preserves_page_numbers():
    pages = [SAMPLE_INVOICE_TEXT, SAMPLE_INVOICE_2_TEXT, "Page 3 Appendix Notes\nContract Reference: CNT-778"]
    pdf_bytes = make_digital_pdf(pages)
    result = PDFProcessor().process(pdf_bytes)
    assert result.page_count == 3
    assert [p.page_number for p in result.pages] == [1, 2, 3]
    assert "INV-2026-1001" in result.pages[0].text
    assert "INV-2026-1002" in result.pages[1].text
    assert "CNT-778" in result.pages[2].text


def test_scanned_pdf_triggers_ocr():
    pdf_bytes = make_scanned_pdf(
        [
            "INVOICE",
            "From: Northern Logistics Corp",
            "Bill To: Meridian Retail",
            "Invoice Number: INV-SCAN-404",
            "Invoice Date: 2026-04-02",
            "Subtotal: $500.00",
            "Tax: $50.00",
            "Grand Total: $550.00",
        ]
    )
    result = PDFProcessor().process(pdf_bytes)
    assert result.page_count == 1
    assert result.ocr_used is True
    assert result.is_scanned is True
    assert result.pages[0].method == "ocr"
    assert "404" in result.pages[0].text
    assert "550" in result.pages[0].text


def test_encrypted_pdf_rejected_gracefully():
    pdf_bytes = make_digital_pdf([SAMPLE_INVOICE_TEXT], encrypt_password="secret")
    with pytest.raises(ProcessingError) as exc:
        PDFProcessor().process(pdf_bytes)
    assert exc.value.code == "encrypted_pdf"


def test_corrupted_pdf_rejected_gracefully():
    with pytest.raises(ProcessingError) as exc:
        PDFProcessor().process(b"%PDF-1.7\nthis is corrupted garbage")
    assert exc.value.code == "corrupted_file"


def test_render_page_png_returns_valid_image():
    pdf_bytes = make_digital_pdf([SAMPLE_INVOICE_TEXT])
    png = render_page_png(pdf_bytes, page_number=1, zoom=1.0)
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
