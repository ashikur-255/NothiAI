"use client";

import React, { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { analyticsApi } from "@/services/api";
import type { AnalyticsMetrics } from "@/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { formatDuration, formatPct } from "@/utils/format";

export default function AnalyticsPage() {
  const [m, setM] = useState<AnalyticsMetrics | null>(null);
  const [loading, setLoading] = useState(true);

  async function load() {
    setLoading(true);
    try {
      setM(await analyticsApi.metrics());
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  if (loading && !m) {
    return <div className="py-12 text-center text-sm text-slate-500">Calculating measured system metrics...</div>;
  }

  if (!m) return null;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Analytics & Measured Performance</h1>
          <p className="text-sm text-slate-500">
            All metrics below are computed strictly from persisted database records and verified human reviews.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={load}>
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
        </Button>
      </div>

      {/* Key Measured Metrics */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardHeader className="pb-1">
            <CardDescription>Field Extraction Accuracy</CardDescription>
            <CardTitle className="text-2xl font-bold text-slate-900">
              {formatPct(m.field_extraction_accuracy_pct, 2)}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-slate-500">
            {m.reviewed_invoices_count > 0
              ? `Measured across ${m.evaluated_fields_count} fields in ${m.reviewed_invoices_count} reviewed invoice(s)`
              : "Approve or review invoices to measure human-verified field accuracy"}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-1">
            <CardDescription>Document Success Rate</CardDescription>
            <CardTitle className="text-2xl font-bold text-emerald-700">
              {formatPct(m.document_success_rate_pct, 2)}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-slate-500">
            {m.succeeded_documents} of {m.total_documents} document(s) processed successfully
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-1">
            <CardDescription>Failure Rate</CardDescription>
            <CardTitle className="text-2xl font-bold text-red-600">{formatPct(m.failure_rate_pct, 2)}</CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-slate-500">{m.failed_documents} failed document(s)</CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-1">
            <CardDescription>Average Processing Time</CardDescription>
            <CardTitle className="text-2xl font-bold text-slate-900">
              {formatDuration(m.avg_processing_time_ms)}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-slate-500">
            P95: {formatDuration(m.p95_processing_time_ms)} · Avg Confidence: {formatPct(m.avg_extraction_confidence_pct, 1)}
          </CardContent>
        </Card>
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Volume & Speed by File Format</CardTitle>
            <CardDescription>Processed documents per file type</CardDescription>
          </CardHeader>
          <CardContent className="h-72">
            {m.by_file_type.length === 0 ? (
              <div className="flex h-full items-center justify-center text-xs text-slate-400">No data yet</div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={m.by_file_type}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="file_type" tick={{ fontSize: 12 }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="count" name="Documents" fill="#3b82f6" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardTitle className="px-5 pt-5">Top Validation Rules Triggered</CardTitle>
          <CardDescription className="px-5">Frequency of financial and quality checks</CardDescription>
          <CardContent className="h-72 pt-4">
            {m.by_validation_rule.length === 0 ? (
              <div className="flex h-full items-center justify-center text-xs text-slate-400">No validation issues recorded</div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={m.by_validation_rule} layout="vertical" margin={{ left: 30 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11 }} />
                  <YAxis type="category" dataKey="rule_code" width={145} tick={{ fontSize: 10 }} />
                  <Tooltip />
                  <Bar dataKey="count" name="Occurrences" fill="#f97316" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Provider & Verification Breakdown */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Extraction Engines Used</CardTitle>
            <CardDescription>Distribution across AI providers, tabular ledger parser, and heuristic rules</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            {m.by_provider.length === 0 ? (
              <p className="text-xs text-slate-400">No invoices extracted yet.</p>
            ) : (
              m.by_provider.map((p) => (
                <div key={p.provider} className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2">
                  <span className="font-medium capitalize text-slate-800">{p.provider}</span>
                  <span className="font-semibold text-slate-900">{p.count} invoice(s)</span>
                </div>
              ))
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Cross-Verification Outcomes</CardTitle>
            <CardDescription>Summary of completed document comparisons</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            {m.by_verification_status.length === 0 ? (
              <p className="text-xs text-slate-400">No verifications run yet.</p>
            ) : (
              m.by_verification_status.map((v) => (
                <div key={v.status} className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2">
                  <span className="font-medium capitalize text-slate-800">{v.status.replaceAll("_", " ")}</span>
                  <span className="font-semibold text-slate-900">{v.count} report(s)</span>
                </div>
              ))
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
