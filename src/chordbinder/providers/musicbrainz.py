"""MusicBrainz: which recordings of a title exist (artist, year, album, length).

Open data (CC0), no key. Terms: about 1 request per second and a User-Agent
that identifies the application.
"""
from __future__ import annotations

from urllib.parse import urlencode

from .base import Evidence, Provider, Query, Terms, Version
from .http import DAY
from .match import matches, norm

API = "https://musicbrainz.org/ws/2/recording"


def _lucene(text: str) -> str:
    return '"' + text.replace("\\", " ").replace('"', " ") + '"'


class MusicBrainz(Provider):
    name = "musicbrainz"
    kinds = frozenset({"versions", "metadata"})
    terms = Terms(access="api", terms_url="https://musicbrainz.org/doc/MusicBrainz_API/Rate_Limiting",
                  rate_limit_s=1.1, attribution="Datos de MusicBrainz (CC0)",
                  note="Versiones, año, álbum y duración. Sin clave.")

    def _search(self, q: Query) -> list[dict]:
        parts = [f"recording:{_lucene(q.title)}"]
        if q.artist:
            parts.append(f"artist:{_lucene(q.artist)}")
        url = API + "?" + urlencode({"query": " AND ".join(parts), "fmt": "json", "limit": 50})
        data = self.http.get_json(url, ttl=7 * DAY, interval=self.terms.rate_limit_s, provider=self.name)
        return (data or {}).get("recordings") or []

    @staticmethod
    def _artist(rec: dict) -> str:
        return "".join(c.get("name", "") + c.get("joinphrase", "") for c in rec.get("artist-credit") or [])

    @staticmethod
    def _studio_release(rec: dict) -> dict | None:
        """Earliest official album/single release that isn't a compilation or live."""
        best = None
        for rel in rec.get("releases") or []:
            rg = rel.get("release-group") or {}
            if rel.get("status", "Official") != "Official":
                continue
            if set(rg.get("secondary-types") or []) & {"Compilation", "Live", "Remix", "DJ-mix"}:
                continue
            if best is None or (rel.get("date") or "9999") < (best.get("date") or "9999"):
                best = rel
        return best

    def versions(self, q: Query) -> list[Version]:
        groups: dict[tuple, Version] = {}
        for rec in self._search(q):
            artist = self._artist(rec)
            score = matches(q.title, q.artist, rec.get("title", ""), artist)
            if not score:
                continue
            dis = (rec.get("disambiguation") or "").strip()
            if "live" in dis.casefold() or "demo" in dis.casefold():
                continue
            rel = self._studio_release(rec)
            year = (rec.get("first-release-date") or (rel or {}).get("date") or "")[:4]
            length = rec.get("length")
            v = Version(title=rec.get("title", ""), artist=artist, year=year,
                        album=(rel or {}).get("title", ""), disambiguation=dis,
                        duration=round(length / 1000) if length else None, provider=self.name,
                        url=f"https://musicbrainz.org/recording/{rec.get('id')}",
                        score=round(score * (rec.get("score", 100) / 100), 3))
            k = (norm(artist), norm(v.title), norm(dis))
            old = groups.get(k)
            # keep the earliest year (the original), and fill in an album if missing
            if old is None or (v.year and (not old.year or v.year < old.year)) or (not old.album and v.album and v.year == old.year):
                groups[k] = v
        return sorted(groups.values(), key=lambda v: (-v.score, v.year or "9999"))

    def metadata(self, q: Query) -> list[Evidence]:
        if not q.artist:
            return []
        vs = [v for v in self.versions(q) if not v.disambiguation]
        if not vs:
            return []
        v = vs[0]
        out = []
        if v.duration:
            out.append(Evidence("duration", v.duration, self.name, v.url))
        if v.year:
            out.append(Evidence("year", v.year, self.name, v.url))
        if v.album:
            out.append(Evidence("album", v.album, self.name, v.url))
        return out
