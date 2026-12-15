"""Chord notation: C (American), Do (Latin) and H (German)."""
from __future__ import annotations

from .chords import parse

LATIN = {"C": "Do", "D": "Re", "E": "Mi", "F": "Fa", "G": "Sol", "A": "La", "B": "Si"}
LATIN_INV = {v.lower(): k for k, v in LATIN.items()}

ALIASES = {
    "c": "C", "american": "C", "anglo": "C", "english": "C", "abc": "C",
    "do": "Do", "latin": "Do", "latina": "Do", "solfeo": "Do", "dore": "Do",
    "h": "H", "german": "H", "alemana": "H", "deutsch": "H",
}
NOTATIONS = ("C", "Do", "H")


def normalize_notation(value: str | None, default: str = "C") -> str:
    if not value:
        return default
    key = value.strip().lower().replace(" ", "").replace("/", "")
    if key in ALIASES:
        return ALIASES[key]
    raise ValueError(f"notación desconocida: {value!r} (usá C, Do o H)")


def _note(note: str, notation: str) -> str:
    if notation == "Do":
        return LATIN[note[0]] + note[1:]
    if notation == "H":
        if note == "B":
            return "H"
        if note == "Bb":
            return "B"
    return note


def to_notation(token: str, notation: str = "C") -> str:
    """'F#m7/C#' -> 'Fa#m7/Do#' (Do) ; 'Bb' -> 'B', 'B' -> 'H' (H)."""
    if notation == "C":
        return token
    ch = parse(token)
    if not ch:
        return token
    out = _note(ch.root, notation) + ch.quality
    if ch.bass:
        out += "/" + _note(ch.bass, notation)
    return out


def from_notation(token: str) -> str:
    """Read a chord written as Do/Re/Mi or with German H and return it in
    American notation. American tokens are returned unchanged."""
    t = token.strip()
    if parse(t) and not t.lower().startswith(("do", "re", "mi", "sol", "la", "si")):
        return t          # already American (also keeps "Fadd9" from reading as "Fa"+"dd9")
    low = t.lower()
    for name in sorted(LATIN_INV, key=len, reverse=True):   # "sol" before "si"
        if low.startswith(name):
            rest = t[len(name):]
            if "/" in rest:
                q, bass = rest.split("/", 1)
                return LATIN_INV[name] + q + "/" + from_notation(bass)
            return LATIN_INV[name] + rest
    if t.startswith("H"):
        return "B" + t[1:]
    return t
