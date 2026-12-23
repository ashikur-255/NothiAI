"""Tests for CSV processing: delimiter/encoding detection, missing values, normalization, large & corrupt CSV."""
from __future__ import annotations

import pytest

from app.core.exceptions import ProcessingError
from app.processors.csv_processor import CSVProcessor


def test_csv_semicolon_utf8_bom_and_missing_values():
    raw = (
        "\ufeffInvoice Number;Invoice Date;Supplier;Subtotal;Tax;Total;Currency\n"
        "INV-01;2026-01-10;Nordic Parts GmbH;100.00;19.00;119.00;EUR\n"
        "INV-02;2026-01-11;Nordic Parts GmbH;250.00;;250.00;EUR\n"
    ).encode("utf-8")
    doc = CSVProcessor().process(raw)
    assert doc.file_type == "csv"
    assert doc.metadata["delimiter"] == ";"
    assert doc.metadata["rows"] == 2
    assert doc.metadata["missing_values"] == 1
    assert doc.sheets[0].rows[0]["Total"] == 119.0
    assert doc.sheets[0].rows[1]["Tax"] is None


def test_csv_large_file_handling():
    header = "Invoice Number,Supplier,Total,Currency\n"
    rows = "".join(f"INV-{i:05d},Supplier {i % 10},{100 + i}.50,USD\n" for i in range(2500))
    doc = CSVProcessor().process((header + rows).encode("utf-8"))
    assert doc.sheets[0].total_rows == 2500


def test_csv_binary_rejected():
    with pytest.raises(ProcessingError) as exc:
        CSVProcessor().process(b"\x00\x01\x02\x03binarygarbage")
    assert exc.value.code == "corrupted_file"
