"""Wikiquote and Wikidata lookups (opt-in network). The fetcher is injectable so tests use canned data."""
from __future__ import annotations

import html
import json
import re
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Callable

from .textnorm import best_match, normalize

UA = "quote-vetter/0.2 (+https://github.com/ali-saad-khan/quote-vetter)"
Fetcher = Callable[[str], dict]

CATEGORY = {"quotes": "sourced", "sourced": "sourced", "unsourced": "unsourced", "disputed": "disputed",
            "attributed": "disputed", "misattributed": "misattributed"}


def http_fetch(url: str, timeout: float = 15.0) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:   # noqa: S310 - fixed https hosts only
        return json.loads(r.read().decode("utf-8"))


def _clean(s: str) -> str:
    s = re.sub(r"<ref[^>]*>.*?</ref>|<ref[^>]*/>", "", s, flags=re.S)
    for _ in range(4):
        s = re.sub(r"\{\{[^{}]*\}\}", "", s)
    s = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", s)
    s = re.sub(r"\[https?://\S+\s+([^\]]+)\]", r"\1", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = s.replace("'''", "").replace("''", "")
    return re.sub(r"\s+", " ", s).strip()


@dataclass
class WQEntry:
    text: str
    category: str           # sourced | unsourced | disputed | misattributed
    heading: str = ""
    cite: str = ""


def parse_wikiquote(wikitext: str) -> list[WQEntry]:
    """Split a Wikiquote author page into entries tagged by their top-level section."""
    entries: list[WQEntry] = []
    cat, heading, cur = None, "", None
    for raw in wikitext.splitlines():
        m2 = re.match(r"^==\s*([^=].*?)\s*==\s*$", raw)
        m3 = re.match(r"^===\s*([^=].*?)\s*===\s*$", raw)
        if m2:
            name = _clean(m2.group(1)).lower()
            cat = next((v for k, v in CATEGORY.items() if name == k), None)
            heading, cur = "", None
            continue
        if m3:
            heading, cur = _clean(m3.group(1)), None
            continue
        if cat is None:
            continue
        if re.match(r"^\*[^*]", raw):
            cur = WQEntry(_clean(raw[1:]), cat, heading)
            if cur.text:
                entries.append(cur)
        elif re.match(r"^\*\*[^*]", raw) and cur is not None:
            c = _clean(raw[2:])
            if c:
                cur.cite = (cur.cite + " " + c).strip()
    return entries


@dataclass
class WQResult:
    found: bool
    page: str = ""
    category: str = ""          # sourced | unsourced | disputed | misattributed | "" when not found
    similarity: float = 0.0
    cite: str = ""
    heading: str = ""
    matched_text: str = ""
    error: str = ""


def _wq_page(author: str, fetch: Fetcher) -> tuple[str, str]:
    base = "https://en.wikiquote.org/w/api.php?"
    def parse(title: str) -> dict:
        return fetch(base + urllib.parse.urlencode({"action": "parse", "page": title, "prop": "wikitext", "redirects": 1, "format": "json"}))
    data = parse(author.replace(" ", "_"))
    if "error" in data:
        s = fetch(base + urllib.parse.urlencode({"action": "opensearch", "search": author, "limit": 1, "format": "json"}))
        titles = s[1] if isinstance(s, list) and len(s) > 1 else []
        if not titles:
            return "", ""
        data = parse(titles[0].replace(" ", "_"))
        if "error" in data:
            return "", ""
    p = data.get("parse", {})
    return p.get("title", author), p.get("wikitext", {}).get("*", "")


def wikiquote_check(quote: str, author: str, fetch: Fetcher = http_fetch, threshold: float = 0.88) -> WQResult:
    try:
        title, text = _wq_page(author, fetch)
    except Exception as e:      # network or API failure must not crash a vetting run
        return WQResult(False, error=f"{type(e).__name__}: {e}")
    if not text:
        return WQResult(False, error=f"no Wikiquote page found for {author!r}")
    q = normalize(quote)
    best, best_e = 0.0, None
    for e in parse_wikiquote(text):
        s = best_match(q, normalize(e.text))
        if s > best or (s == best and best_e is not None and e.category in ("misattributed", "disputed")):
            best, best_e = s, e
    if best_e is None or best < threshold:
        return WQResult(False, page=title, similarity=round(best, 2))
    return WQResult(True, title, best_e.category, round(best, 2), best_e.cite, best_e.heading, best_e.text[:160])


@dataclass
class AuthorInfo:
    name: str = ""
    description: str = ""
    born: int | None = None
    died: int | None = None
    error: str = ""


def _year(claims: dict, prop: str) -> int | None:
    try:
        t = claims[prop][0]["mainsnak"]["datavalue"]["value"]["time"]      # "+1886-05-15T00:00:00Z"
        return int(re.match(r"[+-]?(\d+)", t).group(1))
    except (KeyError, IndexError, AttributeError, TypeError, ValueError):
        return None


def wikidata_author(name: str, fetch: Fetcher = http_fetch) -> AuthorInfo:
    base = "https://www.wikidata.org/w/api.php?"
    try:
        s = fetch(base + urllib.parse.urlencode({"action": "wbsearchentities", "search": name, "language": "en", "limit": 5, "format": "json"}))
        ids = [h["id"] for h in s.get("search", [])]
        if not ids:
            return AuthorInfo(error=f"no Wikidata entry for {name!r}")
        ent = fetch(base + urllib.parse.urlencode({"action": "wbgetentities", "ids": "|".join(ids), "props": "claims|labels|descriptions", "languages": "en", "format": "json"}))
        for i in ids:
            e = ent.get("entities", {}).get(i, {})
            claims = e.get("claims", {})
            is_human = any(c.get("mainsnak", {}).get("datavalue", {}).get("value", {}).get("id") == "Q5" for c in claims.get("P31", []))
            if is_human:
                return AuthorInfo(e.get("labels", {}).get("en", {}).get("value", name), e.get("descriptions", {}).get("en", {}).get("value", ""),
                                  _year(claims, "P569"), _year(claims, "P570"))
        return AuthorInfo(error=f"no person found for {name!r} on Wikidata")
    except Exception as e:
        return AuthorInfo(error=f"{type(e).__name__}: {e}")


@dataclass
class WSResult:
    found: bool
    page: str = ""
    url: str = ""
    similarity: float = 0.0
    author_match: bool = False
    error: str = ""


def _phrases(quote: str) -> list[str]:
    """Search phrases: the first and the longest line (about 8 words each), so a poem excerpt still finds its page."""
    lines = [normalize(x) for x in quote.splitlines() if normalize(x)] or [normalize(quote)]
    picks = [lines[0], max(lines, key=len)]
    out: list[str] = []
    for ln in picks:
        ph = " ".join(ln.split()[:8])
        if ph and ph not in out:
            out.append(ph)
    return out


def _html_text(h: str) -> str:
    h = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", h, flags=re.S)
    h = re.sub(r"<br\s*/?>|</p>|</div>|</li>", "\n", h)
    return html.unescape(re.sub(r"<[^>]+>", "", h))


def wikisource_check(quote: str, author: str, fetch: Fetcher = http_fetch, threshold: float = 0.88, pages: int = 3) -> WSResult:
    """Look for the exact wording in the full text of a Wikisource page. Wikisource transcribes whole works, so a
    match there is a stronger verbatim check than a Wikiquote excerpt. The page must also mention the author's surname."""
    base = "https://en.wikisource.org/w/api.php?"
    q = normalize(quote)
    surname = normalize(author).split()[-1] if normalize(author) else ""
    try:
        titles: list[str] = []
        for ph in _phrases(quote):
            res = fetch(base + urllib.parse.urlencode({"action": "query", "list": "search", "srsearch": f'"{ph}"', "srlimit": pages, "srnamespace": 0, "format": "json"}))
            for h in res.get("query", {}).get("search", []):
                if h["title"] not in titles:
                    titles.append(h["title"])
        best = WSResult(False)
        for t in titles[: pages * 2]:
            e = fetch(base + urllib.parse.urlencode({"action": "parse", "page": t, "prop": "text", "redirects": 1, "disableeditsection": 1, "format": "json"}))
            text = _html_text(e.get("parse", {}).get("text", {}).get("*", ""))   # TextExtracts is empty for poem pages
            sim = best_match(q, normalize(text))
            has_author = bool(surname) and surname in normalize(t + " " + text)
            better = (sim, has_author) > (best.similarity, best.author_match)
            if better:
                best = WSResult(sim >= threshold, t, "https://en.wikisource.org/wiki/" + urllib.parse.quote(t.replace(" ", "_")), round(sim, 2), has_author)
        return best
    except Exception as e:
        return WSResult(False, error=f"{type(e).__name__}: {e}")
