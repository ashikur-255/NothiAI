"""CSV processing: encoding detection, delimiter sniffing, header detection, chunked reading for large files."""
from __future__ import annotations

import csv
import io

import pandas as pd
from charset_normalizer import from_bytes

from app.core.exceptions import ProcessingError
from app.processors.base import ProcessedDocument, ProgressCallback
from app.processors.excel_processor import sheet_from_rows

CHUNK_ROWS = 50_000
MAX_ROWS = 1_000_000


def detect_encoding(data: bytes) -> str:
    if data.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    if data.startswith(b"\xff\xfe") or data.startswith(b"\xfe\xff"):
        return "utf-16"
    sample = data[:200_000]
    try:
        sample.decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError:
        pass
    best = from_bytes(sample).best()
    return best.encoding if best else "latin-1"


def detect_delimiter(text_sample: str) -> str:
    lines = [ln for ln in text_sample.splitlines() if ln.strip()][:50]
    try:
        return csv.Sniffer().sniff("\n".join(lines), delimiters=",;\t|").delimiter
    except csv.Error:
        counts = {d: sum(ln.count(d) for ln in lines) for d in ",;\t|"}
        return max(counts, key=counts.get) if any(counts.values()) else ","


class CSVProcessor:
    def process(self, data: bytes, *, progress: ProgressCallback | None = None) -> ProcessedDocument:
        if b"\x00" in data[:4096] and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
            raise ProcessingError("CSV contains binary data (corrupted or not a text file)", code="corrupted_file")
        encoding = detect_encoding(data)
        try:
            text_sample = data[:100_000].decode(encoding, errors="replace")
        except LookupError:
            encoding = "latin-1"
            text_sample = data[:100_000].decode(encoding, errors="replace")
        delimiter = detect_delimiter(text_sample)
        rows: list[list] = []
        truncated = False
        try:
            reader = pd.read_csv(
                io.BytesIO(data),
                sep=delimiter,
                header=None,
                dtype=str,
                encoding=encoding,
                encoding_errors="replace",
                keep_default_na=True,
                skip_blank_lines=True,
                chunksize=CHUNK_ROWS,
                on_bad_lines="warn",
                engine="python" if delimiter not in (",", "\t", ";", "|") else "c",
            )
            for chunk in reader:
                chunk = chunk.astype(object).where(pd.notna(chunk), None)
                rows.extend(chunk.values.tolist())
                if progress:
                    progress(len(rows), len(rows), f"Read {len(rows)} rows")
                if len(rows) >= MAX_ROWS:
                    truncated = True
                    break
        except pd.errors.EmptyDataError as exc:
            raise ProcessingError("CSV file is empty", code="empty_file") from exc
        except Exception as exc:
            raise ProcessingError(f"CSV could not be parsed: {exc}", code="corrupted_file") from exc
        sheet, page = sheet_from_rows("CSV", rows, 1)
        doc = ProcessedDocument(file_type="csv", page_count=1)
        doc.sheets.append(sheet)
        doc.pages.append(page)
        missing = sum(1 for r in sheet.rows for v in r.values() if v is None)
        doc.metadata.update(
            {
                "encoding": encoding,
                "delimiter": delimiter,
                "rows": sheet.total_rows,
                "columns": len(sheet.headers),
                "header_row": sheet.header_row_index + 1,
                "missing_values": missing,
                "headers": sheet.headers,
            }
        )
        if truncated:
            doc.warnings.append(f"CSV truncated at {MAX_ROWS} rows")
        if not sheet.rows:
            doc.warnings.append("CSV contains no data rows")
        return doc
