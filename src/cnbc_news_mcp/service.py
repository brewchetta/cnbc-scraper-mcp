"""The search pipeline: window -> discover -> cheap match -> fetch & verify -> rank."""

from __future__ import annotations

import asyncio
from dataclasses import asdict
from datetime import date

from dateutil.relativedelta import relativedelta

from . import config, sitemap
from .article import ArticleParseError, parse_article
from .cache import Cache
from .http import FetchError, Fetcher
from .matcher import Matcher
from .models import ArticleData, NewsItem, SearchResult
from .sitemap import Candidate


async def load_candidates(
    fetcher: Fetcher, cache: Cache, cutoff: date
) -> tuple[list[Candidate], int, list[str]]:
    """All CNBC article URLs published on/after ``cutoff``. Returns (candidates, urls_seen, notes)."""
    key = f"candidates:{cutoff.isoformat()}"
    cached = cache.get(key)
    if cached is not None:
        return [Candidate(**c) for c in cached["items"]], cached["seen"], cached["notes"]

    notes: list[str] = []
    index = await fetcher.get_bytes(config.SITEMAP_INDEX_URL, config.SITEMAP_TIMEOUT)
    by_url: dict[str, Candidate] = {}
    seen = 0
    reached = False
    for loc in sitemap.parse_index(index):
        xml = await fetcher.get_bytes(loc, config.SITEMAP_TIMEOUT)
        scan = sitemap.parse_sitemap(xml, cutoff, patience=config.SITEMAP_PATIENCE)
        seen += scan.urls_seen
        for cand in scan.candidates:
            by_url.setdefault(cand.url, cand)
        if scan.reached_cutoff:
            reached = True
            break
    if not reached:
        notes.append("Sitemaps ran out before reaching the start of the window; coverage may be partial.")

    try:
        news = sitemap.parse_news_sitemap(await fetcher.get_bytes(config.NEWS_SITEMAP_URL))
    except FetchError as exc:
        news = []
        notes.append(f"News sitemap unavailable ({exc}); matching on URL slugs only for recent items.")
    for n in news:
        if n.published < cutoff:
            continue
        existing = by_url.get(n.url)
        if existing:
            existing.title, existing.keywords, existing.tickers = n.title, n.keywords, n.tickers
        else:
            by_url[n.url] = n

    items = list(by_url.values())
    cache.set(
        key,
        {"items": [asdict(c) for c in items], "seen": seen, "notes": notes},
        config.CANDIDATES_TTL,
    )
    return items, seen, notes


async def get_article(fetcher: Fetcher, cache: Cache, url: str) -> ArticleData:
    key = f"article:{url}"
    cached = cache.get(key)
    if cached is not None:
        return ArticleData.model_validate(cached)
    article = parse_article(await fetcher.get_text(url))
    cache.set(key, article.model_dump(mode="json"), config.ARTICLE_TTL)
    return article


def _snippet(article: ArticleData, matcher: Matcher) -> str:
    text = article.body or article.description or ""
    for term in matcher.terms:
        pos = text.lower().find(term.lower())
        if pos >= 0:
            start = max(0, pos - 80)
            return ("…" if start else "") + text[start : pos + 220].strip() + "…"
    return (article.description or text[:280]).strip()


async def find_company_news(
    fetcher: Fetcher,
    cache: Cache,
    company: str,
    aliases: list[str] | None = None,
    ticker: str | None = None,
    exclude_terms: list[str] | None = None,
    months: int = config.DEFAULT_MONTHS,
    limit: int = 25,
    max_fetch: int = config.DEFAULT_MAX_FETCH,
    today: date | None = None,
) -> SearchResult:
    today = today or date.today()
    cutoff = today - relativedelta(months=months)
    matcher = Matcher(company, aliases or [], ticker, exclude_terms or [])

    candidates, seen, notes = await load_candidates(fetcher, cache, cutoff)
    notes = list(notes)
    newest = max((c.published for c in candidates), default=None)
    if newest and (today - newest).days > 3:
        notes.append(
            f"Newest article in CNBC's sitemaps is dated {newest}; the sitemap may be stale, "
            "so very recent news could be missing."
        )

    ranked: list[tuple[int, Candidate]] = []
    for c in candidates:
        prio = matcher.priority(c.slug, c.title, c.keywords, c.tickers)
        if prio is not None:
            ranked.append((prio, c))
    # Most promising first (company name in the slug), newest first within a tier.
    ranked.sort(key=lambda pc: (pc[0], -pc[1].published.toordinal()))
    n_matched = len(ranked)

    # Cached articles are free; uncached ones spend the download budget.
    budget = max_fetch
    matched: list[Candidate] = []
    skipped: list[Candidate] = []
    for _, c in ranked:
        if cache.get(f"article:{c.url}") is not None:
            matched.append(c)
        elif budget > 0:
            matched.append(c)
            budget -= 1
        else:
            skipped.append(c)
    if skipped:
        oldest = min(c.published for c in skipped)
        newest = max(c.published for c in skipped)
        notes.append(
            f"{len(skipped)} of {n_matched} candidates (dated {oldest} to {newest}) were not checked "
            f"because max_fetch={max_fetch}. Call again to continue (checked articles are cached), "
            "raise max_fetch, or narrow the query with aliases/exclude_terms or fewer months."
        )

    sem = asyncio.Semaphore(config.CONCURRENCY)

    async def check(cand: Candidate) -> NewsItem | None | str:
        async with sem:
            try:
                art = await get_article(fetcher, cache, cand.url)
            except (FetchError, ArticleParseError) as exc:
                return f"{cand.url}: {exc}"
        published = art.published or cand.published
        if (published.date() if hasattr(published, "date") else published) < cutoff:
            return None
        headline_hit = matcher.count_mentions(art.title) > 0
        mentions = matcher.count_mentions(f"{art.title}\n{art.body}")
        if mentions == 0:
            return None  # slug matched but the article is not actually about the company
        return NewsItem(
            title=art.title,
            url=cand.url,
            published=published,
            section=art.section or cand.section,
            snippet=_snippet(art, matcher),
            mentions=mentions,
            headline_match=headline_hit,
            paywalled=art.paywalled,
        )

    results = await asyncio.gather(*(check(c) for c in matched))
    items = [r for r in results if isinstance(r, NewsItem)]
    failures = [r for r in results if isinstance(r, str)]
    if failures:
        notes.append(f"{len(failures)} article(s) could not be fetched (e.g. {failures[0]}).")

    def sort_key(i: NewsItem):
        d = i.published
        return d.timestamp() if hasattr(d, "timestamp") else date.toordinal(d)

    items.sort(key=sort_key, reverse=True)
    return SearchResult(
        company=company,
        window_start=cutoff,
        window_end=today,
        sitemap_urls_scanned=seen,
        candidates=n_matched,
        checked=len(matched) - len(failures),
        unchecked=len(skipped),
        items=items[:limit],
        notes=notes,
    )
