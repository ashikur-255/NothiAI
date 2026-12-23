"use client";

import React, { useCallback, useEffect, useState } from "react";
import { GitCompare, Play } from "lucide-react";
import { useAuth } from "@/hooks/use-auth";
import { documentsApi, verificationsApi } from "@/services/api";
import type { DocumentItem, VerificationReport } from "@/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/input";
import { StatusBadge } from "@/components/ui/status-badge";
import { formatDateTime } from "@/utils/format";

export default function VerificationPage() {
  const { user } = useAuth();
  const canWrite = user?.role !== "viewer";
  const [docs, setDocs] = useState<DocumentItem[]>([]);
  const [reports, setReports] = useState<VerificationReport[]>([]);
  const [active, setActive] = useState<VerificationReport | null>(null);
  const [sourceId, setSourceId] = useState<string>("");
  const [targetId, setTargetId] = useState<string>("");
  const [vType, setVType] = useState<"auto" | "pdf_to_pdf" | "pdf_to_excel">("auto");
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const [dRes, vRes] = await Promise.all([
        documentsApi.list({ page: 1, page_size: 100 }),
        verificationsApi.list({ page: 1, page_size: 30 }),
      ]);
      setDocs(dRes.items);
      setReports(vRes.items);
      const requestedId =
        typeof window !== "undefined" ? Number(new URLSearchParams(window.location.search).get("id")) : 0;
      const matched = requestedId ? vRes.items.find((r) => r.id === requestedId) : undefined;
      setActive((prev) => matched || prev || (vRes.items.length > 0 ? vRes.items[0] : null));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load verification reports");
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function handleCompare() {
    if (!sourceId || !targetId) {
      setError("Select both a source document and a target document.");
      return;
    }
    setRunning(true);
    setError(null);
    try {
      const report = await verificationsApi.create(Number(sourceId), Number(targetId), vType);
      setActive(report);
      const vRes = await verificationsApi.list({ page: 1, page_size: 30 });
      setReports(vRes.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Verification failed");
    } finally {
      setRunning(false);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Cross-Document Verification</h1>
        <p className="text-sm text-slate-500">
          Reconcile extracted invoices across PDF-to-PDF documents or PDF-to-Excel/CSV ledgers with deterministic arithmetic & normalization.
        </p>
      </div>

      {/* Selector bar */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <GitCompare className="h-4 w-4 text-primary" />
            Run New Comparison
          </CardTitle>
          <CardDescription>Select two processed documents to compare headers, amounts, tax, totals, and line items.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
            <div className="space-y-1">
              <label className="text-xs font-medium text-slate-700">Source Document (e.g. PDF Invoice)</label>
              <Select className="w-full" value={sourceId} onChange={(e) => setSourceId(e.target.value)}>
                <option value="">Select source...</option>
                {docs.map((d) => (
                  <option key={d.id} value={d.id}>
                    #{d.id} · {d.original_filename} ({d.file_type.toUpperCase()})
                  </option>
                ))}
              </Select>
            </div>
            <div className="space-y-1">
              <label className="text-xs font-medium text-slate-700">Target Document (PDF / Excel / CSV)</label>
              <Select className="w-full" value={targetId} onChange={(e) => setTargetId(e.target.value)}>
                <option value="">Select target...</option>
                {docs.map((d) => (
                  <option key={d.id} value={d.id}>
                    #{d.id} · {d.original_filename} ({d.file_type.toUpperCase()})
                  </option>
                ))}
              </Select>
            </div>
            <div className="space-y-1">
              <label className="text-xs font-medium text-slate-700">Comparison Mode</label>
              <Select
                className="w-full"
                value={vType}
                onChange={(e) => setVType(e.target.value as "auto" | "pdf_to_pdf" | "pdf_to_excel")}
              >
                <option value="auto">Auto-detect</option>
                <option value="pdf_to_pdf">PDF to PDF</option>
                <option value="pdf_to_excel">PDF to Excel / CSV</option>
              </Select>
            </div>
            <div className="flex items-end">
              <Button className="w-full" onClick={handleCompare} disabled={running || !canWrite}>
                <Play className="h-4 w-4" /> {running ? "Comparing..." : "Compare Documents"}
              </Button>
            </div>
          </div>
          {error && <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">{error}</div>}
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-4">
        {/* Past reports sidebar */}
        <Card className="xl:col-span-1">
          <CardHeader>
            <CardTitle>Verification History</CardTitle>
            <CardDescription>{reports.length} report(s)</CardDescription>
          </CardHeader>
          <CardContent className="max-h-[600px] divide-y divide-slate-100 overflow-y-auto p-2">
            {reports.length === 0 ? (
              <p className="py-8 text-center text-xs text-slate-400">No verifications yet.</p>
            ) : (
              reports.map((r) => (
                <button
                  key={r.id}
                  onClick={() => setActive(r)}
                  className={`w-full rounded-lg p-3 text-left transition-colors ${
                    active?.id === r.id ? "bg-primary/10" : "hover:bg-slate-50"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-slate-900">Report #{r.id}</span>
                    <StatusBadge status={r.status} />
                  </div>
                  <p className="mt-1 truncate text-xs text-slate-700">{r.source_document_name}</p>
                  <p className="truncate text-[11px] text-slate-500">vs {r.target_document_name}</p>
                  <p className="mt-1 text-[10px] text-slate-400">
                    {r.verification_type.replaceAll("_", " ").toUpperCase()} ·{" "}
                    {r.match_score != null ? `${r.match_score}%` : "—"} · {formatDateTime(r.created_at)}
                  </p>
                </button>
              ))
            )}
          </CardContent>
        </Card>

        {/* Detailed comparison table */}
        <Card className="xl:col-span-3">
          {!active ? (
            <CardContent className="py-16 text-center text-sm text-slate-500">
              Select two documents above and click <strong>Compare Documents</strong> to view side-by-side results.
            </CardContent>
          ) : (
            <>
              <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-3">
                <div>
                  <CardTitle className="flex items-center gap-2 text-base">
                    Report #{active.id}: {active.source_document_name} vs {active.target_document_name}
                    <StatusBadge status={active.status} />
                  </CardTitle>
                  <CardDescription>
                    Type: {active.verification_type.replaceAll("_", " ").toUpperCase()} · Field Match Score:{" "}
                    {active.match_score != null ? `${active.match_score}%` : "—"} · {formatDateTime(active.created_at)}
                  </CardDescription>
                </div>
                {active.summary && (
                  <div className="flex flex-wrap gap-2 text-xs">
                    <span className="rounded-md bg-emerald-50 px-2.5 py-1 font-medium text-emerald-700">
                      Matched: {active.summary.matched_records ?? 0}
                    </span>
                    <span className="rounded-md bg-red-50 px-2.5 py-1 font-medium text-red-700">
                      Mismatched: {active.summary.mismatched_records ?? 0}
                    </span>
                    <span className="rounded-md bg-amber-50 px-2.5 py-1 font-medium text-amber-800">
                      Missing: {active.summary.missing_in_target ?? 0}
                    </span>
                  </div>
                )}
              </CardHeader>
              <CardContent className="overflow-x-auto p-0">
                <table className="w-full text-left text-xs">
                  <thead className="border-y border-slate-200 bg-slate-50 text-slate-500">
                    <tr>
                      <th className="px-4 py-2.5">Record</th>
                      <th className="px-4 py-2.5">Field / Scope</th>
                      <th className="px-4 py-2.5">Source Value</th>
                      <th className="px-4 py-2.5">Target Value</th>
                      <th className="px-4 py-2.5">Difference</th>
                      <th className="px-4 py-2.5">Status</th>
                      <th className="px-4 py-2.5">Notes</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {active.results.map((row) => {
                      const rowBg =
                        row.status === "mismatch"
                          ? "bg-red-50/50"
                          : row.status === "missing" || row.status === "uncertain" || row.status === "requires_manual_review"
                            ? "bg-amber-50/40"
                            : row.scope === "record"
                              ? "bg-slate-50/80 font-semibold"
                              : "";
                      return (
                        <tr key={row.id} className={rowBg}>
                          <td className="px-4 py-2 font-mono text-slate-700">{row.record_key || "—"}</td>
                          <td className="px-4 py-2 text-slate-800">
                            {row.field_name}
                            {row.scope !== "field" && (
                              <span className="ml-1.5 rounded bg-slate-200/70 px-1 py-0.5 text-[10px] uppercase text-slate-600">
                                {row.scope}
                              </span>
                            )}
                          </td>
                          <td className="px-4 py-2 font-mono text-slate-900">{row.source_value ?? "—"}</td>
                          <td className="px-4 py-2 font-mono text-slate-900">{row.target_value ?? "—"}</td>
                          <td className="px-4 py-2 font-mono text-slate-600">{row.difference ?? "—"}</td>
                          <td className="px-4 py-2">
                            <StatusBadge status={row.status} />
                          </td>
                          <td className="px-4 py-2 text-slate-500">
                            {row.note || (row.similarity != null ? `${row.similarity}% sim` : "—")}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </CardContent>
            </>
          )}
        </Card>
      </div>
    </div>
  );
}
