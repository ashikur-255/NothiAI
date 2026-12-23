"""Seed script: creates an initial admin user and processes real sample documents through the full pipeline.

All records are produced by running the actual processors, extractor, validator, and cross-verifier
on real generated PDF, scanned PDF, PNG, Excel, and CSV files — never inserted as fake mock data.

Usage (from project root):
    backend/.venv/Scripts/python.exe scripts/seed_data.py
"""
from __future__ import annotations

import io
import os
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("TASK_BACKEND", "sync")

import pymupdf
import openpyxl
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import func, select

from app.core.config import settings
from app.core.security import Role, hash_password
from app.database.connection import SessionLocal, init_db
from app.models.user import User
from app.services.document_service import upload_files
from app.services.verification_service import run_verification


def _make_pdf(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    y = 50
    for line in text.splitlines():
        page.insert_text((45, y), line, fontsize=11, fontname="helv")
        y += 16
    buf = io.BytesIO()
    doc.save(buf)
    doc.close()
    return buf.getvalue()


def _make_png(lines: list[str]) -> bytes:
    img = Image.new("RGB", (1400, 900), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 26)
    except Exception:
        font = ImageFont.load_default()
    y = 60
    for ln in lines:
        draw.text((70, y), ln, fill=(15, 15, 15), font=font)
        y += 44
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_scanned_pdf(lines: list[str]) -> bytes:
    png = _make_png(lines)
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_image(page.rect, stream=png)
    buf = io.BytesIO()
    doc.save(buf)
    doc.close()
    return buf.getvalue()


def _make_excel() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "AP_Ledger_Q1"
    ws.append(["Invoice Number", "Invoice Date", "Supplier", "Customer", "Subtotal", "Tax", "Total", "Currency"])
    ws.append(["INV-2026-1001", "2026-03-15", "Acme Industrial Supplies Ltd.", "Horizon Manufacturing Corp.", 600.00, 60.00, 660.00, "USD"])
    ws.append(["INV-2026-1002", "2026-03-20", "Apex Cloud Services Inc.", "Horizon Manufacturing Corp.", 1500.00, 120.00, 1620.00, "USD"])
    ws.append(["INV-2026-1003", "2026-03-22", "Northern Freight Logistics", "Horizon Manufacturing Corp.", 950.00, 95.00, 1080.00, "USD"])
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def main() -> None:
    if settings.ENVIRONMENT == "production":
        raise SystemExit("Refusing to run development seed_data.py in ENVIRONMENT=production.")
    init_db()
    admin_email = os.environ.get("SEED_ADMIN_EMAIL", "admin@docintel.ai").strip().lower()
    admin_password = os.environ.get("SEED_ADMIN_PASSWORD") or secrets.token_urlsafe(14)
    with SessionLocal() as db:
        admin = db.scalar(select(User).where(func.lower(User.email) == admin_email))
        if admin is None:
            admin = User(
                email=admin_email,
                full_name="Platform Admin",
                hashed_password=hash_password(admin_password),
                role=Role.ADMIN.value,
                is_active=True,
            )
            db.add(admin)
            db.commit()
            db.refresh(admin)
            print(f"Created DEV-ONLY admin account: {admin_email} / {admin_password}")
            print("WARNING: Development credentials only. Never reuse in production.")
        else:
            print(f"Admin account already exists: {admin_email}")

        files = [
            (
                "acme_inv_1001.pdf",
                _make_pdf(
                    """INVOICE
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
                ),
            ),
            (
                "apex_cloud_1002_calc_error.pdf",
                _make_pdf(
                    """INVOICE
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
Grand Total: $1,650.00
"""
                ),
            ),
            (
                "northern_freight_1003_scanned.pdf",
                _make_scanned_pdf(
                    [
                        "INVOICE",
                        "From: Northern Freight Logistics",
                        "Bill To: Horizon Manufacturing Corp.",
                        "Invoice Number: INV-2026-1003",
                        "Invoice Date: 2026-03-22",
                        "Currency: USD",
                        "Subtotal: $950.00",
                        "Tax: $95.00",
                        "Grand Total: $1045.00",
                    ]
                ),
            ),
            (
                "receipt_office_depot_1004.png",
                _make_png(
                    [
                        "INVOICE",
                        "From: Metro Office Depot",
                        "Bill To: Horizon Manufacturing Corp.",
                        "Invoice Number: INV-2026-1004",
                        "Invoice Date: 2026-03-25",
                        "Subtotal: $200.00",
                        "Tax: $16.00",
                        "Total: $216.00",
                    ]
                ),
            ),
            ("ap_ledger_q1.xlsx", _make_excel()),
            (
                "vendor_export_q1.csv",
                (
                    "Invoice Number,Invoice Date,Supplier,Customer,Subtotal,Tax,Total,Currency\n"
                    "INV-2026-1001,2026-03-15,Acme Industrial Supplies Ltd.,Horizon Manufacturing Corp.,600.00,60.00,660.00,USD\n"
                    "INV-2026-1004,2026-03-25,Metro Office Depot,Horizon Manufacturing Corp.,200.00,16.00,216.00,USD\n"
                ).encode("utf-8"),
            ),
        ]

        res = upload_files(db, files, user_id=admin.id)
        print(f"Uploaded: {res.uploaded}, Duplicates: {res.duplicates}, Rejected: {res.rejected}")
        docs_by_name = {i.filename: i.document.id for i in res.items if i.document is not None}
        if "acme_inv_1001.pdf" in docs_by_name and "ap_ledger_q1.xlsx" in docs_by_name:
            v1 = run_verification(
                db,
                source_document_id=docs_by_name["acme_inv_1001.pdf"],
                target_document_id=docs_by_name["ap_ledger_q1.xlsx"],
                verification_type="pdf_to_excel",
                user_id=admin.id,
            )
            print(f"Verification #1 (PDF vs Excel): status={v1.status}, score={v1.match_score}%")
        if "apex_cloud_1002_calc_error.pdf" in docs_by_name and "ap_ledger_q1.xlsx" in docs_by_name:
            v2 = run_verification(
                db,
                source_document_id=docs_by_name["apex_cloud_1002_calc_error.pdf"],
                target_document_id=docs_by_name["ap_ledger_q1.xlsx"],
                verification_type="pdf_to_excel",
                user_id=admin.id,
            )
            print(f"Verification #2 (PDF mismatch vs Excel): status={v2.status}, score={v2.match_score}%")


if __name__ == "__main__":
    main()
