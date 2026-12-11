"""Musixmatch: identify a track and retain its licensed lyrics-page URL.

The current API integration does not request or store a lyric body. The URL
is kept as source metadata and is never rendered as a QR code in the PDF.
"""
from __future__ import annotations

from urllib.parse import urlencode

from .base import Evidence, LyricsLink, Provider, Query, Terms
from .http import DAY
from .match import matches

API = "https://api.musixmatch.com/ws/1.1"
_KEEP = ("track_id", "track_name", "artist_name", "album_name", "track_length",
         "has_lyrics", "instrumental", "track_share_url")


def _strip(data):
    try:
        track = data["message"]["body"]["track"]
    except (KeyError, TypeError):
        return {"track": None}
    return {"track": {k: track.get(k) for k in _KEEP}}


class Musixmatch(Provider):
    name = "musixmatch"
    kinds = frozenset({"lyrics_link", "metadata"})
    key_env = "CHORDBINDER_MUSIXMATCH_KEY"
    terms = Terms(access="api", terms_url="https://about.musixmatch.com/apiterms", rate_limit_s=0.5,
                  attribution="Letra: Musixmatch", lyrics_text=False,
                  note="Referencia a página de letras; esta integración no obtiene texto imprimible.")

    def _track(self, q: Query) -> dict | None:
        if not q.artist:
            return None
        params = {"q_track": q.title, "q_artist": q.artist}
        public = f"{API}/matcher.track.get?{urlencode(params)}"
        url = f"{API}/matcher.track.get?{urlencode({**params, 'apikey': self.api_key()})}"
        data = self.http.get_json(url, cache_key=public, ttl=30 * DAY, interval=self.terms.rate_limit_s,
                                  provider=self.name, strip=_strip) or {}
        t = data.get("track")
        if not t or not matches(q.title, q.artist, t.get("track_name", ""), t.get("artist_name", "")):
            return None
        return t

    def lyrics_link(self, q: Query) -> LyricsLink | None:
        t = self._track(q)
        if not t or not t.get("has_lyrics") or not t.get("track_share_url"):
            return None
        url = t["track_share_url"].split("?")[0]
        return LyricsLink(url=url, provider=self.name, licensed=True)

    def metadata(self, q: Query) -> list[Evidence]:
        t = self._track(q)
        if not t:
            return []
        page = (t.get("track_share_url") or "").split("?")[0]
        out = []
        if t.get("track_length"):
            out.append(Evidence("duration", int(t["track_length"]), self.name, page))
        if t.get("album_name"):
            out.append(Evidence("album", t["album_name"], self.name, page))
        if t.get("instrumental"):
            out.append(Evidence("instrumental", True, self.name, page))
        return out
