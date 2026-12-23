"use client";

import React, { useCallback, useEffect, useState } from "react";
import { ArrowRight, GitCompare, Lock, Play, Sparkles, Trash2 } from "lucide-react";
import { useAuth } from "@/hooks/use-auth";
import { getPermissions, ROLE_LABELS } from "@/lib/permissions";
import { documentsApi, verificationsApi } from "@/services/api";
import type { DocumentItem, VerificationReport } from "@/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/input";
import { PageHero } from "@/components/ui/page-hero";
import { StatusBadge } from "@/components/ui/status-badge";
import { formatDateTime } from "@/utils/format";

export default function VerificationPage() {
  const { user } = useAuth();
  const perms = getPermissions(user?.role);
  const canRun = perms.runVerifications;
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

  async function handleDeleteReport(id: number) {
    if (!confirm(`Permanently delete Verification Report #${id}?`)) return;
    setError(null);
    try {
      await verificationsApi.delete(id);
      const vRes = await verificationsApi.list({ page: 1, page_size: 30 });
      setReports(vRes.items);
      setActive(vRes.items[0] || null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete verification report");
    }
  }

  return (
    <div className="space-y-6 pb-6">
      <PageHero
        badge={
          <span className="inline-flex items-center gap-1.5 rounded-full border border-white/15 bg-white/10 px-3 py-0.5 text-xs font-medium text-cyan-200">
            <Sparkles className="h-3.5 w-3.5 text-cyan-300" />
            PDF-to-PDF &amp; PDF-to-Excel Deterministic Reconciliation
          </span>
        }
        title="Cross-Document Verification"
        description="Compare extracted invoice fields, VAT, totals, and line items across PDFs and accounting spreadsheets with deterministic normalization."
      />

      {/* Comparison Launcher */}
      {canRun ? (
        <Card className="overflow-hidden">
          <div className="h-1 w-full bg-gradient-to-r from-cyan-500 via-blue-600 to-indigo-500" />
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <GitCompare className="h-4 w-4 text-primary" />
              Run New Document Comparison
            </CardTitle>
            <CardDescription>Choose any two processed documents to generate a field-by-field reconciliation report.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
              <div className="space-y-1.5">
                <label className="text-xs font-semibold text-slate-700">Source Document (e.g. PDF Invoice)</label>
                <Select className="w-full" value={sourceId} onChange={(e) => setSourceId(e.target.value)}>
                  <option value="">Select source...</option>
                  {docs.map((d) => (
                    <option key={d.id} value={d.id}>
                      #{d.id} · {d.original_filename} ({d.file_type.toUpperCase()})
                    </option>
                  ))}
                </Select>
              </div>
              <div className="space-y-1.5">
                <label className="text-xs font-semibold text-slate-700">Target Document (PDF / Excel / CSV)</label>
                <Select className="w-full" value={targetId} onChange={(e) => setTargetId(e.target.value)}>
                  <option value="">Select target...</option>
                  {docs.map((d) => (
                    <option key={d.id} value={d.id}>
                      #{d.id} · {d.original_filename} ({d.file_type.toUpperCase()})
                    </option>
                  ))}
                </Select>
              </div>
              <div className="space-y-1.5">
                <label className="text-xs font-semibold text-slate-700">Comparison Mode</label>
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
                <Button
                  className="w-full bg-gradient-to-r from-blue-600 to-indigo-600 shadow-sm hover:from-blue-500 hover:to-indigo-500"
                  onClick={handleCompare}
                  disabled={running}
                >
                  <Play className="h-4 w-4" /> {running ? "Comparing..." : "Compare Documents"}
                </Button>
              </div>
            </div>
            {error && (
              <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-xs font-medium text-red-700">
                {error}
              </div>
            )}
          </CardContent>
        </Card>
      ) : (
        <div className="flex items-center gap-3 rounded-xl border border-amber-200/80 bg-amber-50/60 px-4 py-3 text-xs text-amber-900">
          <Lock className="h-4 w-4 shrink-0 text-amber-700" />
          <span>
            <strong>Read-Only View ({ROLE_LABELS[user?.role || "viewer"]}):</strong> Running new cross-document verifications is
            restricted to <strong>Finance Manager</strong> and <strong>Admin</strong> roles. You can inspect saved reports below.
          </span>
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-4">
        {/* Past reports sidebar */}
        <Card className="xl:col-span-1">
          <CardHeader className="pb-2">
            <CardTitle className="text-base">Verification History</CardTitle>
            <CardDescription>{reports.length} saved report(s)</CardDescription>
          </CardHeader>
          <CardContent className="max-h-[620px] space-y-2 overflow-y-auto p-3">
            {reports.length === 0 ? (
              <p className="py-10 text-center text-xs text-slate-400">No verifications yet.</p>
            ) : (
              reports.map((r) => {
                const selected = active?.id === r.id;
                async function handleDeleteReport(id: number) {
    if (!confirm(`Permanently delete Verification Report #${id}?`)) return;
    setError(null);
    try {
      await verificationsApi.delete(id);
      const vRes = await verificationsApi.list({ page: 1, page_size: 30 });
      setReports(vRes.items);
      setActive(vRes.items[0] || null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete verification report");
    }
  }

  return (
                  <button
                    key={r.id}
                    onClick={() => setActive(r)}
                    className={`w-full rounded-xl border p-3 text-left transition-all ${
                      selected
                        ? "border-blue-300 bg-blue-50/70 shadow-xs"
                        : "border-slate-200/70 bg-white hover:border-slate-300 hover:bg-slate-50"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-bold text-slate-900">Report #{r.id}</span>
                      <StatusBadge status={r.status} />
                    </div>
                    <p className="mt-1.5 truncate text-xs font-medium text-slate-800">{r.source_document_name}</p>
                    <p className="flex items-center gap-1 truncate text-[11px] text-slate-500">
                      <ArrowRight className="h-2.5 w-2.5 shrink-0" /> {r.target_document_name}
                    </p>
                    <div className="mt-2 flex items-center justify-between text-[10px] text-slate-400">
                      <span className="uppercase">{r.verification_type.replaceAll("_", " ")}</span>
                      <strong className="text-slate-700">{r.match_score != null ? `${r.match_score}%` : "—"}</strong>
                    </div>
                  </button>
                );
              })
            )}
          </CardContent>
        </Card>

        {/* Detailed comparison table */}
        <Card className="overflow-hidden xl:col-span-3">
          {!active ? (
            <CardContent className="py-20 text-center text-sm text-slate-500">
              Select two documents above and click <strong>Compare Documents</strong> to view side-by-side results.
            </CardContent>
          ) : (
            <>
              <div
                className={`h-1 w-full bg-gradient-to-r ${
                  active.status === "match"
                    ? "from-emerald-500 to-teal-500"
                    : active.status === "mismatch"
                      ? "from-red-500 to-orange-500"
                      : "from-amber-500 to-yellow-500"
                }`}
              />
              <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-3">
                <div>
                  <CardTitle className="flex flex-wrap items-center gap-2 text-base">
                    Report #{active.id}: {active.source_document_name} vs {active.target_document_name}
                    <StatusBadge status={active.status} />
                  </CardTitle>
                  <CardDescription className="mt-1">
                    Mode: {active.verification_type.replaceAll("_", " ").toUpperCase()} · Field Match Score:{" "}
                    <strong>{active.match_score != null ? `${active.match_score}%` : "—"}</strong> ·{" "}
                    {formatDateTime(active.created_at)}
                  </CardDescription>
                </div>
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  {active.summary && (
                    <>
                      <span className="rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-1 font-semibold text-emerald-700">
                        Matched: {active.summary.matched_records ?? 0}
                      </span>
                      <span className="rounded-lg border border-red-200 bg-red-50 px-2.5 py-1 font-semibold text-red-700">
                        Mismatched: {active.summary.mismatched_records ?? 0}
                      </span>
                      <span className="rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-1 font-semibold text-amber-800">
                        Missing: {active.summary.missing_in_target ?? 0}
                      </span>
                    </>
                  )}
                  {perms.deleteVerifications && (
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => handleDeleteReport(active.id)}
                      className="h-7 border-red-200 text-xs text-red-600 hover:bg-red-50"
                    >
                      <Trash2 className="h-3.5 w-3.5" /> Delete
                    </Button>
                  )}
                </div>
              </CardHeader>
              <CardContent className="overflow-x-auto p-0">
                <table className="w-full text-left text-xs">
                  <thead className="border-y border-slate-200 bg-slate-50/80 uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-3">Record</th>
                      <th className="px-4 py-3">Field / Scope</th>
                      <th className="px-4 py-3">Source Value</th>
                      <th className="px-4 py-3">Target Value</th>
                      <th className="px-4 py-3">Difference</th>
                      <th className="px-4 py-3">Status</th>
                      <th className="px-4 py-3">Notes</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {active.results.map((row) => {
                      const rowBg =
                        row.status === "mismatch"
                          ? "bg-red-50/60"
                          : row.status === "missing" || row.status === "uncertain" || row.status === "requires_manual_review"
                            ? "bg-amber-50/50"
                            : row.scope === "record"
                              ? "bg-slate-50 font-semibold"
                              : "";
                      async function handleDeleteReport(id: number) {
    if (!confirm(`Permanently delete Verification Report #${id}?`)) return;
    setError(null);
    try {
      await verificationsApi.delete(id);
      const vRes = await verificationsApi.list({ page: 1, page_size: 30 });
      setReports(vRes.items);
      setActive(vRes.items[0] || null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete verification report");
    }
  }

  return (
                        <tr key={row.id} className={rowBg}>
                          <td className="px-4 py-2.5 font-mono text-slate-700">{row.record_key || "—"}</td>
                          <td className="px-4 py-2.5 text-slate-800">
                            {row.field_name}
                            {row.scope !== "field" && (
                              <span className="ml-1.5 rounded bg-slate-200/80 px-1.5 py-0.5 text-[10px] uppercase text-slate-600">
                                {row.scope}
                              </span>
                            )}
                          </td>
                          <td className="px-4 py-2.5 font-mono text-slate-900">{row.source_value ?? "—"}</td>
                          <td className="px-4 py-2.5 font-mono text-slate-900">{row.target_value ?? "—"}</td>
                          <td className="px-4 py-2.5 font-mono font-semibold text-slate-700">{row.difference ?? "—"}</td>
                          <td className="px-4 py-2.5">
                            <StatusBadge status={row.status} />
                          </td>
                          <td className="px-4 py-2.5 text-slate-500">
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
