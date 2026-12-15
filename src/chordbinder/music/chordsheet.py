"""Parse chord sheets written as plain text.

Two formats are understood, which together cover nearly every free chord
site, forum post and text file:

* **chords over lyrics** (the classic ASCII layout): a line made only of chord
  symbols sits above the lyric line, each chord at the column of the syllable
  where it changes;
* **ChordPro**: ``[G]Amazing [C]grace`` and directives such as ``{title: …}``,
  ``{start_of_chorus}`` or ``{c: Chorus}``.

Tab blocks (``e|--0--3--|``) and section headers in several languages
("[Verse 1]", "Estrofa:", "Coro", "Refrain", "Strophe 2"…) are recognised.
"""
from __future__ import annotations

import re

from ..models import LyricLine, Section, Sheet, Tab
from .chords import is_chord, normalize
from .notation import from_notation

SECTION_WORDS = {
    "intro": ["intro", "introducción", "introduccion", "introdução", "einleitung", "introduzione"],
    "verse": ["verse", "verso", "estrofa", "strophe", "couplet", "strofa", "estrofe", "primeira parte",
              "segunda parte", "terceira parte", "parte", "primera parte", "segunda estrofa"],
    "prechorus": ["pre-chorus", "prechorus", "pre chorus", "pre-coro", "precoro", "pré-refrão",
                  "pre-estribillo", "prérefrain", "pre-refrain"],
    "chorus": ["chorus", "coro", "estribillo", "refrão", "refrao", "refrain", "ritornello", "ritornelo"],
    "bridge": ["bridge", "puente", "ponte", "pont", "brücke", "bridge"],
    "solo": ["solo", "guitar solo", "solo de guitarra"],
    "interlude": ["interlude", "interludio", "instrumental", "riff", "interlúdio", "zwischenspiel"],
    "outro": ["outro", "final", "coda", "ending", "fin", "finale", "schluss"],
}
_WORD_TO_KIND = {w: k for k, ws in SECTION_WORDS.items() for w in ws}
_HEADER_RE = re.compile(
    r"^\s*[\[\(]?\s*(?P<word>[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ\- ]*?)\s*(?P<num>\d+)?\s*[\]\)]?\s*:?\s*(?P<rest>.*)$"
)
TAB_RE = re.compile(r"^\s*([eBGDAEbgdaH]|[1-6])\s*[|:]?[-\d|hpbr/\\~xX()^.sv*=<> ]{4,}\|?\s*$")
_CHORDPRO_DIRECTIVE = re.compile(r"^\s*\{\s*([a-z_]+)\s*(?::\s*(.*?))?\s*\}\s*$", re.I)
_CHORDPRO_CHORD = re.compile(r"\[([^\]]+)\]")
_TOKEN = re.compile(r"\S+")
_DECOR = re.compile(r"^[|/\-x.%()*:]+$|^\(?[x×]\d+\)?$|^\(?\d+[x×]\)?$|^\(?\d+$|^veces\)?$|^vezes\)?$|^times\)?$",
                    re.I)   # bar lines, repeat marks


def _chord_token(tok: str) -> str | None:
    t = tok.strip("|").strip()
    if not t:
        return None
    if is_chord(t):
        return normalize(t)
    am = from_notation(t)
    # Do/Re/Mi chords are written capitalised ("La", "LAm", "Sol7"); "la la la" is lyrics
    if am != t and t[:1].isupper() and is_chord(am):
        return normalize(am)
    return None


def chord_line(line: str) -> list[tuple[int, str]] | None:
    """Return (column, chord) pairs if ``line`` is made only of chords
    (bar lines and repeat marks allowed), else None. A short note after the
    chords ("Bm  G  D  A   (intro)", "C G  2 veces") is allowed."""
    if not line.strip():
        return None
    out: list[tuple[int, str]] = []
    tail: list[str] = []
    for m in _TOKEN.finditer(line):
        tok = m.group()
        ch = _chord_token(tok)
        parts = [p for p in re.split(r"[-–]+", tok.strip("|")) if p]
        if ch and not tail:
            out.append((m.start() + (len(tok) - len(tok.lstrip("|"))), ch))
        elif not tail and len(parts) > 1 and all(_chord_token(p) for p in parts):
            col = m.start()                                  # "Bm-G-D-A": four chords
            for p in parts:
                col = line.index(p, col)
                out.append((col, _chord_token(p)))
                col += len(p)
        elif _DECOR.match(tok):
            continue
        else:
            tail.append(tok)
    if not out:
        return None
    if tail and (len(out) < 2 or len(tail) > 4 or len(" ".join(tail)) > 30):
        return None
    return out


