"""File storage abstraction. Local filesystem in development; the interface mirrors an S3-style
object store (put/get/delete by key) so an S3/MinIO implementation can be dropped in for production.
"""
from __future__ import annotations

import os
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol

from app.core.config import settings


class StorageBackend(Protocol):
    def put(self, key: str, data: bytes) -> None: ...
    def get(self, key: str) -> bytes: ...
    def delete(self, key: str) -> None: ...
    def path_for(self, key: str) -> Path: ...
    def exists(self, key: str) -> bool: ...


class LocalStorage:
    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        for sub in ("uploads", "processed", "temporary"):
            (self.root / sub).mkdir(parents=True, exist_ok=True)

    def path_for(self, key: str) -> Path:
        path = (self.root / key).resolve()
        if self.root not in path.parents:
            raise ValueError("Invalid storage key")  # path traversal guard
        return path

    def put(self, key: str, data: bytes) -> None:
        path = self.path_for(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".part")
        with open(tmp, "wb") as fh:
            fh.write(data)
        os.replace(tmp, path)

    def get(self, key: str) -> bytes:
        return self.path_for(key).read_bytes()

    def delete(self, key: str) -> None:
        path = self.path_for(key)
        if path.exists():
            path.unlink()

    def exists(self, key: str) -> bool:
        return self.path_for(key).exists()


_SAFE = re.compile(r"[^A-Za-z0-9._-]+")


def safe_filename(name: str) -> str:
    base = os.path.basename(name.replace("\\", "/"))
    base = _SAFE.sub("_", base).strip("._") or "file"
    return base[:150]


def build_upload_key(extension: str) -> str:
    now = datetime.now(timezone.utc)
    # Random object names: original filenames never touch the filesystem path.
    return f"uploads/{now:%Y/%m/%d}/{uuid.uuid4().hex}.{extension}"


_storage: LocalStorage | None = None


def get_storage() -> LocalStorage:
    global _storage
    if _storage is None or _storage.root != Path(settings.STORAGE_ROOT).resolve():
        _storage = LocalStorage(settings.STORAGE_ROOT)
    return _storage
