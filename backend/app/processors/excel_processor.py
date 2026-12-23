"""Excel processing (XLSX via openpyxl, XLS via xlrd) with pandas.

Each worksheet becomes a logical page with a text rendering (for AI extraction and search) and a
structured `TabularSheet` (header-detected, normalized rows) used for ledger parsing and verification.
"""
from __future__ import annotations

import io

import pandas as pd

from app.core.config import settings
from app.core.exceptions import ProcessingError
from app.processors.base import PageContent, ProcessedDocument, ProgressCallback, TabularSheet, table_to_text
from app.processors.tabular import detect_header_row, is_empty, make_headers, normalize_cell


def _workbook_properties(data: bytes, engine: str) -> dict:
    meta: dict = {}
    if engine == "openpyxl":
        try:
            import openpyxl

            wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True)
            props = wb.properties
            meta.update(
                {
                    "creator": props.creator,
                    "last_modified_by": props.lastModifiedBy,
                    "created": props.created.isoformat() if props.created else None,
                    "modified": props.modified.isoformat() if props.modified else None,
                    "title": props.title,
                }
            )
            wb.close()
        except Exception:
            pass
    return {k: v for k, v in meta.items() if v}


def sheet_from_rows(name: str, raw_rows: list[list], page_number: int) -> tuple[TabularSheet, PageContent]:
    # drop fully-empty rows and columns
    rows = [r for r in raw_rows if any(not is_empty(c) for c in r)]
    if rows:
        width = max(len(r) for r in rows)
        rows = [list(r) + [None] * (width - len(r)) for r in rows]
        keep_cols = [j for j in range(width) if any(not is_empty(r[j]) for r in rows)]
        rows = [[r[j] for j in keep_cols] for r in rows]
    header_idx = detect_header_row(rows)
    if header_idx is not None:
        headers = make_headers(rows[header_idx])
        body = rows[header_idx + 1 :]
    else:
        headers = make_headers([None] * (len(rows[0]) if rows else 0))
        body = rows
        header_idx = -1
    records = []
    for r in body:
        rec = {headers[j]: normalize_cell(r[j]) for j in range(len(headers))}
        if any(v is not None for v in rec.values()):
            records.append(rec)
    preamble = rows[:header_idx] if header_idx > 0 else []
    preview_rows = [headers] + [[rec.get(h) for h in headers] for rec in records[: settings.SPREADSHEET_MAX_TEXT_ROWS]]
    text_parts = [f"Sheet: {name}"]
    if preamble:
        text_parts.append(table_to_text([[normalize_cell(c) for c in r] for r in preamble]))
    text_parts.append(table_to_text(preview_rows))
    if len(records) > settings.SPREADSHEET_MAX_TEXT_ROWS:
        text_parts.append(f"... ({len(records) - settings.SPREADSHEET_MAX_TEXT_ROWS} more rows)")
    sheet = TabularSheet(
        name=name, headers=headers, rows=records, header_row_index=header_idx, total_rows=len(records), page_number=page_number
    )
    page = PageContent(
        page_number=page_number,
        text="\n".join(text_parts),
        method="spreadsheet",
        confidence=1.0,
        tables=[[list(map(lambda x: None if x is None else str(x), row)) for row in preview_rows[:201]]],
        label=name,
    )
    return sheet, page


class ExcelProcessor:
    def process(self, data: bytes, *, progress: ProgressCallback | None = None, extension: str = "xlsx") -> ProcessedDocument:
        engine = "xlrd" if extension == "xls" else "openpyxl"
        try:
            frames: dict[str, pd.DataFrame] = pd.read_excel(
                io.BytesIO(data), sheet_name=None, header=None, engine=engine, dtype=object
            )
        except Exception as exc:
            raise ProcessingError(f"Spreadsheet is corrupted or unreadable: {exc}", code="corrupted_file") from exc
        doc = ProcessedDocument(file_type="excel", page_count=len(frames))
        doc.metadata.update({"engine": engine, "sheet_names": list(frames.keys()), **_workbook_properties(data, engine)})
        sheet_meta = []
        for i, (name, df) in enumerate(frames.items(), start=1):
            raw_rows = df.astype(object).where(pd.notna(df), None).values.tolist()
            sheet, page = sheet_from_rows(str(name), raw_rows, i)
            if not sheet.rows:
                doc.warnings.append(f"Sheet '{name}' is empty")
            doc.sheets.append(sheet)
            doc.pages.append(page)
            sheet_meta.append(
                {"name": str(name), "rows": sheet.total_rows, "columns": len(sheet.headers), "header_row": sheet.header_row_index + 1}
            )
            if progress:
                progress(i, len(frames), f"Sheet {name}")
        doc.metadata["sheets"] = sheet_meta
        return doc
