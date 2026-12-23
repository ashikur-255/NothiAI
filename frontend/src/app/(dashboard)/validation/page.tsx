"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { AlertTriangle, Check, CheckCircle2, EyeOff, RefreshCw, RotateCcw } from "lucide-react";
import { useAuth } from "@/hooks/use-auth";
import { getPermissions } from "@/lib/permissions";
import { validationApi } from "@/services/api";
import type { ValidationIssue } from "@/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Select } from "@/components/ui/input";
import { PageHero } from "@/components/ui/page-hero";
import { StatusBadge } from "@/components/ui/status-badge";

const STATUS_TABS = [
  { value: "open", label: "Open" },
  { value: "resolved", label: "Resolved" },
  { value: "ignored", label: "Ignored" },
  { value: "", label: "All" },
];

export default function ValidationPage() {
  const { user } = useAuth();
  const perms = getPermissions(user?.role);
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
    <div className="space-y-6 pb-6">
      <PageHero
        badge={
          <span className="inline-flex items-center gap-1.5 rounded-full border border-white/15 bg-white/10 px-3 py-0.5 text-xs font-medium text-amber-200">
            <AlertTriangle className="h-3.5 w-3.5 text-amber-300" />
            {total.toLocaleString()} Matching Issue{total === 1 ? "" : "s"}
          </span>
        }
        title="Validation & Review Queue"
        description="Deterministic financial math verification, VAT & total mismatch alerts, duplicate invoice detection, and low-confidence review routing."
        actions={
          <Button
            variant="outline"
            size="sm"
            onClick={load}
            className="border-white/25 bg-white/10 text-white hover:bg-white/20 hover:text-white"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
          </Button>
        }
      />

      <Card>
        <CardContent className="flex flex-wrap items-center gap-3 p-4">
          <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-1 text-xs">
            {STATUS_TABS.map((t) => (
              <button
                key={t.label}
                onClick={() => {
                  setStatus(t.value);
                  setPage(1);
                }}
                className={`rounded-md px-3 py-1 font-medium transition-all ${
                  status === t.value ? "bg-white text-slate-900 shadow-xs" : "text-slate-500 hover:text-slate-800"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>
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
                <th className="px-5 py-3.5">Rule &amp; Finding</th>
                <th className="px-5 py-3.5">Affected Invoice</th>
                <th className="px-5 py-3.5">Field</th>
                <th className="px-5 py-3.5">Expected</th>
                <th className="px-5 py-3.5">Actual</th>
                <th className="px-5 py-3.5">Severity</th>
                <th className="px-5 py-3.5">Status</th>
                <th className="px-5 py-3.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading && items.length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-14 text-center text-sm text-slate-500">
                    Loading validation queue...
                  </td>
                </tr>
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-14 text-center">
                    <div className="inline-flex flex-col items-center gap-1.5 text-sm text-emerald-700">
                      <CheckCircle2 className="h-8 w-8 text-emerald-500" />
                      <span className="font-semibold">All Clear</span>
                      <span className="text-xs text-slate-500">No validation errors match the selected filters.</span>
                    </div>
                  </td>
                </tr>
              ) : (
                items.map((vi) => (
                  <tr key={vi.id} className="transition-colors hover:bg-slate-50/80">
                    <td className="px-5 py-3.5">
                      <div className="font-bold text-slate-900">{vi.rule_code}</div>
                      <div className="mt-0.5 max-w-xs text-xs text-slate-500">{vi.message}</div>
                    </td>
                    <td className="px-5 py-3.5 text-xs">
                      <Link href={`/invoices/${vi.invoice_id}`} className="font-semibold text-primary hover:underline">
                        {vi.invoice_number || `Invoice #${vi.invoice_id}`}
                      </Link>
                      <div className="mt-0.5 text-slate-400">{vi.document_name}</div>
                    </td>
                    <td className="px-5 py-3.5 font-mono text-xs text-slate-700">{vi.field_name || "—"}</td>
                    <td className="px-5 py-3.5">
                      {vi.expected_value ? (
                        <span className="rounded bg-emerald-50 px-1.5 py-0.5 font-mono text-xs font-semibold text-emerald-700">
                          {vi.expected_value}
                        </span>
                      ) : (
                        "—"
                      )}
                    </td>
                    <td className="px-5 py-3.5">
                      {vi.actual_value ? (
                        <span className="rounded bg-red-50 px-1.5 py-0.5 font-mono text-xs font-semibold text-red-700">
                          {vi.actual_value}
                        </span>
                      ) : (
                        "—"
                      )}
                    </td>
                    <td className="px-5 py-3.5">
                      <StatusBadge status={vi.severity} />
                    </td>
                    <td className="px-5 py-3.5">
                      <StatusBadge status={vi.status} />
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      {perms.resolveValidation ? (
                        <div className="flex items-center justify-end gap-1">
                          {vi.status === "open" ? (
                            <>
                              <Button
                                size="sm"
                                variant="outline"
                                disabled={busyId === vi.id}
                                onClick={() => updateStatus(vi.id, "resolved")}
                                className="h-8 border-emerald-200 text-xs text-emerald-700 hover:bg-emerald-50"
                              >
                                <Check className="h-3.5 w-3.5" /> Resolve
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
                      ) : (
                        <span className="text-[11px] text-slate-400">Read-only</span>
                      )}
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
          Page <strong>{page}</strong> of <strong>{pages}</strong>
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
