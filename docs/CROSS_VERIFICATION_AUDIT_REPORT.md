# NothiAI — Cross-Document Verification Audit & Bug Fix Report

**Audit Date**: 2026-12-23  
**Project**: NothiAI — AI-Powered Document Intelligence System (`C:\Projects\ai-document-intelligence`)  
**Stack Verified**: FastAPI + SQLAlchemy 2.0 + PostgreSQL `19.0` + Next.js `16.5.3` + Playwright `1.66.1`

---

## 1. Root Causes Identified

1. **Silent Comparison Mode Mismatch & Missing Spreadsheet Modes**
   - In `backend/app/schemas/invoice.py` and `backend/app/services/verification_service.py`, `VerificationCreate` only supported `auto`, `pdf_to_pdf`, and `pdf_to_excel`, and `run_verification()` stored any non-`auto` `verification_type` verbatim without checking `src_doc.file_type` and `tgt_doc.file_type`.
   - As a result, comparing `sub_export_153706.csv (CSV)` against `sub_ledger_153706.xlsx (EXCEL)` with `PDF to PDF` selected silently executed and persisted **`Mode: PDF TO PDF`**, and dedicated modes (`PDF to CSV`, `Excel to Excel`, `CSV to Excel`, `Excel to CSV`, `CSV to CSV`) did not exist.
2. **Summary Badge vs. Detail Table Count Discrepancy (`Missing: 1` vs. 3 Missing Rows)**
   - In `backend/app/engines/verification_engine.py`, `summary` tracked `missing_in_target` (`1`) and `target_only` (`2`) separately without a canonical `missing_count` (`3`) derived from `scope == "record"` rows.
   - `frontend/src/app/(dashboard)/verification/page.tsx` rendered `Missing: {active.summary.missing_in_target ?? 0}` (`1`), while the detail table rendered all **3** missing record rows (`1` missing in target + `2` present only in target).
3. **Missing Financial Fields & Cross-Currency Monetary Comparison Risk**
   - `RecordView` and `_records_for_document` omitted `discount` and `other_charges` (additional charges).
   - Monetary amounts were compared numerically even when `source.currency != target.currency` without an explicit conversion policy.
4. **Duplicate Invoice Identifier Pairing & False-Merge Guard**
   - When an invoice identifier appeared multiple times in a document, first-come greedy iteration could pair a duplicate with the wrong amount instead of optimal affinity pairing; additionally, fallback amount/supplier matching needed a strict guard so two records with distinct non-empty invoice numbers are never merged.
5. **Missing `Partial Match` & `Error` Report Statuses + Duplicate UI Handler**
   - Reports with mixed matched + missing records lacked a `partial_match` status, empty-document comparisons lacked an `error` status with clear explanation, and `verification/page.tsx` had duplicate `handleDeleteReport` declarations inside `.map()` loops.

---

## 2. Files Changed

- **[backend/app/services/verification_service.py](../backend/app/services/verification_service.py)**:
  - Added `SUPPORTED_MODES` & `resolve_verification_mode()` covering `pdf_to_pdf`, `pdf_to_excel`, `pdf_to_csv`, `excel_to_excel`, `csv_to_excel`, `excel_to_csv`, `csv_to_csv`, `excel_to_pdf`, and `csv_to_pdf`.
  - Enforced strict HTTP `422` validation whenever a requested mode is unsupported or disagrees with the actual source/target file types (never silently falls back to another mode).
  - Populated `discount` and `other_charges` in `_records_for_document()`.
- **[backend/app/engines/verification_engine.py](../backend/app/engines/verification_engine.py)**:
  - Added full header comparison for `discount` and `other_charges` plus line-item `description`, `quantity`, `unit_price`, and `line_total` with `Decimal` tolerances.
  - Added strict currency-mismatch protection: cross-currency monetary values are flagged `mismatch` with `"Cannot compare monetary values across different currencies (...) without a conversion policy"`.
  - Added affinity-ranked bipartite pairing for duplicate invoice identifiers and strict anti-merge protection for distinct invoice numbers.
  - Computed canonical summary counts directly from `scope == "record"` rows (`matched_count`, `mismatched_count`, `missing_count = missing_in_target + missing_in_source`, `total_records`), plus explicit `field_match_score` (`score_basis: "field"`) and `record_match_score`.
  - Added `partial_match` and `error` report statuses (never reporting `match` when records are missing or empty).
- **[backend/app/schemas/invoice.py](../backend/app/schemas/invoice.py)**:
  - Allowed all supported mode identifiers to reach `resolve_verification_mode()` for actionable HTTP `422` errors.
