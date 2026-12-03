from datetime import date

from cnbc_news_mcp import sitemap

from conftest import TODAY, fixture_bytes

CUTOFF = date(2026, 9, 3)


def test_candidate_from_url_variants():
    c = sitemap.candidate_from_url("https://www.cnbc.com/2026/12/02/nvidia-earnings.html")
    assert (c.published, c.slug, c.section) == (date(2026, 12, 2), "nvidia-earnings", None)

    c = sitemap.candidate_from_url("https://www.cnbc.com/make-it/2026/11/20/how-to-invest.html")
    assert (c.slug, c.section) == ("how-to-invest", "make-it")

    assert sitemap.candidate_from_url("https://www.cnbc.com/politics/") is None
    assert sitemap.candidate_from_url("https://www.cnbc.com/video/2026/11/30/clip.html") is None
    assert sitemap.candidate_from_url("https://www.cnbc.com/2026/13/40/bad-date.html") is None


def test_parse_index_orders_newest_file_first_numerically():
    locs = sitemap.parse_index(fixture_bytes("sitemap_index.xml"))
    assert [loc.rsplit("All", 1)[1] for loc in locs] == ["13.xml", "12.xml", "2.xml"]


def test_parse_sitemap_filters_to_window_and_skips_non_articles():
    scan = sitemap.parse_sitemap(fixture_bytes("sitemap_13.xml"), CUTOFF, patience=10)
    slugs = [c.slug for c in scan.candidates]
    assert "nvidia-earnings-beat-estimates" in slugs
    assert "how-to-invest-in-nvidia-stock" in slugs
    assert "nvidia-supplier-warns-on-chip-shortage" in slugs  # 2026-09-20, inside window
    assert "nvidia-video-segment" not in slugs  # video page
    assert not any("old-news" in s or "oldest" in s for s in slugs)  # before window
    assert scan.reached_cutoff is False  # only 3 old entries, patience 10


def test_parse_sitemap_stops_early_after_patience_old_entries():
    scan = sitemap.parse_sitemap(fixture_bytes("sitemap_13.xml"), CUTOFF, patience=2)
    assert scan.reached_cutoff is True
    assert scan.urls_seen == 10  # stopped at the 2nd old entry, before the last URL


def test_parse_news_sitemap_reads_title_keywords_tickers():
    items = {c.slug: c for c in sitemap.parse_news_sitemap(fixture_bytes("news_sitemap.xml"))}
    rally = items["chip-stocks-rally-on-ai-spending"]
    assert rally.title == "Chip stocks rally on AI spending"
    assert rally.keywords == ["Technology", "Semiconductors", "Nvidia"]
    assert rally.tickers == ["NVDA", "AMD"]
    assert items["fed-minutes-preview"].tickers == []
    assert TODAY  # fixture dates are relative to this reference day
