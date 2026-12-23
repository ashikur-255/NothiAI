"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Copy,
  FileSpreadsheet,
  Files,
  GitCompare,
  Loader2,
  RefreshCw,
  XCircle,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { analyticsApi } from "@/services/api";
import type { DashboardSummary } from "@/types";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { StatusBadge } from "@/components/ui/status-badge";
import { formatBytes, formatDateTime, formatDuration } from "@/utils/format";

export default function DashboardPage() {
  const [data, setData] = useState<DashboardSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    setLoading(true);
    setError(null);
    try {
      setData(await analyticsApi.dashboard());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dashboard");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  if (loading && !data) {
    return <div className="py-12 text-center text-sm text-slate-500">Loading dashboard metrics...</div>;
  }

  if (error || !data) {
    return (
      <Card>
        <CardContent className="flex items-center justify-between py-6">
          <span className="text-sm text-red-600">{error || "Unable to load dashboard"}</span>
          <Button variant="outline" size="sm" onClick={load}>
            Retry
          </Button>
        </CardContent>
      </Card>
    );
  }

  const c = data.counts;
  const kpis = [
    { label: "Total Documents", value: c.total_documents, icon: Files, color: "text-blue-600 bg-blue-50", href: "/documents" },
    { label: "Successfully Processed", value: c.successfully_processed, icon: CheckCircle2, color: "text-emerald-600 bg-emerald-50", href: "/documents?status=completed" },
    { label: "Processing", value: c.processing, icon: Loader2, color: "text-indigo-600 bg-indigo-50", href: "/jobs" },
    { label: "Failed Documents", value: c.failed_documents, icon: XCircle, color: "text-red-600 bg-red-50", href: "/documents?status=failed" },
    { label: "Pending Reviews", value: c.pending_reviews, icon: Clock, color: "text-amber-600 bg-amber-50", href: "/invoices?review_status=needs_review" },
    { label: "Total Invoices", value: c.total_invoices, icon: FileSpreadsheet, color: "text-slate-700 bg-slate-100", href: "/invoices" },
    { label: "Validation Errors", value: c.validation_errors, icon: AlertTriangle, color: "text-orange-600 bg-orange-50", href: "/validation" },
    { label: "Duplicate Invoices", value: c.duplicate_invoices, icon: Copy, color: "text-purple-600 bg-purple-50", href: "/invoices?is_duplicate=true" },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Operations Dashboard</h1>
          <p className="text-sm text-slate-500">Live document ingestion, extraction, financial validation, and verification status.</p>
        </div>
        <Button variant="outline" size="sm" onClick={load} disabled={loading}>
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </Button>
      </div>

      {/* 8 KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {kpis.map((k) => {
          const Icon = k.icon;
          return (
            <Link key={k.label} href={k.href}>
              <Card className="transition-shadow hover:shadow-md">
                <CardContent className="flex items-center justify-between p-5">
                  <div>
                    <p className="text-xs font-medium text-slate-500">{k.label}</p>
                    <p className="mt-1.5 text-2xl font-bold text-slate-900">{k.value.toLocaleString()}</p>
                  </div>
                  <div className={`flex h-10 w-10 items-center justify-center rounded-lg ${k.color}`}>
                    <Icon className="h-5 w-5" />
                  </div>
                </CardContent>
              </Card>
            </Link>
          );
        })}
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Document Processing Volume (Last 14 Days)</CardTitle>
            <CardDescription>Daily breakdown by final processing outcome</CardDescription>
          </CardHeader>
          <CardContent className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.processing_chart}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="date" tick={{ fontSize: 11 }} tickFormatter={(d) => String(d).slice(5)} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="completed" name="Completed" stackId="a" fill="#10b981" radius={[0, 0, 0, 0]} />
                <Bar dataKey="needs_review" name="Needs Review" stackId="a" fill="#f59e0b" />
                <Bar dataKey="processing" name="Processing" stackId="a" fill="#3b82f6" />
                <Bar dataKey="failed" name="Failed" stackId="a" fill="#ef4444" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Open Validation Issues</CardTitle>
            <CardDescription>Active errors & warnings by category</CardDescription>
          </CardHeader>
          <CardContent className="h-72">
            {data.validation_summary.length === 0 ? (
              <div className="flex h-full flex-col items-center justify-center text-center text-sm text-slate-500">
                <CheckCircle2 className="mb-2 h-8 w-8 text-emerald-500" />
                No open validation issues
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.validation_summary} layout="vertical" margin={{ left: 10 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11 }} />
                  <YAxis type="category" dataKey="category" width={95} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="count" name="Open Issues" fill="#f97316" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Bottom panels */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Recent Uploads */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>Recent Uploads</CardTitle>
              <CardDescription>Latest ingested files</CardDescription>
            </div>
            <Link href="/documents" className="text-xs font-medium text-primary hover:underline">
              View all
            </Link>
          </CardHeader>
          <CardContent className="divide-y divide-slate-100">
            {data.recent_uploads.length === 0 ? (
              <p className="py-6 text-center text-xs text-slate-500">No documents uploaded yet.</p>
            ) : (
              data.recent_uploads.map((d) => (
                <Link
                  key={d.id}
                  href={`/documents/${d.id}`}
                  className="flex items-center justify-between gap-3 py-2.5 hover:bg-slate-50"
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-slate-900">{d.original_filename}</p>
                    <p className="text-xs text-slate-500">
                      {d.file_type.toUpperCase()} · {formatBytes(d.file_size)} · {formatDuration(d.processing_time_ms)}
                    </p>
                  </div>
                  <StatusBadge status={d.status} />
                </Link>
              ))
            )}
          </CardContent>
        </Card>

        {/* Processing Activity */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>Processing Activity</CardTitle>
              <CardDescription>Recent background worker jobs</CardDescription>
            </div>
            <Link href="/jobs" className="text-xs font-medium text-primary hover:underline">
              All jobs
            </Link>
          </CardHeader>
          <CardContent className="divide-y divide-slate-100">
            {data.recent_activity.length === 0 ? (
              <p className="py-6 text-center text-xs text-slate-500">No processing jobs yet.</p>
            ) : (
              data.recent_activity.map((j) => (
                <div key={j.id} className="py-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <Link href={`/documents/${j.document_id}`} className="truncate text-sm font-medium text-slate-900 hover:text-primary">
                      #{j.id} {j.document_name || `Doc #${j.document_id}`}
                    </Link>
                    <StatusBadge status={j.status} />
                  </div>
                  <div className="mt-1 flex items-center justify-between text-xs text-slate-500">
                    <span className="truncate">{j.current_step || "—"}</span>
                    <span>{j.progress}%</span>
                  </div>
                </div>
              ))
            )}
          </CardContent>
        </Card>

        {/* Recent Verifications */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>Recent Verifications</CardTitle>
              <CardDescription>Cross-document comparisons</CardDescription>
            </div>
            <Link href="/verification" className="text-xs font-medium text-primary hover:underline">
              Compare
            </Link>
          </CardHeader>
          <CardContent className="divide-y divide-slate-100">
            {data.recent_verifications.length === 0 ? (
              <div className="py-6 text-center text-xs text-slate-500">
                <GitCompare className="mx-auto mb-2 h-6 w-6 text-slate-300" />
                No verifications run yet.
              </div>
            ) : (
              data.recent_verifications.map((v) => (
                <Link key={v.id} href={`/verification?id=${v.id}`} className="block py-2.5 hover:bg-slate-50">
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-xs font-medium text-slate-900">
                      {v.source_document_name} vs {v.target_document_name}
                    </span>
                    <StatusBadge status={v.status} />
                  </div>
                  <p className="mt-1 text-xs text-slate-500">
                    {v.verification_type.replaceAll("_", " ").toUpperCase()} ·{" "}
                    {v.match_score != null ? `${v.match_score}% match` : "—"} · {formatDateTime(v.created_at)}
                  </p>
                </Link>
              ))
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
