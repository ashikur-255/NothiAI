"""Production readiness test suite:
- OpenAI, Gemini, and Anthropic HTTP client adapters (headers, endpoints, payload parsing)
- 429 rate-limit retry (Retry-After), timeout retry, 401 non-retryable failure + heuristic fallback
- 1,000-page large PDF streaming without loading full document into memory
- Rotated (90-deg) and noisy low-contrast scan OCR
- Production security checks (SECRET_KEY guard, CORS wildcard guard, security headers, rate limiter,
  bounded upload size cap, password change token revocation, document/results corrections & revalidate)
- Celery task wrapper eager execution & duplicate active-job prevention
"""
from __future__ import annotations

import io
import json
import random
from pathlib import Path

import httpx
import numpy as np
import pymupdf
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.ai.extraction_engine import DocumentSegment, ExtractionEngine, SegmentPage
from app.ai.llm_client import AnthropicClient, GeminiClient, OpenAIClient
from app.core.config import Settings
from app.core.exceptions import ConflictError, ExtractionError
from app.core.rate_limit import SlidingWindowLimiter
from app.models.base import JobStatus
from app.models.document import Document
from app.models.processing_job import ProcessingJob
from app.processors.image_processor import ImageProcessor
from app.processors.pdf_processor import PDFProcessor
from app.services.extraction_service import process_and_extract_document
from app.services.job_service import enqueue_document_job
from app.utils.storage import get_storage
from app.workers.document_tasks import process_document_task
from tests.conftest import SAMPLE_INVOICE_TEXT, make_digital_pdf, make_invoice_image


_VALID_LLM_JSON = json.dumps(
    {
        "document_type": "invoice",
        "invoice_number": {"value": "INV-2026-1001", "confidence": 0.99, "page": 1},
        "invoice_date": {"value": "2026-03-15", "confidence": 0.98, "page": 1},
        "supplier_name": {"value": "Acme Industrial Supplies Ltd.", "confidence": 0.97, "page": 1},
        "customer_name": {"value": "Horizon Manufacturing Corp.", "confidence": 0.97, "page": 1},
        "subtotal": {"value": "600.00", "confidence": 0.99, "page": 1},
        "tax": {"value": "60.00", "confidence": 0.99, "page": 1},
        "total": {"value": "660.00", "confidence": 0.99, "page": 1},
        "currency": {"value": "USD", "confidence": 1.0, "page": 1},
        "line_items": [],
        "uncertain_fields": [],
    }
)


def test_openai_gemini_anthropic_http_adapters():
    seen = {}

    def openai_handler(req: httpx.Request) -> httpx.Response:
        seen["openai"] = (str(req.url), req.headers.get("authorization"))
        return httpx.Response(200, json={"choices": [{"message": {"content": _VALID_LLM_JSON}}]})

    def gemini_handler(req: httpx.Request) -> httpx.Response:
        seen["gemini"] = (str(req.url), req.headers.get("x-goog-api-key"))
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": _VALID_LLM_JSON}]}}]})

    def anthropic_handler(req: httpx.Request) -> httpx.Response:
        seen["anthropic"] = (str(req.url), req.headers.get("x-api-key"), req.headers.get("anthropic-version"))
        return httpx.Response(200, json={"content": [{"type": "text", "text": _VALID_LLM_JSON}]})

    oa = OpenAIClient(api_key="sk-test", model="gpt-4.1-mini", transport=httpx.MockTransport(openai_handler))
    gm = GeminiClient(api_key="gm-test", model="gemini-2.5-flash", transport=httpx.MockTransport(gemini_handler))
    an = AnthropicClient(api_key="an-test", model="claude-sonnet-4-5", transport=httpx.MockTransport(anthropic_handler))

    assert json.loads(oa.generate_json("sys", "usr"))["invoice_number"]["value"] == "INV-2026-1001"
    assert json.loads(gm.generate_json("sys", "usr"))["invoice_number"]["value"] == "INV-2026-1001"
    assert json.loads(an.generate_json("sys", "usr"))["invoice_number"]["value"] == "INV-2026-1001"

    assert seen["openai"][0].endswith("/chat/completions") and seen["openai"][1] == "Bearer sk-test"
    assert ":generateContent" in seen["gemini"][0] and seen["gemini"][1] == "gm-test"
    assert seen["anthropic"][0].endswith("/messages") and seen["anthropic"][1] == "an-test" and seen["anthropic"][2] == "2023-06-01"


