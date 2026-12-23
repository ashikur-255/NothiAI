# Evaluation & Performance Benchmark Report

**Measured on:** `2026-12-23T05:15:07.525574+00:00`  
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
| **Average Processing Time** | Mean across 12 benchmark docs | **596.2 ms** |
| **Median Processing Time** | P50 across 12 benchmark docs | **23.5 ms** |
| **P95 Processing Time** | 95th percentile across 12 docs | **1702.0 ms** |
| **OCR Processing Time** | 4 scanned PDF / image docs | **avg 1733.8 ms** (total 6935 ms) |
| **Large 1,000-Page PDF Streaming** | 1000 pages (413.5 KB), disk-streamed | **733 ms** (1364.3 pages/sec) |
| **Cross-Verification Accuracy** | 6 / 6 labeled PDF/Excel scenarios | **100.0%** |

## 2. Per-Document Breakdown

| Document | Format | OCR | Status | Elapsed (ms) | Fields Matched | Accuracy | Notes |
| --- | --- | --- | --- | ---: | ---: | ---: | --- |
| `digital_invoice_standard.pdf` | pdf | No | processed | 157 | 8/8 | 100.0% | Clean |
| `digital_invoice_eur_discount.pdf` | pdf | No | processed | 0 | 8/8 | 100.0% | Clean |
| `digital_multipage_2_invoices.pdf` | pdf | No | processed | 15 | 16/16 | 100.0% | Clean |
| `digital_sparse_missing_fields.pdf` | pdf | No | processed | 0 | 8/8 | 100.0% | Clean |
| `scanned_ocr_invoice_1.pdf` | pdf | Yes | processed | 2734 | 7/8 | 87.5% | customer_name: expected='Meridian Retail Ltd', got=None |
| `scanned_ocr_invoice_2.pdf` | pdf | Yes | processed | 1702 | 7/8 | 87.5% | customer_name: expected='Coastal Fisheries', got=None |
| `image_invoice_png.png` | image | Yes | processed | 1358 | 8/8 | 100.0% | Clean |
| `image_invoice_jpeg.jpg` | image | Yes | processed | 1141 | 8/8 | 100.0% | Clean |
| `ledger_invoices.xlsx` | excel | No | processed | 31 | 16/16 | 100.0% | Clean |
| `ledger_invoices.csv` | csv | No | processed | 0 | 16/16 | 100.0% | Clean |
| `corrupted_file.pdf` | pdf | No | rejected (corrupted_file) | 0 | — | N/A (expected reject) | Clean |
| `encrypted_file.pdf` | pdf | No | rejected (encrypted_pdf) | 16 | — | N/A (expected reject) | Clean |

## 3. Dataset, Methodology & Limitations

- **Dataset size:** 12 labeled documents (10 valid documents across digital PDF, scanned PDF, PNG, JPEG, XLSX, CSV + 2 negative integrity tests), plus a 1,000-page streaming PDF benchmark and 6 labeled cross-verification scenarios.
- **Evaluated fields:** 8 core invoice fields (`invoice_number`, `invoice_date`, `supplier_name`, `customer_name`, `subtotal`, `tax`, `total`, `currency`) across 13 invoices (104 total evaluations).
- **Limitations:** Synthetic clean documents yield higher accuracy under the heuristic extractor than heavily degraded handwritten/multi-column real-world scans; enabling an LLM provider (`LLM_PROVIDER` + `LLM_API_KEY`) is strongly recommended for heterogeneous vendor layouts.
- **Live LLM Disclosure:** No external LLM API key was configured during this run; all 3 provider adapters (OpenAI, Gemini, Anthropic), retry logic, and grounding were verified via HTTP transport mocks in `tests/test_production_readiness.py`.
