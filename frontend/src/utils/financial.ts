/**
 * Exact fixed-point Decimal financial calculator using BigInt arithmetic.
 *
 * Guarantees zero IEEE-754 floating-point drift (e.g. 0.1 + 0.2 === 0.30,
 * 19.99 * 3 === 59.97) and mirrors backend `app/utils/financial_calc.py`
 * (`Decimal` + `ROUND_HALF_UP` with ISO 4217 currency precision).
 */

import type { LineItem } from "@/types";

const CURRENCY_DECIMALS: Record<string, number> = {
  JPY: 0,
  KRW: 0,
  VND: 0,
  IDR: 0,
  KWD: 3,
  BHD: 3,
  OMR: 3,
};

const STRICT_DECIMAL_RE = /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$/;

export function currencyDecimals(currency?: string | null): number {
  const code = (currency || "").trim().toUpperCase();
  return code in CURRENCY_DECIMALS ? CURRENCY_DECIMALS[code] : 2;
}

function pow10(n: number): bigint {
  let result = 1n;
  for (let i = 0; i < n; i++) result *= 10n;
  return result;
}

/**
 * Parse a strict decimal string (allowing optional surrounding whitespace and commas as thousands sep)
 * into an arbitrary-precision `(value: bigint, scale: number)` pair representing `value / 10^scale`.
 */
export function parseRawDecimal(raw: string | number | null | undefined): { value: bigint; scale: number } | null {
  if (raw === null || raw === undefined) return null;
  const trimmed = String(raw).trim();
  if (!trimmed) return null;
  const cleaned = trimmed.replace(/,/g, "");
  if (!STRICT_DECIMAL_RE.test(cleaned)) return null;

  const negative = cleaned.startsWith("-");
  const unsigned = cleaned.replace(/^[+-]/, "");
  const [intPartRaw, fracPart = ""] = unsigned.split(".");
  const intPart = intPartRaw || "0";
  const digits = `${intPart}${fracPart}`;
  if (!/^\d+$/.test(digits)) return null;

  const big = BigInt(digits);
  return { value: negative && big !== 0n ? -big : big, scale: fracPart.length };
}

export function isValidDecimalInput(raw: string | null | undefined): boolean {
  if (raw === null || raw === undefined || raw.trim() === "") return true;
  return parseRawDecimal(raw) !== null;
}

/** Round `value / 10^fromScale` to `toScale` using standard ROUND_HALF_UP (matches Python Decimal). */
function rescaleHalfUp(value: bigint, fromScale: number, toScale: number): bigint {
  if (fromScale === toScale) return value;
  if (fromScale < toScale) {
    return value * pow10(toScale - fromScale);
  }
  const diff = fromScale - toScale;
  const divisor = pow10(diff);
  const half = divisor / 2n;
  const negative = value < 0n;
  const absVal = negative ? -value : value;
  const q = absVal / divisor;
  const r = absVal % divisor;
  const rounded = r >= half ? q + 1n : q;
  return negative && rounded !== 0n ? -rounded : rounded;
}

export function formatScaled(scaled: bigint, places: number): string {
  const negative = scaled < 0n;
  const absVal = negative ? -scaled : scaled;
  if (places === 0) {
    return `${negative ? "-" : ""}${absVal.toString()}`;
  }
  const digits = absVal.toString().padStart(places + 1, "0");
  const intPart = digits.slice(0, -places);
  const fracPart = digits.slice(-places);
  return `${negative ? "-" : ""}${intPart}.${fracPart}`;
}

export function normalizeDecimalInput(raw: string | null | undefined, currency?: string | null): string {
  const parsed = parseRawDecimal(raw);
  if (!parsed) return "";
  const places = currencyDecimals(currency);
  return formatScaled(rescaleHalfUp(parsed.value, parsed.scale, places), places);
}

/** Compute exact `quantity × unit_price` rounded to currency precision (ROUND_HALF_UP). */
export function calcLineTotal(
  quantity: string | null | undefined,
  unitPrice: string | null | undefined,
  currency?: string | null
): string | null {
  const q = parseRawDecimal(quantity);
  const p = parseRawDecimal(unitPrice);
  if (!q || !p) return null;
  const places = currencyDecimals(currency);
  const product = q.value * p.value;
  const scaled = rescaleHalfUp(product, q.scale + p.scale, places);
  return formatScaled(scaled, places);
}

/** Sum all valid line item totals (falling back to qty × unit_price if line_total is empty). */
export function calcSubtotal(lineItems: LineItem[], currency?: string | null): string | null {
  const places = currencyDecimals(currency);
  let sum = 0n;
  let count = 0;
  for (const li of lineItems) {
    let parsed = parseRawDecimal(li.line_total);
    if (!parsed) {
      const computed = calcLineTotal(li.quantity, li.unit_price, currency);
      parsed = parseRawDecimal(computed);
    }
    if (parsed) {
      sum += rescaleHalfUp(parsed.value, parsed.scale, places);
      count += 1;
    }
  }
  if (count === 0) return null;
  return formatScaled(sum, places);
}

/** Compute exact `subtotal + tax + other_charges - abs(discount)` rounded to currency precision. */
export function calcGrandTotal(
  subtotal: string | null | undefined,
  tax: string | null | undefined,
  otherCharges: string | null | undefined,
  discount: string | null | undefined,
  currency?: string | null
): string | null {
  const sub = parseRawDecimal(subtotal);
  if (!sub) return null;
  const places = currencyDecimals(currency);
  let total = rescaleHalfUp(sub.value, sub.scale, places);

  const tx = parseRawDecimal(tax);
  if (tx) total += rescaleHalfUp(tx.value, tx.scale, places);

  const chg = parseRawDecimal(otherCharges);
  if (chg) total += rescaleHalfUp(chg.value, chg.scale, places);

  const disc = parseRawDecimal(discount);
  if (disc) {
    const absDisc = disc.value < 0n ? -disc.value : disc.value;
    total -= rescaleHalfUp(absDisc, disc.scale, places);
  }
  return formatScaled(total, places);
}

export function diffDecimals(
  a: string | null | undefined,
  b: string | null | undefined,
  currency?: string | null
): string | null {
  const pa = parseRawDecimal(a);
  const pb = parseRawDecimal(b);
  if (!pa || !pb) return null;
  const places = currencyDecimals(currency);
  const sa = rescaleHalfUp(pa.value, pa.scale, places);
  const sb = rescaleHalfUp(pb.value, pb.scale, places);
  return formatScaled(sa - sb, places);
}

export function decimalsEqual(
  a: string | null | undefined,
  b: string | null | undefined,
  currency?: string | null
): boolean {
  const pa = parseRawDecimal(a);
  const pb = parseRawDecimal(b);
  if (!pa || !pb) return false;
  const places = currencyDecimals(currency);
  const sa = rescaleHalfUp(pa.value, pa.scale, places);
  const sb = rescaleHalfUp(pb.value, pb.scale, places);
  return sa === sb;
}
