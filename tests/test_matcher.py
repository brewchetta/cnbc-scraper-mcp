import pytest

from cnbc_news_mcp.matcher import Matcher


def test_slug_match_handles_possessive_and_multiword():
    m = Matcher("Nvidia")
    assert m.match_slug("nvidia-earnings-beat-estimates")
    assert m.match_slug("nvidias-ceo-says-demand-is-strong")
    assert not m.match_slug("fed-holds-rates-steady")

    m = Matcher("Johnson & Johnson")
    assert m.match_slug("johnson-johnson-raises-outlook")
    assert not m.match_slug("johnson-controls-earnings")


def test_slug_match_requires_whole_tokens():
    assert not Matcher("Ford").match_slug("stanford-researchers-find")
    assert Matcher("Ford").match_slug("ford-recalls-trucks")


def test_aliases_and_ticker():
    m = Matcher("Alphabet", aliases=["Google"], ticker="GOOGL")
    assert m.match_slug("google-unveils-new-chip")
    assert m.match_slug("googl-shares-jump")  # ticker is >= 3 chars so usable in slugs
    assert m.match_meta("Markets wrap", [], ["googl"])


def test_short_ticker_not_used_in_slug_or_text():
    m = Matcher("Ford", ticker="F")
    assert not m.match_slug("f-35-contract-awarded")
    assert m.count_mentions("Shares of F rose") == 0
    assert m.match_meta("x", [], ["F"])  # exact ticker in news sitemap is fine


def test_count_mentions_ignores_exclude_terms_and_case_sensitive_ticker():
    m = Matcher("Apple", ticker="AAPL", exclude_terms=["apple cider"])
    text = "Apple cider sales rose. Apple unveiled a phone. AAPL gained; aapl is lowercase."
    assert m.count_mentions(text) == 2  # 'Apple' once + 'AAPL' once


def test_match_meta_on_title_and_keywords():
    m = Matcher("Nvidia")
    assert m.match_meta("Chip stocks rally", ["Technology", "Nvidia"], [])
    assert not m.match_meta("Fed minutes", ["Economy"], [])


def test_priority_tiers():
    m = Matcher("Nvidia", aliases=["Jensen Huang"], ticker="NVDA")
    assert m.priority("nvidia-earnings-beat") == 0
    assert m.priority("nvidias-ceo-speaks") == 0
    assert m.priority("jensen-huang-testifies") == 1
    assert m.priority("nvda-shares-jump") == 1
    assert m.priority("chip-stocks-rally", "Chip stocks rally", ["Nvidia"], []) == 2
    assert m.priority("chip-stocks-rally", "Chip stocks rally", [], ["NVDA"]) == 2
    assert m.priority("fed-minutes", "Fed minutes", ["Economy"], []) is None


def test_empty_company_rejected():
    with pytest.raises(ValueError):
        Matcher("  ")
