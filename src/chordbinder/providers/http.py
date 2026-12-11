"""Polite HTTP client: on-disk cache, per-host rate limit, retries.

Standard library only, so a clean Windows install needs nothing extra.
"""
from __future__ import annotations

import hashlib
import json
import time
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from .. import __version__
from .base import ProviderError

USER_AGENT = f"ChordBinder/{__version__} ( https://github.com/mesakay/chordbinder )"
DAY = 86400
_MISSING = object()   # a cached 404 ("not found" is an answer too)


class HttpClient:
    def __init__(self, cache_dir: str | Path | None = None, *, use_cache: bool = True,
                 offline: bool = False, timeout: float = 15.0, retries: int = 2,
                 opener=urlopen, sleep=time.sleep, clock=time.monotonic):
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self.use_cache = use_cache and self.cache_dir is not None
        self.offline = offline
        self.timeout = timeout
        self.retries = retries
        self._open = opener
        self._sleep = sleep
        self._clock = clock
        self._last: dict[str, float] = {}
        self.requests = 0          # network requests actually made
        self.cache_hits = 0

    # -- cache ------------------------------------------------------------
    def _cache_file(self, url: str) -> Path:
        return self.cache_dir / (hashlib.sha256(url.encode()).hexdigest()[:32] + ".json")

    def _cache_get(self, url: str, ttl: float, stale_ok: bool = False):
        if not self.use_cache:
            return None
        f = self._cache_file(url)
        if not f.exists():
            return None
        try:
            entry = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if stale_ok or time.time() - entry.get("t", 0) <= ttl:
            self.cache_hits += 1
            return _MISSING if entry["data"] is None else entry["data"]
        return None

    def _cache_put(self, url: str, data) -> None:
        if not self.use_cache:
            return
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        tmp = self._cache_file(url).with_suffix(".tmp")
        tmp.write_text(json.dumps({"t": time.time(), "url": url, "data": data}, ensure_ascii=False),
                       encoding="utf-8")
        tmp.replace(self._cache_file(url))

    # -- rate limit -------------------------------------------------------
    def _wait_turn(self, host: str, interval: float) -> None:
        last = self._last.get(host)
        if last is not None:
            wait = interval - (self._clock() - last)
            if wait > 0:
                self._sleep(wait)
        self._last[host] = self._clock()

    @staticmethod
    def _retry_after(exc: HTTPError, attempt: int) -> float:
        value = exc.headers.get("Retry-After") if exc.headers else None
        if value:
            try:
                return min(float(value), 60.0)
            except ValueError:
                try:
                    return max(0.0, min(parsedate_to_datetime(value).timestamp() - time.time(), 60.0))
                except (TypeError, ValueError):
                    pass
        return 2.0 * (2 ** attempt)

    # -- public -----------------------------------------------------------
    def get_json(self, url: str, *, ttl: float = 30 * DAY, interval: float = 1.0,
                 headers: dict | None = None, provider: str = "", cache_key: str | None = None,
                 strip=None, cache: bool = True):
        """GET a JSON document. 404 returns None. Other failures raise ProviderError.

        `cache_key` lets callers keep secrets (API keys) out of cache files.
        `strip(data)` runs before anything is cached or returned. Set
        ``cache=False`` for licensed content whose contract forbids retention.
        """
        key = cache_key or url
        if cache:
            cached = self._cache_get(key, ttl)
            if cached is not None:
                return None if cached is _MISSING else cached
        if self.offline:
            if cache:
                stale = self._cache_get(key, ttl, stale_ok=True)
                if stale is not None:
                    return None if stale is _MISSING else stale
            raise ProviderError(f"{provider or url}: sin conexión; este contenido requiere consulta en línea")
        host = urlsplit(url).netloc
        hdrs = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        hdrs.update(headers or {})
        for attempt in range(self.retries + 1):
            self._wait_turn(host, interval)
            self.requests += 1
            try:
                with self._open(Request(url, headers=hdrs), timeout=self.timeout) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                if strip is not None:
                    data = strip(data)
                if cache:
                    self._cache_put(key, data)
                return data
            except HTTPError as exc:
                if exc.code == 404:
                    if cache:
                        self._cache_put(key, None)
                    return None
                if exc.code in (429, 500, 502, 503, 504) and attempt < self.retries:
                    self._sleep(self._retry_after(exc, attempt))
                    continue
                raise ProviderError(f"{provider or host}: HTTP {exc.code}") from exc
            except (URLError, TimeoutError, OSError) as exc:
                if attempt < self.retries:
                    self._sleep(1.0 * (attempt + 1))
                    continue
                if cache:
                    stale = self._cache_get(key, ttl, stale_ok=True)
                    if stale is not None:
                        return None if stale is _MISSING else stale
                raise ProviderError(f"{provider or host}: sin conexión ({exc})") from exc
            except (UnicodeDecodeError, ValueError) as exc:
                raise ProviderError(f"{provider or host}: respuesta que no es JSON") from exc
        raise ProviderError(f"{provider or host}: sin respuesta")  # pragma: no cover
