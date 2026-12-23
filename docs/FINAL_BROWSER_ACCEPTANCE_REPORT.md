# NothiAI — Final Browser Acceptance Test Report

**Application**: NothiAI — Smarter Documents. Faster Decisions.  
**Test Execution Date**: 2026-12-23 (UTC `2026-12-23T09:04:13Z`)  
**Baseline Commit Tested**: `9d2ac4b` (+ 1 real bug fix discovered & resolved prior to final sign-off; see Section 2)  
**Test Runner**: Playwright `1.66.1` driving headless Microsoft Edge (`chromium`, `1440×960`)  
**Target Stack (Live)**:
- Frontend: Next.js `16.5.3` (Turbopack) at `http://localhost:3000`
- Backend: FastAPI + Uvicorn at `http://127.0.0.1:8000`
- Database: PostgreSQL `19.0` (`ai_document_intelligence`)
- OCR Engine: `RapidOCR` (ONNX)
- Extraction Engine: OpenAI client configured with deterministic `rules-v1` fallback (OpenAI key currently reports `429 insufficient_quota`, handled via fail-fast fallback)

---

## 1. Executive Summary

| Metric | Measured Result |
|---|---|
| **Total Browser Acceptance Cases** | **13** |
| **Passed** | **13 (100%)** |
| **Failed** | **0** |
| **Browser Console Errors** | **0** |
| **Uncaught Page Errors** | **0** |
| **Total Suite Runtime** | **33 seconds** |
| **Reproducible Test Script** | `scripts/browser_acceptance_test.py` |
| **Machine-Readable Results** | `docs/acceptance-screenshots/results.json` |

---

## 2. Real Bug Discovered & Fixed Before Final Run

During pre-acceptance inspection of Document #9 (`02_scanned_invoice_NST-2026-204.png`), a real race-condition bug was reproduced in the browser:

- **Symptom**: Clicking **Reprocess** on `/documents/9` and then clicking **Review & Edit → Save Corrections** returned `404 Invoice not found`.
- **Root Cause**: `POST /api/v1/documents/{id}/reprocess` enqueues an asynchronous background worker that replaces the document's derived `invoices` rows (~3s later). Previously, `DocumentDetailPage.handleReprocess()` immediately called `load()` before the worker finished and did not poll `/documents/{id}/status`, leaving a stale `invoice.id` in React state after the worker deleted it and inserted the new invoice row.
- **Fix Applied**:
  - Added automatic live status polling on `frontend/src/app/(dashboard)/documents/[id]/page.tsx` whenever document/job status is active (`uploaded`, `queued`, `processing`, `validating`), disabling inline editing until the new invoice IDs are loaded and automatically refreshing the page on completion.
  - Added stale-invoice `404` recovery (`onStaleInvoice`) and accessible `aria-label` attributes to `frontend/src/components/invoices/invoice-editor.tsx`.
- **Verification**: Directly verified in **Test #04** (`Reprocessed Doc #9 cleanly with live polling — 0 stale-ID 404s`) and **Test #08** (save + full page reload persistence).

---

## 3. Detailed Acceptance Test Results (13 / 13 PASS)

