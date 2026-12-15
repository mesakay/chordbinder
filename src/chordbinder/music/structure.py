"""Rebuild the stanzas of a chord sheet and give repeated lines their chords.

Some chord sites put a blank line after *every* line of lyrics, so the parser
sees one-line "stanzas" (Estrofa 1, Estrofa 2 … Estrofa 48). Others write the
chords of a chorus only the first time. This module:

* joins those one-line stanzas back into real ones, using the stanza breaks of
  the lyrics source (LRCLIB) when there is one, or groups of four lines;
* marks a stanza that comes back as the chorus;
* gives a line without chords the chords of the same line sung earlier.
"""
from __future__ import annotations

import re

from rapidfuzz import fuzz

from ..models import LyricLine, Section, Sheet

_NOISE = re.compile(r"\((?:[^)]*)\)|\[\?\]|[^\w\s]", re.UNICODE)


def _norm(text: str) -> str:
    """Comparable form of a lyric line: lower case, no punctuation, no "(yeah, yeah)" ad-libs."""
    return " ".join(_NOISE.sub(" ", text.lower()).split())


def _lyric_count(sec: Section) -> int:
    return sum(1 for ln in sec.lines if ln.lyric.strip())


def _same(a: str, b: str, cutoff: float = 90) -> bool:
    return bool(a) and bool(b) and fuzz.ratio(a, b) >= cutoff


def _is_loose(sec: Section) -> bool:
    return sec.kind == "verse" and not sec.label and _lyric_count(sec) <= 1


def _stanza_starts(lyric_sheets: list[Sheet]) -> list[str]:
    best = max(lyric_sheets, key=lambda s: sum(_lyric_count(x) for x in s.sections), default=None)
    if best is None:
        return []
    starts = []
    for sec in best.sections:
        first = next((ln.lyric for ln in sec.lines if ln.lyric.strip()), "")
        if first and _norm(first):
            starts.append(_norm(first))
    # one-line stanzas in the lyrics too: no structure to borrow
    if len(starts) > 0.7 * sum(_lyric_count(s) for s in best.sections):
        return []
    return starts


def _split(lines: list[LyricLine], starts: list[str]) -> list[list[LyricLine]]:
    out: list[list[LyricLine]] = []
    cur: list[LyricLine] = []
    for ln in lines:
        n = _norm(ln.lyric)
        lyric_so_far = sum(1 for x in cur if x.lyric.strip())
        if lyric_so_far and n and any(_same(n, s) for s in starts):
            out.append(cur)
            cur = []
        cur.append(ln)
    if cur:
        out.append(cur)
    # stanzas that are still very long (no lyrics source, or it did not match): groups of four
    final: list[list[LyricLine]] = []
    for chunk in out:
        if sum(1 for x in chunk if x.lyric.strip()) <= 8:
            final.append(chunk)
            continue
        part: list[LyricLine] = []
        for ln in chunk:
            part.append(ln)
            if sum(1 for x in part if x.lyric.strip()) == 4:
                final.append(part)
                part = []
        if part:
            final.append(part)
    return final


def regroup_stanzas(sections: list[Section], lyric_sheets: list[Sheet] = ()) -> bool:
    """Join runs of one-line stanzas into real stanzas. Returns True if it did."""
    lyric_secs = [s for s in sections if _lyric_count(s)]
    if len(lyric_secs) < 8 or sum(1 for s in lyric_secs if _is_loose(s)) < 0.7 * len(lyric_secs):
        return False
    starts = _stanza_starts(list(lyric_sheets))
    new: list[Section] = []
    run: list[LyricLine] = []

    def flush():
        nonlocal run
        if run:
            new.extend(Section("verse", "", chunk) for chunk in _split(run, starts))
        run = []

    for sec in sections:
        if _is_loose(sec):
            run.extend(sec.lines)
        else:
            flush()
            new.append(sec)
    flush()
    sections[:] = new
    return True


def mark_choruses(sections: list[Section]) -> int:
    """An unlabeled stanza whose words come back later is the chorus."""
    texts = [_norm(s.lyric_text()) if s.kind == "verse" and not s.label else "" for s in sections]
    marked = 0
    for i, t in enumerate(texts):
        if not t or len(t.split()) < 4:
            continue
        if any(_same(t, o, 88) for j, o in enumerate(texts) if j != i):
            sections[i].kind = "chorus"
            marked += 1
    return marked


def fill_repeated_lines(sections: list[Section]) -> int:
    """A line sung again without chords gets the chords it had the first time."""
    known: list[tuple[str, LyricLine]] = []
    filled = 0
    for sec in sections:
        for ln in sec.lines:
            n = _norm(ln.lyric)
            if not n:
                continue
            if ln.chords:
                known.append((n, ln))
                continue
            donor = next((d for k, d in known if _same(n, k, 92)), None)
            if donor is not None:
                width = max(len(ln.lyric) - 1, 0)
                ln.chords = [(min(col, width), ch) for col, ch in donor.chords]
                filled += 1
    return filled
