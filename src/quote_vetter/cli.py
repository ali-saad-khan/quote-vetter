"""Command line interface."""
from __future__ import annotations

import argparse
import json
import sys

from . import __version__
from .vet import Verdict, vet_quote

ICON = {"safe": "SAFE  ", "review": "REVIEW", "avoid": "AVOID "}
COLOR = {"safe": "32", "review": "33", "avoid": "31"}


def items_from_file(path: str) -> list[dict]:
    """A list of {quote, author, death_year, published_year, source}, or one versereel spec ({title, author, stanzas})."""
    data = json.load(sys.stdin if path == "-" else open(path, encoding="utf-8"))
    if isinstance(data, dict) and "stanzas" in data:                       # versereel spec
        text = "\n".join(line for st in data["stanzas"] for line in st)
        return [{"quote": text, "author": data.get("author", ""), **{k: data[k] for k in ("death_year", "born_year", "published_year", "source") if k in data}}]
    if isinstance(data, dict):
        data = data.get("quotes", [])
    return list(data)


def render(v: Verdict, color: bool) -> str:
    tag = ICON[v.verdict]
    if color:
        tag = f"\033[{COLOR[v.verdict]}m{tag}\033[0m"
    first = v.quote.splitlines()[0] if v.quote else ""
    head = f"{tag}  {first[:70]}{'…' if len(v.quote) > 70 or len(v.quote.splitlines()) > 1 else ''}" + (f"  — {v.author}" if v.author else "")
    lines = [head] + [f"        {r}" for r in v.reasons]
    if v.credit:
        lines.append(f"        credit: {v.credit}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="quote-vetter", description="Vet a quote or poem before you publish it. Not legal advice.")
    ap.add_argument("quote", nargs="?", help="the quote text")
    ap.add_argument("--author", default="")
    ap.add_argument("--death", type=int, dest="death_year", help="author's death year")
    ap.add_argument("--born", type=int, dest="born_year")
    ap.add_argument("--published", type=int, dest="published_year", help="year the work was first published")
    ap.add_argument("--source", default="", help="the source you checked the exact wording against (counts as verified)")
    ap.add_argument("--online", action="store_true", help="check Wikiquote and Wikidata (network)")
    ap.add_argument("--profiles", default="life70,us", help="comma list from: life70, life50, us (default life70,us)")
    ap.add_argument("--as-of", type=int, dest="as_of", help="evaluate as of this year (default: this year)")
    ap.add_argument("--file", help="JSON file (or - for stdin): a list of quotes or a versereel spec")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--strict", action="store_true", help="exit 1 on review as well as 2 on avoid")
    ap.add_argument("--version", action="version", version=__version__)
    a = ap.parse_args(argv)
    profiles = tuple(p.strip() for p in a.profiles.split(",") if p.strip())
    jobs: list[dict] = []
    if a.file:
        jobs = items_from_file(a.file)
    if a.quote:
        jobs.append({"quote": a.quote, "author": a.author, "death_year": a.death_year, "born_year": a.born_year,
                     "published_year": a.published_year, "source": a.source})
    if not jobs:
        ap.error("give a quote or --file")
    verdicts = []
    for j in jobs:
        kw = {k: j.get(k) for k in ("death_year", "born_year", "published_year") if j.get(k) is not None}
        verdicts.append(vet_quote(j["quote"], j.get("author") or a.author, source=j.get("source") or a.source,
                                  online=a.online, profiles=profiles, as_of=a.as_of, **kw))
    if a.json:
        print(json.dumps([v.as_dict() for v in verdicts], indent=2, ensure_ascii=False))
    else:
        print("\n\n".join(render(v, sys.stdout.isatty()) for v in verdicts))
        print("\nNot legal advice. SAFE means public domain and the wording was checked against a source; REVIEW means a human must check.")
    worst = max((("safe", "review", "avoid").index(v.verdict) for v in verdicts), default=0)
    return 2 if worst == 2 else (1 if worst == 1 and a.strict else 0)


if __name__ == "__main__":
    sys.exit(main())
