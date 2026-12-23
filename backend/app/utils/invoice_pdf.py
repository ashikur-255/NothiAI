"""Generate a clean, printable A4 PDF for a corrected/updated structured invoice.

Uses PyMuPDF `Story` HTML-to-PDF layout so line items wrap naturally and spill cleanly
across multiple A4 pages when needed. Never modifies or overwrites the original uploaded file.
"""
from __future__ import annotations

import html
import io
from datetime import datetime, timezone
from decimal import Decimal

import pymupdf

from app.schemas.invoice import InvoiceDetailOut
from app.utils.normalization import CURRENCY_DECIMALS

_CURRENCY_PREFIX = {
    "USD": "$",
    "EUR": "€",
    "GBP": "£",
    "BDT": "BDT ",
    "INR": "INR ",
    "JPY": "¥",
    "CAD": "C$",
    "AUD": "A$",
}


def _esc(val: object | None, fallback: str = "—") -> str:
    if val is None or str(val).strip() == "":
        return fallback
    return html.escape(str(val))


def _money(val: Decimal | None, currency: str | None) -> str:
    if val is None:
        return "—"
    code = (currency or "").upper()
    places = CURRENCY_DECIMALS.get(code, 2)
    fmt = f"{val:,.{places}f}"
    prefix = _CURRENCY_PREFIX.get(code, f"{code} " if code else "")
    return f"{prefix}{fmt}"


def _qty(val: Decimal | None) -> str:
    if val is None:
        return "—"
    txt = format(val.normalize(), "f")
    return txt


