"""Cross-check what several sources say about one song.

Steps:
1. work out the *sounding* key of every chord source (its chords + capo);
2. take the key most sources agree on and transpose every source to it, so a
   version in another key or with a capo can still be compared;
3. compare chord progressions with an edit-distance similarity (rapidfuzz)
   and pick the source that agrees best with the rest (the medoid), giving a
   bonus for complete lyrics and for having tabs;
4. report chords that only one source has, lyrics that look incomplete and
   any key adjustment, as short notes for the PDF.
"""
from __future__ import annotations

import copy
from collections import Counter
from dataclasses import dataclass, field

from rapidfuzz import fuzz
from rapidfuzz.distance import Levenshtein

from ..models import LyricLine, Section, Sheet, Song
from .chords import detect_key, interval, key_prefers_flats, parse, transpose, transpose_key


@dataclass
class CrossCheck:
    song: Song
    primary: str
    sounding_key: str | None
    similarity: dict[str, float] = field(default_factory=dict)
    sources: list[dict] = field(default_factory=list)

    def report(self) -> dict:
        return {"primary": self.primary, "key": self.sounding_key, "similarity": self.similarity,
                "sources": self.sources, "notes": self.song.notes}


def written_key(sheet: Sheet) -> str | None:
    """Key the sheet is written in, as a plain major or minor key. A stated
    key is trusted, except its mode when the chords clearly say otherwise
    ("A" stated, but the song lives on Am) or when it is not a key at all
    ("Fsus4" taken from a first chord)."""
    detected = detect_key(sheet.chord_sequence())
    stated = parse(sheet.key or "")
    if not stated:
        return detected
    name = stated.root + ("m" if stated.is_minor else "")
    d = parse(detected or "")
    if d and d.pc == stated.pc and d.is_minor != stated.is_minor:
        return detected
    return name


def sounding_key(sheet: Sheet) -> str | None:
    """Key the recording sounds in: the written key (or detected) moved up by the capo."""
    written = written_key(sheet)
    if not written:
        return None
    return transpose_key(written, sheet.capo) if sheet.capo else written


def transpose_sheet(sheet: Sheet, semitones: int, key: str | None = None) -> Sheet:
    if semitones % 12 == 0:
        return sheet
    flats = key_prefers_flats(key)
    out = copy.deepcopy(sheet)
    for s in out.sections:
        s.lines = [LyricLine(ln.lyric, [(c, transpose(ch, semitones, flats)) for c, ch in ln.chords])
                   for ln in s.lines]
    if out.key:
        out.key = transpose_key(out.key, semitones)
    return out


def _core(chord: str) -> str:
    """Root + triad quality, to compare 'Am7' with 'Am' as the same harmony."""
    ch = parse(chord)
    if not ch:
        return chord
    tri = "m" if ch.is_minor else ("dim" if ch.quality.startswith("dim") else "")
    return ch.root.replace("Db", "C#").replace("Gb", "F#").replace("Ab", "G#").replace(
        "Eb", "D#").replace("Bb", "A#") + tri


def _sounding_seq(sheet: Sheet) -> list[str]:
    return [_core(transpose(c, sheet.capo)) for c in sheet.chord_sequence()]


def similarity(a: Sheet, b: Sheet) -> float:
    sa, sb = _sounding_seq(a), _sounding_seq(b)
    if not sa or not sb:
        return 0.0
    seq = Levenshtein.normalized_similarity(sa, sb)
    set_a, set_b = set(sa), set(sb)
    jac = len(set_a & set_b) / len(set_a | set_b)
    return round(0.6 * seq + 0.4 * jac, 3)


def lyric_lines(sheet: Sheet) -> int:
    return sum(1 for s in sheet.sections for ln in s.lines if ln.lyric.strip())


