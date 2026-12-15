"""Chord symbols: parsing, normalisation and transposition (American notation)."""
from __future__ import annotations

import re
from dataclasses import dataclass

SHARPS = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
FLATS = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
PITCH: dict[str, int] = {n: i for i, n in enumerate(SHARPS)}
PITCH.update({n: i for i, n in enumerate(FLATS)})
PITCH.update({"Cb": 11, "Fb": 4, "E#": 5, "B#": 0})

_SUFFIX = r"(?:maj|min|dim|aug|sus|add|m|M|º|°|ø|Δ|\+|-|\d|\(|\)|b|#)*"
_CHORD_RE = re.compile(rf"^([A-G])([#b]?)({_SUFFIX})(?:/([A-G])([#b]?))?$")

# Canonical spelling of chord qualities.
QUALITY_ALIASES = {
    "": "", "M": "", "maj": "",
    "m": "m", "min": "m", "-": "m",
    "7": "7", "m7": "m7", "min7": "m7", "-7": "m7",
    "maj7": "maj7", "M7": "maj7", "7M": "maj7", "Δ": "maj7", "Δ7": "maj7",
    "6": "6", "m6": "m6", "9": "9", "m9": "m9", "maj9": "maj9", "11": "11", "13": "13",
    "sus": "sus4", "sus4": "sus4", "4": "sus4", "sus2": "sus2", "2": "sus2",
    "7sus4": "7sus4", "add9": "add9", "add2": "add9", "madd9": "madd9",
    "5": "5", "dim": "dim", "º": "dim", "°": "dim", "dim7": "dim7", "º7": "dim7",
    "aug": "aug", "+": "aug", "m7b5": "m7b5", "ø": "m7b5", "7b9": "7b9", "7#9": "7#9",
    # Brazilian / Latin American spelling with parentheses (cifras): A7(4), Em7(b5), C(9)
    "7(4)": "7sus4", "(4)": "sus4", "m7(b5)": "m7b5", "m(7b5)": "m7b5", "7(9)": "9", "(9)": "add9",
    "(add9)": "add9", "m(9)": "madd9", "m(add9)": "madd9", "7(b9)": "7b9", "7(#9)": "7#9", "m7(9)": "m9",
    "7M(9)": "maj9", "maj7(9)": "maj9", "7(13)": "13", "m7(11)": "m7", "6(9)": "6", "7(11)": "7sus4",
}


@dataclass(frozen=True)
class Chord:
    root: str
    quality: str
    bass: str | None = None

    @property
    def pc(self) -> int:
        return PITCH[self.root]

    @property
    def is_minor(self) -> bool:
        return self.quality.startswith("m") and not self.quality.startswith("maj")

    def __str__(self) -> str:
        return f"{self.root}{self.quality}" + (f"/{self.bass}" if self.bass else "")


def parse(token: str) -> Chord | None:
    """Parse a chord symbol; return None when ``token`` is not a chord."""
    token = token.strip().strip("[]")
    if token.startswith("(") and token.endswith(")"):
        token = token[1:-1]                     # "(G)": optional chord
    elif token.endswith(")") and "(" not in token:
        token = token[:-1]
    elif token.startswith("(") and ")" not in token:
        token = token[1:]
    m = _CHORD_RE.match(token)
    if not m:
        return None
    root = m.group(1) + m.group(2)
    suffix = m.group(3)
    quality = QUALITY_ALIASES.get(suffix) or QUALITY_ALIASES.get(suffix.replace("(", "").replace(")", ""), suffix)
    if suffix.count("(") != suffix.count(")"):
        return None
    bass = (m.group(4) + m.group(5)) if m.group(4) else None
    return Chord(root, quality, bass)


def is_chord(token: str) -> bool:
    return parse(token) is not None


def normalize(token: str) -> str:
    ch = parse(token)
    return str(ch) if ch else token


def pc_name(pc: int, flats: bool) -> str:
    return (FLATS if flats else SHARPS)[pc % 12]


FLAT_KEYS = {"F", "Bb", "Eb", "Ab", "Db", "Gb", "Dm", "Gm", "Cm", "Fm", "Bbm", "Ebm"}


def key_prefers_flats(key: str | None) -> bool:
    ch = parse(key or "")
    if not ch:
        return False
    if "b" in ch.root:
        return True
    name = pc_name(ch.pc, True) + ("m" if ch.is_minor else "")
    return name in FLAT_KEYS


def transpose(token: str, semitones: int, flats: bool = False) -> str:
    ch = parse(token)
    if not ch:
        return token
    root = pc_name(ch.pc + semitones, flats)
    bass = pc_name(PITCH[ch.bass] + semitones, flats) if ch.bass else None
    return str(Chord(root, ch.quality, bass))


def transpose_key(key: str, semitones: int) -> str:
    ch = parse(key)
    if not ch:
        return key
    minor = "m" if ch.is_minor else ""
    flat_name = pc_name(ch.pc + semitones, True)
    flats = (flat_name + minor) in FLAT_KEYS
    return pc_name(ch.pc + semitones, flats) + minor


def interval(src_key: str, dst_key: str) -> int:
    a, b = parse(src_key), parse(dst_key)
    if not a or not b:
        raise ValueError(f"not a key: {src_key!r} -> {dst_key!r}")
    return (b.pc - a.pc) % 12


# --------------------------------------------------------------- key finding
_MAJOR_DEGREES = {0: "", 2: "m", 4: "m", 5: "", 7: "", 9: "m", 11: "dim"}


def detect_key(chords: list[str]) -> str | None:
    """Guess the key of a progression by scoring every major/minor key on how
    many chords are diatonic, with a bonus for the first and last chord."""
    parsed = [c for c in (parse(x) for x in chords) if c]
    if not parsed:
        return None
    best: tuple[float, str] | None = None
    for tonic in range(12):
        for minor in (False, True):
            rel = (tonic + 3) % 12 if minor else tonic  # relative major
            score = 0.0
            for i, ch in enumerate(parsed):
                deg = (ch.pc - rel) % 12
                want = _MAJOR_DEGREES.get(deg)
                tri = "m" if ch.is_minor else ("dim" if ch.quality.startswith("dim") else "")
                if want is not None and want == tri:
                    score += 1
                elif minor and deg == 4 and tri == "":   # harmonic minor V (E in Am)
                    score += 0.6
                if ch.pc == tonic and (tri == "m") == minor:
                    score += 1.5 if i in (0, len(parsed) - 1) else 0.3
            name = pc_name(tonic, False) + ("m" if minor else "")
            flats = (pc_name(tonic, True) + ("m" if minor else "")) in FLAT_KEYS
            name = pc_name(tonic, flats) + ("m" if minor else "")
            if best is None or score > best[0]:
                best = (score, name)
    return best[1] if best else None
