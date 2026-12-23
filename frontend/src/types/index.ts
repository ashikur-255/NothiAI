export type UserRole = "admin" | "finance_manager" | "reviewer" | "viewer";

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
  last_login_at: string | null;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

export interface DocumentItem {
  id: number;
  original_filename: string;
  file_type: "pdf" | "image" | "excel" | "csv" | string;
  mime_type: string;
  extension: string;
  file_size: number;
  sha256: string;
  status: string;
  page_count: number | null;
  is_scanned: boolean;
  ocr_used: boolean;
  processing_started_at: string | null;
  processing_completed_at: string | null;
  processing_time_ms: number | null;
  error_code: string | null;
  error_message: string | null;
  warnings: string[] | null;
  metadata: Record<string, unknown> | null;
  uploaded_by_id: number | null;
  created_at: string;
  updated_at: string;
}

export interface DocumentUploadItem {
  filename: string;
  status: "queued" | "duplicate" | "rejected";
  document: DocumentItem | null;
  job_id: number | null;
  duplicate_of_id: number | null;
  error: string | null;
}

export interface DocumentUploadResponse {
  uploaded: number;
  duplicates: number;
  rejected: number;
  items: DocumentUploadItem[];
}

export interface DocumentStatus {
  document_id: number;
  status: string;
  page_count: number | null;
  processing_time_ms: number | null;
  error_code: string | null;
  error_message: string | null;
  job_id: number | null;
  job_status: string | null;
  progress: number;
  current_step: string | null;
  attempts: number;
  max_attempts: number;
}

export interface DocumentPage {
  id: number;
  page_number: number;
  label: string | null;
  width: number | null;
  height: number | null;
  extraction_method: string;
  ocr_confidence: number | null;
  text_length: number;
  table_count: number;
  text: string;
  tables: string[][][] | null;
}

export interface LineItem {
  id?: number;
  line_number: number;
  description: string | null;
  quantity: string | null;
  unit_price: string | null;
  tax: string | null;
  line_total: string | null;
  confidence?: number | null;
  source_page?: number | null;
}

export interface ValidationIssue {
  id: number;
  invoice_id: number;
  document_id: number;
  rule_code: string;
  category: string;
  field_name: string | null;
  expected_value: string | null;
  actual_value: string | null;
  difference: string | null;
  severity: "error" | "warning" | "info" | string;
  message: string;
  status: "open" | "resolved" | "ignored" | string;
  resolved_by_id: number | null;
  resolved_at: string | null;
  resolution_note: string | null;
  created_at: string;
  invoice_number?: string | null;
  document_name?: string | null;
}

export interface InvoiceCorrection {
  id: number;
  invoice_id: number;
  line_item_id: number | null;
  field_name: string;
  old_value: string | null;
  new_value: string | null;
  reason: string | null;
  corrected_by_id: number | null;
  corrected_by_name: string | null;
  created_at: string;
}

export interface InvoiceSummary {
  id: number;
  document_id: number;
  document_name: string | null;
  source_type: string;
  source_page_start: number | null;
  source_page_end: number | null;
  source_reference: string | null;
  invoice_number: string | null;
  invoice_date: string | null;
  supplier_name: string | null;
  customer_name: string | null;
  subtotal: string | null;
  tax: string | null;
  discount: string | null;
  other_charges: string | null;
  total: string | null;
  currency: string | null;
  is_credit_note: boolean;
  extraction_provider: string | null;
  extraction_model: string | null;
  overall_confidence: number | null;
  review_status: string;
  validation_status: string;
  is_duplicate: boolean;
  duplicate_of_id: number | null;
  validation_error_count: number;
  created_at: string;
  updated_at: string;
}

export interface DuplicateMatch {
  invoice_id: number;
  document_id: number;
  document_name: string | null;
  file_type: string | null;
  source_type: string;
  match_kind: "same_document" | "duplicate_source_document" | "cross_verification_pair";
  total: string | null;
  currency: string | null;
  created_at: string;
}

export interface InvoiceDetail extends InvoiceSummary {
  prompt_version: string | null;
  field_confidence: Record<string, number | null> | null;
  field_sources: Record<string, number | null> | null;
  uncertain_fields: string[] | null;
  extraction_warnings: string[] | null;
  original_values: Record<string, unknown> | null;
  reviewed_by_id: number | null;
  reviewed_at: string | null;
  calculated_subtotal: string | null;
  calculated_total: string | null;
  subtotal_manual_override: boolean;
  subtotal_discrepancy: string | null;
  duplicate_matches: DuplicateMatch[];
  line_items: LineItem[];
  validation_issues: ValidationIssue[];
  corrections: InvoiceCorrection[];
}

