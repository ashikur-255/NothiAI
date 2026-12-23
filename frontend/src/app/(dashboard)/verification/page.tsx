"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { AlertTriangle, ArrowRight, GitCompare, Lock, Play, Sparkles, Trash2 } from "lucide-react";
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

type VerificationMode =
  | "auto"
  | "pdf_to_pdf"
  | "pdf_to_excel"
  | "pdf_to_csv"
  | "excel_to_excel"
  | "csv_to_excel"
  | "excel_to_csv"
  | "csv_to_csv"
  | "excel_to_pdf"
  | "csv_to_pdf";

const MODE_LABELS: Record<string, string> = {
  auto: "Auto-detect",
  pdf_to_pdf: "PDF to PDF",
  pdf_to_excel: "PDF to Excel",
  pdf_to_csv: "PDF to CSV",
  excel_to_excel: "Excel to Excel",
  csv_to_excel: "CSV to Excel",
  excel_to_csv: "Excel to CSV",
  csv_to_csv: "CSV to CSV",
  excel_to_pdf: "Excel to PDF",
  csv_to_pdf: "CSV to PDF",
};

function canonicalKind(fileType?: string): string {
  const ft = (fileType || "").toLowerCase();
  if (ft === "pdf" || ft === "image") return "pdf";
  return ft;
}

function detectMode(src?: DocumentItem, tgt?: DocumentItem): string | null {
  if (!src || !tgt) return null;
  const key = `${canonicalKind(src.file_type)}_to_${canonicalKind(tgt.file_type)}`;
  return key in MODE_LABELS ? key : null;
}

function canonicalSummary(report: VerificationReport) {
  const s = (report.summary || {}) as Record<string, unknown>;
  const recordRows = report.results.filter((r) => r.scope === "record");
  const matched =
    typeof s.matched_count === "number"
      ? s.matched_count
      : recordRows.filter((r) => r.status === "match").length;
  const mismatched =
    typeof s.mismatched_count === "number"
      ? s.mismatched_count
      : recordRows.filter((r) => r.status === "mismatch").length;
  const missing =
    typeof s.missing_count === "number"
      ? s.missing_count
      : recordRows.filter((r) => r.status === "missing").length;
  const missingInTarget =
    typeof s.missing_in_target === "number"
      ? s.missing_in_target
      : recordRows.filter((r) => r.status === "missing" && r.source_invoice_id != null && r.target_invoice_id == null).length;
  const missingInSource =
    typeof s.missing_in_source === "number"
      ? s.missing_in_source
      : typeof s.target_only === "number"
        ? s.target_only
        : recordRows.filter((r) => r.status === "missing" && r.source_invoice_id == null && r.target_invoice_id != null).length;
  const totalRecords =
    typeof s.total_records === "number" ? s.total_records : recordRows.length;
  const recordMatchScore =
    typeof s.record_match_score === "number"
      ? s.record_match_score
      : totalRecords > 0
        ? Math.round((matched / totalRecords) * 1000) / 10
        : 0;
  const errorMsg = typeof s.error === "string" ? s.error : null;
  return {
    matched,
    mismatched,
    missing,
    missingInTarget,
    missingInSource,
    totalRecords,
    recordMatchScore,
    errorMsg,
  };
}

