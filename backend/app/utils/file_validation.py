"""Upload validation: content sniffing (magic bytes), extension agreement and corruption checks.

The file extension is never trusted on its own: the detected content type must match an allowed
type AND agree with the extension family.
"""
from __future__ import annotations

import csv
import hashlib
import io
import zipfile
from dataclasses import dataclass

from app.core.exceptions import FileValidationError

EXTENSION_FAMILY = {
    "pdf": "pdf",
    "jpg": "jpeg",
    "jpeg": "jpeg",
    "png": "png",
    "tif": "tiff",
    "tiff": "tiff",
    "xlsx": "xlsx",
    "xls": "xls",
    "csv": "csv",
}

MIME_BY_KIND = {
    "pdf": "application/pdf",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "tiff": "image/tiff",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "xls": "application/vnd.ms-excel",
    "csv": "text/csv",
}

FILE_TYPE_BY_KIND = {
    "pdf": "pdf",
    "jpeg": "image",
    "png": "image",
    "tiff": "image",
    "xlsx": "excel",
    "xls": "excel",
    "csv": "csv",
}

ALLOWED_EXTENSIONS = sorted(EXTENSION_FAMILY)


@dataclass
class DetectedFile:
    kind: str
    mime_type: str
    file_type: str
    extension: str
    sha256: str
    size: int


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sniff_kind(data: bytes) -> str | None:
    head = data[:16]
    if head.startswith(b"%PDF-") or b"%PDF-" in data[:1024]:
        return "pdf"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if head.startswith(b"II*\x00") or head.startswith(b"MM\x00*"):
        return "tiff"
    if head.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        return "xls"
    if head.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                names = set(zf.namelist())
            if "xl/workbook.xml" in names:
                return "xlsx"
        except zipfile.BadZipFile:
            return None
        return None
    if _looks_like_csv(data):
        return "csv"
    return None


def _looks_like_csv(data: bytes) -> bool:
    sample = data[:65536]
    if not sample or b"\x00" in sample:
        return False
    text = None
    for enc in ("utf-8-sig", "utf-16", "cp1252", "latin-1"):
        try:
            text = sample.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        return False
    # Reject binary-ish content
    printable = sum(ch.isprintable() or ch in "\r\n\t" for ch in text)
    if printable / max(len(text), 1) < 0.95:
        return False
    lines = [ln for ln in text.splitlines() if ln.strip()][:20]
    if not lines:
        return False
    try:
        dialect = csv.Sniffer().sniff("\n".join(lines), delimiters=",;\t|")
        return dialect.delimiter in ",;\t|"
    except csv.Error:
        # A single-column CSV is still valid text
        return len(lines) >= 1


def check_integrity(kind: str, data: bytes) -> None:
    """Open the file with the real parser to detect corruption early. Raises FileValidationError."""
    try:
        if kind == "pdf":
            import fitz  # PyMuPDF

            with fitz.open(stream=data, filetype="pdf") as doc:
                if doc.needs_pass and not doc.authenticate(""):
                    raise FileValidationError("PDF is password-protected/encrypted and cannot be processed")
                if doc.page_count == 0:
                    raise FileValidationError("PDF contains no pages")
                doc.load_page(0)
        elif kind in ("png", "jpeg", "tiff"):
            from PIL import Image

            with Image.open(io.BytesIO(data)) as img:
                img.verify()
            with Image.open(io.BytesIO(data)) as img:
                img.load()
        elif kind == "xlsx":
            import openpyxl

            wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
            if not wb.sheetnames:
                raise FileValidationError("Workbook contains no sheets")
            wb.close()
        elif kind == "xls":
            import xlrd

            book = xlrd.open_workbook(file_contents=data, on_demand=True)
            if book.nsheets == 0:
                raise FileValidationError("Workbook contains no sheets")
            book.release_resources()
        elif kind == "csv":
            pass  # parse-ability already checked in sniffing
    except FileValidationError:
        raise
    except Exception as exc:  # corrupted/truncated content
        raise FileValidationError(f"File appears to be corrupted or unreadable ({type(exc).__name__})") from exc


def validate_upload(filename: str, data: bytes, max_bytes: int) -> DetectedFile:
    if not filename:
        raise FileValidationError("Missing filename")
    size = len(data)
    if size == 0:
        raise FileValidationError("File is empty")
    if size > max_bytes:
        raise FileValidationError(f"File exceeds the maximum size of {max_bytes // (1024 * 1024)} MB")
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in EXTENSION_FAMILY:
        raise FileValidationError(f"Unsupported file extension '.{ext}'. Allowed: {', '.join(ALLOWED_EXTENSIONS)}")
    kind = sniff_kind(data)
    if kind is None:
        raise FileValidationError("Unrecognized or corrupted file content (content does not match a supported format)")
    if kind != EXTENSION_FAMILY[ext]:
        raise FileValidationError(
            f"File content ({kind.upper()}) does not match its extension (.{ext}). The file may be renamed or corrupted."
        )
    check_integrity(kind, data)
    return DetectedFile(
        kind=kind,
        mime_type=MIME_BY_KIND[kind],
        file_type=FILE_TYPE_BY_KIND[kind],
        extension=ext,
        sha256=sha256_bytes(data),
        size=size,
    )
