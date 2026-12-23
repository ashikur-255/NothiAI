"""Invoice, line item, correction, validation, verification, job, search and analytics schemas."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _check_finite_decimal(v: Decimal | None) -> Decimal | None:
    if v is not None and not v.is_finite():
        raise ValueError("Numeric value must be finite")
    return v


class LineItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    line_number: int
    description: str | None = None
    quantity: Decimal | None = None
    unit_price: Decimal | None = None
    tax: Decimal | None = None
    line_total: Decimal | None = None
    confidence: float | None = None
    source_page: int | None = None


class LineItemUpdate(BaseModel):
    id: int | None = None
    line_number: int | None = None
    description: str | None = None
    quantity: Decimal | None = None
    unit_price: Decimal | None = None
    tax: Decimal | None = None
    line_total: Decimal | None = None

    @field_validator("quantity", "unit_price", "tax", "line_total")
    @classmethod
    def _validate_finite(cls, v: Decimal | None) -> Decimal | None:
        return _check_finite_decimal(v)


class DuplicateMatchOut(BaseModel):
    invoice_id: int
    document_id: int
    document_name: str | None = None
    file_type: str | None = None
    source_type: str
    match_kind: Literal["same_document", "duplicate_source_document", "cross_verification_pair"]
    total: Decimal | None = None
    currency: str | None = None
    created_at: datetime


class ValidationIssueOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    invoice_id: int
    document_id: int
    rule_code: str
    category: str
    field_name: str | None = None
    expected_value: str | None = None
    actual_value: str | None = None
    difference: str | None = None
    severity: str
    message: str
    status: str
    resolved_by_id: int | None = None
    resolved_at: datetime | None = None
    resolution_note: str | None = None
    created_at: datetime
    invoice_number: str | None = None
    document_name: str | None = None


class ValidationIssueResolve(BaseModel):
    status: Literal["open", "resolved", "ignored"]
    resolution_note: str | None = Field(default=None, max_length=1000)


class InvoiceCorrectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    invoice_id: int
    line_item_id: int | None = None
    field_name: str
    old_value: str | None = None
    new_value: str | None = None
    reason: str | None = None
    corrected_by_id: int | None = None
    corrected_by_name: str | None = None
    created_at: datetime


class InvoiceSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    document_id: int
    document_name: str | None = None
    source_type: str
    source_page_start: int | None = None
    source_page_end: int | None = None
    source_reference: str | None = None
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
    is_credit_note: bool
    extraction_provider: str | None = None
    extraction_model: str | None = None
    overall_confidence: float | None = None
    review_status: str
    validation_status: str
    is_duplicate: bool
    duplicate_of_id: int | None = None
    validation_error_count: int = 0
    created_at: datetime
    updated_at: datetime


class InvoiceDetailOut(InvoiceSummaryOut):
    prompt_version: str | None = None
    field_confidence: dict[str, float | None] | None = None
    field_sources: dict[str, int | None] | None = None
    uncertain_fields: list[str] | None = None
    extraction_warnings: list[str] | None = None
    original_values: dict[str, Any] | None = None
    reviewed_by_id: int | None = None
    reviewed_at: datetime | None = None
    calculated_subtotal: Decimal | None = None
    calculated_total: Decimal | None = None
    subtotal_manual_override: bool = False
    subtotal_discrepancy: Decimal | None = None
    duplicate_matches: list[DuplicateMatchOut] = Field(default_factory=list)
    line_items: list[LineItemOut] = Field(default_factory=list)
    validation_issues: list[ValidationIssueOut] = Field(default_factory=list)
    corrections: list[InvoiceCorrectionOut] = Field(default_factory=list)


class InvoicePatch(BaseModel):
    invoice_number: str | None = None
    invoice_date: date | None = None
    supplier_name: str | None = None
    customer_name: str | None = None
    subtotal: Decimal | None = None
    tax: Decimal | None = None
    discount: Decimal | None = None
    other_charges: Decimal | None = None
    total: Decimal | None = None
    currency: str | None = Field(default=None, max_length=10)
    is_credit_note: bool | None = None
    review_status: Literal["pending", "needs_review", "approved", "rejected"] | None = None
    line_items: list[LineItemUpdate] | None = None
    reason: str | None = Field(default=None, max_length=1000)

    @field_validator("subtotal", "tax", "discount", "other_charges", "total")
    @classmethod
    def _validate_finite(cls, v: Decimal | None) -> Decimal | None:
        return _check_finite_decimal(v)


class VerificationCreate(BaseModel):
    source_document_id: int
    target_document_id: int
    verification_type: str = Field(default="auto", min_length=1, max_length=32)
    notes: str | None = Field(default=None, max_length=1000)


class VerificationResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    record_key: str | None = None
    source_invoice_id: int | None = None
    target_invoice_id: int | None = None
    scope: str
    field_name: str
    source_value: str | None = None
    target_value: str | None = None
    status: str
    difference: str | None = None
    similarity: float | None = None
    note: str | None = None


class VerificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    verification_type: str
    source_document_id: int
    target_document_id: int
    source_document_name: str | None = None
    target_document_name: str | None = None
    status: str
    match_score: float | None = None
    summary: dict[str, Any] | None = None
    notes: str | None = None
    created_by_id: int | None = None
    created_at: datetime
    results: list[VerificationResultOut] = Field(default_factory=list)


class ProcessingJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    document_id: int
    document_name: str | None = None
    job_type: str
    status: str
    progress: int
    current_step: str | None = None
    task_id: str | None = None
    attempts: int
    max_attempts: int
    error_message: str | None = None
    error_details: dict[str, Any] | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class SearchHitOut(BaseModel):
    document_id: int
    document_name: str
    file_type: str
    document_status: str
    invoice_id: int | None = None
    invoice_number: str | None = None
    invoice_date: date | None = None
    supplier_name: str | None = None
    customer_name: str | None = None
    total: Decimal | None = None
    currency: str | None = None
    validation_status: str | None = None
    page_number: int | None = None
    snippet: str | None = None
    score: float
    match_type: str  # keyword | semantic | hybrid


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int | None = None
    user_email: str | None = None
    action: str
    entity_type: str
    entity_id: str | None = None
    details: dict[str, Any] | None = None
    ip_address: str | None = None
    created_at: datetime