| # | Test Case | Status | Measured Evidence | Screenshot |
|---:|---|:---:|---|---|
| 01 | **Login and navigation** | **PASS** | Signed in as Admin (`admin@nothiai.com.bd`), verified `NothiAI` title, dashboard KPI cards, and navigation across `/documents`, `/invoices`, `/validation`, `/analytics`, `/settings` with 0 console/page errors. | [01_login_dashboard.png](acceptance-screenshots/01_login_dashboard.png) |
| 02 | **Upload digital PDF, scanned PDF, PNG, Excel and CSV** | **PASS** | Uploaded 5 fresh files in one batch (`uat_digital_150342.pdf`, `uat_scanned_150342.pdf`, `uat_receipt_150342.png`, `uat_ledger_150342.xlsx`, `uat_export_150342.csv`). Verified `Queued: 5`, live polling completion, and 0 failures. | [02_upload_all_formats.png](acceptance-screenshots/02_upload_all_formats.png) |
| 03 | **Document details and original PDF preview** | **PASS** | Opened Doc #8 (`03_scanned_invoice_NST-2026-204.pdf`). Verified immutable `Original Source` badge, rendered high-DPI PDF page image (`1191px` natural width), and extracted `NST-2026-204` fields (`$195.00 / $19.50 / $214.50`, 3 lines). | [03_document_details_original_pdf_preview.png](acceptance-screenshots/03_document_details_original_pdf_preview.png) |
| 04 | **Review & Edit (`NST-2026-204`)** | **PASS** | Opened Doc #9 (`02_scanned_invoice_NST-2026-204.png`), executed **Reprocess** with live polling to completion (0 stale 404s), and opened inline **Review & Edit** mode (`Edit Mode Active`, Live Decimal Financial Summary). | [04_review_edit_mode.png](acceptance-screenshots/04_review_edit_mode.png) |
| 05 | **Live quantity and unit-price recalculation** | **PASS** | Updated Line 1 (`Wireless Keyboard`) to Qty `3` × Unit Price `40.00` → live Line Total updated to `120.00`, Subtotal auto-synced to `245.00`, Grand Total auto-calculated to `264.50`. | [05_live_qty_price_recalc.png](acceptance-screenshots/05_live_qty_price_recalc.png) |
| 06 | **Add and remove line items** | **PASS** | Clicked `+ Add Line`, entered `Mouse` (`2 × 25.00 = 50.00`) → Subtotal `295.00`, Grand Total `314.50`. Removed line 4 and restored Line 1 (`2 × 35.00 = 70.00`) → 3 lines, Subtotal `195.00`, Grand Total `214.50`. | [06_add_remove_line_items.png](acceptance-screenshots/06_add_remove_line_items.png) |
| 07 | **Tax and grand-total recalculation** | **PASS** | Entered Tax `20.00`, Additional Charges `10.00`, Discount `5.00` → live Grand Total updated to `220.00` (`195.00 + 20.00 + 10.00 − 5.00`). Restored exact `NST-2026-204` values (`195.00 + 19.50 = 214.50`) and corrected Customer to `NothiAI Demo Company`. | [07_tax_charges_discount_recalc.png](acceptance-screenshots/07_tax_charges_discount_recalc.png) |
| 08 | **Save, refresh and verify persistence** | **PASS** | Clicked `Save Corrections`, observed success confirmation, executed full `page.reload()`, and verified PostgreSQL 19 persistence: 3 line items (`Wireless Keyboard`, `USB-C Hub`, `Laptop Stand`), Subtotal `$195.00`, Tax `$19.50`, Grand Total `$214.50`, Customer `NothiAI Demo Company`, no phantom `Mouse`. | [08_saved_persisted_after_reload.png](acceptance-screenshots/08_saved_persisted_after_reload.png) |
| 09 | **Validation alerts refresh** | **PASS** | Verified zero calculation errors (`SUBTOTAL_MISMATCH` and `TOTAL_MISMATCH` absent) while preserving the legitimate `DUPLICATE_INVOICE` warning and clickable `Duplicate Source Document` link to Doc #8 (`03_scanned_invoice_NST-2026-204.pdf`). | [09_validation_alerts_refresh.png](acceptance-screenshots/09_validation_alerts_refresh.png) |
| 10 | **Correction history** | **PASS** | Verified `Correction History` audit panel displays `customer_name` (`NothiAl Demo Company → NothiAI Demo Company`), audit reason (`Playwright UAT reconciliation of NST-2026-204`), user name, and timestamp. | [10_correction_history.png](acceptance-screenshots/10_correction_history.png) |
| 11 | **Keyword and semantic search** | **PASS** | Executed Keyword search for `NST-2026-204` and Semantic search for `wireless keyboard laptop stand usb hub` on `/search`; both returned matching `Northstar Trading Co.` / `NST-2026-204` records with `$214.50`. | [11_search_keyword_semantic.png](acceptance-screenshots/11_search_keyword_semantic.png) |
| 12 | **Cross-document verification** | **PASS** | Executed `PDF TO EXCEL` verification comparing Doc #8 (`03_scanned_invoice_NST-2026-204.pdf`) against `uat_ledger_150342.xlsx` on `/verification`; completed with `100%` Field Match Score (`Matched: 1`, `Mismatched: 0`, `Missing: 0`). | [12_cross_verification.png](acceptance-screenshots/12_cross_verification.png) |
| 13 | **JSON and CSV export** | **PASS** | On `/invoices/33`, downloaded both `NST-2026-204_corrected.json` (verified `original_source_immutable: true`, 3 line items, `195.00 / 19.50 / 214.50 USD`) and `NST-2026-204_corrected.csv` (verified all 3 line items and totals). | [13_export_json_csv.png](acceptance-screenshots/13_export_json_csv.png) |

