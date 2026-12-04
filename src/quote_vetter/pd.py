"""Public-domain arithmetic. Pure date maths; not legal advice."""
from __future__ import annotations

from datetime import date

PROFILES = {
    "life70": "Life + 70 years (EU, UK and many others)",
    "life50": "Life + 50 years (older or other terms; check your local law)",
    "us": "United States: works published 95+ years ago (published before 1 Jan of the year 95 years back)",
}


def _life(death_year: int | None, term: int, as_of: int) -> dict:
    if death_year is None:
        return {"status": "unknown", "why": "death year not known"}
    free_from = death_year + term + 1
    if as_of >= free_from:
        return {"status": "public_domain", "why": f"author died {death_year}; free since {free_from}"}
    return {"status": "protected", "why": f"author died {death_year}; protected until the end of {free_from - 1}"}


def _us(pub_year: int | None, death_year: int | None, as_of: int) -> dict:
    cutoff = as_of - 96                      # works published in or before this year are free (95-year term)
    if pub_year is not None:
        if pub_year <= cutoff:
            return {"status": "public_domain", "why": f"published {pub_year}; free in the US since {pub_year + 96}"}
        return {"status": "protected", "why": f"published {pub_year}; US term runs until the end of {pub_year + 95}"}
    if death_year is not None and death_year <= cutoff:
        return {"status": "likely_public_domain",
                "why": f"author died {death_year}, before the {cutoff + 1} cutoff, so anything published in their lifetime is free; "
                       "work first published after death may differ"}
    return {"status": "unknown", "why": "publication year not given"}


def pd_status(death_year: int | None = None, published_year: int | None = None, as_of: int | None = None) -> dict:
    """Status per profile: public_domain | likely_public_domain | protected | unknown."""
    as_of = as_of or date.today().year
    return {"life70": _life(death_year, 70, as_of), "life50": _life(death_year, 50, as_of),
            "us": _us(published_year, death_year, as_of), "as_of": as_of}
