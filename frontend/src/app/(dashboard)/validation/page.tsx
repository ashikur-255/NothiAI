"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Check, EyeOff, RefreshCw, RotateCcw } from "lucide-react";
import { validationApi } from "@/services/api";
import type { ValidationIssue } from "@/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Select } from "@/components/ui/input";
import { StatusBadge } from "@/components/ui/status-badge";

export default function ValidationPage() {
  const [items, setItems] = useState<ValidationIssue[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);
  const [severity, setSeverity] = useState("");
  const [status, setStatus] = useState("open");
  const [category, setCategory] = useState("");
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await validationApi.list({
        severity: severity || undefined,
        status: status || undefined,
        category: category || undefined,
        page,
        page_size: 20,
      });
      setItems(res.items);
      setTotal(res.total);
      setPages(res.pages);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load validation queue");
    } finally {
      setLoading(false);
    }
  }, [severity, status, category, page]);

  useEffect(() => {
    load();
  }, [load]);

  async function updateStatus(id: number, nextStatus: "open" | "resolved" | "ignored") {
    setBusyId(id);
    setError(null);
    try {
      await validationApi.resolve(id, nextStatus, `Marked ${nextStatus} via Validation Console`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update validation issue");
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Validation & Review Queue</h1>
        <p className="text-sm text-slate-500">
          Financial calculation checks, missing field flags, duplicate invoices, and low-confidence alerts ({total} matching).
        </p>
      </div>

      <Card>
        <CardContent className="flex flex-wrap items-center gap-3 p-4">
          <Select
            value={status}
            onChange={(e) => {
              setStatus(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All resolution statuses</option>
            <option value="open">Open</option>
            <option value="resolved">Resolved</option>
            <option value="ignored">Ignored</option>
          </Select>
          <Select
            value={severity}
            onChange={(e) => {
              setSeverity(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All severities</option>
            <option value="error">Error</option>
            <option value="warning">Warning</option>
            <option value="info">Info</option>
          </Select>
          <Select
            value={category}
            onChange={(e) => {
              setCategory(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All categories</option>
            <option value="calculation">Calculation</option>
            <option value="missing_field">Missing Field</option>
            <option value="duplicate">Duplicate</option>
            <option value="currency">Currency</option>
            <option value="confidence">Confidence</option>
            <option value="format">Format</option>
          </Select>
          <Button variant="outline" size="sm" onClick={load}>
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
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
                <th className="px-4 py-3">Error Type</th>
                <th className="px-4 py-3">Affected Invoice</th>
                <th className="px-4 py-3">Field</th>
                <th className="px-4 py-3">Expected</th>
                <th className="px-4 py-3">Actual</th>
                <th className="px-4 py-3">Severity</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading && items.length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-12 text-center text-sm text-slate-500">
                    Loading validation queue...
                  </td>
                </tr>
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-12 text-center text-sm text-slate-500">
                    No validation errors match the selected filters.
                  </td>
                </tr>
              ) : (
                items.map((vi) => (
                  <tr key={vi.id} className="hover:bg-slate-50/80">
                    <td className="px-4 py-3">
                      <div className="font-semibold text-slate-900">{vi.rule_code}</div>
                      <div className="max-w-xs text-xs text-slate-500">{vi.message}</div>
                    </td>
                    <td className="px-4 py-3 text-xs">
                      <Link href={`/invoices/${vi.invoice_id}`} className="font-medium text-primary hover:underline">
                        {vi.invoice_number || `Invoice #${vi.invoice_id}`}
                      </Link>
                      <div className="text-slate-400">{vi.document_name}</div>
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-700">{vi.field_name || "—"}</td>
                    <td className="px-4 py-3 font-mono text-xs text-emerald-700">{vi.expected_value || "—"}</td>
                    <td className="px-4 py-3 font-mono text-xs text-red-700">{vi.actual_value || "—"}</td>
                    <td className="px-4 py-3">
                      <StatusBadge status={vi.severity} />
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={vi.status} />
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="flex items-center justify-end gap-1">
                        {vi.status === "open" ? (
                          <>
                            <Button
                              size="sm"
                              variant="outline"
                              disabled={busyId === vi.id}
                              onClick={() => updateStatus(vi.id, "resolved")}
                              title="Mark Resolved"
                            >
                              <Check className="h-3.5 w-3.5 text-emerald-600" /> Resolve
                            </Button>
                            <Button
                              size="icon"
                              variant="ghost"
                              disabled={busyId === vi.id}
                              onClick={() => updateStatus(vi.id, "ignored")}
                              title="Ignore"
                            >
                              <EyeOff className="h-3.5 w-3.5 text-slate-400" />
                            </Button>
                          </>
                        ) : (
                          <Button
                            size="sm"
                            variant="ghost"
                            disabled={busyId === vi.id}
                            onClick={() => updateStatus(vi.id, "open")}
                          >
                            <RotateCcw className="h-3.5 w-3.5" /> Reopen
                          </Button>
                        )}
                      </div>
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
          Page {page} of {pages}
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
