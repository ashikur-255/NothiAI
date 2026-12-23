"""Unified keyword & semantic search endpoint."""
from __future__ import annotations

import math
from datetime import date
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.database.connection import get_db
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.invoice import SearchHitOut
from app.services import search_service

router = APIRouter(prefix="/search", tags=["Search"])


@router.get("", response_model=PaginatedResponse[SearchHitOut])
def search(
    q: str = Query(default=""),
    mode: Literal["keyword", "semantic", "hybrid"] = Query(default="hybrid"),
    file_type: str | None = Query(default=None),
    status: str | None = Query(default=None),
    supplier: str | None = Query(default=None),
    currency: str | None = Query(default=None),
    validation_status: str | None = Query(default=None),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    min_total: Decimal | None = Query(default=None),
    max_total: Decimal | None = Query(default=None),
    sort_by: Literal["relevance", "date", "total", "newest"] = Query(default="relevance"),
    sort_dir: Literal["asc", "desc"] = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items, total = search_service.search_documents(
        db,
        q=q,
        mode=mode,
        file_type=file_type,
        status=status,
        supplier=supplier,
        currency=currency,
        validation_status=validation_status,
        date_from=date_from,
        date_to=date_to,
        min_total=min_total,
        max_total=max_total,
        sort_by=sort_by,
        sort_dir=sort_dir,
        page=page,
        page_size=page_size,
    )
    return PaginatedResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        pages=max(1, math.ceil(total / page_size)),
    )
