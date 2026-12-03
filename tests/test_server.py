"""The server module must import and reject bad arguments with model-readable errors."""

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from cnbc_news_mcp import server


@pytest.mark.parametrize(
    "kwargs, message",
    [
        ({"company": "  "}, "company"),
        ({"company": "Nvidia", "months": 0}, "months"),
        ({"company": "Nvidia", "months": 99}, "months"),
        ({"company": "Nvidia", "limit": 0}, "limit"),
        ({"company": "Nvidia", "max_fetch": 100000}, "max_fetch"),
    ],
)
async def test_get_company_news_validates_arguments(kwargs, message):
    with pytest.raises(ToolError, match=message):
        await server.get_company_news(**kwargs)


async def test_fetch_article_rejects_non_cnbc_urls():
    with pytest.raises(ToolError, match="cnbc.com"):
        await server.fetch_article("https://example.com/x")


async def test_both_tools_are_registered():
    names = {t.name for t in await server.mcp.list_tools()}
    assert names == {"get_company_news", "fetch_article"}
