"""Small on-disk cache for the public music APIs (MusicBrainz, ListenBrainz).

MusicBrainz allows one request per second and is often slow, so a search with
filters can take a minute. Its answers change slowly: keeping them on disk for
two weeks makes a repeated search instant, also after a restart. Only API
metadata is stored (titles, artists, dates, tags), never lyrics or chords.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

DEFAULT_DIR = Path(os.environ.get("CHORDBINDER_HOME", Path.home() / ".chordbinder")) / "cache"
TTL = 14 * 24 * 3600


class DiskCache:
    def __init__(self, folder: Path | str = DEFAULT_DIR, ttl: float = TTL, max_files: int = 5000):
        self.folder = Path(folder)
        self.ttl = ttl
        self.max_files = max_files

    def _path(self, key: str) -> Path:
        h = hashlib.sha1(key.encode("utf-8")).hexdigest()
        return self.folder / h[:2] / f"{h}.json"

    def get(self, key: str) -> bytes | None:
        p = self._path(key)
        try:
            if time.time() - p.stat().st_mtime > self.ttl:
                return None
            return p.read_bytes()
        except OSError:
            return None

    def put(self, key: str, body: bytes) -> None:
        p = self._path(key)
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_suffix(".tmp")
            tmp.write_bytes(body)
            os.replace(tmp, p)
        except OSError:
            pass            # a cache that cannot write is just a slower app

    @staticmethod
    def key(method: str, url: str, params: dict | None = None, body: object = None) -> str:
        return json.dumps([method, url, sorted((params or {}).items()), body], sort_keys=True, default=str)
