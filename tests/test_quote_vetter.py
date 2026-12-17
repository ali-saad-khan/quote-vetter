import json
from pathlib import Path

import pytest

from quote_vetter import match_known, pd_status, vet_quote
from quote_vetter.cli import items_from_file, main
from quote_vetter.sources import parse_wikiquote, wikidata_author, wikiquote_check, wikisource_check
from quote_vetter.textnorm import best_match, normalize

# --- text ---------------------------------------------------------------------

def test_normalize_ignores_case_punctuation_accents_and_curly_quotes():
    assert normalize("Don’t  stop—believing!") == normalize("dont stop believing")
    assert normalize("Café") == "cafe"


def test_best_match_substring_and_fuzzy():
    assert best_match("hope is the thing", "emily said hope is the thing with feathers") == 1.0
    assert best_match("hope is the thing with feathers", "hope is a thing with feathers") > 0.85
    assert best_match("completely different words here", "hope is the thing with feathers") < 0.5


# --- public domain ---------------------------------------------------------------

def test_life_terms_boundaries():
    # died 1955: life+70 frees it on 1 Jan 2026 ( 1955 + 71 )
    assert pd_status(1955, None, 2026)["life70"]["status"] == "public_domain"
    assert pd_status(1956, None, 2026)["life70"]["status"] == "protected"
    assert pd_status(1975, None, 2026)["life50"]["status"] == "public_domain"
    assert pd_status(None, None, 2026)["life70"]["status"] == "unknown"


def test_us_rule():
    assert pd_status(None, 1930, 2026)["us"]["status"] == "public_domain"     # published 1930 is free from 1 Jan 2026
    assert pd_status(None, 1931, 2026)["us"]["status"] == "protected"
    assert pd_status(1880, None, 2026)["us"]["status"] == "likely_public_domain"
    assert pd_status(1960, None, 2026)["us"]["status"] == "unknown"


# --- known list ---------------------------------------------------------------------

def test_known_misattribution_matches_despite_punctuation():
    hits = match_known("“Be the change you wish to see in the world.”")
    assert hits and hits[0].attributed_to == "Mahatma Gandhi" and hits[0].status == "misattributed"
    assert match_known("Hope is the thing with feathers") == []


# --- verdicts ---------------------------------------------------------------------------

def test_safe_needs_pd_and_a_verified_source():
    v = vet_quote("Hope is the thing with feathers", "Emily Dickinson", death_year=1886, born_year=1830, published_year=1890,
                  source="Poems (1890)", as_of=2026)
    assert v.verdict == "safe"
    assert v.credit == "Emily Dickinson (1830–1886), public domain. Source: Poems (1890)"


def test_unverified_text_is_review_not_safe():
    v = vet_quote("Hope is the thing with feathers", "Emily Dickinson", death_year=1886, published_year=1890, as_of=2026)
    assert v.verdict == "review" and any("not verified" in r for r in v.reasons)


def test_known_misattribution_is_avoid_and_has_no_credit():
    v = vet_quote("Be the change you wish to see in the world", "Mahatma Gandhi", death_year=1948, published_year=1920, source="x", as_of=2026)
    assert v.verdict == "avoid" and v.credit == ""


def test_true_source_is_not_flagged_as_misattribution():
    v = vet_quote("Well behaved women seldom make history", "Laurel Thatcher Ulrich", death_year=None, published_year=1976, source="Ulrich 1976", as_of=2026)
    assert not any(r.startswith("[avoid] misattributed") for r in v.reasons)
    assert any("check that" in r for r in v.reasons)


def test_protected_work_is_avoid():
    v = vet_quote("Some modern line", "Modern Author", death_year=2015, published_year=2001, source="book", as_of=2026)
    assert v.verdict == "avoid" and any("protected" in r for r in v.reasons)


def test_unknown_dates_are_review():
    v = vet_quote("A line", "Somebody", source="a book", as_of=2026)
    assert v.verdict == "review"


def test_empty_quote_is_avoid():
    assert vet_quote("   ", "x").verdict == "avoid"


# --- wikiquote parsing (fixture written in Wikiquote's section layout; not copied from any page) ---------

WIKITEXT = """\
{{Wikipedia}}
== Quotes ==
=== Poems (1890) ===
* Hope is the thing with feathers<br />That perches in the soul
** ''Poems'', Series 1 (1890), "Hope" <ref>note</ref>
* A line without a citation
=== Letters ===
* Tell all the truth but tell it slant
** Letter to a friend (1862)
== Disputed ==
* A disputed saying about hope
** Often attributed; no source
== Misattributed ==
* Be kind to everyone you meet
** Not hers; widely repeated
== Quotes about Author ==
* A fine poet - Someone
"""


