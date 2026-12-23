"""Tests for Image OCR processing (PNG, JPG, TIFF, rotated images, corrupted images)."""
from __future__ import annotations

import io
import pytest
from PIL import Image

from app.core.exceptions import ProcessingError
from app.processors.image_processor import ImageProcessor
from tests.conftest import make_invoice_image


def test_png_image_ocr():
    img_bytes = make_invoice_image(
        [
            "INVOICE",
            "Invoice Number: INV-IMG-901",
            "Supplier: BrightStar Electronics",
            "Invoice Date: 2026-05-10",
            "Subtotal: $800.00",
            "Tax: $80.00",
            "Total: $880.00",
        ],
        fmt="PNG",
    )
    result = ImageProcessor().process(img_bytes)
    assert result.file_type == "image"
    assert result.ocr_used is True
    assert result.page_count == 1
    assert result.pages[0].confidence is not None and result.pages[0].confidence > 0.5
    text = result.pages[0].text
    assert "901" in text
    assert "880" in text


def test_jpeg_image_ocr():
    img_bytes = make_invoice_image(
        ["INVOICE", "Invoice Number: INV-JPG-222", "Total: $125.50"],
        fmt="JPEG",
    )
    result = ImageProcessor().process(img_bytes)
    assert result.page_count == 1
    assert "222" in result.pages[0].text


def test_multipage_tiff_ocr():
    p1 = Image.open(io.BytesIO(make_invoice_image(["INVOICE", "Invoice Number: INV-TIF-01", "Total: $100.00"])))
    p2 = Image.open(io.BytesIO(make_invoice_image(["INVOICE", "Invoice Number: INV-TIF-02", "Total: $200.00"])))
    buf = io.BytesIO()
    p1.save(buf, format="TIFF", save_all=True, append_images=[p2])
    result = ImageProcessor().process(buf.getvalue())
    assert result.page_count == 2
    assert len(result.pages) == 2
    assert "01" in result.pages[0].text
    assert "02" in result.pages[1].text


def test_corrupted_image_raises_processing_error():
    with pytest.raises(ProcessingError) as exc:
        ImageProcessor().process(b"\x89PNG\r\n\x1a\nnot-a-valid-png")
    assert exc.value.code == "corrupted_file"
