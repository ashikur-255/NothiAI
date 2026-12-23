"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { AlertTriangle, ArrowLeft, CheckCircle2, FileText, History, Plus, Save, Trash2 } from "lucide-react";
import { useAuth } from "@/hooks/use-auth";
import { getPermissions } from "@/lib/permissions";
import { invoicesApi } from "@/services/api";
import type { InvoiceDetail, LineItem } from "@/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { PageHero } from "@/components/ui/page-hero";
import { StatusBadge } from "@/components/ui/status-badge";
import { formatDateTime } from "@/utils/format";

export default function InvoiceDetailPage() {
  const { user } = useAuth();
  const perms = getPermissions(user?.role);
  const canEdit = perms.editInvoices;
  const canApprove = perms.approveInvoices;
  const router = useRouter();
  const params = useParams();
  const invoiceId = Number(params.id);

  const [invoice, setInvoice] = useState<InvoiceDetail | null>(null);
  const [form, setForm] = useState({
    invoice_number: "",
    invoice_date: "",
    supplier_name: "",
    customer_name: "",
    subtotal: "",
    tax: "",
    discount: "",
    other_charges: "",
    total: "",
    currency: "",
    review_status: "pending",
    reason: "",
  });
  const [lineItems, setLineItems] = useState<LineItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const inv = await invoicesApi.get(invoiceId);
      setInvoice(inv);
      setForm({
        invoice_number: inv.invoice_number ?? "",
        invoice_date: inv.invoice_date ?? "",
        supplier_name: inv.supplier_name ?? "",
        customer_name: inv.customer_name ?? "",
        subtotal: inv.subtotal ?? "",
        tax: inv.tax ?? "",
        discount: inv.discount ?? "",
        other_charges: inv.other_charges ?? "",
        total: inv.total ?? "",
        currency: inv.currency ?? "",
        review_status: inv.review_status,
        reason: "",
      });
      setLineItems(inv.line_items.map((li) => ({ ...li })));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load invoice");
    } finally {
      setLoading(false);
    }
  }, [invoiceId]);

  useEffect(() => {
    load();
  }, [load]);

  async function handleSave(overrideReviewStatus?: string) {
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await invoicesApi.update(invoiceId, {
        invoice_number: form.invoice_number || null,
        invoice_date: form.invoice_date || null,
        supplier_name: form.supplier_name || null,
        customer_name: form.customer_name || null,
        subtotal: form.subtotal || null,
        tax: form.tax || null,
        discount: form.discount || null,
        other_charges: form.other_charges || null,
        total: form.total || null,
        currency: form.currency || null,
        review_status: overrideReviewStatus || form.review_status,
        line_items: lineItems.map((li, i) => ({
          id: li.id,
          line_number: i + 1,
          description: li.description || null,
          quantity: li.quantity || null,
          unit_price: li.unit_price || null,
          tax: li.tax || null,
          line_total: li.line_total || null,
        })),
        reason: form.reason || undefined,
      });
      setInvoice(updated);
      setForm((prev) => ({ ...prev, review_status: updated.review_status, reason: "" }));
      setLineItems(updated.line_items.map((li) => ({ ...li })));
      setNotice("Corrections saved and financial validation re-executed.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save corrections");
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete() {
    if (!invoice) return;
    if (!confirm(`Permanently delete invoice ${invoice.invoice_number || `#${invoice.id}`}?`)) return;
    setSaving(true);
    setError(null);
    try {
      await invoicesApi.delete(invoice.id);
      router.replace("/invoices");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete invoice");
      setSaving(false);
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

  const orig = (invoice.original_values || {}) as Record<string, string | null | undefined>;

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
                <FileText className="h-3.5 w-3.5" /> View Document
              </Button>
            </Link>
            {canEdit ? (
              <>
                {canApprove && (
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() => handleSave("approved")}
                    disabled={saving}
                    className="bg-emerald-500 text-white hover:bg-emerald-400"
                  >
                    <CheckCircle2 className="h-4 w-4" /> Save &amp; Approve
                  </Button>
                )}
                <Button
                  size="sm"
                  onClick={() => handleSave()}
                  disabled={saving}
                  className="bg-blue-600 text-white hover:bg-blue-500"
                >
                  <Save className="h-4 w-4" /> {saving ? "Saving..." : "Save Corrections"}
                </Button>
                {perms.deleteInvoices && (
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={handleDelete}
                    disabled={saving}
                    className="border-red-400/40 bg-red-500/20 text-red-100 hover:bg-red-500/35 hover:text-white"
                  >
                    <Trash2 className="h-3.5 w-3.5" /> Delete
                  </Button>
                )}
              </>
            ) : (
              <span className="rounded-lg border border-white/20 bg-white/10 px-3 py-1.5 text-xs text-slate-200">
                Read-only (Viewer)
              </span>
            )}
          </>
        }
      />

      {notice && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-medium text-emerald-800">
          {notice}
        </div>
      )}
      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs font-medium text-red-700">{error}</div>
      )}

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        {/* Editable form */}
        <Card className="overflow-hidden xl:col-span-2">
          <div className="h-1 w-full bg-gradient-to-r from-blue-600 to-indigo-500" />
          <CardHeader>
            <CardTitle className="text-base">Header Fields &amp; Original Values</CardTitle>
            <CardDescription>
              Edit extracted values below. Original extracted values are preserved read-only for full auditability.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              {(
                [
                  ["invoice_number", "Invoice Number", "text"],
                  ["invoice_date", "Invoice Date (YYYY-MM-DD)", "date"],
                  ["supplier_name", "Supplier Name", "text"],
                  ["customer_name", "Customer Name", "text"],
                  ["subtotal", "Subtotal", "text"],
                  ["tax", "VAT / Tax", "text"],
                  ["discount", "Discount", "text"],
                  ["other_charges", "Other Charges", "text"],
                  ["total", "Grand Total", "text"],
                  ["currency", "Currency (ISO 4217)", "text"],
                ] as const
              ).map(([key, label, type]) => {
                const origVal = orig[key];
                const conf = invoice.field_confidence?.[key];
                const uncertain = invoice.uncertain_fields?.includes(key);
                return (
                  <div
                    key={key}
                    className={`space-y-1.5 rounded-xl border p-3 ${
                      uncertain ? "border-amber-300 bg-amber-50/40" : "border-slate-200/70 bg-slate-50/40"
                    }`}
                  >
                    <div className="flex items-center justify-between text-xs">
                      <label className="font-semibold text-slate-700">{label}</label>
                      <span className="text-[11px] text-slate-400">
                        {conf != null ? `${(conf * 100).toFixed(0)}% conf` : "missing"}
                        {uncertain ? " · uncertain" : ""}
                      </span>
                    </div>
                    <Input
                      type={type}
                      disabled={!canEdit}
                      value={form[key]}
                      onChange={(e) => setForm((f) => ({ ...f, [key]: e.target.value }))}
                      className="bg-white"
                    />
                    <div className="text-[11px] text-slate-400">
                      Original: <span className="font-mono text-slate-600">{origVal ?? "null"}</span>
                    </div>
                  </div>
                );
              })}

              <div className="space-y-1.5 rounded-xl border border-slate-200/70 bg-slate-50/40 p-3">
                <label className="text-xs font-semibold text-slate-700">Review Status</label>
                <Select
                  disabled={!canEdit}
                  className="w-full bg-white"
                  value={form.review_status}
                  onChange={(e) => setForm((f) => ({ ...f, review_status: e.target.value }))}
                >
                  <option value="pending">Pending</option>
                  <option value="needs_review">Needs Review</option>
                  <option value="approved" disabled={!canApprove}>
                    Approved {!canApprove ? "(Finance Manager / Admin)" : ""}
                  </option>
                  <option value="rejected" disabled={!canApprove}>
                    Rejected {!canApprove ? "(Finance Manager / Admin)" : ""}
                  </option>
                </Select>
                {canEdit && !canApprove && (
                  <p className="text-[10px] text-amber-700">
                    Document Reviewers can save corrections; final Approve/Reject requires Finance Manager or Admin.
                  </p>
                )}
              </div>

              <div className="space-y-1.5 rounded-xl border border-slate-200/70 bg-slate-50/40 p-3">
                <label className="text-xs font-semibold text-slate-700">Correction Reason (Audit Note)</label>
                <Input
                  disabled={!canEdit}
                  placeholder="Why was this value corrected?"
                  value={form.reason}
                  onChange={(e) => setForm((f) => ({ ...f, reason: e.target.value }))}
                  className="bg-white"
                />
              </div>
            </div>

            {/* Line Items editor */}
            <div className="space-y-2.5 border-t border-slate-200/80 pt-5">
              <div className="flex items-center justify-between">
                <h4 className="text-sm font-semibold text-slate-900">Line Items ({lineItems.length})</h4>
                {canEdit && (
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() =>
                      setLineItems((prev) => [
                        ...prev,
                        { line_number: prev.length + 1, description: "", quantity: "", unit_price: "", tax: "", line_total: "" },
                      ])
                    }
                  >
                    <Plus className="h-3.5 w-3.5" /> Add Line
                  </Button>
                )}
              </div>
              <div className="overflow-x-auto rounded-xl border border-slate-200">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 text-slate-500">
                    <tr>
                      <th className="px-2.5 py-2.5">Description</th>
                      <th className="w-20 px-2.5 py-2.5">Qty</th>
                      <th className="w-28 px-2.5 py-2.5">Unit Price</th>
                      <th className="w-24 px-2.5 py-2.5">VAT / Tax</th>
                      <th className="w-28 px-2.5 py-2.5">Line Total</th>
                      {canEdit && <th className="w-10 px-2 py-2.5" />}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {lineItems.length === 0 ? (
                      <tr>
                        <td colSpan={canEdit ? 6 : 5} className="py-5 text-center text-slate-400">
                          No line items extracted.
                        </td>
                      </tr>
                    ) : (
                      lineItems.map((li, idx) => (
                        <tr key={li.id ?? `new-${idx}`}>
                          <td className="p-1.5">
                            <Input
                              disabled={!canEdit}
                              className="h-8 text-xs"
                              value={li.description ?? ""}
                              onChange={(e) =>
                                setLineItems((prev) =>
                                  prev.map((x, i) => (i === idx ? { ...x, description: e.target.value } : x))
                                )
                              }
                            />
                          </td>
                          {(["quantity", "unit_price", "tax", "line_total"] as const).map((col) => (
                            <td key={col} className="p-1.5">
                              <Input
                                disabled={!canEdit}
                                className="h-8 text-xs"
                                value={li[col] ?? ""}
                                onChange={(e) =>
                                  setLineItems((prev) =>
                                    prev.map((x, i) => (i === idx ? { ...x, [col]: e.target.value } : x))
                                  )
                                }
                              />
                            </td>
                          ))}
                          {canEdit && (
                            <td className="p-1.5 text-center">
                              <button
                                className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600"
                                onClick={() => setLineItems((prev) => prev.filter((_, i) => i !== idx))}
                              >
                                <Trash2 className="h-3.5 w-3.5" />
                              </button>
                            </td>
                          )}
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Right column */}
        <div className="space-y-5">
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
