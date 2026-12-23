# Database Schema — NothiAI

NothiAI uses a normalized relational schema managed by **SQLAlchemy 2.0** and **Alembic** (`backend/app/database/migrations/`). It is verified live on **PostgreSQL 19.0** (`ai_document_intelligence`), supports **PostgreSQL 16 + `pgvector`** in Docker, and supports **SQLite** for isolated automated tests.

- **Exact Financial Precision**: Every monetary column (`subtotal`, `tax`, `discount`, `other_charges`, `total`, `unit_price`, `line_total`, `quantity`) uses `NUMERIC(18, 4)` (`Decimal`) to prevent floating-point rounding drift.
- **Adaptive Vector Storage (`USE_PGVECTOR=auto`)**: `EmbeddingVector(dim=384)` automatically uses native PostgreSQL `vector(384)` when the `pgvector` extension is installed and cleanly falls back to JSON-encoded `TEXT` with NumPy cosine similarity otherwise.
- **Immutable Source Separation**: Original uploaded binaries reside in `storage/uploads/` (`documents.storage_key` + `sha256`). Extracted original snapshots are stored read-only in `invoices.original_values`, while every manual edit appends an immutable row to `invoice_corrections`.
- **Safe User Deletion**: All foreign keys referencing `users.id` specify `ondelete="SET NULL"`, preserving financial records and audit logs if an Admin deletes a user account.

---

## Entity-Relationship Diagram

```mermaid
erDiagram
    USERS ||--o{ DOCUMENTS : uploads
    USERS ||--o{ INVOICES : reviews
    USERS ||--o{ INVOICE_CORRECTIONS : records
    USERS ||--o{ VALIDATION_ERRORS : resolves
    USERS ||--o{ CROSS_VERIFICATIONS : creates
    USERS ||--o{ PROCESSING_JOBS : triggers
    USERS ||--o{ AUDIT_LOGS : logs

    DOCUMENTS ||--o{ DOCUMENT_PAGES : contains
    DOCUMENTS ||--o{ EXTRACTED_TEXTS : yields
    DOCUMENTS ||--o{ DOCUMENT_CHUNKS : indexes
    DOCUMENTS ||--o{ INVOICES : extracts
    DOCUMENTS ||--o{ PROCESSING_JOBS : tracks
    DOCUMENTS ||--o{ CROSS_VERIFICATIONS : "source / target"

    DOCUMENT_PAGES ||--o{ EXTRACTED_TEXTS : produces

    INVOICES ||--o{ INVOICE_LINE_ITEMS : has
    INVOICES ||--o{ VALIDATION_ERRORS : raises
    INVOICES ||--o{ INVOICE_CORRECTIONS : audits
    INVOICES ||--o{ VERIFICATION_RESULTS : compares

    CROSS_VERIFICATIONS ||--o{ VERIFICATION_RESULTS : details
```

---

## Table Reference (14 Tables in PostgreSQL 19)

| Table | Purpose | Key Constraints & Indexes |
| --- | --- | --- |
| `users` | Accounts, bcrypt password hashes, RBAC role (`admin`, `finance_manager`, `reviewer`, `viewer`), `is_active`, `token_version` | Unique `email`, index on `role` |
| `documents` | Uploaded file metadata, immutable `storage_key`, `sha256`, `file_type`, `mime_type`, OCR flags, `processing_time_ms`, status | Unique `sha256`, unique `storage_key`, indexes on `file_type`, `status`, `created_at` |
| `document_pages` | Per-page (PDF/TIFF) or per-sheet (Excel/CSV) dimensions, extraction method (`text`, `ocr`, `spreadsheet`, `csv`), OCR confidence | Unique `(document_id, page_number)` |
| `extracted_texts` | Preserved raw OCR/native page text and extracted table matrices | FKs to `documents` and `document_pages` (`CASCADE`) |
| `document_chunks` | Text chunks + 384-dim embeddings (`vector(384)` or JSON fallback) for semantic search | Composite index `(document_id, page_number)` |
| `invoices` | Structured invoice headers (`NUMERIC(18,4)`), confidence maps, source page refs, immutable `original_values` JSON, duplicate links, review & validation status | Composite indexes `(invoice_number_normalized, supplier_normalized)` and `(invoice_date, currency)` |
| `invoice_line_items` | Line-level `description`, `quantity`, `unit_price`, `tax`, `line_total`, `confidence`, `source_page` | FK to `invoices` (`CASCADE`) |
| `invoice_corrections` | Immutable manual edit log (`field_name`, `old_value`, `new_value`, `reason`, `corrected_by_id`, `created_at`) | FK to `invoices` (`CASCADE`), FK to `users` (`SET NULL`) |
| `validation_errors` | Financial validation findings (`rule_code`, `category`, `field_name`, `expected_value`, `actual_value`, `difference`, `severity`, `status`, resolution metadata) | Indexes on `invoice_id`, `document_id`, `rule_code`, `severity`, `status` |
| `cross_verifications` | PDF-to-PDF and PDF-to-Excel comparison headers (`verification_type`, `status`, `match_score`, `summary`) | FKs to source/target `documents` (`CASCADE`) |
| `verification_results` | Record-, field-, and line-item-level diff rows (`source_value`, `target_value`, `difference`, `similarity`, `status`) | FK to `cross_verifications` (`CASCADE`) |
| `processing_jobs` | Async job tracking (`queued`, `processing`, `validating`, `completed`, `needs_review`, `failed`), `progress`, `attempts`, `error_message` | Indexes on `document_id`, `status`, `task_id` |
| `audit_logs` | Immutable security & operational audit trail (login, upload, edit, verify, role change, delete) | Indexes on `user_id`, `action`, `entity_type`, `created_at` |
| `alembic_version` | Schema migration revision tracking (`021a4d000d49`) | Primary key `version_num` |
