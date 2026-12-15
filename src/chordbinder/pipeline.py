"""High-level API used by the CLI and by the Claude Code skill.

    from chordbinder.pipeline import make_song, Request
    song, report = make_song(Request("De música ligera", "Soda Stereo", level="beginner"))
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field

from .i18n import DEFAULT_NOTATION
from .models import Song
from .music.chordsheet import fill_repeated_chords
from .music.crosscheck import crosscheck
from .music.levels import adapt, normalize_level
from .music.notation import normalize_notation
from .music.structure import fill_repeated_lines, mark_choruses, regroup_stanzas
from .search.agent import hunt
from .search.engine import SearchResult
from .sources import (
    DEFAULT_CHORD_SOURCES,
    DEFAULT_LYRIC_SOURCES,
    REGISTRY,
    HttpClient,
    LocalFile,
    Source,
    WebPage,
)


class NoChordsFound(RuntimeError):
    def __init__(self, result: SearchResult):
        super().__init__("no source returned chords for this song")
        self.result = result


@dataclass
class Request:
    title: str
    artist: str
    level: str = "intermediate"
    notation: str | None = None      # None: language default (es → Do)
    lang: str = "es"
    files: list[str] = field(default_factory=list)
    urls: list[str] = field(default_factory=list)
    web: bool = True                 # query the online sources
    chord_sources: tuple[str, ...] = DEFAULT_CHORD_SOURCES
    lyric_sources: tuple[str, ...] = DEFAULT_LYRIC_SOURCES
    album: str = ""
    year: str = ""


def build_sources(req: Request, http: HttpClient | None = None) -> list[Source]:
    http = http or HttpClient()
    out: list[Source] = [LocalFile(p) for p in req.files]
    out += [WebPage(u, http, name=f"web:{u.split('/')[2] if '//' in u else u}") for u in req.urls]
    if req.web:
        out += [REGISTRY[n](http) for n in req.chord_sources + req.lyric_sources if n in REGISTRY]
    return out


def make_song(req: Request, sources: list[Source] | None = None, *, on_event=None) -> tuple[Song, dict]:
    """Find, cross-check and adapt the song. ``on_event`` receives the search
    agent's progress (see :func:`chordbinder.search.agent.hunt`)."""
    sources = sources if sources is not None else build_sources(req)
    result = hunt(req.title, req.artist, sources, on_event=on_event)
    if not result.chord_sheets:
        raise NoChordsFound(result)
    cc = crosscheck(result.sheets, title=req.title, artist=req.artist)
    song = cc.song
    lyric_sheets = [s for s in result.sheets if not s.has_chords]
    if regroup_stanzas(song.sections, lyric_sheets):
        song.notes.append(f"@regrouped:{mark_choruses(song.sections)}")
    lines = fill_repeated_lines(song.sections)
    if lines:
        song.notes.append(f"@repeat_lines:{lines}")
    filled = fill_repeated_chords(song.sections)
    if filled:
        song.notes.append(f"@repeat_chords:{filled}")
    song.album, song.year = req.album or song.album, req.year or song.year
    song.lang = req.lang
    song.notation = normalize_notation(req.notation, DEFAULT_NOTATION.get(req.lang, "C"))
    song.level = normalize_level(req.level)
    full = copy.deepcopy(song)            # unsimplified: can be re-rendered at any level
    song = adapt(song, song.level)
    report = {"crosscheck": cc.report(), "attempts": result.report(), "full_song": full.to_dict()}
    return song, report
