# quote-vetter: plan

**Goal:** before you publish a quote or poem, find out in one command whether it is safe: is it public domain where you publish, did that person really say it, and what credit line should you add. Free MIT first; pricing only on demand (see the channel repo's `docs/tools-roadmap.md`, item 2).

**Why it is needed:** quote channels get hit by two quiet problems: misattributed quotes ("Be the change..." is not Gandhi's) and copyright on newer authors. I vetted 30 quotes for the art-journal Shorts by hand and skipped several popular misattributions. This automates that, and plugs into versereel.

**Honesty rule:** a tool about truth must not overclaim. `safe` is only returned when the exact text is confirmed against a cited source (Wikiquote's sourced list, or a source the user states); anything unverified is `review`; known misattributions and still-protected works are `avoid`. It is not legal advice, and says so.

## What it does
- **Public-domain check** for the author's death year and/or publication year: life+70 (EU/UK style), life+50 (older/other terms, check local law) and the US publication-date rule (works published 95+ years ago). Pure date maths, `--as-of` year for tests.
- **Known misattributions**: a small curated, cited list that works offline (never said, misattributed, altered, unverified), with the likely true source.
- **Online source check (opt-in):** Wikiquote's page for the author, sorted into Quotes (with citations), Disputed and Misattributed; fuzzy matching so punctuation and spacing do not matter. Wikidata supplies the author's death year when not given.
- **Verdict** `safe` / `review` / `avoid` with every reason, plus a ready credit line.
- **Interfaces:** dependency-free CLI (single quote, batch JSON, versereel specs), MCP server (`vet_quote`, `pd_status`, `check_known_misattribution`) and a Claude skill.

## Phases (one at a time, each shippable)
1. **Core:** text normalising, public-domain maths, known list, verdict logic, CLI, tests.
2. **Online:** Wikiquote and Wikidata clients with an injectable fetcher, tests with canned responses (no network in tests).
3. **MCP server + skill:** annotated, parameter-documented, checked with mcp-ship-check.
4. **Ship:** GitHub, CI, PyPI, Glama claim and release, case study, drafts.
5. **Advertise:** post drafts for owner approval, directories after Glama scores.

## Limits (stated in the README)
Copyright terms vary by country and by work; this is a screen, not legal advice. Wikiquote is community-edited. The offline list is short and curated, not exhaustive. Matching is fuzzy, so a close paraphrase is reported as a match with its similarity.
