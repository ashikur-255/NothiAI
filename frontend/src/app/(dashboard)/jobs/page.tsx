"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { RefreshCw, RotateCcw } from "lucide-react";
import { jobsApi } from "@/services/api";
import type { ProcessingJob } from "@/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Select } from "@/components/ui/input";
import { StatusBadge } from "@/components/ui/status-badge";
import { formatDateTime } from "@/utils/format";

export default function JobsPage() {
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

  // Auto-poll while any job is running
  useEffect(() => {
    const active = items.some((j) => ["queued", "processing", "validating"].includes(j.status));
    if (!active) return;
    const id = setInterval(load, 2500);
    return () => clearInterval(id);
  }, [items, load]);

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
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Processing Jobs</h1>
          <p className="text-sm text-slate-500">Asynchronous document ingestion & OCR worker queue ({total} jobs).</p>
        </div>
        <div className="flex items-center gap-2">
          <Select
            value={status}
            onChange={(e) => {
              setStatus(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All statuses</option>
            <option value="queued">Queued</option>
            <option value="processing">Processing</option>
            <option value="validating">Validating</option>
            <option value="completed">Completed</option>
            <option value="needs_review">Needs Review</option>
            <option value="failed">Failed</option>
          </Select>
          <Button variant="outline" size="sm" onClick={load}>
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
          </Button>
        </div>
      </div>

      {error && <div className="rounded-md border border-red-200 bg-red-50 px-4 py-2 text-xs text-red-700">{error}</div>}

      <Card>
        <CardContent className="overflow-x-auto p-0">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50/70 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Job ID</th>
                <th className="px-4 py-3">Document</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Progress</th>
                <th className="px-4 py-3">Started</th>
                <th className="px-4 py-3">Completed</th>
                <th className="px-4 py-3">Error / Step</th>
                <th className="px-4 py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {items.length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-12 text-center text-sm text-slate-500">
                    No processing jobs found.
                  </td>
                </tr>
              ) : (
                items.map((j) => (
                  <tr key={j.id} className="hover:bg-slate-50/80">
                    <td className="px-4 py-3 font-mono text-xs font-semibold text-slate-800">
                      #{j.id}
                      <div className="text-[10px] font-normal text-slate-400">
                        {j.job_type} · {j.attempts}/{j.max_attempts}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <Link href={`/documents/${j.document_id}`} className="font-medium text-primary hover:underline">
                        {j.document_name || `Document #${j.document_id}`}
                      </Link>
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={j.status} />
                    </td>
                    <td className="w-40 px-4 py-3">
                      <div className="flex items-center gap-2">
                        <div className="h-2 flex-1 overflow-hidden rounded-full bg-slate-200">
                          <div
                            className={`h-full transition-all ${j.status === "failed" ? "bg-red-500" : "bg-primary"}`}
                            style={{ width: `${j.progress}%` }}
                          />
                        </div>
                        <span className="w-8 text-right text-xs text-slate-600">{j.progress}%</span>
                      </div>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-500">{formatDateTime(j.started_at)}</td>
                    <td className="px-4 py-3 text-xs text-slate-500">{formatDateTime(j.completed_at)}</td>
                    <td className="max-w-xs px-4 py-3 text-xs">
                      {j.error_message ? (
                        <span className="text-red-600">{j.error_message}</span>
                      ) : (
                        <span className="text-slate-500">{j.current_step || "—"}</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-right">
                      {["failed", "completed", "needs_review"].includes(j.status) && (
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={retryingId === j.id}
                          onClick={() => handleRetry(j.id)}
                        >
                          <RotateCcw className="h-3.5 w-3.5" /> Retry
                        </Button>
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
