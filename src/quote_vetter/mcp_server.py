"""MCP server (stdio). `pip install "quote-vetter[mcp]"`, run `quote-vetter-mcp`."""
# No `from __future__ import annotations` here: pydantic must resolve the Annotated aliases below.
from typing import Annotated

from .known import all_known, match_known
from .pd import pd_status as _pd_status
from .vet import vet_quote as _vet


def _hints(read_only: bool, destructive: bool = False, idempotent: bool = True, open_world: bool = False) -> dict:
    """Explicit MCP tool annotations (all four hints)."""
    return {"readOnlyHint": read_only, "destructiveHint": destructive,
            "idempotentHint": idempotent, "openWorldHint": open_world}


def build_server():
    try:                                         # mcp >= 2
        from mcp.server.mcpserver import MCPServer as _Server
    except ImportError:                          # mcp 1.x
        from mcp.server.fastmcp import FastMCP as _Server
    from pydantic import Field

    mcp = _Server("quote-vetter")
    Quote = Annotated[str, Field(description="The exact quote or poem text to vet.")]
    Author = Annotated[str, Field(description="Who it is credited to, e.g. 'Emily Dickinson'.")]
    Death = Annotated[int | None, Field(description="Author's death year, if known. Needed for the public-domain check.")]
    Pub = Annotated[int | None, Field(description="Year the work was first published, if known (used by the US rule).")]

    @mcp.tool(annotations=_hints(read_only=True, open_world=True))
    def vet_quote(
        quote: Quote,
        author: Author = "",
        death_year: Death = None,
        published_year: Pub = None,
        source: Annotated[str, Field(description="Source you checked the exact wording against; counts as verified.")] = "",
        online: Annotated[bool, Field(description="Also check Wikiquote and Wikidata over the network.")] = False,
    ) -> dict:
        """Vet a quote or poem before publishing: public-domain status, known misattributions, optional Wikiquote check and a credit line.
        Verdict is safe, review or avoid with reasons. A screen, not legal advice."""
        return _vet(quote, author, death_year=death_year, published_year=published_year, source=source, online=online).as_dict()

    @mcp.tool(annotations=_hints(read_only=True))
    def pd_status(
        death_year: Death = None,
        published_year: Pub = None,
        as_of_year: Annotated[int | None, Field(description="Evaluate as of this year; default this year.")] = None,
    ) -> dict:
        """Public-domain status by life+70, life+50 and the US publication-date rule, from dates alone. No network."""
        return _pd_status(death_year, published_year, as_of_year)

    @mcp.tool(annotations=_hints(read_only=True))
    def check_known_misattribution(quote: Quote) -> dict:
        """Check a quote against the built-in list of well-known misattributed, altered or unverified quotes. Offline; the list is short, not exhaustive."""
        return {"matches": [vars(h) for h in match_known(quote)], "list_size": len(all_known())}

    return mcp


def main() -> None:
    build_server().run()


if __name__ == "__main__":
    main()
