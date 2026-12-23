"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Activity,
  AlertTriangle,
  ArrowUpRight,
  CheckCircle2,
  Clock,
  Copy,
  FileSpreadsheet,
  FileText,
  Files,
  GitCompare,
  Loader2,
  RefreshCw,
  Search,
  Sparkles,
  UploadCloud,
  XCircle,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useAuth } from "@/hooks/use-auth";
import { getPermissions } from "@/lib/permissions";
import { analyticsApi } from "@/services/api";
import type { DashboardSummary } from "@/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { StatusBadge } from "@/components/ui/status-badge";
import { formatBytes, formatDateTime, formatDuration } from "@/utils/format";

const FILE_TYPE_BADGE: Record<string, string> = {
  pdf: "bg-blue-50 text-blue-700 border-blue-200",
  image: "bg-orange-50 text-orange-700 border-orange-200",
  excel: "bg-emerald-50 text-emerald-700 border-emerald-200",
  csv: "bg-violet-50 text-violet-700 border-violet-200",
};

const VALIDATION_BAR_COLORS = ["#f97316", "#ef4444", "#eab308", "#8b5cf6", "#3b82f6"];

export default function DashboardPage() {
  const { user } = useAuth();
  const perms = getPermissions(user?.role);
  const [data, setData] = useState<DashboardSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [autoRefresh, setAutoRefresh] = useState(false);
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await analyticsApi.dashboard();
      setData(res);
      setLastUpdated(new Date());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dashboard");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (!autoRefresh) return;
    const id = setInterval(load, 8000);
    return () => clearInterval(id);
  }, [autoRefresh, load]);

  if (loading && !data) {
    return (
      <div className="space-y-6">
        <div className="h-32 animate-pulse rounded-2xl bg-slate-200/70" />
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {Array.from({ length: 8 }).map((_, i) => (
            <div key={i} className="h-28 animate-pulse rounded-xl bg-slate-200/70" />
          ))}
        </div>
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <div className="h-80 animate-pulse rounded-xl bg-slate-200/70 lg:col-span-2" />
          <div className="h-80 animate-pulse rounded-xl bg-slate-200/70" />
        </div>
      </div>
    );
  }

  if (error || !data) {
    return (
      <Card>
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
  const successRate = c.total_documents > 0 ? Math.round((c.successfully_processed / c.total_documents) * 100) : 0;

  const kpis = [
    {
      label: "Total Documents",
      value: c.total_documents,
      sub: "Ingested across all formats",
      icon: Files,
      accent: "from-blue-600 to-indigo-500",
      iconBg: "text-blue-600 bg-blue-50",
      href: "/documents",
    },
    {
      label: "Successfully Processed",
      value: c.successfully_processed,
      sub: `${successRate}% completion rate`,
      icon: CheckCircle2,
      accent: "from-emerald-500 to-teal-500",
      iconBg: "text-emerald-600 bg-emerald-50",
      href: "/documents?status=completed",
    },
    {
      label: "Processing",
      value: c.processing,
      sub: c.processing > 0 ? "Active worker queue" : "Worker queue idle",
      icon: Loader2,
      accent: "from-sky-500 to-blue-500",
      iconBg: "text-sky-600 bg-sky-50",
      spin: c.processing > 0,
      href: "/jobs",
    },
    {
      label: "Failed Documents",
      value: c.failed_documents,
      sub: c.failed_documents === 0 ? "Zero processing failures" : "Requires retry or inspection",
      icon: XCircle,
      accent: "from-red-500 to-rose-500",
      iconBg: "text-red-600 bg-red-50",
      href: "/documents?status=failed",
    },
    {
      label: "Pending Reviews",
      value: c.pending_reviews,
      sub: "Awaiting finance sign-off",
      icon: Clock,
      accent: "from-amber-500 to-orange-500",
      iconBg: "text-amber-600 bg-amber-50",
      href: "/invoices?review_status=needs_review",
    },
    {
      label: "Total Invoices",
      value: c.total_invoices,
      sub: "Structured invoice records",
      icon: FileSpreadsheet,
      accent: "from-slate-700 to-slate-500",
      iconBg: "text-slate-700 bg-slate-100",
      href: "/invoices",
    },
    {
      label: "Validation Errors",
      value: c.validation_errors,
      sub: c.validation_errors === 0 ? "All math & rules passing" : "Open financial/rule alerts",
      icon: AlertTriangle,
      accent: "from-orange-500 to-red-500",
      iconBg: "text-orange-600 bg-orange-50",
      href: "/validation",
    },
    {
      label: "Duplicate Invoices",
      value: c.duplicate_invoices,
      sub: "Flagged by supplier & inv #",
      icon: Copy,
      accent: "from-purple-600 to-fuchsia-500",
      iconBg: "text-purple-600 bg-purple-50",
      href: "/invoices?is_duplicate=true",
    },
  ];

  return (
    <div className="space-y-6 pb-6">
      {/* Executive Operations Command Banner */}
      <div className="relative overflow-hidden rounded-2xl border border-slate-200/80 bg-gradient-to-br from-slate-900 via-slate-800 to-blue-950 p-6 text-white shadow-md">
        <div className="pointer-events-none absolute -right-12 -top-12 h-56 w-56 rounded-full bg-blue-500/20 blur-3xl" />
        <div className="pointer-events-none absolute -bottom-16 left-1/4 h-44 w-44 rounded-full bg-emerald-500/15 blur-3xl" />

        <div className="relative flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
          <div className="space-y-1.5">
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-400/30 bg-emerald-500/15 px-3 py-0.5 text-xs font-medium text-emerald-200">
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
                System Operational · Live PostgreSQL
              </span>
              {lastUpdated && (
                <span className="text-xs text-slate-400">
                  Synced {lastUpdated.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })}
                </span>
              )}
            </div>
            <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">
              Welcome back{user?.full_name ? `, ${user.full_name.split(" ")[0]}` : ""}
            </h1>
            <p className="max-w-2xl text-sm text-slate-300">
              Monitor real-time document ingestion, OCR extraction, financial validation, and cross-document verification across your organization.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {perms.uploadDocuments && (
              <Link href="/upload">
                <Button size="sm" className="bg-blue-600 text-white shadow-sm hover:bg-blue-500">
                  <UploadCloud className="h-4 w-4" /> Upload Documents
                </Button>
              </Link>
            )}
            <Link href="/verification">
              <Button
                size="sm"
                variant="outline"
                className="border-white/25 bg-white/10 text-white hover:bg-white/20 hover:text-white"
              >
                <GitCompare className="h-4 w-4" /> {perms.runVerifications ? "Compare Docs" : "Verifications"}
              </Button>
            </Link>
            <Link href="/search">
              <Button
                size="sm"
                variant="outline"
                className="border-white/25 bg-white/10 text-white hover:bg-white/20 hover:text-white"
              >
                <Search className="h-4 w-4" /> Search
              </Button>
            </Link>
            <Button
              size="sm"
              variant="outline"
              onClick={() => setAutoRefresh((v) => !v)}
              className={`border-white/25 text-xs ${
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
              className="border-white/25 bg-white/10 text-white hover:bg-white/20 hover:text-white"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            </Button>
          </div>
        </div>
      </div>

      {/* 8 Premium KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {kpis.map((k) => {
          const Icon = k.icon;
          return (
            <Link key={k.label} href={k.href} className="group block">
              <Card className="relative overflow-hidden border-slate-200/80 transition-all duration-200 group-hover:-translate-y-0.5 group-hover:border-slate-300 group-hover:shadow-md">
                <div className={`h-1 w-full bg-gradient-to-r ${k.accent}`} />
                <CardContent className="p-5">
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <p className="text-xs font-medium text-slate-500">{k.label}</p>
                      <p className="mt-1.5 text-3xl font-bold tracking-tight text-slate-900">
                        {k.value.toLocaleString()}
                      </p>
                      <p className="mt-1 text-xs text-slate-500">{k.sub}</p>
                    </div>
                    <div className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${k.iconBg}`}>
                      <Icon className={`h-5 w-5 ${k.spin ? "animate-spin" : ""}`} />
                    </div>
                  </div>
                </CardContent>
              </Card>
            </Link>
          );
        })}
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <div>
              <CardTitle className="flex items-center gap-2 text-base">
                <Activity className="h-4 w-4 text-primary" />
                Document Processing Volume (Last 14 Days)
              </CardTitle>
              <CardDescription>Daily breakdown by processing outcome across all uploaded files</CardDescription>
            </div>
            <Link
              href="/analytics"
              className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline"
            >
              Full Analytics <ArrowUpRight className="h-3.5 w-3.5" />
            </Link>
          </CardHeader>
          <CardContent className="h-72 pt-2">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.processing_chart} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                <XAxis dataKey="date" tick={{ fontSize: 11, fill: "#64748b" }} tickFormatter={(d) => String(d).slice(5)} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#64748b" }} />
                <Tooltip contentStyle={{ borderRadius: 10, borderColor: "#e2e8f0", fontSize: 12 }} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="completed" name="Completed" stackId="a" fill="#10b981" maxBarSize={36} />
                <Bar dataKey="needs_review" name="Needs Review" stackId="a" fill="#f59e0b" maxBarSize={36} />
                <Bar dataKey="processing" name="Processing" stackId="a" fill="#3b82f6" maxBarSize={36} />
                <Bar dataKey="failed" name="Failed" stackId="a" fill="#ef4444" radius={[5, 5, 0, 0]} maxBarSize={36} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card className="flex flex-col">
          <CardHeader className="flex flex-row items-start justify-between pb-2">
            <div>
              <CardTitle className="flex items-center gap-2 text-base">
                <AlertTriangle className="h-4 w-4 text-orange-500" />
                Open Validation Issues
              </CardTitle>
              <CardDescription>Active errors &amp; warnings by rule category</CardDescription>
            </div>
            <Link href="/validation" className="text-xs font-medium text-primary hover:underline">
              Review →
            </Link>
          </CardHeader>
          <CardContent className="h-72 flex-1 pt-2">
            {data.validation_summary.length === 0 ? (
              <div className="flex h-full flex-col items-center justify-center rounded-xl border border-dashed border-emerald-200 bg-emerald-50/40 text-center text-sm text-emerald-700">
                <CheckCircle2 className="mb-2 h-8 w-8 text-emerald-500" />
                <span className="font-semibold">All Clear</span>
                <span className="mt-0.5 text-xs text-emerald-600">No open validation issues</span>
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.validation_summary} layout="vertical" margin={{ left: 10, right: 16 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" horizontal={false} />
                  <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11, fill: "#64748b" }} />
                  <YAxis
                    type="category"
                    dataKey="category"
                    width={96}
                    tick={{ fontSize: 11, fill: "#334155" }}
                    tickFormatter={(v) => String(v).replaceAll("_", " ")}
                  />
                  <Tooltip contentStyle={{ borderRadius: 10, borderColor: "#e2e8f0", fontSize: 12 }} />
                  <Bar dataKey="count" name="Open Issues" radius={[0, 6, 6, 0]} maxBarSize={26}>
                    {data.validation_summary.map((item, i) => (
                      <Cell key={item.category} fill={VALIDATION_BAR_COLORS[i % VALIDATION_BAR_COLORS.length]} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Bottom 3 Live Feeds */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Recent Uploads */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <div>
              <CardTitle className="text-base">Recent Uploads</CardTitle>
              <CardDescription>Latest ingested documents</CardDescription>
            </div>
            <Link href="/documents" className="text-xs font-medium text-primary hover:underline">
              View all →
            </Link>
          </CardHeader>
          <CardContent className="divide-y divide-slate-100">
            {data.recent_uploads.length === 0 ? (
              <p className="py-8 text-center text-xs text-slate-400">No documents uploaded yet.</p>
            ) : (
              data.recent_uploads.map((d) => (
                <Link
                  key={d.id}
                  href={`/documents/${d.id}`}
                  className="-mx-2 flex items-center justify-between gap-3 rounded-lg px-2 py-2.5 transition-colors hover:bg-slate-50"
                >
                  <div className="flex min-w-0 items-center gap-2.5">
                    <div
                      className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border text-[10px] font-bold uppercase ${
                        FILE_TYPE_BADGE[d.file_type] || "border-slate-200 bg-slate-50 text-slate-600"
                      }`}
                    >
                      {d.file_type === "excel" ? "XLS" : d.file_type === "image" ? "IMG" : d.file_type}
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
              ))
            )}
          </CardContent>
        </Card>

        {/* Processing Activity */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <div>
              <CardTitle className="text-base">Processing Activity</CardTitle>
              <CardDescription>Background worker job telemetry</CardDescription>
            </div>
            <Link href="/jobs" className="text-xs font-medium text-primary hover:underline">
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
                      className="flex min-w-0 items-center gap-1.5 text-sm font-medium text-slate-900 hover:text-primary"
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
                            ? "bg-red-500"
                            : j.status === "completed"
                              ? "bg-emerald-500"
                              : j.status === "needs_review"
                                ? "bg-amber-500"
                                : "bg-blue-500"
                        }`}
                        style={{ width: `${j.progress}%` }}
                      />
                    </div>
                    <span className="w-8 text-right text-[11px] font-medium text-slate-500">{j.progress}%</span>
                  </div>
                  <p className="truncate text-[11px] text-slate-400">{j.current_step || "—"}</p>
                </div>
              ))
            )}
          </CardContent>
        </Card>

        {/* Recent Verifications */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <div>
              <CardTitle className="text-base">Recent Verifications</CardTitle>
              <CardDescription>PDF-to-PDF &amp; PDF-to-Excel checks</CardDescription>
            </div>
            <Link href="/verification" className="text-xs font-medium text-primary hover:underline">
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
                  className="-mx-2 block space-y-1.5 rounded-lg px-2 py-2.5 transition-colors hover:bg-slate-50"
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
                      {v.match_score != null ? <strong className="text-slate-700">{v.match_score}%</strong> : "—"} ·{" "}
                      {formatDateTime(v.created_at)}
                    </span>
                  </div>
                </Link>
              ))
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
