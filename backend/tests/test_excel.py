"""Tests for Excel processing (single sheet, multiple sheets, header detection, empty cells, corrupted)."""
from __future__ import annotations

from decimal import Decimal

import pytest

from app.core.exceptions import ProcessingError
from app.processors.excel_processor import ExcelProcessor
from app.services.extraction_service import extract_invoices_from_sheet
from tests.conftest import make_excel_workbook


def test_excel_multisheet_and_header_detection():
    data = make_excel_workbook(
        {
            "Invoices": [
                ["ACME Quarterly Invoice Register"],
                [],
                ["Invoice Number", "Invoice Date", "Supplier", "Customer", "Subtotal", "Tax", "Total", "Currency"],
                ["INV-2026-1001", "2026-03-15", "Acme Industrial Supplies Ltd.", "Horizon Manufacturing Corp.", "$600.00", "$60.00", "$660.00", "USD"],
                ["INV-2026-1002", "2026-03-20", "Apex Cloud Services Inc.", "Horizon Manufacturing Corp.", "1,500.00", "120.00", "1,620.00", "USD"],
                [None, None, None, None, None, None, None, None],
            ],
            "Summary": [
                ["Metric", "Value"],
                ["Total Invoices", 2],
                ["Total Value", 2280.0],
            ],
        }
    )
    doc = ExcelProcessor().process(data)
    assert doc.file_type == "excel"
    assert doc.page_count == 2
    assert len(doc.sheets) == 2
    inv_sheet = doc.sheets[0]
    assert inv_sheet.name == "Invoices"
    assert inv_sheet.header_row_index == 1  # blank row stripped before header detection
    assert inv_sheet.total_rows == 2
    assert inv_sheet.rows[0]["Total"] == 660.0
    assert inv_sheet.rows[1]["Total"] == 1620.0

    invoices = extract_invoices_from_sheet(inv_sheet)
    assert len(invoices) == 2
    assert invoices[0].invoice_number == "INV-2026-1001"
    assert invoices[0].total == Decimal("660")
    assert invoices[1].supplier_name == "Apex Cloud Services Inc."


def test_corrupted_excel_raises_processing_error():
    with pytest.raises(ProcessingError) as exc:
        ExcelProcessor().process(b"PK\x03\x04corrupted_xlsx_bytes")
    assert exc.value.code == "corrupted_file"