def section_header(line: str) -> tuple[str, str, str] | None:
    """('chorus', 'Coro', rest-of-line) if the line names a song section.

    Accepts "[Chorus]", "(Coro)", "Estrofa 2:", "Intro: C G Am", "Verse 1"…"""
    stripped = line.strip()
    if not stripped or len(stripped) > 80:
        return None
    if ":" in stripped:
        head, rest = stripped.split(":", 1)
    elif stripped[0] in "[(" and stripped.find("]" if stripped[0] == "[" else ")") > 0:
        close = stripped.find("]" if stripped[0] == "[" else ")")
        head, rest = stripped[: close + 1], stripped[close + 1:]
    else:
        head, rest = stripped, ""
    label = head.strip().strip("[]() ").strip()
    if _chord_token(label.split()[0] if label else ""):
        return None   # "[G] [C]" is a ChordPro chord line, not a header
    word = re.sub(r"[\s#]*\d+$", "", label).strip().lower()
    word = re.sub(r"\s*x\s*\d+$", "", word)
    kind = _WORD_TO_KIND.get(word)
    if kind is None and stripped[0] == "[" and word and not rest.strip() and not _chord_token(label):
        # "[Riff principal]", "[Coro final]": use the first word, else a free label
        kind = _WORD_TO_KIND.get(word.split()[0], "other")
    rest = rest.strip()
    if kind is None:
        # "Intro C G Am" (no colon): first word is the section, the rest chords
        parts = stripped.split(None, 1)
        if len(parts) == 2 and parts[0].lower() in _WORD_TO_KIND and chord_line(parts[1]):
            return _WORD_TO_KIND[parts[0].lower()], parts[0], parts[1]
        return None
    if rest and not chord_line(rest) and not re.fullmatch(r"\(?x?\d+x?\)?", rest, re.I):
        return None   # a lyric line that happens to start with "Final: ..."
    if rest and not chord_line(rest):
        rest = ""
    return kind, label, rest


def _merge(chords: list[tuple[int, str]], lyric: str) -> LyricLine:
    return LyricLine(lyric.rstrip(), [(c, ch) for c, ch in chords])


def parse_chordpro_line(text: str) -> LyricLine:
    lyric, chords = "", []
    pos = 0
    for m in _CHORDPRO_CHORD.finditer(text):
        lyric += text[pos:m.start()]
        ch = _chord_token(m.group(1)) or m.group(1)
        chords.append((len(lyric), ch))
        pos = m.end()
    lyric += text[pos:]
    return LyricLine(lyric.rstrip(), chords)