def render_corrected_invoice_pdf(detail: InvoiceDetailOut) -> bytes:
    """Render an executive A4 PDF representing the latest saved/corrected structured invoice."""
    cur = (detail.currency or "").upper() or "USD"
    inv_no = _esc(detail.invoice_number, f"#{detail.id}")
    status_label = _esc((detail.review_status or "pending").replace("_", " ").title())
    val_label = _esc((detail.validation_status or "valid").replace("_", " ").title())
    edit_count = len(detail.corrections or [])
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    # Build line items rows
    line_rows_html = []
    for li in detail.line_items:
        bg = "#f8fafc" if li.line_number % 2 == 0 else "#ffffff"
        line_rows_html.append(
            f"""
            <tr style="background:{bg};">
              <td style="padding:7px 8px;border-bottom:1px solid #e2e8f0;color:#64748b;text-align:center;">{li.line_number}</td>
              <td style="padding:7px 8px;border-bottom:1px solid #e2e8f0;color:#0f172a;font-weight:bold;">{_esc(li.description)}</td>
              <td style="padding:7px 8px;border-bottom:1px solid #e2e8f0;color:#334155;text-align:right;">{_qty(li.quantity)}</td>
              <td style="padding:7px 8px;border-bottom:1px solid #e2e8f0;color:#334155;text-align:right;">{_money(li.unit_price, cur)}</td>
              <td style="padding:7px 8px;border-bottom:1px solid #e2e8f0;color:#0f172a;font-weight:bold;text-align:right;">{_money(li.line_total, cur)}</td>
            </tr>
            """
        )
    if not line_rows_html:
        line_rows_html.append(
            '<tr><td colspan="5" style="padding:12px;text-align:center;color:#64748b;border-bottom:1px solid #e2e8f0;">No line items recorded.</td></tr>'
        )

    # Financial summary rows
    subtotal_note = " (Manual Override)" if detail.subtotal_manual_override else ""
    summary_rows = [
        (f"Subtotal{subtotal_note}", _money(detail.subtotal, cur)),
        ("VAT / Tax", _money(detail.tax if detail.tax is not None else Decimal("0"), cur)),
    ]
    if detail.other_charges is not None and detail.other_charges != 0:
        summary_rows.append(("Additional Charges", _money(detail.other_charges, cur)))
    if detail.discount is not None and detail.discount != 0:
        summary_rows.append(("Discount", f"-{_money(abs(detail.discount), cur)}"))

    summary_html = "".join(
        f"""
        <tr>
          <td style="padding:5px 10px;color:#475569;font-size:9.5pt;">{html.escape(k)}</td>
          <td style="padding:5px 10px;color:#0f172a;font-weight:bold;text-align:right;font-size:9.5pt;">{html.escape(v)}</td>
        </tr>
        """
        for k, v in summary_rows
    )

    # Recent corrections audit summary (up to 8 entries)
    audit_section = ""
    if detail.corrections:
        corr_rows = []
        for c in detail.corrections[:8]:
            who = _esc(c.corrected_by_name, "Reviewer")
            when = c.created_at.strftime("%Y-%m-%d %H:%M") if c.created_at else ""
            reason = f" — {_esc(c.reason)}" if c.reason else ""
            corr_rows.append(
                f"""
                <tr>
                  <td style="padding:4px 8px;border-bottom:1px solid #e2e8f0;font-weight:bold;color:#1e293b;">{_esc(c.field_name)}</td>
                  <td style="padding:4px 8px;border-bottom:1px solid #e2e8f0;color:#b91c1c;">{_esc(c.old_value, "null")}</td>
                  <td style="padding:4px 8px;border-bottom:1px solid #e2e8f0;color:#047857;font-weight:bold;">{_esc(c.new_value, "null")}</td>
                  <td style="padding:4px 8px;border-bottom:1px solid #e2e8f0;color:#475569;">{who} ({when}){reason}</td>
                </tr>
                """
            )
        audit_section = f"""
        <div style="margin-top:18px;">
          <div style="font-size:10pt;font-weight:bold;color:#051d47;margin-bottom:6px;border-bottom:1.5px solid #00a878;padding-bottom:3px;">
            Correction Audit Trail ({edit_count} recorded edit{"" if edit_count == 1 else "s"})
          </div>
          <table style="width:100%;border-collapse:collapse;font-size:8.2pt;">
            <thead>
              <tr style="background:#f1f5f9;color:#475569;">
                <th style="padding:5px 8px;text-align:left;">Field</th>
                <th style="padding:5px 8px;text-align:left;">Previous</th>
                <th style="padding:5px 8px;text-align:left;">Updated</th>
                <th style="padding:5px 8px;text-align:left;">Reviewer &amp; Reason</th>
              </tr>
            </thead>
            <tbody>{"".join(corr_rows)}</tbody>
          </table>
        </div>
        """

    html_doc = f"""
    <html>
    <head>
      <style>
        body {{ font-family: Helvetica, Arial, sans-serif; color: #0f172a; font-size: 9.5pt; margin: 0; padding: 0; }}
        table {{ border-collapse: collapse; }}
      </style>
    </head>
    <body>
      <!-- Corporate Navy & Teal Header -->
      <table style="width:100%;background:#051d47;color:#ffffff;border-radius:6px;">
        <tr>
          <td style="padding:16px 18px;">
            <div style="font-size:18pt;font-weight:bold;letter-spacing:0.3px;">
              Nothi<span style="color:#10b981;">AI</span>
            </div>
            <div style="font-size:8.5pt;color:#cbd5e1;margin-top:2px;">Smarter Documents. Faster Decisions.</div>
          </td>
          <td style="padding:16px 18px;text-align:right;vertical-align:middle;">
            <div style="font-size:14pt;font-weight:bold;color:#ffffff;">UPDATED INVOICE</div>
            <div style="font-size:9pt;color:#6ee7b7;margin-top:3px;">{inv_no} &middot; {status_label} &middot; {val_label}</div>
          </td>
        </tr>
      </table>
      <div style="height:3px;background:#00a878;margin-bottom:14px;"></div>

      <!-- Parties & Metadata -->
      <table style="width:100%;margin-bottom:14px;">
        <tr>
          <td style="width:50%;vertical-align:top;padding-right:8px;">
            <div style="background:#f8fafc;border:1px solid #e2e8f0;padding:10px 12px;">
              <div style="font-size:7.8pt;font-weight:bold;color:#64748b;text-transform:uppercase;">Supplier / Vendor</div>
              <div style="font-size:11pt;font-weight:bold;color:#051d47;margin-top:3px;">{_esc(detail.supplier_name)}</div>
              <div style="font-size:7.8pt;font-weight:bold;color:#64748b;text-transform:uppercase;margin-top:10px;">Buyer / Customer</div>
              <div style="font-size:10.5pt;font-weight:bold;color:#0f172a;margin-top:3px;">{_esc(detail.customer_name)}</div>
            </div>
          </td>
          <td style="width:50%;vertical-align:top;padding-left:8px;">
            <div style="background:#f8fafc;border:1px solid #e2e8f0;padding:10px 12px;">
              <table style="width:100%;font-size:9pt;">
                <tr>
                  <td style="padding:3px 0;color:#64748b;">Invoice Number:</td>
                  <td style="padding:3px 0;text-align:right;font-weight:bold;color:#0f172a;">{inv_no}</td>
                </tr>
                <tr>
                  <td style="padding:3px 0;color:#64748b;">Invoice Date:</td>
                  <td style="padding:3px 0;text-align:right;font-weight:bold;color:#0f172a;">{_esc(detail.invoice_date)}</td>
                </tr>
                <tr>
                  <td style="padding:3px 0;color:#64748b;">Currency:</td>
                  <td style="padding:3px 0;text-align:right;font-weight:bold;color:#0f172a;">{_esc(cur)}</td>
                </tr>
                <tr>
                  <td style="padding:3px 0;color:#64748b;">Source Document:</td>
                  <td style="padding:3px 0;text-align:right;color:#334155;">{_esc(detail.document_name)}</td>
                </tr>
                <tr>
                  <td style="padding:3px 0;color:#64748b;">Corrections Saved:</td>
                  <td style="padding:3px 0;text-align:right;font-weight:bold;color:#047857;">{edit_count}</td>
                </tr>
              </table>
            </div>
          </td>
        </tr>
      </table>

      <!-- Line Items Table -->
      <div style="font-size:10pt;font-weight:bold;color:#051d47;margin-bottom:6px;">
        Line Items ({len(detail.line_items)})
      </div>
      <table style="width:100%;border:1px solid #cbd5e1;font-size:9pt;">
        <thead>
          <tr style="background:#051d47;color:#ffffff;">
            <th style="padding:7px 8px;width:7%;text-align:center;">#</th>
            <th style="padding:7px 8px;width:45%;text-align:left;">Description</th>
            <th style="padding:7px 8px;width:12%;text-align:right;">Qty</th>
            <th style="padding:7px 8px;width:18%;text-align:right;">Unit Price</th>
            <th style="padding:7px 8px;width:18%;text-align:right;">Line Total</th>
          </tr>
        </thead>
        <tbody>
          {"".join(line_rows_html)}
        </tbody>
      </table>

      <!-- Totals Box -->
      <table style="width:100%;margin-top:14px;">
        <tr>
          <td style="width:52%;vertical-align:top;padding-right:10px;">
            <div style="font-size:8pt;color:#64748b;line-height:1.45;background:#f8fafc;border:1px solid #e2e8f0;padding:8px 10px;">
              <strong style="color:#0f172a;">Traceability Notice:</strong><br/>
              This PDF was generated from verified, corrected structured data in NothiAI on {generated_at}.
              The original uploaded source file (Document #{detail.document_id}) remains archived and unmodified.
            </div>
          </td>
          <td style="width:48%;vertical-align:top;">
            <table style="width:100%;border:1px solid #cbd5e1;background:#ffffff;">
              {summary_html}
              <tr style="background:#051d47;color:#ffffff;">
                <td style="padding:9px 10px;font-size:10.5pt;font-weight:bold;">Grand Total ({_esc(cur)})</td>
                <td style="padding:9px 10px;font-size:11pt;font-weight:bold;text-align:right;color:#6ee7b7;">{_money(detail.total, cur)}</td>
              </tr>
            </table>
          </td>
        </tr>
      </table>

      {audit_section}
    </body>
    </html>
    """

    story = pymupdf.Story(html=html_doc)
    writer_buf = io.BytesIO()
    mediabox = pymupdf.paper_rect("a4")
    content_rect = mediabox + (36, 36, -36, -36)

    writer = pymupdf.DocumentWriter(writer_buf)
    more = True
    while more:
        dev = writer.begin_page(mediabox)
        more, _ = story.place(content_rect)
        story.draw(dev)
        writer.end_page()
    writer.close()
    return writer_buf.getvalue()
