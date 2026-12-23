"""Portable column types with automatic pgvector detection on PostgreSQL."""
from __future__ import annotations

import json
from datetime import datetime, timezone

import numpy as np
from sqlalchemy import JSON, Text
from sqlalchemy.types import TypeDecorator

from app.core.config import settings

try:  # pgvector Python package is optional at import time
    from pgvector.sqlalchemy import Vector as PGVector
except Exception:  # pragma: no cover
    PGVector = None

# Runtime flag updated when connecting to PostgreSQL (True if `vector` extension is available).
_pgvector_available: bool | None = None


def set_pgvector_available(available: bool | None) -> None:
    global _pgvector_available
    _pgvector_available = available


def pgvector_enabled_for_dialect(dialect) -> bool:
    if dialect.name != "postgresql" or PGVector is None:
        return False
    if settings.USE_PGVECTOR == "false":
        return False
    if settings.USE_PGVECTOR == "true":
        return True
    # In offline DDL generation (_pgvector_available is None), emit VECTOR(dim) by default;
    # at runtime against a live PostgreSQL server, use the detected extension availability.
    return True if _pgvector_available is None else _pgvector_available


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class EmbeddingVector(TypeDecorator):
    """Uses pgvector `vector(dim)` on PostgreSQL when the `vector` extension is installed;
    otherwise stores JSON-encoded float vectors in TEXT (compatible with PostgreSQL without
    pgvector as well as SQLite).
    """

    impl = Text
    cache_ok = True

    def __init__(self, dim: int = 384, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.dim = dim

    def load_dialect_impl(self, dialect):
        if pgvector_enabled_for_dialect(dialect):
            return dialect.type_descriptor(PGVector(self.dim))
        return dialect.type_descriptor(Text())

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if pgvector_enabled_for_dialect(dialect):
            return PGVector(self.dim).bind_processor(dialect)(list(map(float, value)))
        return json.dumps([round(float(x), 6) for x in value])

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        if pgvector_enabled_for_dialect(dialect):
            result = PGVector(self.dim).result_processor(dialect, None)(value)
            return np.asarray(result, dtype=np.float32)
        if isinstance(value, (list, tuple, np.ndarray)):
            return np.asarray(value, dtype=np.float32)
        return np.asarray(json.loads(value), dtype=np.float32)


JSONType = JSON
