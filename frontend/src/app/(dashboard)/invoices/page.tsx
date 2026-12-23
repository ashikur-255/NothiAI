"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Copy, Edit3, RefreshCw, Search } from "lucide-react";
import { invoicesApi } from "@/services/api";
import type { InvoiceSummary } from "@/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { StatusBadge } from "@/components/ui/status-badge";
import { formatMoney } from "@/utils/format";

export default function InvoicesPage() {
  const [items, setItems] = useState<InvoiceSummary[]>([]);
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

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Extracted Invoices</h1>
        <p className="text-sm text-slate-500">{total} structured invoice record(s) extracted across all documents.</p>
      </div>

      <Card>
        <CardContent className="flex flex-wrap items-center gap-3 p-4">
          <div className="relative min-w-[220px] flex-1">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <Input
              placeholder="Search invoice #, supplier, or customer..."
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              className="pl-9"
            />
          </div>
          <Select
            value={validationStatus}
            onChange={(e) => {
              setValidationStatus(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All validation states</option>
            <option value="valid">Valid</option>
            <option value="warnings">Warnings</option>
            <option value="errors">Errors</option>
          </Select>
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
          <label className="flex items-center gap-1.5 text-xs font-medium text-slate-700">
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
          <Button variant="outline" size="sm" onClick={load}>
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          </Button>
        </CardContent>
      </Card>

      {error && (
        <div className="rounded-md border border-red-200 bg-red-50 px-4 py-2.5 text-xs text-red-700">{error}</div>
      )}

      <Card>
        <CardContent className="overflow-x-auto p-0">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50/70 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Invoice #</th>
                <th className="px-4 py-3">Supplier</th>
                <th className="px-4 py-3">Customer</th>
                <th className="px-4 py-3">Date</th>
                <th className="px-4 py-3 text-right">Total</th>
                <th className="px-4 py-3">Validation</th>
                <th className="px-4 py-3">Review</th>
                <th className="px-4 py-3">Source</th>
                <th className="px-4 py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading && items.length === 0 ? (
                <tr>
                  <td colSpan={9} className="py-12 text-center text-sm text-slate-500">
                    Loading invoices...
                  </td>
                </tr>
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={9} className="py-12 text-center text-sm text-slate-500">
                    No extracted invoices match your filters.
                  </td>
                </tr>
              ) : (
                items.map((inv) => (
                  <tr key={inv.id} className="hover:bg-slate-50/80">
                    <td className="px-4 py-3 font-medium text-slate-900">
                      <Link href={`/invoices/${inv.id}`} className="hover:text-primary">
                        {inv.invoice_number || <span className="italic text-slate-400">Missing</span>}
                      </Link>
                      {inv.is_duplicate && (
                        <span className="ml-1.5 inline-flex items-center gap-0.5 rounded bg-purple-50 px-1.5 py-0.5 text-[10px] font-medium text-purple-700">
                          <Copy className="h-2.5 w-2.5" /> Dup
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-slate-700">{inv.supplier_name || "—"}</td>
                    <td className="px-4 py-3 text-slate-600">{inv.customer_name || "—"}</td>
                    <td className="px-4 py-3 text-xs text-slate-600">{inv.invoice_date || "—"}</td>
                    <td className="px-4 py-3 text-right font-semibold text-slate-900">
                      {formatMoney(inv.total, inv.currency)}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={inv.validation_status} />
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={inv.review_status} />
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-500">
                      <Link href={`/documents/${inv.document_id}`} className="hover:text-primary hover:underline">
                        {inv.document_name || `Doc #${inv.document_id}`}
                      </Link>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <Link href={`/invoices/${inv.id}`}>
                        <Button size="sm" variant="outline">
                          <Edit3 className="h-3.5 w-3.5" /> Review
                        </Button>
                      </Link>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </CardContent>
      </Card>

      <div className="flex items-center justify-between text-xs text-slate-500">
        <span>
          Page {page} of {pages} ({total} total)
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
