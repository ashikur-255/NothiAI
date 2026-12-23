"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import {
  AlertTriangle,
  ArrowLeft,
  Eye,
  FileDown,
  FileText,
  GitCompare,
  History,
  Trash2,
} from "lucide-react";
import { useAuth } from "@/hooks/use-auth";
import { apiFetchBlobUrl } from "@/lib/api";
import { getPermissions } from "@/lib/permissions";
import { invoicesApi } from "@/services/api";
import type { InvoiceDetail } from "@/types";
import { InvoiceEditor } from "@/components/invoices/invoice-editor";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { PageHero } from "@/components/ui/page-hero";
import { StatusBadge } from "@/components/ui/status-badge";
import { formatDateTime, formatMoney } from "@/utils/format";

const MATCH_KIND_META: Record<string, { label: string; style: string }> = {
  duplicate_source_document: {
    label: "Duplicate Source Document",
    style: "border-amber-200 bg-amber-50 text-amber-800",
  },
  same_document: {
    label: "Repeated Record (Same Doc)",
    style: "border-orange-200 bg-orange-50 text-orange-800",
  },
  cross_verification_pair: {
    label: "Cross-Verification Pair",
    style: "border-blue-200 bg-blue-50 text-blue-700",
  },
};

export default function InvoiceDetailPage() {
  const { user } = useAuth();
  const perms = getPermissions(user?.role);
  const router = useRouter();
  const params = useParams();
  const invoiceId = Number(params.id);

  const [invoice, setInvoice] = useState<InvoiceDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [deleting, setDeleting] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const inv = await invoicesApi.get(invoiceId);
      setInvoice(inv);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load invoice");
    } finally {
      setLoading(false);
    }
  }, [invoiceId]);

  useEffect(() => {
    load();
  }, [load]);

  async function handleDelete() {
    if (!invoice) return;
    if (!confirm(`Permanently delete invoice ${invoice.invoice_number || `#${invoice.id}`}?`)) return;
    setDeleting(true);
    setError(null);
    try {
      await invoicesApi.delete(invoice.id);
      router.replace("/invoices");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete invoice");
      setDeleting(false);
    }
  }

  async function handleExport(format: "json" | "csv" | "pdf") {
    if (!invoice) return;
    setExporting(true);
    try {
      const url = await apiFetchBlobUrl(`/invoices/${invoice.id}/export?format=${format}`);
      const a = document.createElement("a");
      a.href = url;
      const suffix = format === "pdf" ? "updated.pdf" : `corrected.${format}`;
      a.download = `${(invoice.invoice_number || `invoice_${invoice.id}`).replace(/[^a-zA-Z0-9._-]/g, "_")}_${suffix}`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Export failed");
    } finally {
      setExporting(false);
    }
  }

  if (loading && !invoice) {
    return (
      <div className="space-y-5">
        <div className="h-28 animate-pulse rounded-2xl bg-slate-200/70" />
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
          <div className="h-96 animate-pulse rounded-xl bg-slate-200/70 xl:col-span-2" />
          <div className="h-96 animate-pulse rounded-xl bg-slate-200/70" />
        </div>
      </div>
    );
  }

  if (!invoice) {
    return (
      <Card>
        <CardContent className="py-10 text-center text-sm text-red-600">{error || "Invoice not found"}</CardContent>
      </Card>
    );
  }

  return (
    <div className="space-y-6 pb-6">
      <PageHero
        badge={
          <>
            <Link
              href="/invoices"
              className="inline-flex items-center gap-1 rounded-full border border-white/15 bg-white/10 px-3 py-0.5 text-xs font-medium text-slate-200 hover:bg-white/20"
            >
              <ArrowLeft className="h-3 w-3" /> Extracted Invoices
            </Link>
            <StatusBadge status={invoice.validation_status} />
            <StatusBadge status={invoice.review_status} />
            {invoice.corrections.length > 0 && (
              <span className="inline-flex items-center rounded-full border border-emerald-400/30 bg-emerald-500/15 px-2.5 py-0.5 text-xs font-medium text-emerald-200">
                {invoice.corrections.length} Correction{invoice.corrections.length === 1 ? "" : "s"} Saved
              </span>
            )}
          </>
        }
        title={`Invoice ${invoice.invoice_number || `#${invoice.id}`}`}
        description={`Provider: ${invoice.extraction_provider || "—"} · Confidence: ${
          invoice.overall_confidence != null ? `${(invoice.overall_confidence * 100).toFixed(1)}%` : "—"
        } · Source: ${invoice.document_name || `Document #${invoice.document_id}`}`}
        actions={
          <>
            <Link href={`/documents/${invoice.document_id}`}>
              <Button
                size="sm"
                variant="outline"
                className="border-white/25 bg-white/10 text-white hover:bg-white/20 hover:text-white"
              >
                <FileText className="h-3.5 w-3.5" /> Split-Screen Source
              </Button>
            </Link>
            {invoice.corrections.length > 0 && (
              <Button
                size="sm"
                disabled={exporting}
                onClick={() => handleExport("pdf")}
                className="bg-emerald-600 text-white shadow-sm hover:bg-emerald-500"
              >
                <FileDown className="h-3.5 w-3.5" /> Download Updated PDF
              </Button>
            )}
            <Button
              size="sm"
              variant="outline"
              disabled={exporting}
              onClick={() => handleExport("json")}
              className="border-white/25 bg-white/10 text-white hover:bg-white/20 hover:text-white"
            >
              <FileDown className="h-3.5 w-3.5" /> Export JSON
            </Button>
            <Button
              size="sm"
              variant="outline"
              disabled={exporting}
              onClick={() => handleExport("csv")}
              className="border-white/25 bg-white/10 text-white hover:bg-white/20 hover:text-white"
            >
              <FileDown className="h-3.5 w-3.5" /> Export CSV
            </Button>
            {perms.deleteInvoices && (
              <Button
                size="sm"
                variant="outline"
                onClick={handleDelete}
                disabled={deleting}
                className="border-red-400/40 bg-red-500/20 text-red-100 hover:bg-red-500/35 hover:text-white"
              >
                <Trash2 className="h-3.5 w-3.5" /> Delete
              </Button>
            )}
          </>
        }
      />

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs font-medium text-red-700">{error}</div>
      )}

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        {/* Editable form with live Decimal financial recalculation */}
        <Card className="overflow-hidden xl:col-span-2">
          <div className="h-1 w-full bg-gradient-to-r from-blue-600 to-indigo-500" />
          <CardHeader>
            <CardTitle className="text-base">Review &amp; Edit Structured Invoice Data</CardTitle>
            <CardDescription>
              Edit fields and line items with automatic Decimal recalculation. Original OCR extraction and original PDF file are preserved separately.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <InvoiceEditor
              invoice={invoice}
              canEdit={perms.editInvoices}
              canApprove={perms.approveInvoices}
              onSaved={(updated) => setInvoice(updated)}
            />
          </CardContent>
        </Card>

        {/* Right column: Duplicates, Validation, Correction History */}
        <div className="space-y-5">
          {invoice.duplicate_matches && invoice.duplicate_matches.length > 0 && (
            <Card className="overflow-hidden">
              <div className="h-1 w-full bg-gradient-to-r from-purple-600 to-fuchsia-500" />
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  <GitCompare className="h-4 w-4 text-purple-600" />
                  Matching Invoices ({invoice.duplicate_matches.length})
                </CardTitle>
                <CardDescription>Inspect related documents to distinguish duplicates from cross-verification pairs</CardDescription>
              </CardHeader>
              <CardContent className="space-y-2.5 text-xs">
                {invoice.duplicate_matches.map((dm) => {
                  const meta = MATCH_KIND_META[dm.match_kind] || MATCH_KIND_META.duplicate_source_document;
                  return (
                    <div key={`${dm.invoice_id}-${dm.document_id}`} className="rounded-xl border border-slate-200 bg-slate-50/80 p-3">
                      <span className={`inline-flex rounded border px-1.5 py-0.5 text-[10px] font-semibold ${meta.style}`}>
                        {meta.label}
                      </span>
                      <div className="mt-1.5 font-semibold text-slate-900">
                        {dm.document_name || `Document #${dm.document_id}`}
                      </div>
                      <div className="mt-0.5 text-slate-500">
                        Invoice #{dm.invoice_id} · {dm.file_type?.toUpperCase()} ·{" "}
                        <strong className="text-slate-700">{formatMoney(dm.total, dm.currency)}</strong>
                      </div>
                      <div className="mt-2 flex gap-1.5">
                        <Link href={`/documents/${dm.document_id}`}>
                          <Button size="sm" variant="outline" className="h-7 text-[11px]">
                            <Eye className="h-3 w-3" /> Open Document
                          </Button>
                        </Link>
                        <Link href={`/invoices/${dm.invoice_id}`}>
                          <Button size="sm" variant="outline" className="h-7 text-[11px]">
                            Open Invoice
                          </Button>
                        </Link>
                      </div>
                    </div>
                  );
                })}
              </CardContent>
            </Card>
          )}

          <Card className="overflow-hidden">
            <div className="h-1 w-full bg-gradient-to-r from-amber-500 to-orange-500" />
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <AlertTriangle className="h-4 w-4 text-amber-600" />
                Validation Issues ({invoice.validation_issues.length})
              </CardTitle>
              <CardDescription>Re-evaluated automatically after every save</CardDescription>
            </CardHeader>
            <CardContent className="space-y-2.5 text-xs">
              {invoice.validation_issues.length === 0 ? (
                <div className="rounded-xl border border-dashed border-emerald-200 bg-emerald-50/50 py-6 text-center font-medium text-emerald-700">
                  All financial validation checks passed.
                </div>
              ) : (
                invoice.validation_issues.map((vi) => (
                  <div key={vi.id} className="rounded-xl border border-slate-200 bg-slate-50/80 p-3">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-bold text-slate-900">{vi.rule_code}</span>
                      <StatusBadge status={vi.status === "open" ? vi.severity : vi.status} />
                    </div>
                    <p className="mt-1 text-slate-700">{vi.message}</p>
                    {(vi.expected_value || vi.actual_value) && (
                      <p className="mt-1.5 font-mono text-[11px] text-slate-500">
                        Expected: <span className="text-emerald-700">{vi.expected_value ?? "—"}</span> · Actual:{" "}
                        <span className="text-red-700">{vi.actual_value ?? "—"}</span>
                      </p>
                    )}
                  </div>
                ))
              )}
            </CardContent>
          </Card>

          <Card className="overflow-hidden">
            <div className="h-1 w-full bg-gradient-to-r from-violet-600 to-purple-500" />
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <History className="h-4 w-4 text-violet-600" />
                Correction History ({invoice.corrections.length})
              </CardTitle>
              <CardDescription>Immutable field-level audit trail</CardDescription>
            </CardHeader>
            <CardContent className="space-y-2.5 text-xs">
              {invoice.corrections.length === 0 ? (
                <p className="py-6 text-center text-slate-400">No manual corrections recorded yet.</p>
              ) : (
                invoice.corrections.map((c) => (
                  <div key={c.id} className="rounded-xl border border-slate-200/70 bg-slate-50/70 p-3">
                    <div className="flex items-center justify-between font-semibold text-slate-900">
                      <span>{c.field_name}</span>
                      <span className="text-[10px] font-normal text-slate-400">{formatDateTime(c.created_at)}</span>
                    </div>
                    <div className="mt-1.5 font-mono text-[11px]">
                      <span className="rounded bg-red-50 px-1 text-red-600 line-through">{c.old_value ?? "null"}</span> →{" "}
                      <span className="rounded bg-emerald-50 px-1 font-semibold text-emerald-700">{c.new_value ?? "null"}</span>
                    </div>
                    {c.reason && <p className="mt-1 text-slate-500">Reason: {c.reason}</p>}
                    {c.corrected_by_name && <p className="mt-0.5 text-[10px] text-slate-400">By {c.corrected_by_name}</p>}
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
