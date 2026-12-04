"""Offline list of well-known misattributed or unverified quotes."""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .textnorm import best_match, normalize, similarity

BAD = {"misattributed", "never-said", "altered"}


@dataclass
class KnownHit:
    fragment: str
    attributed_to: str
    status: str                 # misattributed | never-said | altered | unverified
    confidence: str
    note: str
    hint: str
    true_source: str = ""
    similarity: float = 1.0


@lru_cache(maxsize=1)
def _items() -> list[dict]:
    path = Path(__file__).parent / "data" / "misattributions.json"
    return json.loads(path.read_text(encoding="utf-8"))["items"]


def all_known() -> list[dict]:
    return list(_items())


def match_known(quote: str, threshold: float = 0.86) -> list[KnownHit]:
    q = normalize(quote)
    hits = []
    for it in _items():
        frag = normalize(it["fragment"])
        score = best_match(frag, q) if len(q) >= len(frag) else similarity(q, frag)
        if score >= threshold:
            hits.append(KnownHit(it["fragment"], it["attributed_to"], it["status"], it.get("confidence", ""),
                                 it.get("note", ""), it.get("hint", ""), it.get("true_source", ""), round(score, 2)))
    return hits
