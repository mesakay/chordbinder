"""LRCLIB: free, open lyrics database with a public JSON API (no key).

Lyrics are fetched at run time for the user's personal songbook only; they
are never stored in the package or shipped with it.
"""
from __future__ import annotations

from ..models import LyricLine, Section, Sheet
from .base import HttpClient, Source, SourceNotFound

API = "https://lrclib.net/api"


def lyrics_to_sections(text: str) -> list[Section]:
    sections, cur = [], []
    for line in text.splitlines():
        if line.strip():
            cur.append(LyricLine(line.strip(), []))
        elif cur:
            sections.append(Section("verse", "", cur))
            cur = []
    if cur:
        sections.append(Section("verse", "", cur))
    return sections


class Lrclib(Source):
    name = "lrclib"
    kind = "lyrics"
    homepage = "https://lrclib.net"
    terms = "Free public API; lyrics used only for the user's private printout."

    def __init__(self, http: HttpClient | None = None):
        super().__init__(http or HttpClient(min_interval=0.5))

    def sheet(self, title: str, artist: str) -> Sheet:
        data = None
        if artist:
            r = None
            try:
                r = self.http.get(f"{API}/get", api=True, track_name=title, artist_name=artist)
                data = r.json()
            except SourceNotFound:
                data = None
        if not data or not data.get("plainLyrics"):
            hits = self.http.get(f"{API}/search", api=True, track_name=title, artist_name=artist).json()
            hits = [h for h in hits if h.get("plainLyrics")]
            if not hits:
                raise SourceNotFound(f"lrclib: no lyrics for {title} / {artist}")
            data = hits[0]
        if data.get("instrumental"):
            raise SourceNotFound("lrclib: instrumental track")
        return Sheet(title=data.get("trackName", title), artist=data.get("artistName", artist),
                     source=self.name, url=f"https://lrclib.net/api/get/{data.get('id', '')}",
                     sections=lyrics_to_sections(data["plainLyrics"]), has_chords=False)


class LyricsOvh(Source):
    """lyrics.ovh: free lyrics API (plain text, no key). Backup for LRCLIB."""

    name = "lyricsovh"
    kind = "lyrics"
    homepage = "https://lyrics.ovh"
    terms = "Free public API; lyrics for personal use only."

    def sheet(self, title: str, artist: str) -> Sheet:
        from urllib.parse import quote
        url = f"https://api.lyrics.ovh/v1/{quote(artist, safe='')}/{quote(title, safe='')}"
        data = self.http.get(url, api=True).json()
        text = (data or {}).get("lyrics") or ""
        if not text.strip():
            raise SourceNotFound(f"lyrics.ovh: no lyrics for {artist} - {title}")
        text = text.replace("\r\n", "\n")
        return Sheet(title=title, artist=artist, source=self.name, url=url,
                     sections=lyrics_to_sections(text), has_chords=False)
