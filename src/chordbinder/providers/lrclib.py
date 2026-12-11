"""LRCLIB: duration and whether a recording is instrumental.

LRCLIB's lyrics are contributed by users and carry no licence from the
rights holders, so ChordBinder drops the lyric text before anything is
cached or returned. Only the metadata is used.
"""
from __future__ import annotations

from urllib.parse import urlencode

from .base import Evidence, Provider, Query, Terms
from .http import DAY
from .match import matches

API = "https://lrclib.net/api"
_KEEP = ("id", "trackName", "artistName", "albumName", "duration", "instrumental")


def _strip_lyrics(data):
    if isinstance(data, list):
        return [_strip_lyrics(x) for x in data]
    if isinstance(data, dict):
        return {k: data.get(k) for k in _KEEP if k in data}
    return data


class LRCLib(Provider):
    name = "lrclib"
    kinds = frozenset({"metadata"})
    terms = Terms(access="api", terms_url="https://lrclib.net/docs", rate_limit_s=0.5,
                  note="Solo duración e instrumental: las letras de LRCLIB no tienen licencia y no se guardan.")

    def metadata(self, q: Query) -> list[Evidence]:
        if not q.artist:
            return []
        url = f"{API}/search?" + urlencode({"track_name": q.title, "artist_name": q.artist})
        items = self.http.get_json(url, ttl=30 * DAY, interval=self.terms.rate_limit_s,
                                   provider=self.name, strip=_strip_lyrics) or []
        scored = [(matches(q.title, q.artist, it.get("trackName", ""), it.get("artistName", "")), it)
                  for it in items if isinstance(it, dict)]
        scored = [(s, it) for s, it in scored if s]
        if not scored:
            return []
        if q.duration:
            scored.sort(key=lambda e: (abs((e[1].get("duration") or 0) - q.duration), -e[0]))
        else:
            scored.sort(key=lambda e: -e[0])
        best = scored[0][1]
        page = f"https://lrclib.net/api/get/{best.get('id')}"
        out = []
        if best.get("duration"):
            out.append(Evidence("duration", round(best["duration"]), self.name, page))
        # LRCLIB's album is often a compilation or a reissue: not used to
        # cross-check the album of the original recording.
        if best.get("instrumental"):
            out.append(Evidence("instrumental", True, self.name, page))
        return out
