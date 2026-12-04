---
name: quote-vetter
description: Vet a quote, poem line or caption before publishing it: is it public domain where it will be posted, did the credited person really say it, and what credit line to add. Runs the quote-vetter CLI or MCP tools and reports safe, review or avoid with reasons. Use for "is this quote real", "is this misattributed", "can I use this poem on YouTube", "is it public domain", "credit line for this quote", and before rendering quote or poetry videos.
---

# quote-vetter

Never publish a quote you have not vetted. Result is **safe**, **review** or **avoid**. This is a screen, not legal advice.

## 0. Install
```bash
pip install "quote-vetter[mcp]"     # CLI plus the optional MCP server (quote-vetter-mcp)
```

## 1. Gather facts
For each quote you need: the exact text, who it is credited to, the author's death year and, if known, the year the work was first published. Ask the user for the source they copied it from. If you do not have the dates, use `--online` (Wikidata, Wikiquote) or the MCP tool with `online=true` and tell the user which person it matched.

## 2. Vet
```bash
quote-vetter "exact text" --author "Name" --death 1886 --published 1890 --source "Poems (1890)"
quote-vetter --file quotes.json --json          # many at once; a versereel spec works too
```
MCP: `vet_quote`, `pd_status`, `check_known_misattribution`.

## 3. Act on the verdict
- **avoid**: do not use it. Known misattribution, or still protected. Offer a verified alternative by the same author, or the real source if the result names one.
- **review**: say exactly why (dates missing, wording not checked, disputed, close but not identical match). Fix by finding the primary source, stating it with `--source`, and running again.
- **safe**: public domain in the chosen profiles and the wording was checked against a source. Use the credit line in the video description or end card.

## Rules
- Never upgrade a `review` to safe on your own; a human or a stated source must verify the wording.
- Verbatim only. Do not paraphrase a vetted quote or "fix" its wording.
- Quote the policy of the platform where it will be posted if the user asks; copyright terms differ by country.
- Record the verdict, source and credit line next to the video's metadata.