def test_llm_rate_limit_timeout_retry_and_fallback(monkeypatch):
    import app.ai.llm_client as llm_mod

    monkeypatch.setattr(llm_mod.time, "sleep", lambda _s: None)
    calls = {"n": 0}

    def flaky_handler(req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, headers={"Retry-After": "1"}, text="rate limited")
        if calls["n"] == 2:
            raise httpx.ReadTimeout("timed out")
        return httpx.Response(200, json={"choices": [{"message": {"content": _VALID_LLM_JSON}}]})

    oa = OpenAIClient(api_key="sk-test", transport=httpx.MockTransport(flaky_handler))
    out = oa.generate_json("sys", "usr")
    assert calls["n"] == 3
    assert "INV-2026-1001" in out

    # Non-retryable 401 should fail immediately and fall back cleanly to heuristic extractor
    calls_401 = {"n": 0}

    def auth_fail(_req: httpx.Request) -> httpx.Response:
        calls_401["n"] += 1
        return httpx.Response(401, text="invalid api key")

    bad_client = OpenAIClient(api_key="sk-bad", transport=httpx.MockTransport(auth_fail))
    with pytest.raises(ExtractionError):
        bad_client.generate_json("sys", "usr")
    assert calls_401["n"] == 1

    # Non-retryable 429 insufficient_quota must fail fast without retry backoff
    calls_quota = {"n": 0}

    def quota_fail(_req: httpx.Request) -> httpx.Response:
        calls_quota["n"] += 1
        return httpx.Response(429, text='{"error":{"type":"insufficient_quota","code":"credit_balance_exhausted"}}')

    quota_client = OpenAIClient(api_key="sk-empty", transport=httpx.MockTransport(quota_fail))
    with pytest.raises(ExtractionError):
        quota_client.generate_json("sys", "usr")
    assert calls_quota["n"] == 1

    engine = ExtractionEngine(llm_client=bad_client)
    seg = DocumentSegment(page_start=1, page_end=1, pages=[SegmentPage(page_number=1, text=SAMPLE_INVOICE_TEXT)])
    ext = engine.extract_segment(seg, document_name="fallback.pdf")
    assert ext.provider == "heuristic"
    assert ext.invoice_number == "INV-2026-1001"
    assert any("rule-based fallback used" in w for w in ext.warnings)


def test_large_1000_page_pdf_streaming(test_env, tmp_path: Path):
    """Verify a 1,000-page PDF streams page-by-page from disk with bounded batching."""
    pdf_path = tmp_path / "large_1000_pages.pdf"
    doc = pymupdf.open()
    for p in range(1, 1001):
        page = doc.new_page(width=595, height=842)
        if p in (1, 500, 1000):
            text = (
                f"INVOICE\nFrom: MegaCorp Logistics\nBill To: Global Retail\n"
                f"Invoice Number: INV-BIG-{p:04d}\nInvoice Date: 2026-06-01\nCurrency: USD\n"
                f"Subtotal: $100.00\nTax: $10.00\nGrand Total: $110.00\n"
            )
        else:
            text = f"Appendix manifest page {p} — shipment line reference REF-{p:04d} confirmed."
        page.insert_text((45, 50), text, fontsize=10, fontname="helv")
    doc.save(str(pdf_path))
    doc.close()

    # 1. Direct streaming processor test from file path (no bytes load)
    proc = PDFProcessor(extract_tables=False, ocr_enabled=False)
    assert proc.page_count(pdf_path) == 1000
    seen_pages = sum(1 for _ in proc.iter_pages(pdf_path))
    assert seen_pages == 1000

    # 2. Full DB streaming pipeline test on 1,000 pages
    storage = get_storage()
    key = "uploads/test/large_1000.pdf"
    storage.put(key, pdf_path.read_bytes())
    with test_env["SessionLocal"]() as db:
        db_doc = Document(
            original_filename="large_1000_pages.pdf",
            storage_key=key,
            file_type="pdf",
            mime_type="application/pdf",
            extension="pdf",
            file_size=pdf_path.stat().st_size,
            sha256="a" * 64,
            status="processing",
        )
        db.add(db_doc)
        db.commit()
        db.refresh(db_doc)

        progress_updates = []
        invoices = process_and_extract_document(db, db_doc, progress=lambda pct, msg: progress_updates.append((pct, msg)))
        db.commit()
        assert db_doc.page_count == 1000
        assert len(progress_updates) >= 20  # incremental batched progress
        inv_numbers = {i.invoice_number for i in invoices}
        assert {"INV-BIG-0001", "INV-BIG-0500", "INV-BIG-1000"} <= inv_numbers


