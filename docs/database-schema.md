# Database Schema — AI-Powered Document Intelligence System

The relational schema uses PostgreSQL 16 with `pgvector` (and supports SQLite in local development/testing via portable SQLAlchemy types). Migrations are managed by Alembic (`backend/app/database/migrations/`).

All monetary fields use `NUMERIC(18, 4)` (`Decimal`) to eliminate floating-point rounding errors. Original uploaded files are stored outside the database in `storage/` and referenced via `documents.storage_key`.

## Entity-Relationship Diagram

```mermaid
erDiagram
    USERS ||--o{ DOCUMENTS : uploads
    USERS ||--o{ INVOICES : reviews
    USERS ||--o{ INVOICE_CORRECTIONS : records
    USERS ||--o{ AUDIT_LOGS : triggers

    DOCUMENTS ||--o{ DOCUMENT_PAGES : has
    DOCUMENTS ||--o{ EXTRACTED_TEXTS : has
    DOCUMENTS ||--o{ DOCUMENT_CHUNKS : indexes
    DOCUMENTS ||--o{ INVOICES : produces
    DOCUMENTS ||--o{ PROCESSING_JOBS : tracks
    DOCUMENTS ||--o{ CROSS_VERIFICATIONS : "source / target"

    DOCUMENT_PAGES ||--o{ EXTRACTED_TEXTS : yields

    INVOICES ||--o{ INVOICE_LINE_ITEMS : contains
    INVOICES ||--o{ VALIDATION_ERRORS : triggers
    INVOICES ||--o{ INVOICE_CORRECTIONS : audits
    INVOICES ||--o{ VERIFICATION_RESULTS : compares

    CROSS_VERIFICATIONS ||--o{ VERIFICATION_RESULTS : details
```

## Table Summary

| Table | Purpose | Key Constraints & Indexes |
| --- | --- | --- |
| `users` | Accounts, hashed passwords, RBAC role (`admin`, `finance_manager`, `reviewer`, `viewer`), `token_version` | Unique `email`, index on `role` |
| `documents` | Uploaded file metadata, SHA-256 hash, storage key, processing timing, OCR flags, errors/warnings | Unique `sha256`, unique `storage_key`, indexes on `file_type`, `status`, `created_at` |
| `document_pages` | Per-page (or per-sheet) metadata, dimensions, extraction method (`text`, `ocr`, `spreadsheet`, `csv`), OCR confidence | Unique `(document_id, page_number)` |
| `extracted_texts` | Raw extracted page text and structured table arrays | FK to `documents` and `document_pages` (`CASCADE`) |
| `document_chunks` | Chunked page text + 384-dim `vector(384)` embeddings for semantic search | Composite index `(document_id, page_number)` |
| `invoices` | Structured financial header fields (`NUMERIC(18,4)`), confidence maps, source page refs, immutable `original_values` JSON, duplicate ref, review/validation statuses | Composite indexes `(invoice_number_normalized, supplier_normalized)` and `(invoice_date, currency)` |
| `invoice_line_items` | Line-level description, quantity, unit price, tax, line total, confidence, source page | FK to `invoices` (`CASCADE`) |
| `invoice_corrections` | Immutable manual edit trail (`field_name`, `old_value`, `new_value`, `reason`, `corrected_by_id`) | FK to `invoices` (`CASCADE`) |
| `validation_errors` | Financial validation findings (`rule_code`, `category`, `field_name`, `expected_value`, `actual_value`, `difference`, `severity`, `status`, resolution metadata) | Indexes on `invoice_id`, `document_id`, `rule_code`, `severity`, `status` |
| `cross_verifications` | PDF-to-PDF and PDF-to-Excel comparison headers (`status`, `match_score`, `summary`) | FKs to source/target `documents` |
| `verification_results` | Record-, field-, and line-item-level comparison rows (`source_value`, `target_value`, `difference`, `similarity`, `status`) | FK to `cross_verifications` (`CASCADE`) |
| `processing_jobs` | Async job lifecycle (`queued`, `processing`, `validating`, `completed`, `needs_review`, `failed`), progress %, attempts, error details, heartbeat | Indexes on `document_id`, `status`, `task_id` |
| `audit_logs` | Security and operational trail (login, upload, edit, verify, role change, delete) | Indexes on `user_id`, `action`, `entity_type`, `created_at` |
