"""Guitar chord shapes (frets low E -> high e, -1 = muted string).

Open shapes come first; anything else is built from movable E- or A-shape
barre chords so every chord a source can produce gets a diagram.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .chords import FLATS, PITCH, SHARPS, parse

X = -1


@dataclass
class Shape:
    name: str
    frets: list[int]
    fingers: list[int] = field(default_factory=lambda: [0] * 6)
    barre: tuple[int, int, int] | None = None   # (fret, from string idx, to string idx), 0 = low E
    simplified: bool = False

    @property
    def base_fret(self) -> int:
        played = [f for f in self.frets if f > 0]
        if not played or max(played) <= 4:
            return 1
        return min(played)

    @property
    def difficulty(self) -> int:
        """0 open, 1 movable without barre, 2 barre."""
        if self.barre:
            return 2
        if self.simplified:
            return 1
        return 0 if 0 in self.frets or max(self.frets) <= 3 else 1


OPEN: dict[str, tuple[list[int], list[int]]] = {
    "C": ([X, 3, 2, 0, 1, 0], [0, 3, 2, 0, 1, 0]),
    "D": ([X, X, 0, 2, 3, 2], [0, 0, 0, 1, 3, 2]),
    "E": ([0, 2, 2, 1, 0, 0], [0, 2, 3, 1, 0, 0]),
    "G": ([3, 2, 0, 0, 0, 3], [2, 1, 0, 0, 0, 3]),
    "A": ([X, 0, 2, 2, 2, 0], [0, 0, 1, 2, 3, 0]),
    "Dm": ([X, X, 0, 2, 3, 1], [0, 0, 0, 2, 3, 1]),
    "Em": ([0, 2, 2, 0, 0, 0], [0, 2, 3, 0, 0, 0]),
    "Am": ([X, 0, 2, 2, 1, 0], [0, 0, 2, 3, 1, 0]),
    "C7": ([X, 3, 2, 3, 1, 0], [0, 3, 2, 4, 1, 0]),
    "D7": ([X, X, 0, 2, 1, 2], [0, 0, 0, 2, 1, 3]),
    "E7": ([0, 2, 0, 1, 0, 0], [0, 2, 0, 1, 0, 0]),
    "G7": ([3, 2, 0, 0, 0, 1], [3, 2, 0, 0, 0, 1]),
    "A7": ([X, 0, 2, 0, 2, 0], [0, 0, 2, 0, 3, 0]),
    "B7": ([X, 2, 1, 2, 0, 2], [0, 2, 1, 3, 0, 4]),
    "Dm7": ([X, X, 0, 2, 1, 1], [0, 0, 0, 2, 1, 1]),
    "Em7": ([0, 2, 0, 0, 0, 0], [0, 2, 0, 0, 0, 0]),
    "Am7": ([X, 0, 2, 0, 1, 0], [0, 0, 2, 0, 1, 0]),
    "Cmaj7": ([X, 3, 2, 0, 0, 0], [0, 3, 2, 0, 0, 0]),
    "Dmaj7": ([X, X, 0, 2, 2, 2], [0, 0, 0, 1, 1, 1]),
    "Fmaj7": ([X, X, 3, 2, 1, 0], [0, 0, 3, 2, 1, 0]),
    "Gmaj7": ([3, 2, 0, 0, 0, 2], [3, 2, 0, 0, 0, 1]),
    "Amaj7": ([X, 0, 2, 1, 2, 0], [0, 0, 2, 1, 3, 0]),
    "Emaj7": ([0, 2, 1, 1, 0, 0], [0, 3, 1, 2, 0, 0]),
    "Dsus2": ([X, X, 0, 2, 3, 0], [0, 0, 0, 1, 3, 0]),
    "Dsus4": ([X, X, 0, 2, 3, 3], [0, 0, 0, 1, 3, 4]),
    "Asus2": ([X, 0, 2, 2, 0, 0], [0, 0, 1, 2, 0, 0]),
    "Asus4": ([X, 0, 2, 2, 3, 0], [0, 0, 1, 2, 3, 0]),
    "Esus4": ([0, 2, 2, 2, 0, 0], [0, 2, 3, 4, 0, 0]),
    "Cadd9": ([X, 3, 2, 0, 3, 0], [0, 2, 1, 0, 3, 0]),
    "Gadd9": ([3, 0, 0, 2, 0, 3], [2, 0, 0, 1, 0, 3]),
    "A6": ([X, 0, 2, 2, 2, 2], [0, 0, 1, 1, 1, 1]),
    "E5": ([0, 2, 2, X, X, X], [0, 1, 2, 0, 0, 0]),
    "A5": ([X, 0, 2, 2, X, X], [0, 0, 1, 2, 0, 0]),
    "D5": ([X, X, 0, 2, 3, X], [0, 0, 0, 1, 2, 0]),
    "G/B": ([X, 2, 0, 0, 0, 3], [0, 1, 0, 0, 0, 3]),
    "D/F#": ([2, X, 0, 2, 3, 2], [1, 0, 0, 2, 4, 3]),
    "C/G": ([3, 3, 2, 0, 1, 0], [3, 4, 2, 0, 1, 0]),
    "C/E": ([0, 3, 2, 0, 1, 0], [0, 3, 2, 0, 1, 0]),
    "Am/G": ([3, 0, 2, 2, 1, 0], [4, 0, 2, 3, 1, 0]),
    "Edim": ([X, X, 2, 3, 2, 3], [0, 0, 1, 3, 2, 4]),
    "Bdim": ([X, 2, 3, 4, 3, X], [0, 1, 2, 4, 3, 0]),
}

# Easier, partial versions of common barre chords (for beginners).
EASY: dict[str, tuple[list[int], list[int]]] = {
    "F": ([X, X, 3, 2, 1, 1], [0, 0, 3, 2, 1, 1]),
    "Bm": ([X, X, 4, 4, 3, 2], [0, 0, 3, 4, 2, 1]),
    "Bm7": ([X, 2, 0, 2, 0, 2], [0, 1, 0, 2, 0, 3]),
    "F#m": ([X, X, 4, 2, 2, 2], [0, 0, 3, 1, 1, 1]),
    "B": ([X, X, 4, 4, 4, 2], [0, 0, 2, 3, 4, 1]),
    "Bb": ([X, X, 3, 3, 3, 1], [0, 0, 2, 3, 4, 1]),
    "C#m": ([X, X, 2, 1, 2, 0], [0, 0, 2, 1, 3, 0]),
    "Gm": ([X, X, 0, 3, 3, 3], [0, 0, 0, 2, 3, 4]),
    "Cm": ([X, X, 5, 5, 4, 3], [0, 0, 3, 4, 2, 1]),
    "Fm": ([X, X, 3, 1, 1, 1], [0, 0, 3, 1, 1, 1]),
}

N = None  # muted string inside a movable form

# Movable forms: fret offsets from the root fret (None = muted).
E_FORM: dict[str, list] = {   # root on the 6th string
    "": [0, 2, 2, 1, 0, 0], "m": [0, 2, 2, 0, 0, 0], "7": [0, 2, 0, 1, 0, 0],
    "m7": [0, 2, 0, 0, 0, 0], "maj7": [0, N, 1, 1, 0, N], "sus4": [0, 2, 2, 2, 0, 0],
    "7sus4": [0, 2, 0, 2, 0, 0], "5": [0, 2, 2, N, N, N], "6": [0, N, -1, 1, 0, N],
    "dim7": [0, N, -1, 0, -1, N],
}
A_FORM: dict[str, list] = {   # root on the 5th string
    "": [N, 0, 2, 2, 2, 0], "m": [N, 0, 2, 2, 1, 0], "7": [N, 0, 2, 0, 2, 0],
    "m7": [N, 0, 2, 0, 1, 0], "maj7": [N, 0, 2, 1, 2, 0], "sus2": [N, 0, 2, 2, 0, 0],
    "sus4": [N, 0, 2, 2, 3, 0], "add9": [N, 0, 2, 4, 2, 0], "6": [N, 0, 2, 2, 2, 2],
    "9": [N, 0, -1, 0, 0, N], "m9": [N, 0, -2, 0, 0, N], "maj9": [N, 0, -1, 1, 0, N],
    "m6": [N, 0, -2, -1, -2, N], "5": [N, 0, 2, 2, N, N], "dim": [N, 0, 1, 2, 1, N],
    "m7b5": [N, 0, 1, 0, 1, N], "aug": [N, 0, -1, -2, -2, N], "7#9": [N, 0, -1, 0, 1, N],
    "7b9": [N, 0, -1, 0, -1, N], "13": [N, 0, -1, 0, 2, N], "11": [N, 0, 0, 0, 0, N],
    "dim7": [N, 0, 1, -1, 1, N], "madd9": [N, 0, 2, 4, 1, 0], "7sus4": [N, 0, 2, 0, 3, 0],
}
D_FORM: dict[str, list] = {   # root on the 4th string
    "dim": [N, N, 0, 1, 0, 1], "aug": [N, N, 0, 3, 3, 2], "m7b5": [N, N, 0, 1, 1, 1],
    "dim7": [N, N, 0, 1, 0, 1],
}
FORMS = ((E_FORM, "E"), (A_FORM, "A"), (D_FORM, "D"))


def auto_fingers(frets: list[int]) -> tuple[list[int], tuple[int, int, int] | None]:
    """Assign fingers 1-4 and detect a barre (index finger across 3+ strings)."""
    fingers = [0] * 6
    played = [(i, f) for i, f in enumerate(frets) if f > 0]
    if not played:
        return fingers, None
    low = min(f for _, f in played)
    at_low = [i for i, f in played if f == low]
    barre = None
    has_open = any(f == 0 for f in frets)
    outer = played[0][1] == low and played[-1][1] == low
    if len(at_low) >= 2 and outer and not has_open and played[-1][0] - played[0][0] >= 2:
        barre = (low, at_low[0], at_low[-1])
        for i in range(at_low[0], at_low[-1] + 1):
            if frets[i] == low:
                fingers[i] = 1
        rest = [(i, f) for i, f in played if f != low or not (at_low[0] <= i <= at_low[-1])]
        nxt = 2
    else:
        rest = played
        nxt = 1
    for _, i in sorted((f, i) for i, f in rest):
        fingers[i] = min(nxt, 4)
        nxt += 1
    return fingers, barre


def _movable(name: str, offsets: list, fret: int) -> Shape | None:
    frets = [X if o is None else o + fret for o in offsets]
    if any(f < 0 and f != X for f in frets):
        return None
    if fret > 0 and any(f == 0 for f in frets):
        return None
    fingers, barre = auto_fingers(frets)
    return Shape(name, frets, fingers, barre)


def movable_shapes(token: str) -> list[Shape]:
    ch = parse(token)
    if not ch:
        return []
    out = []
    for form_map, open_root in FORMS:
        if ch.quality in form_map:
            fret = (ch.pc - PITCH[open_root]) % 12
            for f in (fret, fret + 12):
                sh = _movable(token, form_map[ch.quality], f)
                if sh and max(sh.frets) <= 15:
                    out.append(sh)
                    break
    return out


def _names(token: str) -> list[str]:
    ch = parse(token)
    if not ch:
        return [token]
    bass = "/" + ch.bass if ch.bass else ""
    return list(dict.fromkeys([str(ch), SHARPS[ch.pc] + ch.quality + bass, FLATS[ch.pc] + ch.quality + bass]))


def shape_for(token: str, level: str = "intermediate") -> Shape | None:
    """Best playable shape for ``token`` at ``level``.

    beginner: open chords, then the easy partial versions of barre chords.
    intermediate: open chords, then the lowest barre.
    advanced: open chords, then the lowest movable voicing (extended chords
    included)."""
    names = _names(token)
    if level == "beginner":
        for n in names:
            if n in OPEN:
                return Shape(token, *map(list, OPEN[n]))
        for n in names:
            if n in EASY:
                return Shape(token, *map(list, EASY[n]), simplified=True)
    for n in names:
        if n in OPEN:
            return Shape(token, *map(list, OPEN[n]))
    ch = parse(token)
    if ch and ch.bass:
        base = shape_for(str(type(ch)(ch.root, ch.quality)), level)
        return _add_bass(base, token, ch.bass) if base else None
    options = movable_shapes(token)
    if not options:
        return None
    return min(options, key=lambda s: (max(f for f in s.frets if f != X), s.difficulty))


def _add_bass(base: Shape, token: str, bass: str) -> Shape | None:
    """Put the slash bass on the lowest string that can reach it near the shape."""
    frets = list(base.frets)
    fingers = list(base.fingers)
    for string, open_pc in ((0, PITCH["E"]), (1, PITCH["A"])):
        fret = (PITCH[bass] - open_pc) % 12
        played = [f for f in frets if f > 0]
        near = not played or abs(fret - min(played)) <= 3 or fret == 0
        if near:
            frets[string] = fret
            fingers[string] = 0 if fret == 0 else (4 if fret > max(played or [0]) else 1)
            for s in range(string):
                frets[s] = X
                fingers[s] = 0
            return Shape(token, frets, fingers, base.barre if base.barre and base.barre[1] > string else None)
    return Shape(token, base.frets, base.fingers, base.barre)
