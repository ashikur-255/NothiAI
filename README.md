# Smart Invoice AI — Document Intelligence Platform

An enterprise full-stack document processing platform tailored for Bangladeshi and global enterprises that ingests business and financial documents (digital PDFs / Mushak-6.3 VAT invoices, scanned PDFs, JPG/PNG/TIFF images, multi-sheet Excel workbooks, and CSV files), extracts structured invoice data via OCR and AI, validates financial calculations deterministically, reconciles records across PDF-to-PDF and PDF-to-Excel documents, persists normalized records with full audit trails, and powers unified keyword + semantic search through a modern Next.js SaaS dashboard and FastAPI REST API.

---

## Key Capabilities

- **Authentication & Role-Based Access Control (RBAC)**: JWT authentication with immediate token revocation on logout, bcrypt password hashing, audit logging, and 4 roles (`admin`, `finance_manager`, `reviewer`, `viewer`).
- **Secure Multi-File Upload**: Drag-and-drop multi-file upload, magic-byte + MIME + extension cross-validation, corruption & password-protection detection, SHA-256 duplicate prevention, and randomized object storage keys.
- **Dedicated Document Processors & OCR**:
  - **PDF**: Native text extraction (PyMuPDF), table extraction (pdfplumber), automatic scanned-page OCR fallback, batched multi-page processing, and on-demand PNG page rendering for split-screen preview.
  - **Images (JPG, JPEG, PNG, multi-page TIFF)**: Grayscale conversion, alpha flattening, median denoising, autocontrast, projection-profile deskew, 90°/180°/270° rotation correction, and OCR (`Tesseract` or `RapidOCR`).
  - **Excel & CSV**: Multi-sheet XLSX/XLS parsing, automatic header detection, encoding & delimiter sniffing, numeric normalization, and invoice-ledger parsing.
- **AI Information Extraction & Anti-Hallucination Grounding**:
  - Provider-agnostic LLM client supporting **OpenAI**, **Google Gemini**, and **Anthropic** over HTTPS (API keys loaded strictly from environment variables).
  - Versioned prompts (`backend/app/ai/extraction_prompt.py`), strict Pydantic response validation, controlled retry-with-feedback on malformed JSON, and source-text grounding that flags ungrounded fields for manual review.
  - Clearly-labelled deterministic rule-based extractor (`provider="heuristic"`) when no LLM API key is configured.
- **Deterministic Financial Validation Engine**: `Decimal`-precision arithmetic checks (line items, subtotal, tax, discounts, other charges, grand total), missing field checks, credit-note-aware negative amount detection, currency consistency, duplicate invoice detection, and low-confidence review routing. Source values are never silently altered.
- **Cross-Document Verification**: PDF-to-PDF and PDF-to-Excel/CSV reconciliation with deterministic normalization, exact/fuzzy invoice matching, optional AI disambiguation for ambiguous candidates, and field/line-item comparison reports (`match`, `mismatch`, `missing`, `uncertain`, `requires_manual_review`).
- **Background Processing**: Celery + Redis worker queue (with local thread-pool fallback for development without Redis), live progress tracking, stale-job recovery, and safe retries/reprocessing.
- **Unified Keyword & Semantic Search**: PostgreSQL `pgvector` cosine distance (with numpy cosine similarity fallback on SQLite), filterable by document type, status, supplier, currency, date range, and validation status.
- **Enterprise Dashboard**: 10-section Next.js 15 + TypeScript + Tailwind CSS + Recharts workspace backed 100% by real API data.

---

## Project Structure

```text
ai-document-intelligence/
├── frontend/                  # Next.js 15 + React 19 + TypeScript + Tailwind + Recharts
├── backend/                   # FastAPI + SQLAlchemy 2.0 + Alembic + Celery + Processors + AI
│   ├── app/
│   │   ├── api/v1/            # Versioned REST endpoints
│   │   ├── ai/                # LLM client, prompt registry, validator/grounder, heuristic extractor
│   │   ├── core/              # Config, security/RBAC, logging, rate limiting, exceptions
│   │   ├── database/          # Connection, portable types, Alembic migrations
│   │   ├── engines/           # Pure deterministic financial validation & cross-verification engines
│   │   ├── models/            # 13 normalized SQLAlchemy ORM models
│   │   ├── processors/        # PDF, Image, OCR, Excel, CSV, Tabular helpers
│   │   ├── repositories/      # Audit log repository
│   │   ├── schemas/           # Strict Pydantic request/response & extraction contracts
│   │   ├── search/            # Chunking & vector embeddings
│   │   ├── services/          # Business logic services
│   │   ├── utils/             # File validation, normalization, storage abstraction
│   │   └── workers/           # Celery app & async document processing tasks
│   └── tests/                 # 32 automated Pytest unit & end-to-end tests
├── storage/                   # Local file storage (uploads/, processed/, temporary/)
├── docs/                      # Architecture, DB schema, API docs, measured evaluation report
├── scripts/                   # seed_data.py & evaluate_accuracy.py
├── Dockerfile                 # Backend + Celery + Tesseract OCR container
└── docker-compose.yml         # PostgreSQL+pgvector, Redis, Backend, Worker, Frontend
```

---

## Quick Start

### Option A: Production Stack with Docker Compose (Recommended)

Requires Docker Desktop / Docker Engine.

