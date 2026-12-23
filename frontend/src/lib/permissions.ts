import type { UserRole } from "@/types";

export interface RolePermissions {
  viewWorkspace: boolean;
  uploadDocuments: boolean;
  reprocessDocuments: boolean;
  deleteDocuments: boolean;
  editInvoices: boolean;
  approveInvoices: boolean;
  deleteInvoices: boolean;
  resolveValidation: boolean;
  runVerifications: boolean;
  deleteVerifications: boolean;
  retryJobs: boolean;
  viewAuditLogs: boolean;
  viewSystemConfig: boolean;
  manageUsers: boolean;
}

export const ROLE_LABELS: Record<UserRole, string> = {
  admin: "Admin",
  finance_manager: "Finance Manager",
  reviewer: "Document Reviewer",
  viewer: "Viewer",
};

export const ROLE_DESCRIPTIONS: Record<UserRole, string> = {
  admin: "Full CRUD control across all documents, invoices, verifications, audit logs, and user/role management.",
  finance_manager:
    "Upload & review documents, approve/reject invoices, run cross-verifications, and inspect audit logs (no destructive deletes or user management).",
  reviewer:
    "Upload documents, reprocess/retry jobs, edit extracted invoice fields, and resolve validation alerts (no final approval, verification runs, or deletes).",
  viewer: "Default role for new accounts. Strictly read-only access to dashboards, documents, invoices, reports, and search.",
};

export const ROLE_BADGE_CLASS: Record<UserRole, string> = {
  admin: "border-indigo-200 bg-indigo-50 text-indigo-700",
  finance_manager: "border-emerald-200 bg-emerald-50 text-emerald-700",
  reviewer: "border-amber-200 bg-amber-50 text-amber-800",
  viewer: "border-slate-200 bg-slate-100 text-slate-700",
};

export const ROLE_PERMISSIONS_MAP: Record<UserRole, RolePermissions> = {
  admin: {
    viewWorkspace: true,
    uploadDocuments: true,
    reprocessDocuments: true,
    deleteDocuments: true,
    editInvoices: true,
    approveInvoices: true,
    deleteInvoices: true,
    resolveValidation: true,
    runVerifications: true,
    deleteVerifications: true,
    retryJobs: true,
    viewAuditLogs: true,
    viewSystemConfig: true,
    manageUsers: true,
  },
  finance_manager: {
    viewWorkspace: true,
    uploadDocuments: true,
    reprocessDocuments: true,
    deleteDocuments: false,
    editInvoices: true,
    approveInvoices: true,
    deleteInvoices: false,
    resolveValidation: true,
    runVerifications: true,
    deleteVerifications: false,
    retryJobs: true,
    viewAuditLogs: true,
    viewSystemConfig: true,
    manageUsers: false,
  },
  reviewer: {
    viewWorkspace: true,
    uploadDocuments: true,
    reprocessDocuments: true,
    deleteDocuments: false,
    editInvoices: true,
    approveInvoices: false,
    deleteInvoices: false,
    resolveValidation: true,
    runVerifications: false,
    deleteVerifications: false,
    retryJobs: true,
    viewAuditLogs: false,
    viewSystemConfig: false,
    manageUsers: false,
  },
  viewer: {
    viewWorkspace: true,
    uploadDocuments: false,
    reprocessDocuments: false,
    deleteDocuments: false,
    editInvoices: false,
    approveInvoices: false,
    deleteInvoices: false,
    resolveValidation: false,
    runVerifications: false,
    deleteVerifications: false,
    retryJobs: false,
    viewAuditLogs: false,
    viewSystemConfig: false,
    manageUsers: false,
  },
};

export function getPermissions(role?: UserRole | null): RolePermissions {
  if (!role || !(role in ROLE_PERMISSIONS_MAP)) {
    return ROLE_PERMISSIONS_MAP.viewer;
  }
  return ROLE_PERMISSIONS_MAP[role];
}

export const PERMISSION_MATRIX_ROWS: {
  key: keyof RolePermissions;
  label: string;
  category: string;
}[] = [
  { key: "viewWorkspace", label: "View Dashboard, Documents, Invoices, Search & Analytics", category: "Read" },
  { key: "uploadDocuments", label: "Upload New Documents (PDF, Image, Excel, CSV)", category: "Documents" },
  { key: "reprocessDocuments", label: "Reprocess Documents & Retry Background Jobs", category: "Documents" },
  { key: "editInvoices", label: "Edit Extracted Invoice Fields & Line Items", category: "Invoices" },
  { key: "resolveValidation", label: "Resolve / Ignore / Reopen Validation Errors", category: "Validation" },
  { key: "approveInvoices", label: "Final Approve / Reject Extracted Invoices", category: "Finance" },
  { key: "runVerifications", label: "Run Cross-Document Verification (PDF-to-PDF / Excel)", category: "Finance" },
  { key: "viewAuditLogs", label: "View Security Audit Logs & Runtime Config", category: "Governance" },
  { key: "deleteDocuments", label: "Delete Documents (Permanent CRUD)", category: "Admin CRUD" },
  { key: "deleteInvoices", label: "Delete Extracted Invoices (Permanent CRUD)", category: "Admin CRUD" },
  { key: "deleteVerifications", label: "Delete Verification Reports (Permanent CRUD)", category: "Admin CRUD" },
  { key: "manageUsers", label: "Create, Edit Roles, Activate/Deactivate & Delete Users", category: "Admin CRUD" },
];
