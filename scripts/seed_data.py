"""Seed script: creates a dev admin user and processes real Bangladeshi business documents through the full pipeline.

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

import openpyxl
import pymupdf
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
        page.insert_text((42, y), line, fontsize=10.5, fontname="helv")
        y += 16
    buf = io.BytesIO()
    doc.save(buf)
    doc.close()
    return buf.getvalue()


def _make_png(lines: list[str]) -> bytes:
    img = Image.new("RGB", (1500, max(900, 120 + len(lines) * 46)), (255, 255, 255))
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
    ws.title = "Dhaka_AP_Ledger_Q1"
    ws.append(["Invoice Number", "Invoice Date", "Supplier", "Customer", "Subtotal", "Tax", "Total", "Currency"])
    ws.append([
        "INV-BD-2026-1001", "2026-03-15", "Walton Hi-Tech Industries PLC",
        "Shwapno Super Shop Ltd.", 900000.00, 135000.00, 1035000.00, "BDT",
    ])
    ws.append([
        "INV-BD-2026-1002", "2026-03-20", "Square Pharmaceuticals PLC",
        "Lazz Pharma Distribution Ltd.", 200000.00, 30000.00, 230000.00, "BDT",
    ])
    ws.append([
        "INV-BD-2026-1003", "2026-03-22", "Sundarban Courier Service Ltd.",
        "Aarong Retail Enterprise", 85000.00, 12750.00, 97750.00, "BDT",
    ])
    ws.append([
        "INV-BD-2026-1005", "2026-03-28", "Bashundhara Paper Mills PLC",
        "Star Tech & Engineering Ltd.", 110000.00, 16500.00, 126500.00, "BDT",
    ])
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def main() -> None:
    if settings.ENVIRONMENT == "production":
        raise SystemExit("Refusing to run development seed_data.py in ENVIRONMENT=production.")
    init_db()
    admin_email = os.environ.get("SEED_ADMIN_EMAIL", "admin@nothiai.com.bd").strip().lower()
    admin_password = os.environ.get("SEED_ADMIN_PASSWORD") or secrets.token_urlsafe(14)
    admin_name = os.environ.get("SEED_ADMIN_NAME", "Ashikur Rahman")
    with SessionLocal() as db:
        admin = db.scalar(select(User).where(func.lower(User.email) == admin_email))
        if admin is None:
            admin = User(
                email=admin_email,
                full_name=admin_name,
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
                "walton_hitech_inv_1001.pdf",
                _make_pdf(
                    """TAX INVOICE (MUSHAK-6.3)
From: Walton Hi-Tech Industries PLC
Bill To: Shwapno Super Shop Ltd.
Invoice Number: INV-BD-2026-1001
Invoice Date: 2026-03-15
Currency: BDT

Description                             Qty    Unit Price       Line Total
Walton Non-Frost Refrigerator 265L      10     BDT 42,000.00    BDT 420,000.00
Walton Inverter Split AC 1.5 Ton        5      BDT 68,000.00    BDT 340,000.00
Walton LED Smart TV 43 Inch             4      BDT 35,000.00    BDT 140,000.00

Subtotal: BDT 900,000.00
VAT (15%): BDT 135,000.00
Grand Total: BDT 1,035,000.00
"""
                ),
            ),
            (
                "square_pharma_inv_1002_calc_error.pdf",
                _make_pdf(
                    """TAX INVOICE (MUSHAK-6.3)
From: Square Pharmaceuticals PLC
Bill To: Lazz Pharma Distribution Ltd.
Invoice Number: INV-BD-2026-1002
Invoice Date: 2026-03-20
Currency: BDT

Description                             Qty    Unit Price       Line Total
Napa Extend 665mg Carton (1000 Boxes)   5      BDT 24,000.00    BDT 120,000.00
Seclo 20mg Capsule Master Pack          2      BDT 40,000.00    BDT 80,000.00

Subtotal: BDT 200,000.00
VAT (15%): BDT 30,000.00
Grand Total: BDT 245,000.00
"""
                ),
            ),
            (
                "sundarban_courier_1003_scanned.pdf",
                _make_scanned_pdf(
                    [
                        "INVOICE",
                        "From: Sundarban Courier Service Ltd.",
                        "Bill To: Aarong Retail Enterprise",
                        "Invoice Number: INV-BD-2026-1003",
                        "Invoice Date: 2026-03-22",
                        "Currency: BDT",
                        "Subtotal: BDT 85,000.00",
                        "VAT: BDT 12,750.00",
                        "Grand Total: BDT 97,750.00",
                    ]
                ),
            ),
            (
                "pran_foods_1004_receipt.png",
                _make_png(
                    [
                        "INVOICE",
                        "From: PRAN-RFL Foods Ltd.",
                        "Bill To: Meena Bazar Supermarket Ltd.",
                        "Invoice Number: INV-BD-2026-1004",
                        "Invoice Date: 2026-03-25",
                        "Currency: BDT",
                        "Subtotal: BDT 160,000.00",
                        "VAT: BDT 24,000.00",
                        "Grand Total: BDT 184,000.00",
                    ]
                ),
            ),
            ("dhaka_ap_ledger_q1_2026.xlsx", _make_excel()),
            (
                "beximco_vendor_export_q1.csv",
                (
                    "Invoice Number,Invoice Date,Supplier,Customer,Subtotal,Tax,Total,Currency\n"
                    "INV-BD-2026-1001,2026-03-15,Walton Hi-Tech Industries PLC,Shwapno Super Shop Ltd.,900000.00,135000.00,1035000.00,BDT\n"
                    "INV-BD-2026-1004,2026-03-25,PRAN-RFL Foods Ltd.,Meena Bazar Supermarket Ltd.,160000.00,24000.00,184000.00,BDT\n"
                    "INV-BD-2026-1006,2026-03-29,Beximco Textiles & Apparel Ltd.,Apex Footwear Ltd.,500000.00,75000.00,575000.00,BDT\n"
                ).encode("utf-8"),
            ),
        ]

        res = upload_files(db, files, user_id=admin.id)
        print(f"Uploaded: {res.uploaded}, Duplicates: {res.duplicates}, Rejected: {res.rejected}")
        docs_by_name = {i.filename: i.document.id for i in res.items if i.document is not None}
        if "walton_hitech_inv_1001.pdf" in docs_by_name and "dhaka_ap_ledger_q1_2026.xlsx" in docs_by_name:
            v1 = run_verification(
                db,
                source_document_id=docs_by_name["walton_hitech_inv_1001.pdf"],
                target_document_id=docs_by_name["dhaka_ap_ledger_q1_2026.xlsx"],
                verification_type="pdf_to_excel",
                user_id=admin.id,
            )
            print(f"Verification #1 (Walton PDF vs Dhaka AP Excel): status={v1.status}, score={v1.match_score}%")
        if "square_pharma_inv_1002_calc_error.pdf" in docs_by_name and "dhaka_ap_ledger_q1_2026.xlsx" in docs_by_name:
            v2 = run_verification(
                db,
                source_document_id=docs_by_name["square_pharma_inv_1002_calc_error.pdf"],
                target_document_id=docs_by_name["dhaka_ap_ledger_q1_2026.xlsx"],
                verification_type="pdf_to_excel",
                user_id=admin.id,
            )
            print(f"Verification #2 (Square Pharma PDF mismatch vs Excel): status={v2.status}, score={v2.match_score}%")


if __name__ == "__main__":
    main()
