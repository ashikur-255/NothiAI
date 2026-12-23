# System Architecture — NothiAI (AI-Powered Document Intelligence System)

## 1. Architectural Style

**NothiAI** follows a **modular monolithic architecture** with clean layered separation (`api → services → engines/processors/ai → repositories/models`) and decoupled asynchronous processing workers:

- **Frontend (`frontend/`)**: Next.js `16.5.3` (App Router, Turbopack), React 19, TypeScript, Tailwind CSS, Lucide Icons, Recharts, exact `BigInt` fixed-point financial calculation (`src/utils/financial.ts`), and centralized RBAC guards (`src/lib/permissions.ts`).
- **Backend API (`backend/app/api/v1/`)**: FastAPI versioned REST API (`/api/v1/*`) with JWT authentication, 4-role RBAC (`admin`, `finance_manager`, `reviewer`, `viewer`), sliding-window rate limiting, HTTP security headers, and OpenAPI/Swagger documentation.
- **Document Processors (`backend/app/processors/`)**: Dedicated parsers for PDF (`PyMuPDF` + `pdfplumber` + OCR fallback), Images (`Pillow` preprocessing + `RapidOCR`/`Tesseract`), Excel (`openpyxl` for `.xlsx`, `xlrd` for `.xls`), and CSV (encoding & delimiter sniffing).
- **AI Extraction & Grounding (`backend/app/ai/`)**: Provider-agnostic LLM adapters (`OpenAI`, `Gemini`, `Anthropic`), versioned prompt registry (`invoice-extraction-v1`, `record-match-v1`), strict Pydantic response validation, tabular-safe source-text grounder, phantom line-item rejection, suspicious OCR amount detection, and deterministic `rules-v1` fallback.
- **Deterministic Financial & Verification Engines (`backend/app/engines/`, `backend/app/utils/financial_calc.py`, `backend/app/utils/invoice_pdf.py`)**: Exact `Decimal` (`ROUND_HALF_UP`) arithmetic, financial rule validation, classified duplicate detection, PDF-to-PDF and PDF-to-Excel cross-verification, and branded A4 Corrected Invoice PDF rendering.
- **Background Workers (`backend/app/workers/`)**: Celery + Redis for distributed production execution, with an in-process thread-pool worker (`TASK_BACKEND=thread`) for local development and synchronous mode (`TASK_BACKEND=sync`) for deterministic unit/API tests.
- **Persistence & Storage (`backend/app/database/`, `storage/`)**: PostgreSQL 19 (verified live) / PostgreSQL 16 + `pgvector` (Docker), Alembic migrations, and decoupled immutable binary storage (`storage/uploads/`) mirrored after S3 object storage semantics.

---

## 2. High-Level Architecture Diagram

```mermaid
flowchart LR
    U["Web User / API Client"] -->|HTTPS + JWT| FE["Next.js 16 Dashboard\n(NothiAI UI, Split-Screen Viewer,\nLive BigInt Decimal Editor)"]
    FE -->|REST /api/v1| API["FastAPI Backend\n(JWT, 4-Role RBAC, Rate Limiter)"]
    U -->|REST /api/v1| API

    API -->|Immutable Original Binary| ST["Object / Local Storage\n(uploads/, processed/, temporary/)"]
    API -->|Enqueue Job| MQ["Redis Broker / Thread Queue"]
    MQ -->|Consume Task| WK["Celery / Background Worker"]

    WK --> PROC["Document Processors\n(PyMuPDF, pdfplumber, RapidOCR,\nopenpyxl, xlrd, CSV)"]
    PROC --> AI["Extraction & Grounding Engine\n(OpenAI/Gemini/Anthropic + Pydantic\n+ Anti-Hallucination + Heuristic Fallback)"]
    AI --> VAL["Financial Validation Engine\n(Decimal Rules, Classified Duplicates)"]
    VAL --> EMB["Chunking & Embedding Index\n(pgvector / Cosine Fallback)"]

    API <--> DB[("PostgreSQL 19 / pgvector\n(14 Normalized Tables + Audit Trail)")]
    WK <--> DB
    WK <--> ST
    API --> VER["Cross-Document Verification\n(PDF-to-PDF & PDF-to-Excel)"]
    API --> EXP["Corrected Invoice Exporter\n(Branded A4 PDF, JSON, CSV)"]
    VER <--> DB
```

---

## 3. Document Ingestion, Review & Immutable Export Lifecycle

```mermaid
flowchart TD
    A["Multi-File Upload (8 Formats)"] --> B["Zero-Trust Validation\n(Magic Bytes + MIME + Parser Integrity)"]
    B -->|Corrupted / Encrypted| ERR["Reject Cleanly (Item Error)"]
    B -->|Duplicate SHA-256| DUP["Link Existing Document"]
    B -->|Valid| SAVE["Store Immutable Original + Create Job"]
    SAVE --> Q["Async Processing Job\n(Live UI Status Polling)"]
    Q --> P["Stream PDF Pages / OCR Images / Parse Sheets"]
    P --> E["Structured Extraction + Grounding\n(Save Immutable original_values)"]
    E --> V["Deterministic Financial Validation\n(Decimal Math + Classified Duplicates)"]
    V --> REV["Split-Screen Review & Edit\n(Live Recalculation + Manual Override Tracking)"]
    REV --> SAVE2["Persist Corrections + Audit Trail\n+ Re-run Validation + Sync Status"]
    SAVE2 --> OUT["Explicit Corrected Export\n(Branded A4 PDF / JSON / CSV)\nOriginal File Untouched"]
```

---

## 4. Security, Scalability & Reliability Controls

- **Authentication & RBAC**: Bcrypt (12 rounds), HS256 JWT with `token_version` revocation, default self-registration role strictly locked to `viewer`, and Admin-exclusive user CRUD and destructive deletes.
- **Large ~1,000-Page PDF Streaming**: `PDFProcessor.iter_pages(file_path)` streams directly from disk over a single `pymupdf` handle in bounded batches (`PAGE_BATCH_SIZE=20`), flushing pages, chunks, and segments incrementally (measured **656 ms** for 1,000 pages).
- **PostgreSQL Locking & Concurrency**: Progress updates isolate `processing_jobs` commits from the outer `documents` transaction to prevent PostgreSQL row-lock deadlocks; frontend `DocumentDetailPage` live-polls active reprocess jobs so stale invoice IDs are never submitted.
- **HTTP & Production Safety**: `SecurityHeadersMiddleware` applies `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, and `Cache-Control: no-store`. `Settings.validate_production_safety()` blocks production startup if `SECRET_KEY` is weak/default or `CORS_ORIGINS` contains `*`.
