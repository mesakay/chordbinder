"""Free, public sources of song data.

Every source is a small class with the same interface (:class:`Source`), so
adding a new site or API means adding one module and listing it in
:data:`REGISTRY`.
"""
from __future__ import annotations

from .base import HttpClient, Source, SourceBlocked, SourceError, SourceNotFound
from .chordsites import (
    AcordesWeb,
    ChordsAndTabs,
    CifraClub,
    CifrasComBr,
    GuitarETab,
    GuitarTabsCC,
    LaCuerda,
    WebPage,
)
from .local import LocalFile
from .lrclib import Lrclib, LyricsOvh
from .musicbrainz import MusicBrainz

REGISTRY: dict[str, type[Source]] = {
    "musicbrainz": MusicBrainz,
    "lrclib": Lrclib,
    "lyricsovh": LyricsOvh,
    "acordesweb": AcordesWeb,
    "cifras": CifrasComBr,
    "lacuerda": LaCuerda,
    "chordsandtabs": ChordsAndTabs,
    "guitaretab": GuitarETab,
    "guitartabs": GuitarTabsCC,
    "cifraclub": CifraClub,
}

# order matters: the agent tries them in this order and stops once two agree
DEFAULT_CHORD_SOURCES = ("acordesweb", "cifras", "lacuerda", "chordsandtabs", "guitaretab", "guitartabs", "cifraclub")
DEFAULT_LYRIC_SOURCES = ("lrclib", "lyricsovh")

__all__ = [
    "REGISTRY", "DEFAULT_CHORD_SOURCES", "DEFAULT_LYRIC_SOURCES", "HttpClient", "Source", "SourceError",
    "SourceBlocked", "SourceNotFound", "AcordesWeb", "ChordsAndTabs", "CifraClub",
    "CifrasComBr", "LyricsOvh", "GuitarTabsCC", "GuitarETab",
    "LaCuerda", "WebPage", "LocalFile", "Lrclib", "MusicBrainz",
]
