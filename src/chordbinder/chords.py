"""Chord parsing, transposition, notation (C / Do / H) and guitar shapes.

Chords are always *stored* in American notation (C D E F G A B, with # and b).
They are converted to the reader's notation only when the PDF is drawn.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

SHARPS = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
FLATS = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
_PC = {n: i for i, n in enumerate(SHARPS)}
_PC.update({n: i for i, n in enumerate(FLATS)})
_PC.update({"Cb": 11, "Fb": 4, "E#": 5, "B#": 0})

# Suffix characters allowed after the root (m, 7, maj7, sus4, add9, º, (b9)...)
_SUFFIX = r"(?:maj|min|dim|aug|sus|add|no|m|M|º|°|ø|Δ|\+|-|\d|\(|\)|b|#|,)*"
CHORD_RE = re.compile(rf"^([A-G])([#b]?)({_SUFFIX})(?:/([A-G])([#b]?))?$")
_TOKEN_RE = re.compile(r"\S+")


@dataclass
class Chord:
    root: str          # e.g. "F#"
    suffix: str        # e.g. "m7"
    bass: str | None   # e.g. "E" in C/E

    @property
    def pc(self) -> int:
        return _PC[self.root]

    def __str__(self) -> str:
        return self.root + self.suffix + ("/" + self.bass if self.bass else "")


def parse(token: str) -> Chord | None:
    """Return a Chord if `token` looks like a chord symbol, else None."""
    m = CHORD_RE.match(token)
    if not m:
        return None
    root = m.group(1) + m.group(2)
    if root not in _PC:
        return None
    bass = (m.group(4) + m.group(5)) if m.group(4) else None
    return Chord(root, m.group(3), bass)


def is_chord(token: str) -> bool:
    return parse(token) is not None


def tokens(line: str) -> list[tuple[int, str]]:
    """(column, token) for every whitespace-separated token in a chord line."""
    return [(m.start(), m.group()) for m in _TOKEN_RE.finditer(line)]


def chords_in(line: str) -> list[str]:
    return [t for _, t in tokens(line) if is_chord(t)]


# ------------------------------------------------------------------ quality
_QUALITY_ALIASES = {
    "": "", "M": "", "maj": "",
    "m": "m", "min": "m", "-": "m",
    "7": "7", "m7": "m7", "min7": "m7", "-7": "m7",
    "maj7": "maj7", "7M": "maj7", "M7": "maj7", "Δ": "maj7", "Δ7": "maj7",
    "sus2": "sus2", "2": "sus2", "sus4": "sus4", "sus": "sus4", "4": "sus4", "add9": "add9", "add2": "add9",
    "5": "5", "6": "6", "m6": "m6", "9": "9",
    "dim": "dim", "º": "dim", "°": "dim", "aug": "aug", "+": "aug",
    "m7b5": "m7b5", "ø": "m7b5",
}


def quality(ch: Chord) -> str | None:
    return _QUALITY_ALIASES.get(ch.suffix)


# --------------------------------------------------------------- transposing
FLAT_KEYS = {"F", "Bb", "Eb", "Ab", "Db", "Dm", "Gm", "Cm", "Fm", "Bbm", "Ebm"}


def prefers_flats(key: str | None) -> bool:
    if not key:
        return False
    ch = parse(key)
    if not ch:
        return False
    k = FLATS[ch.pc] + ("m" if quality(ch) in ("m", "m7", "m6") else "")
    return k in FLAT_KEYS or "b" in ch.root


def _name(pc: int, flats: bool) -> str:
    return (FLATS if flats else SHARPS)[pc % 12]


def transpose_chord(token: str, semitones: int, flats: bool) -> str:
    ch = parse(token)
    if not ch:
        return token
    root = _name(ch.pc + semitones, flats)
    bass = _name(_PC[ch.bass] + semitones, flats) if ch.bass else None
    return str(Chord(root, ch.suffix, bass))


def transpose_key(key: str, semitones: int) -> str:
    """Move a key and spell it the usual way (Bb, not A#; F#m, not Gbm)."""
    ch = parse(key)
    if not ch:
        return key
    minor = quality(ch) in ("m", "m7", "m6")
    flat = _name(ch.pc + semitones, True)
    use_flat = (flat + ("m" if minor else "")) in FLAT_KEYS
    return _name(ch.pc + semitones, use_flat) + ch.suffix


def semitones_between(src_key: str, dst_key: str) -> int:
    a, b = parse(src_key), parse(dst_key)
    if not a or not b:
        raise ValueError(f"Not a key: {src_key!r} / {dst_key!r}")
    return (b.pc - a.pc) % 12


# ----------------------------------------------------- rewrite chord lines
def map_line(line: str, fn) -> str:
    """Apply fn to every chord token of a chord line, keeping each token at its
    original column when possible (pushing right only to avoid collisions)."""
    out = ""
    for col, tok in tokens(line):
        new = fn(tok) if is_chord(tok) else tok
        if out:
            col = max(col, len(out) + 1)
        out = out.ljust(col) + new
    return out


# ------------------------------------------------------------------ notation
LATIN = {
    "es": ["Do", "Re", "Mi", "Fa", "Sol", "La", "Si"],
    "it": ["Do", "Re", "Mi", "Fa", "Sol", "La", "Si"],
    "fr": ["Do", "Ré", "Mi", "Fa", "Sol", "La", "Si"],
    "pt": ["Dó", "Ré", "Mi", "Fá", "Sol", "Lá", "Si"],
}
_LETTERS = "CDEFGAB"
NOTATIONS = ("american", "latin", "german")


def _note(note: str, notation: str, lang: str) -> str:
    if notation == "latin":
        names = LATIN.get(lang, LATIN["es"])
        return names[_LETTERS.index(note[0])] + note[1:]
    if notation == "german":
        return {"B": "H", "Bb": "B"}.get(note, note)
    return note


def to_notation(token: str, notation: str = "american", lang: str = "en") -> str:
    """'F#m7/C#' -> 'Fa#m7/Do#' (latin) ; 'Bb' -> 'B' and 'B' -> 'H' (german)."""
    if notation == "american":
        return token
    ch = parse(token)
    if not ch:
        return token
    s = _note(ch.root, notation, lang) + ch.suffix
    if ch.bass:
        s += "/" + _note(ch.bass, notation, lang)
    return s


# -------------------------------------------------------------- guitar shapes
X = -1
# frets low E -> high e (-1 = muted), fingers (0 none, 1-4, 5 = thumb)
OPEN_SHAPES: dict[str, tuple[list[int], list[int]]] = {
    "C": ([X, 3, 2, 0, 1, 0], [0, 3, 2, 0, 1, 0]),
    "A": ([X, 0, 2, 2, 2, 0], [0, 0, 1, 2, 3, 0]),
    "G": ([3, 2, 0, 0, 0, 3], [2, 1, 0, 0, 0, 3]),
    "E": ([0, 2, 2, 1, 0, 0], [0, 2, 3, 1, 0, 0]),
    "D": ([X, X, 0, 2, 3, 2], [0, 0, 0, 1, 3, 2]),
    "Am": ([X, 0, 2, 2, 1, 0], [0, 0, 2, 3, 1, 0]),
    "Em": ([0, 2, 2, 0, 0, 0], [0, 2, 3, 0, 0, 0]),
    "Dm": ([X, X, 0, 2, 3, 1], [0, 0, 0, 2, 3, 1]),
    "A7": ([X, 0, 2, 0, 2, 0], [0, 0, 2, 0, 3, 0]),
    "D7": ([X, X, 0, 2, 1, 2], [0, 0, 0, 2, 1, 3]),
    "E7": ([0, 2, 0, 1, 0, 0], [0, 2, 0, 1, 0, 0]),
    "G7": ([3, 2, 0, 0, 0, 1], [3, 2, 0, 0, 0, 1]),
    "C7": ([X, 3, 2, 3, 1, 0], [0, 3, 2, 4, 1, 0]),
    "B7": ([X, 2, 1, 2, 0, 2], [0, 2, 1, 3, 0, 4]),
    "Am7": ([X, 0, 2, 0, 1, 0], [0, 0, 2, 0, 1, 0]),
    "Em7": ([0, 2, 0, 0, 0, 0], [0, 2, 0, 0, 0, 0]),
    "Dm7": ([X, X, 0, 2, 1, 1], [0, 0, 0, 2, 1, 1]),
    "Cmaj7": ([X, 3, 2, 0, 0, 0], [0, 3, 2, 0, 0, 0]),
    "Fmaj7": ([X, X, 3, 2, 1, 0], [0, 0, 3, 2, 1, 0]),
    "Amaj7": ([X, 0, 2, 1, 2, 0], [0, 0, 2, 1, 3, 0]),
    "Dmaj7": ([X, X, 0, 2, 2, 2], [0, 0, 0, 1, 2, 3]),
    "Gmaj7": ([3, 2, 0, 0, 0, 2], [3, 2, 0, 0, 0, 1]),
    "Emaj7": ([0, 2, 1, 1, 0, 0], [0, 3, 1, 2, 0, 0]),
    "Asus2": ([X, 0, 2, 2, 0, 0], [0, 0, 1, 2, 0, 0]),
    "Asus4": ([X, 0, 2, 2, 3, 0], [0, 0, 1, 2, 3, 0]),
    "Dsus2": ([X, X, 0, 2, 3, 0], [0, 0, 0, 1, 3, 0]),
    "Dsus4": ([X, X, 0, 2, 3, 3], [0, 0, 0, 1, 3, 4]),
    "Esus4": ([0, 2, 2, 2, 0, 0], [0, 2, 3, 4, 0, 0]),
    "Cadd9": ([X, 3, 2, 0, 3, 0], [0, 2, 1, 0, 3, 0]),
    "E5": ([0, 2, 2, X, X, X], [0, 1, 2, 0, 0, 0]),
    "A5": ([X, 0, 2, 2, X, X], [0, 0, 1, 2, 0, 0]),
    "D5": ([X, X, 0, 2, 3, X], [0, 0, 0, 1, 2, 0]),
    "D/F#": ([2, X, 0, 2, 3, 2], [5, 0, 0, 1, 3, 2]),
    "G/B": ([X, 2, 0, 0, 0, 3], [0, 1, 0, 0, 0, 3]),
    "C/G": ([3, 3, 2, 0, 1, 0], [3, 4, 2, 0, 1, 0]),
    "C/E": ([0, 3, 2, 0, 1, 0], [0, 3, 2, 0, 1, 0]),
    "Am/G": ([3, 0, 2, 2, 1, 0], [4, 0, 2, 3, 1, 0]),
}

# Easier versions of common barre chords, for beginners (fewer strings,
# no full barre). The sheet notes that they are simplified.
EASY_SHAPES: dict[str, tuple[list[int], list[int]]] = {
    "F": ([X, X, 3, 2, 1, 1], [0, 0, 3, 2, 1, 1]),
    "Fmaj7": ([X, X, 3, 2, 1, 0], [0, 0, 3, 2, 1, 0]),
    "Bm": ([X, X, 4, 4, 3, 2], [0, 0, 3, 4, 2, 1]),
    "Bm7": ([X, 2, 0, 2, 0, 2], [0, 1, 0, 2, 0, 3]),
    "F#m": ([X, X, 4, 2, 2, 2], [0, 0, 3, 1, 1, 1]),
    "B": ([X, X, 4, 4, 4, 2], [0, 0, 2, 3, 4, 1]),
    "Bb": ([X, X, 3, 3, 3, 1], [0, 0, 2, 3, 4, 1]),
    "C#m": ([X, X, 2, 1, 2, 0], [0, 0, 2, 1, 3, 0]),
    "Gm": ([X, X, 0, 3, 3, 3], [0, 0, 0, 2, 3, 4]),
    "Cm": ([X, X, 5, 5, 4, 3], [0, 0, 3, 4, 2, 1]),
    "G#m": ([X, X, 6, 4, 4, 4], [0, 0, 3, 1, 1, 1]),
}

# Movable shapes: (offsets relative to the root fret, fingers, barre strings or None)
E_SHAPES = {
    "": ([0, 2, 2, 1, 0, 0], [1, 3, 4, 2, 1, 1], (1, 6)),
    "m": ([0, 2, 2, 0, 0, 0], [1, 3, 4, 1, 1, 1], (1, 6)),
    "7": ([0, 2, 0, 1, 0, 0], [1, 3, 1, 2, 1, 1], (1, 6)),
    "m7": ([0, 2, 0, 0, 0, 0], [1, 3, 1, 1, 1, 1], (1, 6)),
    "sus4": ([0, 2, 2, 2, 0, 0], [1, 2, 3, 4, 1, 1], (1, 6)),
    "5": ([0, 2, 2, X, X, X], [1, 3, 4, 0, 0, 0], None),
}
A_SHAPES = {
    "": ([X, 0, 2, 2, 2, 0], [0, 1, 2, 3, 4, 1], (2, 6)),
    "m": ([X, 0, 2, 2, 1, 0], [0, 1, 3, 4, 2, 1], (2, 6)),
    "7": ([X, 0, 2, 0, 2, 0], [0, 1, 3, 1, 4, 1], (2, 6)),
    "m7": ([X, 0, 2, 0, 1, 0], [0, 1, 3, 1, 2, 1], (2, 6)),
    "maj7": ([X, 0, 2, 1, 2, 0], [0, 1, 3, 2, 4, 1], (2, 6)),
    "sus4": ([X, 0, 2, 2, 3, 0], [0, 1, 2, 3, 4, 1], (2, 6)),
    "sus2": ([X, 0, 2, 2, 0, 0], [0, 1, 3, 4, 1, 1], (2, 6)),
    "5": ([X, 0, 2, 2, X, X], [0, 1, 3, 4, 0, 0], None),
    "dim": ([X, 0, 1, 2, 1, X], [0, 1, 2, 4, 3, 0], None),
}


def _movable(offsets, fingers, barre, fret):
    frets = [X if o == X else o + fret for o in offsets]
    shape = {"frets": frets, "fingers": list(fingers)}
    if barre and fret > 0:
        shape["barre"] = [fret, barre[0], barre[1]]
    return shape


def shape_for(token: str, level: str = "intermediate") -> dict | None:
    """A playable shape for a chord symbol, preferring open chords, then the
    lowest barre. For beginners, easier partial shapes replace common barre
    chords (marked with "easy": True). Returns None when the chord is not in
    the library."""
    ch = parse(token)
    if not ch:
        return None
    if level == "beginner":
        for name in (str(ch), FLATS[ch.pc] + ch.suffix, SHARPS[ch.pc] + ch.suffix):
            if name in EASY_SHAPES:
                frets, fingers = EASY_SHAPES[name]
                return {"name": token, "frets": list(frets), "fingers": list(fingers), "easy": True}
    for name in (str(ch), FLATS[ch.pc] + ch.suffix + ("/" + ch.bass if ch.bass else ""),
                 SHARPS[ch.pc] + ch.suffix + ("/" + ch.bass if ch.bass else "")):
        if name in OPEN_SHAPES:
            frets, fingers = OPEN_SHAPES[name]
            return {"name": token, "frets": list(frets), "fingers": list(fingers)}
    if ch.bass:
        return None
    q = quality(ch)
    if q is None:
        return None
    options = []
    if q in E_SHAPES:
        f = (ch.pc - _PC["E"]) % 12
        options.append(_movable(*E_SHAPES[q], f))
    if q in A_SHAPES:
        f = (ch.pc - _PC["A"]) % 12
        options.append(_movable(*A_SHAPES[q], f))
    if not options:
        return None
    best = min(options, key=lambda s: max(f for f in s["frets"]))
    best["name"] = token
    return best


def difficulty(shape: dict | None) -> int:
    """0 open chord, 1 movable without barre, 2 barre, 3 unknown."""
    if shape is None:
        return 3
    if shape.get("barre"):
        return 2
    return 0 if min([f for f in shape["frets"] if f >= 0] or [0]) == 0 else 1


def suggest_capo(chord_names: list[str], max_capo: int = 7, level: str = "intermediate") -> tuple[int, list[str], int]:
    """Best capo position for a set of chords (American notation).
    Returns (capo, shapes to play, difficulty score). Ties keep the lower capo."""
    best = None
    for capo in range(0, max_capo + 1):
        shapes = [transpose_chord(c, -capo, flats=False) for c in chord_names]
        # prefer the friendliest enharmonic spelling for lookups
        score = sum(difficulty(shape_for(s, level)) for s in shapes)
        if best is None or score < best[2]:
            best = (capo, shapes, score)
    return best


# ----------------------------------------------------------------- ChordPro
def from_chordpro(text: str) -> tuple[str, str]:
    """'A[G]mazing grace' -> (' G', 'Amazing grace'): a chord line whose
    chords start at the column of the syllable they fall on, and the lyric."""
    lyric, placed = "", []
    i = 0
    while i < len(text):
        if text[i] == "[":
            j = text.find("]", i)
            if j < 0:
                raise ValueError(f"unclosed '[' in: {text}")
            placed.append((len(lyric), text[i + 1:j].strip()))
            i = j + 1
        else:
            lyric += text[i]
            i += 1
    line = ""
    for col, ch in placed:
        if line:
            col = max(col, len(line) + 1)
        line = line.ljust(col) + ch
    return line, lyric