def crosscheck(sheets: list[Sheet], *, title: str = "", artist: str = "") -> CrossCheck:
    chord_sheets = [s for s in sheets if s.has_chords and s.chord_sequence()]
    lyric_sheets = [s for s in sheets if not s.has_chords and lyric_lines(s)]
    if not chord_sheets:
        raise ValueError("no source with chords")
    notes: list[str] = []

    # 1-2. key consensus
    keys = {s.source: sounding_key(s) for s in chord_sheets}
    votes = Counter(k for k in keys.values() if k)
    ref_key = None
    if votes:
        top = votes.most_common()
        best_n = top[0][1]
        tied = [k for k, n in top if n == best_n]
        # tie: prefer the key of the first source that states it explicitly
        ref_key = next((keys[s.source] for s in chord_sheets if s.key and keys[s.source] in tied), tied[0])
        if len(chord_sheets) > 1:
            if len(votes) > 1:
                desc = ", ".join(f"{k}×{n}" for k, n in top)
                notes.append(f"@key_conflict:{desc}|{ref_key}")
            else:
                notes.append(f"@key_vote:{ref_key}|{best_n}|{len(chord_sheets)}")

    aligned: list[Sheet] = []
    moved: set[str] = set()        # sources transposed to the reference key (their tabs don't match)
    for s in chord_sheets:
        k = keys[s.source]
        if ref_key and k and parse(k) and parse(ref_key) and parse(k).pc != parse(ref_key).pc:
            shift = interval(k, ref_key)
            if shift > 6:
                shift -= 12
            written_ref = transpose_key(ref_key, -s.capo) if s.capo else ref_key
            notes.append(f"@transposed_source:{s.source}|{k}|{ref_key}")
            s = transpose_sheet(s, shift, written_ref)
            moved.add(s.source)
        aligned.append(s)

    # 3. medoid
    sims: dict[str, float] = {}
    for s in aligned:
        others = [similarity(s, o) for o in aligned if o is not s]
        sims[s.source] = round(sum(others) / len(others), 3) if others else 1.0
    max_lines = max([lyric_lines(s) for s in aligned + lyric_sheets] or [0])

    def score(s: Sheet) -> float:
        completeness = lyric_lines(s) / max_lines if max_lines else 0
        in_key = s.source not in moved
        return sims[s.source] + 0.25 * completeness + (0.1 if s.tabs and in_key else 0) + (0.05 if in_key else 0)

    primary = max(aligned, key=score)
    if len(aligned) == 1:
        notes.append(f"@single_source:{primary.source}")

    # 4. discrepancies
    if len(aligned) > 1:
        primary_cores = {_core(transpose(c, primary.capo)): c for c in primary.chord_sequence()}
        for core, written in primary_cores.items():
            supporters = [o.source for o in aligned if o is not primary and core in set(_sounding_seq(o))]
            if not supporters:
                notes.append(f"@chord_only_in:{written}|{primary.source}")
        for s_idx, sec in enumerate(primary.sections):
            label = f"§kind:{sec.kind}" if sec.kind != "other" else (sec.label or sec.kind)
            for o in aligned:
                if o is primary or s_idx >= len(o.sections):
                    continue
                other = next((x for x in o.sections if x.kind == sec.kind and x.label == sec.label), None)
                if not other or not other.chord_sequence() or not sec.chord_sequence():
                    continue
                a = [_core(transpose(c, primary.capo)) for c in sec.chord_sequence()]
                b = [_core(transpose(c, o.capo)) for c in other.chord_sequence()]
                if Levenshtein.normalized_similarity(a, b) < 0.75:
                    notes.append(f"@chord_disputed:{label}|{o.source}: {' '.join(other.chord_sequence()[:8])}")
                    break

    # lyrics
    if lyric_sheets:
        best = max(lyric_sheets, key=lyric_lines)
        ratio = fuzz.token_set_ratio(primary.lyric_text(), best.lyric_text())
        notes.append(f"@lyrics_from:{best.source}|{round(ratio)}")
        if lyric_lines(primary) < 0.8 * lyric_lines(best):
            notes.append(f"@lyrics_incomplete:{primary.source}|{best.source}")

    # tabs: from the primary, else from the best other source
    # tabs: only from sources in the reference key (tabs are never transposed)
    tabs = primary.tabs if primary.source not in moved else []
    if not tabs:
        donors = [s for s in aligned if s.tabs and s.source not in moved]
        if donors:
            donor = max(donors, key=lambda s: (len(s.tabs), sims[s.source]))
            tabs = donor.tabs
            notes.append(f"@tabs_from:{donor.source}")
        elif any(s.tabs for s in aligned):
            other = next(s for s in aligned if s.tabs)
            notes.append(f"@tabs_other_key:{other.source}|{keys[other.source]}")

    meta = [s for s in sheets if s.tempo or s.time_signature]
    song = Song(
        title=title or primary.title, artist=artist or primary.artist,
        key=ref_key, capo=primary.capo,
        tempo=next((s.tempo for s in meta if s.tempo), None),
        time_signature=next((s.time_signature for s in meta if s.time_signature), None),
        sections=[Section(s.kind, s.label, list(s.lines), s.repeat) for s in primary.sections],
        tabs=list(tabs), notes=notes,
        sources=[f"{s.source}: {s.url}" if s.url else s.source for s in sheets],
    )
    info = [{"source": s.source, "url": s.url, "key": keys.get(s.source), "capo": s.capo,
             "chords": len(s.chord_sequence()), "lyric_lines": lyric_lines(s), "tabs": len(s.tabs)}
            for s in chord_sheets] + [{"source": s.source, "url": s.url, "lyric_lines": lyric_lines(s)}
                                      for s in lyric_sheets]
    return CrossCheck(song=song, primary=primary.source, sounding_key=ref_key, similarity=sims, sources=info)
