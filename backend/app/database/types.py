"""Portable column types."""
from __future__ import annotations

import json
from datetime import datetime, timezone

import numpy as np
from sqlalchemy import JSON, Text
from sqlalchemy.types import TypeDecorator

try:  # pgvector is optional at import time (SQLite dev/test does not need it)
    from pgvector.sqlalchemy import Vector as PGVector
except Exception:  # pragma: no cover
    PGVector = None


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class EmbeddingVector(TypeDecorator):
    """pgvector `vector(dim)` on PostgreSQL, JSON-encoded text elsewhere."""

    impl = Text
    cache_ok = True

    def __init__(self, dim: int = 384, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.dim = dim

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql" and PGVector is not None:
            return dialect.type_descriptor(PGVector(self.dim))
        return dialect.type_descriptor(Text())

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if dialect.name == "postgresql" and PGVector is not None:
            return PGVector(self.dim).bind_processor(dialect)(list(map(float, value)))
        return json.dumps([round(float(x), 6) for x in value])

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        if dialect.name == "postgresql" and PGVector is not None:
            result = PGVector(self.dim).result_processor(dialect, None)(value)
            return np.asarray(result, dtype=np.float32)
        return np.asarray(json.loads(value), dtype=np.float32)


JSONType = JSON
