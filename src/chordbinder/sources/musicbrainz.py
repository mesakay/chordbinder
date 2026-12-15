"""MusicBrainz: open music encyclopedia (CC0 data, no key, 1 request/s).

Used to find every recording that matches a title, so homonymous songs and
live / acoustic versions can be shown to the user before anything is printed.
"""
from __future__ import annotations

import re

from ..models import Candidate
from .base import HttpClient, Source

API = "https://musicbrainz.org/ws/2/recording"
ARTIST_API = "https://musicbrainz.org/ws/2/artist"
_VERSION_WORDS = {
    "live": "live", "en vivo": "live", "ao vivo": "live", "acoustic": "acoustic", "acústico": "acoustic",
    "acustico": "acoustic", "unplugged": "acoustic", "remix": "remix", "demo": "demo",
    "instrumental": "instrumental", "remaster": "", "remastered": "",
}


def _q(text: str) -> str:
    return '"' + re.sub(r'(["\\])', r"\\\1", text) + '"'


def version_of(*texts: str) -> str:
    joined = " ".join(t.lower() for t in texts if t)
    for word, v in _VERSION_WORDS.items():
        if word in joined and v:
            return v
    return "studio"


class MusicBrainz(Source):
    name = "musicbrainz"
    kind = "versions"
    homepage = "https://musicbrainz.org"
    terms = "CC0 metadata; max 1 request/second with an identifying User-Agent."

    def __init__(self, http: HttpClient | None = None):
        super().__init__(http or HttpClient(min_interval=1.1))

    def candidates(self, title: str, artist: str = "", limit: int = 40) -> list[Candidate]:
        query = f"recording:{_q(title)}"
        if artist:
            query += f" AND artist:{_q(artist)}"
        data = self.http.get(API, api=True, query=query, fmt="json", limit=str(limit)).json()
        return [self._candidate(rec, title) for rec in data.get("recordings", [])]

    # ------------------------------------------------------------- explore
    def explore(self, *, title: str = "", artist: str = "", decade: int | None = None, genre: str = "",
                country: str = "", artist_id: str = "", text: str = "", limit: int = 50,
                offset: int = 0) -> tuple[list[Candidate], int]:
        """Free search for the web app: any combination of song title, artist,
        decade (1960 -> 1960-1969), genre/tag, release country and free text.
        Returns (candidates, total matches)."""
        parts = []
        if text:
            parts.append(f"({_q(text)} OR recording:{_q(text)} OR artist:{_q(text)})")
        if title:
            parts.append(f"recording:{_q(title)}")
        if artist:
            parts.append(f"artist:{_q(artist)}")
        if artist_id:
            parts.append(f"arid:{artist_id}")
        if decade:
            parts.append(f"firstreleasedate:[{decade} TO {decade + 9}]")
        if genre:
            parts.append(f"tag:{_q(genre.lower())}")
        if country:
            parts.append(f"country:{country.upper()}")
        if not parts:
            return [], 0
        query = " AND ".join(parts) + " AND video:false"
        data = self.http.get(API, api=True, query=query, fmt="json", limit=str(limit),
                             offset=str(offset)).json()
        out = []
        for rec in data.get("recordings", []):
            out.append(self._candidate(rec, title))
        return out, int(data.get("count", len(out)))

    def artists(self, name: str, limit: int = 12) -> list[dict]:
        data = self.http.get(ARTIST_API, api=True, query=f"artist:{_q(name)}", fmt="json",
                             limit=str(limit)).json()
        out = []
        for a in data.get("artists", []):
            span = a.get("life-span") or {}
            tags = sorted(a.get("tags") or [], key=lambda t: -t.get("count", 0))
            out.append({
                "id": a.get("id", ""), "name": a.get("name", ""), "country": a.get("country", ""),
                "type": a.get("type", ""), "disambiguation": a.get("disambiguation", ""),
                "begin": (span.get("begin") or "")[:4], "end": (span.get("end") or "")[:4],
                "tags": [t["name"] for t in tags[:4]], "score": a.get("score", 0),
            })
        return out

    def _candidate(self, rec: dict, title: str = "") -> Candidate:
        credit = "".join(a.get("name", "") + a.get("joinphrase", "") for a in rec.get("artist-credit", []))
        releases = rec.get("releases") or []
        album, year = "", ""
        dated = sorted((r for r in releases if r.get("date")), key=lambda r: r["date"])
        if dated:
            album, year = dated[0].get("title", ""), dated[0]["date"][:4]
        elif releases:
            album = releases[0].get("title", "")
        year = year or (rec.get("first-release-date") or "")[:4]
        c = Candidate(
            title=rec.get("title", title), artist=credit, album=album, year=year,
            version=version_of(rec.get("disambiguation", ""), rec.get("title", ""), album),
            source=self.name, ref=rec.get("id", ""), score=float(rec.get("score", 0)),
        )
        c.tags = [t["name"] for t in sorted(rec.get("tags") or [], key=lambda t: -t.get("count", 0))[:3]]
        c.length = int(rec.get("length") or 0) // 1000
        c.releases = len(releases)
        credits = rec.get("artist-credit") or []
        c.artist_id = ((credits[0].get("artist") or {}).get("id", "")) if credits else ""
        return c
