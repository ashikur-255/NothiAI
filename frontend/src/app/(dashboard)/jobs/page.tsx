"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Activity, RefreshCw, RotateCcw } from "lucide-react";
import { useAuth } from "@/hooks/use-auth";
import { getPermissions } from "@/lib/permissions";
import { jobsApi } from "@/services/api";
import type { ProcessingJob } from "@/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { PageHero } from "@/components/ui/page-hero";
import { StatusBadge } from "@/components/ui/status-badge";
import { formatDateTime } from "@/utils/format";

const JOB_TABS = [
  { value: "", label: "All" },
  { value: "processing", label: "Processing" },
  { value: "completed", label: "Completed" },
  { value: "needs_review", label: "Needs Review" },
  { value: "failed", label: "Failed" },
];

export default function JobsPage() {
  const { user } = useAuth();
  const perms = getPermissions(user?.role);
  const [items, setItems] = useState<ProcessingJob[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);
  const [status, setStatus] = useState("");
  const [loading, setLoading] = useState(true);
  const [retryingId, setRetryingId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await jobsApi.list({ status: status || undefined, page, page_size: 20 });
      setItems(res.items);
      setTotal(res.total);
      setPages(res.pages);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load jobs");
    } finally {
      setLoading(false);
    }
  }, [status, page]);

  useEffect(() => {
    load();
  }, [load]);

  const hasActive = items.some((j) => ["queued", "processing", "validating"].includes(j.status));

  useEffect(() => {
    if (!hasActive) return;
    const id = setInterval(load, 2500);
    return () => clearInterval(id);
  }, [hasActive, load]);

  async function handleRetry(id: number) {
    setRetryingId(id);
    setError(null);
    try {
      await jobsApi.retry(id);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Retry failed");
    } finally {
      setRetryingId(null);
    }
  }

  return (
    <div className="space-y-6 pb-6">
      <PageHero
        badge={
          <span className="inline-flex items-center gap-1.5 rounded-full border border-white/15 bg-white/10 px-3 py-0.5 text-xs font-medium text-blue-100">
            <Activity className="h-3.5 w-3.5 text-emerald-300" />
            {hasActive ? "Active Workers Running · Live Polling" : `${total} Total Background Job${total === 1 ? "" : "s"}`}
          </span>
        }
        title="Processing Jobs"
        description="Track asynchronous OCR, table extraction, AI parsing, validation, and embedding worker tasks with one-click safe retries."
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
        <CardContent className="flex flex-wrap items-center justify-between gap-3 p-4">
          <div className="inline-flex flex-wrap rounded-lg border border-slate-200 bg-slate-50 p-1 text-xs">
            {JOB_TABS.map((t) => (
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
          <span className="text-xs text-slate-500">{total} job(s) matching filter</span>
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
                <th className="px-5 py-3.5">Job ID</th>
                <th className="px-5 py-3.5">Document</th>
                <th className="px-5 py-3.5">Status</th>
                <th className="px-5 py-3.5">Progress</th>
                <th className="px-5 py-3.5">Started</th>
                <th className="px-5 py-3.5">Completed</th>
                <th className="px-5 py-3.5">Step / Error</th>
                <th className="px-5 py-3.5 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {items.length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-14 text-center text-sm text-slate-500">
                    No processing jobs found.
                  </td>
                </tr>
              ) : (
                items.map((j) => (
                  <tr key={j.id} className="transition-colors hover:bg-slate-50/80">
                    <td className="px-5 py-3.5 font-mono text-xs font-bold text-slate-900">
                      #{j.id}
                      <div className="mt-0.5 text-[10px] font-normal text-slate-400">
                        {j.job_type} · attempt {j.attempts}/{j.max_attempts}
                      </div>
                    </td>
                    <td className="px-5 py-3.5">
                      <Link href={`/documents/${j.document_id}`} className="font-semibold text-primary hover:underline">
                        {j.document_name || `Document #${j.document_id}`}
                      </Link>
                    </td>
                    <td className="px-5 py-3.5">
                      <StatusBadge status={j.status} />
                    </td>
                    <td className="w-44 px-5 py-3.5">
                      <div className="flex items-center gap-2">
                        <div className="h-2 flex-1 overflow-hidden rounded-full bg-slate-100">
                          <div
                            className={`h-full rounded-full transition-all ${
                              j.status === "failed"
                                ? "bg-red-500"
                                : j.status === "completed"
                                  ? "bg-emerald-500"
                                  : j.status === "needs_review"
                                    ? "bg-amber-500"
                                    : "bg-gradient-to-r from-blue-600 to-indigo-500"
                            }`}
                            style={{ width: `${j.progress}%` }}
                          />
                        </div>
                        <span className="w-9 text-right text-xs font-semibold text-slate-600">{j.progress}%</span>
                      </div>
                    </td>
                    <td className="px-5 py-3.5 text-xs text-slate-500">{formatDateTime(j.started_at)}</td>
                    <td className="px-5 py-3.5 text-xs text-slate-500">{formatDateTime(j.completed_at)}</td>
                    <td className="max-w-xs px-5 py-3.5 text-xs">
                      {j.error_message ? (
                        <span className="font-medium text-red-600">{j.error_message}</span>
                      ) : (
                        <span className="text-slate-500">{j.current_step || "—"}</span>
                      )}
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      {perms.retryJobs ? (
                        ["failed", "completed", "needs_review"].includes(j.status) && (
                          <Button
                            size="sm"
                            variant="outline"
                            disabled={retryingId === j.id}
                            onClick={() => handleRetry(j.id)}
                            className="h-8 text-xs"
                          >
                            <RotateCcw className="h-3.5 w-3.5" /> Retry
                          </Button>
                        )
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