def test_parse_wikiquote_sections_and_cites():
    es = parse_wikiquote(WIKITEXT)

    def find(prefix):
        return next(e for e in es if e.text.startswith(prefix))
    h = find("Hope is the thing")
    assert (h.category, h.heading, bool(h.cite)) == ("sourced", "Poems (1890)", True)
    assert find("A line without").category == "sourced" and not find("A line without").cite
    assert find("A disputed").category == "disputed"
    assert find("Be kind").category == "misattributed"
    assert not any("fine poet" in e.text for e in es)          # 'Quotes about' is ignored
    assert "<ref>" not in h.text and "''" not in h.cite and "<br" not in h.text


POEM_HTML = "<div>Poems: Second Series (1891) by Emily Dickinson<p>HOPE is the thing with feathers<br/>That perches in the soul,<br/>And sings the tune without the words,</p></div><script>x</script>"


def fake_fetch(wikitext=WIKITEXT, died="+1886-05-15T00:00:00Z", poem_html=POEM_HTML, wikiquote_down=False, ws_title="Poems: Second Series (Dickinson)/Hope"):
    def f(url: str):
        if "wikisource" in url and "list=search" in url:
            return {"query": {"search": [{"title": ws_title}]}}
        if "wikisource" in url and "action=parse" in url:
            return {"parse": {"text": {"*": poem_html}}}
        if wikiquote_down and "wikiquote" in url:
            raise OSError("blocked")
        if "wikiquote" in url and "action=parse" in url:
            return {"parse": {"title": "Emily Dickinson", "wikitext": {"*": wikitext}}}
        if "wbsearchentities" in url:
            return {"search": [{"id": "Q1"}, {"id": "Q2"}]}
        if "wbgetentities" in url:
            human = {"P31": [{"mainsnak": {"datavalue": {"value": {"id": "Q5"}}}}],
                     "P569": [{"mainsnak": {"datavalue": {"value": {"time": "+1830-12-10T00:00:00Z"}}}}],
                     "P570": [{"mainsnak": {"datavalue": {"value": {"time": died}}}}]}
            return {"entities": {"Q1": {"claims": {"P31": [{"mainsnak": {"datavalue": {"value": {"id": "Q486972"}}}}]}},      # a place, skipped
                                 "Q2": {"claims": human, "labels": {"en": {"value": "Emily Dickinson"}}, "descriptions": {"en": {"value": "American poet"}}}}}
        raise AssertionError(url)
    return f


def test_wikiquote_check_sourced_and_fuzzy():
    r = wikiquote_check("Hope is the thing with feathers that perches in the soul", "Emily Dickinson", fake_fetch())
    assert r.found and r.category == "sourced" and r.cite and r.similarity >= 0.95


def test_wikiquote_check_disputed_misattributed_and_missing():
    assert wikiquote_check("A disputed saying about hope", "E D", fake_fetch()).category == "disputed"
    assert wikiquote_check("Be kind to everyone you meet", "E D", fake_fetch()).category == "misattributed"
    assert not wikiquote_check("Totally unrelated sentence about cheese", "E D", fake_fetch()).found


def test_wikidata_skips_non_humans_and_reads_years():
    a = wikidata_author("Emily Dickinson", fake_fetch())
    assert (a.name, a.born, a.died) == ("Emily Dickinson", 1830, 1886)


def test_online_safe_path_uses_wikidata_and_wikiquote():
    v = vet_quote("Hope is the thing with feathers that perches in the soul", "Emily Dickinson", published_year=1890, online=True,
                  as_of=2026, fetch=fake_fetch())
    assert v.verdict == "safe" and "Wikiquote" in v.credit and "(1830–1886)" in v.credit


def test_sourced_without_citation_is_review():
    v = vet_quote("A line without a citation", "Emily Dickinson", published_year=1890, online=True, as_of=2026, fetch=fake_fetch())
    assert v.verdict == "review" and any("without a citation" in r for r in v.reasons)


def test_online_misattributed_is_avoid():
    v = vet_quote("Be kind to everyone you meet", "Emily Dickinson", published_year=1890, online=True, as_of=2026, fetch=fake_fetch())
    assert v.verdict == "avoid" and any("misattributed" in r for r in v.reasons)


def test_online_disputed_is_review():
    v = vet_quote("A disputed saying about hope", "Emily Dickinson", published_year=1890, online=True, as_of=2026, fetch=fake_fetch())
    assert v.verdict == "review"


def test_network_failure_degrades_to_review_never_safe():
    def boom(url):
        raise OSError("network down")
    v = vet_quote("Hope is the thing with feathers", "Emily Dickinson", death_year=1886, published_year=1890, online=True, as_of=2026, fetch=boom)
    assert v.verdict == "review" and any("failed" in r for r in v.reasons)