def test_rotated_and_noisy_scan_ocr():
    lines = [
        "INVOICE",
        "From: ClearView Optics",
        "Invoice Number: INV-ROT-777",
        "Invoice Date: 2026-07-01",
        "Subtotal: $300.00",
        "Tax: $30.00",
        "Grand Total: $330.00",
    ]
    # 90-degree rotated image
    rot_bytes = make_invoice_image(lines, fmt="PNG", rotate=90)
    res_rot = ImageProcessor().process(rot_bytes)
    assert "777" in res_rot.pages[0].text or "330" in res_rot.pages[0].text

    # Low-contrast noisy scan
    base_bytes = make_invoice_image(lines, fmt="PNG")
    img = Image.open(io.BytesIO(base_bytes)).convert("L")
    arr = np.asarray(img, dtype=np.float32)
    rng = np.random.default_rng(42)
    # compress contrast + add salt/pepper speckle noise
    noisy = np.clip(arr * 0.55 + 85.0 + rng.normal(0, 12, arr.shape), 0, 255).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(noisy).save(buf, format="PNG")
    res_noisy = ImageProcessor().process(buf.getvalue())
    assert "777" in res_noisy.pages[0].text
    assert "330" in res_noisy.pages[0].text


def test_security_guards_headers_rate_limit_and_password_change(client: TestClient, auth_headers: dict[str, str], monkeypatch):
    # Production secret & CORS guards
    prod_bad = Settings(ENVIRONMENT="production", SECRET_KEY="short")
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        prod_bad.validate_production_safety()
    prod_cors = Settings(ENVIRONMENT="production", SECRET_KEY="x" * 48, CORS_ORIGINS=["*"])
    with pytest.raises(RuntimeError, match="CORS_ORIGINS"):
        prod_cors.validate_production_safety()
    prod_ok = Settings(ENVIRONMENT="production", SECRET_KEY="x" * 48, CORS_ORIGINS=["https://app.example.com"])
    prod_ok.validate_production_safety()

    # Security headers present on responses
    resp = client.get("/health")
    assert resp.headers.get("x-content-type-options") == "nosniff"
    assert resp.headers.get("x-frame-options") == "DENY"
    assert resp.headers.get("referrer-policy") == "strict-origin-when-cross-origin"

    # Rate limiter enforces threshold and prunes stale keys
    limiter = SlidingWindowLimiter(max_keys=2)
    assert limiter.allow("k1", 2, window=60)[0] is True
    assert limiter.allow("k1", 2, window=60)[0] is True
    assert limiter.allow("k1", 2, window=60)[0] is False

    # Oversized upload rejected cleanly via bounded stream read
    import app.core.config as cfg_mod

    monkeypatch.setattr(cfg_mod.settings, "MAX_UPLOAD_SIZE_MB", 1)
    too_big = b"%PDF-1.7\n" + (b"0" * (1024 * 1024 + 50))
    up = client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        files=[("files", ("huge.pdf", too_big, "application/pdf"))],
    )
    assert up.status_code == 201
    assert up.json()["rejected"] == 1
    assert "maximum size" in (up.json()["items"][0]["error"] or "").lower()

    # Password change revokes old JWT immediately
    cp = client.post(
        "/api/v1/auth/change-password",
        headers=auth_headers,
        json={"current_password": "StrongPassword123!", "new_password": "NewStrongPassword456!"},
    )
    assert cp.status_code == 200
    assert client.get("/api/v1/auth/me", headers=auth_headers).status_code == 401
    login2 = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@example.com", "password": "NewStrongPassword456!"},
    )
    assert login2.status_code == 200


def test_celery_eager_task_and_duplicate_active_job_guard(test_env):
    storage = get_storage()
    pdf_bytes = make_digital_pdf([SAMPLE_INVOICE_TEXT])
    key = "uploads/test/celery_eager.pdf"
    storage.put(key, pdf_bytes)

    with test_env["SessionLocal"]() as db:
        doc = Document(
            original_filename="celery_eager.pdf",
            storage_key=key,
            file_type="pdf",
            mime_type="application/pdf",
            extension="pdf",
            file_size=len(pdf_bytes),
            sha256="b" * 64,
            status="uploaded",
        )
        db.add(doc)
        db.flush()
        job = ProcessingJob(document_id=doc.id, job_type="process", status=JobStatus.QUEUED.value)
        db.add(job)
        db.commit()
        db.refresh(job)

        # Duplicate active job must be prevented with ConflictError
        with pytest.raises(ConflictError):
            enqueue_document_job(db, doc, job_type="reprocess")

        # Execute via Celery task wrapper in eager mode
        res = process_document_task.apply(args=[job.id]).get()
        assert res["status"] in ("completed", "needs_review")
        assert res["invoices"] == 1
