"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowUpRight, Copy, Edit3, Eye, FileSpreadsheet, RefreshCw, Search, Trash2 } from "lucide-react";
import { useAuth } from "@/hooks/use-auth";
import { getPermissions } from "@/lib/permissions";
import { invoicesApi } from "@/services/api";
import type { InvoiceSummary } from "@/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { PageHero } from "@/components/ui/page-hero";
import { StatusBadge } from "@/components/ui/status-badge";
import { formatMoney } from "@/utils/format";

const VAL_PILLS = [
  { value: "", label: "All" },
  { value: "valid", label: "Valid" },
  { value: "warnings", label: "Warnings" },
  { value: "errors", label: "Errors" },
];

export default function InvoicesPage() {
  const { user } = useAuth();
  const perms = getPermissions(user?.role);
  const [items, setItems] = useState<InvoiceSummary[]>([]);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);
  const [search, setSearch] = useState("");
  const [validationStatus, setValidationStatus] = useState("");
  const [reviewStatus, setReviewStatus] = useState("");
  const [duplicatesOnly, setDuplicatesOnly] = useState(false);
  const [initialized, setInitialized] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (typeof window !== "undefined") {
      const sp = new URLSearchParams(window.location.search);
      if (sp.get("search")) setSearch(sp.get("search") || "");
      if (sp.get("validation_status")) setValidationStatus(sp.get("validation_status") || "");
      if (sp.get("review_status")) setReviewStatus(sp.get("review_status") || "");
      if (sp.get("is_duplicate") === "true") setDuplicatesOnly(true);
    }
    setInitialized(true);
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await invoicesApi.list({
        search: search || undefined,
        validation_status: validationStatus || undefined,
        review_status: reviewStatus || undefined,
        is_duplicate: duplicatesOnly ? true : undefined,
        page,
        page_size: 15,
      });
      setItems(res.items);
      setTotal(res.total);
      setPages(res.pages);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load invoices");
    } finally {
      setLoading(false);
    }
  }, [search, validationStatus, reviewStatus, duplicatesOnly, page]);

  useEffect(() => {
    if (initialized) load();
  }, [initialized, load]);

  async function handleDeleteInvoice(id: number, label: string) {
    if (!confirm(`Permanently delete invoice "${label}"?`)) return;
    setBusyId(id);
    setError(null);
    try {
      await invoicesApi.delete(id);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete invoice");
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div className="space-y-6 pb-6">
      <PageHero
        badge={
          <span className="inline-flex items-center gap-1.5 rounded-full border border-white/15 bg-white/10 px-3 py-0.5 text-xs font-medium text-blue-100">
            <FileSpreadsheet className="h-3.5 w-3.5 text-emerald-300" />
            {total.toLocaleString()} Structured Invoice Record{total === 1 ? "" : "s"}
          </span>
        }
        title="Extracted Invoices"
        description="Inspect extracted header fields, VAT calculations, confidence scores, and review invoices with full manual correction audit trails."
        actions={
          <>
            <Button
              variant="outline"
              size="sm"
              onClick={load}
              className="border-white/25 bg-white/10 text-white hover:bg-white/20 hover:text-white"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
            </Button>
            <Link href="/validation">
              <Button size="sm" className="bg-blue-600 text-white hover:bg-blue-500">
                Validation Queue <ArrowUpRight className="h-3.5 w-3.5" />
              </Button>
            </Link>
          </>
        }
      />

      <Card>
        <CardContent className="flex flex-wrap items-center gap-3 p-4">
          <div className="relative min-w-[230px] flex-1">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <Input
              placeholder="Search invoice #, supplier (e.g. Walton, Square), or customer..."
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              className="pl-9"
            />
          </div>
          <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-1 text-xs">
            {VAL_PILLS.map((p) => (
              <button
                key={p.label}
                onClick={() => {
                  setValidationStatus(p.value);
                  setPage(1);
                }}
                className={`rounded-md px-2.5 py-1 font-medium transition-all ${
                  validationStatus === p.value ? "bg-white text-slate-900 shadow-xs" : "text-slate-500 hover:text-slate-800"
                }`}
              >
                {p.label}
              </button>
            ))}
          </div>
          <Select
            value={reviewStatus}
            onChange={(e) => {
              setReviewStatus(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All review states</option>
            <option value="needs_review">Needs Review</option>
            <option value="pending">Pending</option>
            <option value="approved">Approved</option>
            <option value="rejected">Rejected</option>
          </Select>
          <label className="flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-100">
            <input
              type="checkbox"
              checked={duplicatesOnly}
              onChange={(e) => {
                setDuplicatesOnly(e.target.checked);
                setPage(1);
              }}
            />
            Duplicates only
          </label>
        </CardContent>
      </Card>

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs font-medium text-red-700">{error}</div>
      )}

      <Card className="overflow-hidden">
        <CardContent className="overflow-x-auto p-0">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50/80 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-5 py-3.5">Invoice #</th>
                <th className="px-5 py-3.5">Supplier</th>
                <th className="px-5 py-3.5">Customer</th>
                <th className="px-5 py-3.5">Date</th>
                <th className="px-5 py-3.5 text-right">Total</th>
                <th className="px-5 py-3.5">Confidence</th>
                <th className="px-5 py-3.5">Validation</th>
                <th className="px-5 py-3.5">Review</th>
                <th className="px-5 py-3.5 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading && items.length === 0 ? (
                <tr>
                  <td colSpan={9} className="py-14 text-center text-sm text-slate-500">
                    Loading invoices...
                  </td>
                </tr>
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={9} className="py-14 text-center text-sm text-slate-500">
                    No extracted invoices match your filters.
                  </td>
                </tr>
              ) : (
                items.map((inv) => {
                  const confPct = inv.overall_confidence != null ? Math.round(inv.overall_confidence * 100) : null;
                  return (
                    <tr key={inv.id} className="transition-colors hover:bg-slate-50/80">
                      <td className="px-5 py-3.5">
                        <div className="flex items-center gap-1.5">
                          <Link href={`/invoices/${inv.id}`} className="font-semibold text-slate-900 hover:text-primary">
                            {inv.invoice_number || <span className="italic text-slate-400">Missing</span>}
                          </Link>
                          {inv.is_duplicate && (
                            <span className="inline-flex items-center gap-0.5 rounded bg-purple-50 px-1.5 py-0.5 text-[10px] font-semibold text-purple-700">
                              <Copy className="h-2.5 w-2.5" /> Dup
                            </span>
                          )}
                        </div>
                        <Link
                          href={`/documents/${inv.document_id}`}
                          className="mt-0.5 block max-w-[180px] truncate text-[11px] text-slate-400 hover:text-primary hover:underline"
                        >
                          {inv.document_name || `Doc #${inv.document_id}`}
                        </Link>
                      </td>
                      <td className="px-5 py-3.5 font-medium text-slate-800">{inv.supplier_name || "—"}</td>
                      <td className="px-5 py-3.5 text-slate-600">{inv.customer_name || "—"}</td>
                      <td className="px-5 py-3.5 font-mono text-xs text-slate-600">{inv.invoice_date || "—"}</td>
                      <td className="px-5 py-3.5 text-right font-bold text-slate-900">
                        {formatMoney(inv.total, inv.currency)}
                      </td>
                      <td className="w-28 px-5 py-3.5">
                        {confPct != null ? (
                          <div className="space-y-1">
                            <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
                              <div
                                className={`h-full rounded-full ${confPct >= 80 ? "bg-emerald-500" : confPct >= 60 ? "bg-amber-500" : "bg-red-500"}`}
                                style={{ width: `${confPct}%` }}
                              />
                            </div>
                            <span className="text-[10px] font-medium text-slate-500">{confPct}%</span>
                          </div>
                        ) : (
                          <span className="text-xs text-slate-400">—</span>
                        )}
                      </td>
                      <td className="px-5 py-3.5">
                        <StatusBadge status={inv.validation_status} />
                      </td>
                      <td className="px-5 py-3.5">
                        <StatusBadge status={inv.review_status} />
                      </td>
                      <td className="px-5 py-3.5 text-right">
                        <div className="flex items-center justify-end gap-1">
                          <Link href={`/invoices/${inv.id}`}>
                            <Button size="sm" variant="outline" className="h-8 text-xs">
                              {perms.editInvoices ? (
                                <>
                                  <Edit3 className="h-3.5 w-3.5" /> Review
                                </>
                              ) : (
                                <>
                                  <Eye className="h-3.5 w-3.5" /> Inspect
                                </>
                              )}
                            </Button>
                          </Link>
                          {perms.deleteInvoices && (
                            <Button
                              variant="ghost"
                              size="icon"
                              title="Delete invoice (Admin)"
                              disabled={busyId === inv.id}
                              onClick={() => handleDeleteInvoice(inv.id, inv.invoice_number || `#${inv.id}`)}
                            >
                              <Trash2 className="h-4 w-4 text-red-500" />
                            </Button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </CardContent>
      </Card>

      <div className="flex items-center justify-between text-xs text-slate-500">
        <span>
          Page <strong>{page}</strong> of <strong>{pages}</strong> ({total} total)
        </span>
        <div className="flex gap-2">
          <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
            Previous
          </Button>
          <Button variant="outline" size="sm" disabled={page >= pages} onClick={() => setPage((p) => p + 1)}>
            Next
          </Button>
        </div>
      </div>
    </div>
  );
}
