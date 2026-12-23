from __future__ import annotations

from sqlalchemy import Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.connection import Base
from app.database.types import JSONType
from app.models.base import TimestampMixin


class CrossVerification(TimestampMixin, Base):
    __tablename__ = "cross_verifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    verification_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # pdf_to_pdf | pdf_to_excel
    source_document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    target_document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    match_score: Mapped[float | None] = mapped_column(Float)
    summary: Mapped[dict | None] = mapped_column(JSONType)
    notes: Mapped[str | None] = mapped_column(Text)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    results: Mapped[list["VerificationResult"]] = relationship(
        back_populates="verification", cascade="all, delete-orphan", order_by="VerificationResult.id"
    )


class VerificationResult(Base):
    """Field-level comparison row of a cross verification."""

    __tablename__ = "verification_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    verification_id: Mapped[int] = mapped_column(
        ForeignKey("cross_verifications.id", ondelete="CASCADE"), nullable=False, index=True
    )
    record_key: Mapped[str | None] = mapped_column(String(255))
    source_invoice_id: Mapped[int | None] = mapped_column(ForeignKey("invoices.id", ondelete="SET NULL"))
    target_invoice_id: Mapped[int | None] = mapped_column(ForeignKey("invoices.id", ondelete="SET NULL"))
    scope: Mapped[str] = mapped_column(String(16), nullable=False, default="field")  # record | field | line_item
    field_name: Mapped[str] = mapped_column(String(64), nullable=False)
    source_value: Mapped[str | None] = mapped_column(Text)
    target_value: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    difference: Mapped[str | None] = mapped_column(String(64))
    similarity: Mapped[float | None] = mapped_column(Float)
    note: Mapped[str | None] = mapped_column(Text)

    verification: Mapped[CrossVerification] = relationship(back_populates="results")
