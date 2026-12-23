"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  AlertTriangle,
  ArrowLeft,
  ChevronLeft,
  ChevronRight,
  Clock,
  Edit3,
  Eye,
  FileText,
  RefreshCw,
  ScanLine,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { apiFetchBlobUrl } from "@/lib/api";
import { documentsApi } from "@/services/api";
import type { DocumentItem, DocumentPage, DocumentStatus, InvoiceDetail, ProcessingJob } from "@/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { PageHero } from "@/components/ui/page-hero";
import { StatusBadge } from "@/components/ui/status-badge";
import { formatBytes, formatDateTime, formatDuration, formatMoney } from "@/utils/format";

export default function DocumentDetailPage() {
  const params = useParams();
  const docId = Number(params.id);

  const [doc, setDoc] = useState<DocumentItem | null>(null);
  const [status, setStatus] = useState<DocumentStatus | null>(null);
  const [invoices, setInvoices] = useState<InvoiceDetail[]>([]);
  const [jobs, setJobs] = useState<ProcessingJob[]>([]);
  const [pages, setPages] = useState<DocumentPage[]>([]);
  const [activePage, setActivePage] = useState(1);
  const [zoom, setZoom] = useState(1.25);
  const [viewMode, setViewMode] = useState<"preview" | "text">("preview");
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [loading, setLoading] = useState(true);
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
    apiFetchBlobUrl(`/documents/${doc.id}/pages/${activePage}/image?zoom=${zoom}`)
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
  }, [doc, activePage, zoom, viewMode]);

  async function handleReprocess() {
    try {
      await documentsApi.reprocess(docId);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reprocess failed");
    }
  }

  if (loading && !doc) {
    return (
      <div className="space-y-5">
        <div className="h-28 animate-pulse rounded-2xl bg-slate-200/70" />
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
          <div className="h-[580px] animate-pulse rounded-xl bg-slate-200/70" />
          <div className="h-[580px] animate-pulse rounded-xl bg-slate-200/70" />
        </div>
      </div>
    );
  }

  if (error || !doc) {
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

  const pageTotal = doc.page_count || pages.length || 1;
  const currentPageObj = pages.find((p) => p.page_number === activePage);
  const canVisualPreview = doc.file_type === "pdf" || doc.file_type === "image";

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
          <Button
            variant="outline"
            size="sm"
            onClick={handleReprocess}
            className="border-white/25 bg-white/10 text-white hover:bg-white/20 hover:text-white"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Reprocess
          </Button>
        }
      />

      {doc.error_message && (
        <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-xs text-red-700">
          <strong>Processing Error ({doc.error_code}):</strong> {doc.error_message}
        </div>
      )}

      {/* Split-screen workspace */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        {/* LEFT PANEL */}
        <Card className="flex flex-col overflow-hidden">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-slate-900 px-4 py-2.5 text-white">
            <div className="inline-flex rounded-lg bg-white/10 p-0.5 text-xs">
              {canVisualPreview && (
                <button
                  onClick={() => setViewMode("preview")}
                  className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 font-medium transition-colors ${
                    viewMode === "preview" ? "bg-white text-slate-900" : "text-slate-300 hover:text-white"
                  }`}
                >
                  <Eye className="h-3.5 w-3.5" /> Visual
                </button>
              )}
              <button
                onClick={() => setViewMode("text")}
                className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 font-medium transition-colors ${
                  viewMode === "text" ? "bg-white text-slate-900" : "text-slate-300 hover:text-white"
                }`}
              >
                <FileText className="h-3.5 w-3.5" /> Extracted Text
              </button>
            </div>

            <div className="flex items-center gap-3">
              {canVisualPreview && viewMode === "preview" && (
                <div className="flex items-center gap-1">
                  <button
                    className="rounded-md bg-white/10 p-1.5 text-slate-200 hover:bg-white/20"
                    onClick={() => setZoom((z) => Math.max(0.5, Number((z - 0.25).toFixed(2))))}
                  >
                    <ZoomOut className="h-3.5 w-3.5" />
                  </button>
                  <span className="w-11 text-center text-xs font-medium text-slate-200">{Math.round(zoom * 100)}%</span>
                  <button
                    className="rounded-md bg-white/10 p-1.5 text-slate-200 hover:bg-white/20"
                    onClick={() => setZoom((z) => Math.min(2.5, Number((z + 0.25).toFixed(2))))}
                  >
                    <ZoomIn className="h-3.5 w-3.5" />
                  </button>
                </div>
              )}

              <div className="flex items-center gap-1">
                <button
                  disabled={activePage <= 1}
                  className="rounded-md bg-white/10 p-1.5 text-slate-200 hover:bg-white/20 disabled:opacity-40"
                  onClick={() => setActivePage((p) => p - 1)}
                >
                  <ChevronLeft className="h-3.5 w-3.5" />
                </button>
                <span className="px-1.5 text-xs font-medium text-slate-200">
                  {activePage} / {pageTotal}
                </span>
                <button
                  disabled={activePage >= pageTotal}
                  className="rounded-md bg-white/10 p-1.5 text-slate-200 hover:bg-white/20 disabled:opacity-40"
                  onClick={() => setActivePage((p) => p + 1)}
                >
                  <ChevronRight className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          </div>

          <div className="flex-1 overflow-auto bg-slate-100/90 p-5" style={{ minHeight: 560, maxHeight: 760 }}>
            {viewMode === "preview" && canVisualPreview ? (
              previewLoading ? (
                <div className="flex h-full items-center justify-center text-xs text-slate-500">
                  Rendering page {activePage}...
                </div>
              ) : previewUrl ? (
                <div className="flex justify-center">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={previewUrl}
                    alt={`Page ${activePage}`}
                    className="rounded-lg border border-slate-200 bg-white shadow-md"
                  />
                </div>
              ) : (
                <div className="flex h-full items-center justify-center text-xs text-slate-500">Preview unavailable</div>
              )
            ) : (
              <div className="space-y-3">
                {currentPageObj && (
                  <div className="flex flex-wrap gap-3 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-500">
                    <span>
                      Method: <strong className="uppercase text-slate-800">{currentPageObj.extraction_method}</strong>
                    </span>
                    {currentPageObj.label && (
                      <span>
                        Sheet: <strong className="text-slate-800">{currentPageObj.label}</strong>
                      </span>
                    )}
                    {currentPageObj.ocr_confidence != null && (
                      <span>
                        OCR Confidence:{" "}
                        <strong className="text-emerald-700">{(currentPageObj.ocr_confidence * 100).toFixed(1)}%</strong>
                      </span>
                    )}
                    <span>
                      Chars: <strong className="text-slate-800">{currentPageObj.text_length}</strong>
                    </span>
                  </div>
                )}
                <pre className="whitespace-pre-wrap rounded-xl border border-slate-200 bg-white p-4 font-mono text-xs leading-relaxed text-slate-800 shadow-2xs">
                  {currentPageObj?.text || "(No text extracted on this page)"}
                </pre>
              </div>
            )}
          </div>
        </Card>

        {/* RIGHT PANEL */}
        <div className="space-y-5">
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
            invoices.map((inv) => (
              <Card key={inv.id} className="overflow-hidden">
                <div className="h-1 w-full bg-gradient-to-r from-blue-600 to-emerald-500" />
                <CardHeader className="flex flex-row items-start justify-between gap-2">
                  <div>
                    <CardTitle className="flex flex-wrap items-center gap-2 text-base">
                      Invoice {inv.invoice_number || `#${inv.id}`}
                      <StatusBadge status={inv.validation_status} />
                      <StatusBadge status={inv.review_status} />
                    </CardTitle>
                    <CardDescription className="mt-1">
                      Engine: <span className="capitalize">{inv.extraction_provider || "—"}</span> ({inv.extraction_model || "—"}) ·
                      Confidence:{" "}
                      <strong>{inv.overall_confidence != null ? `${(inv.overall_confidence * 100).toFixed(1)}%` : "—"}</strong> ·{" "}
                      {inv.source_reference || (inv.source_page_start ? `Page ${inv.source_page_start}` : "—")}
                    </CardDescription>
                  </div>
                  <Link href={`/invoices/${inv.id}`}>
                    <Button size="sm" className="bg-gradient-to-r from-blue-600 to-indigo-600 shadow-xs">
                      <Edit3 className="h-3.5 w-3.5" /> Review &amp; Edit
                    </Button>
                  </Link>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-3">
                    {[
                      { k: "invoice_number", label: "Invoice Number", v: inv.invoice_number },
                      { k: "invoice_date", label: "Invoice Date", v: inv.invoice_date },
                      { k: "supplier_name", label: "Supplier", v: inv.supplier_name },
                      { k: "customer_name", label: "Customer", v: inv.customer_name },
                      { k: "subtotal", label: "Subtotal", v: formatMoney(inv.subtotal, inv.currency) },
                      { k: "tax", label: "VAT / Tax", v: formatMoney(inv.tax, inv.currency) },
                      { k: "total", label: "Grand Total", v: formatMoney(inv.total, inv.currency) },
                      { k: "currency", label: "Currency", v: inv.currency },
                    ].map((f) => {
                      const conf = inv.field_confidence?.[f.k];
                      const pgRef = inv.field_sources?.[f.k];
                      const uncertain = inv.uncertain_fields?.includes(f.k);
                      return (
                        <div
                          key={f.k}
                          className={`rounded-xl border p-3 transition-colors ${
                            uncertain ? "border-amber-300 bg-amber-50/50" : "border-slate-200/70 bg-slate-50/60"
                          }`}
                        >
                          <div className="flex items-center justify-between text-[11px] text-slate-500">
                            <span>{f.label}</span>
                            {pgRef && (
                              <button
                                className="rounded bg-blue-50 px-1.5 py-0.2 font-semibold text-blue-700 hover:bg-blue-100"
                                onClick={() => setActivePage(pgRef)}
                              >
                                p.{pgRef}
                              </button>
                            )}
                          </div>
                          <div className="mt-1 truncate font-semibold text-slate-900">{f.v || "—"}</div>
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

                  {inv.line_items.length > 0 && (
                    <div>
                      <div className="mb-2 text-xs font-semibold text-slate-700">Line Items ({inv.line_items.length})</div>
                      <div className="overflow-x-auto rounded-xl border border-slate-200">
                        <table className="w-full text-left text-xs">
                          <thead className="bg-slate-50 text-slate-500">
                            <tr>
                              <th className="px-3 py-2">#</th>
                              <th className="px-3 py-2">Description</th>
                              <th className="px-3 py-2 text-right">Qty</th>
                              <th className="px-3 py-2 text-right">Unit Price</th>
                              <th className="px-3 py-2 text-right">Line Total</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-100">
                            {inv.line_items.map((li) => (
                              <tr key={li.id || li.line_number}>
                                <td className="px-3 py-2 text-slate-500">{li.line_number}</td>
                                <td className="px-3 py-2 font-medium text-slate-800">{li.description || "—"}</td>
                                <td className="px-3 py-2 text-right">{li.quantity ?? "—"}</td>
                                <td className="px-3 py-2 text-right">{formatMoney(li.unit_price, inv.currency)}</td>
                                <td className="px-3 py-2 text-right font-semibold text-slate-900">
                                  {formatMoney(li.line_total, inv.currency)}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  )}

                  {inv.validation_issues.length > 0 && (
                    <div className="space-y-2">
                      <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-700">
                        <AlertTriangle className="h-3.5 w-3.5 text-amber-600" />
                        Validation Alerts ({inv.validation_issues.length})
                      </div>
                      {inv.validation_issues.map((vi) => (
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
                      ))}
                    </div>
                  )}
                </CardContent>
              </Card>
            ))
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
    </div>
  );
}
