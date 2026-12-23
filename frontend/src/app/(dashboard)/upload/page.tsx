"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  ArrowUpRight,
  CheckCircle2,
  FileSpreadsheet,
  FileText,
  FileUp,
  Image as ImageIcon,
  Lock,
  ShieldCheck,
  Sparkles,
  Trash2,
  UploadCloud,
  XCircle,
} from "lucide-react";
import { useAuth } from "@/hooks/use-auth";
import { getPermissions, ROLE_LABELS } from "@/lib/permissions";
import { documentsApi } from "@/services/api";
import type { DocumentItem, DocumentUploadResponse } from "@/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { PageHero } from "@/components/ui/page-hero";
import { StatusBadge } from "@/components/ui/status-badge";
import { formatBytes, formatDateTime, formatDuration } from "@/utils/format";

const ACCEPTED = ".pdf,.jpg,.jpeg,.png,.tif,.tiff,.xlsx,.xls,.csv";

const FORMAT_BADGE: Record<string, string> = {
  pdf: "bg-blue-50 text-blue-700 border-blue-200",
  image: "bg-orange-50 text-orange-700 border-orange-200",
  excel: "bg-emerald-50 text-emerald-700 border-emerald-200",
  csv: "bg-violet-50 text-violet-700 border-violet-200",
};

