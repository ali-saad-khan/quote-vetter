"""Combine the checks into one verdict."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

from . import pd as pdmod
from .known import BAD, match_known
from .sources import Fetcher, http_fetch, wikidata_author, wikiquote_check, wikisource_check
from .textnorm import normalize

ORDER = {"safe": 0, "review": 1, "avoid": 2}
OK_PD = ("public_domain", "likely_public_domain")


@dataclass
class Verdict:
    verdict: str = "safe"                     # safe | review | avoid
    quote: str = ""
    author: str = ""
    reasons: list[str] = field(default_factory=list)
    pd: dict = field(default_factory=dict)
    known: list[dict] = field(default_factory=list)
    source_check: dict = field(default_factory=dict)
    author_info: dict = field(default_factory=dict)
    credit: str = ""
    disclaimer: str = "A screen, not legal advice. Copyright terms vary by country and work."

    def raise_to(self, level: str, reason: str) -> None:
        if ORDER[level] > ORDER[self.verdict]:
            self.verdict = level
        self.reasons.append(f"[{level}] {reason}")

    def as_dict(self) -> dict:
        return asdict(self)


def vet_quote(quote: str, author: str = "", *, death_year: int | None = None, born_year: int | None = None,
              published_year: int | None = None, source: str = "", online: bool = False,
              profiles: tuple[str, ...] = ("life70", "us"), as_of: int | None = None, fetch: Fetcher = http_fetch) -> Verdict:
    v = Verdict(quote=quote.strip(), author=author.strip())
    if not normalize(quote):
        v.raise_to("avoid", "empty quote")
        return v
    verified = bool(source.strip())
    wq_ok = ws_ok = False   # which online source actually verified the wording (for the credit line)

    # 1. known misattributions (offline)
    for h in match_known(quote):
        v.known.append(vars(h))
        same_author = bool(author) and normalize(h.attributed_to.split("/")[0]) in normalize(author) or (bool(author) and normalize(author) in normalize(h.attributed_to))
        who = f"commonly credited to {h.attributed_to}"
        extra = f"; likely source: {h.true_source}" if h.true_source else ""
        if h.status in BAD:
            if same_author or not author:
                v.raise_to("avoid", f"{h.status}: {who}{extra}. {h.note} ({h.hint})")
            else:
                v.raise_to("review", f"matches a known {h.status} quote ({who}{extra}); check that {author!r} is the real source. {h.note}")
        else:
            v.raise_to("review", f"unverified attribution: {who}. {h.note} ({h.hint})")

    # 2. author facts (online only if the caller did not give them)
    if online and author and death_year is None:
        info = wikidata_author(author, fetch)
        v.author_info = vars(info)
        if info.died is not None:
            death_year = info.died
            born_year = born_year or info.born
            v.reasons.append(f"[info] death year {info.died} from Wikidata ({info.description or info.name}); confirm it is the right person")
        elif info.error:
            v.reasons.append(f"[info] Wikidata: {info.error}")

    # 3. public domain
    v.pd = pdmod.pd_status(death_year, published_year, as_of)
    for p in profiles:
        st = v.pd[p]
        if st["status"] == "protected":
            v.raise_to("avoid", f"{p}: still protected ({st['why']})")
        elif st["status"] == "unknown":
            v.raise_to("review", f"{p}: cannot tell ({st['why']}); give death_year / published_year or use online")
        elif st["status"] == "likely_public_domain":
            v.reasons.append(f"[info] {p}: likely public domain ({st['why']})")

    # 4. is this really what they wrote?
    if online and author:
        r = wikiquote_check(quote, author, fetch)
        v.source_check = vars(r)
        # Wikisource carries whole texts: a stronger verbatim check, and the way to verify a poem Wikiquote lacks.
        ws = None
        if not (r.found and r.category in ("misattributed", "disputed")):
            ws = wikisource_check(quote, author, fetch)
            v.source_check["wikisource"] = vars(ws)
        ws_ok = bool(ws and ws.found and ws.author_match and ws.similarity >= 0.97)

        def soft(msg: str) -> None:           # a Wikiquote gap does not matter once Wikisource verified the wording
            if ws_ok:
                v.reasons.append(f"[info] {msg}")
            else:
                v.raise_to("review", msg)

        if r.error and not r.found:
            soft(f"Wikiquote check failed: {r.error}")
        elif not r.found:
            soft(f"not found on Wikiquote's page for {r.page or author} (best similarity {r.similarity}); verbatim text unverified")
        elif r.category == "misattributed":
            v.raise_to("avoid", f"Wikiquote lists it as misattributed to {r.page} (similarity {r.similarity})")
        elif r.category == "disputed":
            v.raise_to("review", f"Wikiquote lists it as disputed or attributed only (similarity {r.similarity})")
        elif r.category == "unsourced":
            soft(f"on Wikiquote but without a source (similarity {r.similarity})")
        elif not r.cite:
            soft(f"listed on Wikiquote but without a citation line (similarity {r.similarity}); find the original source")
        else:
            verified = True
            wq_ok = True
            v.reasons.append(f"[ok] found on Wikiquote under sourced quotes (similarity {r.similarity}); cite: {r.cite or 'none shown'}")
            if r.similarity < 0.97:
                v.raise_to("review", f"wording differs slightly from Wikiquote (similarity {r.similarity}); compare word for word")
        if ws is not None and v.verdict != "avoid":
            if ws_ok:
                verified = True
                v.reasons.append(f"[ok] exact wording found in the Wikisource text of {ws.page} (similarity {ws.similarity}); {ws.url}")
            elif ws.found and ws.author_match:
                v.raise_to("review", f"close to the Wikisource text of {ws.page} but not exact (similarity {ws.similarity}); compare word for word: {ws.url}")
            elif ws.found:
                v.raise_to("review", f"wording found on Wikisource page {ws.page}, but the page does not mention {author!r}; check the author: {ws.url}")
            elif ws.error:
                v.reasons.append(f"[info] Wikisource check failed: {ws.error}")
    elif source.strip():
        v.reasons.append(f"[ok] verbatim source stated by you: {source.strip()}")
    if not verified:
        v.raise_to("review", "verbatim text not verified: use --online or state your source (--source)")

    # 5. credit line
    if author and v.verdict != "avoid":
        span = f" ({born_year}–{death_year})" if born_year and death_year else (f" (d. {death_year})" if death_year else "")
        pd_ok = all(v.pd[p]["status"] in OK_PD for p in profiles)
        bits = [f"{author}{span}" + (", public domain" if pd_ok else "")]
        if source.strip():
            bits.append(f"Source: {source.strip()}")
        elif wq_ok:                                  # name only a source that actually verified the wording
            bits.append(f"Source: Wikiquote ({v.source_check['page']})")
        elif ws_ok:
            bits.append(f"Source: Wikisource ({v.source_check['wikisource']['page']})")
        v.credit = ". ".join(bits)
    return v
