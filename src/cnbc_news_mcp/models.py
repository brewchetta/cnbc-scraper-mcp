from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field


class ArticleData(BaseModel):
    """What we extract from one CNBC article page."""

    title: str
    published: datetime | None = None
    section: str | None = None
    description: str | None = None
    body: str = ""
    paywalled: bool = False


class NewsItem(BaseModel):
    title: str
    url: str
    published: datetime | date
    section: str | None = None
    snippet: str = ""
    mentions: int = Field(description="Company/alias/ticker mentions in headline + body")
    headline_match: bool = Field(description="True if the headline itself names the company")
    paywalled: bool = Field(
        default=False,
        description="Body looked truncated (e.g. CNBC Pro); relevance judged on partial text",
    )


class SearchResult(BaseModel):
    company: str
    window_start: date
    window_end: date
    sitemap_urls_scanned: int
    candidates: int = Field(description="URLs whose slug/metadata matched the company")
    checked: int = Field(description="Candidates whose article text was read and verified")
    unchecked: int = Field(
        description="Candidates skipped because of max_fetch; call again to continue (0 = complete)"
    )
    items: list[NewsItem]
    notes: list[str] = Field(default_factory=list)
