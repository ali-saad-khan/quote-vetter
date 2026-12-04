"""Text normalising and fuzzy matching, standard library only."""
from __future__ import annotations

import difflib
import re
import unicodedata

_PUNCT = re.compile(r"[^\w\s]", re.UNICODE)
_WS = re.compile(r"\s+")


def normalize(text: str) -> str:
    """Lowercase, strip accents, punctuation and extra whitespace so 'Hope' and 'hope,' match."""
    t = unicodedata.normalize("NFKD", text)
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = t.replace("’", "'").replace("‘", "'").replace("’", "'")
    t = t.replace("'", "")                       # don't -> dont, so curly and straight quotes agree
    t = _PUNCT.sub(" ", t.lower())
    return _WS.sub(" ", t).strip()


def similarity(a: str, b: str) -> float:
    """0..1 similarity of two normalized strings."""
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    if sm.real_quick_ratio() < 0.5 or sm.quick_ratio() < 0.5:
        return 0.0
    return sm.ratio()


def best_match(needle: str, haystack: str) -> float:
    """How well `needle` (normalized) is contained in `haystack` (normalized): 1.0 if a substring, else the best
    fuzzy ratio against same-length windows (word aligned)."""
    if not needle or not haystack:
        return 0.0
    if needle in haystack:
        return 1.0
    if needle.startswith(haystack) or haystack in needle:
        # the listed text is a fragment of the quote we were given: partial, scale by coverage
        return len(haystack) / len(needle) if len(haystack) / len(needle) >= 0.6 else 0.0
    nw, hw = needle.split(), haystack.split()
    if len(hw) < len(nw):
        return similarity(needle, haystack)
    best = 0.0
    for i in range(0, len(hw) - len(nw) + 1):
        best = max(best, similarity(needle, " ".join(hw[i:i + len(nw)])))
        if best >= 0.99:
            break
    return best
