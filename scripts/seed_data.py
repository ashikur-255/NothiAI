"""Seed script: creates a dev admin user and processes realistic corporate Bangladeshi Mushak-6.3 VAT
invoices, scanned PDFs, PNG receipts, Excel AP ledgers, and CSV exports through the full pipeline.

All records are produced by running the actual processors, extractor, validator, and cross-verifier
on real generated documents — never inserted as fake mock data.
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


def _make_corporate_pdf(
    *,
    supplier: str,
    supplier_addr: str,
    supplier_bin: str,
    customer: str,
    customer_addr: str,
    invoice_no: str,
    invoice_date: str,
    items: list[tuple[str, str, str, str]],
    subtotal: str,
    vat_label: str,
    vat_amount: str,
    grand_total: str,
    accent: tuple[float, float, float] = (0.09, 0.24, 0.56),
) -> bytes:
    """Render a crisp, executive Bangladeshi Mushak-6.3 corporate tax invoice PDF."""
    doc = pymupdf.open()
    p = doc.new_page(width=595, height=842)
    slate_dark = (0.08, 0.12, 0.20)
    slate_mid = (0.35, 0.42, 0.52)
    border = (0.85, 0.88, 0.92)
    light_bg = (0.96, 0.97, 0.99)
    white = (1, 1, 1)

    # Top corporate banner
    p.draw_rect(pymupdf.Rect(0, 0, 595, 108), color=accent, fill=accent)
    p.insert_text((42, 46), supplier, fontsize=18, fontname="hebo", color=white)
    p.insert_text((42, 66), supplier_addr, fontsize=9.5, fontname="helv", color=(0.86, 0.91, 0.99))
    p.insert_text((42, 82), f"VAT BIN: {supplier_bin}", fontsize=9, fontname="helv", color=(0.86, 0.91, 0.99))

    p.draw_rect(pymupdf.Rect(408, 28, 553, 76), color=(0.25, 0.42, 0.78), fill=(0.14, 0.30, 0.65))
    p.insert_text((424, 50), "TAX INVOICE", fontsize=14, fontname="hebo", color=white)
    p.insert_text((424, 65), "MUSHAK-6.3 (BD)", fontsize=8.5, fontname="helv", color=(0.84, 0.91, 1.0))

    # Metadata & Parties cards (kept clean for both visual polish and deterministic text extraction)
    p.draw_rect(pymupdf.Rect(42, 130, 310, 232), color=border, fill=light_bg, width=0.8)
    p.insert_text((54, 150), f"From: {supplier}", fontsize=10, fontname="hebo", color=slate_dark)
    p.insert_text((54, 168), f"Bill To: {customer}", fontsize=10, fontname="hebo", color=slate_dark)
    p.insert_text((54, 186), customer_addr, fontsize=9, fontname="helv", color=slate_mid)
    p.insert_text((54, 214), "Payment Terms: Net 15 Days · BEFTN / RTGS", fontsize=8.5, fontname="helv", color=slate_mid)

    p.draw_rect(pymupdf.Rect(326, 130, 553, 232), color=border, fill=light_bg, width=0.8)
    p.insert_text((340, 154), f"Invoice Number: {invoice_no}", fontsize=10, fontname="hebo", color=slate_dark)
    p.insert_text((340, 174), f"Invoice Date: {invoice_date}", fontsize=10, fontname="helv", color=slate_dark)
    p.insert_text((340, 194), "Currency: BDT", fontsize=10, fontname="helv", color=slate_dark)
    p.insert_text((340, 214), "Status: Official Commercial Copy", fontsize=8.5, fontname="helv", color=slate_mid)

    # Line items table header
    y = 264
    p.draw_rect(pymupdf.Rect(42, y, 553, y + 26), color=slate_dark, fill=slate_dark)
    p.insert_text((52, y + 17), "Description", fontsize=9.5, fontname="hebo", color=white)
    p.insert_text((312, y + 17), "Qty", fontsize=9.5, fontname="hebo", color=white)
    p.insert_text((366, y + 17), "Unit Price", fontsize=9.5, fontname="hebo", color=white)
    p.insert_text((462, y + 17), "Line Total", fontsize=9.5, fontname="hebo", color=white)
    y += 26

    for idx, (desc, qty, price, total) in enumerate(items):
        row_bg = white if idx % 2 == 0 else light_bg
        p.draw_rect(pymupdf.Rect(42, y, 553, y + 28), color=border, fill=row_bg, width=0.6)
        p.insert_text((52, y + 18), desc, fontsize=9.5, fontname="helv", color=slate_dark)
        p.insert_text((312, y + 18), qty, fontsize=9.5, fontname="helv", color=slate_dark)
        p.insert_text((366, y + 18), f"BDT {price}", fontsize=9.5, fontname="helv", color=slate_dark)
        p.insert_text((462, y + 18), f"BDT {total}", fontsize=9.5, fontname="hebo", color=slate_dark)
        y += 28

    # Financial summary card
    sy = y + 24
    p.draw_rect(pymupdf.Rect(310, sy, 553, sy + 102), color=border, fill=light_bg, width=0.8)
    p.insert_text((326, sy + 24), f"Subtotal: BDT {subtotal}", fontsize=10.5, fontname="helv", color=slate_dark)
    p.insert_text((326, sy + 48), f"{vat_label}: BDT {vat_amount}", fontsize=10.5, fontname="helv", color=slate_dark)
    p.draw_rect(pymupdf.Rect(310, sy + 64, 553, sy + 102), color=accent, fill=accent)
    p.insert_text((326, sy + 88), f"Grand Total: BDT {grand_total}", fontsize=12, fontname="hebo", color=white)

    # Notes & Signatory footer
    fy = 690
    p.draw_line(pymupdf.Point(42, fy), pymupdf.Point(553, fy), color=border, width=0.8)
    p.insert_text((42, fy + 22), "Declaration: Certified that the particulars given above are true and correct under VAT Act 2012 (Bangladesh).", fontsize=8.5, fontname="helv", color=slate_mid)
    p.draw_line(pymupdf.Point(42, fy + 85), pymupdf.Point(200, fy + 85), color=slate_mid, width=0.7)
    p.insert_text((42, fy + 100), "Receiver Signature & Seal", fontsize=8.5, fontname="helv", color=slate_mid)
    p.draw_line(pymupdf.Point(395, fy + 85), pymupdf.Point(553, fy + 85), color=slate_mid, width=0.7)
    p.insert_text((395, fy + 100), "Authorized Signatory", fontsize=8.5, fontname="helv", color=slate_mid)

    buf = io.BytesIO()
    doc.save(buf)
    doc.close()
    return buf.getvalue()


def _font(size: int, bold: bool = False):
    candidates = (
        ["C:/Windows/Fonts/arialbd.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
        if bold
        else ["C:/Windows/Fonts/arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
    )
    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            continue
    return ImageFont.load_default()


def _make_corporate_invoice_png(
    *,
    supplier: str,
    supplier_addr: str,
    supplier_bin: str,
    customer: str,
    customer_addr: str,
    invoice_no: str,
    invoice_date: str,
    items: list[tuple[str, str, str, str]],
    subtotal: str,
    vat_amount: str,
    grand_total: str,
    accent: tuple[int, int, int] = (23, 62, 143),
) -> bytes:
    """Render a high-resolution corporate Bangladeshi invoice PNG that looks crisp visually and OCRs 100% cleanly."""
    w, h = 1500, 2120
    img = Image.new("RGB", (w, h), (255, 255, 255))
    d = ImageDraw.Draw(img)

    slate_dark = (20, 30, 50)
    slate_mid = (90, 106, 130)
    border = (212, 220, 232)
    light_bg = (245, 248, 252)

    # Header banner
    d.rectangle([0, 0, w, 250], fill=accent)
    d.text((85, 58), supplier, fill=(255, 255, 255), font=_font(48, bold=True))
    d.text((85, 128), supplier_addr, fill=(220, 232, 252), font=_font(26))
    d.text((85, 170), f"VAT BIN: {supplier_bin}", fill=(220, 232, 252), font=_font(24))

    d.rounded_rectangle([1070, 58, 1415, 190], radius=14, fill=(14, 42, 102), outline=(95, 135, 215), width=2)
    d.text((1118, 82), "TAX INVOICE", fill=(255, 255, 255), font=_font(36, bold=True))
    d.text((1118, 136), "MUSHAK-6.3 (BD)", fill=(195, 218, 255), font=_font(24))

    # Clean, high-contrast metadata block (large well-spaced typography for 100% accurate OCR)
    d.rounded_rectangle([85, 300, 1415, 760], radius=16, fill=light_bg, outline=border, width=2)
    y = 335
    meta_lines = [
        f"From: {supplier}",
        f"Bill To: {customer}",
        f"Delivery Address: {customer_addr}",
        f"Invoice Number: {invoice_no}",
        f"Invoice Date: {invoice_date}",
        "Currency: BDT",
    ]
    for ln in meta_lines:
        d.text((125, y), ln, fill=slate_dark, font=_font(32, bold=ln.startswith(("From:", "Bill To:", "Invoice Number:"))))
        y += 64

    # Table
    ty = 815
    d.rectangle([85, ty, 1415, ty + 72], fill=slate_dark)
    d.text((115, ty + 20), "Description", fill=(255, 255, 255), font=_font(28, bold=True))
    d.text((780, ty + 20), "Qty", fill=(255, 255, 255), font=_font(28, bold=True))
    d.text((920, ty + 20), "Unit Price", fill=(255, 255, 255), font=_font(28, bold=True))
    d.text((1170, ty + 20), "Line Total", fill=(255, 255, 255), font=_font(28, bold=True))
    ty += 72

    for idx, (desc, qty, price, total) in enumerate(items):
        bg = (255, 255, 255) if idx % 2 == 0 else light_bg
        d.rectangle([85, ty, 1415, ty + 76], fill=bg, outline=border, width=2)
        d.text((115, ty + 22), desc, fill=slate_dark, font=_font(28))
        d.text((780, ty + 22), qty, fill=slate_dark, font=_font(28))
        d.text((920, ty + 22), f"BDT {price}", fill=slate_dark, font=_font(28))
        d.text((1170, ty + 22), f"BDT {total}", fill=slate_dark, font=_font(28, bold=True))
        ty += 76

    # Totals summary box (high contrast dark text on light tint so OCR reads every digit effortlessly)
    sy = ty + 55
    d.rounded_rectangle([740, sy, 1415, sy + 270], radius=16, fill=light_bg, outline=accent, width=3)
    d.text((785, sy + 32), f"Subtotal: BDT {subtotal}", fill=slate_dark, font=_font(34))
    d.text((785, sy + 102), f"VAT (15%): BDT {vat_amount}", fill=slate_dark, font=_font(34))
    d.line([775, sy + 166, 1380, sy + 166], fill=accent, width=3)
    d.text((785, sy + 188), f"Grand Total: BDT {grand_total}", fill=accent, font=_font(38, bold=True))

    # Footer
    fy = 1780
    d.line([85, fy, 1415, fy], fill=border, width=2)
    d.text((85, fy + 35), "Certified true and correct under the Value Added Tax and Supplementary Duty Act, 2012 (Bangladesh).", fill=slate_mid, font=_font(24))
    d.line([85, fy + 185, 480, fy + 185], fill=slate_mid, width=2)
    d.text((85, fy + 205), "Receiver Signature & Stamp", fill=slate_mid, font=_font(24))
    d.line([1020, fy + 185, 1415, fy + 185], fill=slate_mid, width=2)
    d.text((1020, fy + 205), "Authorized Signatory", fill=slate_mid, font=_font(24))

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _png_to_scanned_pdf(png_bytes: bytes) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_image(page.rect, stream=png_bytes)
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

        walton_pdf = _make_corporate_pdf(
            supplier="Walton Hi-Tech Industries PLC",
            supplier_addr="Chandra, Kaliakoir, Gazipur-1751, Dhaka, Bangladesh",
            supplier_bin="000412891-0103",
            customer="Shwapno Super Shop Ltd.",
            customer_addr="ACI Centre, 245 Tejgaon Industrial Area, Dhaka-1208",
            invoice_no="INV-BD-2026-1001",
            invoice_date="2026-03-15",
            items=[
                ("Walton Non-Frost Refrigerator 265L", "10", "42,000.00", "420,000.00"),
                ("Walton Inverter Split AC 1.5 Ton", "5", "68,000.00", "340,000.00"),
                ("Walton LED Smart TV 43 Inch", "4", "35,000.00", "140,000.00"),
            ],
            subtotal="900,000.00",
            vat_label="VAT (15%)",
            vat_amount="135,000.00",
            grand_total="1,035,000.00",
            accent=(0.08, 0.25, 0.58),
        )

        square_pdf = _make_corporate_pdf(
            supplier="Square Pharmaceuticals PLC",
            supplier_addr="Square Centre, 48 Mohakhali C/A, Dhaka-1212, Bangladesh",
            supplier_bin="000189442-0201",
            customer="Lazz Pharma Distribution Ltd.",
            customer_addr="Kalabagan, Mirpur Road, Dhanmondi, Dhaka-1205",
            invoice_no="INV-BD-2026-1002",
            invoice_date="2026-03-20",
            items=[
                ("Napa Extend 665mg Carton (1000 Boxes)", "5", "24,000.00", "120,000.00"),
                ("Seclo 20mg Capsule Master Pack", "2", "40,000.00", "80,000.00"),
            ],
            subtotal="200,000.00",
            vat_label="VAT (15%)",
            vat_amount="30,000.00",
            grand_total="245,000.00",  # Deliberate 15,000 BDT calc error for validation & verification demo
            accent=(0.06, 0.38, 0.36),
        )

        sundarban_png = _make_corporate_invoice_png(
            supplier="Sundarban Courier Service Ltd.",
            supplier_addr="24/25 Dilkusha C/A, Motijheel, Dhaka-1000, Bangladesh",
            supplier_bin="000531094-0302",
            customer="Aarong Retail Enterprise",
            customer_addr="Aarong Centre, 346 Tejgaon I/A, Dhaka-1208",
            invoice_no="INV-BD-2026-1003",
            invoice_date="2026-03-22",
            items=[
                ("Dhaka-Chattogram Express Parcel Hub", "50", "1,000.00", "50,000.00"),
                ("Nationwide District COD Logistics", "35", "1,000.00", "35,000.00"),
            ],
            subtotal="85,000.00",
            vat_amount="12,750.00",
            grand_total="97,750.00",
            accent=(16, 78, 139),
        )
        sundarban_scanned_pdf = _png_to_scanned_pdf(sundarban_png)

        pran_png = _make_corporate_invoice_png(
            supplier="PRAN-RFL Foods Ltd.",
            supplier_addr="PRAN-RFL Center, 105 Pragati Sarani, Badda, Dhaka-1212",
            supplier_bin="000294815-0105",
            customer="Meena Bazar Supermarket Ltd.",
            customer_addr="House 44, Road 16, Dhanmondi, Dhaka-1209",
            invoice_no="INV-BD-2026-1004",
            invoice_date="2026-03-25",
            items=[
                ("PRAN Chinigura Aromatic Rice (50kg)", "20", "5,000.00", "100,000.00"),
                ("PRAN Frooto Mango Juice Master Case", "30", "2,000.00", "60,000.00"),
            ],
            subtotal="160,000.00",
            vat_amount="24,000.00",
            grand_total="184,000.00",
            accent=(180, 42, 42),
        )

        files = [
            ("walton_hitech_inv_1001.pdf", walton_pdf),
            ("square_pharma_inv_1002_calc_error.pdf", square_pdf),
            ("sundarban_courier_1003_scanned.pdf", sundarban_scanned_pdf),
            ("pran_foods_1004_receipt.png", pran_png),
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
