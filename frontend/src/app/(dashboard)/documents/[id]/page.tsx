"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowUpRight,
  Check,
  ChevronLeft,
  ChevronRight,
  Clock,
  Copy,
  Download,
  Edit3,
  Eye,
  FileDown,
  FileText,
  GitCompare,
  History,
  Lock,
  Maximize2,
  Minimize2,
  RefreshCw,
  RotateCw,
  ScanLine,
  Trash2,
  X,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { useAuth } from "@/hooks/use-auth";
import { apiFetchBlobUrl } from "@/lib/api";
import { getPermissions } from "@/lib/permissions";
import { documentsApi } from "@/services/api";
import type { DocumentItem, DocumentPage, DocumentStatus, InvoiceDetail, ProcessingJob } from "@/types";
import { InvoiceEditor } from "@/components/invoices/invoice-editor";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { PageHero } from "@/components/ui/page-hero";
import { StatusBadge } from "@/components/ui/status-badge";
import { formatBytes, formatDateTime, formatDuration, formatMoney } from "@/utils/format";

const MATCH_KIND_META: Record<string, { label: string; style: string }> = {
  duplicate_source_document: {
    label: "Duplicate Source Document",
    style: "border-amber-200 bg-amber-50 text-amber-800",
  },
  same_document: {
    label: "Repeated Record (Same Doc)",
    style: "border-orange-200 bg-orange-50 text-orange-800",
  },
  cross_verification_pair: {
    label: "Cross-Verification Pair",
    style: "border-blue-200 bg-blue-50 text-blue-700",
  },
};

