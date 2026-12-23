# Evaluation Report — AI-Powered Document Intelligence System

**Measured on:** `2026-12-23T04:56:30.925487+00:00`  
**Extraction Provider:** `heuristic` (`LLM_CONFIGURED=False`)  
**OCR Engine:** `rapidocr`

## 1. Summary Metrics (Actual Measured Results)

| Metric | Formula | Measured Result |
| --- | --- | --- |
| **Field Extraction Accuracy** | `102 / 104 × 100` | **98.08%** |
| **Document Success Rate (Valid Docs)** | `10 / 10 × 100` | **100.0%** |
| **Document Success Rate (All incl. Corrupted)** | `10 / 12 × 100` | **83.33%** |
| **Failure Rate (All incl. Corrupted)** | `2 / 12 × 100` | **16.67%** |
| **Corrupted / Encrypted Detection** | `2 / 2` | **100.0%** |
| **Total Processing Time** | Wall-clock across 12 documents | **7216 ms** (avg 601.3 ms/doc) |

## 2. Per-Document Breakdown

| Document | Format | OCR | Status | Elapsed (ms) | Fields Matched | Accuracy | Notes |
| --- | --- | --- | --- | ---: | ---: | ---: | --- |
| `digital_invoice_standard.pdf` | pdf | No | processed | 109 | 8/8 | 100.0% | Clean |
| `digital_invoice_eur_discount.pdf` | pdf | No | processed | 31 | 8/8 | 100.0% | Clean |
| `digital_multipage_2_invoices.pdf` | pdf | No | processed | 16 | 16/16 | 100.0% | Clean |
| `digital_sparse_missing_fields.pdf` | pdf | No | processed | 0 | 8/8 | 100.0% | Clean |
| `scanned_ocr_invoice_1.pdf` | pdf | Yes | processed | 2577 | 7/8 | 87.5% | customer_name: expected='Meridian Retail Ltd', got=None |
| `scanned_ocr_invoice_2.pdf` | pdf | Yes | processed | 1781 | 7/8 | 87.5% | customer_name: expected='Coastal Fisheries', got=None |
| `image_invoice_png.png` | image | Yes | processed | 1500 | 8/8 | 100.0% | Clean |
| `image_invoice_jpeg.jpg` | image | Yes | processed | 1141 | 8/8 | 100.0% | Clean |
| `ledger_invoices.xlsx` | excel | No | processed | 31 | 16/16 | 100.0% | Clean |
| `ledger_invoices.csv` | csv | No | processed | 0 | 16/16 | 100.0% | Clean |
| `corrupted_file.pdf` | pdf | No | rejected (corrupted_file) | 0 | — | N/A (expected reject) | Clean |
| `encrypted_file.pdf` | pdf | No | rejected (encrypted_pdf) | 30 | — | N/A (expected reject) | Clean |

## 3. Dataset & Methodology

- **Dataset size:** 12 labeled test documents (10 valid business documents across digital PDF, scanned/image-only PDF, PNG, JPEG, XLSX, and CSV, plus 2 negative integrity tests: corrupted PDF and AES-encrypted PDF).
- **Evaluated fields:** 8 core financial fields per invoice (`invoice_number`, `invoice_date`, `supplier_name`, `customer_name`, `subtotal`, `tax`, `total`, `currency`) across 13 labeled invoices (104 total field evaluations).
- **Matching rules:** Monetary fields compared with `Decimal` within ±0.02; invoice numbers and company names compared after deterministic normalization; missing ground-truth fields must remain `null` (invented values fail).
- **Reproducibility:** Run `backend/.venv/Scripts/python.exe scripts/evaluate_accuracy.py` to regenerate this report against either the heuristic extractor or any configured LLM (`LLM_PROVIDER=openai|gemini|anthropic`).

## 4. Limitations & Disclosure

- **Synthetic benchmark vs. noisy real-world scans:** The benchmark uses programmatically rendered clean fonts, tables, and spreadsheets. Real-world invoices with handwritten notes, stamps, heavy skew, multi-column nested layouts, or unusual wording will show lower accuracy under the deterministic rule-based extractor and benefit substantially from enabling an LLM provider (`LLM_PROVIDER` + `LLM_API_KEY`).
- **Local OCR engine:** This run used `rapidocr` (PaddleOCR models on ONNX Runtime) because native Tesseract is not installed on the local development host. The production Docker image includes `tesseract-ocr` as well.
- **LLM integration status:** The provider-agnostic OpenAI/Gemini/Anthropic HTTP client, Pydantic strict validation, retry-with-feedback loop, and anti-hallucination grounding are fully implemented and unit-tested with mocked HTTP/LLM responses (`tests/test_extraction.py`), but live external LLM API calls were not executed because no API key was provided.