def is_chordpro(text: str) -> bool:
    lines = [ln for ln in text.splitlines() if ln.strip()]
    hits = sum(1 for ln in lines if _CHORDPRO_CHORD.search(ln) and not ln.strip().startswith("["))
    hits += sum(1 for ln in lines if _CHORDPRO_DIRECTIVE.match(ln))
    return bool(lines) and hits >= max(2, len(lines) // 5)


def parse_text(text: str, *, title: str = "", artist: str = "", source: str = "text",
               url: str = "") -> Sheet:
    """Parse a whole chord sheet (either format) into a :class:`Sheet`."""
    sheet = Sheet(title=title, artist=artist, source=source, url=url)
    sections: list[Section] = []
    tabs: list[Tab] = []
    cur = Section(kind="verse", label="")
    pending: list[tuple[int, str]] | None = None
    tab_buf: list[str] = []
    tab_name = ""
    verse_n = 0
    chordpro = is_chordpro(text)

    def flush_tab():
        nonlocal tab_buf, tab_name
        if len(tab_buf) >= 4:
            tabs.append(Tab(name=tab_name or (cur.label or "Riff"), lines=list(tab_buf)))
        tab_buf = []

    def new_section(kind: str, label: str):
        nonlocal cur, pending, verse_n
        if pending:
            cur.lines.append(LyricLine("", pending))
            pending = None
        if cur.lines:
            sections.append(cur)
        if kind == "verse" and not label:
            verse_n += 1
        cur = Section(kind=kind, label=label)

    for raw in text.replace("\t", "    ").splitlines():
        line = raw.rstrip()
        # ---- metadata lines ("Key: G", "Capo: 2", "Tono: Sol", "Tempo: 96")
        meta = re.match(r"^\s*(key|tono|tonalidad|tom|tonalità|tonart|capo|cejilla|"
                        r"traste|tempo|bpm|compás|compas|time)\s*[:=]\s*(.+)$", line, re.I)
        if meta and not tab_buf:
            k, v = meta.group(1).lower(), meta.group(2).strip()
            if k in ("capo", "cejilla", "traste"):
                n = re.search(r"\d+", v)
                sheet.capo = int(n.group()) if n else 0
            elif k in ("tempo", "bpm"):
                n = re.search(r"\d+", v)
                sheet.tempo = int(n.group()) if n else None
            elif k in ("compás", "compas", "time"):
                sheet.time_signature = v.split()[0]
            else:
                ch = _chord_token(v.split()[0])
                sheet.key = ch or sheet.key
            continue
        if chordpro:
            d = _CHORDPRO_DIRECTIVE.match(line)
            if d:
                name, val = d.group(1).lower(), (d.group(2) or "").strip()
                if name in ("title", "t"):
                    sheet.title = sheet.title or val
                elif name in ("artist", "subtitle", "st"):
                    sheet.artist = sheet.artist or val
                elif name == "key":
                    sheet.key = _chord_token(val) or sheet.key
                elif name == "capo":
                    sheet.capo = int(val or 0)
                elif name == "time":
                    sheet.time_signature = val
                elif name == "tempo":
                    sheet.tempo = int(re.sub(r"\D", "", val) or 0) or None
                elif name in ("soc", "start_of_chorus"):
                    new_section("chorus", val or "")
                elif name in ("sov", "start_of_verse"):
                    new_section("verse", val or "")
                elif name in ("sob", "start_of_bridge"):
                    new_section("bridge", val or "")
                elif name in ("sot", "start_of_tab"):
                    flush_tab()
                    tab_name = val or "Riff"
                elif name in ("eot", "end_of_tab"):
                    flush_tab()
                elif name in ("c", "comment", "ci"):
                    h = section_header(val)
                    if h:
                        new_section(h[0], h[1])
                continue
        # ---- tab lines
        if TAB_RE.match(line):
            if not tab_buf and cur.lines and not tab_name:
                tab_name = cur.label
            tab_buf.append(line.strip())
            continue
        if tab_buf:
            flush_tab()
            tab_name = ""
        # ---- section headers
        h = section_header(line)
        if h:
            kind, label, rest = h
            new_section(kind, label)
            tab_name = label
            if rest:
                cl = chord_line(rest)
                if cl:
                    cur.lines.append(LyricLine("", _spread(cl)))
            continue
        if not line.strip():
            if pending:
                cur.lines.append(LyricLine("", pending))
                pending = None
            if cur.lines and cur.lines[-1].lyric:   # blank line closes a stanza
                new_section("verse", "")
            continue
        if chordpro and "[" in line:
            cur.lines.append(parse_chordpro_line(line))
            continue
        cl = chord_line(line)
        if cl:
            if pending:
                cur.lines.append(LyricLine("", pending))
            pending = cl
            continue
        # lyric line
        if pending:
            cur.lines.append(_merge(pending, line))
            pending = None
        else:
            cur.lines.append(LyricLine(line.rstrip(), []))
    if tab_buf:
        flush_tab()
    new_section("verse", "")
    sheet.sections = _label_verses([s for s in sections if s.lines])
    sheet.tabs = tabs
    sheet.has_chords = any(s.chord_sequence() for s in sheet.sections)
    return sheet


def _spread(cl: list[tuple[int, str]]) -> list[tuple[int, str]]:
    """Chord-only line from a header ("Intro: C G Am"): keep the chords spaced."""
    out, col = [], 0
    for _, ch in cl:
        out.append((col, ch))
        col += len(ch) + 3
    return out


def _label_verses(sections: list[Section]) -> list[Section]:
    n = 0
    for s in sections:
        if s.kind == "verse" and not s.label:
            n += 1
            s.label = ""   # labels are added (translated) when printing
    return sections


def to_chordpro(sheet_or_sections) -> str:
    """Serialise sections back to ChordPro (handy for editing by hand)."""
    sections = getattr(sheet_or_sections, "sections", sheet_or_sections)
    out = []
    for s in sections:
        out.append(f"{{c: {s.label or s.kind}}}")
        for ln in s.lines:
            if not ln.lyric.strip():
                out.append(" ".join(f"[{ch}]" for _, ch in ln.chords))
                continue
            text = ln.lyric
            for col, ch in sorted(ln.chords, reverse=True):
                text = text.ljust(col)
                text = text[:col] + f"[{ch}]" + text[col:]
            out.append(text)
        out.append("")
    return "\n".join(out)


def fill_repeated_chords(sections: list[Section]) -> int:
    """Chord sites often write the chords of a chorus (or of a verse) only the
    first time. Give a repeated section with no chords the chords of the first
    section of the same kind that has them, line by line. Returns how many
    sections were filled."""
    filled = 0
    for i, sec in enumerate(sections):
        lyric = [ln for ln in sec.lines if ln.lyric.strip()]
        if not lyric or sec.chord_sequence():
            continue
        donor = next((d for d in sections[:i] if d.kind == sec.kind and d.chord_sequence()), None)
        if donor is None and sec.kind == "verse":
            donor = next((d for d in sections if d is not sec and d.kind == "verse" and d.chord_sequence()), None)
        if donor is None:
            continue
        dlines = [ln for ln in donor.lines if ln.lyric.strip()] or donor.lines
        if not dlines or abs(len(dlines) - len(lyric)) > max(2, len(dlines) // 2):
            continue                      # too different to be the same music
        for j, ln in enumerate(lyric):
            src = dlines[j % len(dlines)]
            width = max(len(ln.lyric) - 1, 0)
            ln.chords = [(min(col, width), ch) for col, ch in src.chords]
        filled += 1
    return filled