- **[frontend/src/app/(dashboard)/verification/page.tsx](../frontend/src/app/(dashboard)/verification/page.tsx)** & **[frontend/src/components/ui/status-badge.tsx](../frontend/src/components/ui/status-badge.tsx)**:
  - Added all comparison modes with live `Auto-detect (<Detected Mode>)` preview and instant mismatch warning.
  - Fixed canonical summary badges (`Matched`, `Mismatched`, `Missing (X tgt / Y src)`), added `Partial Match` badge, displayed both `Field Match Score` and `Record Match`, displayed `Error` explanations, preserved historical reports read-only without mutating old DB rows, and cleaned up duplicated `handleDeleteReport` helpers.
- **[backend/tests/test_verification.py](../backend/tests/test_verification.py)** & **[backend/tests/test_api.py](../backend/tests/test_api.py)**:
  - Added all 15 required automated verification test scenarios + canonical count invariant assertions.

---

## 3. Automated & Build Verification Results

| Verification Check | Command | Actual Result |
|---|---|---|
| **Backend Pytest (Full Suite)** | `.venv\Scripts\pytest.exe -q` | **48 passed, 0 failed** (`27.48s`) — includes all 15 new cross-verification scenarios |
| **Frontend TypeScript Check** | `npm run typecheck` | **Passed** (`0` errors) |
| **Frontend Production Build** | `npm run build` | **Passed** (`15/15` routes compiled & optimized) |
| **Live PostgreSQL 19 + Playwright Browser Verification** | `verify_cross_verification_live.py` | **5 / 5 live browser scenarios PASS** |

---

## 4. Actual Live PostgreSQL 19 + Browser Verification Results

| Scenario | Source vs. Target | Mode | Status | Matched | Mismatched | Missing (Tgt / Src) | Field Score | Record Match | Screenshot |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| **1. Mode Mismatch Rejection** | `sub_export_153706.csv` vs `sub_ledger_153706.xlsx` | `PDF to PDF` *(invalid)* | **HTTP 422 Rejected** | — | — | — | — | — | [01_mode_mismatch_rejected.png](verification-screenshots/01_mode_mismatch_rejected.png) |
| **2. Screenshot Bug Re-run (Fixed)** | `sub_export_153706.csv` vs `sub_ledger_153706.xlsx` | `CSV TO EXCEL` | **Missing** | 0 | 0 | **3** (`1 / 2`) | 0% | 0/3 (0%) | [02_csv_to_excel_missing_counts_fixed.png](verification-screenshots/02_csv_to_excel_missing_counts_fixed.png) |
| **3. Digital PDF vs. Master Excel** | `01_digital_invoice_NT-2026-1001.pdf` vs `06_master_ledger_NT_NST_RBC.xlsx` | `PDF TO EXCEL` | **Partial Match** | **1** (`NT-2026-1001`) | 0 | 2 (`0 / 2`) | 100% | 1/3 (33.3%) | [03_pdf_to_excel_nt2026_1001.png](verification-screenshots/03_pdf_to_excel_nt2026_1001.png) |
| **4. Scanned PDF vs. Master Excel** | `03_scanned_invoice_NST-2026-204.pdf` vs `06_master_ledger_NT_NST_RBC.xlsx` | `PDF TO EXCEL` | **Partial Match** | **1** (`NST-2026-204`) | 0 | 2 (`0 / 2`) | 100% | 1/3 (33.3%) | [04_pdf_to_excel_nst2026_204.png](verification-screenshots/04_pdf_to_excel_nst2026_204.png) |
| **5. CSV Ledger vs. Master Excel (All 3 Sample Invoices)** | `06_invoice_ledger_1_.csv` vs `06_master_ledger_NT_NST_RBC.xlsx` | `CSV TO EXCEL` | **Match** | **3** (`NT-2026-1001`, `NST-2026-204`, `RBC-7781`) | 0 | 0 (`0 / 0`) | **100%** | **3/3 (100%)** | [05_csv_to_excel_all_3_match.png](verification-screenshots/05_csv_to_excel_all_3_match.png) |

---

## 5. Captured Browser Screenshots

- ![01 Mode Mismatch Rejected](verification-screenshots/01_mode_mismatch_rejected.png)
- ![02 CSV to Excel Missing Counts Fixed](verification-screenshots/02_csv_to_excel_missing_counts_fixed.png)
- ![03 Digital PDF NT-2026-1001 vs Excel](verification-screenshots/03_pdf_to_excel_nt2026_1001.png)
- ![04 Scanned PDF NST-2026-204 vs Excel](verification-screenshots/04_pdf_to_excel_nst2026_204.png)
- ![05 CSV to Excel All 3 Match](verification-screenshots/05_csv_to_excel_all_3_match.png)
