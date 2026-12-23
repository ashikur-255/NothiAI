from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.connection import Base
from app.database.types import JSONType, utcnow
from app.models.base import InvoiceReviewStatus, Money, TimestampMixin, ValidationStatus

if TYPE_CHECKING:  # pragma: no cover
    from app.models.document import Document
    from app.models.line_item import InvoiceLineItem
    from app.models.validation import ValidationIssue


class Invoice(TimestampMixin, Base):
    __tablename__ = "invoices"
    __table_args__ = (
        Index("ix_invoice_number_supplier", "invoice_number_normalized", "supplier_normalized"),
        Index("ix_invoice_date_currency", "invoice_date", "currency"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    # 'document' = extracted from PDF/image text; 'spreadsheet' = parsed from a ledger row group.
    source_type: Mapped[str] = mapped_column(String(16), nullable=False, default="document")
    source_page_start: Mapped[int | None] = mapped_column(Integer)
    source_page_end: Mapped[int | None] = mapped_column(Integer)
    source_reference: Mapped[str | None] = mapped_column(String(255))  # e.g. "Sheet1!rows 2-5"

    invoice_number: Mapped[str | None] = mapped_column(String(128), index=True)
    invoice_number_normalized: Mapped[str | None] = mapped_column(String(128), index=True)
    invoice_date: Mapped[date | None] = mapped_column(Date, index=True)
    supplier_name: Mapped[str | None] = mapped_column(String(255), index=True)
    supplier_normalized: Mapped[str | None] = mapped_column(String(255), index=True)
    customer_name: Mapped[str | None] = mapped_column(String(255), index=True)
    subtotal: Mapped[Decimal | None] = mapped_column(Money)
    tax: Mapped[Decimal | None] = mapped_column(Money)
    discount: Mapped[Decimal | None] = mapped_column(Money)
    other_charges: Mapped[Decimal | None] = mapped_column(Money)
    total: Mapped[Decimal | None] = mapped_column(Money, index=True)
    currency: Mapped[str | None] = mapped_column(String(3), index=True)
    is_credit_note: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    extraction_provider: Mapped[str | None] = mapped_column(String(64))
    extraction_model: Mapped[str | None] = mapped_column(String(128))
    prompt_version: Mapped[str | None] = mapped_column(String(64))
    overall_confidence: Mapped[float | None] = mapped_column(Float)
    field_confidence: Mapped[dict | None] = mapped_column(JSONType)
    field_sources: Mapped[dict | None] = mapped_column(JSONType)
    uncertain_fields: Mapped[list | None] = mapped_column(JSONType)
    extraction_warnings: Mapped[list | None] = mapped_column(JSONType)
    original_values: Mapped[dict | None] = mapped_column(JSONType)

    review_status: Mapped[str] = mapped_column(String(32), nullable=False, default=InvoiceReviewStatus.PENDING.value, index=True)
    validation_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=ValidationStatus.NOT_VALIDATED.value, index=True
    )
    is_duplicate: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    duplicate_of_id: Mapped[int | None] = mapped_column(ForeignKey("invoices.id", ondelete="SET NULL"))
    reviewed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    document: Mapped["Document"] = relationship(back_populates="invoices")
    line_items: Mapped[list["InvoiceLineItem"]] = relationship(
        back_populates="invoice", cascade="all, delete-orphan", order_by="InvoiceLineItem.line_number"
    )
    validation_issues: Mapped[list["ValidationIssue"]] = relationship(
        back_populates="invoice", cascade="all, delete-orphan"
    )
    corrections: Mapped[list["InvoiceCorrection"]] = relationship(
        back_populates="invoice", cascade="all, delete-orphan", order_by="InvoiceCorrection.created_at.desc()"
    )


class InvoiceCorrection(Base):
    """Manual correction history (who changed what, from which value to which)."""

    __tablename__ = "invoice_corrections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False, index=True)
    line_item_id: Mapped[int | None] = mapped_column(ForeignKey("invoice_line_items.id", ondelete="SET NULL"))
    field_name: Mapped[str] = mapped_column(String(64), nullable=False)
    old_value: Mapped[str | None] = mapped_column(Text)
    new_value: Mapped[str | None] = mapped_column(Text)
    reason: Mapped[str | None] = mapped_column(Text)
    corrected_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    invoice: Mapped[Invoice] = relationship(back_populates="corrections")
