from __future__ import annotations

import json

LONG_BODY = (
    "Nvidia said on Tuesday that demand for its data center chips remained strong, "
    "with Nvidia executives pointing to continued spending from cloud customers. "
    "Analysts had expected slower growth, and shares of Nvidia rose in extended trading. "
    "The company also guided above expectations for the next quarter. "
) * 2


def article_html(
    headline: str,
    published: str,
    body: str = LONG_BODY,
    *,
    free: bool = True,
    section: str = "Technology",
) -> str:
    ld = {
        "@context": "https://schema.org",
        "@type": "NewsArticle",
        "headline": headline,
        "datePublished": published,
        "articleBody": body,
        "articleSection": section,
        "description": f"About: {headline}",
        "isAccessibleForFree": free,
    }
    return (
        "<html><head>"
        f'<meta property="og:title" content="{headline}"/>'
        f'<script type="application/ld+json">{json.dumps(ld)}</script>'
        "</head><body></body></html>"
    )
