"""Shared test fixtures and real synthetic document generators (PDF, scanned PDF, PNG/JPG/TIFF, XLSX, CSV)."""
from __future__ import annotations

import io
import os
from pathlib import Path

import pymupdf
import openpyxl
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker


def make_digital_pdf(pages_text: list[str], *, encrypt_password: str | None = None) -> bytes:
    doc = pymupdf.open()
    for text in pages_text:
        page = doc.new_page(width=595, height=842)
        y = 50
        for line in text.splitlines():
            page.insert_text((45, y), line, fontsize=11, fontname="helv")
            y += 16
    buf = io.BytesIO()
    if encrypt_password:
        doc.save(buf, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=encrypt_password, owner_pw=encrypt_password)
    else:
        doc.save(buf)
    doc.close()
    return buf.getvalue()


def _load_font(size: int = 24):
    for name in ("arial.ttf", "DejaVuSans.ttf", "C:/Windows/Fonts/arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def make_invoice_image(lines: list[str], *, fmt: str = "PNG", rotate: int = 0) -> bytes:
    img = Image.new("RGB", (1400, max(900, 120 + len(lines) * 44)), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    font = _load_font(26)
    y = 60
    for line in lines:
        draw.text((70, y), line, fill=(10, 10, 10), font=font)
        y += 42
    if rotate:
        img = img.rotate(rotate, expand=True, fillcolor=(255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


def make_scanned_pdf(lines: list[str]) -> bytes:
    """Create a real image-only PDF (no selectable text layer) to exercise scanned-PDF OCR."""
    png_bytes = make_invoice_image(lines, fmt="PNG")
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_image(page.rect, stream=png_bytes)
    buf = io.BytesIO()
    doc.save(buf)
    doc.close()
    return buf.getvalue()


def make_excel_workbook(sheets: dict[str, list[list]]) -> bytes:
    wb = openpyxl.Workbook()
    first = True
    for name, rows in sheets.items():
        ws = wb.active if first else wb.create_sheet(title=name)
        ws.title = name
        first = False
        for row in rows:
            ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


SAMPLE_INVOICE_TEXT = """INVOICE
From: Acme Industrial Supplies Ltd.
Bill To: Horizon Manufacturing Corp.
Invoice Number: INV-2026-1001
Invoice Date: 2026-03-15
Currency: USD

Description               Qty    Unit Price    Line Total
Precision Bearings        10     $25.00        $250.00
Hydraulic Seals           5      $40.00        $200.00
Industrial Lubricant      2      $75.00        $150.00

Subtotal: $600.00
Tax (10%): $60.00
Grand Total: $660.00
"""

SAMPLE_INVOICE_2_TEXT = """INVOICE
From: Apex Cloud Services Inc.
Bill To: Horizon Manufacturing Corp.
Invoice Number: INV-2026-1002
Invoice Date: 2026-03-20
Currency: USD

Description               Qty    Unit Price    Line Total
Managed Kubernetes        1      $1,200.00     $1,200.00
Enterprise Support        1      $300.00       $300.00

Subtotal: $1,500.00
Tax (8%): $120.00
Grand Total: $1,620.00
"""


@pytest.fixture()
def test_env(tmp_path: Path, monkeypatch):
    """Isolated SQLite database + storage + sync task execution for API/integration tests."""
    db_path = tmp_path / "test.db"
    storage_dir = tmp_path / "storage"
    storage_dir.mkdir(parents=True, exist_ok=True)

    import app.core.config as cfg_mod
    import app.database.connection as db_mod
    import app.utils.storage as storage_mod

    monkeypatch.setattr(cfg_mod.settings, "DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setattr(cfg_mod.settings, "STORAGE_ROOT", storage_dir)
    monkeypatch.setattr(cfg_mod.settings, "TASK_BACKEND", "sync")
    monkeypatch.setattr(cfg_mod.settings, "LLM_PROVIDER", "none")
    monkeypatch.setattr(cfg_mod.settings, "RATE_LIMIT_PER_MINUTE", 10000)
    monkeypatch.setattr(cfg_mod.settings, "AUTH_RATE_LIMIT_PER_MINUTE", 1000)

    new_engine = db_mod._build_engine(f"sqlite:///{db_path.as_posix()}")
    new_session_local = sessionmaker(bind=new_engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr(db_mod, "engine", new_engine)
    monkeypatch.setattr(db_mod, "SessionLocal", new_session_local)
    monkeypatch.setattr(storage_mod, "_storage", None)

    import app.models  # noqa: F401

    db_mod.Base.metadata.create_all(bind=new_engine)
    yield {"db_path": db_path, "storage_dir": storage_dir, "engine": new_engine, "SessionLocal": new_session_local}
    new_engine.dispose()


@pytest.fixture()
def client(test_env):
    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture()
def auth_headers(client: TestClient) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": "admin@example.com", "full_name": "Admin User", "password": "StrongPassword123!"},
    )
    assert resp.status_code == 201, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
