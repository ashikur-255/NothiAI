# NothiAI — Smarter Documents. Faster Decisions.

[![NothiAI CI/CD & Docker Pipeline](https://github.com/ashikur-255/NothiAI/actions/workflows/ci-cd.yml/badge.svg)](https://github.com/ashikur-255/NothiAI/actions)

**NothiAI** is a full-stack enterprise AI-Powered Document Intelligence platform built for Bangladeshi and international financial workflows. It ingests multi-format business documents (**digital PDFs / Mushak-6.3 VAT invoices, scanned PDFs, JPG, PNG, TIFF, XLSX, XLS, and CSV**), extracts structured invoice and line-item data via OCR and AI with strict anti-hallucination grounding, validates financial arithmetic deterministically using `Decimal`, performs multi-format cross-document reconciliation (**PDF-to-PDF**, **PDF-to-Excel**, **PDF-to-CSV**, **Excel-to-Excel**, **CSV-to-Excel**, **Excel-to-CSV**, **CSV-to-CSV**), supports split-screen **Review & Edit** with live recalculation and branded **Updated Invoice PDF / JSON / CSV export**, and powers unified **keyword + semantic search** over PostgreSQL + `pgvector`.

![NothiAI Executive Dashboard](docs/acceptance-screenshots/01_dashboard.png)

## Recorded Walkthrough

- **Live Application Walkthrough Video**: [Watch NothiAI Full Walkthrough (Google Drive)](https://drive.google.com/file/d/1Utzurd9I9FGK3z9QUAupgzn6kBD1OrKV/view?usp=sharing)
- **Presenter Script**: [docs/walkthrough-script.md](docs/walkthrough-script.md)

---

## Key Capabilities

- **Authentication & Strict 4-Role RBAC**: JWT authentication with `token_version` instant revocation on logout/password change, bcrypt (12 rounds) password hashing, immutable audit trails, and 4 roles (`admin`, `finance_manager`, `reviewer`, `viewer`). New self-registered accounts default strictly to **`viewer` (read-only)**; only an **Admin** can promote roles or perform destructive CRUD.
- **Zero-Trust Multi-File Upload**: Drag-and-drop batch ingestion across 8 formats (`PDF`, `JPG/JPEG`, `PNG`, `TIFF`, `XLSX`, `XLS`, `CSV`), magic-byte MIME verification, corrupted & password-protected PDF rejection, SHA-256 duplicate detection, bounded chunked uploads, and immutable randomized file storage.
- **Dedicated Document Processors & OCR**:
  - **PDF**: Native text extraction (`PyMuPDF`), table extraction (`pdfplumber`), automatic scanned-page OCR fallback, disk-streamed processing for ~1,000-page PDFs (measured **656 ms / 1,524 pages/sec**), and on-demand high-DPI PNG page rendering.
  - **Images (`JPG`, `PNG`, `TIFF`)**: Grayscale normalization, alpha flattening, median denoising, autocontrast, deskew, automatic `90°/180°/270°` rotation correction, and `RapidOCR` / `Tesseract` OCR.
  - **Excel & CSV (`XLSX`, `XLS`, `CSV`)**: Multi-sheet `openpyxl` + `xlrd` parsing, header detection, delimiter/BOM sniffing, numeric normalization, and invoice-ledger parsing.
- **AI Extraction & Anti-Hallucination Grounding**:
  - Provider-agnostic HTTPS adapters for **OpenAI**, **Google Gemini**, and **Anthropic** (API keys loaded strictly from `.env`).
  - Versioned prompts (`invoice-extraction-v1`, `record-match-v1`), strict Pydantic validation, fail-fast handling on non-retryable `401` / `429 insufficient_quota`, source-text grounding for header & line-item values, phantom line-item filtering, suspicious OCR digit-insertion detection, and deterministic rule-based fallback (`rules-v1`).
- **Deterministic Financial Validation & Live Decimal Calculation**:
  - Pure `Decimal` (`ROUND_HALF_UP`, ISO 4217 currency precision) engine mirrored on the frontend with exact `BigInt` fixed-point arithmetic (zero IEEE-754 floating-point drift).
  - Live `quantity × unit_price`, subtotal sum, and `subtotal + tax + charges − discount` recalculation, explicit **Manual Subtotal Override** detection (never silently replaces user values), and classified duplicate links (`Duplicate Source Document`, `Repeated Record`, `Cross-Verification Pair`).
- **Original Source Immutability & Corrected Invoice Exports**:
  - Original uploaded PDFs/images and original OCR snapshots (`original_values`) are never overwritten.
  - Split-screen Document Details separates **Original Source** from **Corrected Data**, displays inline **Review & Edit** + **Correction History**, and provides one-click **Download PDF** (branded A4 PDF with audit trail), **Export JSON**, and **Export CSV**.
- **Cross-Document Verification & Unified Search**:
  - Deterministic **PDF-to-PDF** and **PDF-to-Excel/CSV** reconciliation with field & line-item diffs (`match`, `mismatch`, `missing`, `uncertain`, `requires_manual_review`).
  - Keyword + semantic vector search (`pgvector` native `vector(384)` on PostgreSQL when available, automatic cosine-similarity fallback via `USE_PGVECTOR=auto`).

---

## Verified Metrics & Test Results (Actual Measured Runs)

| Verification Area | Command / Tool | Measured Result |
|---|---|---|
| **Backend Automated Tests (Windows & Linux Docker)** | `pytest -v` | **48 passed, 0 failed** |
| **Browser E2E Acceptance (All 8 Formats)** | `scripts/browser_acceptance_test.py` (Playwright + Edge) | **11 / 11 scenarios PASS (0 page errors)** |
| **Cross-Document Verification Browser Suite** | Playwright + PostgreSQL 19 (`docs/CROSS_VERIFICATION_AUDIT_REPORT.md`) | **5 / 5 live scenarios PASS** |
| **Frontend Typecheck & Production Build** | `npm run typecheck` & `npm run build` | **Passed (0 errors, 15/15 routes)** |
| **Docker Compose Full Stack (`pgvector` + Redis + Celery)** | `docker compose up -d --build` | **5 / 5 containers Up (healthy)** |
| **GitHub Actions CI/CD & GHCR Publish** | `.github/workflows/ci-cd.yml` | **3 / 3 jobs PASS** ([Actions](https://github.com/ashikur-255/NothiAI/actions)) |
| **Field Extraction Accuracy (Heuristic + RapidOCR)** | `scripts/evaluate_accuracy.py` | **98.08% (102 / 104 fields)** |
| **Valid Document Success Rate** | `scripts/evaluate_accuracy.py` | **100.0% (10 / 10 valid docs)** |
| **Latency (Avg / Median / P95)** | `scripts/evaluate_accuracy.py` | **614.4 ms / 31.0 ms / 1,718.0 ms** |
| **1,000-Page PDF Disk Streaming** | `scripts/evaluate_accuracy.py` | **656 ms (1,524.4 pages/sec)** |
| **Cross-Verification Accuracy** | `scripts/evaluate_accuracy.py` | **100.0% (6 / 6 scenarios)** |

> **LLM Disclosure**: Live OpenAI billing quota is currently exhausted (`429 insufficient_quota`), so live browser & benchmark runs exercised the deterministic `rules-v1` fallback; OpenAI, Gemini, and Anthropic HTTP adapters, retries, and anti-hallucination grounding are verified via HTTP transport tests in `backend/tests/test_production_readiness.py` and `backend/tests/test_extraction_and_review_fixes.py`. See [AI_DISCLOSURE.md](AI_DISCLOSURE.md).

---

## Technology Stack

- **Frontend**: Next.js `16.5.3` (App Router, Turbopack), React 19, TypeScript, Tailwind CSS, Lucide Icons, Recharts
- **Backend**: Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic
- **Document & OCR**: PyMuPDF, pdfplumber, RapidOCR (ONNX) / Tesseract OCR, Pillow, pandas, openpyxl, xlrd
- **Database**: PostgreSQL 19 (verified live) / PostgreSQL 16 + `pgvector` (Docker), SQLite (isolated test mode)
- **Async Workers**: Celery + Redis (production) / in-process thread pool (local dev without Redis)
- **Testing**: Pytest, HTTPX, Playwright (`1.66.1`)

---

## Quick Start (Local Development)

### 1. Environment Configuration

Copy the example files (never commit real `.env` files or secrets):

```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local
```

Configure PostgreSQL in `backend/.env`:
```env
APP_NAME=NothiAI
DATABASE_URL=postgresql+psycopg://postgres:<url_encoded_password>@localhost:5432/ai_document_intelligence
USE_PGVECTOR=auto
SECRET_KEY=<generate-64-char-random-secret>
LLM_PROVIDER=none   # or openai | gemini | anthropic with a funded LLM_API_KEY
```

### 2. Backend Setup & Migrations

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate   |   Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 3. Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

Open **http://localhost:3000** (API Swagger Docs: **http://localhost:8000/docs**).

### 4. Seed Sample Data (Development Only)

```bash
python scripts/seed_data.py
```

> **Security Warning**: Any seeded development credentials created by `scripts/seed_data.py` are strictly for local development and evaluation. **Never** reuse development credentials or default `SECRET_KEY` values in production. Production startup enforces `ENVIRONMENT=production` guards that refuse weak secrets or wildcard `CORS_ORIGINS`.

### 5. Docker Compose & CI/CD (Verified Production Stack)

Copy `.env.example` to `.env`, set a strong `SECRET_KEY` and `POSTGRES_PASSWORD`, then launch all 5 services:

```bash
cp .env.example .env
docker compose up -d --build
```

Verified healthy services (`docker compose ps`):
- `nothiai-postgres` (`pgvector/pgvector:pg16`)
- `nothiai-redis` (`redis:7-alpine`)
- `nothiai-backend` (FastAPI + Alembic auto-migration + Tesseract/RapidOCR)
- `nothiai-worker` (Celery background worker connected to Redis)
- `nothiai-frontend` (Next.js standalone production server)

Container images are also built, smoke-tested, and published automatically to GitHub Container Registry (`ghcr.io/ashikur-255/nothiai-backend` and `ghcr.io/ashikur-255/nothiai-frontend`) via [.github/workflows/ci-cd.yml](.github/workflows/ci-cd.yml).

---

## Documentation Index

| Document | Description |
|---|---|
| [docs/architecture.md](docs/architecture.md) | System architecture, processing pipeline, and security controls |
| [docs/database-schema.md](docs/database-schema.md) | Normalized ER diagram, 14 tables, Decimal precision, and `pgvector` strategy |
| [docs/api-documentation.md](docs/api-documentation.md) | Complete REST API reference, 4-role RBAC matrix, and `curl` examples |
| [docs/evaluation-report.md](docs/evaluation-report.md) | Measured accuracy, latency, OCR, 1,000-page PDF, and verification benchmarks |
| [docs/browser-acceptance-report.md](docs/browser-acceptance-report.md) | Playwright E2E acceptance test results across all 8 file formats + screenshots |
| [docs/CROSS_VERIFICATION_AUDIT_REPORT.md](docs/CROSS_VERIFICATION_AUDIT_REPORT.md) | Multi-format cross-document verification audit, fixes & live PostgreSQL 19 proofs |
| [docs/final-submission-audit.md](docs/final-submission-audit.md) | PASS / PARTIAL / FAIL compliance audit against all 7 tasks & 9 deliverables |
| [docs/walkthrough-script.md](docs/walkthrough-script.md) | Ready-to-record 8–12 minute live application walkthrough script |
| [AI_DISCLOSURE.md](AI_DISCLOSURE.md) | AI prompts, provider configuration, anti-hallucination controls, and disclosure |
