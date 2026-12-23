# System Architecture — AI-Powered Document Intelligence System

## 1. Architectural Style

The platform follows a **modular monolithic architecture** with clean separation of responsibilities and decoupled asynchronous workers:

- **Frontend (`frontend/`)**: Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS, shadcn/ui-style primitives, Lucide Icons, and Recharts.
- **Backend API (`backend/app/api/v1/`)**: FastAPI REST service exposing versioned endpoints (`/api/v1/*`) with JWT authentication, RBAC, rate limiting, and OpenAPI/Swagger documentation.
- **Processing & AI Engines (`processors/`, `ai/`, `engines/`)**: Isolated, independently testable Python modules for PDF, Image/OCR, Excel, CSV, LLM extraction + anti-hallucination grounding, deterministic financial validation, and cross-document verification.
- **Background Workers (`workers/`)**: Celery workers backed by Redis for production (processing large PDFs in configurable page batches without blocking HTTP requests), with an in-process thread-pool fallback for local development without Redis.
- **Persistence (`database/`, `models/`, `storage/`)**: PostgreSQL 16 + `pgvector` (SQLite supported for local development/tests) for normalized relational records and vector embeddings, plus decoupled file storage (`storage/uploads/`) mirrored after S3 object storage semantics.

## 2. High-Level Architecture Diagram

```mermaid
flowchart LR
    U["Web User / API Client"] -->|HTTPS + JWT| FE["Next.js Dashboard\n(React + Tailwind + Recharts)"]
    FE -->|REST /api/v1| API["FastAPI Backend\n(Auth, RBAC, Rate Limit)"]
    U -->|REST /api/v1| API

    API -->|Save Original Binary| ST["Object / Local Storage\n(uploads/, processed/, temporary/)"]
    API -->|Enqueue Job| MQ["Redis Broker"]
    MQ -->|Consume Task| WK["Celery Workers"]

    WK --> PROC["Document Processors\n(PyMuPDF, pdfplumber, OCR, pandas/openpyxl, CSV)"]
    PROC --> AI["Extraction Engine\n(LLM API: OpenAI/Gemini/Anthropic\n+ Pydantic + Grounding + Heuristic Fallback)"]
    AI --> VAL["Financial Validation Engine\n(Decimal Rules, Duplicates, Confidence)"]
    VAL --> EMB["Embedding & Search Index\n(pgvector / Cosine Similarity)"]

    API <--> DB[("PostgreSQL + pgvector\n(Normalized Tables + Embeddings)")]
    WK <--> DB
    WK <--> ST
    API --> VER["Cross-Document Verification\n(PDF-to-PDF & PDF-to-Excel)"]
    VER <--> DB
```

## 3. Document Processing Pipeline

```mermaid
flowchart TD
    A["Multi-File Upload"] --> B["Content Validation\n(Magic Bytes + MIME + Extension + Integrity)"]
    B -->|Invalid / Corrupted| ERR["Reject Immediately (422 / item error)"]
    B -->|SHA-256 Exists| DUP["Flag Duplicate (No Re-Storage)"]
    B -->|Valid| SAVE["Store Binary + Create Document & ProcessingJob"]
    SAVE --> Q["Queue Async Job (Celery / Worker)"]
    Q --> P["File Processor\n(Batched PDF Pages / OCR / Excel / CSV)"]
    P --> S["Document Segmentation\n(Split Multi-Invoice PDFs)"]
    S --> E["AI Structured Extraction\n(JSON Schema + Pydantic + Retry + Grounding)"]
    E --> V["Deterministic Financial Validation\n(Never Modifies Source Values)"]
    V --> IDX["Chunk & Embed Text for Semantic Search"]
    IDX --> DONE{"Issues or Uncertain Fields?"}
    DONE -->|Yes| REV["Status: Needs Review"]
    DONE -->|No| OK["Status: Completed"]
```

## 4. Security & Reliability Controls

- **Authentication & RBAC**: Bcrypt password hashing (12 rounds), signed HS256 JWT tokens with per-user `token_version` for immediate logout/revocation, and 4 roles (`admin`, `finance_manager`, `reviewer`, `viewer`).
- **Upload Security**: File extensions are never trusted alone. Every upload is sniffed by magic bytes, verified against its extension family, opened by the real parser to detect corruption/encryption, stored under randomized UUID object keys, and deduplicated by SHA-256.
- **API Hardening**: Sliding-window rate limiting (stricter on auth POST endpoints), strict Pydantic request/response validation, parameterized SQLAlchemy queries, CORS restrictions, secret redaction in logs, and immutable audit logs.
- **Large Document Handling**: PDFs are streamed directly from disk (`pymupdf.open(path)`) over a single open handle in configurable batches (`PAGE_BATCH_SIZE=20`). Pages, semantic chunks, and closed invoice segments are persisted incrementally so ~1,000-page PDFs do not accumulate in RAM. `pdfplumber` is opened lazily and closed immediately after `TABLE_EXTRACTION_MAX_PAGES` (`60`).
- **HTTP Hardening**: `SecurityHeadersMiddleware` sets `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, and `Cache-Control: no-store`. Production startup refuses default/short `SECRET_KEY` or wildcard `CORS_ORIGINS`. Uploads are read in bounded 1 MB chunks to prevent OOM DoS.
