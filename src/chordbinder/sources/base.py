"""Shared HTTP client and the Source interface.

The client is polite by design: it identifies itself, honours robots.txt,
keeps a minimum interval between requests to the same host, retries briefly
on 429/503 and never raises on network trouble without telling the caller
which source failed, so the search can carry on with the other sources.
"""
from __future__ import annotations

import threading
import time
import unicodedata
import urllib.robotparser
from urllib.parse import urlsplit

import httpx

from .. import __version__
from ..models import Candidate, Sheet

USER_AGENT = f"ChordBinder/{__version__} (+https://github.com/mesakay/chordbinder; personal songbook tool)"


class SourceError(Exception):
    """A source could not answer (network error, unexpected page…)."""


class SourceBlocked(SourceError):
    """robots.txt or the server refuses automated access."""


class SourceNotFound(SourceError):
    """The source answered, but has no such song."""


class HttpClient:
    def __init__(self, *, timeout: float = 12.0, min_interval: float = 1.0, retries: int = 2,
                 respect_robots: bool = True, transport: httpx.BaseTransport | None = None,
                 cache=None):
        self.client = httpx.Client(timeout=timeout, follow_redirects=True, transport=transport,
                                   headers={"User-Agent": USER_AGENT, "Accept-Language": "es,en;q=0.8"})
        self.min_interval = min_interval
        self.cache = cache                      # DiskCache for API answers (api=True), or None
        self.retries = retries
        self.respect_robots = respect_robots
        self._last: dict[str, float] = {}
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        self._delay: dict[str, float] = {}      # Crawl-delay asked by a site's robots.txt (capped at 10 s)
        # the web app serves several requests at once: one request at a time per host keeps the
        # politeness interval honest (MusicBrainz answers bursts with timeouts / 503)
        self._locks: dict[str, threading.Lock] = {}
        self._locks_guard = threading.Lock()

    # ------------------------------------------------------------ robots
    def allowed(self, url: str) -> bool:
        if not self.respect_robots:
            return True
        parts = urlsplit(url)
        base = f"{parts.scheme}://{parts.netloc}"
        if base not in self._robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                r = self.client.get(base + "/robots.txt")
                if r.status_code >= 400:
                    rp = None          # no robots.txt: everything allowed
                else:
                    rp.parse(r.text.splitlines())
            except httpx.HTTPError:
                rp = None
            self._robots[base] = rp
            if rp is not None:
                try:
                    delay = rp.crawl_delay(USER_AGENT)
                except (AttributeError, ValueError):
                    delay = None
                if delay:
                    self._delay[parts.netloc] = min(float(delay), 10.0)
        rp = self._robots[base]
        return True if rp is None else rp.can_fetch(USER_AGENT, url)

    # --------------------------------------------------------------- get
    def get(self, url: str, *, api: bool = False, **params) -> httpx.Response:
        """GET ``url``. ``api=True`` is for documented public APIs (MusicBrainz,
        LRCLIB), which are meant for programs: robots.txt, written for web
        crawlers, is only checked for web pages."""
        if not api and not self.allowed(url):
            raise SourceBlocked(f"robots.txt does not allow {url}")
        host = urlsplit(url).netloc
        ckey = self.cache.key("GET", url, params) if (api and self.cache) else None
        if ckey:
            hit = self.cache.get(ckey)
            if hit is not None:
                return httpx.Response(200, content=hit, request=httpx.Request("GET", url),
                                      headers={"Content-Type": "application/json", "X-Cache": "hit"})
        with self._locks_guard:
            lock = self._locks.setdefault(host, threading.Lock())
        with lock:
            r = self._get(url, host, params)
        if ckey:
            self.cache.put(ckey, r.content)
        return r

    def _get(self, url: str, host: str, params: dict) -> httpx.Response:
        for attempt in range(self.retries + 1):
            wait = max(self.min_interval, self._delay.get(host, 0)) - (time.monotonic() - self._last.get(host, 0))
            if wait > 0:
                time.sleep(wait)
            self._last[host] = time.monotonic()
            try:
                r = self.client.get(url, params=params or None)
            except httpx.HTTPError as e:
                if attempt == self.retries:
                    raise SourceError(f"{host}: {e.__class__.__name__}: {e}") from e
                time.sleep(1.5 * (attempt + 1))      # a slow server gets a moment before the retry
                continue
            if r.status_code in (429, 503) and attempt < self.retries:
                time.sleep(min(float(r.headers.get("Retry-After", 2) or 2), 10))
                continue
            if r.status_code == 404:
                raise SourceNotFound(f"{url}: 404")
            if r.status_code in (401, 403):
                raise SourceBlocked(f"{url}: HTTP {r.status_code}")
            if r.status_code >= 400:
                raise SourceError(f"{url}: HTTP {r.status_code}")
            return r
        raise SourceError(f"{url}: no answer")

    def close(self):
        self.client.close()


def slugify(text: str, sep: str = "-") -> str:
    """'Mercedes Sosa' -> 'mercedes-sosa' ; 'Canción del Árbol' -> 'cancion-del-arbol'."""
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    t = t.replace("&", " and ").replace("'", "")
    out, prev = [], False
    for ch in t:
        if ch.isalnum():
            out.append(ch)
            prev = False
        elif not prev:
            out.append(sep)
            prev = True
    return "".join(out).strip(sep)


class Source:
    """Interface of every source. A source implements one or more of
    ``candidates`` (find recordings), ``sheet`` (chords/lyrics/tabs)."""

    name = "source"
    kind = "chords"           # "versions", "chords" or "lyrics"
    homepage = ""
    terms = ""                # how the data may be used

    def __init__(self, http: HttpClient | None = None):
        self.http = http or HttpClient()

    def candidates(self, title: str, artist: str = "") -> list[Candidate]:
        return []

    def sheet(self, title: str, artist: str) -> Sheet:
        raise SourceNotFound(f"{self.name} cannot provide sheets")
