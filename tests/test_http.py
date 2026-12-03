import httpx
import pytest

from cnbc_news_mcp import config
from cnbc_news_mcp.http import Fetcher, FetchError, RobotsDisallowed

from conftest import fixture_text


async def test_robots_gate_blocks_disallowed_paths(respx_mock):
    respx_mock.get(config.ROBOTS_URL).respond(text=fixture_text("robots.txt"))
    page = respx_mock.get("https://www.cnbc.com/2026/12/02/x.html").respond(text="ok")
    blocked = respx_mock.get("https://www.cnbc.com/search?q=nvidia").respond(text="no")

    f = Fetcher(rps=1000)
    assert await f.get_text("https://www.cnbc.com/2026/12/02/x.html") == "ok"
    with pytest.raises(RobotsDisallowed):
        await f.get_text("https://www.cnbc.com/search?q=nvidia")
    assert page.call_count == 1 and blocked.call_count == 0
    await f.aclose()


async def test_unreadable_robots_means_refuse_everything(respx_mock):
    respx_mock.get(config.ROBOTS_URL).respond(status_code=404)
    page = respx_mock.get("https://www.cnbc.com/a.html").respond(text="ok")
    f = Fetcher(rps=1000)
    with pytest.raises(RobotsDisallowed):
        await f.get_text("https://www.cnbc.com/a.html")
    assert page.call_count == 0
    await f.aclose()


async def test_sends_own_user_agent(respx_mock):
    respx_mock.get(config.ROBOTS_URL).respond(text=fixture_text("robots.txt"))
    route = respx_mock.get("https://www.cnbc.com/a.html").respond(text="ok")
    f = Fetcher(rps=1000)
    await f.get_text("https://www.cnbc.com/a.html")
    ua = route.calls.last.request.headers["user-agent"]
    assert ua == config.USER_AGENT and "Mozilla" not in ua
    await f.aclose()


async def test_http_error_raises_fetch_error_without_retry(respx_mock):
    respx_mock.get(config.ROBOTS_URL).respond(text=fixture_text("robots.txt"))
    route = respx_mock.get("https://www.cnbc.com/gone.html").respond(status_code=404)
    f = Fetcher(rps=1000)
    with pytest.raises(FetchError):
        await f.get_text("https://www.cnbc.com/gone.html")
    assert route.call_count == 1
    await f.aclose()


async def test_transport_error_retried_then_succeeds(respx_mock):
    # Takes ~1s: tenacity's first backoff wait is real.
    respx_mock.get(config.ROBOTS_URL).respond(text=fixture_text("robots.txt"))
    route = respx_mock.get("https://www.cnbc.com/flaky.html")
    route.side_effect = [httpx.ConnectError("boom"), httpx.Response(200, text="ok")]
    f = Fetcher(rps=1000)
    assert await f.get_text("https://www.cnbc.com/flaky.html") == "ok"
    assert route.call_count == 2
    await f.aclose()
