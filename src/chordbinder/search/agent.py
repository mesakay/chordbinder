"""The search agent: keeps looking until some source has the chords.

It walks the chord sources in order, then tries spelling variants of the
title and artist ("(Remastered)", "Don't" -> "Dont", "The …"), and reports
every step through ``on_event`` so the user sees "not here, still looking
in …" while it works. It stops as soon as two sources with chords agree
(or every option is spent), so no site is hit more than needed.
"""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Iterable

from ..sources import Source
from .engine import Attempt, SearchResult, _try

Event = dict
_NOISE = re.compile(
    r"\s*[\(\[][^)\]]*(remaster|live|en vivo|ao vivo|version|versión|mono|stereo|edit|mix|demo|acoustic|"
    r"acústico|unplugged|feat\.?|ft\.?|bonus|single|\d{4})[^)\]]*[\)\]]\s*", re.I)
_DASH_TAIL = re.compile(r"\s+-\s+.*(remaster|live|version|edit|mix|mono|stereo|\d{4}).*$", re.I)


def _ascii(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()


def title_variants(title: str) -> list[str]:
    """Other spellings a chord site may use for the same song title."""
    out: list[str] = []

    def add(t: str):
        t = re.sub(r"\s+", " ", t).strip(" -")
        if t and t.lower() not in {o.lower() for o in out}:
            out.append(t)

    add(title)
    base = _DASH_TAIL.sub("", _NOISE.sub(" ", title))
    add(base)
    add(re.sub(r"\s*[\(\[].*?[\)\]]\s*", " ", base))         # any parenthesis
    add(base.replace("'", "").replace("’", ""))               # Don't -> Dont
    add(re.sub(r"^(the|el|la|los|las)\s+", "", base, flags=re.I))
    add(base.split(" / ")[0])
    add(_ascii(base))
    return out


def artist_variants(artist: str) -> list[str]:
    out = [artist]
    for alt in (re.sub(r"^the\s+", "", artist, flags=re.I), re.split(r"\s+(?:feat\.?|ft\.?|&|y|and|,)\s+",
                                                                         artist, flags=re.I)[0]):
        alt = alt.strip()
        if alt and alt.lower() not in {o.lower() for o in out}:
            out.append(alt)
    return out


def _label(src: Source) -> str:
    home = getattr(src, "homepage", "") or ""
    return re.sub(r"^https?://(www\.|acordes\.)?", "", home).rstrip("/") or src.name


def hunt(title: str, artist: str, sources: Iterable[Source], *, enough: int = 2,
         on_event: Callable[[Event], None] | None = None) -> SearchResult:
    """Ask every source for the song, trying variants until chords show up.

    Events (dicts) sent to ``on_event``:
    ``try`` (source, label, title, artist), ``hit``, ``miss`` (status),
    ``stage`` (what comes next), ``done`` (found: bool).
    """
    emit = on_event or (lambda e: None)
    sources = list(sources)
    chord_srcs = [s for s in sources if s.kind != "lyrics"]
    lyric_srcs = [s for s in sources if s.kind == "lyrics"]
    res = SearchResult()
    # "Carlos Gardel feat. Terig Tucci": chord sites file the song under the main artist
    main = artist_variants(artist)[-1] if re.search(r"\s(feat\.?|ft\.?|&|con|with)\s", artist, re.I) else artist
    blocked: set[str] = set()
    tried: set[tuple[str, str, str]] = set()

    def attempt(src: Source, t: str, a: str) -> None:
        key = (src.name, t.lower(), a.lower())
        if key in tried or src.name in blocked:
            return
        tried.add(key)
        emit({"type": "try", "source": src.name, "label": _label(src), "title": t, "artist": a})
        before = len(res.attempts)
        sheet = _try(src.name, lambda: src.sheet(t, a), res.attempts)
        status = res.attempts[-1].status if len(res.attempts) > before else "error"
        if sheet is not None:
            sheet.title, sheet.artist = title, artist        # keep the user's spelling
            res.sheets.append(sheet)
            emit({"type": "hit", "source": src.name, "label": _label(src), "chords": sheet.has_chords})
        else:
            if status == "blocked":
                blocked.add(src.name)
            emit({"type": "miss", "source": src.name, "label": _label(src), "status": status})

    def found() -> int:
        return len(res.chord_sheets)

    # stage 1: every chord source with the title as given
    for src in chord_srcs:
        if found() >= enough:
            break
        attempt(src, title, main)

    # stage 2: other spellings of title / artist on the sources that answered
    if not found():
        pairs = [(t, a) for a in artist_variants(artist) for t in title_variants(title)][1:]
        if pairs:
            emit({"type": "stage", "stage": "variants", "count": len(pairs)})
        for t, a in pairs:
            for src in chord_srcs:
                if found() >= 1:
                    break
                attempt(src, t, a)
            if found():
                break

    # lyrics: always (they fill and check the words of the chord sheet)
    for src in lyric_srcs:
        attempt(src, title, main)
        if not any(not s.has_chords for s in res.sheets):
            for t in title_variants(title)[1:3]:
                attempt(src, t, main)

    emit({"type": "done", "found": bool(found()), "sources": [s.source for s in res.chord_sheets]})
    return res


__all__ = ["hunt", "title_variants", "artist_variants", "Attempt", "SearchResult"]
