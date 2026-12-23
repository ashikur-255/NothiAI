"""Cross-document verification engine (pure, deterministic).

Records are matched with deterministic normalization first (invoice number -> fuzzy number ->
supplier + amount + date). Only genuinely ambiguous candidates are optionally passed to an
AI resolver, and AI-assisted matches are always flagged for manual review. All amount comparisons
use Decimal arithmetic with configurable tolerances — never an LLM.
"""
from __future__ import annotations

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

MATCH, MISMATCH, MISSING, UNCERTAIN, REVIEW = "match", "mismatch", "missing", "uncertain", "requires_manual_review"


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
    total: Decimal | None = None
    currency: str | None = None
    line_items: list[LineView] = field(default_factory=list)
    reference: str | None = None

    @property
    def key(self) -> str:
        return self.invoice_number or self.reference or f"record-{self.id}"

    def as_dict(self) -> dict:
        return {
            "invoice_number": self.invoice_number,
            "invoice_date": self.invoice_date.isoformat() if self.invoice_date else None,
            "supplier_name": self.supplier_name,
            "customer_name": self.customer_name,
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


class VerificationEngine:
    def __init__(self, config: VerificationConfig | None = None, ai_resolver: AIResolver | None = None):
        self.cfg = config or VerificationConfig()
        self.ai_resolver = ai_resolver

    # ---------------- field comparisons ----------------
    def compare_fields(self, src: RecordView, tgt: RecordView) -> list[Comparison]:
        out: list[Comparison] = []
        key = src.key

        def add(field_name, sv, tv, status, difference=None, similarity=None, note=None, scope="field"):
            out.append(Comparison(key, src.id, tgt.id, scope, field_name, _str(sv), _str(tv), status, difference, similarity, note))

        # invoice number
        sv, tv = src.invoice_number, tgt.invoice_number
        if sv or tv:
            if not sv or not tv:
                add("invoice_number", sv, tv, MISSING)
            else:
                sim = number_similarity(sv, tv)
                add("invoice_number", sv, tv, MATCH if sim == 100 else (UNCERTAIN if sim >= 85 else MISMATCH), similarity=sim)
        # date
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
        # names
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
        # amounts
        currency = src.currency or tgt.currency
        tol = self.cfg.tol(currency)
        for fname in ("subtotal", "tax", "total"):
            sv, tv = getattr(src, fname), getattr(tgt, fname)
            if sv is None and tv is None:
                continue
            if sv is None or tv is None:
                add(fname, sv, tv, MISSING)
                continue
            ok = amounts_equal(sv, tv, abs_tol=tol, pct_tol=self.cfg.pct_tolerance)
            add(fname, sv, tv, MATCH if ok else MISMATCH, difference=None if sv == tv else decimal_to_str(tv - sv))
        # currency
        sv, tv = src.currency, tgt.currency
        if sv or tv:
            if not sv or not tv:
                add("currency", sv, tv, MISSING)
            else:
                add("currency", sv, tv, MATCH if sv.upper() == tv.upper() else MISMATCH)
        out.extend(self.compare_line_items(src, tgt))
        return out

    def compare_line_items(self, src: RecordView, tgt: RecordView) -> list[Comparison]:
        if not src.line_items and not tgt.line_items:
            return []
        if not src.line_items or not tgt.line_items:
            # Only one side has line detail (common for ledgers): informational, not a mismatch.
            return [
                Comparison(src.key, src.id, tgt.id, "line_item", "line_items", str(len(src.line_items)), str(len(tgt.line_items)),
                           UNCERTAIN, note="Line item detail available on one side only")
            ]
        out: list[Comparison] = []
        tol = self.cfg.tol(src.currency or tgt.currency)
        remaining = list(range(len(tgt.line_items)))
        for i, sl in enumerate(src.line_items, start=1):
            best_j, best_score = None, 0.0
            for j in remaining:
                tl = tgt.line_items[j]
                score = name_similarity(sl.description, tl.description) if sl.description and tl.description else 0.0
                if sl.line_total is not None and tl.line_total is not None and amounts_equal(sl.line_total, tl.line_total, abs_tol=tol):
                    score += 25
                if score > best_score:
                    best_j, best_score = j, score
            label = f"line {i}: {(sl.description or '')[:60]}"
            if best_j is None or best_score < 60:
                out.append(Comparison(src.key, src.id, tgt.id, "line_item", label, _str(sl.line_total), None, MISSING, note="No matching line in target"))
                continue
            remaining.remove(best_j)
            tl = tgt.line_items[best_j]
            statuses = []
            diffs = []
            for fname in ("quantity", "unit_price", "line_total"):
                a, b = getattr(sl, fname), getattr(tl, fname)
                if a is None or b is None:
                    continue
                ok = amounts_equal(a, b, abs_tol=tol if fname != "quantity" else Decimal("0.0001"))
                statuses.append(ok)
                if not ok:
                    diffs.append(f"{fname}: {decimal_to_str(a)} vs {decimal_to_str(b)}")
            status = MATCH if statuses and all(statuses) else (MISMATCH if statuses else UNCERTAIN)
            out.append(
                Comparison(src.key, src.id, tgt.id, "line_item", label, _str(sl.line_total), _str(tl.line_total), status,
                           similarity=round(min(best_score, 100.0), 1), note="; ".join(diffs) or None)
            )
        for j in remaining:
            tl = tgt.line_items[j]
            out.append(Comparison(src.key, src.id, tgt.id, "line_item", f"target line: {(tl.description or '')[:60]}", None,
                                  _str(tl.line_total), MISSING, note="Line present only in target"))
        return out

    # ---------------- record matching ----------------
    def match(self, sources: list[RecordView], targets: list[RecordView]) -> list[tuple[RecordView, RecordView | None, str, float, str | None]]:
        """Return (source, target|None, method, confidence, note) for each source record."""
        results = []
        used: set[int] = set()
        by_number: dict[str, list[int]] = {}
        for j, t in enumerate(targets):
            n = normalize_invoice_number(t.invoice_number)
            if n:
                by_number.setdefault(n, []).append(j)
        pending: list[RecordView] = []
        for s in sources:
            n = normalize_invoice_number(s.invoice_number)
            cands = [j for j in by_number.get(n or "", []) if j not in used]
            if len(cands) > 1 and s.supplier_name:
                cands.sort(key=lambda j: -name_similarity(s.supplier_name, targets[j].supplier_name))
            if cands:
                used.add(cands[0])
                results.append((s, targets[cands[0]], "invoice_number", 1.0, None))
            else:
                pending.append(s)
        for s in pending:
            tol = self.cfg.tol(s.currency)
            # fuzzy invoice number corroborated by supplier or amount
            fuzzy = []
            for j, t in enumerate(targets):
                if j in used:
                    continue
                sim = number_similarity(s.invoice_number, t.invoice_number)
                corroborated = (s.supplier_name and name_similarity(s.supplier_name, t.supplier_name) >= self.cfg.name_uncertain) or (
                    s.total is not None and t.total is not None and amounts_equal(s.total, t.total, abs_tol=tol)
                )
                if sim >= 85 and corroborated:
                    fuzzy.append((sim, j))
            if fuzzy:
                fuzzy.sort(reverse=True)
                j = fuzzy[0][1]
                used.add(j)
                results.append((s, targets[j], "fuzzy_invoice_number", fuzzy[0][0] / 100, "Invoice numbers differ slightly"))
                continue
            # supplier + amount (+ date) candidates
            cands = []
            for j, t in enumerate(targets):
                if j in used or s.total is None or t.total is None:
                    continue
                if not amounts_equal(s.total, t.total, abs_tol=tol):
                    continue
                sup = name_similarity(s.supplier_name, t.supplier_name) if s.supplier_name and t.supplier_name else 0
                same_date = s.invoice_date is not None and s.invoice_date == t.invoice_date
                if sup >= self.cfg.name_uncertain or same_date:
                    cands.append(j)
            if len(cands) == 1:
                used.add(cands[0])
                results.append((s, targets[cands[0]], "amount_supplier_date", 0.6, "Matched without invoice number; verify manually"))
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
        return results

    # ---------------- full verification ----------------
    def verify(self, sources: list[RecordView], targets: list[RecordView]) -> VerificationOutcome:
        comparisons: list[Comparison] = []
        record_statuses: list[str] = []
        counts = {MATCH: 0, MISMATCH: 0, MISSING: 0, UNCERTAIN: 0, REVIEW: 0}
        if not sources:
            return VerificationOutcome([], REVIEW, None, {"error": "No invoice records found in the source document", "records": 0})
        if not targets:
            comparisons = [
                Comparison(s.key, s.id, None, "record", "record", s.key, None, MISSING, note="Target document has no invoice records")
                for s in sources
            ]
            return VerificationOutcome(comparisons, MISSING, 0.0, {"records": len(sources), "missing_in_target": len(sources), "target_only": 0, **counts, MISSING: len(sources)})
        matches = self.match(sources, targets)
        field_total = field_matched = 0
        for s, t, method, conf, note in matches:
            if t is None:
                status = REVIEW if method == "ambiguous" else MISSING
                comparisons.append(Comparison(s.key, s.id, None, "record", "record", s.key, None, status,
                                              note=note or "No matching record found in target document"))
                record_statuses.append(status)
                counts[status] += 1
                continue
            fields = self.compare_fields(s, t)
            field_statuses = [c.status for c in fields if c.scope == "field"]
            line_statuses = [c.status for c in fields if c.scope == "line_item"]
            field_total += len(field_statuses)
            field_matched += sum(1 for st in field_statuses if st == MATCH)
            if MISMATCH in field_statuses or MISMATCH in line_statuses:
                status = MISMATCH
            elif MISSING in field_statuses or MISSING in line_statuses:
                status = MISSING
            elif method in ("amount_supplier_date", "ai_assisted", "fuzzy_invoice_number"):
                status = REVIEW
            elif UNCERTAIN in field_statuses:
                status = UNCERTAIN
            else:
                status = MATCH
            comparisons.append(
                Comparison(s.key, s.id, t.id, "record", "record", s.key, t.key, status, similarity=round(conf * 100, 1),
                           note=f"matched by {method.replace('_', ' ')}" + (f" — {note}" if note else ""))
            )
            comparisons.extend(fields)
            record_statuses.append(status)
            counts[status] += 1
        target_only = getattr(self, "_unused", [])
        if self.cfg.report_target_only:
            for t in target_only:
                comparisons.append(Comparison(t.key, None, t.id, "record", "record", None, t.key, MISSING, note="Record present only in target document"))
        overall = self._overall(record_statuses)
        score = round(field_matched / field_total * 100, 1) if field_total else 0.0
        summary = {
            "records": len(sources),
            "matched_records": counts[MATCH],
            "mismatched_records": counts[MISMATCH],
            "missing_in_target": sum(1 for _, t, m, _, _ in matches if t is None and m != "ambiguous"),
            "requires_review": counts[REVIEW] + counts[UNCERTAIN],
            "target_only": len(target_only) if self.cfg.report_target_only else 0,
            "fields_compared": field_total,
            "fields_matched": field_matched,
            **{f"status_{k}": v for k, v in counts.items()},
        }
        return VerificationOutcome(comparisons, overall, score, summary)

    @staticmethod
    def _overall(statuses: list[str]) -> str:
        if not statuses:
            return REVIEW
        if all(s == MATCH for s in statuses):
            return MATCH
        if MISMATCH in statuses:
            return MISMATCH
        if MISSING in statuses:
            return MISSING
        if REVIEW in statuses:
            return REVIEW
        return UNCERTAIN
