# Evaluation & Performance Benchmark Report

**Measured on:** `2026-12-23T09:38:15.469078+00:00`  
**Extraction Provider:** `heuristic` (`LLM_CONFIGURED=False`)  
**OCR Engine:** `rapidocr`

## 1. Summary Metrics (Actual Measured Results)

| Metric | Formula / Scope | Measured Result |
| --- | --- | --- |
| **Field Extraction Accuracy** | `102 / 104 × 100` | **98.08%** |
| **Document Success Rate (Valid Docs)** | `10 / 10 × 100` | **100.0%** |
| **Document Success Rate (All incl. Corrupted)** | `10 / 12 × 100` | **83.33%** |
| **Failure Rate (All incl. Corrupted)** | `2 / 12 × 100` | **16.67%** |
| **Corrupted / Encrypted Detection** | `2 / 2` | **100.0%** |
| **Average Processing Time** | Mean across 12 benchmark docs | **614.4 ms** |
| **Median Processing Time** | P50 across 12 benchmark docs | **31.0 ms** |
| **P95 Processing Time** | 95th percentile across 12 docs | **1718.0 ms** |
| **OCR Processing Time** | 4 scanned PDF / image docs | **avg 1789 ms** (total 7156 ms) |
| **Large 1,000-Page PDF Streaming** | 1000 pages (413.5 KB), disk-streamed | **656 ms** (1524.4 pages/sec) |
| **Cross-Verification Accuracy** | 6 / 6 labeled PDF/Excel scenarios | **100.0%** |

## 2. Per-Document Breakdown

| Document | Format | OCR | Status | Elapsed (ms) | Fields Matched | Accuracy | Notes |
| --- | --- | --- | --- | ---: | ---: | ---: | --- |
| `digital_invoice_standard.pdf` | pdf | No | processed | 125 | 8/8 | 100.0% | Clean |
| `digital_invoice_eur_discount.pdf` | pdf | No | processed | 16 | 8/8 | 100.0% | Clean |
| `digital_multipage_2_invoices.pdf` | pdf | No | processed | 15 | 16/16 | 100.0% | Clean |
| `digital_sparse_missing_fields.pdf` | pdf | No | processed | 0 | 8/8 | 100.0% | Clean |
| `scanned_ocr_invoice_1.pdf` | pdf | Yes | processed | 2750 | 7/8 | 87.5% | customer_name: expected='Meridian Retail Ltd', got=None |
| `scanned_ocr_invoice_2.pdf` | pdf | Yes | processed | 1718 | 7/8 | 87.5% | customer_name: expected='Coastal Fisheries', got=None |
| `image_invoice_png.png` | image | Yes | processed | 1438 | 8/8 | 100.0% | Clean |
| `image_invoice_jpeg.jpg` | image | Yes | processed | 1250 | 8/8 | 100.0% | Clean |
| `ledger_invoices.xlsx` | excel | No | processed | 15 | 16/16 | 100.0% | Clean |
| `ledger_invoices.csv` | csv | No | processed | 0 | 16/16 | 100.0% | Clean |
| `corrupted_file.pdf` | pdf | No | rejected (corrupted_file) | 0 | — | N/A (expected reject) | Clean |
| `encrypted_file.pdf` | pdf | No | rejected (encrypted_pdf) | 46 | — | N/A (expected reject) | Clean |

## 3. Extraction Mode Distinction (Live AI vs. Mocked AI vs. Heuristic Fallback)

| Mode | Status in This Submission | What Was Actually Verified |
|---|---|---|
| **Live AI (`OpenAI`)** | **Configured, Quota Exhausted (`429`)** | Live HTTPS calls to OpenAI reached the API cleanly and returned `429 insufficient_quota` (`You have no credits remaining`). Verified fail-fast error handling (no slow retry stall) and graceful fallback to `rules-v1`. Live LLM extraction accuracy is **unmeasured** until API billing credits are added. |
| **Mocked AI (`OpenAI`, `Gemini`, `Anthropic`)** | **Verified (`PASS`)** | All 3 HTTPS adapters (endpoints, auth headers, JSON schema parsing), `429 Retry-After` backoff, timeout retries, `401`/`insufficient_quota` fail-fast, phantom line-item rejection (`Mouse` dropped), and suspicious OCR subtotal flagging (`1905.00` vs `195.00`) verified via `httpx.MockTransport` in `backend/tests/test_production_readiness.py` and `backend/tests/test_extraction_and_review_fixes.py`. |
| **Heuristic Fallback (`rules-v1` + `RapidOCR`)** | **Measured Live (`98.08%`)** | All accuracy, latency, OCR, and 1,000-page streaming numbers in Sections 1–2 above were measured directly on this deterministic extractor (`102 / 104` fields, `100%` valid document success, `614.4 ms` avg / `31.0 ms` median / `1,718.0 ms` P95). |

## 4. Dataset, Methodology & Limitations

- **Dataset size:** 12 labeled documents (10 valid documents across digital PDF, scanned PDF, PNG, JPEG, XLSX, CSV + 2 negative integrity tests), plus a 1,000-page streaming PDF benchmark and 6 labeled cross-verification scenarios.
- **Evaluated fields:** 8 core invoice fields (`invoice_number`, `invoice_date`, `supplier_name`, `customer_name`, `subtotal`, `tax`, `total`, `currency`) across 13 invoices (104 total evaluations).
- **Limitations:** Synthetic clean documents yield higher accuracy under the heuristic extractor than heavily degraded handwritten/multi-column real-world scans; enabling an LLM provider (`LLM_PROVIDER` + `LLM_API_KEY`) is strongly recommended for heterogeneous vendor layouts.
- **Live LLM Disclosure:** No external LLM API key was configured during this run; all 3 provider adapters (OpenAI, Gemini, Anthropic), retry logic, and grounding were verified via HTTP transport mocks in `tests/test_production_readiness.py`.
