"""Shared fixtures. Every song text here is either public domain or written
for these tests; no copyrighted lyrics or tabs are included."""
from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from chordbinder.sources.base import HttpClient

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def examples() -> Path:
    return ROOT / "examples"


@pytest.fixture
def fixtures() -> Path:
    return FIXTURES


def mock_http(routes: dict[str, tuple[int, str | dict]], *, robots: str = "") -> HttpClient:
    """HttpClient whose requests are answered from ``routes`` (url prefix ->
    (status, body)). Unknown URLs get 404."""

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/robots.txt"):
            return httpx.Response(200 if robots else 404, text=robots)
        for prefix, (status, body) in routes.items():
            if url.startswith(prefix):
                if isinstance(body, (dict, list)):
                    return httpx.Response(status, text=json.dumps(body),
                                          headers={"content-type": "application/json"})
                return httpx.Response(status, text=body)
        return httpx.Response(404, text="not found")

    return HttpClient(transport=httpx.MockTransport(handler), min_interval=0, retries=1)


@pytest.fixture
def make_http():
    return mock_http
