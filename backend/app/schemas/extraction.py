"""Schemas for AI/heuristic extraction.

`LLMInvoiceResponse` is the strict contract the model must return (validated with Pydantic).
`ExtractedInvoice` is the normalized, grounded internal result persisted to the database.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

INVOICE_FIELDS = (
    "invoice_number",
    "invoice_date",
    "supplier_name",
    "customer_name",
    "subtotal",
    "tax",
    "discount",
    "other_charges",
    "total",
    "currency",
)
AMOUNT_FIELDS = ("subtotal", "tax", "discount", "other_charges", "total")


def _coerce_scalar(v: Any) -> Any:
    if v is None:
        return None
    if isinstance(v, bool):
        raise ValueError("boolean is not a valid field value")
    if isinstance(v, (int, float, Decimal)):
        return str(v)
    if isinstance(v, str):
        s = v.strip()
        return None if s.lower() in {"", "null", "none", "n/a", "unknown", "not found"} else s
    raise ValueError(f"unsupported value type {type(v).__name__}")


class FieldValue(BaseModel):
    model_config = ConfigDict(extra="ignore")

    value: str | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    page: int | None = Field(default=None, ge=1)

    @field_validator("value", mode="before")
    @classmethod
    def _coerce(cls, v):  # noqa: N805
        return _coerce_scalar(v)

    @field_validator("confidence", mode="before")
    @classmethod
    def _conf(cls, v):  # noqa: N805
        if v is None:
            return None
        v = float(v)
        return v / 100.0 if 1.0 < v <= 100.0 else v


class LLMLineItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    description: str | None = None
    quantity: str | None = None
    unit_price: str | None = None
    tax: str | None = None
    line_total: str | None = None
    page: int | None = Field(default=None, ge=1)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)

    @field_validator("description", "quantity", "unit_price", "tax", "line_total", mode="before")
    @classmethod
    def _coerce(cls, v):  # noqa: N805
        return _coerce_scalar(v)


class LLMInvoiceResponse(BaseModel):
    """Strict model output contract. Every header field is required (may hold a null value)."""

    model_config = ConfigDict(extra="ignore")

    document_type: Literal["invoice", "receipt", "credit_note", "other"] = "invoice"
    invoice_number: FieldValue
    invoice_date: FieldValue
    supplier_name: FieldValue
    customer_name: FieldValue
    subtotal: FieldValue
    tax: FieldValue
    discount: FieldValue = Field(default_factory=FieldValue)
    other_charges: FieldValue = Field(default_factory=FieldValue)
    total: FieldValue
    currency: FieldValue
    line_items: list[LLMLineItem] = Field(default_factory=list)
    uncertain_fields: list[str] = Field(default_factory=list)
    notes: str | None = None


class ExtractedLineItem(BaseModel):
    line_number: int
    description: str | None = None
    quantity: Decimal | None = None
    unit_price: Decimal | None = None
    tax: Decimal | None = None
    line_total: Decimal | None = None
    confidence: float | None = None
    source_page: int | None = None


class ExtractedInvoice(BaseModel):
    document_type: str = "invoice"
    invoice_number: str | None = None
    invoice_date: date | None = None
    supplier_name: str | None = None
    customer_name: str | None = None
    subtotal: Decimal | None = None
    tax: Decimal | None = None
    discount: Decimal | None = None
    other_charges: Decimal | None = None
    total: Decimal | None = None
    currency: str | None = None
    is_credit_note: bool = False
    line_items: list[ExtractedLineItem] = Field(default_factory=list)
    field_confidence: dict[str, float | None] = Field(default_factory=dict)
    field_sources: dict[str, int | None] = Field(default_factory=dict)
    uncertain_fields: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    raw_values: dict[str, str | None] = Field(default_factory=dict)
    provider: str = "heuristic"
    model: str | None = None
    prompt_version: str | None = None
    source_page_start: int | None = None
    source_page_end: int | None = None
    source_reference: str | None = None
    source_type: str = "document"

    @property
    def has_content(self) -> bool:
        return any(
            getattr(self, f) is not None for f in ("invoice_number", "total", "subtotal", "supplier_name", "invoice_date")
        ) or bool(self.line_items)

    @property
    def overall_confidence(self) -> float | None:
        vals = [v for k, v in self.field_confidence.items() if v is not None and getattr(self, k, None) is not None]
        return round(sum(vals) / len(vals), 3) if vals else None
