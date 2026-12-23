"""Cross-document verification engine (pure, deterministic).

Supports PDF-to-PDF, PDF-to-Excel, PDF-to-CSV, Excel-to-Excel, CSV-to-Excel, Excel-to-CSV,
and CSV-to-CSV reconciliation with:
- Exact & normalized invoice identifier matching (preserving original display identifiers)
- Duplicate invoice identifier handling (multi-occurrence pairing without merging unrelated records)
- Full field-by-field Decimal reconciliation (including discount, other_charges, and line items)
- Strict currency mismatch guard (no cross-currency monetary equality without explicit conversion policy)
- Canonical summary counts reconciled 1-to-1 with `scope == "record"` detail rows
- Explicit Match / Mismatch / Missing / Partial Match / Error / Manual Review / Uncertain statuses
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Callable

from rapidfuzz import fuzz

from app.core.config import settings
from app.utils.normalization import (
    CURRENCY_DECIMALS,
    amounts_equal,
    decimal_to_str,
    normalize_invoice_number,
    normalize_name,
)

MATCH = "match"
MISMATCH = "mismatch"
MISSING = "missing"
PARTIAL_MATCH = "partial_match"
ERROR = "error"
UNCERTAIN = "uncertain"
REVIEW = "requires_manual_review"


@dataclass
class LineView:
    description: str | None = None
    quantity: Decimal | None = None
    unit_price: Decimal | None = None
    tax: Decimal | None = None
    line_total: Decimal | None = None


@dataclass
class RecordView:
    id: int | None
    invoice_number: str | None = None
    invoice_date: date | None = None
    supplier_name: str | None = None
    customer_name: str | None = None
    subtotal: Decimal | None = None
    tax: Decimal | None = None
    discount: Decimal | None = None
    other_charges: Decimal | None = None
    total: Decimal | None = None
    currency: str | None = None
    line_items: list[LineView] = field(default_factory=list)
    reference: str | None = None

    @property
    def key(self) -> str:
        raw = (self.invoice_number or "").strip()
        return raw or self.reference or f"record-{self.id}"

    def as_dict(self) -> dict:
        return {
            "invoice_number": self.invoice_number,
            "invoice_date": self.invoice_date.isoformat() if self.invoice_date else None,
            "supplier_name": self.supplier_name,
            "customer_name": self.customer_name,
            "subtotal": decimal_to_str(self.subtotal),
            "tax": decimal_to_str(self.tax),
            "discount": decimal_to_str(self.discount),
            "other_charges": decimal_to_str(self.other_charges),
            "total": decimal_to_str(self.total),
            "currency": self.currency,
        }


@dataclass
class Comparison:
    record_key: str
    source_id: int | None
    target_id: int | None
    scope: str  # record | field | line_item
    field_name: str
    source_value: str | None
    target_value: str | None
    status: str
    difference: str | None = None
    similarity: float | None = None
    note: str | None = None


@dataclass
class VerificationConfig:
    abs_tolerance: Decimal = field(default_factory=lambda: Decimal(str(settings.AMOUNT_TOLERANCE_ABS)))
    pct_tolerance: Decimal = field(default_factory=lambda: Decimal(str(settings.AMOUNT_TOLERANCE_PCT)))
    name_match: float = field(default_factory=lambda: settings.NAME_MATCH_THRESHOLD)
    name_uncertain: float = field(default_factory=lambda: settings.NAME_UNCERTAIN_THRESHOLD)
    date_tolerance_days: int = field(default_factory=lambda: settings.DATE_MATCH_TOLERANCE_DAYS)
    report_target_only: bool = True

    def tol(self, currency: str | None) -> Decimal:
        places = CURRENCY_DECIMALS.get((currency or "").upper(), 2)
        return max(self.abs_tolerance, Decimal(1).scaleb(-places))


@dataclass
class VerificationOutcome:
    comparisons: list[Comparison]
    status: str
    match_score: float | None
    summary: dict


AIResolver = Callable[[RecordView, list[RecordView]], tuple[int | None, float, str]]


def _str(v) -> str | None:
    if v is None:
        return None
    if isinstance(v, Decimal):
        return decimal_to_str(v)
    if isinstance(v, date):
        return v.isoformat()
    return str(v)


def name_similarity(a: str | None, b: str | None) -> float:
    na, nb = normalize_name(a), normalize_name(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 100.0
    return float(max(fuzz.token_set_ratio(na, nb), fuzz.ratio(na, nb)))


def number_similarity(a: str | None, b: str | None) -> float:
    na, nb = normalize_invoice_number(a), normalize_invoice_number(b)
    if not na or not nb:
        return 0.0
    return 100.0 if na == nb else float(fuzz.ratio(na, nb))


def _pair_affinity(src: RecordView, tgt: RecordView, tol: Decimal) -> tuple[int, float, int]:
    """Deterministic tie-breaker when duplicate invoice identifiers exist."""
    same_currency = 1 if (src.currency and tgt.currency and src.currency.upper() == tgt.currency.upper()) else 0
    amount_ok = 1 if (
        same_currency
        and src.total is not None
        and tgt.total is not None
        and amounts_equal(src.total, tgt.total, abs_tol=tol)
    ) else 0
    sup_sim = name_similarity(src.supplier_name, tgt.supplier_name) if src.supplier_name and tgt.supplier_name else 0.0
    same_date = 1 if (src.invoice_date and tgt.invoice_date and src.invoice_date == tgt.invoice_date) else 0
    return (amount_ok, sup_sim, same_date)


class VerificationEngine:
    def __init__(self, config: VerificationConfig | None = None, ai_resolver: AIResolver | None = None):
        self.cfg = config or VerificationConfig()
        self.ai_resolver = ai_resolver

    # ---------------- field comparisons ----------------
    def compare_fields(self, src: RecordView, tgt: RecordView) -> list[Comparison]:
        out: list[Comparison] = []
        key = src.key

        def add(field_name, sv, tv, status, difference=None, similarity=None, note=None, scope="field"):
            out.append(
                Comparison(key, src.id, tgt.id, scope, field_name, _str(sv), _str(tv), status, difference, similarity, note)
            )

        # 1. Invoice number (preserve original display strings, match via normalized identifiers)
        sv, tv = (src.invoice_number or "").strip() or None, (tgt.invoice_number or "").strip() or None
        if sv or tv:
            if not sv or not tv:
                add("invoice_number", sv, tv, MISSING)
            else:
                sim = number_similarity(sv, tv)
                add(
                    "invoice_number",
                    sv,
                    tv,
                    MATCH if sim == 100 else (UNCERTAIN if sim >= 85 else MISMATCH),
                    similarity=round(sim, 1),
                )

        # 2. Invoice date
        sv, tv = src.invoice_date, tgt.invoice_date
        if sv or tv:
            if not sv or not tv:
                add("invoice_date", sv, tv, MISSING)
            else:
                delta = abs((sv - tv).days)
                if delta <= self.cfg.date_tolerance_days:
                    add("invoice_date", sv, tv, MATCH, difference=f"{delta}d" if delta else None)
                elif sv.day <= 12 and sv.month <= 12 and date(sv.year, sv.day, sv.month) == tv:
                    add("invoice_date", sv, tv, UNCERTAIN, difference=f"{delta}d", note="Day/month order may be swapped")
                else:
                    add("invoice_date", sv, tv, MISMATCH, difference=f"{delta}d")

        # 3. Supplier & Customer names
        for fname in ("supplier_name", "customer_name"):
            sv, tv = getattr(src, fname), getattr(tgt, fname)
            if not sv and not tv:
                continue
            if not sv or not tv:
                add(fname, sv, tv, MISSING)
                continue
            sim = name_similarity(sv, tv)
            status = MATCH if sim >= self.cfg.name_match else (UNCERTAIN if sim >= self.cfg.name_uncertain else MISMATCH)
            add(fname, sv, tv, status, similarity=round(sim, 1))

        # 4. Currency (checked BEFORE monetary amounts so cross-currency values are never blindly matched)
        src_cur = src.currency.strip().upper() if src.currency else None
        tgt_cur = tgt.currency.strip().upper() if tgt.currency else None
        currency_mismatch = False
        if src_cur or tgt_cur:
            if not src_cur or not tgt_cur:
                add("currency", src_cur, tgt_cur, MISSING)
            elif src_cur == tgt_cur:
                add("currency", src_cur, tgt_cur, MATCH)
            else:
                currency_mismatch = True
                add(
                    "currency",
                    src_cur,
                    tgt_cur,
                    MISMATCH,
                    note=f"Currency mismatch ({src_cur} vs {tgt_cur}) — no conversion policy configured",
                )

        # 5. Monetary header fields (subtotal, tax, other_charges, discount, total)
        currency = src_cur or tgt_cur
        tol = self.cfg.tol(currency)
        for fname in ("subtotal", "tax", "other_charges", "discount", "total"):
            sv, tv = getattr(src, fname), getattr(tgt, fname)
            # Treat explicit 0.00 vs None on optional modifiers (other_charges/discount) cleanly when both zero-equivalent
            if fname in ("other_charges", "discount"):
                if (sv is None or sv == 0) and (tv is None or tv == 0):
                    continue
                sv = sv if sv is not None else Decimal("0")
                tv = tv if tv is not None else Decimal("0")
            if sv is None and tv is None:
                continue
            if sv is None or tv is None:
                add(fname, sv, tv, MISSING)
                continue
            if currency_mismatch:
                add(
                    fname,
                    sv,
                    tv,
                    MISMATCH,
                    difference=None,
                    note=f"Cannot compare monetary values across different currencies ({src_cur} vs {tgt_cur}) without a conversion policy",
                )
                continue
            ok = amounts_equal(sv, tv, abs_tol=tol, pct_tol=self.cfg.pct_tolerance)
            add(fname, sv, tv, MATCH if ok else MISMATCH, difference=None if sv == tv else decimal_to_str(tv - sv))

        # 6. Line items
        out.extend(self.compare_line_items(src, tgt, currency_mismatch=currency_mismatch, src_cur=src_cur, tgt_cur=tgt_cur))
        return out

    def compare_line_items(
        self,
        src: RecordView,
        tgt: RecordView,
        *,
        currency_mismatch: bool = False,
        src_cur: str | None = None,
        tgt_cur: str | None = None,
    ) -> list[Comparison]:
        if not src.line_items and not tgt.line_items:
            return []
        if not src.line_items or not tgt.line_items:
            # Ledger exports frequently omit line-level rows; mark informational UNCERTAIN on line scope.
            return [
                Comparison(
                    src.key,
                    src.id,
                    tgt.id,
                    "line_item",
                    "line_items",
                    str(len(src.line_items)),
                    str(len(tgt.line_items)),
                    UNCERTAIN,
                    note="Line item detail available on one side only",
                )
            ]
        out: list[Comparison] = []
        tol = self.cfg.tol(src_cur or tgt_cur)
        remaining = list(range(len(tgt.line_items)))
        for i, sl in enumerate(src.line_items, start=1):
            best_j, best_score = None, 0.0
            for j in remaining:
                tl = tgt.line_items[j]
                score = name_similarity(sl.description, tl.description) if sl.description and tl.description else 0.0
                if (
                    not currency_mismatch
                    and sl.line_total is not None
                    and tl.line_total is not None
                    and amounts_equal(sl.line_total, tl.line_total, abs_tol=tol)
                ):
                    score += 25
                if score > best_score:
                    best_j, best_score = j, score
            label = f"line {i}: {(sl.description or '')[:60]}"
            if best_j is None or best_score < 60:
                out.append(
                    Comparison(
                        src.key,
                        src.id,
                        tgt.id,
                        "line_item",
                        label,
                        _str(sl.line_total),
                        None,
                        MISSING,
                        note="No matching line item in target",
                    )
                )
                continue
            remaining.remove(best_j)
            tl = tgt.line_items[best_j]
            statuses = []
            diffs = []
            if currency_mismatch:
                statuses.append(False)
                diffs.append(f"currency mismatch ({src_cur} vs {tgt_cur})")
            else:
                for fname in ("quantity", "unit_price", "line_total"):
                    a, b = getattr(sl, fname), getattr(tl, fname)
                    if a is None and b is None:
                        continue
                    if a is None or b is None:
                        statuses.append(False)
                        diffs.append(f"{fname}: {_str(a)} vs {_str(b)}")
                        continue
                    ok = amounts_equal(a, b, abs_tol=tol if fname != "quantity" else Decimal("0.0001"))
                    statuses.append(ok)
                    if not ok:
                        diffs.append(f"{fname}: {decimal_to_str(a)} vs {decimal_to_str(b)}")
            status = MATCH if statuses and all(statuses) else (MISMATCH if statuses else UNCERTAIN)
            out.append(
                Comparison(
                    src.key,
                    src.id,
                    tgt.id,
                    "line_item",
                    label,
                    _str(sl.line_total),
                    _str(tl.line_total),
                    status,
                    similarity=round(min(best_score, 100.0), 1),
                    note="; ".join(diffs) or None,
                )
            )
        for j in remaining:
            tl = tgt.line_items[j]
            out.append(
                Comparison(
                    src.key,
                    src.id,
                    tgt.id,
                    "line_item",
                    f"target line: {(tl.description or '')[:60]}",
                    None,
                    _str(tl.line_total),
                    MISSING,
                    note="Line item present only in target",
                )
            )
        return out

    # ---------------- record matching ----------------
    def match(
        self, sources: list[RecordView], targets: list[RecordView]
    ) -> list[tuple[RecordView, RecordView | None, str, float, str | None]]:
        """Return (source, target|None, method, confidence, note) for each source record."""
        results = []
        used: set[int] = set()
        src_num_counts = Counter(n for s in sources if (n := normalize_invoice_number(s.invoice_number)))
        tgt_num_counts = Counter(n for t in targets if (n := normalize_invoice_number(t.invoice_number)))

        by_number: dict[str, list[int]] = {}
        for j, t in enumerate(targets):
            n = normalize_invoice_number(t.invoice_number)
            if n:
                by_number.setdefault(n, []).append(j)

        src_by_number: dict[str, list[int]] = {}
        for i, s in enumerate(sources):
            n = normalize_invoice_number(s.invoice_number)
            if n:
                src_by_number.setdefault(n, []).append(i)

        # Optimal affinity-ranked pairing inside each normalized invoice-number bucket so
        # duplicate invoice identifiers pair with their true counterpart rather than first-come order.
        exact_pairs: dict[int, int] = {}
        for n, src_indices in src_by_number.items():
            tgt_indices = by_number.get(n)
            if not tgt_indices:
                continue
            scored = []
            for si in src_indices:
                tol = self.cfg.tol(sources[si].currency)
                for tj in tgt_indices:
                    scored.append((_pair_affinity(sources[si], targets[tj], tol), -si, -tj, si, tj))
            scored.sort(reverse=True)
            used_src: set[int] = set()
            for _aff, _nsi, _ntj, si, tj in scored:
                if si in used_src or tj in used:
                    continue
                used_src.add(si)
                used.add(tj)
                exact_pairs[si] = tj

        pending: list[RecordView] = []
        for i, s in enumerate(sources):
            n = normalize_invoice_number(s.invoice_number)
            if i in exact_pairs:
                j = exact_pairs[i]
                dup_notes = []
                if n and src_num_counts[n] > 1:
                    dup_notes.append(f"duplicate invoice identifier in source ({src_num_counts[n]} occurrences)")
                if n and tgt_num_counts[n] > 1:
                    dup_notes.append(f"duplicate invoice identifier in target ({tgt_num_counts[n]} occurrences)")
                results.append((s, targets[j], "invoice_number", 1.0, "; ".join(dup_notes) or None))
            else:
                pending.append(s)

        for s in pending:
            s_norm = normalize_invoice_number(s.invoice_number)
            tol = self.cfg.tol(s.currency)
            # If this source record is an extra duplicate whose identifier existed in target already,
            # do not fuzzy-merge it into an unrelated record — report it cleanly as missing in target.
            if s_norm and tgt_num_counts.get(s_norm, 0) > 0:
                results.append(
                    (
                        s,
                        None,
                        "duplicate_surplus",
                        0.0,
                        f"Duplicate invoice identifier in source ({src_num_counts[s_norm]} occurrences) — no extra matching record in target",
                    )
                )
                continue

            # Fuzzy invoice number (e.g. OCR typo INV-1001 vs INV-100I) corroborated by supplier or amount
            fuzzy = []
            for j, t in enumerate(targets):
                if j in used:
                    continue
                sim = number_similarity(s.invoice_number, t.invoice_number)
                corroborated = (
                    s.supplier_name and name_similarity(s.supplier_name, t.supplier_name) >= self.cfg.name_uncertain
                ) or (
                    s.total is not None
                    and t.total is not None
                    and (not s.currency or not t.currency or s.currency.upper() == t.currency.upper())
                    and amounts_equal(s.total, t.total, abs_tol=tol)
                )
                if sim >= 85 and corroborated:
                    fuzzy.append((sim, j))
            if fuzzy:
                fuzzy.sort(reverse=True)
                j = fuzzy[0][1]
                used.add(j)
                results.append(
                    (s, targets[j], "fuzzy_invoice_number", fuzzy[0][0] / 100.0, "Invoice numbers differ slightly")
                )
                continue

            # Fallback supplier + amount (+ date) ONLY when at least one side lacks an invoice number
            # (never wrongly merge two records that have distinct, unrelated invoice numbers!)
            cands = []
            for j, t in enumerate(targets):
                if j in used or s.total is None or t.total is None:
                    continue
                t_norm = normalize_invoice_number(t.invoice_number)
                if s_norm and t_norm and s_norm != t_norm:
                    continue
                if s.currency and t.currency and s.currency.upper() != t.currency.upper():
                    continue
                if not amounts_equal(s.total, t.total, abs_tol=tol):
                    continue
                sup = name_similarity(s.supplier_name, t.supplier_name) if s.supplier_name and t.supplier_name else 0
                same_date = s.invoice_date is not None and s.invoice_date == t.invoice_date
                if sup >= self.cfg.name_uncertain or same_date:
                    cands.append(j)
            if len(cands) == 1:
                used.add(cands[0])
                results.append(
                    (s, targets[cands[0]], "amount_supplier_date", 0.6, "Matched without invoice number; verify manually")
                )
            elif len(cands) > 1 and self.ai_resolver is not None:
                idx, conf, reason = self.ai_resolver(s, [targets[j] for j in cands])
                if idx is not None:
                    j = cands[idx]
                    used.add(j)
                    results.append((s, targets[j], "ai_assisted", conf, f"AI-assisted match: {reason}"))
                else:
                    results.append((s, None, "ambiguous", 0.0, f"{len(cands)} ambiguous candidates; AI could not decide"))
            elif len(cands) > 1:
                refs = ", ".join(targets[j].key for j in cands[:5])
                results.append((s, None, "ambiguous", 0.0, f"Ambiguous candidates: {refs}"))
            else:
                results.append((s, None, "none", 0.0, None))

        self._unused = [t for j, t in enumerate(targets) if j not in used]
        self._src_num_counts = src_num_counts
        self._tgt_num_counts = tgt_num_counts
        return results

    # ---------------- full verification ----------------
    def verify(self, sources: list[RecordView], targets: list[RecordView]) -> VerificationOutcome:
        if not sources and not targets:
            return VerificationOutcome(
                [],
                ERROR,
                None,
                {
                    "error": "No extracted invoice records found in either the source or target document.",
                    "total_records": 0,
                    "records": 0,
                    "matched_count": 0,
                    "matched_records": 0,
                    "mismatched_count": 0,
                    "mismatched_records": 0,
                    "missing_count": 0,
                    "missing_records": 0,
                    "missing_in_target": 0,
                    "missing_in_source": 0,
                    "target_only": 0,
                    "requires_review": 0,
                    "score_basis": "field",
                    "record_match_score": 0.0,
                },
            )
        if not sources:
            return VerificationOutcome(
                [],
                ERROR,
                0.0,
                {
                    "error": "No extracted invoice records found in the source document; comparison could not be completed.",
                    "total_records": 0,
                    "records": 0,
                    "matched_count": 0,
                    "matched_records": 0,
                    "mismatched_count": 0,
                    "mismatched_records": 0,
                    "missing_count": 0,
                    "missing_records": 0,
                    "missing_in_target": 0,
                    "missing_in_source": 0,
                    "target_only": 0,
                    "requires_review": 0,
                    "score_basis": "field",
                    "record_match_score": 0.0,
                },
            )
        if not targets:
            comparisons = [
                Comparison(
                    s.key,
                    s.id,
                    None,
                    "record",
                    "record",
                    s.key,
                    None,
                    MISSING,
                    note="Target document contains no extracted invoice records",
                )
                for s in sources
            ]
            return VerificationOutcome(
                comparisons,
                ERROR,
                0.0,
                {
                    "error": "No extracted invoice records found in the target document; comparison could not be completed.",
                    "total_records": len(sources),
                    "records": len(sources),
                    "matched_count": 0,
                    "matched_records": 0,
                    "mismatched_count": 0,
                    "mismatched_records": 0,
                    "missing_count": len(sources),
                    "missing_records": len(sources),
                    "missing_in_target": len(sources),
                    "missing_in_source": 0,
                    "target_only": 0,
                    "requires_review": 0,
                    "fields_compared": 0,
                    "fields_matched": 0,
                    "score_basis": "field",
                    "record_match_score": 0.0,
                },
            )

        comparisons: list[Comparison] = []
        matches = self.match(sources, targets)
        field_total = field_matched = 0

        for s, t, method, conf, note in matches:
            if t is None:
                status = REVIEW if method == "ambiguous" else MISSING
                comparisons.append(
                    Comparison(
                        s.key,
                        s.id,
                        None,
                        "record",
                        "record",
                        s.key,
                        None,
                        status,
                        note=note or "No matching record found in target document",
                    )
                )
                continue

            fields = self.compare_fields(s, t)
            field_statuses = [c.status for c in fields if c.scope == "field"]
            line_statuses = [c.status for c in fields if c.scope == "line_item"]
            field_total += len(field_statuses)
            field_matched += sum(1 for st in field_statuses if st == MATCH)

            # A matched record with missing/mismatched fields is MISMATCH (never confused with a missing invoice record!)
            if MISMATCH in field_statuses or MISMATCH in line_statuses:
                status = MISMATCH
            elif MISSING in field_statuses or MISSING in line_statuses:
                status = MISMATCH
            elif method in ("amount_supplier_date", "ai_assisted", "fuzzy_invoice_number"):
                status = REVIEW
            elif UNCERTAIN in field_statuses:
                status = UNCERTAIN
            else:
                status = MATCH

            comparisons.append(
                Comparison(
                    s.key,
                    s.id,
                    t.id,
                    "record",
                    "record",
                    s.key,
                    t.key,
                    status,
                    similarity=round(conf * 100, 1),
                    note=f"matched by {method.replace('_', ' ')}" + (f" — {note}" if note else ""),
                )
            )
            comparisons.extend(fields)

        target_only = getattr(self, "_unused", [])
        tgt_counts = getattr(self, "_tgt_num_counts", Counter())
        if self.cfg.report_target_only:
            for t in target_only:
                t_norm = normalize_invoice_number(t.invoice_number)
                extra_note = (
                    f"Duplicate invoice identifier in target ({tgt_counts[t_norm]} occurrences) — no extra matching record in source"
                    if t_norm and tgt_counts[t_norm] > 1
                    else "Record present only in target document"
                )
                comparisons.append(
                    Comparison(t.key, None, t.id, "record", "record", None, t.key, MISSING, note=extra_note)
                )

        # Canonical summary counts derived directly from `scope == "record"` rows so badges ALWAYS match the table!
        record_rows = [c for c in comparisons if c.scope == "record"]
        matched_count = sum(1 for c in record_rows if c.status == MATCH)
        mismatched_count = sum(1 for c in record_rows if c.status == MISMATCH)
        missing_in_target = sum(
            1 for c in record_rows if c.status == MISSING and c.source_id is not None and c.target_id is None
        )
        missing_in_source = sum(
            1 for c in record_rows if c.status == MISSING and c.source_id is None and c.target_id is not None
        )
        missing_count = sum(1 for c in record_rows if c.status == MISSING)
        review_count = sum(1 for c in record_rows if c.status == REVIEW)
        uncertain_count = sum(1 for c in record_rows if c.status == UNCERTAIN)
        total_records = len(record_rows)

        overall = self._overall(
            total_records=total_records,
            matched_count=matched_count,
            mismatched_count=mismatched_count,
            missing_count=missing_count,
            review_count=review_count,
            uncertain_count=uncertain_count,
        )
        field_score = round(field_matched / field_total * 100, 1) if field_total else 0.0
        record_score = round(matched_count / total_records * 100, 1) if total_records else 0.0
        duplicate_src_ids = sorted(k for k, v in getattr(self, "_src_num_counts", Counter()).items() if v > 1)
        duplicate_tgt_ids = sorted(k for k, v in tgt_counts.items() if v > 1)

        summary = {
            "total_records": total_records,
            "records": len(sources),
            "source_records": len(sources),
            "target_records": len(targets),
            "matched_count": matched_count,
            "matched_records": matched_count,
            "mismatched_count": mismatched_count,
            "mismatched_records": mismatched_count,
            "missing_count": missing_count,
            "missing_records": missing_count,
            "missing_in_target": missing_in_target,
            "missing_in_source": missing_in_source,
            "target_only": missing_in_source,
            "requires_review": review_count + uncertain_count,
            "fields_compared": field_total,
            "fields_matched": field_matched,
            "score_basis": "field",
            "field_match_score": field_score,
            "record_match_score": record_score,
            "duplicate_source_identifiers": duplicate_src_ids,
            "duplicate_target_identifiers": duplicate_tgt_ids,
        }
        return VerificationOutcome(comparisons, overall, field_score, summary)

    @staticmethod
    def _overall(
        *,
        total_records: int,
        matched_count: int,
        mismatched_count: int,
        missing_count: int,
        review_count: int,
        uncertain_count: int,
    ) -> str:
        if total_records == 0:
            return ERROR
        if matched_count == total_records:
            return MATCH
        if matched_count > 0:
            return PARTIAL_MATCH
        if mismatched_count > 0:
            return MISMATCH
        if missing_count == total_records:
            return MISSING
        if review_count > 0:
            return REVIEW
        if uncertain_count > 0:
            return UNCERTAIN
        return MISSING
