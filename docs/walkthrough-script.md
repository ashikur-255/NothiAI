# NothiAI — 8 to 12 Minute Live Walkthrough Recording Script

**Recorded Video**: [Watch NothiAI Full Walkthrough (Google Drive)](https://drive.google.com/file/d/1Utzurd9I9FGK3z9QUAupgzn6kBD1OrKV/view?usp=sharing)  
**Target Duration**: ~10 minutes (fits cleanly within the 8–12 minute window)  
**Pre-Recording Checklist**:
1. Confirm backend is running (`http://127.0.0.1:8000/health` → `{"status":"ok","service":"NothiAI"}`).
2. Confirm frontend is running (`http://localhost:3000/login`).
3. Have a folder ready with 3–4 sample files (a digital PDF, a scanned PDF/PNG like `02_scanned_invoice_NST-2026-204.png`, and an Excel ledger `.xlsx`).
4. Close personal tabs/notifications; set browser zoom to `100%` at `1440×900` or `1920×1080`.

---

## Segment 1 — Introduction & Security / RBAC Overview (`00:00 – 01:30`)

- **Screen**: Open `http://localhost:3000/login`
- **Talking Points**:
  - Introduce **NothiAI — Smarter Documents. Faster Decisions.**, an enterprise AI-Powered Document Intelligence platform built with Next.js 16, FastAPI, PostgreSQL 19, RapidOCR, and provider-agnostic LLM integration.
  - Click the **Create Account** tab briefly to point out that all new self-registered accounts default strictly to **Viewer (read-only)** for zero-trust security, and only an Admin can elevate roles.
  - Switch back to **Sign In** and log in with your Admin account.

## Segment 2 — Executive Dashboard & Live PostgreSQL Telemetry (`01:30 – 02:30`)

- **Screen**: `http://localhost:3000/dashboard`
- **Talking Points**:
  - Highlight the pinned NothiAI navigation bar, executive command header with live telemetry (Completion Rate, Measured Accuracy, Median/P95 Speed, Processed Volume), 4 primary KPI cards + 4 operational pills, **By Format / 14-Day Trend** interactive toggle, **Financial Validation Health** donut chart, **Financial Volume by Currency (`BDT`/`USD`)**, **Top Suppliers**, and live feeds — all 100% live PostgreSQL data.
  - Point out the top-right **Admin** role badge and **Auto-Refresh** toggle.

## Segment 3 — Multi-Format Document Upload & Security Validation (`02:30 – 03:45`)

- **Screen**: Click **Upload Documents** (`/upload`)
- **Action**:
  - Drag and drop multiple files at once (e.g., a PDF invoice, a scanned PNG, and an Excel `.xlsx` ledger; optionally drop a corrupted `.pdf` or duplicate file).
  - Click **Upload & Process**.
- **Talking Points**:
  - Explain zero-trust upload checks: magic-byte MIME verification (never trusting file extensions alone), corrupted/encrypted PDF detection, SHA-256 deduplication, and asynchronous background processing with live status polling.

## Segment 4 — Split-Screen Document Details, OCR & Anti-Hallucination (`03:45 – 05:15`)

- **Screen**: Click **All Documents** → open `02_scanned_invoice_NST-2026-204.png` (`/documents/9`)
- **Action**:
  - Demonstrate the **Original Source** dark-studio viewer: Fit / Zoom / Rotate / Fullscreen controls.
  - Click the **Original OCR Text** tab to show preserved raw OCR text (`99.2%` confidence, `417 chars`), then switch back to **Visual**.
- **Talking Points**:
  - Explain the strict separation between the **immutable Original Source Document** (left) and **Structured / Corrected Data** (right).
  - Highlight the 3 extracted line items (`Wireless Keyboard`, `USB-C Hub`, `Laptop Stand`), `$195.00` subtotal, `$19.50` tax, `$214.50` grand total, page-reference citations (`p.1`), and field confidence bars.

## Segment 5 — Live Review & Edit, Decimal Recalculation & Updated PDF Export (`05:15 – 07:15`)

- **Screen**: Stay on `/documents/9`
- **Action**:
  - Click **Review & Edit** to activate inline Edit Mode right beside the original scan.
  - Change Line 1 `Qty` from `2` to `3` → show live **BigInt Decimal** recalculation updating Line Total (`105.00`), Subtotal (`230.00`), and Grand Total (`249.50`) instantly with zero JavaScript floating-point drift.
  - Briefly type a custom number into `Subtotal` to demonstrate the amber **Manual Override** badge & discrepancy display, then click **Sync to Calculated** and restore Line 1 `Qty` back to `2` (`$195.00 / $19.50 / $214.50`).
  - Enter a short Correction Reason and click **Save Corrections**.
  - Click the emerald **Download PDF** button in the invoice toolbar and open the downloaded `NST-2026-204_updated.pdf` in a new tab.
- **Talking Points**:
  - Show the branded **NothiAI Updated Invoice PDF** (line items, totals, traceability notice, and full Correction Audit Trail) while emphasizing that the original uploaded source file remains 100% byte-for-byte unmodified.
  - Point out **Matching Invoices Across Workspace** distinguishing `Duplicate Source Document` (Doc #8 PDF) from `Cross-Verification Pair` (Excel ledger) with clickable inspection links.

## Segment 6 — Validation Queue & Cross-Document Verification (`07:15 – 08:30`)

- **Screen**: Navigate to **Validation & Review** (`/validation`), then **Cross Verification** (`/verification`)
- **Action**:
  - Show rule-based validation filters (Open / Resolved / Ignored, Severity, Category) and exact expected vs. actual diffs.
  - On **Cross Verification**, select `03_scanned_invoice_NST-2026-204.pdf` as Source and an uploaded Excel ledger as Target, click **Compare Documents**, and show the **100% Field Match** report (as well as a `Mismatch` report highlighting exact amount discrepancies).

## Segment 7 — Unified Keyword & Semantic Search + Processing Jobs (`08:30 – 09:20`)

- **Screen**: Navigate to **Document Search** (`/search`), then **Processing Jobs** (`/jobs`)
- **Action**:
  - Run a **Keyword** search for `NST-2026-204`, then switch to **Semantic** search for `wireless keyboard laptop stand usb hub` to show ranked semantic hits.
  - Briefly open **Processing Jobs** to show job progress bars, attempts, and one-click safe retry.

## Segment 8 — Analytics, RBAC Governance, Docker & CI/CD Closing (`09:20 – 10:30`)

- **Screen**: Navigate to **Analytics & Reports** (`/analytics`), **Settings** (`/settings`), Swagger (`http://localhost:8000/docs`), Docker Desktop, and GitHub Actions (`https://github.com/ashikur-255/NothiAI/actions`)
- **Action**:
  - Show real measured metrics (success rate, latency, financial volume by currency, top suppliers, validation health, review funnel).
  - On **Settings**, scroll through **User & Role Management (Admin CRUD)**, the **Role-Wise Access Control Matrix**, and the immutable **Security & Audit Trail**.
  - Briefly flash the 5 healthy containers in Docker Desktop and the 3 green jobs in GitHub Actions CI/CD.
- **Closing Talking Points**:
  - Summarize verified results: **48/48 Pytest tests** (Windows & Linux Docker), **11/11 + 5/5 Playwright browser E2E scenarios** across all 8 file formats, **5/5 healthy Docker Compose containers** (`pgvector` + Redis + Celery), **3/3 GitHub Actions CI/CD jobs green**, **98.08%** measured field extraction accuracy on `rules-v1` + `RapidOCR`, **656 ms** 1,000-page PDF streaming, and transparent AI/environment disclosures in `docs/final-submission-audit.md` and `AI_DISCLOSURE.md`.
