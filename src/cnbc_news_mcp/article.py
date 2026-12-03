"""Extract title/date/body from a CNBC article page (JSON-LD first, DOM fallback)."""

from __future__ import annotations

import json
from typing import Any

from dateutil.parser import isoparse
from lxml import html as lxml_html

from .models import ArticleData

# Bodies shorter than this on a "news article" almost always mean a paywall/teaser.
_MIN_FULL_BODY_CHARS = 400


class ArticleParseError(Exception):
    pass


def _iter_ld_nodes(doc: lxml_html.HtmlElement):
    for script in doc.xpath('//script[@type="application/ld+json"]'):
        raw = (script.text or "").strip()
        if not raw:
            continue
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue
        stack = [data]
        while stack:
            node = stack.pop()
            if isinstance(node, list):
                stack.extend(node)
            elif isinstance(node, dict):
                yield node
                if "@graph" in node:
                    stack.append(node["@graph"])


def _is_article(node: dict[str, Any]) -> bool:
    t = node.get("@type")
    types = t if isinstance(t, list) else [t]
    return any(isinstance(x, str) and x.endswith("Article") for x in types)


def _meta(doc: lxml_html.HtmlElement, prop: str) -> str | None:
    vals = doc.xpath(f'//meta[@property="{prop}" or @name="{prop}"]/@content')
    return vals[0].strip() if vals else None


def _first_str(value: Any) -> str | None:
    if isinstance(value, list):
        value = value[0] if value else None
    return value.strip() if isinstance(value, str) and value.strip() else None


def parse_article(page: str) -> ArticleData:
    doc = lxml_html.fromstring(page)

    ld = next((n for n in _iter_ld_nodes(doc) if _is_article(n)), None)
    title = _first_str(ld.get("headline")) if ld else None
    title = title or _meta(doc, "og:title")
    if not title:
        raise ArticleParseError("no headline found")

    published = None
    date_str = _first_str(ld.get("datePublished")) if ld else None
    date_str = date_str or _meta(doc, "article:published_time")
    if date_str:
        try:
            published = isoparse(date_str)
        except ValueError:
            published = None

    body = _first_str(ld.get("articleBody")) if ld else None
    if not body:
        parts = doc.xpath('//*[contains(@class,"ArticleBody-articleBody")]//p')
        body = "\n".join(p.text_content().strip() for p in parts if p.text_content().strip())

    description = (_first_str(ld.get("description")) if ld else None) or _meta(
        doc, "og:description"
    )
    section = _first_str(ld.get("articleSection")) if ld else None

    free = ld.get("isAccessibleForFree") if ld else None
    paywalled = free in (False, "False", "false") or len(body) < _MIN_FULL_BODY_CHARS

    return ArticleData(
        title=title,
        published=published,
        section=section,
        description=description,
        body=body or "",
        paywalled=paywalled,
    )