export default function UploadPage() {
  const { user } = useAuth();
  const perms = getPermissions(user?.role);
  const inputRef = useRef<HTMLInputElement>(null);
  const [selected, setSelected] = useState<File[]>([]);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [result, setResult] = useState<DocumentUploadResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [history, setHistory] = useState<DocumentItem[]>([]);

  const loadHistory = useCallback(async () => {
    try {
      const res = await documentsApi.list({ page: 1, page_size: 10 });
      setHistory(res.items);
    } catch {
      // ignore transient poll errors
    }
  }, []);

  useEffect(() => {
    loadHistory();
  }, [loadHistory]);

  useEffect(() => {
    const active = history.some((d) => ["uploaded", "queued", "processing", "validating"].includes(d.status));
    if (!active) return;
    const id = setInterval(loadHistory, 2500);
    return () => clearInterval(id);
  }, [history, loadHistory]);

  function addFiles(list: FileList | null) {
    if (!list) return;
    const next = Array.from(list);
    setSelected((prev) => {
      const existingKeys = new Set(prev.map((f) => `${f.name}:${f.size}`));
      return [...prev, ...next.filter((f) => !existingKeys.has(`${f.name}:${f.size}`))];
    });
    setResult(null);
    setError(null);
  }

  async function handleUpload() {
    if (!selected.length) return;
    setUploading(true);
    setProgress(0);
    setError(null);
    setResult(null);
    try {
      const res = await documentsApi.upload(selected, setProgress);
      setResult(res);
      setSelected([]);
      await loadHistory();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  }

  return (
    <div className="space-y-6 pb-6">
      <PageHero
        badge={
          <span className="inline-flex items-center gap-1.5 rounded-full border border-white/15 bg-white/10 px-3 py-0.5 text-xs font-medium text-blue-100">
            <Sparkles className="h-3.5 w-3.5 text-emerald-300" />
            SHA-256 Deduplication · Magic-Byte Security · Async OCR Queue
          </span>
        }
        title="Upload Documents"
        description="Ingest digital PDFs, Mushak-6.3 VAT invoices, scanned receipts, Excel ledgers, and CSV exports for automated AI extraction and validation."
        actions={
          <Link href="/documents">
            <Button
              size="sm"
              variant="outline"
              className="border-white/25 bg-white/10 text-white hover:bg-white/20 hover:text-white"
            >
              View All Documents <ArrowUpRight className="h-3.5 w-3.5" />
            </Button>
          </Link>
        }
      />

      {!perms.uploadDocuments ? (
        <Card className="overflow-hidden border-amber-200/80 bg-amber-50/40">
          <div className="h-1 w-full bg-gradient-to-r from-amber-500 to-orange-500" />
          <CardContent className="flex flex-col items-center gap-3 py-12 text-center">
            <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-amber-100 text-amber-700">
              <Lock className="h-6 w-6" />
            </div>
            <h3 className="text-base font-bold text-slate-900">Upload Restricted ({ROLE_LABELS[user?.role || "viewer"]})</h3>
            <p className="max-w-md text-xs leading-relaxed text-slate-600">
              Your account currently has <strong>Viewer (read-only)</strong> permissions. Uploading documents requires{" "}
              <strong>Document Reviewer</strong>, <strong>Finance Manager</strong>, or <strong>Admin</strong> access. Ask an
              Admin to upgrade your role in Settings.
            </p>
            <div className="mt-1 flex gap-2">
              <Link href="/documents">
                <Button size="sm" variant="outline">
                  Browse Documents
                </Button>
              </Link>
              <Link href="/settings">
                <Button size="sm">View Role Permissions</Button>
              </Link>
            </div>
          </CardContent>
        </Card>
      ) : (
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card className="overflow-hidden lg:col-span-2">
          <div className="h-1 w-full bg-gradient-to-r from-blue-600 via-indigo-500 to-emerald-500" />
          <CardHeader>
            <CardTitle className="text-base">Multi-File Ingestion Dropzone</CardTitle>
            <CardDescription>
              Files are verified by content signature (never by extension alone) and processed asynchronously in batches.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-5">
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragging(false);
                addFiles(e.dataTransfer.files);
              }}
              onClick={() => inputRef.current?.click()}
              className={`group flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed p-10 text-center transition-all ${
                dragging
                  ? "scale-[1.01] border-blue-500 bg-blue-50/70 shadow-inner"
                  : "border-slate-300 bg-gradient-to-b from-slate-50/80 to-white hover:border-blue-400 hover:bg-blue-50/30"
              }`}
            >
              <div className="mb-3 flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-blue-600 to-indigo-600 text-white shadow-md transition-transform group-hover:scale-105">
                <UploadCloud className="h-7 w-7" />
              </div>
              <p className="text-sm font-semibold text-slate-900">Drag &amp; drop business documents here, or click to browse</p>
              <p className="mt-1 text-xs text-slate-500">Batch upload up to 50 files · Max 200 MB per file</p>
              <div className="mt-4 flex flex-wrap justify-center gap-1.5">
                {["PDF", "JPG", "PNG", "TIFF", "XLSX", "XLS", "CSV"].map((ext) => (
                  <span
                    key={ext}
                    className="rounded-md border border-slate-200 bg-white px-2 py-0.5 text-[10px] font-semibold text-slate-600 shadow-2xs"
                  >
                    {ext}
                  </span>
                ))}
              </div>
              <input
                ref={inputRef}
                type="file"
                multiple
                accept={ACCEPTED}
                className="hidden"
                onChange={(e) => {
                  addFiles(e.target.files);
                  e.target.value = "";
                }}
              />
            </div>

            {selected.length > 0 && (
              <div className="space-y-3 rounded-xl border border-slate-200 bg-slate-50/60 p-4">
                <div className="flex items-center justify-between text-xs font-semibold text-slate-700">
                  <span>Ready to Upload ({selected.length} file{selected.length > 1 ? "s" : ""})</span>
                  <button className="text-slate-500 hover:text-red-600" onClick={() => setSelected([])}>
                    Clear queue
                  </button>
                </div>
                <div className="max-h-52 divide-y divide-slate-200/70 overflow-y-auto rounded-lg border border-slate-200 bg-white">
                  {selected.map((f, idx) => (
                    <div key={`${f.name}-${idx}`} className="flex items-center justify-between px-3.5 py-2.5 text-sm">
                      <div className="flex min-w-0 items-center gap-2.5">
                        <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-blue-50 text-blue-600">
                          <FileUp className="h-3.5 w-3.5" />
                        </div>
                        <span className="truncate font-medium text-slate-800">{f.name}</span>
                        <span className="shrink-0 text-xs text-slate-400">{formatBytes(f.size)}</span>
                      </div>
                      <button
                        className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600"
                        onClick={() => setSelected((prev) => prev.filter((_, i) => i !== idx))}
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  ))}
                </div>
                <div className="flex flex-wrap items-center gap-3 pt-1">
                  <Button
                    onClick={handleUpload}
                    disabled={uploading}
                    className="bg-gradient-to-r from-blue-600 to-indigo-600 shadow-sm hover:from-blue-500 hover:to-indigo-500"
                  >
                    <UploadCloud className="h-4 w-4" />
                    {uploading ? `Uploading (${progress}%)...` : `Upload & Process ${selected.length} File(s)`}
                  </Button>
                  {uploading && (
                    <div className="h-2.5 flex-1 overflow-hidden rounded-full bg-slate-200">
                      <div
                        className="h-full rounded-full bg-gradient-to-r from-blue-600 to-emerald-500 transition-all"
                        style={{ width: `${progress}%` }}
                      />
                    </div>
                  )}
                </div>
              </div>
            )}

            {error && (
              <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs font-medium text-red-700">
                {error}
              </div>
            )}

            {result && (
              <div className="space-y-3 rounded-xl border border-slate-200 bg-slate-50/80 p-4">
                <div className="grid grid-cols-3 gap-2 text-center text-xs">
                  <div className="rounded-lg border border-emerald-200 bg-emerald-50 py-2 font-semibold text-emerald-700">
                    Queued: {result.uploaded}
                  </div>
                  <div className="rounded-lg border border-amber-200 bg-amber-50 py-2 font-semibold text-amber-800">
                    Duplicates: {result.duplicates}
                  </div>
                  <div className="rounded-lg border border-red-200 bg-red-50 py-2 font-semibold text-red-700">
                    Rejected: {result.rejected}
                  </div>
                </div>
                <div className="divide-y divide-slate-200/70 rounded-lg border border-slate-200 bg-white px-3 text-xs">
                  {result.items.map((item, idx) => (
                    <div key={idx} className="flex items-center justify-between gap-2 py-2.5">
                      <div className="flex min-w-0 items-center gap-2">
                        {item.status === "queued" ? (
                          <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
                        ) : (
                          <XCircle className="h-4 w-4 shrink-0 text-amber-600" />
                        )}
                        <span className="truncate font-semibold text-slate-900">{item.filename}</span>
                        {item.error && <span className="truncate text-slate-500">— {item.error}</span>}
                      </div>
                      {item.document && (
                        <Link
                          href={`/documents/${item.document.id}`}
                          className="shrink-0 font-semibold text-primary hover:underline"
                        >
                          Inspect #{item.document.id} →
                        </Link>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Supported Formats Sidebar */}
        <div className="space-y-4">
          {[
            {
              icon: FileText,
              accent: "from-blue-600 to-indigo-500",
              iconBg: "bg-blue-50 text-blue-600",
              title: "Digital & Scanned PDFs",
              desc: "Native text & table extraction, automatic OCR for scanned pages, and bounded-memory streaming up to 1,000+ pages.",
            },
            {
              icon: ImageIcon,
              accent: "from-orange-500 to-amber-500",
              iconBg: "bg-orange-50 text-orange-600",
              title: "Receipt & Invoice Images",
              desc: "JPG, JPEG, PNG & multi-page TIFF with denoising, contrast boosting, deskew, and automatic 90°/180°/270° rotation correction.",
            },
            {
              icon: FileSpreadsheet,
              accent: "from-emerald-500 to-teal-500",
              iconBg: "bg-emerald-50 text-emerald-600",
              title: "Excel & CSV Ledgers",
              desc: "Multi-sheet XLSX/XLS & UTF-8/delimiter-sniffed CSV parsing for direct PDF-to-Excel cross-document verification.",
            },
            {
              icon: ShieldCheck,
              accent: "from-violet-600 to-purple-500",
              iconBg: "bg-violet-50 text-violet-600",
              title: "Zero-Trust File Security",
              desc: "Magic-byte MIME validation, corrupted & encrypted PDF detection, SHA-256 deduplication, and randomized storage keys.",
            },
          ].map((c) => {
            const Icon = c.icon;
            return (
              <Card key={c.title} className="overflow-hidden">
                <div className={`h-1 w-full bg-gradient-to-r ${c.accent}`} />
                <CardContent className="flex items-start gap-3 p-4">
                  <div className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl ${c.iconBg}`}>
                    <Icon className="h-4 w-4" />
                  </div>
                  <div>
                    <div className="text-xs font-bold text-slate-900">{c.title}</div>
                    <p className="mt-1 text-xs leading-relaxed text-slate-500">{c.desc}</p>
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      </div>
      )}

      {/* Upload History */}
      <Card className="overflow-hidden">
        <CardHeader className="flex flex-row items-center justify-between">
          <div>
            <CardTitle className="text-base">Recent Upload History</CardTitle>
            <CardDescription>Live-polls automatically while background OCR &amp; extraction jobs run</CardDescription>
          </div>
          <Link href="/documents" className="text-xs font-medium text-primary hover:underline">
            All documents →
          </Link>
        </CardHeader>
        <CardContent className="overflow-x-auto p-0">
          <table className="w-full text-left text-sm">
            <thead className="border-y border-slate-200 bg-slate-50/80 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-5 py-3">File</th>
                <th className="px-5 py-3">Format</th>
                <th className="px-5 py-3">Size</th>
                <th className="px-5 py-3">Status</th>
                <th className="px-5 py-3">Processing Time</th>
                <th className="px-5 py-3">Uploaded</th>
                <th className="px-5 py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {history.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-10 text-center text-xs text-slate-400">
                    No uploads yet. Drop a file above to get started.
                  </td>
                </tr>
              ) : (
                history.map((d) => (
                  <tr key={d.id} className="transition-colors hover:bg-slate-50/80">
                    <td className="px-5 py-3 font-medium text-slate-900">{d.original_filename}</td>
                    <td className="px-5 py-3">
                      <span
                        className={`inline-flex rounded-md border px-2 py-0.5 text-[10px] font-bold uppercase ${
                          FORMAT_BADGE[d.file_type] || "border-slate-200 bg-slate-50 text-slate-600"
                        }`}
                      >
                        {d.file_type}
                      </span>
                    </td>
                    <td className="px-5 py-3 text-xs text-slate-600">{formatBytes(d.file_size)}</td>
                    <td className="px-5 py-3">
                      <StatusBadge status={d.status} />
                    </td>
                    <td className="px-5 py-3 text-xs text-slate-600">{formatDuration(d.processing_time_ms)}</td>
                    <td className="px-5 py-3 text-xs text-slate-500">{formatDateTime(d.created_at)}</td>
                    <td className="px-5 py-3 text-right">
                      <Link
                        href={`/documents/${d.id}`}
                        className="inline-flex items-center gap-1 text-xs font-semibold text-primary hover:underline"
                      >
                        Open <ArrowUpRight className="h-3 w-3" />
                      </Link>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </div>
  );
}
