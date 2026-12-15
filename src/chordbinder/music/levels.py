"""Adapt a song to Principiante / Intermedio / Avanzado.

beginner      open chords only (extensions dropped, slash basses removed),
              capo suggested to avoid barre chords, riffs simplified (no
              hammer-ons, bends, slides… just the notes).
intermediate  barre chords and useful inversions kept, sevenths kept,
              colour tones above the 7th reduced; riffs kept with techniques.
advanced      everything exactly as transcribed: extended voicings,
              inversions and full riff techniques.
"""
from __future__ import annotations

import copy
import re

from ..models import LEVELS, LyricLine, Section, Song, Tab
from .chords import Chord, key_prefers_flats, parse, transpose, transpose_key
from .shapes import shape_for

# How each quality is reduced for a level. Anything not listed is kept.
_BEGINNER = {
    "maj7": "", "maj9": "", "6": "", "9": "7", "11": "7", "13": "7", "add9": "", "sus2": "",
    "sus4": "", "7sus4": "7", "m9": "m", "m6": "m", "madd9": "m", "m7b5": "m", "dim7": "dim",
    "7b9": "7", "7#9": "7", "aug": "", "5": "", "m7": "m7", "7": "7", "dim": "dim",
}
_INTERMEDIATE = {
    "9": "7", "11": "7", "13": "7", "maj9": "maj7", "m9": "m7", "7b9": "7", "7#9": "7",
}
# Sevenths a beginner can play as open shapes; other m7 / 7 are reduced to triads.
_OPEN_SEVENTHS = {"A7", "B7", "C7", "D7", "E7", "G7", "Am7", "Dm7", "Em7"}

LEVEL_ALIASES = {
    "beginner": "beginner", "principiante": "beginner", "básico": "beginner", "basico": "beginner",
    "easy": "beginner", "fácil": "beginner", "facil": "beginner", "1": "beginner", "iniciante": "beginner",
    "intermediate": "intermediate", "intermedio": "intermediate", "medio": "intermediate",
    "2": "intermediate", "intermediário": "intermediate",
    "advanced": "advanced", "avanzado": "advanced", "experto": "advanced", "3": "advanced",
    "avançado": "advanced", "hard": "advanced",
}


def normalize_level(value: str | None, default: str = "intermediate") -> str:
    if not value:
        return default
    key = value.strip().lower()
    if key in LEVEL_ALIASES:
        return LEVEL_ALIASES[key]
    raise ValueError(f"nivel desconocido: {value!r} (principiante, intermedio o avanzado)")


def simplify_chord(token: str, level: str) -> str:
    ch = parse(token)
    if not ch or level == "advanced":
        return token
    if level == "beginner":
        q = _BEGINNER.get(ch.quality, ch.quality)
        if q in ("7", "m7") and f"{ch.root}{q}" not in _OPEN_SEVENTHS:
            q = "" if q == "7" else "m"
        if ch.quality not in _BEGINNER and q not in ("", "m", "7", "m7", "dim"):
            q = "m" if ch.is_minor else ""
        return str(Chord(ch.root, q, None))
    q = _INTERMEDIATE.get(ch.quality, ch.quality)
    return str(Chord(ch.root, q, ch.bass))


def chord_cost(chords: list[str], level: str) -> int:
    cost = 0
    for c in chords:
        sh = shape_for(c, level)
        cost += 4 if sh is None else sh.difficulty * (2 if level == "beginner" else 1)
    return cost


def best_capo(chords: list[str], level: str, max_capo: int = 7) -> int:
    """Capo position that makes the chord shapes easiest (ties keep the lower)."""
    best = (chord_cost(chords, level), 0)
    for capo in range(1, max_capo + 1):
        shapes = [transpose(c, -capo) for c in chords]
        cost = chord_cost(shapes, level) + (capo + 1) // 2   # prefer low capos
        if cost < best[0]:
            best = (cost, capo)
    return best[1]


_TECHNIQUE = re.compile(r"[hpbr/\\~^svx*()]")


def simplify_tab(tab: Tab) -> Tab:
    """Beginner riff: keep the notes, drop techniques (h p b r / \\ ~ …)."""
    lines = []
    for ln in tab.lines:
        head, sep, body = ln.partition("|")
        if not sep:
            head, body = "", ln
        body = re.sub(r"\(\d+\)", lambda m: "-" * len(m.group()), body)  # ghost notes
        body = _TECHNIQUE.sub("-", body)
        lines.append(f"{head}{sep}{body}")
    return Tab(tab.name, lines, tab.note)


def _dedupe(chords: list[tuple[int, str]]) -> list[tuple[int, str]]:
    """Drop a chord equal to the previous one on the same line (E7sus4 E7 -> E7 E7 -> E7)."""
    out: list[tuple[int, str]] = []
    for col, ch in chords:
        if out and out[-1][1] == ch:
            continue
        out.append((col, ch))
    return out


def adapt(song: Song, level: str, *, allow_capo: bool = True) -> Song:
    """Return a copy of ``song`` adapted to ``level`` with notes explaining
    every change (in English keys; the PDF translates them)."""
    level = normalize_level(level)
    out = copy.deepcopy(song)
    out.level = level
    changes: dict[str, str] = {}

    def conv(c: str) -> str:
        new = simplify_chord(c, level)
        if new != c:
            changes[c] = new
        return new

    out.sections = [
        Section(s.kind, s.label, [LyricLine(ln.lyric, _dedupe([(col, conv(c)) for col, c in ln.chords]))
                                  for ln in s.lines], s.repeat)
        for s in out.sections
    ]
    if changes:
        pairs = ", ".join(f"{a}→{b}" for a, b in changes.items())
        out.notes.append(f"@simplified:{pairs}")

    if level == "beginner" and allow_capo:
        chords = out.chords_used()
        capo = best_capo(chords, level)
        if capo and out.capo == 0:
            flats = key_prefers_flats(transpose_key(out.key, -capo)) if out.key else False
            out.sections = [
                Section(s.kind, s.label,
                        [LyricLine(ln.lyric, [(col, transpose(c, -capo, flats)) for col, c in ln.chords])
                         for ln in s.lines], s.repeat)
                for s in out.sections
            ]
            out.capo = capo
            out.notes.append(f"@capo:{capo}")

    if level == "beginner":
        simple = [simplify_tab(t) for t in out.tabs[:2]]
        if [t.lines for t in simple] != [t.lines for t in out.tabs[:2]]:
            out.notes.append("@tab_simplified")
        out.tabs = simple
    elif level == "intermediate":
        out.tabs = out.tabs[:4]
    return out


__all__ = ["LEVELS", "adapt", "best_capo", "normalize_level", "simplify_chord", "simplify_tab"]