export interface VerificationResultRow {
  id: number;
  record_key: string | null;
  source_invoice_id: number | null;
  target_invoice_id: number | null;
  scope: string;
  field_name: string;
  source_value: string | null;
  target_value: string | null;
  status: string;
  difference: string | null;
  similarity: number | null;
  note: string | null;
}

export interface VerificationReport {
  id: number;
  verification_type: string;
  source_document_id: number;
  target_document_id: number;
  source_document_name: string | null;
  target_document_name: string | null;
  status: string;
  match_score: number | null;
  summary: Record<string, number | string> | null;
  notes: string | null;
  created_by_id: number | null;
  created_at: string;
  results: VerificationResultRow[];
}

export interface ProcessingJob {
  id: number;
  document_id: number;
  document_name: string | null;
  job_type: string;
  status: string;
  progress: number;
  current_step: string | null;
  task_id: string | null;
  attempts: number;
  max_attempts: number;
  error_message: string | null;
  error_details: Record<string, unknown> | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface SearchHit {
  document_id: number;
  document_name: string;
  file_type: string;
  document_status: string;
  invoice_id: number | null;
  invoice_number: string | null;
  invoice_date: string | null;
  supplier_name: string | null;
  customer_name: string | null;
  total: string | null;
  currency: string | null;
  validation_status: string | null;
  page_number: number | null;
  snippet: string | null;
  score: number;
  match_type: string;
}

export interface DashboardSummary {
  counts: {
    total_documents: number;
    successfully_processed: number;
    processing: number;
    failed_documents: number;
    pending_reviews: number;
    total_invoices: number;
    validation_errors: number;
    duplicate_invoices: number;
  };
  processing_chart: Array<{
    date: string;
    completed: number;
    needs_review: number;
    failed: number;
    processing: number;
    total: number;
  }>;
  validation_summary: Array<{ category: string; count: number }>;
  recent_uploads: Array<{
    id: number;
    original_filename: string;
    file_type: string;
    file_size: number;
    status: string;
    processing_time_ms: number | null;
    created_at: string;
  }>;
  recent_activity: Array<{
    id: number;
    document_id: number;
    document_name: string | null;
    status: string;
    progress: number;
    current_step: string | null;
    created_at: string;
  }>;
  recent_verifications: Array<{
    id: number;
    verification_type: string;
    source_document_id: number;
    target_document_id: number;
    source_document_name: string | null;
    target_document_name: string | null;
    status: string;
    match_score: number | null;
    created_at: string;
  }>;
}

export interface AnalyticsMetrics {
  document_success_rate_pct: number | null;
  failure_rate_pct: number | null;
  total_documents: number;
  succeeded_documents: number;
  failed_documents: number;
  total_invoices: number;
  avg_processing_time_ms: number | null;
  median_processing_time_ms: number | null;
  p95_processing_time_ms: number | null;
  ocr_avg_ms: number | null;
  ocr_documents_count: number;
  field_extraction_accuracy_pct: number | null;
  evaluated_fields_count: number;
  reviewed_invoices_count: number;
  avg_extraction_confidence_pct: number | null;
  avg_verification_match_score_pct: number | null;
  total_verifications: number;
  financial_volume: Array<{
    currency: string;
    total_amount: number;
    total_tax: number;
    invoice_count: number;
  }>;
  top_suppliers: Array<{
    supplier_name: string;
    invoice_count: number;
    total_amount: number;
    currency: string;
    open_issues: number;
  }>;
  validation_health: {
    valid: number;
    warnings: number;
    errors: number;
    open_issues: number;
    resolved_issues: number;
  };
  review_funnel: {
    approved: number;
    needs_review: number;
    pending: number;
    rejected: number;
  };
  daily_trend: Array<{
    date: string;
    documents: number;
    invoices: number;
    avg_ms: number;
  }>;
  by_file_type: Array<{ file_type: string; count: number; avg_ms: number | null; pages_total: number }>;
  by_validation_rule: Array<{ rule_code: string; severity: string; count: number }>;
  by_provider: Array<{ provider: string; count: number }>;
  by_verification_status: Array<{ status: string; count: number }>;
}

export interface SystemConfigInfo {
  environment: string;
  database_dialect: string;
  task_backend: string;
  ocr_engine: string;
  llm_provider: string;
  llm_configured: boolean;
  llm_model: string;
  heuristic_fallback: boolean;
  embedding_provider: string;
  embedding_dim: number;
  max_upload_size_mb: number;
  amount_tolerance_abs: number;
  amount_tolerance_pct: number;
}

export interface AuditLogItem {
  id: number;
  user_id: number | null;
  user_email: string | null;
  action: string;
  entity_type: string;
  entity_id: string | null;
  details: Record<string, unknown> | null;
  ip_address: string | null;
  created_at: string;
}
