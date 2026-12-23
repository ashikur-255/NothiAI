"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  ArrowUpRight,
  Building2,
  CheckCircle2,
  Clock,
  Copy,
  FileSpreadsheet,
  FileText,
  Files,
  Gauge,
  GitCompare,
  Layers,
  Loader2,
  RefreshCw,
  Search,
  ShieldCheck,
  Sparkles,
  TrendingUp,
  UploadCloud,
  Wallet,
  XCircle,
} from "lucide-react";
import {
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
import { useAuth } from "@/hooks/use-auth";
import { getPermissions } from "@/lib/permissions";
import { analyticsApi } from "@/services/api";
import type { AnalyticsMetrics, DashboardSummary } from "@/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { StatusBadge } from "@/components/ui/status-badge";
import { formatBytes, formatDateTime, formatDuration, formatMoney, formatPct } from "@/utils/format";

const FILE_TYPE_META: Record<string, { label: string; short: string; color: string; pill: string }> = {
  pdf: {
    label: "PDF Documents",
    short: "PDF",
    color: "#0B2245",
    pill: "border-slate-200 bg-slate-100 text-slate-800",
  },
  image: {
    label: "Scanned Images",
    short: "IMG",
    color: "#0D9488",
    pill: "border-teal-200 bg-teal-50 text-teal-800",
  },
  excel: {
    label: "Excel Ledgers",
    short: "XLS",
    color: "#10B981",
    pill: "border-emerald-200 bg-emerald-50 text-emerald-800",
  },
  csv: {
    label: "CSV Exports",
    short: "CSV",
    color: "#6366F1",
    pill: "border-indigo-200 bg-indigo-50 text-indigo-800",
  },
};

const RULE_CATEGORY_STYLE: Record<string, { color: string; bg: string; label: string }> = {
  duplicate: { color: "#F59E0B", bg: "bg-amber-500", label: "Duplicate Invoice" },
  calculation: { color: "#EF4444", bg: "bg-rose-500", label: "Financial Math" },
  confidence: { color: "#6366F1", bg: "bg-indigo-500", label: "Low Confidence" },
  missing_field: { color: "#F97316", bg: "bg-orange-500", label: "Missing Required Field" },
  currency: { color: "#0EA5E9", bg: "bg-sky-500", label: "Currency Mismatch" },
};

function getGreeting(): string {
  const hour = new Date().getHours();
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  return "Good evening";
}

export default function DashboardPage() {
  const { user } = useAuth();
  const perms = getPermissions(user?.role);
  const [data, setData] = useState<DashboardSummary | null>(null);
  const [metrics, setMetrics] = useState<AnalyticsMetrics | null>(null);
  const [loading, setLoading] = useState(true);
  const [autoRefresh, setAutoRefresh] = useState(false);
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null);
  const [chartTab, setChartTab] = useState<"format" | "trend">("format");
  const [tabInitialized, setTabInitialized] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [dashRes, metricsRes] = await Promise.all([
        analyticsApi.dashboard(),
        analyticsApi.metrics().catch(() => null),
      ]);
      setData(dashRes);
      setMetrics(metricsRes);
      setLastUpdated(new Date());
      if (!tabInitialized) {
        const activeDays = dashRes.processing_chart.filter((d) => d.total > 0).length;
        setChartTab(activeDays >= 2 ? "trend" : "format");
        setTabInitialized(true);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dashboard");
    } finally {
      setLoading(false);
    }
  }, [tabInitialized]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (!autoRefresh) return;
    const id = setInterval(load, 8000);
    return () => clearInterval(id);
  }, [autoRefresh, load]);

  const formatData = useMemo(() => {
    if (!metrics?.by_file_type?.length) return [];
    return metrics.by_file_type.map((row) => {
      const meta = FILE_TYPE_META[row.file_type] || {
        label: row.file_type.toUpperCase(),
        short: row.file_type.toUpperCase(),
        color: "#64748B",
        pill: "border-slate-200 bg-slate-50 text-slate-700",
      };
      return {
        ...row,
        name: meta.label,
        short: meta.short,
        color: meta.color,
        pill: meta.pill,
      };
    });
  }, [metrics]);

  const validationDonut = useMemo(() => {
    const vh = metrics?.validation_health;
    if (!vh) return [];
    const items = [
      { name: "Valid", value: vh.valid, color: "#10B981" },
      { name: "Warnings", value: vh.warnings, color: "#F59E0B" },
      { name: "Errors", value: vh.errors, color: "#EF4444" },
    ].filter((x) => x.value > 0);
    return items;
  }, [metrics]);

  if (loading && !data) {
    return (
      <div className="space-y-6">
        <div className="h-44 animate-pulse rounded-2xl bg-slate-200/70" />
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="h-32 animate-pulse rounded-2xl bg-slate-200/70" />
          ))}
        </div>
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="h-20 animate-pulse rounded-xl bg-slate-200/70" />
          ))}
        </div>
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="h-80 animate-pulse rounded-2xl bg-slate-200/70 lg:col-span-7" />
          <div className="h-80 animate-pulse rounded-2xl bg-slate-200/70 lg:col-span-5" />
        </div>
      </div>
    );
  }

  if (error || !data) {
    return (
      <Card className="rounded-2xl">
        <CardContent className="flex items-center justify-between py-8">
          <span className="text-sm text-red-600">{error || "Unable to load dashboard"}</span>
          <Button variant="outline" size="sm" onClick={load}>
            Retry
          </Button>
        </CardContent>
      </Card>
    );
  }

  const c = data.counts;
  const successRate =
    c.total_documents > 0 ? Math.round((c.successfully_processed / c.total_documents) * 100) : 0;
  const totalOpenRuleIssues = data.validation_summary.reduce((acc, row) => acc + row.count, 0);
  const totalPagesProcessed = formatData.reduce((acc, row) => acc + (row.pages_total || 0), 0);
  const approvedInvoices = metrics?.review_funnel?.approved ?? 0;
  const primaryVolume = metrics?.financial_volume?.[0];
  const secondaryVolume = metrics?.financial_volume?.[1];

  return (
    <div className="space-y-6 pb-8">
      {/* Executive Command Center Header */}
      <section className="relative overflow-hidden rounded-2xl border border-slate-800/80 bg-gradient-to-br from-[#061329] via-[#0B2245] to-[#083847] p-6 text-white shadow-lg">
        {/* Subtle grid & radial ambient glow */}
        <div
          className="pointer-events-none absolute inset-0 opacity-[0.07]"
          style={{
            backgroundImage:
              "radial-gradient(circle at 1px 1px, rgba(255,255,255,0.85) 1px, transparent 0)",
            backgroundSize: "22px 22px",
          }}
        />
        <div className="pointer-events-none absolute -right-20 -top-20 h-64 w-64 rounded-full bg-teal-400/20 blur-3xl" />
        <div className="pointer-events-none absolute -bottom-24 left-1/3 h-56 w-56 rounded-full bg-blue-500/15 blur-3xl" />

        <div className="relative space-y-6">
          <div className="flex flex-col gap-5 lg:flex-row lg:items-start lg:justify-between">
            <div className="space-y-2">
              <div className="flex flex-wrap items-center gap-2.5">
                <span className="inline-flex items-center gap-2 rounded-full border border-emerald-400/30 bg-emerald-400/10 px-3 py-1 text-xs font-medium text-emerald-200">
                  <span className="relative flex h-2 w-2">
                    <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75" />
                    <span className="relative inline-flex h-2 w-2 rounded-full bg-emerald-400" />
                  </span>
                  System Operational · Live PostgreSQL
                </span>
                {lastUpdated && (
                  <span className="text-xs text-slate-300/80">
                    Synced {lastUpdated.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })}
                  </span>
                )}
              </div>

              <h1 className="text-2xl font-bold tracking-tight text-white sm:text-3xl">
                {getGreeting()}
                {user?.full_name ? `, ${user.full_name.split(" ")[0]}` : ""}
              </h1>
              <p className="max-w-2xl text-sm leading-relaxed text-slate-300">
                Real-time enterprise overview of document ingestion, OCR intelligence, deterministic financial
                validation, and cross-document reconciliation across NothiAI.
              </p>
            </div>

            <div className="flex shrink-0 flex-wrap items-center gap-2 lg:flex-nowrap">
              {perms.uploadDocuments && (
                <Link href="/upload">
                  <Button
                    size="sm"
                    className="whitespace-nowrap bg-teal-500 font-semibold text-slate-950 shadow-sm hover:bg-teal-400"
                  >
                    <UploadCloud className="h-4 w-4" /> Upload
                  </Button>
                </Link>
              )}
              <Link href="/verification">
                <Button
                  size="sm"
                  variant="outline"
                  className="whitespace-nowrap border-white/20 bg-white/10 text-white backdrop-blur-xs hover:bg-white/20 hover:text-white"
                >
                  <GitCompare className="h-4 w-4" /> {perms.runVerifications ? "Compare" : "Verifications"}
                </Button>
              </Link>
              <Link href="/search">
                <Button
                  size="sm"
                  variant="outline"
                  className="whitespace-nowrap border-white/20 bg-white/10 text-white backdrop-blur-xs hover:bg-white/20 hover:text-white"
                >
                  <Search className="h-4 w-4" /> Search
                </Button>
              </Link>
              <Button
                size="sm"
                variant="outline"
                onClick={() => setAutoRefresh((v) => !v)}
                className={`whitespace-nowrap border-white/20 text-xs ${
                  autoRefresh
                    ? "bg-emerald-500/25 text-emerald-100 hover:bg-emerald-500/35"
                    : "bg-white/10 text-slate-200 hover:bg-white/20 hover:text-white"
                }`}
              >
                <Sparkles className="h-3.5 w-3.5" /> {autoRefresh ? "Live: ON" : "Auto-Refresh"}
              </Button>
              <Button
                size="icon"
                variant="outline"
                onClick={load}
                disabled={loading}
                title="Refresh dashboard"
                className="shrink-0 border-white/20 bg-white/10 text-white hover:bg-white/20 hover:text-white"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
              </Button>
            </div>
          </div>

          {/* Integrated Real-Time Executive Telemetry Strip */}
          <div className="grid grid-cols-2 gap-3 border-t border-white/10 pt-4 lg:grid-cols-4">
            <div className="rounded-xl border border-white/10 bg-white/[0.06] px-4 py-3 backdrop-blur-xs">
              <div className="flex items-center justify-between text-[11px] font-medium uppercase tracking-wider text-slate-300">
                <span>Completion Rate</span>
                <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
              </div>
              <div className="mt-1 flex items-baseline gap-2">
                <span className="text-xl font-bold tabular-nums text-white">{successRate}%</span>
                <span className="text-xs text-slate-300">
                  {c.successfully_processed}/{c.total_documents} docs
                </span>
              </div>
            </div>

            <div className="rounded-xl border border-white/10 bg-white/[0.06] px-4 py-3 backdrop-blur-xs">
              <div className="flex items-center justify-between text-[11px] font-medium uppercase tracking-wider text-slate-300">
                <span>
                  {metrics?.field_extraction_accuracy_pct != null ? "Measured Accuracy" : "Avg AI Confidence"}
                </span>
                <TrendingUp className="h-3.5 w-3.5 text-teal-300" />
              </div>
              <div className="mt-1 flex items-baseline gap-2">
                <span className="text-xl font-bold tabular-nums text-white">
                  {metrics?.field_extraction_accuracy_pct != null
                    ? formatPct(metrics.field_extraction_accuracy_pct)
                    : formatPct(metrics?.avg_extraction_confidence_pct)}
                </span>
                <span className="text-xs text-slate-300">
                  {metrics?.evaluated_fields_count
                    ? `${metrics.evaluated_fields_count} audited fields`
                    : `${c.total_invoices} invoices`}
                </span>
              </div>
            </div>

            <div className="rounded-xl border border-white/10 bg-white/[0.06] px-4 py-3 backdrop-blur-xs">
              <div className="flex items-center justify-between text-[11px] font-medium uppercase tracking-wider text-slate-300">
                <span>Median Speed</span>
                <Gauge className="h-3.5 w-3.5 text-sky-300" />
              </div>
              <div className="mt-1 flex items-baseline gap-2">
                <span className="text-xl font-bold tabular-nums text-white">
                  {formatDuration(metrics?.median_processing_time_ms ?? metrics?.avg_processing_time_ms)}
                </span>
                <span className="text-xs text-slate-300">
                  P95 {formatDuration(metrics?.p95_processing_time_ms)}
                </span>
              </div>
            </div>

            <div className="rounded-xl border border-white/10 bg-white/[0.06] px-4 py-3 backdrop-blur-xs">
              <div className="flex items-center justify-between text-[11px] font-medium uppercase tracking-wider text-slate-300">
                <span>Processed Volume</span>
                <Wallet className="h-3.5 w-3.5 text-amber-300" />
              </div>
              <div className="mt-1 flex items-baseline gap-2">
                <span className="truncate text-xl font-bold tabular-nums text-white">
                  {primaryVolume ? formatMoney(primaryVolume.total_amount, primaryVolume.currency) : "—"}
                </span>
                {secondaryVolume && (
                  <span className="truncate text-xs text-slate-300">
                    +{metrics!.financial_volume.length - 1} curr
                  </span>
                )}
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Primary 4 Executive KPI Cards */}
      <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Link href="/documents" className="group block">
          <Card className="h-full rounded-2xl border-slate-200/90 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04)] transition-all duration-200 group-hover:-translate-y-0.5 group-hover:border-slate-300 group-hover:shadow-md">
            <CardContent className="flex h-full flex-col justify-between p-5">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Total Documents</p>
                  <p className="mt-2 text-3xl font-bold tracking-tight tabular-nums text-slate-900">
                    {c.total_documents.toLocaleString()}
                  </p>
                </div>
                <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-slate-100 text-slate-700 transition-colors group-hover:bg-[#0B2245] group-hover:text-white">
                  <Files className="h-5 w-5" />
                </div>
              </div>
              <div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-3">
                <span className="text-xs text-slate-500">
                  {totalPagesProcessed > 0
                    ? `${totalPagesProcessed.toLocaleString()} pages across ${formatData.length} formats`
                    : "Ingested across all formats"}
                </span>
                <ArrowUpRight className="h-4 w-4 text-slate-400 transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-slate-700" />
              </div>
            </CardContent>
          </Card>
        </Link>

        <Link href="/documents?status=completed" className="group block">
          <Card className="h-full rounded-2xl border-slate-200/90 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04)] transition-all duration-200 group-hover:-translate-y-0.5 group-hover:border-emerald-300 group-hover:shadow-md">
            <CardContent className="flex h-full flex-col justify-between p-5">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                    Successfully Processed
                  </p>
                  <div className="mt-2 flex items-baseline gap-2.5">
                    <p className="text-3xl font-bold tracking-tight tabular-nums text-slate-900">
                      {c.successfully_processed.toLocaleString()}
                    </p>
                    <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-semibold text-emerald-700">
                      {successRate}%
                    </span>
                  </div>
                </div>
                <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-emerald-50 text-emerald-600 transition-colors group-hover:bg-emerald-600 group-hover:text-white">
                  <CheckCircle2 className="h-5 w-5" />
                </div>
              </div>
              <div className="mt-4 space-y-1.5 border-t border-slate-100 pt-3">
                <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
                  <div
                    className="h-full rounded-full bg-gradient-to-r from-emerald-500 to-teal-500 transition-all"
                    style={{ width: `${successRate}%` }}
                  />
                </div>
                <div className="flex items-center justify-between text-xs text-slate-500">
                  <span>{c.failed_documents === 0 ? "Zero processing failures" : `${c.failed_documents} failed`}</span>
                  <ArrowUpRight className="h-3.5 w-3.5 text-slate-400 group-hover:text-emerald-600" />
                </div>
              </div>
            </CardContent>
          </Card>
        </Link>

        <Link href="/invoices" className="group block">
          <Card className="h-full rounded-2xl border-slate-200/90 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04)] transition-all duration-200 group-hover:-translate-y-0.5 group-hover:border-teal-300 group-hover:shadow-md">
            <CardContent className="flex h-full flex-col justify-between p-5">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                    Extracted Invoices
                  </p>
                  <p className="mt-2 text-3xl font-bold tracking-tight tabular-nums text-slate-900">
                    {c.total_invoices.toLocaleString()}
                  </p>
                </div>
                <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-teal-50 text-teal-700 transition-colors group-hover:bg-teal-600 group-hover:text-white">
                  <FileSpreadsheet className="h-5 w-5" />
                </div>
              </div>
              <div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-3 text-xs">
                <span className="text-slate-500">
                  <strong className="font-semibold text-emerald-700">{approvedInvoices}</strong> approved ·{" "}
                  <strong className="font-semibold text-amber-700">{c.pending_reviews}</strong> pending
                </span>
                <ArrowUpRight className="h-4 w-4 text-slate-400 group-hover:text-teal-600" />
              </div>
            </CardContent>
          </Card>
        </Link>

        <Link href="/validation" className="group block">
          <Card className="h-full rounded-2xl border-slate-200/90 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04)] transition-all duration-200 group-hover:-translate-y-0.5 group-hover:border-amber-300 group-hover:shadow-md">
            <CardContent className="flex h-full flex-col justify-between p-5">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                    Validation Alerts
                  </p>
                  <div className="mt-2 flex items-baseline gap-2.5">
                    <p className="text-3xl font-bold tracking-tight tabular-nums text-slate-900">
                      {c.validation_errors.toLocaleString()}
                    </p>
                    <span
                      className={`rounded-full px-2 py-0.5 text-xs font-semibold ${
                        c.validation_errors === 0
                          ? "bg-emerald-50 text-emerald-700"
                          : "bg-amber-50 text-amber-700"
                      }`}
                    >
                      {c.validation_errors === 0 ? "All clear" : "Open"}
                    </span>
                  </div>
                </div>
                <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-amber-50 text-amber-600 transition-colors group-hover:bg-amber-500 group-hover:text-white">
                  <AlertTriangle className="h-5 w-5" />
                </div>
              </div>
              <div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-3 text-xs">
                <span className="text-slate-500">
                  {metrics?.validation_health
                    ? `${metrics.validation_health.resolved_issues} resolved · ${c.duplicate_invoices} duplicates`
                    : `${c.duplicate_invoices} duplicate flags`}
                </span>
                <ArrowUpRight className="h-4 w-4 text-slate-400 group-hover:text-amber-600" />
              </div>
            </CardContent>
          </Card>
        </Link>
      </section>

      {/* Secondary 4 Operational Status Strip */}
      <section className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Link
          href="/jobs"
          className="flex items-center justify-between rounded-xl border border-slate-200/80 bg-white px-4 py-3 transition-all hover:border-slate-300 hover:shadow-xs"
        >
          <div className="flex items-center gap-3">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-sky-50 text-sky-600">
              <Loader2 className={`h-4 w-4 ${c.processing > 0 ? "animate-spin" : ""}`} />
            </div>
            <div>
              <p className="text-[11px] font-medium text-slate-500">Processing</p>
              <p className="text-base font-bold tabular-nums text-slate-900">{c.processing}</p>
            </div>
          </div>
          <span className="text-[11px] font-medium text-slate-400">
            {c.processing > 0 ? "Active" : "Queue idle"}
          </span>
        </Link>

        <Link
          href="/documents?status=failed"
          className="flex items-center justify-between rounded-xl border border-slate-200/80 bg-white px-4 py-3 transition-all hover:border-slate-300 hover:shadow-xs"
        >
          <div className="flex items-center gap-3">
            <div
              className={`flex h-8 w-8 items-center justify-center rounded-lg ${
                c.failed_documents === 0 ? "bg-emerald-50 text-emerald-600" : "bg-rose-50 text-rose-600"
              }`}
            >
              <XCircle className="h-4 w-4" />
            </div>
            <div>
              <p className="text-[11px] font-medium text-slate-500">Failed Documents</p>
              <p className="text-base font-bold tabular-nums text-slate-900">{c.failed_documents}</p>
            </div>
          </div>
          <span
            className={`text-[11px] font-semibold ${
              c.failed_documents === 0 ? "text-emerald-600" : "text-rose-600"
            }`}
          >
            {c.failed_documents === 0 ? "Healthy" : "Action needed"}
          </span>
        </Link>

        <Link
          href="/invoices?review_status=needs_review"
          className="flex items-center justify-between rounded-xl border border-slate-200/80 bg-white px-4 py-3 transition-all hover:border-slate-300 hover:shadow-xs"
        >
          <div className="flex items-center gap-3">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-amber-50 text-amber-600">
              <Clock className="h-4 w-4" />
            </div>
            <div>
              <p className="text-[11px] font-medium text-slate-500">Pending Reviews</p>
              <p className="text-base font-bold tabular-nums text-slate-900">{c.pending_reviews}</p>
            </div>
          </div>
          <span className="text-[11px] font-medium text-amber-700">Finance sign-off</span>
        </Link>

        <Link
          href="/invoices?is_duplicate=true"
          className="flex items-center justify-between rounded-xl border border-slate-200/80 bg-white px-4 py-3 transition-all hover:border-slate-300 hover:shadow-xs"
        >
          <div className="flex items-center gap-3">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-violet-50 text-violet-600">
              <Copy className="h-4 w-4" />
            </div>
            <div>
              <p className="text-[11px] font-medium text-slate-500">Duplicate Invoices</p>
              <p className="text-base font-bold tabular-nums text-slate-900">{c.duplicate_invoices}</p>
            </div>
          </div>
          <span className="text-[11px] font-medium text-violet-700">Flagged records</span>
        </Link>
      </section>

      {/* Main Executive Analytics Row (12 cols: 7 + 5) */}
      <section className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Left: Document Intelligence & Volume */}
        <Card className="flex flex-col rounded-2xl border-slate-200/90 shadow-[0_1px_2px_rgba(15,23,42,0.04)] lg:col-span-7">
          <CardHeader className="flex flex-col gap-3 pb-3 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <CardTitle className="flex items-center gap-2 text-base font-semibold text-slate-900">
                <Layers className="h-4 w-4 text-teal-600" />
                Document Processing Intelligence
              </CardTitle>
              <CardDescription>
                {chartTab === "format"
                  ? "Ingested volume, page count, and average latency across supported file formats"
                  : "14-day daily document ingestion breakdown by processing outcome"}
              </CardDescription>
            </div>
            <div className="flex shrink-0 items-center gap-2">
              <div className="inline-flex shrink-0 rounded-lg border border-slate-200 bg-slate-100/80 p-0.5 text-xs">
                <button
                  type="button"
                  onClick={() => setChartTab("format")}
                  className={`whitespace-nowrap rounded-md px-2.5 py-1 font-medium transition-all ${
                    chartTab === "format"
                      ? "bg-white text-slate-900 shadow-xs"
                      : "text-slate-500 hover:text-slate-800"
                  }`}
                >
                  By Format
                </button>
                <button
                  type="button"
                  onClick={() => setChartTab("trend")}
                  className={`whitespace-nowrap rounded-md px-2.5 py-1 font-medium transition-all ${
                    chartTab === "trend"
                      ? "bg-white text-slate-900 shadow-xs"
                      : "text-slate-500 hover:text-slate-800"
                  }`}
                >
                  14-Day Trend
                </button>
              </div>
              <Link
                href="/analytics"
                className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50"
              >
                Analytics <ArrowUpRight className="h-3.5 w-3.5" />
              </Link>
            </div>
          </CardHeader>

          <CardContent className="flex flex-1 flex-col justify-between pt-1">
            {chartTab === "format" && formatData.length > 0 ? (
              <div className="grid grid-cols-1 items-center gap-6 md:grid-cols-12">
                <div className="h-60 md:col-span-7">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={formatData}
                      layout="vertical"
                      margin={{ top: 4, right: 20, left: 4, bottom: 4 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" horizontal={false} />
                      <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11, fill: "#64748b" }} />
                      <YAxis
                        type="category"
                        dataKey="name"
                        width={112}
                        tick={{ fontSize: 12, fill: "#334155", fontWeight: 500 }}
                      />
                      <Tooltip
                        cursor={{ fill: "#f8fafc" }}
                        contentStyle={{ borderRadius: 12, borderColor: "#e2e8f0", fontSize: 12 }}
                        formatter={(value) => [`${value} documents`, "Ingested"]}
                      />
                      <Bar dataKey="count" radius={[0, 8, 8, 0]} maxBarSize={28}>
                        {formatData.map((entry) => (
                          <Cell key={entry.file_type} fill={entry.color} />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>

                <div className="space-y-2.5 md:col-span-5">
                  {formatData.map((item) => {
                    const share =
                      c.total_documents > 0 ? Math.round((item.count / c.total_documents) * 100) : 0;
                    return (
                      <div
                        key={item.file_type}
                        className="rounded-xl border border-slate-100 bg-slate-50/70 px-3.5 py-2.5"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <div className="flex items-center gap-2">
                            <span
                              className="h-2.5 w-2.5 rounded-full"
                              style={{ backgroundColor: item.color }}
                            />
                            <span className="text-xs font-semibold text-slate-800">{item.name}</span>
                          </div>
                          <span className="text-xs font-bold tabular-nums text-slate-900">
                            {item.count} <span className="font-normal text-slate-400">({share}%)</span>
                          </span>
                        </div>
                        <div className="mt-1 flex items-center justify-between text-[11px] text-slate-500">
                          <span>{item.pages_total} page(s)</span>
                          <span>Avg {formatDuration(item.avg_ms)}</span>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            ) : (
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.processing_chart} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                    <XAxis
                      dataKey="date"
                      tick={{ fontSize: 11, fill: "#64748b" }}
                      tickFormatter={(d) => String(d).slice(5)}
                    />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#64748b" }} />
                    <Tooltip contentStyle={{ borderRadius: 12, borderColor: "#e2e8f0", fontSize: 12 }} />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Bar dataKey="completed" name="Completed" stackId="a" fill="#10b981" maxBarSize={32} />
                    <Bar dataKey="needs_review" name="Needs Review" stackId="a" fill="#f59e0b" maxBarSize={32} />
                    <Bar dataKey="processing" name="Processing" stackId="a" fill="#0ea5e9" maxBarSize={32} />
                    <Bar
                      dataKey="failed"
                      name="Failed"
                      stackId="a"
                      fill="#ef4444"
                      radius={[5, 5, 0, 0]}
                      maxBarSize={32}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}

            <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3 text-xs text-slate-500">
              <span className="flex items-center gap-1.5">
                <Activity className="h-3.5 w-3.5 text-teal-600" />
                OCR Applied on <strong className="text-slate-800">{metrics?.ocr_documents_count ?? 0}</strong>{" "}
                document(s) · Avg OCR {formatDuration(metrics?.ocr_avg_ms)}
              </span>
              <span className="text-slate-400">
                Verification Match Avg:{" "}
                <strong className="text-slate-700">{formatPct(metrics?.avg_verification_match_score_pct)}</strong>
              </span>
            </div>
          </CardContent>
        </Card>

        {/* Right: Validation & Risk Health */}
        <Card className="flex flex-col rounded-2xl border-slate-200/90 shadow-[0_1px_2px_rgba(15,23,42,0.04)] lg:col-span-5">
          <CardHeader className="flex flex-row items-start justify-between pb-2">
            <div>
              <CardTitle className="flex items-center gap-2 text-base font-semibold text-slate-900">
                <ShieldCheck className="h-4 w-4 text-amber-500" />
                Financial Validation Health
              </CardTitle>
              <CardDescription>Invoice compliance split &amp; open rule alerts</CardDescription>
            </div>
            <Link
              href="/validation"
              className="inline-flex items-center gap-1 text-xs font-semibold text-teal-700 hover:text-teal-800 hover:underline"
            >
              Review <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </CardHeader>

          <CardContent className="flex flex-1 flex-col justify-between gap-4 pt-1">
            {validationDonut.length > 0 ? (
              <div className="grid grid-cols-1 items-center gap-3 sm:grid-cols-2">
                <div className="relative h-44">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={validationDonut}
                        dataKey="value"
                        nameKey="name"
                        innerRadius={48}
                        outerRadius={68}
                        paddingAngle={3}
                        strokeWidth={0}
                      >
                        {validationDonut.map((entry) => (
                          <Cell key={entry.name} fill={entry.color} />
                        ))}
                      </Pie>
                      <Tooltip contentStyle={{ borderRadius: 10, borderColor: "#e2e8f0", fontSize: 12 }} />
                    </PieChart>
                  </ResponsiveContainer>
                  <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
                    <span className="text-2xl font-bold tabular-nums text-slate-900">{c.total_invoices}</span>
                    <span className="text-[10px] font-medium uppercase tracking-wider text-slate-400">
                      Invoices
                    </span>
                  </div>
                </div>

                <div className="space-y-2">
                  {validationDonut.map((slice) => {
                    const pct = c.total_invoices > 0 ? Math.round((slice.value / c.total_invoices) * 100) : 0;
                    return (
                      <div key={slice.name} className="flex items-center justify-between text-xs">
                        <span className="flex items-center gap-2 font-medium text-slate-700">
                          <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: slice.color }} />
                          {slice.name}
                        </span>
                        <span className="font-semibold tabular-nums text-slate-900">
                          {slice.value} <span className="font-normal text-slate-400">({pct}%)</span>
                        </span>
                      </div>
                    );
                  })}
                </div>
              </div>
            ) : null}

            {/* Rule Category Breakdown */}
            <div className="space-y-2.5 border-t border-slate-100 pt-3">
              <div className="flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                <span>Open Alerts by Category</span>
                <span>{totalOpenRuleIssues} active</span>
              </div>
              {data.validation_summary.length === 0 ? (
                <div className="flex items-center gap-2.5 rounded-xl border border-emerald-200/80 bg-emerald-50/50 px-3.5 py-3 text-xs font-medium text-emerald-700">
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                  All financial math &amp; compliance rules are passing cleanly.
                </div>
              ) : (
                data.validation_summary.slice(0, 4).map((row) => {
                  const style = RULE_CATEGORY_STYLE[row.category] || {
                    color: "#64748B",
                    bg: "bg-slate-500",
                    label: row.category.replaceAll("_", " "),
                  };
                  const widthPct = totalOpenRuleIssues > 0 ? Math.max(8, Math.round((row.count / totalOpenRuleIssues) * 100)) : 0;
                  return (
                    <div key={row.category} className="space-y-1">
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-medium capitalize text-slate-700">{style.label}</span>
                        <span className="font-semibold tabular-nums text-slate-900">{row.count}</span>
                      </div>
                      <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
                        <div className={`h-full rounded-full ${style.bg}`} style={{ width: `${widthPct}%` }} />
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </CardContent>
        </Card>
      </section>

      {/* Executive Financial Exposure & Top Suppliers Band (100% Live DB Data) */}
      {metrics && (metrics.financial_volume.length > 0 || metrics.top_suppliers.length > 0) && (
        <section className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Processed Financial Volume */}
          <Card className="rounded-2xl border-slate-200/90 shadow-[0_1px_2px_rgba(15,23,42,0.04)] lg:col-span-5">
            <CardHeader className="flex flex-row items-center justify-between pb-3">
              <div>
                <CardTitle className="flex items-center gap-2 text-base font-semibold text-slate-900">
                  <Wallet className="h-4 w-4 text-teal-600" />
                  Financial Volume by Currency
                </CardTitle>
                <CardDescription>Aggregated totals &amp; VAT/Tax across extracted invoices</CardDescription>
              </div>
              <Link href="/invoices" className="text-xs font-semibold text-teal-700 hover:underline">
                Ledger →
              </Link>
            </CardHeader>
            <CardContent className="space-y-3">
              {metrics.financial_volume.length === 0 ? (
                <p className="py-6 text-center text-xs text-slate-400">No currency totals extracted yet.</p>
              ) : (
                metrics.financial_volume.map((fv) => {
                  const taxPct = fv.total_amount > 0 ? Math.min(100, (fv.total_tax / fv.total_amount) * 100) : 0;
                  return (
                    <div
                      key={fv.currency}
                      className="rounded-xl border border-slate-200/70 bg-gradient-to-br from-slate-50/90 to-white p-4"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span className="rounded-md bg-[#0B2245] px-2 py-0.5 text-[11px] font-bold tracking-wider text-white">
                            {fv.currency}
                          </span>
                          <span className="text-xs text-slate-500">{fv.invoice_count} invoice(s)</span>
                        </div>
                        <span className="text-xs font-medium text-slate-500">
                          Tax: <strong className="text-slate-700">{formatMoney(fv.total_tax, fv.currency)}</strong>
                        </span>
                      </div>
                      <p className="mt-2 text-2xl font-bold tracking-tight tabular-nums text-slate-900">
                        {formatMoney(fv.total_amount, fv.currency)}
                      </p>
                      <div className="mt-2.5 flex items-center gap-2">
                        <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-slate-200/80">
                          <div
                            className="h-full rounded-full bg-teal-500"
                            style={{ width: `${Math.max(4, Math.round(taxPct))}%` }}
                          />
                        </div>
                        <span className="text-[11px] text-slate-400">{taxPct.toFixed(1)}% tax share</span>
                      </div>
                    </div>
                  );
                })
              )}
            </CardContent>
          </Card>

          {/* Top Suppliers */}
          <Card className="rounded-2xl border-slate-200/90 shadow-[0_1px_2px_rgba(15,23,42,0.04)] lg:col-span-7">
            <CardHeader className="flex flex-row items-center justify-between pb-3">
              <div>
                <CardTitle className="flex items-center gap-2 text-base font-semibold text-slate-900">
                  <Building2 className="h-4 w-4 text-slate-700" />
                  Top Suppliers by Invoice Volume
                </CardTitle>
                <CardDescription>Live vendor spend distribution &amp; audit health</CardDescription>
              </div>
              <Link href="/analytics" className="text-xs font-semibold text-teal-700 hover:underline">
                Full report →
              </Link>
            </CardHeader>
            <CardContent className="divide-y divide-slate-100">
              {metrics.top_suppliers.length === 0 ? (
                <p className="py-6 text-center text-xs text-slate-400">No supplier records available yet.</p>
              ) : (
                metrics.top_suppliers.slice(0, 5).map((sup, idx) => (
                  <div
                    key={`${sup.supplier_name}-${sup.currency}`}
                    className="flex items-center justify-between gap-3 py-2.5 first:pt-0 last:pb-0"
                  >
                    <div className="flex min-w-0 items-center gap-3">
                      <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-xs font-bold text-slate-600">
                        {idx + 1}
                      </div>
                      <div className="min-w-0">
                        <p className="truncate text-sm font-semibold text-slate-900">{sup.supplier_name}</p>
                        <p className="text-[11px] text-slate-500">
                          {sup.invoice_count} invoice{sup.invoice_count === 1 ? "" : "s"} · {sup.currency}
                        </p>
                      </div>
                    </div>
                    <div className="flex shrink-0 items-center gap-3">
                      <span className="text-sm font-bold tabular-nums text-slate-900">
                        {formatMoney(sup.total_amount, sup.currency)}
                      </span>
                      {sup.open_issues > 0 ? (
                        <span className="rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-[11px] font-semibold text-amber-700">
                          {sup.open_issues} alert{sup.open_issues === 1 ? "" : "s"}
                        </span>
                      ) : (
                        <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-700">
                          Clean
                        </span>
                      )}
                    </div>
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        </section>
      )}

      {/* Bottom 3 Live Operations Feeds */}
      <section className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Recent Uploads */}
        <Card className="rounded-2xl border-slate-200/90 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <div>
              <CardTitle className="text-base font-semibold text-slate-900">Recent Uploads</CardTitle>
              <CardDescription>Latest ingested documents</CardDescription>
            </div>
            <Link href="/documents" className="text-xs font-semibold text-teal-700 hover:underline">
              View all →
            </Link>
          </CardHeader>
          <CardContent className="divide-y divide-slate-100">
            {data.recent_uploads.length === 0 ? (
              <p className="py-8 text-center text-xs text-slate-400">No documents uploaded yet.</p>
            ) : (
              data.recent_uploads.map((d) => {
                const meta = FILE_TYPE_META[d.file_type];
                return (
                  <Link
                    key={d.id}
                    href={`/documents/${d.id}`}
                    className="-mx-2 flex items-center justify-between gap-3 rounded-xl px-2 py-2.5 transition-colors hover:bg-slate-50"
                  >
                    <div className="flex min-w-0 items-center gap-2.5">
                      <div
                        className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border text-[10px] font-bold uppercase ${
                          meta?.pill || "border-slate-200 bg-slate-50 text-slate-600"
                        }`}
                      >
                        {meta?.short || d.file_type}
                      </div>
                      <div className="min-w-0">
                        <p className="truncate text-sm font-medium text-slate-900">{d.original_filename}</p>
                        <p className="text-[11px] text-slate-500">
                          {formatBytes(d.file_size)} · {formatDuration(d.processing_time_ms)}
                        </p>
                      </div>
                    </div>
                    <StatusBadge status={d.status} />
                  </Link>
                );
              })
            )}
          </CardContent>
        </Card>

        {/* Processing Activity */}
        <Card className="rounded-2xl border-slate-200/90 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <div>
              <CardTitle className="text-base font-semibold text-slate-900">Processing Activity</CardTitle>
              <CardDescription>Background worker job telemetry</CardDescription>
            </div>
            <Link href="/jobs" className="text-xs font-semibold text-teal-700 hover:underline">
              All jobs →
            </Link>
          </CardHeader>
          <CardContent className="divide-y divide-slate-100">
            {data.recent_activity.length === 0 ? (
              <p className="py-8 text-center text-xs text-slate-400">No processing jobs yet.</p>
            ) : (
              data.recent_activity.map((j) => (
                <div key={j.id} className="space-y-1.5 py-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <Link
                      href={`/documents/${j.document_id}`}
                      className="flex min-w-0 items-center gap-1.5 text-sm font-medium text-slate-900 hover:text-teal-700"
                    >
                      <FileText className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                      <span className="truncate">
                        #{j.id} {j.document_name || `Doc #${j.document_id}`}
                      </span>
                    </Link>
                    <StatusBadge status={j.status} />
                  </div>
                  <div className="flex items-center gap-2">
                    <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-slate-100">
                      <div
                        className={`h-full rounded-full ${
                          j.status === "failed"
                            ? "bg-rose-500"
                            : j.status === "completed"
                              ? "bg-emerald-500"
                              : j.status === "needs_review"
                                ? "bg-amber-500"
                                : "bg-teal-500"
                        }`}
                        style={{ width: `${j.progress}%` }}
                      />
                    </div>
                    <span className="w-8 text-right text-[11px] font-semibold tabular-nums text-slate-500">
                      {j.progress}%
                    </span>
                  </div>
                  <p className="truncate text-[11px] text-slate-400">{j.current_step || "—"}</p>
                </div>
              ))
            )}
          </CardContent>
        </Card>

        {/* Recent Verifications */}
        <Card className="rounded-2xl border-slate-200/90 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <div>
              <CardTitle className="text-base font-semibold text-slate-900">Recent Verifications</CardTitle>
              <CardDescription>Cross-document reconciliation checks</CardDescription>
            </div>
            <Link href="/verification" className="text-xs font-semibold text-teal-700 hover:underline">
              Compare →
            </Link>
          </CardHeader>
          <CardContent className="divide-y divide-slate-100">
            {data.recent_verifications.length === 0 ? (
              <div className="py-8 text-center text-xs text-slate-400">
                <GitCompare className="mx-auto mb-2 h-6 w-6 text-slate-300" />
                No verifications run yet.
              </div>
            ) : (
              data.recent_verifications.map((v) => (
                <Link
                  key={v.id}
                  href={`/verification?id=${v.id}`}
                  className="-mx-2 block space-y-1.5 rounded-xl px-2 py-2.5 transition-colors hover:bg-slate-50"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-xs font-semibold text-slate-900">
                      {v.source_document_name}
                    </span>
                    <StatusBadge status={v.status} />
                  </div>
                  <p className="truncate text-[11px] text-slate-500">vs {v.target_document_name}</p>
                  <div className="flex items-center justify-between gap-2 pt-0.5 text-[11px] text-slate-500">
                    <Badge variant="outline" className="text-[10px] uppercase">
                      {v.verification_type.replaceAll("_", " ")}
                    </Badge>
                    <span>
                      {v.match_score != null ? (
                        <strong className="tabular-nums text-slate-800">{v.match_score}%</strong>
                      ) : (
                        "—"
                      )}{" "}
                      · {formatDateTime(v.created_at)}
                    </span>
                  </div>
                </Link>
              ))
            )}
          </CardContent>
        </Card>
      </section>
    </div>
  );
}
