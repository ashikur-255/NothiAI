# REST API Documentation

- **Base URL:** `http://localhost:8000/api/v1`
- **Interactive OpenAPI / Swagger UI:** `http://localhost:8000/docs`
- **ReDoc:** `http://localhost:8000/redoc`
- **Authentication:** Bearer JWT (`Authorization: Bearer <access_token>`) required on all endpoints except `GET /health`, `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, and `POST /api/v1/auth/token`.

## Roles & Permissions

| Role | View Data & Search | Upload / Reprocess / Verify | Edit Invoices & Resolve Issues | Delete Documents & Audit Logs | Manage Users |
| --- | :---: | :---: | :---: | :---: | :---: |
| `viewer` | Yes | No | No | No | No |
| `reviewer` | Yes | Yes | Yes | No | No |
| `finance_manager` | Yes | Yes | Yes | Yes | No |
| `admin` | Yes | Yes | Yes | Yes | Yes |

## Endpoints

### System
- `GET /health` — Service health probe.

### Authentication (`/api/v1/auth`)
- `POST /api/v1/auth/register` (`201`) — Register a user and return JWT. The first registered account becomes `admin`.
- `POST /api/v1/auth/login` (`200`) — Authenticate with `{ email, password }` and return JWT.
- `POST /api/v1/auth/logout` (`200`) — Increment `token_version` to revoke active JWTs.
- `GET /api/v1/auth/me` (`200`) — Current authenticated user profile.
- `POST /api/v1/auth/change-password` (`200`) — Change password and revoke prior tokens.
- `GET /api/v1/auth/users` (`200`, Admin) — List all users.
- `PATCH /api/v1/auth/users/{user_id}` (`200`, Admin) — Update role or active status.

### Documents (`/api/v1/documents`)
- `POST /api/v1/documents/upload` (`201`, Reviewer+) — Multipart multi-file upload (`files[]`). Validates magic bytes, MIME, integrity, SHA-256 deduplication, stores binary, and queues background jobs.
- `GET /api/v1/documents` (`200`) — Paginated listing with filters (`file_type`, `status`, `search`, `page`, `page_size`).
- `GET /api/v1/documents/{id}` (`200`) — Document metadata.
- `GET /api/v1/documents/{id}/status` (`200`) — Live processing status, progress %, current step, and error info.
- `GET /api/v1/documents/{id}/results` (`200`) — Full extracted invoices, validation issues, and job history for a document.
- `GET /api/v1/documents/{id}/pages` (`200`) — Paginated extracted page text, tables, and OCR confidence.
- `GET /api/v1/documents/{id}/file` (`200`) — Stream original uploaded binary.
- `GET /api/v1/documents/{id}/pages/{page_number}/image?zoom=1.5` (`200`) — Rendered PNG preview of a PDF or image page.
- `POST /api/v1/documents/{id}/reprocess` (`200`, Reviewer+) — Queue a fresh processing job.
- `DELETE /api/v1/documents/{id}` (`200`, Finance Manager+) — Delete document, storage object, and derived records.

### Invoices (`/api/v1/invoices`)
- `GET /api/v1/invoices` (`200`) — Paginated invoices with filters (`document_id`, `supplier`, `currency`, `validation_status`, `review_status`, `is_duplicate`, `search`).
- `GET /api/v1/invoices/{id}` (`200`) — Invoice detail including line items, `original_values`, `field_confidence`, `field_sources`, `validation_issues`, and `corrections`.
- `PATCH /api/v1/invoices/{id}` (`200`, Reviewer+) — Apply manual corrections to header fields and/or line items with `reason`, record immutable `InvoiceCorrection` rows, and re-run financial validation.
- `POST /api/v1/invoices/{id}/revalidate` (`200`, Reviewer+) — Re-run deterministic financial validation rules on an existing invoice.

### Validation (`/api/v1/validation-errors`)
- `GET /api/v1/validation-errors` (`200`) — Paginated validation errors/warnings (`severity`, `status`, `category`, `invoice_id`, `document_id`).
- `PATCH /api/v1/validation-errors/{id}` (`200`, Reviewer+) — Update resolution status (`open` | `resolved` | `ignored`) with optional note.

### Cross-Document Verification (`/api/v1/verifications`)
- `GET /api/v1/verifications` (`200`) — Paginated verification reports.
- `POST /api/v1/verifications` (`201`, Reviewer+) — Compare two documents (`source_document_id`, `target_document_id`, `verification_type`: `auto` | `pdf_to_pdf` | `pdf_to_excel`).
- `GET /api/v1/verifications/{id}` (`200`) — Detailed verification report with field & line-item comparison rows.

### Search (`/api/v1/search`)
- `GET /api/v1/search` (`200`) — Unified keyword, semantic, and hybrid search (`q`, `mode`, `file_type`, `status`, `supplier`, `currency`, `validation_status`, `date_from`, `date_to`, `min_total`, `max_total`, `sort_by`, `sort_dir`, `page`, `page_size`).

### Background Jobs (`/api/v1/jobs`)
- `GET /api/v1/jobs` (`200`) — Paginated processing jobs (`status`, `document_id`).
- `GET /api/v1/jobs/{id}` (`200`) — Single job details.
- `POST /api/v1/jobs/{id}/retry` (`200`, Reviewer+) — Requeue a failed or completed document job.

### Analytics & System (`/api/v1/analytics`)
- `GET /api/v1/analytics/dashboard` (`200`) — Real-time dashboard KPIs, 14-day chart, recent uploads, activity, and verifications.
- `GET /api/v1/analytics/metrics` (`200`) — Measured accuracy, success rate, failure rate, avg/p95 processing latency, and breakdowns.
- `GET /api/v1/analytics/system` (`200`) — Active runtime configuration (DB dialect, OCR engine, LLM provider status — no secrets).
- `GET /api/v1/analytics/audit-logs` (`200`, Finance Manager+) — Paginated audit log records.

## Example API Usage (`curl`)

```bash
# 1. Login and capture Bearer token
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@example.com","password":"YourStrongPassword!"}' | jq -r .access_token)

# 2. Upload multiple documents (PDF + Excel ledger)
curl -X POST http://localhost:8000/api/v1/documents/upload \
  -H "Authorization: Bearer $TOKEN" \
  -F "files=@invoice_1001.pdf" \
  -F "files=@ledger_q1.xlsx"

# 3. Poll document processing status
curl -H "Authorization: Bearer $TOKEN" http://localhost:8000/api/v1/documents/1/status

# 4. Run PDF-to-Excel cross-document verification
curl -X POST http://localhost:8000/api/v1/verifications \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"source_document_id": 1, "target_document_id": 2, "verification_type": "auto"}'

# 5. Semantic + keyword hybrid search
curl -H "Authorization: Bearer $TOKEN" \
  "http://localhost:8000/api/v1/search?q=hydraulic+bearings&mode=hybrid"
```
