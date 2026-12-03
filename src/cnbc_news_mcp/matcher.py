"""Decide whether a URL slug / metadata / article text is about a company."""

from __future__ import annotations

import re
from collections.abc import Iterable

_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def _tokens(text: str) -> list[str]:
    return [t for t in _NON_ALNUM.split(text.lower()) if t]


def _phrase_regex(term: str) -> re.Pattern[str]:
    words = [re.escape(w) for w in term.split()]
    return re.compile(r"(?<!\w)" + r"\s+".join(words) + r"(?!\w)", re.IGNORECASE)


class Matcher:
    def __init__(
        self,
        company: str,
        aliases: Iterable[str] = (),
        ticker: str | None = None,
        exclude_terms: Iterable[str] = (),
    ):
        terms = [company, *aliases]
        self.terms = [t.strip() for t in terms if t and t.strip()]
        if not self.terms:
            raise ValueError("company name must not be empty")
        self.ticker = ticker.strip().upper() if ticker and ticker.strip() else None
        self._primary_phrase = _tokens(self.terms[0])
        self._slug_phrases = [toks for t in self.terms if (toks := _tokens(t))]
        self._text_res = [_phrase_regex(t) for t in self.terms]
        self._exclude_res = [_phrase_regex(t) for t in exclude_terms if t.strip()]
        self._ticker_re = (
            re.compile(rf"(?<![\w$]){re.escape(self.ticker)}(?!\w)")
            if self.ticker and len(self.ticker) >= 2
            else None
        )

    @staticmethod
    def _phrase_in_tokens(slug_tokens: list[str], phrases: list[list[str]]) -> bool:
        for phrase in phrases:
            n = len(phrase)
            for i in range(len(slug_tokens) - n + 1):
                window = slug_tokens[i : i + n]
                # Slugs drop apostrophes, so "Nvidia's" becomes "nvidias".
                if window[:-1] == phrase[:-1] and window[-1] in (phrase[-1], phrase[-1] + "s"):
                    return True
        return False

    def _ticker_in_tokens(self, slug_tokens: list[str]) -> bool:
        return bool(self.ticker and len(self.ticker) >= 3 and self.ticker.lower() in slug_tokens)

    def match_slug(self, slug: str) -> bool:
        """Cheap first pass on a URL slug like 'nvidias-ceo-says-demand-is-strong'."""
        toks = _tokens(slug)
        return self._phrase_in_tokens(toks, self._slug_phrases) or self._ticker_in_tokens(toks)

    def priority(
        self,
        slug: str,
        title: str | None = None,
        keywords: Iterable[str] = (),
        tickers: Iterable[str] = (),
    ) -> int | None:
        """How promising a candidate is (lower = check sooner); None = not a candidate.

        0: the company name itself is in the URL slug (a headline about the company)
        1: only an alias or ticker is in the slug
        2: matched only via news-sitemap title/keywords/tickers
        """
        toks = _tokens(slug)
        if self._primary_phrase and self._phrase_in_tokens(toks, [self._primary_phrase]):
            return 0
        if self.match_slug(slug):
            return 1
        if self.match_meta(title, keywords, tickers):
            return 2
        return None

    def match_meta(self, title: str | None, keywords: Iterable[str], tickers: Iterable[str]) -> bool:
        """First pass on news-sitemap metadata."""
        if self.ticker and self.ticker in {t.upper() for t in tickers}:
            return True
        haystack = " , ".join([title or "", *keywords])
        return self.count_mentions(haystack) > 0

    def count_mentions(self, text: str) -> int:
        """Company/alias/ticker mentions, ignoring any exclude-term phrases."""
        for rx in self._exclude_res:
            text = rx.sub(" ", text)
        total = sum(len(rx.findall(text)) for rx in self._text_res)
        if self._ticker_re:
            total += len(self._ticker_re.findall(text))
        return total
