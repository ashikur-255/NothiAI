# NothiAI — Browser Acceptance Test Report (Playwright)

**Executed At (UTC)**: `2026-12-23T09:37:48Z`  
**Git Commit Base**: `07b91cf`  
**Browser Engine**: Playwright `1.66.1` driving headless Microsoft Edge (`chromium`, `1440×960`)  
**Live Stack Tested**: Next.js `16.5.3` (`http://localhost:3000`) + FastAPI (`http://127.0.0.1:8000`) + PostgreSQL `19.0` + `RapidOCR`  
**Reproducible Script**: [scripts/browser_acceptance_test.py](../scripts/browser_acceptance_test.py)  
**Raw Measured Output**: [docs/acceptance-screenshots/results.json](acceptance-screenshots/results.json)

---

## 1. Execution Summary

| Metric | Measured Result |
|---|---|
| **Total Browser Scenarios** | **11** |
| **Passed** | **11 / 11 (100%)** |
| **Failed** | **0** |
| **File Formats Uploaded & Verified Live** | **All 8** (`PDF`, `Scanned PDF`, `JPG`, `PNG`, `TIFF`, `XLSX`, `XLS`, `CSV`) + `Corrupted PDF` negative test |
| **Uncaught Page Errors** | **0** |
| **Browser Console Errors** | **1** (`Failed to load resource: net::ERR_FILE_NOT_FOUND` on revoked in-memory object URL when toggling Visual → Original OCR Text tab; benign, no user-facing impact) |
| **Total Suite Duration** | **43 seconds** |

---

## 2. Scenario-by-Scenario Results & Genuine Screenshots

| # | Test Scenario | Status | Measured Verification Details | Screenshot |
|---:|---|:---:|---|---|
| 01 | **Authentication & Dashboard Navigation** | **PASS** | Signed in via `/login`, verified NothiAI brand/title, live PostgreSQL dashboard KPIs, RBAC matrix on `/settings`, and navigation across `/documents`, `/invoices`, `/analytics`, `/settings`. | [01_dashboard.png](acceptance-screenshots/01_dashboard.png) |
| 02 | **All 8 File Formats Upload** | **PASS** | Uploaded 8 fresh files in one batch (`PDF`, `Scanned PDF`, `JPG`, `PNG`, `TIFF`, `XLSX`, `XLS`, `CSV`). Verified `Queued: 8`, live worker completion, and `0` failures. | [02_upload_all_8_formats.png](acceptance-screenshots/02_upload_all_8_formats.png) |
| 03 | **Document Extraction & Original PDF Preview** | **PASS** | Inspected Doc #8 (`03_scanned_invoice_NST-2026-204.pdf`); verified `Original Source` badge, rendered high-DPI PDF preview (`1191px` wide), and extracted `NST-2026-204` fields. | [03_document_extraction_pdf_preview.png](acceptance-screenshots/03_document_extraction_pdf_preview.png) |
| 04 | **OCR Result & Raw Text Traceability** | **PASS** | Reprocessed Doc #9 (`02_scanned_invoice_NST-2026-204.png`) via live polling (0 stale-ID `404`s), switched to `Original OCR Text` tab, verified `99.2%` confidence and preserved raw text (`NST-2026-204`, 3 line items, `195.00`). | [04_ocr_result.png](acceptance-screenshots/04_ocr_result.png) |
| 05 | **Review/Edit & Live Financial Recalculation** | **PASS** | Verified live `Qty × Unit Price` (`3 × 40.00 = 120.00 → Subtotal 245.00 / Total 264.50`), `+ Add Line` (`Mouse 2 × 25 = 50 → 295.00 / 314.50`), remove line, `Tax + Charges − Discount` (`195 + 20 + 10 − 5 = 220.00`), and exact `NST-2026-204` reconciliation (`195.00 / 19.50 / 214.50`). | [05_review_edit_recalc.png](acceptance-screenshots/05_review_edit_recalc.png) |
| 06 | **Persistence, Original Preservation & Corrected PDF Export** | **PASS** | Saved to PostgreSQL 19, reloaded page, confirmed 3 lines & `$195.00 / $19.50 / $214.50`, downloaded valid branded `NST-2026-204_updated.pdf` (`106,156 B`, parsed & verified via PyMuPDF), and verified original PNG `SHA-256` (`d923fe99b727...`) unchanged. | [06_corrected_invoice_pdf_download.png](acceptance-screenshots/06_corrected_invoice_pdf_download.png) |
| 07 | **JSON & CSV Export + Correction History** | **PASS** | Verified `Correction History` diff (`NothiAl Demo Company → NothiAI Demo Company`), downloaded & parsed `NST-2026-204_corrected.json` (`original_source_immutable: true`) and `NST-2026-204_corrected.csv`. | [07_export_json_csv_history.png](acceptance-screenshots/07_export_json_csv_history.png) |
| 08 | **Validation Queue & Duplicate Detection** | **PASS** | Inspected `/validation`; verified active `DUPLICATE_INVOICE` warnings preserved with zero math errors (`SUBTOTAL_MISMATCH` / `TOTAL_MISMATCH` cleared) on `NST-2026-204`. | [08_validation_duplicates.png](acceptance-screenshots/08_validation_duplicates.png) |
| 09 | **Keyword & Semantic Search** | **PASS** | Verified Keyword search (`NST-2026-204`) and Semantic search (`wireless keyboard laptop stand usb hub`) on `/search` returned matching records with `$214.50`. | [09_search_keyword_semantic.png](acceptance-screenshots/09_search_keyword_semantic.png) |
| 10 | **Cross-Document Verification (PDF-to-Excel)** | **PASS** | Compared Doc #8 (`03_scanned_invoice_NST-2026-204.pdf`) vs `sub_ledger_153706.xlsx` on `/verification`; achieved **100% Field Match Score** (`PDF TO EXCEL`, `Matched: 1, Mismatched: 0, Missing: 0`). | [10_cross_verification.png](acceptance-screenshots/10_cross_verification.png) |
| 11 | **Corrupted-File Rejection & Job Retry Recovery** | **PASS** | Uploaded truncated corrupted PDF (`Rejected: 1`, safe handling) and executed live `Retry` from `/jobs` console, verifying new job reached `100%`. | [11_jobs_recovery.png](acceptance-screenshots/11_jobs_recovery.png) |

---

## 3. Captured Application Screenshots

- ![Dashboard](acceptance-screenshots/01_dashboard.png)
- ![All 8 Formats Upload](acceptance-screenshots/02_upload_all_8_formats.png)
- ![Document Extraction & Original PDF Preview](acceptance-screenshots/03_document_extraction_pdf_preview.png)
- ![OCR Result](acceptance-screenshots/04_ocr_result.png)
- ![Review & Edit + Live Recalculation](acceptance-screenshots/05_review_edit_recalc.png)
- ![Corrected Invoice PDF Download](acceptance-screenshots/06_corrected_invoice_pdf_download.png)
- ![JSON/CSV Export & Correction History](acceptance-screenshots/07_export_json_csv_history.png)
- ![Validation & Duplicate Detection](acceptance-screenshots/08_validation_duplicates.png)
- ![Keyword & Semantic Search](acceptance-screenshots/09_search_keyword_semantic.png)
- ![Cross-Document Verification](acceptance-screenshots/10_cross_verification.png)
- ![Processing Jobs & Recovery](acceptance-screenshots/11_jobs_recovery.png)