# --- CLI ----------------------------------------------------------------------------------------

def test_cli_exit_codes_and_json(capsys):
    assert main(["Be the change you wish to see in the world", "--author", "Mahatma Gandhi", "--death", "1948", "--json"]) == 2
    data = json.loads(capsys.readouterr().out)
    assert data[0]["verdict"] == "avoid"
    assert main(["A line", "--author", "Somebody", "--source", "a book", "--as-of", "2026"]) == 0       # review, not strict
    assert main(["A line", "--author", "Somebody", "--source", "a book", "--as-of", "2026", "--strict"]) == 1


def test_cli_reads_versereel_spec_and_list(tmp_path, capsys):
    spec = tmp_path / "s.json"
    spec.write_text(json.dumps({"title": "Hope", "author": "Emily Dickinson", "death_year": 1886, "published_year": 1890,
                                "source": "Poems (1890)", "stanzas": [["Hope is the thing with feathers"], ["That perches in the soul"]]}))
    assert items_from_file(str(spec))[0]["quote"].count("\n") == 1
    assert main(["--file", str(spec), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)[0]["verdict"] == "safe"
    lst = tmp_path / "l.json"
    lst.write_text(json.dumps([{"quote": "Let them eat cake", "author": "Marie Antoinette", "death_year": 1793}]))
    assert main(["--file", str(lst), "--json"]) == 2


# --- MCP server (names the tools on purpose: vet_quote, pd_status, check_known_misattribution) ----------------

def test_mcp_tools_registered_and_callable():
    pytest.importorskip("mcp")
    import asyncio
    from quote_vetter.mcp_server import build_server
    srv = build_server()
    lister = getattr(srv, "list_tools", None) or srv._tool_manager.list_tools
    tools = lister()
    tools = asyncio.run(tools) if asyncio.iscoroutine(tools) else tools
    assert {t.name for t in tools} == {"vet_quote", "pd_status", "check_known_misattribution"}

    def call(name, args):
        r = srv.call_tool(name, args)
        return asyncio.run(r) if asyncio.iscoroutine(r) else r
    assert call("pd_status", {"death_year": 1886}) is not None
    assert call("check_known_misattribution", {"quote": "Let them eat cake"}) is not None
    assert call("vet_quote", {"quote": "Let them eat cake", "author": "Marie Antoinette", "death_year": 1793}) is not None


# --- Wikisource ------------------------------------------------------------------
def test_wikisource_exact_poem_verifies_even_when_wikiquote_is_down():
    v = vet_quote("Hope is the thing with feathers\nThat perches in the soul", "Emily Dickinson", death_year=1886, published_year=1891,
                  online=True, as_of=2026, fetch=fake_fetch(wikiquote_down=True))
    assert v.verdict == "safe"
    assert "Wikisource" in v.credit and any("exact wording found in the Wikisource" in r for r in v.reasons)


def test_wikisource_altered_wording_is_review_not_safe():
    v = vet_quote("Hope is the thing with feathers\nThat sits in the soul", "Emily Dickinson", death_year=1886, published_year=1891,
                  online=True, as_of=2026, fetch=fake_fetch(wikiquote_down=True))
    assert v.verdict == "review"


def test_wikisource_page_must_mention_the_author():
    html = "<p>HOPE is the thing with feathers<br/>That perches in the soul,</p>"
    r = wikisource_check("Hope is the thing with feathers\nThat perches in the soul", "Emily Dickinson", fake_fetch(poem_html=html, ws_title="Anonymous Verses"))
    assert r.found and not r.author_match
    v = vet_quote("Hope is the thing with feathers\nThat perches in the soul", "Emily Dickinson", death_year=1886, published_year=1891,
                  online=True, as_of=2026, fetch=fake_fetch(poem_html=html, wikiquote_down=True, ws_title="Anonymous Verses"))
    assert v.verdict == "review"


def test_wikisource_failure_never_makes_it_safe():
    def boom(url):
        raise OSError("offline")
    r = wikisource_check("Hope is the thing", "Emily Dickinson", boom)
    assert not r.found and r.error


def test_credit_names_the_source_that_verified_not_one_that_only_listed_it():
    # Wikiquote has the line but with no citation (so it did not verify it); Wikisource has the exact text.
    v = vet_quote("Hope is the thing with feathers that perches in the soul", "Emily Dickinson", death_year=1886, published_year=1891,
                  online=True, as_of=2026, fetch=fake_fetch(wikitext="== Quotes ==\n=== Poems (1890) ===\n* Hope is the thing with feathers that perches in the soul\n"))
    assert v.verdict == "safe" and any("without a citation" in r for r in v.reasons)
    assert "Source: Wikisource" in v.credit and "Wikiquote" not in v.credit
