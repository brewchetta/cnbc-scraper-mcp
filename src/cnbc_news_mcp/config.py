"""Static configuration. Override the cache location with CNBC_NEWS_CACHE."""

from __future__ import annotations

import os
from pathlib import Path

BASE_URL = "https://www.cnbc.com"
ROBOTS_URL = f"{BASE_URL}/robots.txt"
SITEMAP_INDEX_URL = f"{BASE_URL}/sitemapAll.xml"
NEWS_SITEMAP_URL = f"{BASE_URL}/sitemap_news.xml"

# Honest, identifiable User-Agent. CNBC's robots.txt blocks several named AI
# crawlers, so never impersonate a browser or another bot here.
USER_AGENT = "company-news-mcp/0.1 (personal research tool; respects robots.txt)"

REQUESTS_PER_SECOND = 1.5
CONCURRENCY = 4
REQUEST_TIMEOUT = 30.0
SITEMAP_TIMEOUT = 120.0

# Stop reading a sitemap file after this many consecutive entries older than the window.
SITEMAP_PATIENCE = 200

# Uncached articles one call may download (already-cached ones are free). Repeat the
# call to keep working through the remaining candidates.
DEFAULT_MAX_FETCH = 60
MAX_MAX_FETCH = 300

CANDIDATES_TTL = 6 * 3600  # parsed sitemap window
ARTICLE_TTL = 7 * 24 * 3600  # parsed article pages

DEFAULT_MONTHS = 3
MAX_MONTHS = 12

CACHE_DIR = Path(
    os.environ.get("CNBC_NEWS_CACHE", Path.home() / ".cache" / "cnbc-news-mcp")
)
