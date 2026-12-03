"""CNBC sitemap parsing: discover article URLs inside a date window."""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from datetime import date

from dateutil.parser import isoparse
from lxml import etree

SM = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
NEWS = "{http://www.google.com/schemas/sitemap-news/0.9}"

# https://www.cnbc.com/2026/11/21/some-slug.html  or  .../make-it/2026/11/21/slug.html
_ARTICLE_RE = re.compile(
    r"^https://www\.cnbc\.com/((?:[^/]+/)*?)(\d{4})/(\d{2})/(\d{2})/([^/]+)\.html$"
)
_FILE_NUM_RE = re.compile(r"(\d+)\.xml$")


@dataclass
class Candidate:
    url: str
    published: date  # taken from the URL path
    slug: str
    section: str | None = None
    title: str | None = None  # only known for items in sitemap_news.xml
    keywords: list[str] = field(default_factory=list)
    tickers: list[str] = field(default_factory=list)


@dataclass
class SitemapScan:
    candidates: list[Candidate]
    urls_seen: int
    reached_cutoff: bool


def candidate_from_url(url: str) -> Candidate | None:
    """Build a Candidate from an article URL, or None for section/video/other pages."""
    m = _ARTICLE_RE.match(url)
    if not m:
        return None
    prefix, y, mo, d, slug = m.groups()
    segments = [s for s in prefix.split("/") if s]
    if "video" in segments:
        return None
    try:
        published = date(int(y), int(mo), int(d))
    except ValueError:
        return None
    return Candidate(
        url=url, published=published, slug=slug, section=segments[0] if segments else None
    )


def parse_index(xml: bytes) -> list[str]:
    """Sitemap-index file locations, newest first (CNBC numbers newer files higher)."""
    root = etree.fromstring(xml)
    locs = [el.text.strip() for el in root.iter(f"{SM}loc") if el.text]

    def num(loc: str) -> int:
        m = _FILE_NUM_RE.search(loc)
        return int(m.group(1)) if m else -1

    return sorted(locs, key=num, reverse=True)


def parse_sitemap(xml: bytes, cutoff: date, patience: int = 200) -> SitemapScan:
    """Stream one sitemap file, keeping article URLs published on/after ``cutoff``.

    CNBC lists URLs newest-modified first and publish date <= lastmod, so once
    ``patience`` consecutive entries are older than the cutoff by lastmod we stop.
    """
    candidates: list[Candidate] = []
    seen = 0
    consecutive_old = 0
    reached_cutoff = False

    for _, url_el in etree.iterparse(io.BytesIO(xml), events=("end",), tag=f"{SM}url"):
        seen += 1
        loc = url_el.findtext(f"{SM}loc")
        lastmod = url_el.findtext(f"{SM}lastmod")
        url_el.clear()
        if not loc:
            continue

        if lastmod:
            try:
                is_old = isoparse(lastmod.strip()).date() < cutoff
            except ValueError:
                is_old = False
            consecutive_old = consecutive_old + 1 if is_old else 0
            if consecutive_old >= patience:
                reached_cutoff = True
                break
            if is_old:
                continue

        cand = candidate_from_url(loc.strip())
        if cand and cand.published >= cutoff:
            candidates.append(cand)

    return SitemapScan(candidates=candidates, urls_seen=seen, reached_cutoff=reached_cutoff)


def parse_news_sitemap(xml: bytes) -> list[Candidate]:
    """sitemap_news.xml: recent articles with title, keywords and stock tickers."""
    out: list[Candidate] = []
    for _, url_el in etree.iterparse(io.BytesIO(xml), events=("end",), tag=f"{SM}url"):
        loc = url_el.findtext(f"{SM}loc")
        news = url_el.find(f"{NEWS}news")
        if loc and news is not None:
            cand = candidate_from_url(loc.strip())
            if cand:
                cand.title = (news.findtext(f"{NEWS}title") or "").strip() or None
                cand.keywords = _split_csv(news.findtext(f"{NEWS}keywords"))
                cand.tickers = _split_csv(news.findtext(f"{NEWS}stock_tickers"))
                out.append(cand)
        url_el.clear()
    return out


def _split_csv(value: str | None) -> list[str]:
    return [p.strip() for p in (value or "").split(",") if p.strip()]
