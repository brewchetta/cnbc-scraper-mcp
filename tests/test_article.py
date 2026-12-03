import pytest

from cnbc_news_mcp.article import ArticleParseError, parse_article

from helpers import LONG_BODY, article_html


def test_parses_json_ld_news_article():
    art = parse_article(article_html("Nvidia beats", "2026-12-02T14:00:00+0000"))
    assert art.title == "Nvidia beats"
    assert art.published.year == 2026 and art.published.hour == 14
    assert art.section == "Technology"
    assert art.body == LONG_BODY.strip()
    assert art.paywalled is False


def test_short_or_not_free_body_is_flagged_paywalled():
    assert parse_article(article_html("T", "2026-12-02T14:00:00+0000", "teaser only")).paywalled
    assert parse_article(article_html("T", "2026-12-02T14:00:00+0000", free=False)).paywalled


def test_dom_fallback_when_no_json_ld():
    page = (
        "<html><head>"
        '<meta property="og:title" content="Fallback headline"/>'
        '<meta property="article:published_time" content="2026-11-05T10:00:00+0000"/>'
        "</head><body>"
        '<div class="ArticleBody-articleBody"><p>First para.</p><p>Second para.</p></div>'
        "</body></html>"
    )
    art = parse_article(page)
    assert art.title == "Fallback headline"
    assert art.published.month == 11
    assert art.body == "First para.\nSecond para."


def test_malformed_json_ld_is_ignored_and_missing_headline_raises():
    page = '<html><head><script type="application/ld+json">{not json</script></head></html>'
    with pytest.raises(ArticleParseError):
        parse_article(page)