export default function DocumentDetailPage() {
  const { user } = useAuth();
  const perms = getPermissions(user?.role);
  const router = useRouter();
  const params = useParams();
  const docId = Number(params.id);

  const [doc, setDoc] = useState<DocumentItem | null>(null);
  const [status, setStatus] = useState<DocumentStatus | null>(null);
  const [invoices, setInvoices] = useState<InvoiceDetail[]>([]);
  const [jobs, setJobs] = useState<ProcessingJob[]>([]);
  const [pages, setPages] = useState<DocumentPage[]>([]);
  const [activePage, setActivePage] = useState(1);
  const [zoom, setZoom] = useState(1.0);
  const [fitWidth, setFitWidth] = useState(true);
  const [rotation, setRotation] = useState(0);
  const [fullscreen, setFullscreen] = useState(false);
  const [copiedText, setCopiedText] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [reprocessing, setReprocessing] = useState(false);
  const [exportingKey, setExportingKey] = useState<string | null>(null);
  const [editingInvoiceId, setEditingInvoiceId] = useState<number | null>(null);
  const [showOriginalMap, setShowOriginalMap] = useState<Record<number, boolean>>({});
  const [viewMode, setViewMode] = useState<"preview" | "text">("preview");
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [loading, setLoading] = useState(true);
  const [saveNotice, setSaveNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [res, pg] = await Promise.all([documentsApi.results(docId), documentsApi.pages(docId, 1, 100)]);
      setDoc(res.document);
      setStatus(res.status);
      setInvoices(res.invoices);
      setJobs(res.jobs);
      setPages(pg.items);
      if (res.document.file_type === "excel" || res.document.file_type === "csv") {
        setViewMode("text");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load document");
    } finally {
      setLoading(false);
    }
  }, [docId]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (!doc || viewMode !== "preview" || !["pdf", "image"].includes(doc.file_type)) {
      return;
    }
    let revoked = false;
    let url: string | null = null;
    setPreviewLoading(true);
    apiFetchBlobUrl(`/documents/${doc.id}/pages/${activePage}/image?zoom=2.0`)
      .then((u) => {
        if (revoked) {
          URL.revokeObjectURL(u);
          return;
        }
        url = u;
        setPreviewUrl(u);
      })
      .catch(() => setPreviewUrl(null))
      .finally(() => {
        if (!revoked) setPreviewLoading(false);
      });
    return () => {
      revoked = true;
      if (url) URL.revokeObjectURL(url);
    };
  }, [doc, activePage, viewMode]);

  useEffect(() => {
    if (!fullscreen) return;
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") setFullscreen(false);
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [fullscreen]);

  const isActiveProcessing =
    reprocessing ||
    ["uploaded", "queued", "processing", "validating"].includes(doc?.status || "") ||
    ["queued", "processing", "validating"].includes(status?.job_status || "");

  // Poll automatically whenever the document or reprocess job is actively running so stale invoice IDs are replaced immediately
  useEffect(() => {
    if (!isActiveProcessing || !docId) return;
    let cancelled = false;
    const poll = async () => {
      try {
        const st = await documentsApi.status(docId);
        if (cancelled) return;
        setStatus(st);
        if (!["uploaded", "queued", "processing", "validating"].includes(st.status) &&
            !["queued", "processing", "validating"].includes(st.job_status || "")) {
          setReprocessing(false);
          setEditingInvoiceId(null);
          await load();
          setSaveNotice("Document processing finished — displaying the latest extracted invoice data.");
        }
      } catch {
        // ignore transient poll error
      }
    };
    const timer = setInterval(poll, 1200);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [isActiveProcessing, docId, load]);

  async function handleReprocess() {
    setSaveNotice(null);
    setError(null);
    setEditingInvoiceId(null);
    setReprocessing(true);
    try {
      await documentsApi.reprocess(docId);
      const st = await documentsApi.status(docId);
      setStatus(st);
      if (!["uploaded", "queued", "processing", "validating"].includes(st.status) &&
          !["queued", "processing", "validating"].includes(st.job_status || "")) {
        setReprocessing(false);
        await load();
        setSaveNotice("Document reprocessed from the original immutable source file.");
      }
    } catch (err) {
      setReprocessing(false);
      setError(err instanceof Error ? err.message : "Reprocess failed");
    }
  }

  async function handleDelete() {
    if (!doc) return;
    if (!confirm(`Permanently delete "${doc.original_filename}" and all extracted invoices?`)) return;
    try {
      await documentsApi.delete(doc.id);
      router.replace("/documents");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed");
    }
  }

  async function handleDownload() {
    if (!doc) return;
    setDownloading(true);
    try {
      const url = await apiFetchBlobUrl(`/documents/${doc.id}/file`);
      const a = document.createElement("a");
      a.href = url;
      a.download = doc.original_filename;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Download failed");
    } finally {
      setDownloading(false);
    }
  }

  async function handleExportCorrected(inv: InvoiceDetail, format: "json" | "csv" | "pdf") {
    const key = `${inv.id}:${format}`;
    setExportingKey(key);
    try {
      const url = await apiFetchBlobUrl(`/invoices/${inv.id}/export?format=${format}`);
      const a = document.createElement("a");
      a.href = url;
      const suffix = format === "pdf" ? "updated.pdf" : `corrected.${format}`;
      a.download = `${(inv.invoice_number || `invoice_${inv.id}`).replace(/[^a-zA-Z0-9._-]/g, "_")}_${suffix}`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Export failed");
    } finally {
      setExportingKey(null);
    }
  }

  function handleCopyText() {
    const txt = currentPageObj?.text || "";
    if (!txt) return;
    navigator.clipboard?.writeText(txt);
    setCopiedText(true);
    setTimeout(() => setCopiedText(false), 1800);
  }

  async function handleInvoiceSaved(updated: InvoiceDetail) {
    setInvoices((prev) => prev.map((inv) => (inv.id === updated.id ? updated : inv)));
    setEditingInvoiceId(null);
    setSaveNotice(`Saved corrections for Invoice ${updated.invoice_number || `#${updated.id}`} and re-ran validation.`);
    // Refresh document status & results from PostgreSQL to guarantee full consistency
    try {
      const res = await documentsApi.results(docId);
      setDoc(res.document);
      setStatus(res.status);
      setInvoices(res.invoices);
      setJobs(res.jobs);
    } catch {
      // keep already-updated invoice state
    }
  }

  if (loading && !doc) {
    return (
      <div className="space-y-5">
        <div className="h-28 animate-pulse rounded-2xl bg-slate-200/70" />
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
          <div className="h-[620px] animate-pulse rounded-xl bg-slate-200/70" />
          <div className="h-[620px] animate-pulse rounded-xl bg-slate-200/70" />
        </div>
      </div>
    );
  }

  if (error && !doc) {
    return (
      <div className="space-y-4">
        <Link href="/documents" className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline">
          <ArrowLeft className="h-3.5 w-3.5" /> Back to documents
        </Link>
        <Card>
          <CardContent className="py-10 text-center text-sm text-red-600">{error || "Document not found"}</CardContent>
        </Card>
      </div>
    );
  }

  if (!doc) return null;

  const pageTotal = doc.page_count || pages.length || 1;
  const currentPageObj = pages.find((p) => p.page_number === activePage);
  const canVisualPreview = doc.file_type === "pdf" || doc.file_type === "image";

  const renderViewerToolbar = (inModal = false) => (
    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-700/80 bg-slate-900 px-4 py-2.5 text-white">
      <div className="flex flex-wrap items-center gap-2">
        <span className="inline-flex items-center gap-1 rounded-md border border-emerald-400/30 bg-emerald-500/15 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-emerald-200">
          <Lock className="h-2.5 w-2.5" /> Original Source
        </span>
        <div className="inline-flex rounded-lg border border-white/10 bg-white/10 p-0.5 text-xs">
          {canVisualPreview && (
            <button
              onClick={() => setViewMode("preview")}
              className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 font-medium transition-all ${
                viewMode === "preview" ? "bg-white text-slate-900 shadow-xs" : "text-slate-300 hover:text-white"
              }`}
            >
              <Eye className="h-3.5 w-3.5" /> Visual
            </button>
          )}
          <button
            onClick={() => setViewMode("text")}
            className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 font-medium transition-all ${
              viewMode === "text" ? "bg-white text-slate-900 shadow-xs" : "text-slate-300 hover:text-white"
            }`}
          >
            <FileText className="h-3.5 w-3.5" /> Original OCR Text
          </button>
        </div>
        {inModal && <span className="hidden text-xs font-medium text-slate-300 sm:inline">{doc.original_filename}</span>}
      </div>

      <div className="flex flex-wrap items-center gap-1.5">
        {canVisualPreview && viewMode === "preview" && (
          <>
            <div className="flex items-center gap-0.5 rounded-lg border border-white/10 bg-white/5 p-0.5">
              <button
                title="Zoom out"
                className="rounded-md p-1.5 text-slate-200 hover:bg-white/15"
                onClick={() => {
                  setFitWidth(false);
                  setZoom((z) => Math.max(0.5, Number((z - 0.15).toFixed(2))));
                }}
              >
                <ZoomOut className="h-3.5 w-3.5" />
              </button>
              <button
                title="Fit to viewer width"
                onClick={() => {
                  setFitWidth(true);
                  setZoom(1.0);
                }}
                className={`rounded-md px-2 py-1 text-[11px] font-semibold transition-colors ${
                  fitWidth ? "bg-blue-600 text-white" : "text-slate-200 hover:bg-white/15"
                }`}
              >
                {fitWidth ? "Fit" : `${Math.round(zoom * 100)}%`}
              </button>
              <button
                title="Zoom in"
                className="rounded-md p-1.5 text-slate-200 hover:bg-white/15"
                onClick={() => {
                  setFitWidth(false);
                  setZoom((z) => Math.min(2.2, Number((z + 0.15).toFixed(2))));
                }}
              >
                <ZoomIn className="h-3.5 w-3.5" />
              </button>
            </div>

            <button
              title="Rotate 90°"
              className="rounded-lg border border-white/10 bg-white/5 p-1.5 text-slate-200 hover:bg-white/15"
              onClick={() => setRotation((r) => (r + 90) % 360)}
            >
              <RotateCw className="h-3.5 w-3.5" />
            </button>
          </>
        )}

        <div className="flex items-center gap-0.5 rounded-lg border border-white/10 bg-white/5 p-0.5">
          <button
            disabled={activePage <= 1}
            className="rounded-md p-1.5 text-slate-200 hover:bg-white/15 disabled:opacity-35"
            onClick={() => setActivePage((p) => p - 1)}
          >
            <ChevronLeft className="h-3.5 w-3.5" />
          </button>
          <span className="px-2 text-[11px] font-semibold text-slate-200">
            {activePage} / {pageTotal}
          </span>
          <button
            disabled={activePage >= pageTotal}
            className="rounded-md p-1.5 text-slate-200 hover:bg-white/15 disabled:opacity-35"
            onClick={() => setActivePage((p) => p + 1)}
          >
            <ChevronRight className="h-3.5 w-3.5" />
          </button>
        </div>

        <button
          title="Download immutable original file"
          disabled={downloading}
          onClick={handleDownload}
          className="rounded-lg border border-white/10 bg-white/5 p-1.5 text-slate-200 hover:bg-white/15 disabled:opacity-50"
        >
          <Download className="h-3.5 w-3.5" />
        </button>

        {canVisualPreview && viewMode === "preview" && (
          <button
            title={inModal ? "Exit fullscreen" : "Fullscreen viewer"}
            onClick={() => setFullscreen(!inModal)}
            className="rounded-lg border border-white/10 bg-white/5 p-1.5 text-slate-200 hover:bg-white/15"
          >
            {inModal ? <Minimize2 className="h-3.5 w-3.5" /> : <Maximize2 className="h-3.5 w-3.5" />}
          </button>
        )}

        {inModal && (
          <button
            title="Close"
            onClick={() => setFullscreen(false)}
            className="rounded-lg bg-white/10 p-1.5 text-white hover:bg-red-500/80"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        )}
      </div>
    </div>
  );

  const renderVisualCanvas = (heightClass: string) => (
    <div
      className={`flex-1 overflow-auto p-6 ${heightClass}`}
      style={{
        backgroundColor: "#0f172a",
        backgroundImage: "radial-gradient(rgba(148, 163, 184, 0.16) 1px, transparent 1px)",
        backgroundSize: "18px 18px",
      }}
    >
      {previewLoading ? (
        <div className="flex h-full min-h-[460px] flex-col items-center justify-center gap-3 text-xs text-slate-300">
          <div className="h-6 w-6 animate-spin rounded-full border-2 border-blue-400 border-t-transparent" />
          Rendering high-DPI page {activePage}...
        </div>
      ) : previewUrl ? (
        <div className="flex min-h-full items-start justify-center">
          <div
            className="overflow-hidden rounded-lg bg-white shadow-[0_24px_60px_-15px_rgba(0,0,0,0.65)] ring-1 ring-white/15 transition-all duration-200"
            style={{
              width: fitWidth ? "100%" : `${Math.round(zoom * 100)}%`,
              maxWidth: fitWidth ? "760px" : "none",
            }}
          >
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={previewUrl}
              alt={`Page ${activePage}`}
              className="block h-auto w-full select-none transition-transform duration-200"
              style={{ transform: rotation ? `rotate(${rotation}deg)` : undefined }}
            />
          </div>
        </div>
      ) : (
        <div className="flex h-full min-h-[420px] items-center justify-center text-xs text-slate-400">
          Visual preview unavailable for this file.
        </div>
      )}
    </div>
  );

  return (
    <div className="space-y-6 pb-6">
      <PageHero
        badge={
          <>
            <Link
              href="/documents"
              className="inline-flex items-center gap-1 rounded-full border border-white/15 bg-white/10 px-3 py-0.5 text-xs font-medium text-slate-200 hover:bg-white/20"
            >
              <ArrowLeft className="h-3 w-3" /> All Documents
            </Link>
            <StatusBadge status={doc.status} />
            {doc.ocr_used && (
              <span className="inline-flex items-center gap-1 rounded-full border border-blue-400/30 bg-blue-500/20 px-2.5 py-0.5 text-xs font-medium text-blue-100">
                <ScanLine className="h-3 w-3" /> OCR Applied
              </span>
            )}
          </>
        }
        title={doc.original_filename}
        description={`${doc.file_type.toUpperCase()} · ${formatBytes(doc.file_size)} · ${pageTotal} page(s) · Processed in ${formatDuration(doc.processing_time_ms)}`}
        actions={
          <>
            <Button
              variant="outline"
              size="sm"
              disabled={downloading}
              onClick={handleDownload}
              className="border-white/25 bg-white/10 text-white hover:bg-white/20 hover:text-white"
            >
              <Download className="h-3.5 w-3.5" /> Download Original
            </Button>
            {perms.reprocessDocuments && (
              <Button
                variant="outline"
                size="sm"
                disabled={isActiveProcessing}
                onClick={handleReprocess}
                className="border-white/25 bg-white/10 text-white hover:bg-white/20 hover:text-white"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${isActiveProcessing ? "animate-spin" : ""}`} />{" "}
                {isActiveProcessing ? "Reprocessing..." : "Reprocess"}
              </Button>
            )}
            {perms.deleteDocuments && (
              <Button
                variant="outline"
                size="sm"
                onClick={handleDelete}
                className="border-red-400/40 bg-red-500/20 text-red-100 hover:bg-red-500/35 hover:text-white"
              >
                <Trash2 className="h-3.5 w-3.5" /> Delete
              </Button>
            )}
          </>
        }
      />

      {isActiveProcessing && (
        <div className="flex items-center gap-3 rounded-xl border border-blue-200 bg-blue-50 px-4 py-3 text-xs font-medium text-blue-800">
          <div className="h-4 w-4 animate-spin rounded-full border-2 border-blue-600 border-t-transparent" />
          <span>
            Reprocessing document from the original immutable source ({status?.progress ?? 10}% ·{" "}
            {status?.current_step || "Running OCR & extraction"})… Editing is paused until the latest invoice records are ready.
          </span>
        </div>
      )}
      {saveNotice && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-medium text-emerald-800">
          {saveNotice}
        </div>
      )}
      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs font-medium text-red-700">{error}</div>
      )}
      {doc.error_message && (
        <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-xs text-red-700">
          <strong>Processing Error ({doc.error_code}):</strong> {doc.error_message}
        </div>
      )}

      {/* Split-screen workspace: Left = Immutable Original Source, Right = Corrected Structured Data */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        {/* LEFT PANEL */}
        <Card className="flex flex-col overflow-hidden border-slate-300/80 shadow-md xl:col-span-6">
          {renderViewerToolbar(false)}

          {viewMode === "preview" && canVisualPreview ? (
            renderVisualCanvas("min-h-[600px] max-h-[820px]")
          ) : (
            <div className="flex-1 overflow-auto bg-slate-50 p-5" style={{ minHeight: 600, maxHeight: 820 }}>
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs text-slate-600 shadow-2xs">
                <div className="flex flex-wrap items-center gap-3">
                  <span>
                    Method: <strong className="uppercase text-slate-900">{currentPageObj?.extraction_method || "—"}</strong>
                  </span>
                  {currentPageObj?.label && (
                    <span>
                      Sheet: <strong className="text-slate-900">{currentPageObj.label}</strong>
                    </span>
                  )}
                  {currentPageObj?.ocr_confidence != null && (
                    <span>
                      OCR Confidence:{" "}
                      <strong className="text-emerald-700">{(currentPageObj.ocr_confidence * 100).toFixed(1)}%</strong>
                    </span>
                  )}
                  <span>
                    Chars: <strong className="text-slate-900">{currentPageObj?.text_length ?? 0}</strong>
                  </span>
                </div>
                <Button size="sm" variant="outline" className="h-7 text-xs" onClick={handleCopyText}>
                  {copiedText ? <Check className="h-3 w-3 text-emerald-600" /> : <Copy className="h-3 w-3" />}
                  {copiedText ? "Copied" : "Copy OCR Text"}
                </Button>
              </div>
              <pre className="whitespace-pre-wrap rounded-xl border border-slate-200 bg-white p-5 font-mono text-xs leading-relaxed text-slate-800 shadow-2xs">
                {currentPageObj?.text || "(No text extracted on this page)"}
              </pre>
            </div>
          )}

          {/* Bottom Telemetry Status Bar */}
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 bg-slate-50 px-4 py-2 text-[11px] text-slate-500">
            <div className="flex flex-wrap items-center gap-3">
              <span>
                Page <strong className="text-slate-800">{activePage}</strong> of <strong className="text-slate-800">{pageTotal}</strong>
              </span>
              {currentPageObj && (
                <>
                  <span>·</span>
                  <span className="uppercase">
                    Engine: <strong className="text-slate-700">{currentPageObj.extraction_method}</strong>
                  </span>
                  {currentPageObj.ocr_confidence != null && (
                    <>
                      <span>·</span>
                      <span>
                        OCR Confidence:{" "}
                        <strong className="text-emerald-700">{(currentPageObj.ocr_confidence * 100).toFixed(1)}%</strong>
                      </span>
                    </>
                  )}
                  <span>·</span>
                  <span>{currentPageObj.text_length.toLocaleString()} chars</span>
                </>
              )}
            </div>
            <span className="font-mono text-[10px] text-slate-400">Immutable SHA256: {doc.sha256.slice(0, 12)}…</span>
          </div>
        </Card>

        {/* RIGHT PANEL: Corrected Structured Data, Inline Editor, Validation, Duplicates & Audit Trail */}
        <div className="space-y-5 xl:col-span-6">
          {invoices.length === 0 ? (
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Extracted Invoices</CardTitle>
              </CardHeader>
              <CardContent className="text-sm text-slate-500">
                No structured invoice records were extracted from this document.
              </CardContent>
            </Card>
          ) : (
            invoices.map((inv) => {
              const isEditing = editingInvoiceId === inv.id;
              const isCorrected = inv.corrections.length > 0;
              const showOriginal = Boolean(showOriginalMap[inv.id]);
              const orig = (inv.original_values || {}) as Record<string, string | null | undefined>;
              const origLines = Array.isArray(inv.original_values?.line_items)
                ? (inv.original_values?.line_items as Array<Record<string, string | null>>)
                : [];

              return (
                <Card
                  key={inv.id}
                  className={`overflow-hidden shadow-sm transition-all ${
                    isEditing ? "border-blue-400 ring-2 ring-blue-100" : ""
                  }`}
                >
                  <div
                    className={`h-1.5 w-full bg-gradient-to-r ${
                      isEditing
                        ? "from-blue-600 via-cyan-500 to-emerald-500"
                        : isCorrected
                          ? "from-indigo-600 via-blue-600 to-emerald-500"
                          : "from-slate-700 via-blue-600 to-indigo-500"
                    }`}
                  />
                  <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-2 pb-3">
                    <div className="min-w-0">
                      <div className="mb-1 flex flex-wrap items-center gap-1.5">
                        <span
                          className={`inline-flex items-center rounded-md border px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide ${
                            isCorrected
                              ? "border-indigo-200 bg-indigo-50 text-indigo-700"
                              : "border-slate-200 bg-slate-100 text-slate-600"
                          }`}
                        >
                          {isCorrected
                            ? `Corrected Data (${inv.corrections.length} edit${inv.corrections.length === 1 ? "" : "s"})`
                            : "Original Extraction"}
                        </span>
                        <StatusBadge status={inv.validation_status} />
                        <StatusBadge status={inv.review_status} />
                        {inv.subtotal_manual_override && (
                          <span className="inline-flex items-center gap-1 rounded-md border border-amber-200 bg-amber-50 px-2 py-0.5 text-[10px] font-semibold text-amber-800">
                            <AlertTriangle className="h-2.5 w-2.5" /> Manual Subtotal Override
                          </span>
                        )}
                      </div>
                      <CardTitle className="text-base">
                        Invoice {inv.invoice_number || `#${inv.id}`}
                      </CardTitle>
                      <CardDescription className="mt-0.5 text-xs">
                        Engine: <span className="capitalize">{inv.extraction_provider || "—"}</span> ({inv.extraction_model || "—"}) ·
                        Confidence:{" "}
                        <strong>{inv.overall_confidence != null ? `${(inv.overall_confidence * 100).toFixed(1)}%` : "—"}</strong>
                      </CardDescription>
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5">
                      {!isEditing && isCorrected && (
                        <Button
                          size="sm"
                          variant="outline"
                          className="h-8 px-2.5 text-xs"
                          onClick={() => setShowOriginalMap((m) => ({ ...m, [inv.id]: !m[inv.id] }))}
                        >
                          {showOriginal ? "Show Corrected" : "Original OCR"}
                        </Button>
                      )}
                      {!isEditing && (
                        <Button
                          size="sm"
                          variant="outline"
                          className="h-8 px-2.5 text-xs"
                          disabled={exportingKey === `${inv.id}:json`}
                          onClick={() => handleExportCorrected(inv, "json")}
                          title="Export corrected structured invoice as JSON (original file remains unchanged)"
                        >
                          <FileDown className="h-3.5 w-3.5" /> JSON
                        </Button>
                      )}
                      {perms.editInvoices ? (
                        <Button
                          size="sm"
                          disabled={isActiveProcessing}
                          variant={isEditing ? "outline" : "default"}
                          onClick={() => setEditingInvoiceId(isEditing ? null : inv.id)}
                          className={
                            isEditing
                              ? "h-8 px-2.5 text-xs"
                              : "h-8 bg-gradient-to-r from-blue-600 to-indigo-600 px-3 text-xs shadow-xs"
                          }
                        >
                          {isEditing ? (
                            <>
                              <X className="h-3.5 w-3.5" /> Close Editor
                            </>
                          ) : (
                            <>
                              <Edit3 className="h-3.5 w-3.5" /> Review &amp; Edit
                            </>
                          )}
                        </Button>
                      ) : (
                        <Link href={`/invoices/${inv.id}`}>
                          <Button size="sm" variant="outline" className="h-8 px-2.5 text-xs">
                            <Eye className="h-3.5 w-3.5" /> Inspect
                          </Button>
                        </Link>
                      )}
                      <Link href={`/invoices/${inv.id}`} title="Open dedicated invoice page">
                        <Button size="icon" variant="ghost" className="h-8 w-8">
                          <ArrowUpRight className="h-4 w-4 text-slate-500" />
                        </Button>
                      </Link>
                      {!isEditing && isCorrected && (
                        <Button
                          size="sm"
                          disabled={exportingKey === `${inv.id}:pdf`}
                          onClick={() => handleExportCorrected(inv, "pdf")}
                          title="Download updated invoice as PDF (original uploaded file remains untouched)"
                          className="h-8 bg-gradient-to-r from-emerald-600 to-teal-600 px-3 text-xs text-white shadow-xs hover:from-emerald-500 hover:to-teal-500"
                        >
                          <FileDown className="h-3.5 w-3.5" />
                          {exportingKey === `${inv.id}:pdf` ? "Generating..." : "Download PDF"}
                        </Button>
                      )}
                    </div>
                  </CardHeader>

                  <CardContent className="space-y-4">
                    {isEditing ? (
                      <InvoiceEditor
                        invoice={inv}
                        canEdit={perms.editInvoices}
                        canApprove={perms.approveInvoices}
                        compact
                        onSaved={handleInvoiceSaved}
                        onCancel={() => setEditingInvoiceId(null)}
                        onStaleInvoice={() => {
                          setEditingInvoiceId(null);
                          load();
                        }}
                      />
                    ) : (
                      <>
                        {showOriginal && isCorrected && (
                          <div className="rounded-xl border border-amber-200 bg-amber-50/70 px-3.5 py-2 text-xs text-amber-900">
                            Showing <strong>Original Unmodified Extraction Snapshot</strong> (read-only). Click{" "}
                            <strong>Show Corrected</strong> to return to the active saved data.
                          </div>
                        )}

                        <div className="grid grid-cols-2 gap-2.5 text-sm">
                          {[
                            { k: "invoice_number", label: "Invoice Number", v: showOriginal ? orig.invoice_number : inv.invoice_number },
                            { k: "invoice_date", label: "Invoice Date", v: showOriginal ? orig.invoice_date : inv.invoice_date },
                            { k: "supplier_name", label: "Supplier", v: showOriginal ? orig.supplier_name : inv.supplier_name },
                            { k: "customer_name", label: "Buyer / Customer", v: showOriginal ? orig.customer_name : inv.customer_name },
                            {
                              k: "subtotal",
                              label: inv.subtotal_manual_override && !showOriginal ? "Subtotal (Manual Override)" : "Subtotal",
                              v: formatMoney(showOriginal ? orig.subtotal : inv.subtotal, inv.currency),
                            },
                            { k: "tax", label: "VAT / Tax", v: formatMoney(showOriginal ? orig.tax : inv.tax, inv.currency) },
                            {
                              k: "other_charges",
                              label: "Additional Charges",
                              v: formatMoney(showOriginal ? orig.other_charges : inv.other_charges, inv.currency),
                            },
                            { k: "discount", label: "Discount", v: formatMoney(showOriginal ? orig.discount : inv.discount, inv.currency) },
                            {
                              k: "total",
                              label: "Grand Total",
                              v: formatMoney(showOriginal ? orig.total : inv.total, inv.currency),
                              highlight: true,
                            },
                            { k: "currency", label: "Currency", v: showOriginal ? orig.currency : inv.currency },
                          ].map((f) => {
                            const conf = inv.field_confidence?.[f.k];
                            const pgRef = inv.field_sources?.[f.k];
                            const uncertain = !showOriginal && inv.uncertain_fields?.includes(f.k);
                            const wasEdited =
                              !showOriginal &&
                              isCorrected &&
                              inv.corrections.some((c) => c.field_name === f.k);
                            return (
                              <div
                                key={f.k}
                                className={`rounded-xl border p-3 transition-colors ${
                                  uncertain
                                    ? "border-amber-300 bg-amber-50/50"
                                    : f.highlight
                                      ? "border-blue-200 bg-blue-50/40"
                                      : wasEdited
                                        ? "border-indigo-200 bg-indigo-50/30"
                                        : "border-slate-200/70 bg-slate-50/60"
                                }`}
                              >
                                <div className="flex items-center justify-between gap-1 text-[11px] text-slate-500">
                                  <span className="truncate">{f.label}</span>
                                  <div className="flex items-center gap-1">
                                    {wasEdited && (
                                      <span className="rounded bg-indigo-100 px-1 py-0.2 text-[9px] font-bold text-indigo-700">
                                        Edited
                                      </span>
                                    )}
                                    {pgRef && (
                                      <button
                                        className="rounded bg-blue-50 px-1.5 py-0.2 font-semibold text-blue-700 hover:bg-blue-100"
                                        onClick={() => setActivePage(pgRef)}
                                      >
                                        p.{pgRef}
                                      </button>
                                    )}
                                  </div>
                                </div>
                                <div
                                  className={`mt-1 truncate font-semibold ${f.highlight ? "text-base text-blue-950" : "text-slate-900"}`}
                                  title={f.v || undefined}
                                >
                                  {f.v || "—"}
                                </div>
                                {conf != null && (
                                  <div className="mt-1.5 flex items-center gap-1.5">
                                    <div className="h-1 flex-1 overflow-hidden rounded-full bg-slate-200">
                                      <div
                                        className={`h-full rounded-full ${conf >= 0.8 ? "bg-emerald-500" : conf >= 0.6 ? "bg-amber-500" : "bg-red-500"}`}
                                        style={{ width: `${Math.round(conf * 100)}%` }}
                                      />
                                    </div>
                                    <span className="text-[10px] text-slate-400">{Math.round(conf * 100)}%</span>
                                  </div>
                                )}
                              </div>
                            );
                          })}
                        </div>

                        {/* Line Items Table */}
                        {((showOriginal ? origLines : inv.line_items).length > 0) && (
                          <div>
                            <div className="mb-2 flex items-center justify-between text-xs">
                              <span className="font-semibold text-slate-700">
                                {showOriginal ? "Original OCR Line Items" : "Line Items"} ({(showOriginal ? origLines : inv.line_items).length})
                              </span>
                              {!showOriginal && inv.calculated_subtotal && (
                                <span className="font-mono text-[11px] text-slate-500">
                                  Calculated Sum:{" "}
                                  <strong className="text-slate-900">{formatMoney(inv.calculated_subtotal, inv.currency)}</strong>
                                </span>
                              )}
                            </div>
                            <div className="overflow-x-auto rounded-xl border border-slate-200">
                              <table className="w-full text-left text-xs">
                                <thead className="bg-slate-50 text-slate-500">
                                  <tr>
                                    <th className="px-2.5 py-2">#</th>
                                    <th className="px-2.5 py-2">Description</th>
                                    <th className="px-2.5 py-2 text-right">Qty</th>
                                    <th className="px-2.5 py-2 text-right">Unit Price</th>
                                    <th className="px-2.5 py-2 text-right">Total</th>
                                  </tr>
                                </thead>
                                <tbody className="divide-y divide-slate-100">
                                  {(showOriginal ? origLines : inv.line_items).map((li, idx) => (
                                    <tr key={("id" in li && li.id ? String(li.id) : `row-${idx}`)}>
                                      <td className="px-2.5 py-2 text-slate-500">{li.line_number ?? idx + 1}</td>
                                      <td className="px-2.5 py-2 font-medium text-slate-800">{li.description || "—"}</td>
                                      <td className="px-2.5 py-2 text-right font-mono">{li.quantity ?? "—"}</td>
                                      <td className="px-2.5 py-2 text-right font-mono">
                                        {formatMoney(li.unit_price, inv.currency)}
                                      </td>
                                      <td className="px-2.5 py-2 text-right font-mono font-semibold text-slate-900">
                                        {formatMoney(li.line_total, inv.currency)}
                                      </td>
                                    </tr>
                                  ))}
                                </tbody>
                              </table>
                            </div>
                          </div>
                        )}
                      </>
                    )}

                    {/* Duplicate & Matching Records with Direct Inspection Links */}
                    {inv.duplicate_matches && inv.duplicate_matches.length > 0 && (
                      <div className="space-y-2 border-t border-slate-100 pt-3">
                        <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-700">
                          <GitCompare className="h-3.5 w-3.5 text-purple-600" />
                          Matching Invoices Across Workspace ({inv.duplicate_matches.length})
                        </div>
                        <div className="space-y-2">
                          {inv.duplicate_matches.map((dm) => {
                            const meta = MATCH_KIND_META[dm.match_kind] || MATCH_KIND_META.duplicate_source_document;
                            return (
                              <div
                                key={`${dm.invoice_id}-${dm.document_id}`}
                                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 bg-slate-50/70 px-3 py-2 text-xs"
                              >
                                <div className="min-w-0">
                                  <div className="flex flex-wrap items-center gap-1.5">
                                    <span className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold ${meta.style}`}>
                                      {meta.label}
                                    </span>
                                    <span className="truncate font-semibold text-slate-900">
                                      {dm.document_name || `Document #${dm.document_id}`}
                                    </span>
                                  </div>
                                  <div className="mt-0.5 text-[11px] text-slate-500">
                                    Invoice #{dm.invoice_id} · {dm.file_type?.toUpperCase()} · Total:{" "}
                                    <strong className="text-slate-700">{formatMoney(dm.total, dm.currency)}</strong>
                                  </div>
                                </div>
                                <div className="flex items-center gap-1.5">
                                  <Link href={`/documents/${dm.document_id}`}>
                                    <Button size="sm" variant="outline" className="h-7 text-[11px]">
                                      <Eye className="h-3 w-3" /> Doc #{dm.document_id}
                                    </Button>
                                  </Link>
                                  <Link href={`/invoices/${dm.invoice_id}`}>
                                    <Button size="sm" variant="outline" className="h-7 text-[11px]">
                                      Invoice #{dm.invoice_id}
                                    </Button>
                                  </Link>
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      </div>
                    )}

                    {/* Validation Alerts */}
                    <div className="space-y-2 border-t border-slate-100 pt-3">
                      <div className="flex items-center justify-between text-xs font-semibold text-slate-700">
                        <span className="flex items-center gap-1.5">
                          <AlertTriangle className="h-3.5 w-3.5 text-amber-600" />
                          Validation Status ({inv.validation_issues.length} alert{inv.validation_issues.length === 1 ? "" : "s"})
                        </span>
                        <StatusBadge status={inv.validation_status} />
                      </div>
                      {inv.validation_issues.length === 0 ? (
                        <div className="rounded-xl border border-emerald-200 bg-emerald-50/60 px-3.5 py-2.5 text-xs font-medium text-emerald-700">
                          All financial validation rules passed on the current structured data.
                        </div>
                      ) : (
                        inv.validation_issues.map((vi) => (
                          <div
                            key={vi.id}
                            className="flex items-start justify-between gap-2 rounded-xl border border-slate-200 bg-slate-50/80 px-3.5 py-2.5 text-xs"
                          >
                            <div>
                              <div className="font-semibold text-slate-900">{vi.message}</div>
                              <div className="mt-0.5 font-mono text-[11px] text-slate-500">
                                {vi.rule_code} {vi.expected_value ? `· Expected: ${vi.expected_value}` : ""}{" "}
                                {vi.actual_value ? `· Actual: ${vi.actual_value}` : ""}
                              </div>
                            </div>
                            <StatusBadge status={vi.status === "open" ? vi.severity : vi.status} />
                          </div>
                        ))
                      )}
                    </div>

                    {/* Correction History Audit Trail */}
                    {inv.corrections.length > 0 && (
                      <div className="space-y-2 border-t border-slate-100 pt-3">
                        <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-700">
                          <History className="h-3.5 w-3.5 text-violet-600" />
                          Correction History ({inv.corrections.length})
                        </div>
                        <div className="max-h-48 space-y-1.5 overflow-y-auto pr-1 text-xs">
                          {inv.corrections.map((c) => (
                            <div key={c.id} className="rounded-lg border border-slate-200/70 bg-slate-50/70 px-3 py-2">
                              <div className="flex items-center justify-between font-semibold text-slate-800">
                                <span>{c.field_name}</span>
                                <span className="text-[10px] font-normal text-slate-400">
                                  {c.corrected_by_name ? `${c.corrected_by_name} · ` : ""}
                                  {formatDateTime(c.created_at)}
                                </span>
                              </div>
                              <div className="mt-1 font-mono text-[11px]">
                                <span className="rounded bg-red-50 px-1 text-red-600 line-through">{c.old_value ?? "null"}</span>{" "}
                                →{" "}
                                <span className="rounded bg-emerald-50 px-1 font-semibold text-emerald-700">
                                  {c.new_value ?? "null"}
                                </span>
                              </div>
                              {c.reason && <p className="mt-0.5 text-[11px] text-slate-500">Reason: {c.reason}</p>}
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </CardContent>
                </Card>
              );
            })
          )}

          {/* Processing history */}
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <Clock className="h-4 w-4 text-slate-500" />
                Processing History
              </CardTitle>
              <CardDescription>Current stage: {status?.current_step || doc.status}</CardDescription>
            </CardHeader>
            <CardContent className="space-y-2 text-xs">
              {jobs.map((j) => (
                <div
                  key={j.id}
                  className="flex items-center justify-between rounded-xl border border-slate-200/70 bg-slate-50/70 px-3.5 py-2.5"
                >
                  <div>
                    <span className="font-semibold text-slate-800">Job #{j.id}</span> ({j.job_type}) ·{" "}
                    <span className="text-slate-500">{formatDateTime(j.created_at)}</span>
                    {j.error_message && <p className="mt-0.5 text-red-600">{j.error_message}</p>}
                  </div>
                  <StatusBadge status={j.status} />
                </div>
              ))}
            </CardContent>
          </Card>
        </div>
      </div>

      {/* Fullscreen Lightbox Viewer */}
      {fullscreen && canVisualPreview && (
        <div className="fixed inset-0 z-50 flex flex-col bg-slate-950/95 backdrop-blur-sm">
          {renderViewerToolbar(true)}
          {renderVisualCanvas("flex-1")}
        </div>
      )}
    </div>
  );
}
