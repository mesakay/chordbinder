"""Musixmatch: identify recordings and retrieve lyrics through its licensed API.

Full-text retrieval is deliberately gated by an explicit configuration flag:
the operator must have a Musixmatch contract that permits full-text use and
local printing/storage. Lyric responses are never cached by ChordBinder.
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
    kinds = frozenset({"lyrics_link", "lyrics_text", "metadata"})
    key_env = "CHORDBINDER_MUSIXMATCH_KEY"
    terms = Terms(access="api", terms_url="https://about.musixmatch.com/apiterms", rate_limit_s=0.5,
                  attribution="Lyrics powered by Musixmatch", lyrics_text=True,
                  note=("El texto completo requiere CHORDBINDER_MUSIXMATCH_PRINT_LICENSE=1 y un plan/contrato "
                        "que permita expresamente reproducir, imprimir y conservar letras. "
                        "Las respuestas de letras no se guardan en la caché."))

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


    def lyrics_text(self, q: Query) -> dict | None:
        """Return full licensed lyrics only under an explicitly confirmed print licence.

        Musixmatch free/developer tiers may return snippets or restricted lyrics.
        ChordBinder refuses restricted or visibly truncated responses rather than
        presenting a fragment as a complete song.
        """
        import os
        enabled = (os.environ.get("CHORDBINDER_MUSIXMATCH_PRINT_LICENSE", "") == "1"
                   or self.config.get("musixmatch_print_license_confirmed") is True)
        if not enabled:
            return None
        track = self._track(q)
        if not track or not track.get("track_id") or not track.get("has_lyrics"):
            return None
        params = {"track_id": track["track_id"], "apikey": self.api_key()}
        url = f"{API}/track.lyrics.get?{urlencode(params)}"
        # Do not cache licensed lyric bodies. The song JSON is only written after
        # the operator explicitly confirms their contract permits local retention.
        data = self.http.get_json(url, ttl=0, interval=self.terms.rate_limit_s,
                                  provider=self.name, cache=False) or {}
        try:
            msg = data["message"]
            status = int(msg.get("header", {}).get("status_code", 0))
            lyric = msg["body"]["lyrics"]
        except (KeyError, TypeError, ValueError):
            return None
        if status != 200 or not isinstance(lyric, dict):
            return None
        body = (lyric.get("lyrics_body") or "").strip()
        if not body or lyric.get("restricted") in (1, True, "1"):
            return None
        # Some API plans return a short preview with an ellipsis. Never label it full.
        if body.endswith(("...", "…")):
            return None
        copyright_line = (lyric.get("lyrics_copyright") or "").strip()
        backlink = lyric.get("backlink_url") or track.get("track_share_url") or ""
        return {
            "text": body,
            "provider": self.name,
            "url": backlink.split("?")[0],
            "copyright": copyright_line,
            "attribution": "Lyrics powered by Musixmatch",
            "language": lyric.get("lyrics_language") or "",
        }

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
