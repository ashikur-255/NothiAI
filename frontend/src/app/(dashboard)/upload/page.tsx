"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { CheckCircle2, FileUp, Trash2, UploadCloud, XCircle } from "lucide-react";
import { documentsApi } from "@/services/api";
import type { DocumentItem, DocumentUploadResponse } from "@/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { StatusBadge } from "@/components/ui/status-badge";
import { formatBytes, formatDateTime, formatDuration } from "@/utils/format";

const ACCEPTED = ".pdf,.jpg,.jpeg,.png,.tif,.tiff,.xlsx,.xls,.csv";

export default function UploadPage() {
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

  // Poll upload history while any recent document is still processing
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
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Upload Documents</h1>
        <p className="text-sm text-slate-500">
          Upload digital or scanned invoices, receipts, spreadsheets, and CSV ledgers for automated processing.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Document Dropzone</CardTitle>
            <CardDescription>
              Files are verified by content signature (MIME + magic bytes), deduplicated via SHA-256, and queued for async processing.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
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
              className={`flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed p-10 text-center transition-colors ${
                dragging ? "border-primary bg-primary/5" : "border-slate-300 bg-slate-50/50 hover:border-primary/60"
              }`}
            >
              <UploadCloud className="mb-3 h-10 w-10 text-primary" />
              <p className="text-sm font-medium text-slate-900">Drag & drop files here, or click to browse</p>
              <p className="mt-1 text-xs text-slate-500">
                Supports PDF, JPG, JPEG, PNG, TIFF, XLSX, XLS, CSV · Multiple files supported
              </p>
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
              <div className="space-y-2">
                <div className="flex items-center justify-between text-xs font-medium text-slate-700">
                  <span>Selected Files ({selected.length})</span>
                  <button className="text-slate-500 hover:text-red-600" onClick={() => setSelected([])}>
                    Clear all
                  </button>
                </div>
                <div className="max-h-48 divide-y divide-slate-100 overflow-y-auto rounded-lg border border-slate-200">
                  {selected.map((f, idx) => (
                    <div key={`${f.name}-${idx}`} className="flex items-center justify-between px-3 py-2 text-sm">
                      <div className="flex min-w-0 items-center gap-2">
                        <FileUp className="h-4 w-4 shrink-0 text-slate-400" />
                        <span className="truncate font-medium text-slate-800">{f.name}</span>
                        <span className="text-xs text-slate-400">{formatBytes(f.size)}</span>
                      </div>
                      <button
                        className="text-slate-400 hover:text-red-600"
                        onClick={() => setSelected((prev) => prev.filter((_, i) => i !== idx))}
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  ))}
                </div>
                <div className="flex items-center gap-3 pt-1">
                  <Button onClick={handleUpload} disabled={uploading}>
                    {uploading ? `Uploading (${progress}%)...` : `Upload & Process ${selected.length} File(s)`}
                  </Button>
                  {uploading && (
                    <div className="h-2 flex-1 overflow-hidden rounded-full bg-slate-200">
                      <div className="h-full bg-primary transition-all" style={{ width: `${progress}%` }} />
                    </div>
                  )}
                </div>
              </div>
            )}

            {error && (
              <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">{error}</div>
            )}

            {result && (
              <div className="space-y-2 rounded-lg border border-slate-200 bg-slate-50 p-4">
                <div className="flex flex-wrap items-center gap-4 text-xs font-semibold">
                  <span className="text-emerald-700">Queued: {result.uploaded}</span>
                  <span className="text-amber-700">Duplicates: {result.duplicates}</span>
                  <span className="text-red-700">Rejected: {result.rejected}</span>
                </div>
                <div className="divide-y divide-slate-200/70 text-xs">
                  {result.items.map((item, idx) => (
                    <div key={idx} className="flex items-center justify-between gap-2 py-2">
                      <div className="flex items-center gap-2">
                        {item.status === "queued" ? (
                          <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                        ) : (
                          <XCircle className="h-4 w-4 text-amber-600" />
                        )}
                        <span className="font-medium text-slate-900">{item.filename}</span>
                        {item.error && <span className="text-slate-500">— {item.error}</span>}
                      </div>
                      {item.document && (
                        <Link href={`/documents/${item.document.id}`} className="font-medium text-primary hover:underline">
                          View #{item.document.id}
                        </Link>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Supported Formats & Checks</CardTitle>
            <CardDescription>Security and ingestion guarantees</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-xs text-slate-600">
            <div className="rounded-lg bg-slate-50 p-3">
              <div className="font-semibold text-slate-900">PDF Documents</div>
              <p className="mt-1">Digital text extraction, table extraction, scanned PDF detection & automatic OCR, multi-page batching.</p>
            </div>
            <div className="rounded-lg bg-slate-50 p-3">
              <div className="font-semibold text-slate-900">Images (JPG, JPEG, PNG, TIFF)</div>
              <p className="mt-1">Noise reduction, contrast enhancement, deskew, rotation correction, multi-page TIFF OCR.</p>
            </div>
            <div className="rounded-lg bg-slate-50 p-3">
              <div className="font-semibold text-slate-900">Spreadsheets (XLSX, XLS, CSV)</div>
              <p className="mt-1">Multi-sheet parsing, automatic header & encoding detection, invoice ledger extraction for cross-verification.</p>
            </div>
            <div className="rounded-lg border border-blue-100 bg-blue-50/50 p-3 text-blue-900">
              <div className="font-semibold">Integrity & Deduplication</div>
              <p className="mt-1">File extensions are never trusted alone. Corrupted, password-locked, or spoofed files are rejected immediately.</p>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Upload history */}
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <div>
            <CardTitle>Recent Upload History</CardTitle>
            <CardDescription>Auto-refreshes while background jobs are active</CardDescription>
          </div>
          <Link href="/documents" className="text-xs font-medium text-primary hover:underline">
            View all documents
          </Link>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 text-xs uppercase text-slate-500">
              <tr>
                <th className="py-2.5 pr-4">File</th>
                <th className="py-2.5 pr-4">Type</th>
                <th className="py-2.5 pr-4">Size</th>
                <th className="py-2.5 pr-4">Status</th>
                <th className="py-2.5 pr-4">Processing Time</th>
                <th className="py-2.5 pr-4">Uploaded</th>
                <th className="py-2.5 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {history.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-8 text-center text-xs text-slate-500">
                    No uploads yet. Drop a file above to get started.
                  </td>
                </tr>
              ) : (
                history.map((d) => (
                  <tr key={d.id} className="hover:bg-slate-50/80">
                    <td className="py-2.5 pr-4 font-medium text-slate-900">{d.original_filename}</td>
                    <td className="py-2.5 pr-4 uppercase text-xs text-slate-600">{d.file_type}</td>
                    <td className="py-2.5 pr-4 text-xs text-slate-600">{formatBytes(d.file_size)}</td>
                    <td className="py-2.5 pr-4">
                      <StatusBadge status={d.status} />
                    </td>
                    <td className="py-2.5 pr-4 text-xs text-slate-600">{formatDuration(d.processing_time_ms)}</td>
                    <td className="py-2.5 pr-4 text-xs text-slate-500">{formatDateTime(d.created_at)}</td>
                    <td className="py-2.5 text-right">
                      <Link href={`/documents/${d.id}`} className="text-xs font-medium text-primary hover:underline">
                        Open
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
