import { apiFetch, uploadWithProgress } from "@/lib/api";
import type {
  AnalyticsMetrics,
  AuditLogItem,
  DashboardSummary,
  DocumentItem,
  DocumentPage,
  DocumentStatus,
  DocumentUploadResponse,
  InvoiceDetail,
  InvoiceSummary,
  LineItem,
  PaginatedResponse,
  ProcessingJob,
  SearchHit,
  SystemConfigInfo,
  TokenResponse,
  User,
  ValidationIssue,
  VerificationReport,
} from "@/types";

function qs(params: Record<string, string | number | boolean | undefined | null>): string {
  const sp = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") sp.set(k, String(v));
  });
  const str = sp.toString();
  return str ? `?${str}` : "";
}

export const authApi = {
  login: (email: string, password: string) =>
    apiFetch<TokenResponse>("/auth/login", { method: "POST", body: JSON.stringify({ email, password }) }),
  register: (email: string, full_name: string, password: string, role?: string) =>
    apiFetch<TokenResponse>("/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, full_name, password, role }),
    }),
  me: () => apiFetch<User>("/auth/me"),
  logout: () => apiFetch<{ message: string }>("/auth/logout", { method: "POST" }),
  changePassword: (current_password: string, new_password: string) =>
    apiFetch<{ message: string }>("/auth/change-password", {
      method: "POST",
      body: JSON.stringify({ current_password, new_password }),
    }),
  listUsers: () => apiFetch<User[]>("/auth/users"),
  createUser: (data: { email: string; full_name: string; password: string; role: string; is_active?: boolean }) =>
    apiFetch<User>("/auth/users", { method: "POST", body: JSON.stringify(data) }),
  updateUser: (id: number, data: Partial<Pick<User, "full_name" | "role" | "is_active">>) =>
    apiFetch<User>(`/auth/users/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  deleteUser: (id: number) => apiFetch<{ message: string }>(`/auth/users/${id}`, { method: "DELETE" }),
};

export const documentsApi = {
  upload: (files: File[], onProgress?: (pct: number) => void) => {
    const fd = new FormData();
    files.forEach((f) => fd.append("files", f));
    return uploadWithProgress<DocumentUploadResponse>("/documents/upload", fd, onProgress);
  },
  list: (params: { file_type?: string; status?: string; search?: string; page?: number; page_size?: number } = {}) =>
    apiFetch<PaginatedResponse<DocumentItem>>(`/documents${qs(params)}`),
  get: (id: number) => apiFetch<DocumentItem>(`/documents/${id}`),
  status: (id: number) => apiFetch<DocumentStatus>(`/documents/${id}/status`),
  pages: (id: number, page = 1, page_size = 50) =>
    apiFetch<PaginatedResponse<DocumentPage>>(`/documents/${id}/pages${qs({ page, page_size })}`),
  results: (id: number) =>
    apiFetch<{
      document: DocumentItem;
      status: DocumentStatus;
      invoices: InvoiceDetail[];
      jobs: ProcessingJob[];
    }>(`/documents/${id}/results`),
  reprocess: (id: number) => apiFetch<ProcessingJob>(`/documents/${id}/reprocess`, { method: "POST" }),
  delete: (id: number) => apiFetch<{ message: string }>(`/documents/${id}`, { method: "DELETE" }),
};

export const invoicesApi = {
  list: (
    params: {
      document_id?: number;
      supplier?: string;
      currency?: string;
      validation_status?: string;
      review_status?: string;
      is_duplicate?: boolean;
      search?: string;
      page?: number;
      page_size?: number;
    } = {}
  ) => apiFetch<PaginatedResponse<InvoiceSummary>>(`/invoices${qs(params)}`),
  get: (id: number) => apiFetch<InvoiceDetail>(`/invoices/${id}`),
  update: (
    id: number,
    data: {
      invoice_number?: string | null;
      invoice_date?: string | null;
      supplier_name?: string | null;
      customer_name?: string | null;
      subtotal?: string | null;
      tax?: string | null;
      discount?: string | null;
      other_charges?: string | null;
      total?: string | null;
      currency?: string | null;
      is_credit_note?: boolean;
      review_status?: string;
      line_items?: LineItem[];
      reason?: string;
    }
  ) => apiFetch<InvoiceDetail>(`/invoices/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  delete: (id: number) => apiFetch<{ message: string }>(`/invoices/${id}`, { method: "DELETE" }),
};

export const validationApi = {
  list: (
    params: {
      severity?: string;
      status?: string;
      category?: string;
      invoice_id?: number;
      document_id?: number;
      page?: number;
      page_size?: number;
    } = {}
  ) => apiFetch<PaginatedResponse<ValidationIssue>>(`/validation-errors${qs(params)}`),
  resolve: (id: number, status: "open" | "resolved" | "ignored", resolution_note?: string) =>
    apiFetch<ValidationIssue>(`/validation-errors/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ status, resolution_note }),
    }),
};

export const verificationsApi = {
  list: (params: { verification_type?: string; status?: string; page?: number; page_size?: number } = {}) =>
    apiFetch<PaginatedResponse<VerificationReport>>(`/verifications${qs(params)}`),
  create: (source_document_id: number, target_document_id: number, verification_type = "auto", notes?: string) =>
    apiFetch<VerificationReport>("/verifications", {
      method: "POST",
      body: JSON.stringify({ source_document_id, target_document_id, verification_type, notes }),
    }),
  get: (id: number) => apiFetch<VerificationReport>(`/verifications/${id}`),
  delete: (id: number) => apiFetch<{ message: string }>(`/verifications/${id}`, { method: "DELETE" }),
};

export const searchApi = {
  query: (params: {
    q?: string;
    mode?: "keyword" | "semantic" | "hybrid";
    file_type?: string;
    status?: string;
    supplier?: string;
    currency?: string;
    validation_status?: string;
    date_from?: string;
    date_to?: string;
    sort_by?: "relevance" | "date" | "total" | "newest";
    sort_dir?: "asc" | "desc";
    page?: number;
    page_size?: number;
  }) => apiFetch<PaginatedResponse<SearchHit>>(`/search${qs(params)}`),
};

export const jobsApi = {
  list: (params: { status?: string; document_id?: number; page?: number; page_size?: number } = {}) =>
    apiFetch<PaginatedResponse<ProcessingJob>>(`/jobs${qs(params)}`),
  retry: (id: number) => apiFetch<ProcessingJob>(`/jobs/${id}/retry`, { method: "POST" }),
};

export const analyticsApi = {
  dashboard: () => apiFetch<DashboardSummary>("/analytics/dashboard"),
  metrics: (params: { days?: number; file_type?: string } = {}) =>
    apiFetch<AnalyticsMetrics>(`/analytics/metrics${qs(params)}`),
  system: () => apiFetch<SystemConfigInfo>("/analytics/system"),
  auditLogs: (page = 1, page_size = 30) =>
    apiFetch<PaginatedResponse<AuditLogItem>>(`/analytics/audit-logs${qs({ page, page_size })}`),
};
