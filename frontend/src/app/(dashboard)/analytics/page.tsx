"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Activity,
  AlertTriangle,
  ArrowUpRight,
  BarChart3,
  Building2,
  CheckCircle2,
  Clock,
  Cpu,
  Download,
  GitCompare,
  Printer,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { analyticsApi } from "@/services/api";
import type { AnalyticsMetrics } from "@/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/input";
import { formatDuration, formatMoney, formatPct } from "@/utils/format";

const DATE_RANGES: Array<{ label: string; days?: number }> = [
  { label: "7D", days: 7 },
  { label: "30D", days: 30 },
  { label: "90D", days: 90 },
  { label: "All Time", days: undefined },
];

const PIE_COLORS = {
  valid: "#10b981",
  warnings: "#f59e0b",
  errors: "#ef4444",
};

const FORMAT_COLORS: Record<string, string> = {
  pdf: "#2563eb",
  excel: "#059669",
  csv: "#7c3aed",
  image: "#ea580c",
};

export default function AnalyticsPage() {
  const [m, setM] = useState<AnalyticsMetrics | null>(null);
  const [days, setDays] = useState<number | undefined>(undefined);
  const [fileType, setFileType] = useState<string>("");
  const [trendView, setTrendView] = useState<"volume" | "latency">("volume");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await analyticsApi.metrics({
        days,
        file_type: fileType || undefined,
      });
      setM(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load analytics");
    } finally {
      setLoading(false);
    }
  }, [days, fileType]);

  useEffect(() => {
    load();
  }, [load]);

  function handleExportCsv() {
    if (!m) return;
    const lines: string[] = [
      "Section,Metric,Value",
      `Overview,Total Documents,${m.total_documents}`,
      `Overview,Succeeded Documents,${m.succeeded_documents}`,
      `Overview,Failed Documents,${m.failed_documents}`,
      `Overview,Document Success Rate (%),${m.document_success_rate_pct ?? ""}`,
      `Overview,Failure Rate (%),${m.failure_rate_pct ?? ""}`,
      `Overview,Total Invoices,${m.total_invoices}`,
      `Overview,Field Extraction Accuracy (%),${m.field_extraction_accuracy_pct ?? ""}`,
      `Overview,Average Extraction Confidence (%),${m.avg_extraction_confidence_pct ?? ""}`,
      `Performance,Average Processing Time (ms),${m.avg_processing_time_ms ?? ""}`,
      `Performance,Median Processing Time (ms),${m.median_processing_time_ms ?? ""}`,
      `Performance,P95 Processing Time (ms),${m.p95_processing_time_ms ?? ""}`,
      `Performance,OCR Average Time (ms),${m.ocr_avg_ms ?? ""}`,
      `Verification,Total Reports,${m.total_verifications}`,
      `Verification,Average Match Score (%),${m.avg_verification_match_score_pct ?? ""}`,
      "",
      "Supplier,Invoices,Total Amount,Currency,Open Issues",
      ...m.top_suppliers.map(
        (s) => `"${s.supplier_name.replaceAll('"', '""')}",${s.invoice_count},${s.total_amount},${s.currency},${s.open_issues}`
      ),
    ];
    const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `smart-invoice-ai-analytics-${new Date().toISOString().slice(0, 10)}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  if (loading && !m) {
    return (
      <div className="space-y-6">
        <div className="h-24 animate-pulse rounded-2xl bg-slate-200/70" />
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-5">
          {Array.from({ length: 5 }).map((_, i) => (
            <div key={i} className="h-32 animate-pulse rounded-xl bg-slate-200/70" />
          ))}
        </div>
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <div className="h-80 animate-pulse rounded-xl bg-slate-200/70 lg:col-span-2" />
          <div className="h-80 animate-pulse rounded-xl bg-slate-200/70" />
        </div>
      </div>
    );
  }

  if (error || !m) {
    return (
      <Card>
        <CardContent className="flex items-center justify-between py-8">
          <span className="text-sm text-red-600">{error || "Unable to load analytics metrics."}</span>
          <Button variant="outline" size="sm" onClick={load}>
            Retry
          </Button>
        </CardContent>
      </Card>
    );
  }

  const primaryCurrency = m.financial_volume[0];
  const validationPie = [
    { name: "Valid", value: m.validation_health.valid, color: PIE_COLORS.valid },
    { name: "Warnings", value: m.validation_health.warnings, color: PIE_COLORS.warnings },
    { name: "Errors", value: m.validation_health.errors, color: PIE_COLORS.errors },
  ].filter((d) => d.value > 0);

  const maxSupplierSpend = Math.max(...m.top_suppliers.map((s) => s.total_amount), 1);
  const totalProviderInvoices = Math.max(
    m.by_provider.reduce((acc, p) => acc + p.count, 0),
    1
  );
  const totalReviewCount = Math.max(
    m.review_funnel.approved + m.review_funnel.needs_review + m.review_funnel.pending + m.review_funnel.rejected,
    1
  );

  return (
    <div className="space-y-6 pb-6">
      {/* Premium Gradient Header Banner */}
      <div className="relative overflow-hidden rounded-2xl border border-slate-200/80 bg-gradient-to-br from-slate-900 via-slate-800 to-blue-950 p-6 text-white shadow-md">
        <div className="pointer-events-none absolute -right-16 -top-16 h-56 w-56 rounded-full bg-blue-500/20 blur-3xl" />
        <div className="pointer-events-none absolute -bottom-20 left-1/3 h-48 w-48 rounded-full bg-emerald-500/15 blur-3xl" />

        <div className="relative flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
          <div className="space-y-1.5">
            <div className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/10 px-3 py-1 text-xs font-medium text-blue-100 backdrop-blur">
              <Sparkles className="h-3.5 w-3.5 text-emerald-300" />
              Live PostgreSQL Telemetry · Zero Fabricated Metrics
            </div>
            <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">Analytics &amp; Intelligence Reports</h1>
            <p className="max-w-2xl text-sm text-slate-300">
              Real-time extraction accuracy, financial spend intelligence, OCR processing latency, and cross-verification audit metrics.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {/* Timeframe pill selector */}
            <div className="inline-flex rounded-lg border border-white/15 bg-white/10 p-1 backdrop-blur">
              {DATE_RANGES.map((r) => {
                const active = days === r.days;
                return (
                  <button
                    key={r.label}
                    onClick={() => setDays(r.days)}
                    className={`rounded-md px-2.5 py-1 text-xs font-medium transition-all ${
                      active ? "bg-white text-slate-900 shadow-sm" : "text-slate-200 hover:bg-white/10"
                    }`}
                  >
                    {r.label}
                  </button>
                );
              })}
            </div>

            <Select
              value={fileType}
              onChange={(e) => setFileType(e.target.value)}
              className="h-9 border-white/20 bg-white/10 text-xs text-white [&>option]:text-slate-900"
            >
              <option value="">All Formats</option>
              <option value="pdf">PDF Only</option>
              <option value="image">Image Only</option>
              <option value="excel">Excel Only</option>
              <option value="csv">CSV Only</option>
            </Select>

            <Button
              size="sm"
              variant="secondary"
              onClick={handleExportCsv}
              className="bg-white text-slate-900 hover:bg-slate-100"
            >
              <Download className="h-3.5 w-3.5" /> Export CSV
            </Button>
            <Button
              size="sm"
              variant="outline"
              onClick={() => window.print()}
              className="border-white/25 bg-white/10 text-white hover:bg-white/20 hover:text-white"
            >
              <Printer className="h-3.5 w-3.5" /> Print
            </Button>
            <Button
              size="icon"
              variant="outline"
              onClick={load}
              disabled={loading}
              title="Refresh metrics"
              className="border-white/25 bg-white/10 text-white hover:bg-white/20 hover:text-white"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            </Button>
          </div>
        </div>
      </div>

      {/* 5 Executive KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
        {/* 1. Financial Volume */}
        <Card className="relative overflow-hidden border-slate-200/80 transition-all hover:-translate-y-0.5 hover:shadow-md">
          <div className="h-1 w-full bg-gradient-to-r from-blue-600 to-indigo-500" />
          <CardContent className="p-5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-slate-500">Total Financial Volume</span>
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-50 text-blue-600">
                <TrendingUp className="h-4 w-4" />
              </div>
            </div>
            <div className="mt-2.5 text-2xl font-bold tracking-tight text-slate-900">
              {primaryCurrency ? formatMoney(primaryCurrency.total_amount, primaryCurrency.currency) : "—"}
            </div>
            <p className="mt-1.5 text-xs text-slate-500">
              {primaryCurrency
                ? `VAT/Tax: ${formatMoney(primaryCurrency.total_tax, primaryCurrency.currency)} · ${m.total_invoices} invoice(s)`
                : "No extracted invoices in range"}
            </p>
          </CardContent>
        </Card>

        {/* 2. Document Success Rate */}
        <Card className="relative overflow-hidden border-slate-200/80 transition-all hover:-translate-y-0.5 hover:shadow-md">
          <div className="h-1 w-full bg-gradient-to-r from-emerald-500 to-teal-500" />
          <CardContent className="p-5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-slate-500">Document Success Rate</span>
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-50 text-emerald-600">
                <CheckCircle2 className="h-4 w-4" />
              </div>
            </div>
            <div className="mt-2.5 flex items-baseline gap-2">
              <span className="text-2xl font-bold tracking-tight text-emerald-700">
                {formatPct(m.document_success_rate_pct, 1)}
              </span>
              {m.failure_rate_pct != null && (
                <span className="text-xs font-medium text-slate-400">
                  ({formatPct(m.failure_rate_pct, 1)} failed)
                </span>
              )}
            </div>
            <div className="mt-2.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
              <div
                className="h-full rounded-full bg-emerald-500 transition-all"
                style={{ width: `${m.document_success_rate_pct ?? 0}%` }}
              />
            </div>
            <p className="mt-1.5 text-xs text-slate-500">
              {m.succeeded_documents} of {m.total_documents} document(s) processed
            </p>
          </CardContent>
        </Card>

        {/* 3. Field Extraction Accuracy */}
        <Card className="relative overflow-hidden border-slate-200/80 transition-all hover:-translate-y-0.5 hover:shadow-md">
          <div className="h-1 w-full bg-gradient-to-r from-violet-600 to-purple-500" />
          <CardContent className="p-5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-slate-500">Field Extraction Accuracy</span>
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-violet-50 text-violet-600">
                <ShieldCheck className="h-4 w-4" />
              </div>
            </div>
            <div className="mt-2.5 flex items-baseline gap-2">
              <span className="text-2xl font-bold tracking-tight text-slate-900">
                {m.field_extraction_accuracy_pct != null ? formatPct(m.field_extraction_accuracy_pct, 1) : "Pending"}
              </span>
              {m.avg_extraction_confidence_pct != null && (
                <Badge variant="info" className="text-[10px]">
                  {m.avg_extraction_confidence_pct.toFixed(0)}% conf
                </Badge>
              )}
            </div>
            <p className="mt-1.5 text-xs text-slate-500">
              {m.reviewed_invoices_count > 0 ? (
                `Verified across ${m.evaluated_fields_count} fields (${m.reviewed_invoices_count} reviewed)`
              ) : (
                <Link href="/invoices" className="inline-flex items-center gap-0.5 font-medium text-primary hover:underline">
                  Review an invoice to measure <ArrowUpRight className="h-3 w-3" />
                </Link>
              )}
            </p>
          </CardContent>
        </Card>

        {/* 4. Processing Latency */}
        <Card className="relative overflow-hidden border-slate-200/80 transition-all hover:-translate-y-0.5 hover:shadow-md">
          <div className="h-1 w-full bg-gradient-to-r from-amber-500 to-orange-500" />
          <CardContent className="p-5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-slate-500">Processing Speed</span>
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-amber-50 text-amber-600">
                <Clock className="h-4 w-4" />
              </div>
            </div>
            <div className="mt-2.5 text-2xl font-bold tracking-tight text-slate-900">
              {formatDuration(m.avg_processing_time_ms)}
            </div>
            <div className="mt-1.5 flex flex-wrap gap-x-3 gap-y-0.5 text-[11px] text-slate-500">
              <span>P50: <strong>{formatDuration(m.median_processing_time_ms)}</strong></span>
              <span>P95: <strong>{formatDuration(m.p95_processing_time_ms)}</strong></span>
              {m.ocr_documents_count > 0 && (
                <span>OCR: <strong>{formatDuration(m.ocr_avg_ms)}</strong></span>
              )}
            </div>
          </CardContent>
        </Card>

        {/* 5. Cross-Verification Score */}
        <Card className="relative overflow-hidden border-slate-200/80 transition-all hover:-translate-y-0.5 hover:shadow-md">
          <div className="h-1 w-full bg-gradient-to-r from-cyan-500 to-sky-500" />
          <CardContent className="p-5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-slate-500">Cross-Verification Match</span>
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-cyan-50 text-cyan-700">
                <GitCompare className="h-4 w-4" />
              </div>
            </div>
            <div className="mt-2.5 text-2xl font-bold tracking-tight text-slate-900">
              {formatPct(m.avg_verification_match_score_pct, 1)}
            </div>
            <p className="mt-1.5 text-xs text-slate-500">
              <Link href="/verification" className="inline-flex items-center gap-0.5 font-medium text-primary hover:underline">
                {m.total_verifications} comparison report(s) <ArrowUpRight className="h-3 w-3" />
              </Link>
            </p>
          </CardContent>
        </Card>
      </div>

      {/* Primary Charts Row: Daily Trend AreaChart + Validation Health Donut */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2 pb-2">
            <div>
              <CardTitle className="flex items-center gap-2 text-base">
                <Activity className="h-4 w-4 text-primary" />
                Ingestion &amp; Extraction Trend
              </CardTitle>
              <CardDescription>Daily documents processed, invoices extracted, and average pipeline latency</CardDescription>
            </div>
            <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-0.5 text-xs">
              <button
                onClick={() => setTrendView("volume")}
                className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                  trendView === "volume" ? "bg-white text-slate-900 shadow-sm" : "text-slate-500 hover:text-slate-800"
                }`}
              >
                Volume
              </button>
              <button
                onClick={() => setTrendView("latency")}
                className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                  trendView === "latency" ? "bg-white text-slate-900 shadow-sm" : "text-slate-500 hover:text-slate-800"
                }`}
              >
                Latency (ms)
              </button>
            </div>
          </CardHeader>
          <CardContent className="h-72 pt-2">
            <ResponsiveContainer width="100%" height="100%">
              {trendView === "volume" ? (
                <AreaChart data={m.daily_trend} margin={{ top: 10, right: 16, left: -10, bottom: 0 }}>
                  <defs>
                    <linearGradient id="gradDocs" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#2563eb" stopOpacity={0.28} />
                      <stop offset="95%" stopColor="#2563eb" stopOpacity={0.02} />
                    </linearGradient>
                    <linearGradient id="gradInvs" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#10b981" stopOpacity={0.28} />
                      <stop offset="95%" stopColor="#10b981" stopOpacity={0.02} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                  <XAxis dataKey="date" tick={{ fontSize: 11, fill: "#64748b" }} tickFormatter={(d) => String(d).slice(5)} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#64748b" }} />
                  <Tooltip
                    contentStyle={{ borderRadius: 10, borderColor: "#e2e8f0", fontSize: 12 }}
                  />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Area type="monotone" dataKey="documents" name="Documents" stroke="#2563eb" strokeWidth={2.2} fill="url(#gradDocs)" />
                  <Area type="monotone" dataKey="invoices" name="Extracted Invoices" stroke="#10b981" strokeWidth={2.2} fill="url(#gradInvs)" />
                </AreaChart>
              ) : (
                <AreaChart data={m.daily_trend} margin={{ top: 10, right: 16, left: 0, bottom: 0 }}>
                  <defs>
                    <linearGradient id="gradMs" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#f59e0b" stopOpacity={0.3} />
                      <stop offset="95%" stopColor="#f59e0b" stopOpacity={0.02} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                  <XAxis dataKey="date" tick={{ fontSize: 11, fill: "#64748b" }} tickFormatter={(d) => String(d).slice(5)} />
                  <YAxis tick={{ fontSize: 11, fill: "#64748b" }} />
                  <Tooltip contentStyle={{ borderRadius: 10, borderColor: "#e2e8f0", fontSize: 12 }} />
                  <Area type="monotone" dataKey="avg_ms" name="Avg Latency (ms)" stroke="#f59e0b" strokeWidth={2.2} fill="url(#gradMs)" />
                </AreaChart>
              )}
            </ResponsiveContainer>
          </CardContent>
        </Card>

        {/* Validation Health Donut */}
        <Card className="flex flex-col">
          <CardHeader className="pb-2">
            <CardTitle className="flex items-center gap-2 text-base">
              <ShieldCheck className="h-4 w-4 text-emerald-600" />
              Invoice Validation Health
            </CardTitle>
            <CardDescription>
              {m.validation_health.open_issues} open issue(s) · {m.validation_health.resolved_issues} resolved
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-1 flex-col justify-between">
            {validationPie.length === 0 ? (
              <div className="flex h-52 items-center justify-center text-xs text-slate-400">No invoices to analyze</div>
            ) : (
              <div className="relative h-52">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={validationPie}
                      dataKey="value"
                      nameKey="name"
                      cx="50%"
                      cy="50%"
                      innerRadius={56}
                      outerRadius={82}
                      paddingAngle={3}
                    >
                      {validationPie.map((entry) => (
                        <Cell key={entry.name} fill={entry.color} />
                      ))}
                    </Pie>
                    <Tooltip contentStyle={{ borderRadius: 10, borderColor: "#e2e8f0", fontSize: 12 }} />
                  </PieChart>
                </ResponsiveContainer>
                <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
                  <span className="text-2xl font-bold text-slate-900">{m.total_invoices}</span>
                  <span className="text-[11px] text-slate-500">Invoices</span>
                </div>
              </div>
            )}

            <div className="grid grid-cols-3 gap-2 pt-2 text-center text-xs">
              <Link href="/invoices?validation_status=valid" className="rounded-lg bg-emerald-50/70 p-2 hover:bg-emerald-50">
                <div className="font-bold text-emerald-700">{m.validation_health.valid}</div>
                <div className="text-[11px] text-emerald-800">Valid</div>
              </Link>
              <Link href="/invoices?validation_status=warnings" className="rounded-lg bg-amber-50/70 p-2 hover:bg-amber-50">
                <div className="font-bold text-amber-700">{m.validation_health.warnings}</div>
                <div className="text-[11px] text-amber-800">Warnings</div>
              </Link>
              <Link href="/invoices?validation_status=errors" className="rounded-lg bg-red-50/70 p-2 hover:bg-red-50">
                <div className="font-bold text-red-700">{m.validation_health.errors}</div>
                <div className="text-[11px] text-red-800">Errors</div>
              </Link>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Format Performance + Validation Rules */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <BarChart3 className="h-4 w-4 text-blue-600" />
              Volume &amp; Latency by File Format
            </CardTitle>
            <CardDescription>Documents ingested and average end-to-end processing time per format</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="h-56">
              {m.by_file_type.length === 0 ? (
                <div className="flex h-full items-center justify-center text-xs text-slate-400">No documents in range</div>
              ) : (
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={m.by_file_type} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                    <XAxis dataKey="file_type" tick={{ fontSize: 12, fill: "#475569" }} tickFormatter={(v) => String(v).toUpperCase()} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#64748b" }} />
                    <Tooltip
                      contentStyle={{ borderRadius: 10, borderColor: "#e2e8f0", fontSize: 12 }}
                      formatter={(val, name) => [name === "avg_ms" ? `${val} ms` : val, name === "avg_ms" ? "Avg Speed" : "Documents"]}
                    />
                    <Bar dataKey="count" name="Documents" radius={[6, 6, 0, 0]} maxBarSize={52}>
                      {m.by_file_type.map((row) => (
                        <Cell key={row.file_type} fill={FORMAT_COLORS[row.file_type] || "#3b82f6"} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              )}
            </div>
            {m.by_file_type.length > 0 && (
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                {m.by_file_type.map((ft) => (
                  <div key={ft.file_type} className="rounded-lg border border-slate-100 bg-slate-50/70 p-2.5 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold uppercase text-slate-800">{ft.file_type}</span>
                      <span className="font-mono text-slate-500">{ft.count}</span>
                    </div>
                    <div className="mt-1 text-[11px] text-slate-500">
                      Avg: <strong className="text-slate-700">{formatDuration(ft.avg_ms)}</strong>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle className="flex items-center gap-2 text-base">
                <AlertTriangle className="h-4 w-4 text-orange-500" />
                Top Validation Rules Triggered
              </CardTitle>
              <CardDescription>Red = financial/required error · Amber = review warning</CardDescription>
            </div>
            <Link href="/validation" className="text-xs font-medium text-primary hover:underline">
              Open queue
            </Link>
          </CardHeader>
          <CardContent className="h-72">
            {m.by_validation_rule.length === 0 ? (
              <div className="flex h-full flex-col items-center justify-center text-center text-xs text-slate-500">
                <CheckCircle2 className="mb-2 h-8 w-8 text-emerald-500" />
                Zero validation issues triggered in this period
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={m.by_validation_rule} layout="vertical" margin={{ left: 20, right: 16 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" horizontal={false} />
                  <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11, fill: "#64748b" }} />
                  <YAxis type="category" dataKey="rule_code" width={155} tick={{ fontSize: 11, fill: "#334155" }} />
                  <Tooltip contentStyle={{ borderRadius: 10, borderColor: "#e2e8f0", fontSize: 12 }} />
                  <Bar dataKey="count" name="Occurrences" radius={[0, 6, 6, 0]} maxBarSize={24}>
                    {m.by_validation_rule.map((r) => (
                      <Cell key={r.rule_code} fill={r.severity === "error" ? "#ef4444" : "#f59e0b"} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Executive Supplier Spend & Risk Intelligence Table */}
      <Card>
        <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
          <div>
            <CardTitle className="flex items-center gap-2 text-base">
              <Building2 className="h-4 w-4 text-primary" />
              Top Suppliers by Invoice Volume
            </CardTitle>
            <CardDescription>Aggregated financial exposure and open validation flags per supplier</CardDescription>
          </div>
          <Link href="/invoices" className="text-xs font-medium text-primary hover:underline">
            Explore all invoices →
          </Link>
        </CardHeader>
        <CardContent className="overflow-x-auto p-0">
          <table className="w-full text-left text-sm">
            <thead className="border-y border-slate-200 bg-slate-50/80 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-5 py-3">Supplier</th>
                <th className="px-5 py-3">Invoices</th>
                <th className="px-5 py-3">Volume Share</th>
                <th className="px-5 py-3 text-right">Total Value</th>
                <th className="px-5 py-3 text-center">Risk / Issues</th>
                <th className="px-5 py-3 text-right">Drilldown</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {m.top_suppliers.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-10 text-center text-xs text-slate-400">
                    No supplier records available for the selected filter.
                  </td>
                </tr>
              ) : (
                m.top_suppliers.map((s) => {
                  const pct = Math.round((s.total_amount / maxSupplierSpend) * 100);
                  return (
                    <tr key={s.supplier_name} className="transition-colors hover:bg-slate-50/80">
                      <td className="px-5 py-3 font-medium text-slate-900">{s.supplier_name}</td>
                      <td className="px-5 py-3 text-xs text-slate-600">{s.invoice_count}</td>
                      <td className="w-52 px-5 py-3">
                        <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
                          <div
                            className="h-full rounded-full bg-gradient-to-r from-blue-600 to-indigo-500"
                            style={{ width: `${Math.max(pct, 4)}%` }}
                          />
                        </div>
                      </td>
                      <td className="px-5 py-3 text-right font-semibold text-slate-900">
                        {formatMoney(s.total_amount, s.currency)}
                      </td>
                      <td className="px-5 py-3 text-center">
                        {s.open_issues > 0 ? (
                          <Badge variant="destructive">{s.open_issues} open</Badge>
                        ) : (
                          <Badge variant="success">Clean</Badge>
                        )}
                      </td>
                      <td className="px-5 py-3 text-right">
                        <Link
                          href={`/invoices?search=${encodeURIComponent(s.supplier_name)}`}
                          className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline"
                        >
                          Inspect <ArrowUpRight className="h-3 w-3" />
                        </Link>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </CardContent>
      </Card>

      {/* Bottom 3 Operational Cards: Review Funnel, Extraction Engines, Cross-Verification Outcomes */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Review Workflow Funnel</CardTitle>
            <CardDescription>Current human review distribution</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            {[
              { label: "Approved", count: m.review_funnel.approved, color: "bg-emerald-500", href: "/invoices?review_status=approved" },
              { label: "Pending Review", count: m.review_funnel.pending, color: "bg-blue-500", href: "/invoices?review_status=pending" },
              { label: "Needs Manual Review", count: m.review_funnel.needs_review, color: "bg-amber-500", href: "/invoices?review_status=needs_review" },
              { label: "Rejected", count: m.review_funnel.rejected, color: "bg-red-500", href: "/invoices?review_status=rejected" },
            ].map((row) => (
              <Link key={row.label} href={row.href} className="block space-y-1 rounded-lg p-1.5 hover:bg-slate-50">
                <div className="flex items-center justify-between">
                  <span className="font-medium text-slate-700">{row.label}</span>
                  <span className="font-semibold text-slate-900">{row.count}</span>
                </div>
                <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
                  <div
                    className={`h-full rounded-full ${row.color}`}
                    style={{ width: `${Math.round((row.count / totalReviewCount) * 100)}%` }}
                  />
                </div>
              </Link>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Cpu className="h-4 w-4 text-indigo-600" />
              Extraction Engines Used
            </CardTitle>
            <CardDescription>Share across LLM, tabular ledger parser, and heuristic rules</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            {m.by_provider.length === 0 ? (
              <p className="py-6 text-center text-slate-400">No invoices extracted yet.</p>
            ) : (
              m.by_provider.map((p) => {
                const share = Math.round((p.count / totalProviderInvoices) * 100);
                return (
                  <div key={p.provider} className="space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold capitalize text-slate-800">{p.provider}</span>
                      <span className="text-slate-600">
                        {p.count} invoice(s) · <strong>{share}%</strong>
                      </span>
                    </div>
                    <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
                      <div className="h-full rounded-full bg-indigo-500" style={{ width: `${share}%` }} />
                    </div>
                  </div>
                );
              })
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle className="text-base">Cross-Verification Outcomes</CardTitle>
              <CardDescription>PDF-to-PDF &amp; PDF-to-Excel audits</CardDescription>
            </div>
            <Link href="/verification" className="text-xs font-medium text-primary hover:underline">
              Compare
            </Link>
          </CardHeader>
          <CardContent className="space-y-2.5 text-sm">
            {m.by_verification_status.length === 0 ? (
              <p className="py-6 text-center text-xs text-slate-400">No verification reports run yet.</p>
            ) : (
              m.by_verification_status.map((v) => {
                const badgeVariant =
                  v.status === "match" ? "success" : v.status === "mismatch" ? "destructive" : "warning";
                return (
                  <div
                    key={v.status}
                    className="flex items-center justify-between rounded-lg border border-slate-100 bg-slate-50/70 px-3.5 py-2.5"
                  >
                    <Badge variant={badgeVariant} className="capitalize">
                      {v.status.replaceAll("_", " ")}
                    </Badge>
                    <span className="text-xs font-semibold text-slate-900">{v.count} report(s)</span>
                  </div>
                );
              })
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
