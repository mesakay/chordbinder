"""Plain data structures shared by every module.

Chords are always stored in American notation (C, F#m7, Bb/D). They are only
converted to Do / H notation when they are displayed or printed.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

LEVELS = ("beginner", "intermediate", "advanced")


@dataclass
class LyricLine:
    """One line of lyrics. ``chords`` holds (column, chord) pairs, where the
    column is the index of the character of ``lyric`` the chord falls on."""

    lyric: str = ""
    chords: list[tuple[int, str]] = field(default_factory=list)

    @property
    def chord_names(self) -> list[str]:
        return [c for _, c in self.chords]


@dataclass
class Section:
    kind: str = "verse"            # intro, verse, prechorus, chorus, bridge, solo, interlude, outro, other
    label: str = ""                # label as written by the source ("Estrofa 1", "Chorus")
    lines: list[LyricLine] = field(default_factory=list)
    repeat: int = 1

    def chord_sequence(self) -> list[str]:
        return [c for ln in self.lines for c in ln.chord_names]

    def lyric_text(self) -> str:
        return "\n".join(ln.lyric for ln in self.lines if ln.lyric.strip())


@dataclass
class Tab:
    """ASCII tablature of a riff (six lines, high e first)."""

    name: str
    lines: list[str]
    note: str = ""


@dataclass
class Sheet:
    """What one source says about a song."""

    title: str
    artist: str
    source: str
    url: str = ""
    key: str | None = None
    capo: int = 0
    tempo: int | None = None
    time_signature: str | None = None
    sections: list[Section] = field(default_factory=list)
    tabs: list[Tab] = field(default_factory=list)
    has_chords: bool = True

    def chord_sequence(self) -> list[str]:
        return [c for s in self.sections for c in s.chord_sequence()]

    def lyric_text(self) -> str:
        return "\n".join(s.lyric_text() for s in self.sections)


@dataclass
class Candidate:
    """A recording that matches the requested title (used to disambiguate)."""

    title: str
    artist: str
    album: str = ""
    year: str = ""
    version: str = ""              # "studio", "live", "acoustic", "remix", "cover"...
    source: str = ""
    ref: str = ""                  # provider id (e.g. MusicBrainz MBID)
    score: float = 0.0
    tags: list[str] = field(default_factory=list)
    length: int = 0                # seconds
    releases: int = 0
    artist_id: str = ""            # MusicBrainz artist id of the first credited artist

    def label(self) -> str:
        bits = [f"{self.title} — {self.artist}"]
        extra = ", ".join(x for x in (self.album, self.year, self.version) if x)
        if extra:
            bits.append(f"({extra})")
        if self.source:
            bits.append(f"[{self.source}]")
        return " ".join(bits)


@dataclass
class Song:
    """The final, cross-checked song ready to print."""

    title: str
    artist: str
    key: str | None = None
    capo: int = 0
    tempo: int | None = None
    time_signature: str | None = None
    album: str = ""
    year: str = ""
    level: str = "intermediate"
    notation: str = "C"            # "C", "Do" or "H"
    lang: str = "es"
    sections: list[Section] = field(default_factory=list)
    tabs: list[Tab] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)

    def chords_used(self) -> list[str]:
        seen: dict[str, None] = {}
        for s in self.sections:
            for c in s.chord_sequence():
                seen.setdefault(c, None)
        return list(seen)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> Song:
        d = dict(d)
        d["sections"] = [
            Section(kind=s.get("kind", "verse"), label=s.get("label", ""), repeat=s.get("repeat", 1),
                    lines=[LyricLine(ln.get("lyric", ""), [tuple(c) for c in ln.get("chords", [])])
                           for ln in s.get("lines", [])])
            for s in d.get("sections", [])
        ]
        d["tabs"] = [Tab(**t) for t in d.get("tabs", [])]
        return cls(**d)
