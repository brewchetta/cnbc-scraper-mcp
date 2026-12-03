from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"
TODAY = date(2026, 12, 3)  # window start with months=3 is 2026-09-03


def fixture_bytes(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def fixture_text(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


@pytest.fixture
def cache(tmp_path):
    from cnbc_news_mcp.cache import Cache

    c = Cache(tmp_path / "cache")
    yield c
    c.close()
