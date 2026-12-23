"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  Calculator,
  CheckCircle2,
  Plus,
  RotateCcw,
  Save,
  Trash2,
  X,
} from "lucide-react";
import { invoicesApi } from "@/services/api";
import type { InvoiceDetail, LineItem } from "@/types";
import {
  calcGrandTotal,
  calcLineTotal,
  calcSubtotal,
  decimalsEqual,
  diffDecimals,
  isValidDecimalInput,
  normalizeDecimalInput,
} from "@/utils/financial";
import { formatMoney } from "@/utils/format";
import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/input";

interface InvoiceEditorProps {
  invoice: InvoiceDetail;
  canEdit: boolean;
  canApprove: boolean;
  compact?: boolean;
  onSaved: (updated: InvoiceDetail) => void;
  onCancel?: () => void;
  onStaleInvoice?: () => void;
}

interface FormState {
  invoice_number: string;
  invoice_date: string;
  supplier_name: string;
  customer_name: string;
  subtotal: string;
  tax: string;
  discount: string;
  other_charges: string;
  total: string;
  currency: string;
  review_status: string;
  reason: string;
}

function buildInitialForm(inv: InvoiceDetail): FormState {
  const cur = inv.currency ?? "";
  return {
    invoice_number: inv.invoice_number ?? "",
    invoice_date: inv.invoice_date ?? "",
    supplier_name: inv.supplier_name ?? "",
    customer_name: inv.customer_name ?? "",
    subtotal: inv.subtotal != null ? normalizeDecimalInput(inv.subtotal, cur) : "",
    tax: inv.tax != null ? normalizeDecimalInput(inv.tax, cur) : "",
    discount: inv.discount != null ? normalizeDecimalInput(inv.discount, cur) : "",
    other_charges: inv.other_charges != null ? normalizeDecimalInput(inv.other_charges, cur) : "",
    total: inv.total != null ? normalizeDecimalInput(inv.total, cur) : "",
    currency: cur,
    review_status: inv.review_status,
    reason: "",
  };
}

function buildInitialLines(inv: InvoiceDetail): LineItem[] {
  const cur = inv.currency ?? "";
  return inv.line_items.map((li) => ({
    ...li,
    description: li.description ?? "",
    quantity: li.quantity != null ? String(li.quantity).replace(/\.?0+$/, (m) => (m.startsWith(".") ? "" : m)) : "",
    unit_price: li.unit_price != null ? normalizeDecimalInput(li.unit_price, cur) : "",
    tax: li.tax != null ? normalizeDecimalInput(li.tax, cur) : "",
    line_total: li.line_total != null ? normalizeDecimalInput(li.line_total, cur) : "",
  }));
}

