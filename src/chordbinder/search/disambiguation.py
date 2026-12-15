"""Group matching recordings and decide whether the user must choose.

Homonymous songs (same title, different artists) and different versions by
the same artist (studio / live / acoustic) are separate choices. Re-releases
of the same recording are merged, keeping the earliest year.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from rapidfuzz import fuzz

from ..models import Candidate
from ..sources.base import slugify

VERSION_LABELS = {
    "es": {"studio": "original", "live": "en vivo", "acoustic": "acústica", "remix": "remix",
           "demo": "demo", "instrumental": "instrumental", "cover": "versión"},
    "en": {"studio": "original", "live": "live", "acoustic": "acoustic", "remix": "remix",
           "demo": "demo", "instrumental": "instrumental", "cover": "cover"},
}


@dataclass
class Choice:
    number: int
    candidate: Candidate
    also: list[Candidate] = field(default_factory=list)   # merged duplicates

    def to_dict(self) -> dict:
        c = self.candidate
        return {"number": self.number, "title": c.title, "artist": c.artist, "album": c.album,
                "year": c.year, "version": c.version, "source": c.source, "ref": c.ref}


def _same_title(a: str, b: str) -> bool:
    return fuzz.token_set_ratio(slugify(a, " "), slugify(b, " ")) >= 90


def _base_title(t: str) -> str:
    """'Wonderwall (Remastered 2014)' -> 'wonderwall'."""
    t = t.split(" (")[0].split(" - ")[0]
    return slugify(t, " ")


def disambiguate(cands: list[Candidate], title: str, artist: str = "", max_choices: int = 8) -> list[Choice]:
    """Merge duplicates and return the distinct choices, best first."""
    wanted = _base_title(title)
    pool = [c for c in cands if fuzz.ratio(_base_title(c.title), wanted) >= 85 or _same_title(c.title, title)]
    if artist:
        narrowed = [c for c in pool if fuzz.token_set_ratio(slugify(c.artist, " "), slugify(artist, " ")) >= 85]
        pool = narrowed or pool
    groups: dict[tuple[str, str], list[Candidate]] = {}
    for c in pool:
        key = (slugify(c.artist, " "), c.version or "studio")
        groups.setdefault(key, []).append(c)
    choices = []
    for members in groups.values():
        members.sort(key=lambda c: (c.year or "9999", -c.score))
        best = members[0]
        best.score = max(m.score for m in members) + min(len(members), 20)   # popularity ~ releases
        choices.append((best, members[1:]))
    # originals first, then by score (more releases = better known), then year
    choices.sort(key=lambda x: (x[0].version != "studio", -x[0].score, x[0].year or "9999"))
    return [Choice(i + 1, c, also) for i, (c, also) in enumerate(choices[:max_choices])]


def needs_choice(choices: list[Choice], artist: str = "") -> bool:
    if len(choices) <= 1:
        return False
    if artist:
        # the user named the artist: only ask if that artist has several versions
        return len({c.candidate.version for c in choices}) > 1
    return True


def format_choices(choices: list[Choice], lang: str = "es") -> str:
    labels = VERSION_LABELS.get(lang, VERSION_LABELS["en"])
    lines = []
    for ch in choices:
        c = ch.candidate
        extra = ", ".join(x for x in (c.album, c.year, labels.get(c.version, c.version)) if x)
        lines.append(f"{ch.number}. {c.title} — {c.artist}" + (f" ({extra})" if extra else "")
                     + (f" [{c.source}]" if c.source else ""))
    return "\n".join(lines)
