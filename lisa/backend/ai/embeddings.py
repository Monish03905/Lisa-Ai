"""Embeddings: provider-backed when available, deterministic local fallback."""

from __future__ import annotations

import hashlib
import re

import numpy as np

LOCAL_DIM = 384
_WORD = re.compile(r"[a-z0-9]+", re.I)


class LocalHashEmbedder:
    """Deterministic bag-of-words + character n-gram hashing.

    This is not a neural model, but it is real, offline, dependency-free and
    stable across runs, so semantic-ish overlap search still works without an
    API key. Provider embeddings are preferred whenever configured.
    """

    name = 'local-hash-384'

    def __init__(self, dim: int = LOCAL_DIM) -> None:
        self.dim = dim

    def _vector(self, text: str) -> np.ndarray:
        vector = np.zeros(self.dim, dtype=np.float32)
        lowered = (text or '').lower()
        words = _WORD.findall(lowered)
        for word in words:
            digest = hashlib.blake2b(word.encode('utf-8'), digest_size=8).digest()
            index = int.from_bytes(digest[:4], 'little') % self.dim
            vector[index] += 1.0
            for size in (4, 5):
                padded = f'#{word}#'
                for start in range(max(1, len(padded) - size + 1)):
                    gram = padded[start:start + size]
                    h = hashlib.blake2b(gram.encode('utf-8'), digest_size=8).digest()
                    vector[int.from_bytes(h[:4], 'little') % self.dim] += 0.35
        norm = float(np.linalg.norm(vector))
        if norm == 0:
            return vector
        return vector / norm

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._vector(text).tolist() for text in texts]


def encode(vector: list[float] | np.ndarray) -> bytes:
    return np.asarray(vector, dtype=np.float32).tobytes()


def decode(blob: bytes | None) -> np.ndarray | None:
    if not blob:
        return None
    try:
        return np.frombuffer(blob, dtype=np.float32)
    except (TypeError, ValueError):
        return None


def cosine(left: np.ndarray | None, right: np.ndarray | None) -> float:
    if left is None or right is None or left.size != right.size or left.size == 0:
        return 0.0
    left_norm = float(np.linalg.norm(left))
    right_norm = float(np.linalg.norm(right))
    if not left_norm or not right_norm:
        return 0.0
    return float(np.dot(left, right) / (left_norm * right_norm))
