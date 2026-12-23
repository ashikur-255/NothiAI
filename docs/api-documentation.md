# REST API Documentation — NothiAI

- **Base URL:** `http://127.0.0.1:8000/api/v1`
- **Interactive OpenAPI / Swagger UI:** `http://127.0.0.1:8000/docs`
- **ReDoc:** `http://127.0.0.1:8000/redoc`
- **Authentication:** Bearer JWT (`Authorization: Bearer <access_token>`) required on all endpoints except `GET /health`, `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, and `POST /api/v1/auth/token`.

---

## Role-Based Access Control (RBAC) Matrix

New self-registered accounts default strictly to **`viewer`** (except the very first account on an empty database, which bootstraps as `admin`).

| Capability | `admin` | `finance_manager` | `reviewer` | `viewer` *(default)* |
| --- | :---: | :---: | :---: | :---: |
| View Dashboard, Documents, Invoices, Search & Analytics | Yes | Yes | Yes | Yes |
| Export Corrected Invoice (`PDF`, `JSON`, `CSV`) & Download Original | Yes | Yes | Yes | Yes |
| Upload Documents, Reprocess & Retry Jobs | Yes | Yes | Yes | No (`403`) |
| Edit Invoice Fields/Lines & Resolve Validation Issues | Yes | Yes | Yes | No (`403`) |
| Final Approve / Reject Invoices | Yes | Yes | No (`403`) | No (`403`) |
| Run Cross-Document Verification (`POST /verifications`) | Yes | Yes | No (`403`) | No (`403`) |
| View Security Audit Logs & Runtime System Config | Yes | Yes | No (`403`) | No (`403`) |
| Delete Documents, Invoices & Verifications | **Yes** | No (`403`) | No (`403`) | No (`403`) |
| Full User Management CRUD (Create, Role, Toggle, Delete) | **Yes** | No (`403`) | No (`403`) | No (`403`) |

---

## Endpoint Reference

### System
- `GET /health` — Service health probe (`{"status": "ok", "service": "NothiAI"}`).

### Authentication & Users (`/api/v1/auth`)
- `POST /api/v1/auth/register` (`201`) — Register a new user (forced to `viewer` when an Admin already exists) and return JWT.
- `POST /api/v1/auth/login` (`200`) — Authenticate with `{ email, password }` and return JWT.
- `POST /api/v1/auth/logout` (`200`) — Increment `token_version` to revoke active JWTs immediately.
- `GET /api/v1/auth/me` (`200`) — Return authenticated user profile.
- `GET /api/v1/auth/permissions` (`200`) — Return current role permissions and full 4-role capability matrix.
- `POST /api/v1/auth/change-password` (`200`) — Update password and revoke all prior JWTs.
- `GET /api/v1/auth/users` (`200`, Admin) — List all users.
- `POST /api/v1/auth/users` (`201`, Admin) — Create a user directly with a chosen role.
- `PATCH /api/v1/auth/users/{user_id}` (`200`, Admin) — Update name, role, or `is_active` status.
- `DELETE /api/v1/auth/users/{user_id}` (`200`, Admin) — Delete a non-self user account (records preserved via `SET NULL`).

### Documents (`/api/v1/documents`)
- `POST /api/v1/documents/upload` (`201`, Reviewer+) — Multipart multi-file upload (`files[]`) supporting PDF, JPG, PNG, TIFF, XLSX, XLS, CSV with magic-byte validation and SHA-256 deduplication.
- `GET /api/v1/documents` (`200`) — Paginated document list (`file_type`, `status`, `search`, `page`, `page_size`).
- `GET /api/v1/documents/{id}` (`200`) — Document metadata.
- `GET /api/v1/documents/{id}/status` (`200`) — Live job progress %, current step, and error info.
- `GET /api/v1/documents/{id}/results` (`200`) — Document metadata + extracted invoices (with calculated totals & duplicate matches) + job history.
- `GET /api/v1/documents/{id}/pages` (`200`) — Paginated original OCR/extracted page text, tables, and OCR confidence.
- `GET /api/v1/documents/{id}/file` (`200`) — Download immutable original uploaded file.
- `GET /api/v1/documents/{id}/pages/{page_number}/image?zoom=2.0` (`200`) — Rendered PNG preview of a PDF or image page.
- `POST /api/v1/documents/{id}/reprocess` (`200`, Reviewer+) — Queue a fresh extraction job from the immutable source file.
- `DELETE /api/v1/documents/{id}` (`200`, Admin) — Permanently delete document, storage object, and derived records.

### Invoices (`/api/v1/invoices`)
- `GET /api/v1/invoices` (`200`) — Paginated invoices (`document_id`, `supplier`, `currency`, `validation_status`, `review_status`, `is_duplicate`, `search`).
- `GET /api/v1/invoices/{id}` (`200`) — Full invoice detail including line items, `original_values`, `calculated_subtotal`, `calculated_total`, `subtotal_manual_override`, `subtotal_discrepancy`, `duplicate_matches`, `validation_issues`, and `corrections`.
- `PATCH /api/v1/invoices/{id}` (`200`, Reviewer+; `approved`/`rejected` requires Finance Manager+) — Save manual corrections with audit trail and rerun validation.
- `POST /api/v1/invoices/{id}/revalidate` (`200`, Reviewer+) — Rerun deterministic validation rules.
- `GET /api/v1/invoices/{id}/export?format=json|csv|pdf` (`200`) — Explicitly export corrected structured invoice as JSON, CSV, or branded A4 PDF (never modifies the original file).
- `DELETE /api/v1/invoices/{id}` (`200`, Admin) — Permanently delete an extracted invoice record.

### Validation (`/api/v1/validation-errors`)
- `GET /api/v1/validation-errors` (`200`) — Paginated validation issues (`severity`, `status`, `category`, `invoice_id`, `document_id`).
- `PATCH /api/v1/validation-errors/{id}` (`200`, Reviewer+) — Resolve, ignore, or reopen a validation issue with audit note.

### Cross-Document Verification (`/api/v1/verifications`)
- `GET /api/v1/verifications` (`200`) — Paginated verification reports.
- `POST /api/v1/verifications` (`201`, Finance Manager+) — Run PDF-to-PDF or PDF-to-Excel/CSV verification.
- `GET /api/v1/verifications/{id}` (`200`) — Detailed comparison report with record, field, and line-item diff rows.
- `DELETE /api/v1/verifications/{id}` (`200`, Admin) — Permanently delete a verification report.

### Search, Jobs & Analytics
- `GET /api/v1/search` (`200`) — Unified `keyword`, `semantic`, and `hybrid` search with filters and sorting.
- `GET /api/v1/jobs` (`200`) / `GET /api/v1/jobs/{id}` (`200`) / `POST /api/v1/jobs/{id}/retry` (`200`, Reviewer+).
- `GET /api/v1/analytics/dashboard` (`200`) — Live dashboard counts, 14-day chart, recent uploads, activity, and verifications.
- `GET /api/v1/analytics/metrics` (`200`) — Measured accuracy, success/failure rates, latency, financial volume, top suppliers, and review funnel (`days`, `file_type`).
- `GET /api/v1/analytics/system` (`200`, Finance Manager+) — Active runtime configuration (secrets never exposed).
- `GET /api/v1/analytics/audit-logs` (`200`, Finance Manager+) — Paginated immutable audit logs.