```bash
# 1. Create root .env from template and set strong SECRET_KEY and POSTGRES_PASSWORD
cp .env.example .env
# Optional: set LLM_PROVIDER=openai|gemini|anthropic and LLM_API_KEY in .env

# 2. Build and start PostgreSQL (pgvector), Redis, FastAPI Backend, Celery Worker, and Next.js Frontend
docker compose up --build
```

Services:
- **Web Dashboard:** http://localhost:3000
- **Backend REST API:** http://localhost:8000
- **OpenAPI / Swagger UI:** http://localhost:8000/docs

### Option B: Local Development (Without Docker)

#### 1. Backend
```bash
cd backend
cp .env.example .env

# Create venv and install dependencies (Python 3.12)
python -m venv .venv
# Windows: .venv\Scripts\activate   |   macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt

# Optional (DEV ONLY — never run in production): seed a dev admin + 6 real sample documents
# Generates a random password unless SEED_ADMIN_PASSWORD is set in env.
python ../scripts/seed_data.py

# Start FastAPI server
uvicorn app.main:app --reload --port 8000
```

#### 2. Frontend
```bash
cd frontend
cp .env.example .env.local
npm install
npm run dev
```

Open http://localhost:3000 and register your first account (automatically assigned `admin`), or sign in with the dev-only credentials printed by `seed_data.py`.

---

## Environment Variables

See [backend/.env.example](backend/.env.example) and [frontend/.env.example](frontend/.env.example).

| Variable | Default | Description |
| --- | --- | --- |
| `SECRET_KEY` | dev placeholder | JWT signing secret (**must be replaced in production**) |
| `DATABASE_URL` | `sqlite:///./dev.db` | SQLAlchemy URL (`postgresql+psycopg://...` in Docker/production) |
| `TASK_BACKEND` | `thread` | `celery` (Redis + Celery workers in Docker), `thread` (local dev), or `sync` (tests) |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis broker & result backend for Celery |
| `OCR_ENGINE` | `auto` | `auto` (prefers `tesseract` if installed, else `rapidocr`), `tesseract`, `rapidocr`, `none` |
| `LLM_PROVIDER` | `none` | `none` (rule-based heuristic), `openai`, `gemini`, or `anthropic` |
| `LLM_MODEL` | provider default | e.g., `gpt-4.1-mini`, `gemini-2.5-flash`, `claude-sonnet-4-5` |
| `LLM_API_KEY` | empty | API key for the selected LLM provider (never hardcoded) |
| `EMBEDDING_PROVIDER` | `local` | `local` (384-dim deterministic hashing vector), `openai`, or `gemini` |

---

## Automated Tests & Measured Evaluation

### Run Tests
```bash
cd backend
pytest -v
```
**Latest Verified Result:** `38 passed, 0 failed` (covering digital PDF, scanned PDF OCR, rotated & noisy scan OCR, multi-page & 1,000-page disk-streamed PDF, PNG/JPG/TIFF OCR, multi-sheet Excel, CSV, corrupted/encrypted files, OpenAI/Gemini/Anthropic HTTP adapters + 429/timeout retry + grounding, financial validation, duplicate detection, PDF-to-PDF & PDF-to-Excel verification, auth/RBAC, security headers & production secret guards, manual correction audit trails, search, and Celery eager task + job failure/retry).

### Run Accuracy & Performance Benchmark
```bash
python scripts/evaluate_accuracy.py
```
**Measured Benchmark Results** (12 labeled documents, 13 invoices, 104 evaluated fields, `heuristic` extractor + `rapidocr`, no external LLM key):
- **Field Extraction Accuracy:** `98.08%` (`102 / 104` fields)
- **Valid Document Success Rate:** `100.0%` (`10 / 10` valid documents)
- **Corrupted / Encrypted Detection Rate:** `100.0%` (`2 / 2` rejected gracefully)
- **Latency (12 benchmark docs):** avg `596.2 ms`, median `23.5 ms`, P95 `1,702.0 ms`, OCR avg `1,733.8 ms`
- **Large 1,000-Page PDF Disk Streaming:** `733 ms` (`1,364.3 pages/sec`)
- **Cross-Verification Accuracy:** `100.0%` (`6 / 6` labeled scenarios)

Full per-document breakdown and methodology: [docs/evaluation-report.md](docs/evaluation-report.md).

---

## Documentation

- [Production Readiness Audit Report](PRODUCTION_READINESS_REPORT.md)
- [Architecture & Pipeline](docs/architecture.md)
- [Database Schema & ER Diagram](docs/database-schema.md)
- [REST API Reference](docs/api-documentation.md)
- [Measured Evaluation Report](docs/evaluation-report.md)
- [Development Progress](DEVELOPMENT_PROGRESS.md)

---

## AI Prompts & Development Disclosure

- Extraction and record-matching prompts are version-controlled in [backend/app/ai/extraction_prompt.py](backend/app/ai/extraction_prompt.py) (`invoice-extraction-v1` and `record-match-v1`) and enforce strict JSON output, explicit `null` preservation for missing values, and zero arithmetic fabrication.
- Financial arithmetic, validation rules, and primary cross-document comparisons are executed deterministically in Python using `Decimal` — never delegated solely to an LLM.
- Because no external LLM API key was supplied during local development, live OpenAI/Gemini/Anthropic API requests were not executed; the client, strict schema validation, malformed-JSON retry loop, and anti-hallucination grounding were verified via mocked LLM integration tests, while full end-to-end execution ran with the deterministic heuristic extractor.