---

## 4. `NST-2026-204` Final Verified Financial State (PostgreSQL 19)

| Field | Expected | Actual Verified (UI + Export + DB) | Result |
|---|---|---|---|
| Invoice Number | `NST-2026-204` | `NST-2026-204` | **MATCH** |
| Invoice Date | `2026-12-18` | `2026-12-18` | **MATCH** |
| Supplier | `Northstar Trading Co.` | `Northstar Trading Co.` | **MATCH** |
| Customer | `NothiAI Demo Company` | `NothiAI Demo Company` | **MATCH** |
| Currency | `USD` | `USD` | **MATCH** |
| Line Item 1 | `Wireless Keyboard` — `2 × 35.00 = 70.00` | `Wireless Keyboard` — `2 × 35.00 = 70.00` | **MATCH** |
| Line Item 2 | `USB-C Hub` — `1 × 80.00 = 80.00` | `USB-C Hub` — `1 × 80.00 = 80.00` | **MATCH** |
| Line Item 3 | `Laptop Stand` — `1 × 45.00 = 45.00` | `Laptop Stand` — `1 × 45.00 = 45.00` | **MATCH** |
| Line Item Count | **3** | **3** | **MATCH** |
| Subtotal | **195.00 USD** | **195.00 USD** | **MATCH** |
| Tax | **19.50 USD** | **19.50 USD** | **MATCH** |
| Grand Total | **214.50 USD** | **214.50 USD** | **MATCH** |
| Original Uploaded File | Immutable | Byte-identical (`SHA-256: d923fe99b7271f91...`) | **MATCH** |

---

## 5. Screenshot Gallery

- ![01 Login & Dashboard](acceptance-screenshots/01_login_dashboard.png)
- ![02 Multi-Format Upload](acceptance-screenshots/02_upload_all_formats.png)
- ![03 Original PDF Preview](acceptance-screenshots/03_document_details_original_pdf_preview.png)
- ![04 Review & Edit Mode](acceptance-screenshots/04_review_edit_mode.png)
- ![05 Live Qty & Unit Price Recalculation](acceptance-screenshots/05_live_qty_price_recalc.png)
- ![06 Add & Remove Line Items](acceptance-screenshots/06_add_remove_line_items.png)
- ![07 Tax, Charges & Discount Recalculation](acceptance-screenshots/07_tax_charges_discount_recalc.png)
- ![08 Saved & Persisted After Reload](acceptance-screenshots/08_saved_persisted_after_reload.png)
- ![09 Validation Alerts Refresh](acceptance-screenshots/09_validation_alerts_refresh.png)
- ![10 Correction History](acceptance-screenshots/10_correction_history.png)
- ![11 Keyword & Semantic Search](acceptance-screenshots/11_search_keyword_semantic.png)
- ![12 Cross-Document Verification](acceptance-screenshots/12_cross_verification.png)
- ![13 JSON & CSV Export](acceptance-screenshots/13_export_json_csv.png)

---

## 6. Known Environment Notes
- **OpenAI API Credits**: Local `backend/.env` uses an OpenAI key that currently returns `429 insufficient_quota`; the extraction pipeline fails fast without blocking retries and falls back cleanly to the deterministic rule-based extractor (`rules-v1`).
- **Docker Runtime**: Acceptance tests ran directly against local Next.js, FastAPI, and PostgreSQL 19 services on Windows (Docker Desktop daemon was not running).
