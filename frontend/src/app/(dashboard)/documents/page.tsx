"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Eye, RefreshCw, Search, Trash2, UploadCloud } from "lucide-react";
import { useAuth } from "@/hooks/use-auth";
import { documentsApi } from "@/services/api";
import type { DocumentItem } from "@/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { StatusBadge } from "@/components/ui/status-badge";
import { formatBytes, formatDateTime, formatDuration } from "@/utils/format";

export default function DocumentsPage() {
  const { user } = useAuth();
  const canWrite = user?.role !== "viewer";
  const canDelete = user?.role === "admin" || user?.role === "finance_manager";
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
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">All Documents</h1>
          <p className="text-sm text-slate-500">{total} document(s) stored in the system.</p>
        </div>
        <Link href="/upload">
          <Button size="sm">
            <UploadCloud className="h-4 w-4" />
            Upload Documents
          </Button>
        </Link>
      </div>

      {/* Filters */}
      <Card>
        <CardContent className="flex flex-wrap items-center gap-3 p-4">
          <div className="relative min-w-[220px] flex-1">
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
          <Select
            value={fileType}
            onChange={(e) => {
              setFileType(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All types</option>
            <option value="pdf">PDF</option>
            <option value="image">Image</option>
            <option value="excel">Excel</option>
            <option value="csv">CSV</option>
          </Select>
          <Select
            value={status}
            onChange={(e) => {
              setStatus(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All statuses</option>
            <option value="completed">Completed</option>
            <option value="needs_review">Needs Review</option>
            <option value="processing">Processing</option>
            <option value="queued">Queued</option>
            <option value="failed">Failed</option>
          </Select>
          <Button variant="outline" size="sm" onClick={load}>
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </Button>
        </CardContent>
      </Card>

      {error && <div className="rounded-md border border-red-200 bg-red-50 px-4 py-2.5 text-xs text-red-700">{error}</div>}

      <Card>
        <CardContent className="overflow-x-auto p-0">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50/70 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">File Name</th>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">Pages</th>
                <th className="px-4 py-3">File Size</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Processing Time</th>
                <th className="px-4 py-3">Upload Date</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading && items.length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-12 text-center text-sm text-slate-500">
                    Loading documents...
                  </td>
                </tr>
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-12 text-center text-sm text-slate-500">
                    No matching documents found.
                  </td>
                </tr>
              ) : (
                items.map((doc) => (
                  <tr key={doc.id} className="hover:bg-slate-50/80">
                    <td className="px-4 py-3">
                      <Link href={`/documents/${doc.id}`} className="font-medium text-slate-900 hover:text-primary">
                        {doc.original_filename}
                      </Link>
                      {doc.ocr_used && (
                        <span className="ml-2 rounded bg-blue-50 px-1.5 py-0.5 text-[10px] font-medium text-blue-700">
                          OCR
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-xs uppercase text-slate-600">{doc.file_type}</td>
                    <td className="px-4 py-3 text-xs text-slate-600">{doc.page_count ?? "—"}</td>
                    <td className="px-4 py-3 text-xs text-slate-600">{formatBytes(doc.file_size)}</td>
                    <td className="px-4 py-3">
                      <StatusBadge status={doc.status} />
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600">{formatDuration(doc.processing_time_ms)}</td>
                    <td className="px-4 py-3 text-xs text-slate-500">{formatDateTime(doc.created_at)}</td>
                    <td className="px-4 py-3">
                      <div className="flex items-center justify-end gap-1">
                        <Link href={`/documents/${doc.id}`}>
                          <Button variant="ghost" size="icon" title="Inspect">
                            <Eye className="h-4 w-4 text-slate-600" />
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

      {/* Pagination */}
      <div className="flex items-center justify-between text-xs text-slate-500">
        <span>
          Page {page} of {pages} ({total} total)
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
