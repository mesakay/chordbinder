"""Render a song as an A4 PDF of exactly two pages.

Page 1  header (title, artist, key, tempo/time, notation, level, capo) and the
        lyrics with every chord drawn exactly above the character where it
        changes. One or two columns; the font size is chosen as large as
        possible so the whole song fits. If it still does not fit, repeated
        sections are printed once and referenced by name.
Page 2  a diagram for every chord used (in the chosen notation), a strumming
        suggestion for the level, the riff tablature in a monospaced font,
        and short notes about the cross-check and the sources.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field

from reportlab.lib.pagesizes import A4
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

from ..i18n import labels, note_text
from ..models import LyricLine, Section, Song, Tab
from ..music.notation import to_notation
from ..music.shapes import Shape, X, shape_for
from .fonts import FontSet, fonts, safe

W, H = A4
MARGIN = 36.0
GUTTER = 18.0
MIN_FS_ONE_COL = 9.0
MIN_FS = 6.5
MAX_FS = 13.0


@dataclass
class FitReport:
    pages: int = 2
    page1_font_size: float = 0
    page1_columns: int = 1
    folded_repeats: bool = False
    truncated_lines: int = 0
    tab_font_size: float = 0
    tabs_dropped: int = 0
    chords_without_diagram: list[str] = field(default_factory=list)


# --------------------------------------------------------------- helpers
def wrap(text: str, font: str, size: float, width: float) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if stringWidth(trial, font, size) <= width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def section_labels(song: Song, L: dict) -> list[str]:
    counts: dict[str, int] = {}
    totals: dict[str, int] = {}
    for s in song.sections:
        totals[s.kind] = totals.get(s.kind, 0) + 1
    out = []
    for s in song.sections:
        counts[s.kind] = counts.get(s.kind, 0) + 1
        name = L["sections"].get(s.kind, "") or s.label
        if s.kind == "verse" and totals[s.kind] > 1:
            name = f"{name} {counts[s.kind]}"
        if s.repeat > 1:
            name += f" (x{s.repeat})"
        out.append(name)
    return out


def split_long_lines(song: Song, max_chars: int = 80) -> Song:
    """Break very long lyric lines at a space, carrying each chord with its
    syllable, so no single line can make page 1 impossible to fit."""
    out = copy.deepcopy(song)
    for sec in out.sections:
        new: list[LyricLine] = []
        queue = list(sec.lines)
        while queue:
            ln = queue.pop(0)
            if len(ln.lyric) <= max_chars:
                new.append(ln)
                continue
            cut = ln.lyric.rfind(" ", 0, max_chars)
            cut = cut if cut > max_chars // 3 else max_chars
            head, tail = ln.lyric[:cut], ln.lyric[cut:].lstrip()
            shift = len(ln.lyric) - len(tail)
            new.append(LyricLine(head, [(c, ch) for c, ch in ln.chords if c < cut]))
            queue.insert(0, LyricLine(tail, [(max(c - shift, 0), ch) for c, ch in ln.chords if c >= cut]))
        sec.lines = new
    return out


def fold_repeats(song: Song, L: dict) -> Song:
    """Print repeated identical sections once; later copies become a
    one-line reference ("(see Chorus above)")."""
    out = copy.deepcopy(song)
    names = section_labels(song, L)
    seen: dict[tuple, str] = {}
    new = []
    for s, _name in zip(out.sections, names, strict=True):
        sig = (s.kind, tuple((ln.lyric, tuple(ln.chords)) for ln in s.lines))
        if sig in seen and len(s.lines) > 1:
            new.append(Section(s.kind, "@ref:" + seen[sig], [], s.repeat))
        else:
            # no section names on the sheet: a repeat is named by its first words
            first = next((ln.lyric.strip() for ln in s.lines if ln.lyric.strip()), "")
            words = first.split()
            seen.setdefault(sig, "«" + " ".join(words[:5]) + (" …" if len(words) > 5 else "") + "»")
            new.append(s)
    out.sections = new
    return out


# ------------------------------------------------------------- page 1
class Page1:
    def __init__(self, song: Song, fs_set: FontSet):
        self.song = song
        self.f = fs_set
        self.L = labels(song.lang)

    def n(self, chord: str) -> str:
        return to_notation(chord, self.song.notation)

    # geometry of one lyric line
    def chord_xs(self, ln: LyricLine, fs: float) -> list[tuple[float, str]]:
        """x offset of every chord: the width of the lyric up to its column."""
        out, end = [], -1e9
        chord_fs = fs * 0.92
        space = stringWidth(" ", self.f.sans, fs)
        for col, ch in sorted(ln.chords):
            text = safe(ln.lyric, self.f)
            if col <= len(text):
                x = stringWidth(text[:col], self.f.sans, fs)
            elif text.strip():
                x = stringWidth(text, self.f.sans, fs) + (col - len(text)) * space
            else:
                x = col * stringWidth("n", self.f.sans, fs)
            x = max(x, end + space * (0.8 if text.strip() else 2.5))
            name = safe(self.n(ch), self.f)
            out.append((x, name))
            end = x + stringWidth(name, self.f.bold, chord_fs)
        return out

    def line_width(self, ln: LyricLine, fs: float) -> float:
        w = stringWidth(safe(ln.lyric, self.f), self.f.sans, fs)
        xs = self.chord_xs(ln, fs)
        if xs:
            x, name = xs[-1]
            w = max(w, x + stringWidth(name, self.f.bold, fs * 0.92))
        return w

    def line_height(self, ln: LyricLine, fs: float) -> float:
        h = 0.0
        if ln.chords:
            h += fs * 1.08
        if ln.lyric.strip():
            h += fs * 1.22
        return h or fs * 0.6

    def block(self, sec: Section, name: str, fs: float) -> tuple[float, float, list[float]]:
        """(height, width, per-line heights) of a section block."""
        # only lyrics and chords: no "Verse 3" / "Chorus" headings (they took room on the page)
        if sec.label.startswith("@ref:"):
            ref = self.L["repeat_ref"].format(label=sec.label[5:])
            return fs * 1.25 + fs * 0.5, stringWidth(ref, self.f.sans, fs * 0.85), []
        heights = [self.line_height(ln, fs) for ln in sec.lines]
        width = max([self.line_width(ln, fs) for ln in sec.lines] + [0])
        return sum(heights) + fs * 0.55, width, heights


def _pack(p1: Page1, song: Song, names: list[str], fs: float, cols: int, avail_h: float,
          col_w: float) -> list[list[tuple[int, int, int]]] | None:
    """Greedy flow of sections into columns. Returns, per column, a list of
    (section index, first line, last line) or None if it does not fit."""
    columns: list[list[tuple[int, int, int]]] = [[]]
    used = 0.0
    for i, (sec, name) in enumerate(zip(song.sections, names, strict=False)):
        h, w, heights = p1.block(sec, name, fs)
        if w > col_w:
            return None
        if used + h <= avail_h:
            columns[-1].append((i, 0, len(sec.lines)))
            used += h
            continue
        if not heights:          # a one-line reference: move it to the next column
            columns.append([(i, 0, 0)])
            used = h
            if len(columns) > cols:
                return None
            continue
        # split the section between columns, line by line
        start = 0
        while start < len(sec.lines):
            room = avail_h - used
            n, acc = 0, 0.0
            while start + n < len(sec.lines) and acc + heights[start + n] <= room:
                acc += heights[start + n]
                n += 1
            if n == 0 or (n < 2 and len(sec.lines) - start > 1 and used > 0):
                columns.append([])
                used = 0.0
                if len(columns) > cols:
                    return None
                continue
            columns[-1].append((i, start, start + n))
            used += acc + fs * 0.55
            start += n
    return columns if len(columns) <= cols else None


def layout_page1(song: Song, fset: FontSet, avail_h: float, width: float, rep: FitReport):
    L = labels(song.lang)
    song = split_long_lines(song)
    variants = [(song, False)]
    folded = fold_repeats(song, L)
    if any(s.label.startswith("@ref:") for s in folded.sections):
        variants.append((folded, True))
    plans = []
    for variant, is_folded in variants:
        p1 = Page1(variant, fset)
        names = section_labels(variant, L)
        for cols, min_fs in ((1, MIN_FS_ONE_COL), (2, MIN_FS)):
            col_w = (width - GUTTER * (cols - 1)) / cols
            fs = MAX_FS
            while fs >= min_fs - 1e-6:
                packed = _pack(p1, variant, names, fs, cols, avail_h, col_w)
                if packed:
                    plans.append((fs, cols, is_folded, variant, names, packed, col_w))
                    break
                fs = round(fs - 0.25, 2)
    if plans:
        # biggest font wins; prefer unfolded/one column at equal size
        def comfort(p):
            fs, cols, is_folded = p[0], p[1], p[2]
            return fs - (2.5 if is_folded else 0) - (0.5 if cols == 2 else 0)
        best = max(plans, key=comfort)
        fs, cols, is_folded, variant, names, packed, col_w = best
        if cols == 2:   # balance the columns: smallest height that still fits
            p1 = Page1(variant, fset)
            lo, hi = avail_h / 2.2, avail_h
            for _ in range(14):
                mid = (lo + hi) / 2
                trial = _pack(p1, variant, names, fs, 2, mid, col_w)
                if trial:
                    hi, packed = mid, trial
                else:
                    lo = mid
        rep.page1_font_size, rep.page1_columns, rep.folded_repeats = fs, cols, is_folded
        return variant, names, packed, fs, col_w
    # last resort: smallest size, two columns, folded, drop the lines that overflow
    variant = variants[-1][0]
    p1 = Page1(variant, fset)
    names = section_labels(variant, L)
    col_w = (width - GUTTER) / 2
    keep = copy.deepcopy(variant)
    dropped = 0
    while keep.sections:
        packed = _pack(p1, keep, names, MIN_FS, 2, avail_h, col_w)
        if packed:
            break
        last = keep.sections[-1]
        if last.lines:
            last.lines.pop()
        else:
            keep.sections.pop()
        dropped += 1
    rep.page1_font_size, rep.page1_columns, rep.folded_repeats = MIN_FS, 2, len(variants) > 1
    rep.truncated_lines = dropped
    return keep, names, packed or [[]], MIN_FS, col_w


def draw_header(c: canvas.Canvas, song: Song, f: FontSet, L: dict) -> float:
    y = H - MARGIN
    title = safe(song.title, f)
    size = 20.0
    while stringWidth(title, f.bold, size) > W - 2 * MARGIN and size > 12:
        size -= 1
    c.setFont(f.bold, size)
    c.drawString(MARGIN, y - size, title)
    y -= size + 4
    sub = song.artist + (f" · {song.album}" if song.album else "") + (f" ({song.year})" if song.year else "")
    c.setFont(f.sans, 12)
    c.drawString(MARGIN, y - 12, safe(sub, f))
    y -= 12 + 8
    bits = []
    if song.key:
        bits.append(f"{L['key']}: {to_notation(song.key, song.notation)}")
    if song.capo:
        bits.append(f"{L['capo']}: {L['capo_fret'].format(n=song.capo)}")
    if song.tempo:
        bits.append(f"{L['tempo']}: {song.tempo} BPM")
    if song.time_signature:
        bits.append(f"{L['time']}: {song.time_signature}")
    bits.append(f"{L['notation']}: {L['notations'].get(song.notation, song.notation)}")
    bits.append(f"{L['level']}: {L['levels'].get(song.level, song.level)}")
    meta = "   ·   ".join(bits)
    ms = 9.5
    while stringWidth(safe(meta, f), f.sans, ms) > W - 2 * MARGIN and ms > 7:
        ms -= 0.5
    for line in wrap(safe(meta, f), f.sans, ms, W - 2 * MARGIN):
        c.setFont(f.sans, ms)
        c.drawString(MARGIN, y - ms, line)
        y -= ms * 1.35
    y -= 3
    c.setLineWidth(0.8)
    c.line(MARGIN, y, W - MARGIN, y)
    return y - 10


def draw_page1(c: canvas.Canvas, song: Song, f: FontSet, rep: FitReport) -> None:
    L = labels(song.lang)
    top = draw_header(c, song, f, L)
    footer = MARGIN + 10
    avail_h = top - footer
    variant, names, packed, fs, col_w = layout_page1(song, f, avail_h, W - 2 * MARGIN, rep)
    p1 = Page1(variant, f)
    for ci, col in enumerate(packed):
        x0 = MARGIN + ci * (col_w + GUTTER)
        y = top
        for si, a, b in col:
            sec = variant.sections[si]
            if sec.label.startswith("@ref:"):
                ref = L["repeat_ref"].format(label=sec.label[5:])
                c.setFont(f.sans, fs * 0.85)
                c.drawString(x0, y - fs, safe(ref, f))
                y -= fs * 1.25 + fs * 0.5
                continue
            for ln in sec.lines[a:b]:
                if ln.chords:
                    c.setFont(f.bold, fs * 0.92)
                    for x, ch in p1.chord_xs(ln, fs):
                        c.drawString(x0 + x, y - fs * 0.92, ch)
                    y -= fs * 1.08
                if ln.lyric.strip():
                    c.setFont(f.sans, fs)
                    c.drawString(x0, y - fs, safe(ln.lyric, f))
                    y -= fs * 1.22
                if not ln.chords and not ln.lyric.strip():
                    y -= fs * 0.6
            y -= fs * 0.55
    if rep.folded_repeats:
        song.notes.append("@folded")
    if rep.truncated_lines:
        song.notes.append("@truncated")
    page_number(c, 1, f, L)


def page_number(c: canvas.Canvas, n: int, f: FontSet, L: dict) -> None:
    c.setFont(f.sans, 7.5)
    c.drawCentredString(W / 2, MARGIN / 2, safe(L["page"].format(n=n), f) + "  ·  ChordBinder")


# ------------------------------------------------------------- page 2
def draw_diagram(c: canvas.Canvas, shape: Shape, name: str, x: float, y: float, scale: float, f: FontSet):
    """Chord box with its top-left corner at (x, y)."""
    sw = 8.5 * scale            # string spacing
    fh = 10.5 * scale           # fret height
    frets = 5
    width = sw * 5
    c.setFont(f.bold, 9.5 * scale)
    c.drawCentredString(x + width / 2, y - 9 * scale, safe(name + ("*" if shape.simplified else ""), f))
    top = y - 20 * scale
    base = shape.base_fret
    # open / muted markers
    c.setFont(f.sans, 6.5 * scale)
    for i, fr in enumerate(shape.frets):
        sx = x + i * sw
        if fr == X:
            c.drawCentredString(sx, top + 2 * scale, "x")
        elif fr == 0:
            c.circle(sx, top + 4.2 * scale, 1.9 * scale, stroke=1, fill=0)
    # grid
    c.setLineWidth(0.5)
    for i in range(6):
        c.line(x + i * sw, top, x + i * sw, top - frets * fh)
    for j in range(frets + 1):
        c.line(x, top - j * fh, x + width, top - j * fh)
    if base == 1:
        c.setLineWidth(2.2 * scale)
        c.line(x, top, x + width, top)
        c.setLineWidth(0.5)
    else:
        c.setFont(f.sans, 6.5 * scale)
        c.drawRightString(x - 2.5 * scale, top - fh * 0.75, f"{base}")
    # barre
    if shape.barre:
        fr, a, b = shape.barre
        row = fr - base
        if 0 <= row < frets:
            cy = top - (row + 0.5) * fh
            c.roundRect(x + a * sw - 3 * scale, cy - 3 * scale, (b - a) * sw + 6 * scale, 6 * scale,
                        3 * scale, stroke=0, fill=1)
    # dots
    for i, fr in enumerate(shape.frets):
        if fr <= 0:
            continue
        row = fr - base
        if not 0 <= row < frets:
            continue
        cx, cy = x + i * sw, top - (row + 0.5) * fh
        c.circle(cx, cy, 3.3 * scale, stroke=0, fill=1)
        fing = shape.fingers[i] if i < len(shape.fingers) else 0
        if fing:
            c.setFillGray(1)
            c.setFont(f.bold, 5.2 * scale)
            c.drawCentredString(cx, cy - 1.8 * scale, str(fing))
            c.setFillGray(0)
    return top - frets * fh


def tab_block_height(tabs: list[Tab], fs: float) -> float:
    return sum(fs * 1.5 + len(t.lines) * fs * 1.12 + fs * 0.8 for t in tabs)


def draw_page2(c: canvas.Canvas, song: Song, f: FontSet, rep: FitReport) -> None:
    L = labels(song.lang)
    y = H - MARGIN
    c.setFont(f.bold, 14)
    c.drawString(MARGIN, y - 14, safe(L["page2_title"].format(title=song.title), f))
    y -= 14 + 12

    # ---- chord diagrams
    c.setFont(f.bold, 11)
    c.drawString(MARGIN, y - 11, safe(L["chords_title"], f))
    y -= 11 + 8
    chords = song.chords_used()
    shapes = []
    for ch in chords:
        sh = shape_for(ch, song.level)
        if sh is None:
            rep.chords_without_diagram.append(ch)
        else:
            shapes.append((ch, sh))
    avail_w = W - 2 * MARGIN
    scale = 1.35
    cell_w = lambda s: 8.5 * s * 5 + 22 * s  # noqa: E731
    cell_h = lambda s: 20 * s + 5 * 10.5 * s + 14 * s  # noqa: E731
    per_row = max(1, int(avail_w // cell_w(scale)))
    rows = -(-len(shapes) // per_row) if shapes else 0
    while (rows * cell_h(scale) > 270 or (rows > 2 and scale > 1.0)) and scale > 0.6:
        scale -= 0.05
        per_row = max(1, int(avail_w // cell_w(scale)))
        rows = -(-len(shapes) // per_row)
    for k, (ch, sh) in enumerate(shapes):
        r, col = divmod(k, per_row)
        x = MARGIN + 10 * scale + col * cell_w(scale)
        draw_diagram(c, sh, to_notation(ch, song.notation), x, y - r * cell_h(scale), scale, f)
    y -= rows * cell_h(scale)
    if rep.chords_without_diagram:
        c.setFont(f.sans, 7.5)
        c.drawString(MARGIN, y - 8, safe("? " + ", ".join(to_notation(x, song.notation)
                                                           for x in rep.chords_without_diagram), f))
        y -= 12
    if any(sh.simplified for _, sh in shapes):
        c.setFont(f.sans, 7.5)
        c.drawString(MARGIN, y - 8, safe(L["simplified_shape"], f))
        y -= 12

    # ---- strumming
    y -= 4
    c.setFont(f.bold, 9.5)
    label = safe(L["strum_title"] + ": ", f)
    c.drawString(MARGIN, y - 9.5, label)
    c.setFont(f.sans, 9.5)
    c.drawString(MARGIN + stringWidth(label, f.bold, 9.5), y - 9.5, safe(L["strum"][song.level], f))
    y -= 9.5 + 14

    # ---- notes (measured first so tabs know how much room is left)
    note_lines: list[str] = []
    ns = 7.2
    notes = list(dict.fromkeys(note_text(n, song.lang) for n in song.notes))
    for n in notes:
        note_lines += wrap("• " + safe(n, f), f.sans, ns, avail_w)
    src_lines = wrap(safe(L["sources_title"] + ": " + " · ".join(song.sources), f), f.sans, ns, avail_w)
    notes_h = (ns * 1.3) * (len(note_lines) + len(src_lines)) + (14 if note_lines else 0) + 8
    bottom = MARGIN + 10 + notes_h

    # ---- tabs
    c.setFont(f.bold, 11)
    c.drawString(MARGIN, y - 11, safe(L["tabs_title"], f))
    y -= 11 + 8
    tabs = list(song.tabs)
    room = y - bottom
    tfs = 10.5
    while tabs:
        while tfs > 5.5 and (tab_block_height(tabs, tfs) > room or _tab_too_wide(tabs, tfs, f, avail_w)):
            tfs = round(tfs - 0.25, 2)
        if tab_block_height(tabs, tfs) <= room and not _tab_too_wide(tabs, tfs, f, avail_w):
            break
        tabs.pop()
        rep.tabs_dropped += 1
        tfs = 10.5
    rep.tab_font_size = tfs if tabs else 0
    if rep.tabs_dropped:
        song.notes.append(f"@tabs_dropped:{rep.tabs_dropped}")
    if not tabs:
        c.setFont(f.sans, 9)
        for line in wrap(safe(L["no_tabs"], f), f.sans, 9, avail_w):
            c.drawString(MARGIN, y - 9, line)
            y -= 12
    for t in tabs:
        c.setFont(f.bold, tfs * 1.05)
        title = t.name + (f"  —  {t.note}" if t.note else "")
        c.drawString(MARGIN, y - tfs, safe(title, f))
        y -= tfs * 1.5
        c.setFont(f.mono, tfs)
        for ln in t.lines:
            c.drawString(MARGIN, y - tfs, safe(ln, f))
            y -= tfs * 1.12
        y -= tfs * 0.8

    # ---- notes and sources at the bottom
    notes = list(dict.fromkeys(note_text(n, song.lang) for n in song.notes))
    note_lines = []
    for n in notes:
        note_lines += wrap("• " + safe(n, f), f.sans, ns, avail_w)
    yb = MARGIN + 10 + (ns * 1.3) * (len(note_lines) + len(src_lines)) + (14 if note_lines else 0)
    yb = min(yb, y - 4)
    c.setLineWidth(0.4)
    c.line(MARGIN, yb + 4, W - MARGIN, yb + 4)
    if note_lines:
        c.setFont(f.bold, 8)
        c.drawString(MARGIN, yb - 8, safe(L["notes_title"], f))
        yb -= 14
    c.setFont(f.sans, ns)
    for line in note_lines + src_lines:
        c.drawString(MARGIN, yb - ns, line)
        yb -= ns * 1.3
    page_number(c, 2, f, L)


def _tab_too_wide(tabs: list[Tab], fs: float, f: FontSet, width: float) -> bool:
    return any(stringWidth(ln, f.mono, fs) > width for t in tabs for ln in t.lines)


# ------------------------------------------------------------- public
def render_pdf(song: Song, path: str) -> FitReport:
    """Write ``song`` to ``path`` as a two-page A4 PDF and return a report of
    the layout decisions (font sizes, folding, dropped tabs…)."""
    song = copy.deepcopy(song)
    f = fonts()
    rep = FitReport()
    c = canvas.Canvas(path, pagesize=A4)
    c.setTitle(f"{song.title} — {song.artist}")
    c.setAuthor("ChordBinder")
    c.setSubject("Guitar chords and tabs (personal use)")
    draw_page1(c, song, f, rep)
    c.showPage()
    draw_page2(c, song, f, rep)
    c.showPage()
    c.save()
    rep.pages = count_pages(path)
    if rep.pages != 2:   # defensive: the layout above never creates extra pages
        raise RuntimeError(f"internal error: PDF has {rep.pages} pages")
    return rep


def count_pages(path: str) -> int:
    with open(path, "rb") as fh:
        data = fh.read()
    import re
    m = re.search(rb"/Type\s*/Pages\b[^>]*?/Count\s+(\d+)", data, re.S)
    if m:
        return int(m.group(1))
    return len(re.findall(rb"/Type\s*/Page\b(?!s)", data))
