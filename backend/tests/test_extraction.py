"""Tests for AI structured extraction, Pydantic validation, retry on malformed output, grounding, and heuristic fallback."""
from __future__ import annotations

import json
from decimal import Decimal

from app.ai.extraction_engine import DocumentSegment, ExtractionEngine, SegmentPage, segment_pages
from app.ai.llm_client import LLMClient
from tests.conftest import SAMPLE_INVOICE_2_TEXT, SAMPLE_INVOICE_TEXT


class FakeLLM(LLMClient):
    provider = "fake"

    def __init__(self, responses: list[str]):
        super().__init__(api_key="test-key", model="fake-model")
        self._responses = list(responses)
        self.calls = 0

    def _request(self, client, system: str, user: str) -> str:
        raise NotImplementedError

    def generate_json(self, system: str, user: str) -> str:
        self.calls += 1
        return self._responses.pop(0)


def test_heuristic_extraction_complete_invoice():
    engine = ExtractionEngine(llm_client=None)
    seg = DocumentSegment(page_start=1, page_end=1, pages=[SegmentPage(page_number=1, text=SAMPLE_INVOICE_TEXT)])
    ext = engine.extract_segment(seg, document_name="inv1.pdf")
    assert ext.provider == "heuristic"
    assert ext.invoice_number == "INV-2026-1001"
    assert str(ext.invoice_date) == "2026-03-15"
    assert ext.supplier_name == "Acme Industrial Supplies Ltd."
    assert ext.customer_name == "Horizon Manufacturing Corp."
    assert ext.subtotal == Decimal("600.00")
    assert ext.tax == Decimal("60.00")
    assert ext.total == Decimal("660.00")
    assert ext.currency == "USD"
    assert len(ext.line_items) == 3
    assert ext.line_items[0].description == "Precision Bearings"
    assert ext.line_items[0].line_total == Decimal("250.00")


def test_missing_fields_preserved_as_null_never_invented():
    sparse_text = "INVOICE\nInvoice Number: INV-SPARSE-1\nTotal: $420.00\n"
    engine = ExtractionEngine(llm_client=None)
    seg = DocumentSegment(page_start=1, page_end=1, pages=[SegmentPage(page_number=1, text=sparse_text)])
    ext = engine.extract_segment(seg, document_name="sparse.pdf")
    assert ext.invoice_number == "INV-SPARSE-1"
    assert ext.total == Decimal("420.00")
    assert ext.subtotal is None
    assert ext.tax is None
    assert ext.invoice_date is None
    assert ext.customer_name is None


def test_llm_structured_extraction_retries_malformed_json_and_grounds_values():
    valid_payload = {
        "document_type": "invoice",
        "invoice_number": {"value": "INV-2026-1001", "confidence": 0.99, "page": 1},
        "invoice_date": {"value": "2026-03-15", "confidence": 0.98, "page": 1},
        "supplier_name": {"value": "Acme Industrial Supplies Ltd.", "confidence": 0.97, "page": 1},
        "customer_name": {"value": "Hallucinated Buyer LLC", "confidence": 0.95, "page": 1},  # NOT in text!
        "subtotal": {"value": "600.00", "confidence": 0.99, "page": 1},
        "tax": {"value": "60.00", "confidence": 0.99, "page": 1},
        "total": {"value": "660.00", "confidence": 0.99, "page": 1},
        "currency": {"value": "USD", "confidence": 1.0, "page": 1},
        "line_items": [
            {"description": "Precision Bearings", "quantity": "10", "unit_price": "25.00", "tax": None, "line_total": "250.00", "page": 1, "confidence": 0.95}
        ],
        "uncertain_fields": [],
    }
    fake = FakeLLM(["NOT VALID JSON {{{", json.dumps(valid_payload)])
    engine = ExtractionEngine(llm_client=fake)
    seg = DocumentSegment(page_start=1, page_end=1, pages=[SegmentPage(page_number=1, text=SAMPLE_INVOICE_TEXT)])
    ext = engine.extract_segment(seg, document_name="inv1.pdf")
    assert fake.calls == 2
    assert ext.provider == "fake"
    assert ext.invoice_number == "INV-2026-1001"
    # Grounding must catch the hallucinated customer_name and flag it uncertain with capped confidence
    assert "customer_name" in ext.uncertain_fields
    assert ext.field_confidence["customer_name"] <= 0.4


def test_multipage_segmentation_splits_distinct_invoices():
    pages = [
        SegmentPage(page_number=1, text=SAMPLE_INVOICE_TEXT),
        SegmentPage(page_number=2, text=SAMPLE_INVOICE_2_TEXT),
    ]
    segs = segment_pages(pages)
    assert len(segs) == 2
    assert segs[0].page_start == 1 and segs[0].page_end == 1
    assert segs[1].page_start == 2 and segs[1].page_end == 2
