import pytest

from cnbc_news_mcp import config, service
from cnbc_news_mcp.http import Fetcher

from conftest import TODAY, fixture_bytes, fixture_text
from helpers import article_html

B = "https://www.cnbc.com"
EMPTY = b'<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"></urlset>'

ARTICLES = {
    "/2026/12/02/nvidia-earnings-beat-estimates.html": article_html(
        "Nvidia earnings beat estimates", "2026-12-02T14:00:00+0000"
    ),
    "/2026/12/01/nvidias-ceo-jensen-huang-on-ai-demand.html": article_html(
        "Nvidia's CEO on AI demand", "2026-12-01T18:00:00+0000"
    ),
    "/make-it/2026/11/20/how-to-invest-in-nvidia-stock.html": article_html(
        "How to invest in Nvidia stock", "2026-11-20T12:00:00+0000", section="Make It"
    ),
    # Slug matches "nvidia" but the article never mentions it -> must be dropped.
    "/2026/09/20/nvidia-supplier-warns-on-chip-shortage.html": article_html(
        "Chip supplier warns on shortage",
        "2026-09-20T12:00:00+0000",
        "A key chip supplier warned of a shortage. " * 20,
    ),
    # Only in the news sitemap (ticker NVDA); body names the ticker, not the company.
    "/2026/12/02/chip-stocks-rally-on-ai-spending.html": article_html(
        "Chip stocks rally on AI spending",
        "2026-12-02T16:00:00+0000",
        "Shares of NVDA and AMD climbed as spending plans grew. NVDA led the group. " * 8,
    ),
}


@pytest.fixture
def routes(respx_mock, monkeypatch):
    monkeypatch.setattr(config, "SITEMAP_PATIENCE", 2)
    respx_mock.get(config.ROBOTS_URL).respond(text=fixture_text("robots.txt"))
    respx_mock.get(config.SITEMAP_INDEX_URL).respond(content=fixture_bytes("sitemap_index.xml"))
    respx_mock.get(f"{B}/CNBCsitemapAll13.xml").respond(content=fixture_bytes("sitemap_13.xml"))
    respx_mock.get(f"{B}/CNBCsitemapAll12.xml").respond(content=EMPTY)
    respx_mock.get(f"{B}/CNBCsitemapAll2.xml").respond(content=EMPTY)
    respx_mock.get(config.NEWS_SITEMAP_URL).respond(content=fixture_bytes("news_sitemap.xml"))
    return {path: respx_mock.get(B + path).respond(text=html) for path, html in ARTICLES.items()}


async def _search(cache, **kw):
    fetcher = Fetcher(rps=1000)
    try:
        return await service.find_company_news(
            fetcher, cache, "Nvidia", today=TODAY, **kw
        )
    finally:
        await fetcher.aclose()


async def test_finds_verifies_and_sorts_company_news(routes, cache):
    res = await _search(cache, ticker="NVDA")

    assert [i.title for i in res.items] == [
        "Chip stocks rally on AI spending",  # 12-02 16:00Z, found via news-sitemap ticker
        "Nvidia earnings beat estimates",  # 12-02 14:00Z
        "Nvidia's CEO on AI demand",
        "How to invest in Nvidia stock",
    ]
    assert str(res.window_start) == "2026-09-03" and str(res.window_end) == "2026-12-03"
    assert (res.candidates, res.checked, res.unchecked) == (5, 5, 0)
    rally = res.items[0]
    assert rally.headline_match is False and rally.mentions >= 2
    assert res.items[1].headline_match is True
    assert res.items[3].section == "Make It"
    # Everything returned is inside the window.
    assert all(i.published.date() >= res.window_start for i in res.items)


async def test_second_search_is_served_from_cache(routes, cache, respx_mock):
    await _search(cache, ticker="NVDA")
    before = {p: r.call_count for p, r in routes.items()}
    sitemap_calls = respx_mock.get(config.SITEMAP_INDEX_URL).call_count

    again = await _search(cache, ticker="NVDA")
    assert len(again.items) == 4
    assert {p: r.call_count for p, r in routes.items()} == before
    assert respx_mock.get(config.SITEMAP_INDEX_URL).call_count == sitemap_calls


async def test_max_fetch_budget_is_resumable_and_cached_articles_are_free(routes, cache):
    # Priority order here: slug hits newest-first (earnings, ceo, how-to, supplier),
    # then the news-sitemap-only match (chip stocks).
    first = await _search(cache, ticker="NVDA", max_fetch=2)
    assert (first.checked, first.unchecked) == (2, 3)
    assert [i.title for i in first.items] == [
        "Nvidia earnings beat estimates",
        "Nvidia's CEO on AI demand",
    ]
    note = next(n for n in first.notes if "not checked" in n)
    assert "2026-09-20 to 2026-12-02" in note and "Call again" in note

    second = await _search(cache, ticker="NVDA", max_fetch=2)  # 2 cached (free) + 2 new
    assert (second.checked, second.unchecked) == (4, 1)
    assert routes["/2026/12/02/nvidia-earnings-beat-estimates.html"].call_count == 1  # not refetched

    third = await _search(cache, ticker="NVDA", max_fetch=2)
    assert (third.checked, third.unchecked) == (5, 0)
    assert len(third.items) == 4  # the supplier article never mentions Nvidia
    assert not any("not checked" in n for n in third.notes)


async def test_limit_and_failed_article_noted(routes, cache, respx_mock):
    respx_mock.get(f"{B}/make-it/2026/11/20/how-to-invest-in-nvidia-stock.html").respond(
        status_code=404
    )
    res = await _search(cache, ticker="NVDA", limit=2)
    assert len(res.items) == 2
    assert any("could not be fetched" in n for n in res.notes)


async def test_no_match_returns_empty(routes, cache):
    fetcher = Fetcher(rps=1000)
    res = await service.find_company_news(fetcher, cache, "Zzyzx Corp", today=TODAY)
    await fetcher.aclose()
    assert res.items == [] and res.candidates == 0


async def test_stale_sitemap_is_reported(routes, cache):
    from datetime import date

    # Newest fixture article is dated 2026-12-02.
    for today, expect_stale in [(date(2026, 12, 3), False), (date(2026, 12, 20), True)]:
        fetcher = Fetcher(rps=1000)
        res = await service.find_company_news(
            fetcher, cache, "Nvidia", ticker="NVDA", today=today
        )
        await fetcher.aclose()
        assert any("stale" in n for n in res.notes) is expect_stale
