"""Common internal document representation returned by every processor."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Protocol

ProgressCallback = Callable[[int, int, str], None]  # (done, total, message)


@dataclass
class PageContent:
    page_number: int
    text: str
    method: str  # text | ocr | spreadsheet | csv
    confidence: float | None = None
    tables: list[list[list[str | None]]] = field(default_factory=list)
    width: float | None = None
    height: float | None = None
    label: str | None = None


@dataclass
class TabularSheet:
    """Structured table recovered from spreadsheets/CSV (header-detected, normalized cells)."""

    name: str
    headers: list[str]
    rows: list[dict[str, Any]]
    header_row_index: int
    total_rows: int
    page_number: int


@dataclass
class ProcessedDocument:
    file_type: str
    pages: list[PageContent] = field(default_factory=list)
    sheets: list[TabularSheet] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    is_scanned: bool = False
    ocr_used: bool = False
    page_count: int = 0

    @property
    def full_text(self) -> str:
        return "\n\n".join(f"--- Page {p.page_number} ---\n{p.text}" for p in self.pages)


class DocumentProcessor(Protocol):
    def process(self, data: bytes, *, progress: ProgressCallback | None = None) -> ProcessedDocument: ...


def table_to_text(rows: list[list[Any]]) -> str:
    lines = []
    for row in rows:
        cells = ["" if c is None else str(c).strip() for c in row]
        if any(cells):
            lines.append(" | ".join(cells))
    return "\n".join(lines)
