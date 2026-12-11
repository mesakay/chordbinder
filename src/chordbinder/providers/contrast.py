"""Cross-checking what several sources say.

Rules (also in docs/proveedores.md):
- a value is "verified" when at least two *different* providers agree;
- when they disagree the biggest group wins (ties: provider priority) and the
  disagreement is reported so it can go in a footnote;
- a value from a single provider is "unverified".
Nothing is ever filled in from memory: a section only one source has stays
"single_source".
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from .. import chords as C
from .base import ChordChart, Evidence
from .match import norm

VERIFIED, DISCREPANCY, UNVERIFIED = "verified", "discrepancy", "unverified"


# ------------------------------------------------------------------ metadata
def _key_id(value) -> tuple | None:
    k = str(value).strip().replace("♯", "#").replace("♭", "b")
    m = re.match(r"^([A-G][#b]?)\s*(m(?!aj)|min|minor|-)?", k)
    if not m or m.group(1) not in C._PC:
        return None
    return C._PC[m.group(1)], bool(m.group(2))


def same(field_name: str, a, b) -> bool:
    if field_name == "key":
        ka, kb = _key_id(a), _key_id(b)
        return ka is not None and ka == kb
    if field_name == "tempo":
        try:
            x, y = float(a), float(b)
        except (TypeError, ValueError):
            return False
        return any(abs(x * f - y) <= 3 for f in (1, 2, 0.5))   # half/double time
    if field_name == "duration":
        try:
            return abs(float(a) - float(b)) <= 3
        except (TypeError, ValueError):
            return False
    if field_name in ("capo",):
        return int(a or 0) == int(b or 0)
    return norm(str(a)) == norm(str(b))


@dataclass
class FieldResult:
    field: str
    value: object
    status: str
    agree: list[str] = field(default_factory=list)          # providers that agree
    disagree: list[dict] = field(default_factory=list)      # {"provider", "value", "url"}
    urls: list[str] = field(default_factory=list)


def consensus(evidence: list[Evidence], order: list[str] | None = None) -> dict[str, FieldResult]:
    order = order or []
    rank = {p: i for i, p in enumerate(order)}
    by_field: dict[str, list[Evidence]] = {}
    for e in evidence:
        by_field.setdefault(e.field, []).append(e)
    out = {}
    for f, items in by_field.items():
        groups: list[list[Evidence]] = []
        for e in items:
            for g in groups:
                if same(f, g[0].value, e.value):
                    g.append(e)
                    break
            else:
                groups.append([e])

        def weight(g):
            provs = {e.provider for e in g}
            return (len(provs), -min(rank.get(e.provider, 99) for e in g))
        groups.sort(key=weight, reverse=True)
        best = groups[0]
        provs = sorted({e.provider for e in best}, key=lambda p: rank.get(p, 99))
        others = [{"provider": e.provider, "value": e.value, "url": e.url} for g in groups[1:] for e in g]
        if len(provs) >= 2:
            status = DISCREPANCY if others else VERIFIED
        else:
            status = DISCREPANCY if others else UNVERIFIED
        value = best[0].value
        if f == "tempo":   # prefer the value most sources give exactly
            vals = [e.value for e in best]
            value = max(set(vals), key=vals.count)
        out[f] = FieldResult(f, value, status, provs, others, sorted({e.url for e in best if e.url}))
    return out


# -------------------------------------------------------------------- chords
_SECTION_ALIASES = {
    "verse": "verse", "estrofa": "verse", "verso": "verse", "strophe": "verse", "strofa": "verse",
    "chorus": "chorus", "estribillo": "chorus", "coro": "chorus", "refrain": "chorus", "refrao": "chorus",
    "ritornello": "chorus",
    "pre chorus": "prechorus", "prechorus": "prechorus", "pre estribillo": "prechorus", "pre coro": "prechorus",
    "bridge": "bridge", "puente": "bridge", "ponte": "bridge", "pont": "bridge",
    "intro": "intro", "introduccion": "intro", "introducao": "intro",
    "solo": "solo", "interlude": "interlude", "interludio": "interlude",
    "outro": "outro", "final": "outro", "coda": "outro", "fin": "outro",
}


def section_id(name: str) -> str:
    n = norm(name)
    m = re.match(r"^(.*?)\s*(\d+)$", n)
    base, num = (m.group(1), m.group(2)) if m else (n, "")
    base = _SECTION_ALIASES.get(base, base)
    if base in ("verse", "chorus") and not num:
        num = "1"
    return f"{base} {num}".strip()


_QUALITY = [("maj", ""), ("min", "m"), ("°", "dim"), ("º", "dim"), ("+", "aug"), ("Δ", "maj7")]


def full_name(token: str) -> str | None:
    ch = C.parse(token)
    if not ch:
        return None
    suf = ch.suffix
    if suf.startswith("maj") or suf.startswith("M"):
        suf = "maj" + suf[3:] if suf.startswith("maj") else "maj" + suf[1:]
        if suf == "maj":
            suf = ""
    elif suf.startswith("min"):
        suf = "m" + suf[3:]
    suf = suf.replace("°", "dim").replace("º", "dim").replace("+", "aug").replace("Δ", "maj7")
    bass = f"/{C.SHARPS[C._PC[ch.bass]]}" if ch.bass else ""
    return C.SHARPS[ch.pc] + suf + bass


def reduced_name(token: str) -> str | None:
    """Triad only: Em7 -> Em, Dsus4 -> D, A7sus4 -> A, G/B -> G."""
    ch = C.parse(token)
    if not ch:
        return None
    s = ch.suffix
    if s.startswith("dim") or s[:1] in ("°", "º"):
        q = "dim"
    elif s.startswith("aug") or s.startswith("+"):
        q = "aug"
    elif (s.startswith("m") and not s.startswith("maj")) or s.startswith("min") or s.startswith("-"):
        q = "m"
    else:
        q = ""
    return C.SHARPS[ch.pc] + q


def collapse(seq: list[str]) -> list[str]:
    """['G','D','G','D'] -> ['G','D'] (sources differ in how often they write repeats)."""
    n = len(seq)
    for p in range(1, n // 2 + 1):
        if n % p == 0 and seq[:p] * (n // p) == seq:
            return seq[:p]
    return seq


def sounding(chart: ChordChart, target_key: str | None) -> dict[str, list[str]]:
    """Chords as heard: apply capo, then move to the reference key if needed."""
    shift = chart.capo or 0
    if target_key and chart.key:
        try:
            shift += C.semitones_between(chart.key, target_key)
        except (KeyError, ValueError):
            pass
    out = {}
    for name, seq in chart.sections.items():
        toks = [C.transpose_chord(t, shift % 12, False) if shift % 12 else t for t in seq if C.is_chord(t)]
        out[section_id(name)] = toks
    return out


@dataclass
class SectionResult:
    section: str
    status: str                  # "match", "match_reduced", "differs", "single_source"
    chords: list[str]            # reference reading (sounding chords)
    sources: list[str]
    differences: list[dict] = field(default_factory=list)


def compare_charts(charts: list[ChordChart], key: str | None = None) -> dict:
    """Compare chord charts section by section. The first chart is the reference."""
    if not charts:
        return {"status": UNVERIFIED, "sources": [], "sections": []}
    ref_key = key or next((c.key for c in charts if c.key), None)
    readings = [(c.provider, sounding(c, ref_key)) for c in charts]
    names: list[str] = []
    for _, secs in readings:
        names += [n for n in secs if n not in names]
    results = []
    for name in names:
        have = [(p, secs[name]) for p, secs in readings if secs.get(name)]
        ref_p, ref = have[0]
        if len(have) < 2:
            results.append(SectionResult(name, "single_source", ref, [ref_p]))
            continue
        status, diffs = "match", []
        a_full = collapse([full_name(t) for t in ref])
        a_red = collapse([reduced_name(t) for t in ref])
        for p, seq in have[1:]:
            b_full = collapse([full_name(t) for t in seq])
            if b_full == a_full:
                continue
            b_red = collapse([reduced_name(t) for t in seq])
            if b_red == a_red:
                status = "match_reduced" if status == "match" else status
                diffs.append({"provider": p, "kind": "extensions", "reference": a_full, "other": b_full})
                continue
            status = "differs"
            sm = SequenceMatcher(None, a_red, b_red)
            for op, i1, i2, j1, j2 in sm.get_opcodes():
                if op != "equal":
                    diffs.append({"provider": p, "kind": op, "position": i1 + 1,
                                  "reference": a_red[i1:i2], "other": b_red[j1:j2]})
        results.append(SectionResult(name, status, ref, [p for p, _ in have], diffs))
    shared = [r for r in results if r.status != "single_source"]
    if len({c.provider for c in charts}) < 2 or not shared:
        overall = UNVERIFIED
    elif any(r.status == "differs" for r in shared):
        overall = DISCREPANCY
    else:
        overall = VERIFIED
    return {"status": overall, "key": ref_key, "sources": [{"provider": c.provider, "url": c.url} for c in charts],
            "sections": [r.__dict__ for r in results]}
