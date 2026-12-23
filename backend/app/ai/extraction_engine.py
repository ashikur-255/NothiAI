"""Extraction engine: segments documents into invoices and extracts structured data per segment.

Flow per segment:
  1. LLM (if configured) -> JSON -> Pydantic validation -> grounding. Malformed/invalid output is
     retried with validator feedback (controlled retries).
  2. If the LLM is not configured or keeps failing, the deterministic rule-based extractor is used
     (when HEURISTIC_FALLBACK=true) and the fallback is recorded as a warning on the invoice.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.ai.extraction_prompt import get_prompt
from app.ai.heuristic_extractor import find_invoice_number, heuristic_extract
from app.ai.llm_client import LLMClient, get_llm_client
from app.ai.response_validator import ResponseValidationError, normalize_and_ground, parse_json_payload, validate_response
from app.core.config import settings
from app.core.exceptions import ExtractionError
from app.core.logging import get_logger
from app.schemas.extraction import ExtractedInvoice
from app.utils.normalization import normalize_invoice_number

logger = get_logger(__name__)

_HEADER_STRONG = re.compile(r"^\s*(?:tax\s+|commercial\s+|sales\s+)?(?:invoice|receipt|credit\s+note)\b", re.I | re.M)
_TOTAL_LINE = re.compile(r"\b(?:grand\s+total|total\s+due|amount\s+due|balance\s+due|invoice\s+total|total)\b", re.I)
MAX_SEGMENT_PAGES = 30


@dataclass
class SegmentPage:
    page_number: int
    text: str
    tables: list = field(default_factory=list)


@dataclass
class DocumentSegment:
    page_start: int
    page_end: int
    pages: list[SegmentPage] = field(default_factory=list)
    invoice_number: str | None = None
    has_total: bool = False

    @property
    def text(self) -> str:
        return "\n".join(f"--- Page {p.page_number} ---\n{p.text}" for p in self.pages)

    @property
    def tables(self) -> list[tuple[int, list]]:
        return [(p.page_number, t) for p in self.pages for t in (p.tables or [])]


def segment_pages(pages: list[SegmentPage]) -> list[DocumentSegment]:
    """Split a (possibly very long) multi-invoice document into per-invoice page ranges.

    A new segment begins when a page carries a different invoice number than the current segment, or
    when a page starts with a strong invoice header after the current invoice already showed a total.
    Pages without identifiers are treated as continuation pages.
    """
    segments: list[DocumentSegment] = []
    current: DocumentSegment | None = None
    for page in pages:
        text = page.text or ""
        number = find_invoice_number(text) if text.strip() else None
        norm = normalize_invoice_number(number)
        top = "\n".join(text.strip().splitlines()[:12])
        strong_header = bool(_HEADER_STRONG.search(top))
        starts_new = (
            current is None
            or (norm and current.invoice_number and norm != normalize_invoice_number(current.invoice_number))
            or (not norm and strong_header and current.has_total)
            or (len(current.pages) >= MAX_SEGMENT_PAGES)
        )
        if starts_new:
            current = DocumentSegment(page_start=page.page_number, page_end=page.page_number, invoice_number=number)
            segments.append(current)
        current.pages.append(page)
        current.page_end = page.page_number
        if not current.invoice_number and number:
            current.invoice_number = number
        if _TOTAL_LINE.search(text):
            current.has_total = True
    return segments


def _bounded_text(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    head = int(limit * 0.6)
    tail = limit - head
    return text[:head] + "\n...[content truncated]...\n" + text[-tail:]


class ExtractionEngine:
    def __init__(self, llm_client: LLMClient | None | bool = True):
        if llm_client is True:
            try:
                self.llm = get_llm_client()
            except ExtractionError as exc:
                logger.error("LLM client unavailable: %s", exc)
                self.llm = None
        else:
            self.llm = llm_client or None
        self.prompt = get_prompt(settings.EXTRACTION_PROMPT_VERSION)

    @property
    def provider_name(self) -> str:
        return self.llm.provider if self.llm else "heuristic"

    def extract_segment(self, segment: DocumentSegment, *, document_name: str = "document") -> ExtractedInvoice:
        text = segment.text
        if self.llm is not None:
            try:
                return self._extract_with_llm(segment, text, document_name)
            except (ExtractionError, ResponseValidationError) as exc:
                logger.error("LLM extraction failed for %s pages %s-%s: %s", document_name, segment.page_start, segment.page_end, exc)
                if not settings.HEURISTIC_FALLBACK:
                    raise ExtractionError(f"AI extraction failed: {exc}") from exc
                result = self._extract_heuristic(segment, text)
                result.warnings.insert(0, f"AI extraction failed ({str(exc)[:200]}); rule-based fallback used")
                # Only mark key fields uncertain if they are missing or low-confidence (avoid false alerts when grounded & valid)
                extra_uncertain = set(result.uncertain_fields)
                if not result.invoice_number or (result.field_confidence.get("invoice_number") or 0) < 0.75:
                    extra_uncertain.add("invoice_number")
                if result.total is None or (result.field_confidence.get("total") or 0) < 0.75:
                    extra_uncertain.add("total")
                result.uncertain_fields = sorted(extra_uncertain)
                return result
        return self._extract_heuristic(segment, text)

    def _extract_heuristic(self, segment: DocumentSegment, text: str) -> ExtractedInvoice:
        response = heuristic_extract(text, segment.tables)
        return normalize_and_ground(
            response,
            text,
            provider="heuristic",
            model="rules-v1",
            prompt_version=None,
            page_start=segment.page_start,
            page_end=segment.page_end,
        )

    def _extract_with_llm(self, segment: DocumentSegment, text: str, document_name: str) -> ExtractedInvoice:
        content = _bounded_text(text, settings.MAX_SEGMENT_CHARS)
        feedback: str | None = None
        attempts = settings.LLM_MAX_RETRIES + 1
        last_exc: Exception | None = None
        for attempt in range(1, attempts + 1):
            system, user = self.prompt.render(
                document_name=document_name,
                page_start=segment.page_start,
                page_end=segment.page_end,
                content=content,
                feedback=feedback,
            )
            raw = self.llm.generate_json(system, user)
            try:
                data = parse_json_payload(raw)
                response = validate_response(data)
            except ResponseValidationError as exc:
                last_exc = exc
                feedback = str(exc)
                logger.warning("Invalid LLM response (attempt %s/%s): %s", attempt, attempts, exc)
                continue
            result = normalize_and_ground(
                response,
                text,
                provider=self.llm.provider,
                model=self.llm.model,
                prompt_version=self.prompt.version,
                page_start=segment.page_start,
                page_end=segment.page_end,
            )
            if attempt > 1:
                result.warnings.append(f"LLM response required {attempt} attempts to pass validation")
            return result
        raise ResponseValidationError(f"LLM output failed validation after {attempts} attempts: {last_exc}")


def extract_document_segments(
    pages: list[SegmentPage], *, document_name: str, engine: ExtractionEngine | None = None, progress=None
) -> tuple[list[ExtractedInvoice], list[str]]:
    engine = engine or ExtractionEngine()
    segments = segment_pages([p for p in pages if (p.text or "").strip()])
    results: list[ExtractedInvoice] = []
    warnings: list[str] = []
    for i, segment in enumerate(segments, start=1):
        extracted = engine.extract_segment(segment, document_name=document_name)
        if extracted.has_content and extracted.document_type != "other":
            results.append(extracted)
        else:
            warnings.append(f"No invoice data found on pages {segment.page_start}-{segment.page_end}")
        if progress:
            progress(i, len(segments), f"Extracted segment {i}/{len(segments)}")
    return results, warnings


def ai_match_candidates(source: dict[str, Any], candidates: list[dict[str, Any]], llm: LLMClient | None = None) -> tuple[int | None, float, str]:
    """AI-assisted record matching for ambiguous cases only. Returns (index, confidence, reason)."""
    llm = llm or get_llm_client()
    if llm is None or not candidates:
        return None, 0.0, "AI matching unavailable"
    import json

    prompt = get_prompt("record-match-v1")
    content = json.dumps({"source": source, "candidates": candidates}, default=str)
    system, user = prompt.system, prompt.user.format(content=content)
    try:
        data = parse_json_payload(llm.generate_json(system, user))
        idx = data.get("candidate_index")
        conf = float(data.get("confidence") or 0)
        if idx is None or not isinstance(idx, int) or not 0 <= idx < len(candidates):
            return None, conf, str(data.get("reason", ""))[:300]
        return idx, max(0.0, min(conf, 1.0)), str(data.get("reason", ""))[:300]
    except Exception as exc:  # AI assistance is optional; never break verification
        logger.warning("AI-assisted matching failed: %s", exc)
        return None, 0.0, f"AI matching failed: {type(exc).__name__}"
