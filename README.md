# cnbc-news-mcp

An MCP server (Python, official `mcp` SDK 2.x `MCPServer`, stdio transport) that finds **CNBC** news about a company
from the past few months.

## Tools

| Tool | Purpose |
| --- | --- |
| `get_company_news(company, aliases?, ticker?, exclude_terms?, months=3, limit=25)` | Articles about the company, newest first |
| `fetch_article(url)` | Parsed title / date / section / body for one CNBC URL |

## How it works

CNBC's robots.txt forbids its site search, so discovery uses the public sitemaps:

1. Stream-parse the newest `CNBCsitemapAllN.xml` files until entries fall before the window
   (plus `sitemap_news.xml`, which carries titles, keywords and stock tickers).
2. Cheap match: company/aliases/ticker against URL slugs and news-sitemap metadata.
3. Rank candidates (company name in the slug first, then alias/ticker, then news-sitemap-only;
   newest first within a tier) and download them (≈1.5 req/s, 4 at a time) up to `max_fetch`
   uncached articles per call. Parse the JSON-LD `NewsArticle` and keep those that really
   mention the company in the window.
4. Results and parsed pages are cached on disk (`CNBC_NEWS_CACHE` to relocate). For a heavily
   covered company there can be hundreds of candidates; the result reports `unchecked` (and
   the date range skipped in `notes`). **Call again with the same arguments to continue** —
   already-checked articles are free.

**Limits:** articles that mention the company only in body text (not slug/headline) are not
discovered, so pass `aliases`/`ticker`. Paywalled (CNBC Pro) articles are flagged `paywalled`.

## Politeness

Uses its own identifiable User-Agent (never impersonates a browser or another bot), obeys
robots.txt, rate-limits, and retries with backoff. Personal/research use only; review CNBC's
terms of use before any wider use.

## Run

Windows note: keep the virtualenv at a **short path** (e.g. `C:\Users\you\.venvs\cnbc`). Inside a
deeply nested project folder `lxml` fails to load ("filename or extension is too long").

```powershell
python -m venv C:\Users\you\.venvs\cnbc
C:\Users\you\.venvs\cnbc\Scripts\python -m pip install -e ".[dev]"
C:\Users\you\.venvs\cnbc\Scripts\python -m pytest
claude mcp add cnbc-news -- C:\Users\you\.venvs\cnbc\Scripts\python.exe -m cnbc_news_mcp.server
```
