"""A local, deterministic text embedder: hashed word and word-pair counts, L2-normalised.

It needs no model download and no network, and gives the same vector for the same text on every machine, which keeps
retrieval tests exact. It matches on shared wording, not on meaning. A real embedding model can replace `embed` later
as long as it returns EMBEDDING_DIM floats (the passage table is created for 1024).
"""
from __future__ import annotations

import hashlib
import math
import re

from app.db.models import EMBEDDING_DIM

_WORD = re.compile(r"[a-z0-9]+")
STOP = frozenset("a an and are as at be by for from in is it of on or that the this to with".split())


def _slot(token: str) -> tuple[int, float]:
    h = hashlib.blake2b(token.encode(), digest_size=8).digest()
    n = int.from_bytes(h, "big")
    return n % EMBEDDING_DIM, 1.0 if (n >> 63) & 1 else -1.0   # signed hashing keeps collisions from piling up


def embed(text: str) -> list[float]:
    words = [w for w in _WORD.findall(text.lower()) if w not in STOP]
    tokens = words + [f"{a} {b}" for a, b in zip(words, words[1:], strict=False)]
    vec = [0.0] * EMBEDDING_DIM
    for t in tokens:
        i, sign = _slot(t)
        vec[i] += sign
    norm = math.sqrt(sum(x * x for x in vec))
    return [x / norm for x in vec] if norm else vec
