# AI Prompts, Guardrails & Development Disclosure — NothiAI

This document transparently discloses (1) the AI models, prompts, and anti-hallucination guardrails built into **NothiAI**, (2) the exact runtime boundary between Live AI, Mocked AI, and deterministic heuristic fallback, and (3) how AI coding assistance was used during engineering.

---

## 1. Runtime AI Architecture & Provider Support

NothiAI integrates a provider-agnostic HTTPS LLM client (`backend/app/ai/llm_client.py`) configured strictly via environment variables (`LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY`, `LLM_BASE_URL`):

- **Supported Providers**: OpenAI (`/chat/completions`), Google Gemini (`:generateContent`), Anthropic (`/messages`), or `none` (deterministic fallback).
- **Resilience**: Controlled retries with exponential backoff and `Retry-After` respect on transient `429`/`5xx`/timeouts; immediate fail-fast on non-retryable `401 Unauthorized` and `429 insufficient_quota` (`credit_balance_exhausted`).
- **Deterministic Boundaries**: LLMs are **never** trusted for financial arithmetic (`Decimal` rules in `financial_calc.py` and `validation_engine.py`), duplicate detection, or primary record reconciliation (`verification_engine.py`).

### Runtime Verification Status (Honest Disclosure)
- **Live OpenAI API**: Configured in local gitignored `backend/.env`, reached OpenAI over HTTPS, and returned `429 insufficient_quota` (`You have no credits remaining`). Fail-fast handling and graceful fallback to `rules-v1` were verified live.
- **Mocked AI Providers**: OpenAI, Gemini, and Anthropic request/response adapters, retry backoff, malformed JSON retry-with-feedback, phantom line-item rejection, and suspicious OCR flagging are verified via `httpx.MockTransport` in `backend/tests/test_production_readiness.py` and `backend/tests/test_extraction_and_review_fixes.py`.
- **Heuristic Fallback (`rules-v1`) + `RapidOCR`**: All measured benchmark accuracy (`98.08%`) and live browser acceptance runs (`11/11 PASS`) executed cleanly using `RapidOCR` + `rules-v1`.

---

## 2. Versioned Prompts (`backend/app/ai/extraction_prompt.py`)

### A. Structured Invoice Extraction (`invoice-extraction-v1`)

- **Purpose**: Extract structured financial fields (`invoice_number`, `invoice_date`, `supplier_name`, `customer_name`, `subtotal`, `tax`, `discount`, `other_charges`, `total`, `currency`, `line_items`) with per-field confidence, page references, and `uncertain_fields`.
- **Strict Anti-Hallucination Rules in System Prompt**:
  1. Extract ONLY information explicitly printed in the source text; never guess, infer, compute, or invent values or extra line items. Set missing values to `null`.
  2. Never perform arithmetic to fill missing amounts.
  3. Copy amounts without currency symbols or thousands separators; preserve negative/parenthesized amounts.
  4. Format dates as ISO `YYYY-MM-DD`; flag ambiguous day/month formats in `uncertain_fields`.
  5. Return a single strict JSON object conforming to `LLMInvoiceResponse`.
- **Retry-with-Feedback**: If Pydantic validation fails, the exact validator error string is fed back to the model for bounded retries (`LLM_MAX_RETRIES`).

### B. Ambiguous Record Disambiguation (`record-match-v1`)

- **Purpose**: Optional AI-assisted candidate selection during Cross-Document Verification **only** when deterministic exact/normalized matching leaves ambiguous candidates (`AI_ASSISTED_MATCHING=true`). Never matches on amounts alone.

---

## 3. Anti-Hallucination Grounding & Guardrails (`backend/app/ai/response_validator.py`)

Every extraction result (LLM or heuristic) passes through `normalize_and_ground()`:
1. **Tabular-Safe Source-Text Grounding**: Verifies extracted amounts, invoice numbers, dates, party names, and line-item descriptions/totals against the preserved raw OCR/PDF text without merging adjacent table columns.
2. **Phantom Line-Item Rejection**: LLM-produced line items whose description, unit price, and line total are all absent from the source text are dropped with an explicit warning.
3. **Suspicious OCR Divergence Detection**: Cross-checks extracted `subtotal` against line-item sums and `total` against `subtotal + tax + other_charges − discount` to detect OCR digit insertions (e.g., `195.00` misread as `1905.00`), flagging the field in `uncertain_fields` for manual review without silently altering source values.
4. **Immutable Auditability**: Original extracted values are snapshotted into `invoices.original_values`, raw OCR text is preserved in `extracted_texts`, and original uploaded binaries are never modified.

---

## 4. AI-Assisted Development Disclosure

AI engineering assistance (**Antigravity / Google DeepMind**) was used during development for full-stack architecture planning, code authoring, debugging, automated test generation, Playwright acceptance automation, and documentation drafting. Every module, bug fix, migration, API endpoint, UI workflow, and benchmark metric was executed and verified directly against the local Python, Node.js, Playwright, and PostgreSQL 19 runtimes; no test outputs or evaluation metrics were fabricated.
