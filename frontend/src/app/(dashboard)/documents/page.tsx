"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Eye, Files, RefreshCw, ScanLine, Search, Trash2, UploadCloud } from "lucide-react";
import { useAuth } from "@/hooks/use-auth";
import { getPermissions } from "@/lib/permissions";
import { documentsApi } from "@/services/api";
import type { DocumentItem } from "@/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { PageHero } from "@/components/ui/page-hero";
import { StatusBadge } from "@/components/ui/status-badge";
import { formatBytes, formatDateTime, formatDuration } from "@/utils/format";

const FORMAT_BADGE: Record<string, string> = {
  pdf: "bg-blue-50 text-blue-700 border-blue-200",
  image: "bg-orange-50 text-orange-700 border-orange-200",
  excel: "bg-emerald-50 text-emerald-700 border-emerald-200",
  csv: "bg-violet-50 text-violet-700 border-violet-200",
};

const STATUS_PILLS = [
  { value: "", label: "All" },
  { value: "completed", label: "Completed" },
  { value: "needs_review", label: "Needs Review" },
  { value: "processing", label: "Processing" },
  { value: "failed", label: "Failed" },
];

export default function DocumentsPage() {
  const { user } = useAuth();
  const perms = getPermissions(user?.role);
  const canWrite = perms.reprocessDocuments;
  const canDelete = perms.deleteDocuments;
  const [items, setItems] = useState<DocumentItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);
  const [search, setSearch] = useState("");
  const [fileType, setFileType] = useState("");
  const [status, setStatus] = useState("");
  const [initialized, setInitialized] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (typeof window !== "undefined") {
      const sp = new URLSearchParams(window.location.search);
      if (sp.get("status")) setStatus(sp.get("status") || "");
      if (sp.get("file_type")) setFileType(sp.get("file_type") || "");
      if (sp.get("search")) setSearch(sp.get("search") || "");
    }
    setInitialized(true);
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await documentsApi.list({
        search: search || undefined,
        file_type: fileType || undefined,
        status: status || undefined,
        page,
        page_size: 15,
      });
      setItems(res.items);
      setTotal(res.total);
      setPages(res.pages);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load documents");
    } finally {
      setLoading(false);
    }
  }, [search, fileType, status, page]);

  useEffect(() => {
    if (initialized) load();
  }, [initialized, load]);

  async function handleReprocess(id: number) {
    setBusyId(id);
    try {
      await documentsApi.reprocess(id);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reprocess failed");
    } finally {
      setBusyId(null);
    }
  }

  async function handleDelete(id: number, name: string) {
    if (!confirm(`Delete "${name}" and all its extracted invoices?`)) return;
    setBusyId(id);
    try {
      await documentsApi.delete(id);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed");
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div className="space-y-6 pb-6">
      <PageHero
        badge={
          <span className="inline-flex items-center gap-1.5 rounded-full border border-white/15 bg-white/10 px-3 py-0.5 text-xs font-medium text-blue-100">
            <Files className="h-3.5 w-3.5 text-blue-300" />
            {total.toLocaleString()} Document{total === 1 ? "" : "s"} Repository
          </span>
        }
        title="All Documents"
        description="Browse, filter, inspect visual page previews, and reprocess every PDF, image, Excel, and CSV document stored in your workspace."
        actions={
          <>
            <Button
              variant="outline"
              size="sm"
              onClick={load}
              className="border-white/25 bg-white/10 text-white hover:bg-white/20 hover:text-white"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
            </Button>
            {perms.uploadDocuments && (
              <Link href="/upload">
                <Button size="sm" className="bg-blue-600 text-white hover:bg-blue-500">
                  <UploadCloud className="h-4 w-4" /> Upload Documents
                </Button>
              </Link>
            )}
          </>
        }
      />

      {/* Filter Bar */}
      <Card>
        <CardContent className="flex flex-wrap items-center gap-3 p-4">
          <div className="relative min-w-[240px] flex-1">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <Input
              placeholder="Search by filename..."
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              className="pl-9"
            />
          </div>
          <div className="inline-flex flex-wrap rounded-lg border border-slate-200 bg-slate-50 p-1 text-xs">
            {STATUS_PILLS.map((p) => (
              <button
                key={p.label}
                onClick={() => {
                  setStatus(p.value);
                  setPage(1);
                }}
                className={`rounded-md px-2.5 py-1 font-medium transition-all ${
                  status === p.value ? "bg-white text-slate-900 shadow-xs" : "text-slate-500 hover:text-slate-800"
                }`}
              >
                {p.label}
              </button>
            ))}
          </div>
          <Select
            value={fileType}
            onChange={(e) => {
              setFileType(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All formats</option>
            <option value="pdf">PDF</option>
            <option value="image">Image</option>
            <option value="excel">Excel</option>
            <option value="csv">CSV</option>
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
                <th className="px-5 py-3.5">Document</th>
                <th className="px-5 py-3.5">Format</th>
                <th className="px-5 py-3.5">Pages</th>
                <th className="px-5 py-3.5">File Size</th>
                <th className="px-5 py-3.5">Status</th>
                <th className="px-5 py-3.5">Speed</th>
                <th className="px-5 py-3.5">Uploaded</th>
                <th className="px-5 py-3.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading && items.length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-14 text-center text-sm text-slate-500">
                    Loading documents...
                  </td>
                </tr>
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-14 text-center text-sm text-slate-500">
                    No matching documents found.
                  </td>
                </tr>
              ) : (
                items.map((doc) => (
                  <tr key={doc.id} className="transition-colors hover:bg-slate-50/80">
                    <td className="px-5 py-3.5">
                      <div className="flex items-center gap-2.5">
                        <div
                          className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border text-[10px] font-bold uppercase ${
                            FORMAT_BADGE[doc.file_type] || "border-slate-200 bg-slate-50 text-slate-600"
                          }`}
                        >
                          {doc.file_type === "excel" ? "XLS" : doc.file_type === "image" ? "IMG" : doc.file_type}
                        </div>
                        <div className="min-w-0">
                          <Link
                            href={`/documents/${doc.id}`}
                            className="block truncate font-semibold text-slate-900 hover:text-primary"
                          >
                            {doc.original_filename}
                          </Link>
                          <div className="mt-0.5 flex items-center gap-2 text-[11px] text-slate-400">
                            <span>#{doc.id}</span>
                            {doc.ocr_used && (
                              <span className="inline-flex items-center gap-0.5 rounded bg-blue-50 px-1.5 py-0.2 text-[10px] font-semibold text-blue-700">
                                <ScanLine className="h-2.5 w-2.5" /> OCR
                              </span>
                            )}
                          </div>
                        </div>
                      </div>
                    </td>
                    <td className="px-5 py-3.5 text-xs font-medium uppercase text-slate-600">{doc.file_type}</td>
                    <td className="px-5 py-3.5 text-xs text-slate-600">{doc.page_count ?? "—"}</td>
                    <td className="px-5 py-3.5 text-xs text-slate-600">{formatBytes(doc.file_size)}</td>
                    <td className="px-5 py-3.5">
                      <StatusBadge status={doc.status} />
                    </td>
                    <td className="px-5 py-3.5 font-mono text-xs text-slate-600">{formatDuration(doc.processing_time_ms)}</td>
                    <td className="px-5 py-3.5 text-xs text-slate-500">{formatDateTime(doc.created_at)}</td>
                    <td className="px-5 py-3.5">
                      <div className="flex items-center justify-end gap-1">
                        <Link href={`/documents/${doc.id}`}>
                          <Button variant="outline" size="sm" className="h-8 text-xs">
                            <Eye className="h-3.5 w-3.5" /> Inspect
                          </Button>
                        </Link>
                        {canWrite && (
                          <Button
                            variant="ghost"
                            size="icon"
                            title="Reprocess"
                            disabled={busyId === doc.id}
                            onClick={() => handleReprocess(doc.id)}
                          >
                            <RefreshCw className={`h-4 w-4 text-slate-600 ${busyId === doc.id ? "animate-spin" : ""}`} />
                          </Button>
                        )}
                        {canDelete && (
                          <Button
                            variant="ghost"
                            size="icon"
                            title="Delete"
                            disabled={busyId === doc.id}
                            onClick={() => handleDelete(doc.id, doc.original_filename)}
                          >
                            <Trash2 className="h-4 w-4 text-red-500" />
                          </Button>
                        )}
                      </div>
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
          Page <strong>{page}</strong> of <strong>{pages}</strong> ({total} total)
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
