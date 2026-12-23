"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  AlertTriangle,
  ArrowLeft,
  ChevronLeft,
  ChevronRight,
  Edit3,
  FileText,
  RefreshCw,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { apiFetchBlobUrl } from "@/lib/api";
import { documentsApi } from "@/services/api";
import type { DocumentItem, DocumentPage, DocumentStatus, InvoiceDetail, ProcessingJob } from "@/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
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
    await documentsApi.reprocess(docId);
    await load();
  }

  if (loading && !doc) {
    return <div className="py-12 text-center text-sm text-slate-500">Loading document details...</div>;
  }

  if (error || !doc) {
    return (
      <div className="space-y-4">
        <Link href="/documents" className="inline-flex items-center gap-1 text-xs font-medium text-primary">
          <ArrowLeft className="h-3.5 w-3.5" /> Back to documents
        </Link>
        <Card>
          <CardContent className="py-8 text-center text-sm text-red-600">{error || "Document not found"}</CardContent>
        </Card>
      </div>
    );
  }

  const pageTotal = doc.page_count || pages.length || 1;
  const currentPageObj = pages.find((p) => p.page_number === activePage);
  const canVisualPreview = doc.file_type === "pdf" || doc.file_type === "image";

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <Link href="/documents" className="mb-1 inline-flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-primary">
            <ArrowLeft className="h-3.5 w-3.5" /> All Documents
          </Link>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-xl font-bold text-slate-900">{doc.original_filename}</h1>
            <StatusBadge status={doc.status} />
          </div>
          <p className="mt-0.5 text-xs text-slate-500">
            {doc.file_type.toUpperCase()} · {formatBytes(doc.file_size)} · {pageTotal} page(s) · Processed in{" "}
            {formatDuration(doc.processing_time_ms)} {doc.ocr_used ? "· OCR Applied" : ""}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" onClick={handleReprocess}>
            <RefreshCw className="h-3.5 w-3.5" /> Reprocess
          </Button>
        </div>
      </div>

      {doc.error_message && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-700">
          <strong>Processing Error ({doc.error_code}):</strong> {doc.error_message}
        </div>
      )}

      {/* Split-screen workspace */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        {/* LEFT PANEL: Visual preview + page navigation + zoom */}
        <Card className="flex flex-col overflow-hidden">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-slate-50/70 px-4 py-2.5">
            <div className="flex items-center gap-1.5">
              {canVisualPreview && (
                <Button
                  size="sm"
                  variant={viewMode === "preview" ? "default" : "outline"}
                  onClick={() => setViewMode("preview")}
                >
                  Visual
                </Button>
              )}
              <Button
                size="sm"
                variant={viewMode === "text" ? "default" : "outline"}
                onClick={() => setViewMode("text")}
              >
                <FileText className="h-3.5 w-3.5" /> Extracted Text
              </Button>
            </div>

            <div className="flex items-center gap-2">
              {canVisualPreview && viewMode === "preview" && (
                <div className="flex items-center gap-1">
                  <Button
                    variant="outline"
                    size="icon"
                    className="h-7 w-7"
                    onClick={() => setZoom((z) => Math.max(0.5, Number((z - 0.25).toFixed(2))))}
                  >
                    <ZoomOut className="h-3.5 w-3.5" />
                  </Button>
                  <span className="w-11 text-center text-xs font-medium text-slate-700">{Math.round(zoom * 100)}%</span>
                  <Button
                    variant="outline"
                    size="icon"
                    className="h-7 w-7"
                    onClick={() => setZoom((z) => Math.min(2.5, Number((z + 0.25).toFixed(2))))}
                  >
                    <ZoomIn className="h-3.5 w-3.5" />
                  </Button>
                </div>
              )}

              <div className="flex items-center gap-1">
                <Button
                  variant="outline"
                  size="icon"
                  className="h-7 w-7"
                  disabled={activePage <= 1}
                  onClick={() => setActivePage((p) => p - 1)}
                >
                  <ChevronLeft className="h-3.5 w-3.5" />
                </Button>
                <span className="px-1 text-xs font-medium text-slate-700">
                  {activePage} / {pageTotal}
                </span>
                <Button
                  variant="outline"
                  size="icon"
                  className="h-7 w-7"
                  disabled={activePage >= pageTotal}
                  onClick={() => setActivePage((p) => p + 1)}
                >
                  <ChevronRight className="h-3.5 w-3.5" />
                </Button>
              </div>
            </div>
          </div>

          <div className="flex-1 overflow-auto bg-slate-100/70 p-4" style={{ minHeight: 540, maxHeight: 740 }}>
            {viewMode === "preview" && canVisualPreview ? (
              previewLoading ? (
                <div className="flex h-full items-center justify-center text-xs text-slate-500">Rendering page {activePage}...</div>
              ) : previewUrl ? (
                <div className="flex justify-center">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={previewUrl}
                    alt={`Page ${activePage}`}
                    className="rounded border border-slate-200 bg-white shadow-sm"
                  />
                </div>
              ) : (
                <div className="flex h-full items-center justify-center text-xs text-slate-500">Preview unavailable</div>
              )
            ) : (
              <div className="space-y-3">
                {currentPageObj && (
                  <div className="flex flex-wrap gap-3 text-xs text-slate-500">
                    <span>Method: <strong className="text-slate-800">{currentPageObj.extraction_method}</strong></span>
                    {currentPageObj.label && <span>Sheet: <strong className="text-slate-800">{currentPageObj.label}</strong></span>}
                    {currentPageObj.ocr_confidence != null && (
                      <span>OCR Confidence: <strong className="text-slate-800">{(currentPageObj.ocr_confidence * 100).toFixed(1)}%</strong></span>
                    )}
                    <span>Chars: <strong className="text-slate-800">{currentPageObj.text_length}</strong></span>
                  </div>
                )}
                <pre className="whitespace-pre-wrap rounded-lg border border-slate-200 bg-white p-4 font-mono text-xs text-slate-800">
                  {currentPageObj?.text || "(No text extracted on this page)"}
                </pre>
              </div>
            )}
          </div>
        </Card>

        {/* RIGHT PANEL: Extracted invoices, confidence, source pages, validation, job history */}
        <div className="space-y-5">
          {invoices.length === 0 ? (
            <Card>
              <CardHeader>
                <CardTitle>Extracted Invoices</CardTitle>
              </CardHeader>
              <CardContent className="text-sm text-slate-500">
                No structured invoice records were extracted from this document.
              </CardContent>
            </Card>
          ) : (
            invoices.map((inv) => (
              <Card key={inv.id}>
                <CardHeader className="flex flex-row items-start justify-between gap-2">
                  <div>
                    <CardTitle className="flex items-center gap-2 text-base">
                      Invoice {inv.invoice_number || `#${inv.id}`}
                      <StatusBadge status={inv.validation_status} />
                      <StatusBadge status={inv.review_status} />
                    </CardTitle>
                    <CardDescription>
                      Provider: {inv.extraction_provider || "—"} ({inv.extraction_model || "—"}) · Confidence:{" "}
                      {inv.overall_confidence != null ? `${(inv.overall_confidence * 100).toFixed(1)}%` : "—"} · Source:{" "}
                      {inv.source_reference || (inv.source_page_start ? `Page ${inv.source_page_start}` : "—")}
                    </CardDescription>
                  </div>
                  <Link href={`/invoices/${inv.id}`}>
                    <Button size="sm" variant="outline">
                      <Edit3 className="h-3.5 w-3.5" /> Review & Edit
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
                      { k: "tax", label: "Tax", v: formatMoney(inv.tax, inv.currency) },
                      { k: "total", label: "Total", v: formatMoney(inv.total, inv.currency) },
                      { k: "currency", label: "Currency", v: inv.currency },
                    ].map((f) => {
                      const conf = inv.field_confidence?.[f.k];
                      const pgRef = inv.field_sources?.[f.k];
                      const uncertain = inv.uncertain_fields?.includes(f.k);
                      return (
                        <div
                          key={f.k}
                          className={`rounded-lg border p-2.5 ${uncertain ? "border-amber-300 bg-amber-50/40" : "border-slate-100 bg-slate-50/60"}`}
                        >
                          <div className="flex items-center justify-between text-[11px] text-slate-500">
                            <span>{f.label}</span>
                            {pgRef && (
                              <button
                                className="text-primary hover:underline"
                                onClick={() => setActivePage(pgRef)}
                              >
                                p.{pgRef}
                              </button>
                            )}
                          </div>
                          <div className="mt-0.5 truncate font-semibold text-slate-900">{f.v || "—"}</div>
                          {conf != null && (
                            <div className="mt-0.5 text-[10px] text-slate-400">Conf: {(conf * 100).toFixed(0)}%</div>
                          )}
                        </div>
                      );
                    })}
                  </div>

                  {inv.line_items.length > 0 && (
                    <div>
                      <div className="mb-1.5 text-xs font-semibold text-slate-700">
                        Line Items ({inv.line_items.length})
                      </div>
                      <div className="overflow-x-auto rounded-lg border border-slate-200">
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
                                <td className="px-3 py-1.5 text-slate-500">{li.line_number}</td>
                                <td className="px-3 py-1.5 font-medium text-slate-800">{li.description || "—"}</td>
                                <td className="px-3 py-1.5 text-right">{li.quantity ?? "—"}</td>
                                <td className="px-3 py-1.5 text-right">{formatMoney(li.unit_price, inv.currency)}</td>
                                <td className="px-3 py-1.5 text-right font-medium">{formatMoney(li.line_total, inv.currency)}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  )}

                  {inv.validation_issues.length > 0 && (
                    <div className="space-y-1.5">
                      <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-700">
                        <AlertTriangle className="h-3.5 w-3.5 text-amber-600" />
                        Validation Results ({inv.validation_issues.length})
                      </div>
                      {inv.validation_issues.map((vi) => (
                        <div
                          key={vi.id}
                          className="flex items-start justify-between gap-2 rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-xs"
                        >
                          <div>
                            <div className="font-medium text-slate-900">{vi.message}</div>
                            <div className="mt-0.5 text-slate-500">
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
              <CardTitle>Processing History</CardTitle>
              <CardDescription>Status: {status?.current_step || doc.status}</CardDescription>
            </CardHeader>
            <CardContent className="space-y-2 text-xs">
              {jobs.map((j) => (
                <div key={j.id} className="flex items-center justify-between rounded-md border border-slate-100 bg-slate-50/70 px-3 py-2">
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
