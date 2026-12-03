"""MCP server exposing CNBC company-news tools over stdio."""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from . import config, service
from .article import ArticleParseError
from .cache import Cache
from .http import FetchError, Fetcher
from .models import ArticleData, SearchResult

mcp = MCPServer("cnbc-news")

_fetcher: Fetcher | None = None
_cache: Cache | None = None


def _deps() -> tuple[Fetcher, Cache]:
    global _fetcher, _cache
    if _fetcher is None or _cache is None:
        _fetcher = Fetcher()
        _cache = Cache(config.CACHE_DIR)
    return _fetcher, _cache


@mcp.tool()
async def get_company_news(
    company: str,
    aliases: list[str] | None = None,
    ticker: str | None = None,
    exclude_terms: list[str] | None = None,
    months: int = config.DEFAULT_MONTHS,
    limit: int = 25,
    max_fetch: int = config.DEFAULT_MAX_FETCH,
) -> SearchResult:
    """Find CNBC articles about a company published in the past few months.

    CNBC has no permitted site search, so articles are discovered from its
    sitemaps by matching the company name/aliases/ticker in URLs and headline
    metadata, then each candidate is downloaded and checked. Articles that only
    mention the company deep in the body text may be missed: pass aliases
    (e.g. product or CEO names) to widen recall.

    Args:
        company: Company name, e.g. "Nvidia".
        aliases: Other names to match, e.g. ["Jensen Huang", "GeForce"].
        ticker: Stock ticker, e.g. "NVDA".
        exclude_terms: Phrases to ignore when counting mentions, to avoid
            ambiguity (e.g. company "Apple" with exclude_terms ["apple cider"]).
        months: How many months back to search (1-12, default 3).
        limit: Maximum number of articles to return (1-100, default 25).
        max_fetch: Most uncached articles to download in this call (default 60,
            max 300). Candidates are checked most-promising first (company name
            in the URL), newest first. If the result's `unchecked` is above 0,
            older candidates were not examined: call again with the same
            arguments to continue (articles already checked are cached), or
            raise max_fetch.
    """
    if not company.strip():
        raise ToolError("company must not be empty")
    if not 1 <= months <= config.MAX_MONTHS:
        raise ToolError(f"months must be between 1 and {config.MAX_MONTHS}")
    if not 1 <= limit <= 100:
        raise ToolError("limit must be between 1 and 100")
    if not 1 <= max_fetch <= config.MAX_MAX_FETCH:
        raise ToolError(f"max_fetch must be between 1 and {config.MAX_MAX_FETCH}")
    fetcher, cache = _deps()
    try:
        return await service.find_company_news(
            fetcher, cache, company, aliases, ticker, exclude_terms, months, limit, max_fetch
        )
    except FetchError as exc:  # includes RobotsDisallowed
        raise ToolError(f"Could not read CNBC's sitemaps: {exc}") from exc


@mcp.tool()
async def fetch_article(url: str) -> ArticleData:
    """Download and parse one CNBC article (title, date, section, body text).

    Args:
        url: A https://www.cnbc.com/... article URL, e.g. from get_company_news.
    """
    if not url.startswith(config.BASE_URL + "/"):
        raise ToolError(f"only {config.BASE_URL} URLs are supported")
    fetcher, cache = _deps()
    try:
        return await service.get_article(fetcher, cache, url)
    except (FetchError, ArticleParseError) as exc:
        raise ToolError(f"Could not read article: {exc}") from exc


def main() -> None:
    mcp.run()  # stdio transport


if __name__ == "__main__":
    main()
