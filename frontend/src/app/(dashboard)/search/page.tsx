"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { FileText, Search as SearchIcon, Sparkles } from "lucide-react";
import { searchApi } from "@/services/api";
import type { SearchHit } from "@/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { StatusBadge } from "@/components/ui/status-badge";
import { formatMoney } from "@/utils/format";

export default function SearchPage() {
  const [q, setQ] = useState("");
  const [mode, setMode] = useState<"hybrid" | "keyword" | "semantic">("hybrid");
  const [fileType, setFileType] = useState("");
  const [status, setStatus] = useState("");
  const [supplier, setSupplier] = useState("");
  const [currency, setCurrency] = useState("");
  const [validationStatus, setValidationStatus] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [sortBy, setSortBy] = useState<"relevance" | "date" | "total" | "newest">("relevance");
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);
  const [total, setTotal] = useState(0);
  const [hits, setHits] = useState<SearchHit[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const runSearch = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await searchApi.query({
        q,
        mode,
        file_type: fileType || undefined,
        status: status || undefined,
        supplier: supplier || undefined,
        currency: currency || undefined,
        validation_status: validationStatus || undefined,
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
        sort_by: sortBy,
        page,
        page_size: 15,
      });
      setHits(res.items);
      setTotal(res.total);
      setPages(res.pages);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Search failed");
    } finally {
      setLoading(false);
    }
  }, [q, mode, fileType, status, supplier, currency, validationStatus, dateFrom, dateTo, sortBy, page]);

  useEffect(() => {
    runSearch();
  }, [runSearch]);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Document Search</h1>
        <p className="text-sm text-slate-500">
          Search across extracted invoices and full document text using keyword matching, vector semantic similarity, or hybrid ranking.
        </p>
      </div>

      <Card>
        <CardContent className="space-y-3 p-4">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              setPage(1);
              runSearch();
            }}
            className="flex flex-wrap gap-2"
          >
            <div className="relative min-w-[260px] flex-1">
              <SearchIcon className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
              <Input
                placeholder="Search invoice #, supplier (e.g. Walton, Square, PRAN), or products (e.g. 'inverter AC')..."
                value={q}
                onChange={(e) => setQ(e.target.value)}
                className="pl-9"
              />
            </div>
            <div className="flex rounded-md border border-slate-200 bg-slate-50 p-0.5 text-xs">
              {(["hybrid", "keyword", "semantic"] as const).map((m) => (
                <button
                  key={m}
                  type="button"
                  onClick={() => {
                    setMode(m);
                    setPage(1);
                  }}
                  className={`rounded px-3 py-1.5 font-medium capitalize transition-colors ${
                    mode === m ? "bg-white text-primary shadow-sm" : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  {m === "semantic" && <Sparkles className="mr-1 inline h-3 w-3" />}
                  {m}
                </button>
              ))}
            </div>
            <Button type="submit" disabled={loading}>
              {loading ? "Searching..." : "Search"}
            </Button>
          </form>

          <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4 lg:grid-cols-7">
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
              <option value="">Any status</option>
              <option value="completed">Completed</option>
              <option value="needs_review">Needs Review</option>
              <option value="failed">Failed</option>
            </Select>
            <Select
              value={validationStatus}
              onChange={(e) => {
                setValidationStatus(e.target.value);
                setPage(1);
              }}
            >
              <option value="">Any validation</option>
              <option value="valid">Valid</option>
              <option value="warnings">Warnings</option>
              <option value="errors">Errors</option>
            </Select>
            <Input
              placeholder="Supplier..."
              value={supplier}
              onChange={(e) => {
                setSupplier(e.target.value);
                setPage(1);
              }}
            />
            <Input
              placeholder="Currency (BDT)"
              value={currency}
              onChange={(e) => {
                setCurrency(e.target.value);
                setPage(1);
              }}
            />
            <Input
              type="date"
              value={dateFrom}
              onChange={(e) => {
                setDateFrom(e.target.value);
                setPage(1);
              }}
              title="From date"
            />
            <Select
              value={sortBy}
              onChange={(e) => {
                setSortBy(e.target.value as "relevance" | "date" | "total" | "newest");
                setPage(1);
              }}
            >
              <option value="relevance">Sort: Relevance</option>
              <option value="date">Sort: Invoice Date</option>
              <option value="total">Sort: Total Amount</option>
              <option value="newest">Sort: Newest</option>
            </Select>
          </div>
          {dateFrom && (
            <div className="flex items-center gap-2 text-xs text-slate-500">
              <span>Date to:</span>
              <Input
                type="date"
                className="w-44"
                value={dateTo}
                onChange={(e) => {
                  setDateTo(e.target.value);
                  setPage(1);
                }}
              />
            </div>
          )}
        </CardContent>
      </Card>

      {error && (
        <div className="rounded-md border border-red-200 bg-red-50 px-4 py-2 text-xs text-red-700">{error}</div>
      )}

      <div className="text-xs text-slate-500">{total} result(s) found</div>

      <div className="space-y-3">
        {hits.length === 0 ? (
          <Card>
            <CardContent className="py-12 text-center text-sm text-slate-500">
              {loading ? "Searching..." : "No matching documents or invoices found."}
            </CardContent>
          </Card>
        ) : (
          hits.map((h, i) => (
            <Card key={`${h.document_id}-${h.invoice_id ?? i}`} className="transition-shadow hover:shadow-md">
              <CardContent className="flex flex-wrap items-start justify-between gap-4 p-4">
                <div className="min-w-0 flex-1 space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <FileText className="h-4 w-4 text-primary" />
                    <Link
                      href={`/documents/${h.document_id}`}
                      className="font-semibold text-slate-900 hover:text-primary"
                    >
                      {h.document_name}
                    </Link>
                    <Badge variant="secondary" className="uppercase">
                      {h.file_type}
                    </Badge>
                    <Badge variant="info">{h.match_type} · {(h.score * 100).toFixed(0)}%</Badge>
                    <StatusBadge status={h.validation_status || h.document_status} />
                  </div>
                  <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-600">
                    {h.invoice_number && <span>Invoice: <strong>{h.invoice_number}</strong></span>}
                    {h.supplier_name && <span>Supplier: <strong>{h.supplier_name}</strong></span>}
                    {h.customer_name && <span>Customer: {h.customer_name}</span>}
                    {h.invoice_date && <span>Date: {h.invoice_date}</span>}
                    {h.total != null && <span>Total: <strong>{formatMoney(h.total, h.currency)}</strong></span>}
                    {h.page_number != null && <span>Page {h.page_number}</span>}
                  </div>
                  {h.snippet && <p className="text-xs text-slate-500">{h.snippet}</p>}
                </div>
                <div className="flex gap-2">
                  <Link href={`/documents/${h.document_id}`}>
                    <Button size="sm" variant="outline">
                      Open Document
                    </Button>
                  </Link>
                  {h.invoice_id && (
                    <Link href={`/invoices/${h.invoice_id}`}>
                      <Button size="sm">Inspect Invoice</Button>
                    </Link>
                  )}
                </div>
              </CardContent>
            </Card>
          ))
        )}
      </div>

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
