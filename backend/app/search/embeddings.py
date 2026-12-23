"""Embedding generation & text chunking for semantic search.

* Production with API key: OpenAI or Gemini embeddings via HTTPS.
* Local default (no external key required): deterministic L2-normalized feature-hashing vectors
  over word unigrams, bigrams and character 3-5-grams into EMBEDDING_DIM dimensions. This enables
  real cosine-similarity semantic/fuzzy retrieval both in PostgreSQL pgvector and SQLite.
"""
from __future__ import annotations

import hashlib
import math
import re
from typing import Iterable

import httpx
import numpy as np

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def chunk_text(text: str, chunk_size: int | None = None, overlap: int | None = None) -> list[str]:
    size = chunk_size or settings.CHUNK_SIZE_CHARS
    ov = overlap or settings.CHUNK_OVERLAP_CHARS
    cleaned = re.sub(r"\s+", " ", (text or "")).strip()
    if not cleaned:
        return []
    if len(cleaned) <= size:
        return [cleaned]
    chunks: list[str] = []
    start = 0
    step = max(size - ov, 100)
    while start < len(cleaned):
        end = min(start + size, len(cleaned))
        chunk = cleaned[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= len(cleaned):
            break
        start += step
    return chunks


def _hash_feature(feature: str, dim: int) -> tuple[int, float]:
    digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
    val = int.from_bytes(digest, "little")
    idx = val % dim
    sign = 1.0 if ((val >> 63) & 1) == 0 else -1.0
    return idx, sign


def local_embed(text: str, dim: int | None = None) -> list[float]:
    d = dim or settings.EMBEDDING_DIM
    vec = np.zeros(d, dtype=np.float32)
    tokens = _TOKEN_RE.findall((text or "").lower())
    if not tokens:
        return vec.tolist()
    # Word unigrams (weight 2.0)
    for tok in tokens:
        idx, sign = _hash_feature(f"w:{tok}", d)
        vec[idx] += 2.0 * sign
        # Character trigrams/4-grams for morphological & fuzzy matching
        if len(tok) >= 4:
            padded = f"<{tok}>"
            for n in (3, 4):
                for i in range(len(padded) - n + 1):
                    idx_g, sign_g = _hash_feature(f"c{n}:{padded[i : i + n]}", d)
                    vec[idx_g] += 0.6 * sign_g
    # Word bigrams (weight 1.5)
    for a, b in zip(tokens, tokens[1:]):
        idx, sign = _hash_feature(f"b:{a}_{b}", d)
        vec[idx] += 1.5 * sign
    norm = float(np.linalg.norm(vec))
    if norm > 0:
        vec /= norm
    return vec.tolist()


def embed_texts(texts: Iterable[str]) -> tuple[list[list[float]], str]:
    items = list(texts)
    if not items:
        return [], "local-hash-v1"
    provider = settings.EMBEDDING_PROVIDER
    api_key = settings.EMBEDDING_API_KEY or settings.LLM_API_KEY
    if provider == "openai" and api_key:
        model = settings.EMBEDDING_MODEL or "text-embedding-3-small"
        try:
            with httpx.Client(timeout=45.0) as client:
                resp = client.post(
                    "https://api.openai.com/v1/embeddings",
                    headers={"Authorization": f"Bearer {api_key}"},
                    json={"model": model, "input": items, "dimensions": settings.EMBEDDING_DIM},
                )
                resp.raise_for_status()
                data = resp.json()["data"]
                data.sort(key=lambda x: x["index"])
                return [row["embedding"] for row in data], f"openai:{model}"
        except Exception as exc:
            logger.warning("OpenAI embedding failed (%s); falling back to local embeddings", exc)
    elif provider == "gemini" and api_key:
        model = settings.EMBEDDING_MODEL or "text-embedding-004"
        try:
            vectors = []
            with httpx.Client(timeout=45.0) as client:
                for text in items:
                    resp = client.post(
                        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:embedContent",
                        headers={"x-goog-api-key": api_key},
                        json={"content": {"parts": [{"text": text}]}, "outputDimensionality": settings.EMBEDDING_DIM},
                    )
                    resp.raise_for_status()
                    vectors.append(resp.json()["embedding"]["values"])
            return vectors, f"gemini:{model}"
        except Exception as exc:
            logger.warning("Gemini embedding failed (%s); falling back to local embeddings", exc)
    return [local_embed(t, settings.EMBEDDING_DIM) for t in items], f"local-hash-{settings.EMBEDDING_DIM}"


def cosine_similarity(a: np.ndarray | list[float], b: np.ndarray | list[float]) -> float:
    va = np.asarray(a, dtype=np.float32)
    vb = np.asarray(b, dtype=np.float32)
    na = float(np.linalg.norm(va))
    nb = float(np.linalg.norm(vb))
    if na == 0.0 or nb == 0.0 or math.isnan(na) or math.isnan(nb):
        return 0.0
    return float(np.dot(va, vb) / (na * nb))