export function InvoiceEditor({
  invoice,
  canEdit,
  canApprove,
  compact = false,
  onSaved,
  onCancel,
  onStaleInvoice,
}: InvoiceEditorProps) {
  const [form, setForm] = useState<FormState>(() => buildInitialForm(invoice));
  const [lineItems, setLineItems] = useState<LineItem[]>(() => buildInitialLines(invoice));
  const [subtotalOverride, setSubtotalOverride] = useState<boolean>(() => Boolean(invoice.subtotal_manual_override));
  const [totalOverride, setTotalOverride] = useState<boolean>(() => {
    const calcTot = calcGrandTotal(
      invoice.subtotal,
      invoice.tax,
      invoice.other_charges,
      invoice.discount,
      invoice.currency
    );
    return Boolean(invoice.total && calcTot && !decimalsEqual(invoice.total, calcTot, invoice.currency));
  });

  const [saving, setSaving] = useState(false);
  const submittingRef = useRef(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Reset editor state cleanly when invoice prop updates from server
  useEffect(() => {
    const nextForm = buildInitialForm(invoice);
    const nextLines = buildInitialLines(invoice);
    setForm(nextForm);
    setLineItems(nextLines);
    const calcSub = calcSubtotal(nextLines, nextForm.currency);
    setSubtotalOverride(
      Boolean(nextForm.subtotal && calcSub && !decimalsEqual(nextForm.subtotal, calcSub, nextForm.currency))
    );
    const calcTot = calcGrandTotal(
      nextForm.subtotal || calcSub,
      nextForm.tax,
      nextForm.other_charges,
      nextForm.discount,
      nextForm.currency
    );
    setTotalOverride(Boolean(nextForm.total && calcTot && !decimalsEqual(nextForm.total, calcTot, nextForm.currency)));
  }, [invoice]);

  const calculatedSubtotal = useMemo(() => calcSubtotal(lineItems, form.currency), [lineItems, form.currency]);
  const effectiveSubtotal = form.subtotal.trim() !== "" ? form.subtotal : calculatedSubtotal;
  const calculatedTotal = useMemo(
    () => calcGrandTotal(effectiveSubtotal, form.tax, form.other_charges, form.discount, form.currency),
    [effectiveSubtotal, form.tax, form.other_charges, form.discount, form.currency]
  );

  const subtotalDiff = useMemo(() => {
    if (!calculatedSubtotal || !form.subtotal.trim()) return null;
    if (decimalsEqual(form.subtotal, calculatedSubtotal, form.currency)) return null;
    return diffDecimals(form.subtotal, calculatedSubtotal, form.currency);
  }, [form.subtotal, calculatedSubtotal, form.currency]);

  const totalDiff = useMemo(() => {
    if (!calculatedTotal || !form.total.trim()) return null;
    if (decimalsEqual(form.total, calculatedTotal, form.currency)) return null;
    return diffDecimals(form.total, calculatedTotal, form.currency);
  }, [form.total, calculatedTotal, form.currency]);

  // Field-level validation errors
  const fieldErrors = useMemo(() => {
    const errs: Record<string, string> = {};
    for (const key of ["subtotal", "tax", "discount", "other_charges", "total"] as const) {
      if (!isValidDecimalInput(form[key])) {
        errs[key] = "Enter a valid decimal number";
      }
    }
    if (form.currency.trim() && !/^[A-Za-z]{3}$/.test(form.currency.trim())) {
      errs.currency = "Use 3-letter ISO code (e.g. USD, BDT)";
    }
    lineItems.forEach((li, idx) => {
      for (const col of ["quantity", "unit_price", "tax", "line_total"] as const) {
        if (!isValidDecimalInput(li[col])) {
          errs[`line_${idx}_${col}`] = "Invalid number";
        }
      }
    });
    return errs;
  }, [form, lineItems]);

  const hasValidationErrors = Object.keys(fieldErrors).length > 0;

  // Apply live recalculation cascade when line items change
  function applyLineItemsChange(nextLines: LineItem[]) {
    setLineItems(nextLines);
    const nextCalcSub = calcSubtotal(nextLines, form.currency);
    setForm((prev) => {
      const nextSub = !subtotalOverride && nextCalcSub !== null ? nextCalcSub : prev.subtotal;
      const baseSub = nextSub.trim() !== "" ? nextSub : nextCalcSub;
      const nextCalcTot = calcGrandTotal(baseSub, prev.tax, prev.other_charges, prev.discount, prev.currency);
      const nextTot = !totalOverride && nextCalcTot !== null ? nextCalcTot : prev.total;
      return { ...prev, subtotal: nextSub, total: nextTot };
    });
  }

  function handleLineFieldChange(idx: number, col: "description" | "quantity" | "unit_price" | "tax" | "line_total", val: string) {
    const nextLines = lineItems.map((item, i) => {
      if (i !== idx) return item;
      const updated = { ...item, [col]: val };
      if (col === "quantity" || col === "unit_price") {
        const computed = calcLineTotal(updated.quantity, updated.unit_price, form.currency);
        if (computed !== null) {
          updated.line_total = computed;
        }
      }
      return updated;
    });
    applyLineItemsChange(nextLines);
  }

  function handleAddLine() {
    const nextLines: LineItem[] = [
      ...lineItems,
      {
        line_number: lineItems.length + 1,
        description: "",
        quantity: "1",
        unit_price: "0.00",
        tax: "",
        line_total: "0.00",
      },
    ];
    applyLineItemsChange(nextLines);
  }

  function handleRemoveLine(idx: number) {
    const nextLines = lineItems
      .filter((_, i) => i !== idx)
      .map((li, i) => ({ ...li, line_number: i + 1 }));
    applyLineItemsChange(nextLines);
  }

  function handleSubtotalChange(val: string) {
    const isManual = Boolean(calculatedSubtotal && val.trim() !== "" && !decimalsEqual(val, calculatedSubtotal, form.currency));
    setSubtotalOverride(isManual);
    setForm((prev) => {
      const nextCalcTot = calcGrandTotal(val || calculatedSubtotal, prev.tax, prev.other_charges, prev.discount, prev.currency);
      const nextTot = !totalOverride && nextCalcTot !== null ? nextCalcTot : prev.total;
      return { ...prev, subtotal: val, total: nextTot };
    });
  }

  function handleSyncSubtotal() {
    if (calculatedSubtotal === null) return;
    setSubtotalOverride(false);
    setForm((prev) => {
      const nextCalcTot = calcGrandTotal(calculatedSubtotal, prev.tax, prev.other_charges, prev.discount, prev.currency);
      const nextTot = !totalOverride && nextCalcTot !== null ? nextCalcTot : prev.total;
      return { ...prev, subtotal: calculatedSubtotal, total: nextTot };
    });
  }

  function handleFinancialModifierChange(key: "tax" | "discount" | "other_charges", val: string) {
    setForm((prev) => {
      const updated = { ...prev, [key]: val };
      const baseSub = updated.subtotal.trim() !== "" ? updated.subtotal : calculatedSubtotal;
      const nextCalcTot = calcGrandTotal(baseSub, updated.tax, updated.other_charges, updated.discount, updated.currency);
      if (!totalOverride && nextCalcTot !== null) {
        updated.total = nextCalcTot;
      }
      return updated;
    });
  }

  function handleTotalChange(val: string) {
    const isManual = Boolean(calculatedTotal && val.trim() !== "" && !decimalsEqual(val, calculatedTotal, form.currency));
    setTotalOverride(isManual);
    setForm((prev) => ({ ...prev, total: val }));
  }

  function handleSyncTotal() {
    if (calculatedTotal === null) return;
    setTotalOverride(false);
    setForm((prev) => ({ ...prev, total: calculatedTotal }));
  }

  function handleDiscard() {
    const initialForm = buildInitialForm(invoice);
    const initialLines = buildInitialLines(invoice);
    setForm(initialForm);
    setLineItems(initialLines);
    const calcSub = calcSubtotal(initialLines, initialForm.currency);
    setSubtotalOverride(
      Boolean(initialForm.subtotal && calcSub && !decimalsEqual(initialForm.subtotal, calcSub, initialForm.currency))
    );
    const calcTot = calcGrandTotal(
      initialForm.subtotal || calcSub,
      initialForm.tax,
      initialForm.other_charges,
      initialForm.discount,
      initialForm.currency
    );
    setTotalOverride(
      Boolean(initialForm.total && calcTot && !decimalsEqual(initialForm.total, calcTot, initialForm.currency))
    );
    setError(null);
    setNotice(null);
    onCancel?.();
  }

  async function handleSave(overrideReviewStatus?: string) {
    if (!canEdit || submittingRef.current) return;
    if (hasValidationErrors) {
      setError("Please fix the highlighted invalid numeric or currency inputs before saving.");
      return;
    }
    submittingRef.current = true;
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await invoicesApi.update(invoice.id, {
        invoice_number: form.invoice_number.trim() || null,
        invoice_date: form.invoice_date.trim() || null,
        supplier_name: form.supplier_name.trim() || null,
        customer_name: form.customer_name.trim() || null,
        subtotal: form.subtotal.trim() || null,
        tax: form.tax.trim() || null,
        discount: form.discount.trim() || null,
        other_charges: form.other_charges.trim() || null,
        total: form.total.trim() || null,
        currency: form.currency.trim() ? form.currency.trim().toUpperCase() : null,
        review_status: overrideReviewStatus || form.review_status,
        line_items: lineItems.map((li, i) => ({
          id: li.id,
          line_number: i + 1,
          description: li.description?.trim() || null,
          quantity: li.quantity?.trim() || null,
          unit_price: li.unit_price?.trim() || null,
          tax: li.tax?.trim() || null,
          line_total: li.line_total?.trim() || null,
        })),
        reason: form.reason.trim() || undefined,
      });
      setNotice("Corrections saved to PostgreSQL and financial validation re-executed.");
      onSaved(updated);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to save corrections";
      if (msg.toLowerCase().includes("invoice not found") && onStaleInvoice) {
        setError("This invoice was replaced by a recent reprocess run. Reloading the latest extracted invoice...");
        onStaleInvoice();
      } else {
        setError(msg);
      }
    } finally {
      setSaving(false);
      submittingRef.current = false;
    }
  }

  const orig = (invoice.original_values || {}) as Record<string, string | null | undefined>;
  const cur = form.currency || invoice.currency || "USD";

  return (
    <div className="space-y-4">
      {/* Live Edit Mode Banner */}
      {canEdit && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-blue-200 bg-blue-50/80 px-3.5 py-2.5 text-xs text-blue-900">
          <div className="flex items-center gap-2 font-medium">
            <Calculator className="h-4 w-4 text-blue-600" />
            <span>
              <strong>Edit Mode Active</strong> — Exact Decimal live recalculation enabled. Original PDF &amp; OCR text remain untouched.
            </span>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <Button size="sm" variant="outline" onClick={handleDiscard} disabled={saving} className="h-7 bg-white text-xs">
              {onCancel ? <X className="h-3.5 w-3.5" /> : <RotateCcw className="h-3.5 w-3.5" />}
              {onCancel ? "Cancel" : "Discard Changes"}
            </Button>
            {canApprove && (
              <Button
                size="sm"
                onClick={() => handleSave("approved")}
                disabled={saving || hasValidationErrors}
                className="h-7 bg-emerald-600 text-xs text-white hover:bg-emerald-500"
              >
                <CheckCircle2 className="h-3.5 w-3.5" /> Save &amp; Approve
              </Button>
            )}
            <Button
              size="sm"
              onClick={() => handleSave()}
              disabled={saving || hasValidationErrors}
              className="h-7 bg-blue-600 text-xs text-white hover:bg-blue-500"
            >
              <Save className="h-3.5 w-3.5" /> {saving ? "Saving..." : "Save Corrections"}
            </Button>
          </div>
        </div>
      )}

      {notice && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-xs font-medium text-emerald-800">
          {notice}
        </div>
      )}
      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs font-medium text-red-700">
          {error}
        </div>
      )}

      {/* Live Financial Calculation Summary Bar */}
      <div className="rounded-xl border border-slate-200 bg-slate-900 p-3.5 text-white shadow-xs">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-300">
          <span className="inline-flex items-center gap-1.5 font-semibold uppercase tracking-wide text-blue-300">
            <Calculator className="h-3.5 w-3.5" /> Live Decimal Financial Summary
          </span>
          <span className="font-mono text-[10px] text-slate-400">
            Grand Total = Subtotal + Tax + Charges − Discount
          </span>
        </div>
        <div className={`grid gap-2 text-xs ${compact ? "grid-cols-2 sm:grid-cols-3" : "grid-cols-2 sm:grid-cols-5"}`}>
          <div className="rounded-lg bg-white/5 px-2.5 py-2">
            <div className="text-[10px] text-slate-400">Line Items Sum</div>
            <div className="mt-0.5 font-mono text-sm font-bold text-emerald-300">
              {calculatedSubtotal ? formatMoney(calculatedSubtotal, cur) : "—"}
            </div>
          </div>
          <div className="rounded-lg bg-white/5 px-2.5 py-2">
            <div className="flex items-center gap-1 text-[10px] text-slate-400">
              Subtotal
              {subtotalOverride && (
                <span className="rounded bg-amber-500/25 px-1 text-[9px] font-semibold text-amber-200">Manual</span>
              )}
            </div>
            <div className="mt-0.5 font-mono text-sm font-bold text-white">
              {form.subtotal ? formatMoney(form.subtotal, cur) : "—"}
            </div>
          </div>
          <div className="rounded-lg bg-white/5 px-2.5 py-2">
            <div className="text-[10px] text-slate-400">Tax / VAT</div>
            <div className="mt-0.5 font-mono text-sm font-semibold text-slate-100">
              {form.tax ? formatMoney(form.tax, cur) : formatMoney("0.00", cur)}
            </div>
          </div>
          <div className="rounded-lg bg-white/5 px-2.5 py-2">
            <div className="text-[10px] text-slate-400">Charges − Disc</div>
            <div className="mt-0.5 font-mono text-xs font-semibold text-slate-200">
              +{form.other_charges || "0.00"} / −{form.discount || "0.00"}
            </div>
          </div>
          <div className="rounded-lg border border-blue-400/30 bg-blue-500/20 px-2.5 py-2">
            <div className="flex items-center gap-1 text-[10px] text-blue-200">
              Grand Total
              {totalOverride && (
                <span className="rounded bg-amber-500/30 px-1 text-[9px] font-semibold text-amber-200">Manual</span>
              )}
            </div>
            <div className="mt-0.5 font-mono text-sm font-bold text-white">
              {form.total ? formatMoney(form.total, cur) : "—"}
            </div>
          </div>
        </div>
      </div>

      {/* Header Fields Grid */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        {(
          [
            ["invoice_number", "Invoice Number", "text"],
            ["invoice_date", "Invoice Date (YYYY-MM-DD)", "date"],
            ["supplier_name", "Supplier Name", "text"],
            ["customer_name", "Customer Name", "text"],
            ["currency", "Currency (ISO 4217)", "text"],
          ] as const
        ).map(([key, label, type]) => {
          const origVal = orig[key];
          const err = fieldErrors[key];
          const uncertain = invoice.uncertain_fields?.includes(key);
          return (
            <div
              key={key}
              className={`space-y-1 rounded-xl border p-2.5 ${
                err
                  ? "border-red-300 bg-red-50/50"
                  : uncertain
                    ? "border-amber-300 bg-amber-50/40"
                    : "border-slate-200/80 bg-slate-50/50"
              }`}
            >
              <div className="flex items-center justify-between text-[11px]">
                <label className="font-semibold text-slate-700">{label}</label>
                {uncertain && <span className="font-semibold text-amber-700">Uncertain</span>}
              </div>
              <Input
                aria-label={label}
                type={type}
                disabled={!canEdit}
                value={form[key]}
                onChange={(e) => setForm((f) => ({ ...f, [key]: e.target.value }))}
                className="h-8 bg-white text-xs"
              />
              {err && <p className="text-[10px] font-medium text-red-600">{err}</p>}
              <div className="text-[10px] text-slate-400">
                Original OCR: <span className="font-mono text-slate-600">{origVal ?? "null"}</span>
              </div>
            </div>
          );
        })}

        {/* Subtotal with Manual Override Detection */}
        <div
          className={`space-y-1 rounded-xl border p-2.5 ${
            fieldErrors.subtotal
              ? "border-red-300 bg-red-50/50"
              : subtotalOverride
                ? "border-amber-300 bg-amber-50/60"
                : "border-slate-200/80 bg-slate-50/50"
          }`}
        >
          <div className="flex items-center justify-between gap-1 text-[11px]">
            <label className="font-semibold text-slate-700">Subtotal</label>
            {subtotalOverride ? (
              <span className="inline-flex items-center gap-1 rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold text-amber-800">
                <AlertTriangle className="h-2.5 w-2.5" /> Manual Override
              </span>
            ) : (
              <span className="text-[10px] font-medium text-emerald-700">Auto-Synced</span>
            )}
          </div>
          <Input
            aria-label="Subtotal"
            type="text"
            inputMode="decimal"
            disabled={!canEdit}
            value={form.subtotal}
            onChange={(e) => handleSubtotalChange(e.target.value)}
            className="h-8 bg-white font-mono text-xs"
          />
          {fieldErrors.subtotal && <p className="text-[10px] font-medium text-red-600">{fieldErrors.subtotal}</p>}
          {subtotalDiff && calculatedSubtotal && (
            <div className="flex flex-wrap items-center justify-between gap-1 rounded bg-amber-100/70 px-2 py-1 text-[10px] text-amber-900">
              <span>
                Calc sum: <strong>{formatMoney(calculatedSubtotal, cur)}</strong> (diff: {subtotalDiff})
              </span>
              {canEdit && (
                <button
                  type="button"
                  onClick={handleSyncSubtotal}
                  className="font-semibold text-blue-700 underline hover:text-blue-900"
                >
                  Sync to {calculatedSubtotal}
                </button>
              )}
            </div>
          )}
          <div className="text-[10px] text-slate-400">
            Original OCR: <span className="font-mono text-slate-600">{orig.subtotal ?? "null"}</span>
          </div>
        </div>

        {/* Tax, Additional Charges, Discount */}
        {(
          [
            ["tax", "Tax / VAT"],
            ["other_charges", "Additional Charges"],
            ["discount", "Discount"],
          ] as const
        ).map(([key, label]) => (
          <div
            key={key}
            className={`space-y-1 rounded-xl border p-2.5 ${
              fieldErrors[key] ? "border-red-300 bg-red-50/50" : "border-slate-200/80 bg-slate-50/50"
            }`}
          >
            <label className="text-[11px] font-semibold text-slate-700">{label}</label>
            <Input
              aria-label={label}
              type="text"
              inputMode="decimal"
              disabled={!canEdit}
              value={form[key]}
              onChange={(e) => handleFinancialModifierChange(key, e.target.value)}
              className="h-8 bg-white font-mono text-xs"
            />
            {fieldErrors[key] && <p className="text-[10px] font-medium text-red-600">{fieldErrors[key]}</p>}
            <div className="text-[10px] text-slate-400">
              Original OCR: <span className="font-mono text-slate-600">{orig[key] ?? "null"}</span>
            </div>
          </div>
        ))}

        {/* Grand Total */}
        <div
          className={`space-y-1 rounded-xl border p-2.5 ${
            fieldErrors.total
              ? "border-red-300 bg-red-50/50"
              : totalOverride
                ? "border-amber-300 bg-amber-50/60"
                : "border-blue-200 bg-blue-50/40"
          }`}
        >
          <div className="flex items-center justify-between text-[11px]">
            <label className="font-semibold text-slate-800">Grand Total</label>
            {totalOverride ? (
              <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold text-amber-800">
                Manual Override
              </span>
            ) : (
              <span className="text-[10px] font-medium text-emerald-700">Auto-Calculated</span>
            )}
          </div>
          <Input
            aria-label="Grand Total"
            type="text"
            inputMode="decimal"
            disabled={!canEdit}
            value={form.total}
            onChange={(e) => handleTotalChange(e.target.value)}
            className="h-8 bg-white font-mono text-xs font-bold"
          />
          {fieldErrors.total && <p className="text-[10px] font-medium text-red-600">{fieldErrors.total}</p>}
          {totalDiff && calculatedTotal && (
            <div className="flex flex-wrap items-center justify-between gap-1 rounded bg-amber-100/70 px-2 py-1 text-[10px] text-amber-900">
              <span>
                Expected: <strong>{formatMoney(calculatedTotal, cur)}</strong> (diff: {totalDiff})
              </span>
              {canEdit && (
                <button
                  type="button"
                  onClick={handleSyncTotal}
                  className="font-semibold text-blue-700 underline hover:text-blue-900"
                >
                  Sync to {calculatedTotal}
                </button>
              )}
            </div>
          )}
          <div className="text-[10px] text-slate-400">
            Original OCR: <span className="font-mono text-slate-600">{orig.total ?? "null"}</span>
          </div>
        </div>

        {/* Review Status & Correction Reason */}
        <div className="space-y-1 rounded-xl border border-slate-200/80 bg-slate-50/50 p-2.5">
          <label className="text-[11px] font-semibold text-slate-700">Review Status</label>
          <Select
            disabled={!canEdit}
            className="h-8 w-full bg-white text-xs"
            value={form.review_status}
            onChange={(e) => setForm((f) => ({ ...f, review_status: e.target.value }))}
          >
            <option value="pending">Pending</option>
            <option value="needs_review">Needs Review</option>
            <option value="approved" disabled={!canApprove}>
              Approved {!canApprove ? "(Finance Manager / Admin)" : ""}
            </option>
            <option value="rejected" disabled={!canApprove}>
              Rejected {!canApprove ? "(Finance Manager / Admin)" : ""}
            </option>
          </Select>
        </div>

        <div className="space-y-1 rounded-xl border border-slate-200/80 bg-slate-50/50 p-2.5">
          <label className="text-[11px] font-semibold text-slate-700">Correction Reason (Audit Note)</label>
          <Input
            aria-label="Correction Reason (Audit Note)"
            disabled={!canEdit}
            placeholder="e.g. Verified against original scanned invoice"
            value={form.reason}
            onChange={(e) => setForm((f) => ({ ...f, reason: e.target.value }))}
            className="h-8 bg-white text-xs"
          />
        </div>
      </div>

      {/* Line Items Editor */}
      <div className="space-y-2 border-t border-slate-200 pt-3">
        <div className="flex items-center justify-between">
          <div>
            <h4 className="text-xs font-bold text-slate-900">Line Items ({lineItems.length})</h4>
            <p className="text-[11px] text-slate-500">
              Line total recalculates automatically as <code className="rounded bg-slate-100 px-1">quantity × unit_price</code>
            </p>
          </div>
          {canEdit && (
            <Button size="sm" variant="outline" onClick={handleAddLine} className="h-7 text-xs">
              <Plus className="h-3.5 w-3.5" /> Add Line
            </Button>
          )}
        </div>

        <div className="overflow-x-auto rounded-xl border border-slate-200">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-[11px] text-slate-500">
              <tr>
                <th className="px-2 py-2">#</th>
                <th className="min-w-[140px] px-2 py-2">Description</th>
                <th className="w-20 px-2 py-2">Qty</th>
                <th className="w-24 px-2 py-2">Unit Price</th>
                <th className="w-24 px-2 py-2">Line Total</th>
                {canEdit && <th className="w-9 px-1 py-2" />}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {lineItems.length === 0 ? (
                <tr>
                  <td colSpan={canEdit ? 6 : 5} className="py-5 text-center text-slate-400">
                    No line items. Click &ldquo;Add Line&rdquo; to insert an item.
                  </td>
                </tr>
              ) : (
                lineItems.map((li, idx) => {
                  const expectedLt = calcLineTotal(li.quantity, li.unit_price, cur);
                  const ltMismatch = Boolean(
                    expectedLt && li.line_total && !decimalsEqual(expectedLt, li.line_total, cur)
                  );
                  return (
                    <tr key={li.id ?? `new-${idx}`} className={ltMismatch ? "bg-amber-50/40" : ""}>
                      <td className="px-2 py-1.5 font-mono text-[11px] text-slate-400">{idx + 1}</td>
                      <td className="p-1">
                        <Input
                          disabled={!canEdit}
                          placeholder="Item description"
                          className="h-8 text-xs"
                          value={li.description ?? ""}
                          onChange={(e) => handleLineFieldChange(idx, "description", e.target.value)}
                        />
                      </td>
                      <td className="p-1">
                        <Input
                          disabled={!canEdit}
                          inputMode="decimal"
                          className={`h-8 font-mono text-xs ${fieldErrors[`line_${idx}_quantity`] ? "border-red-400" : ""}`}
                          value={li.quantity ?? ""}
                          onChange={(e) => handleLineFieldChange(idx, "quantity", e.target.value)}
                        />
                      </td>
                      <td className="p-1">
                        <Input
                          disabled={!canEdit}
                          inputMode="decimal"
                          className={`h-8 font-mono text-xs ${fieldErrors[`line_${idx}_unit_price`] ? "border-red-400" : ""}`}
                          value={li.unit_price ?? ""}
                          onChange={(e) => handleLineFieldChange(idx, "unit_price", e.target.value)}
                        />
                      </td>
                      <td className="p-1">
                        <Input
                          disabled={!canEdit}
                          inputMode="decimal"
                          className={`h-8 font-mono text-xs font-semibold ${
                            fieldErrors[`line_${idx}_line_total`]
                              ? "border-red-400"
                              : ltMismatch
                                ? "border-amber-400 bg-amber-50"
                                : ""
                          }`}
                          value={li.line_total ?? ""}
                          onChange={(e) => handleLineFieldChange(idx, "line_total", e.target.value)}
                        />
                      </td>
                      {canEdit && (
                        <td className="p-1 text-center">
                          <button
                            type="button"
                            title="Remove line item"
                            className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600"
                            onClick={() => handleRemoveLine(idx)}
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </td>
                      )}
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