export default function VerificationPage() {
  const { user } = useAuth();
  const perms = getPermissions(user?.role);
  const canRun = perms.runVerifications;
  const [docs, setDocs] = useState<DocumentItem[]>([]);
  const [reports, setReports] = useState<VerificationReport[]>([]);
  const [active, setActive] = useState<VerificationReport | null>(null);
  const [sourceId, setSourceId] = useState<string>("");
  const [targetId, setTargetId] = useState<string>("");
  const [vType, setVType] = useState<VerificationMode>("auto");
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

  const sourceDoc = useMemo(() => docs.find((d) => String(d.id) === sourceId), [docs, sourceId]);
  const targetDoc = useMemo(() => docs.find((d) => String(d.id) === targetId), [docs, targetId]);
  const detectedMode = useMemo(() => detectMode(sourceDoc, targetDoc), [sourceDoc, targetDoc]);
  const modeMismatchWarning = useMemo(() => {
    if (!detectedMode || vType === "auto" || vType === detectedMode) return null;
    return `Selected mode "${MODE_LABELS[vType] || vType}" does not match ${sourceDoc?.file_type.toUpperCase()} vs ${targetDoc?.file_type.toUpperCase()}. Switch to "${MODE_LABELS[detectedMode]}" or "Auto-detect".`;
  }, [detectedMode, vType, sourceDoc, targetDoc]);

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

  const activeSummary = useMemo(() => (active ? canonicalSummary(active) : null), [active]);

  return (
    <div className="space-y-6 pb-6">
      <PageHero
        badge={
          <span className="inline-flex items-center gap-1.5 rounded-full border border-white/15 bg-white/10 px-3 py-0.5 text-xs font-medium text-cyan-200">
            <Sparkles className="h-3.5 w-3.5 text-cyan-300" />
            Multi-Format Deterministic Reconciliation (PDF · Excel · CSV)
          </span>
        }
        title="Cross-Document Verification"
        description="Compare extracted invoice fields, VAT, charges, discounts, totals, and line items across PDFs, Excel workbooks, and CSV exports with exact Decimal tolerances."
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
            <CardDescription>
              Choose any two processed documents. Mode is strictly validated against the selected file types.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
              <div className="space-y-1.5">
                <label className="text-xs font-semibold text-slate-700">Source Document</label>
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
                <label className="text-xs font-semibold text-slate-700">Target Document</label>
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
                  onChange={(e) => setVType(e.target.value as VerificationMode)}
                >
                  <option value="auto">
                    {detectedMode ? `Auto-detect (${MODE_LABELS[detectedMode]})` : "Auto-detect"}
                  </option>
                  <option value="pdf_to_pdf">PDF to PDF</option>
                  <option value="pdf_to_excel">PDF to Excel</option>
                  <option value="pdf_to_csv">PDF to CSV</option>
                  <option value="excel_to_excel">Excel to Excel</option>
                  <option value="csv_to_excel">CSV to Excel</option>
                  <option value="excel_to_csv">Excel to CSV</option>
                  <option value="csv_to_csv">CSV to CSV</option>
                  <option value="excel_to_pdf">Excel to PDF</option>
                  <option value="csv_to_pdf">CSV to PDF</option>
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

            {modeMismatchWarning && (
              <div className="flex items-center gap-2 rounded-xl border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs font-medium text-amber-900">
                <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600" />
                <span>{modeMismatchWarning}</span>
              </div>
            )}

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
                const modeLabel = MODE_LABELS[r.verification_type] || r.verification_type.replaceAll("_", " ").toUpperCase();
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
                      <span className="font-medium uppercase">{modeLabel}</span>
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
          {!active || !activeSummary ? (
            <CardContent className="py-20 text-center text-sm text-slate-500">
              Select two documents above and click <strong>Compare Documents</strong> to view side-by-side results.
            </CardContent>
          ) : (
            <>
              <div
                className={`h-1 w-full bg-gradient-to-r ${
                  active.status === "match"
                    ? "from-emerald-500 to-teal-500"
                    : active.status === "mismatch" || active.status === "error"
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
                    Mode:{" "}
                    <strong>
                      {(MODE_LABELS[active.verification_type] || active.verification_type.replaceAll("_", " ")).toUpperCase()}
                    </strong>{" "}
                    · Field Match Score:{" "}
                    <strong>{active.match_score != null ? `${active.match_score}%` : "—"}</strong> · Record Match:{" "}
                    <strong>
                      {activeSummary.matched}/{activeSummary.totalRecords} ({activeSummary.recordMatchScore}%)
                    </strong>{" "}
                    · {formatDateTime(active.created_at)}
                  </CardDescription>
                </div>

                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <span className="rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-1 font-semibold text-emerald-700">
                    Matched: {activeSummary.matched}
                  </span>
                  <span className="rounded-lg border border-red-200 bg-red-50 px-2.5 py-1 font-semibold text-red-700">
                    Mismatched: {activeSummary.mismatched}
                  </span>
                  <span
                    title={`Missing in target: ${activeSummary.missingInTarget} · Missing in source: ${activeSummary.missingInSource}`}
                    className="rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-1 font-semibold text-amber-800"
                  >
                    Missing: {activeSummary.missing}
                    {activeSummary.missing > 0 && (
                      <span className="ml-1 font-normal text-amber-700">
                        ({activeSummary.missingInTarget} tgt / {activeSummary.missingInSource} src)
                      </span>
                    )}
                  </span>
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

              {activeSummary.errorMsg && (
                <div className="mx-6 mb-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs font-medium text-red-700">
                  {activeSummary.errorMsg}
                </div>
              )}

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
                    {active.results.length === 0 ? (
                      <tr>
                        <td colSpan={7} className="py-10 text-center text-slate-400">
                          No comparable invoice records were found for this verification report.
                        </td>
                      </tr>
                    ) : (
                      active.results.map((row) => {
                        const rowBg =
                          row.status === "mismatch" || row.status === "error"
                            ? "bg-red-50/60"
                            : row.status === "missing" || row.status === "uncertain" || row.status === "requires_manual_review"
                              ? "bg-amber-50/50"
                              : row.scope === "record"
                                ? "bg-slate-50 font-semibold"
                                : "";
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
                      })
                    )}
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
