"""PDF renderer: one song = two A4 pages, black and white.

Page 1: header (key, capo, tuning, tempo, strumming) + sections with chords,
        in one or two columns, font size adjusted so everything fits one page.
Page 2: chord diagrams + tabs with their verification status + sources.
"""
from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas

from . import chords as C
from . import fonts as F
from . import i18n

W, H = A4
M = 1.8 * cm            # margins (the project rule is >= 1.5 cm)
GAP = 0.8 * cm          # gap between columns
MAX_FS = 13.0
MIN_FS = 7.5            # below this page 1 is no longer comfortable to read
ONE_COL_MIN_FS = 10.0   # prefer a single column only when it stays this big


class FitError(Exception):
    """The content does not fit the one-page rule."""


@dataclass
class Report:
    file: str = ""
    font_size: float = 0.0
    columns: int = 0
    tab_font_size: float = 0.0
    missing_shapes: list = field(default_factory=list)
    unsupported_chars: list = field(default_factory=list)
    warnings: list = field(default_factory=list)


# ------------------------------------------------------------------ helpers
def safe_filename(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name).strip().rstrip(".")


def output_name(s: dict) -> str:
    return s.get("file") or safe_filename(f"{s['artist']} - {s['title']}") + ".pdf"


def wrap(text: str, font: str, size: float, width: float) -> list[str]:
    out, line = [], ""
    for word in text.split():
        cand = (line + " " + word).strip()
        if F.width(cand, font, size) <= width:
            line = cand
            continue
        if line:
            out.append(line)
        line = ""
        # a single word wider than the line (or scripts without spaces): cut it
        for ch in word:
            if F.width(line + ch, font, size) > width and line:
                out.append(line)
                line = ""
            line += ch
    if line:
        out.append(line)
    return out or [""]


def block_height(paras, width, size, font="Sans", lead=1.25):
    return sum(len(wrap(p, font, size, width)) * size * lead + size * 0.3 for p in paras)


def draw_block(c, paras, x, y, width, size, font="Sans", lead=1.25):
    for p in paras:
        for ln in wrap(p, font, size, width):
            F.draw(c, x, y, ln, font, size)
            y -= size * lead
        y -= size * 0.3
    return y


# ------------------------------------------------------------- preparation
def section_label(sec: dict, L: dict) -> str:
    if sec.get("section"):
        return sec["section"]
    name = L["sections"].get(sec.get("type", ""), sec.get("type", ""))
    return f"{name} {sec['n']}" if sec.get("n") else name


def all_chords(s: dict) -> list[str]:
    seen = []
    for sec in iter_sections(normalize(s)):
        for ln in sec["lines"]:
            for ch in C.chords_in(ln.get("chords", "")):
                if ch not in seen:
                    seen.append(ch)
    return seen


def iter_sections(s: dict):
    if "columns" in s:
        for col in s["columns"]:
            yield from col
    else:
        yield from s["sections"]


def normalize(song: dict) -> dict:
    """Copy of the song with ChordPro lines ({"chordpro": "A[G]mazing"})
    expanded to {"chords": ..., "lyric": ...}."""
    s = copy.deepcopy(song)
    for sec in iter_sections(s):
        for i, ln in enumerate(sec["lines"]):
            if "chordpro" in ln:
                chords, lyric = C.from_chordpro(ln["chordpro"])
                sec["lines"][i] = {"chords": chords, "lyric": lyric}
    return s


def transpose_song(song: dict, semitones: int | None = None, to_key: str | None = None) -> dict:
    """New song dict moved by `semitones` (or to `to_key`). Chord diagrams are
    replaced by shapes from the built-in library; chords it does not know are
    listed in the result's `missing_shapes` warning by the renderer."""
    s = normalize(song)
    if to_key:
        if not s.get("key"):
            raise ValueError("The song has no 'key'; use semitones instead.")
        semitones = C.semitones_between(s["key"], to_key)
    semitones = (semitones or 0) % 12
    if semitones == 0:
        return s
    new_key = C.transpose_key(s["key"], semitones) if s.get("key") else None
    flats = C.prefers_flats(new_key)
    fn = lambda t: C.transpose_chord(t, semitones, flats)  # noqa: E731
    for sec in iter_sections(s):
        for ln in sec["lines"]:
            ln["chords"] = C.map_line(ln.get("chords", ""), fn)
    if new_key:
        s["key"] = new_key
    if s.get("shapes_key") and s.get("capo"):
        s["shapes_key"] = C.transpose_key(s["shapes_key"], semitones)
    # diagrams must be recalculated; tabs cannot be moved automatically
    s.pop("chord_shapes", None)
    if s.get("tabs"):
        for t in s["tabs"]:
            t["status"] = (t.get("status", "") + " [original key: tab not transposed]").strip()
    return s


def resolve_shapes(s: dict) -> tuple[list[dict], list[str]]:
    """Diagrams for every chord used, in order of appearance: the song's own
    `chord_shapes` first, then the built-in library. Shapes listed in the song
    but not used in the chord lines are kept at the end (e.g. alternatives).
    Returns (shapes, chord names without a known shape)."""
    given = s.get("chord_shapes", [])
    base = lambda name: name.split()[0] if name.split() else name  # noqa: E731  'G5 (intro)' -> 'G5'
    out, missing, done = [], [], set()
    for n in all_chords(s):
        mine = [i for i, g in enumerate(given) if base(g["name"]) == n and "frets" in g]
        if mine:
            out += [with_fingers(given[i]) for i in mine]
            done.update(mine)
            continue
        sh = C.shape_for(n, s.get("level", "intermediate"))
        if sh:
            out.append(sh)
        else:
            out.append({"name": n})
            missing.append(n)
    out += [with_fingers(g) for i, g in enumerate(given) if i not in done and "frets" in g]
    return out, missing


def with_fingers(shape: dict) -> dict:
    """A song's own shape without fingering borrows it from the library when
    the library knows the exact same frets."""
    if shape.get("fingers") or "frets" not in shape:
        return shape
    lib = C.shape_for(shape["name"].split()[0]) if shape["name"].split() else None
    if lib and lib["frets"] == shape["frets"]:
        return {**shape, "fingers": lib["fingers"], **({"barre": lib["barre"]} if lib.get("barre") and not shape.get("barre") else {})}
    return shape


# ------------------------------------------------------------------ page 1
class Song:
    def __init__(self, s: dict, lang: str | None = None, notation: str | None = None):
        self.s = s
        self.lang = i18n.normalize(lang or s.get("lang"))
        self.L = i18n.labels(self.lang)
        self.notation = notation or s.get("notation") or i18n.default_notation(self.lang)
        if self.notation not in C.NOTATIONS:
            raise ValueError(f"notation must be one of {C.NOTATIONS}")

    def n(self, token: str) -> str:
        return C.to_notation(token, self.notation, self.lang)

    def nline(self, line: str) -> str:
        return C.map_line(line, self.n) if self.notation != "american" else line


def meta_rows(song: Song) -> list[tuple[str, str]]:
    s, L = song.s, song.L
    rows = []
    if s.get("key"):
        rows.append((L["key"], song.n(s["key"])))
    if "capo" in s:
        if s["capo"]:
            v = L["capo_fret"].format(n=s["capo"])
            if s.get("shapes_key"):
                v += " – " + L["shapes"].format(key=song.n(s["shapes_key"]))
            rows.append((L["capo"], v))
        else:
            rows.append((L["capo"], L["no_capo"]))
    if s.get("level"):
        rows.append((L["level"], L["levels"].get(s["level"], s["level"])))
    if s.get("tuning"):
        t = s["tuning"]
        rows.append((L["tuning"], L["standard_tuning"] if t.lower() in ("standard", "e a d g b e", "eadgbe") else t))
    if s.get("tempo"):
        t = s["tempo"]
        rows.append((L["tempo"], f"~{t} BPM" if isinstance(t, (int, float)) else str(t)))
    rows += [tuple(r) for r in s.get("meta", [])]
    return rows


QR_SIZE = 56


def lyrics_qr(c, url: str, L: dict, y: float) -> float:
    """QR code to a licensed lyrics page, so the player can sing from the phone."""
    from reportlab.graphics import renderPDF
    from reportlab.graphics.barcode.qr import QrCodeWidget
    from reportlab.graphics.shapes import Drawing

    w = QrCodeWidget(url, barLevel="M")
    x0, y0, x1, y1 = w.getBounds()
    d = Drawing(QR_SIZE, QR_SIZE, transform=[QR_SIZE / (x1 - x0), 0, 0, QR_SIZE / (y1 - y0), 0, 0])
    d.add(w)
    top = y + 8
    renderPDF.draw(d, c, M, top - QR_SIZE)
    tx = M + QR_SIZE + 8
    F.draw(c, tx, top - 16, L.get("lyrics_scan", L["lyrics_link"]), "Sans-B", 9)
    for i, ln in enumerate(wrap(url, "Sans-I", 7.5, W - M - tx)[:2]):
        F.draw(c, tx, top - 28 - i * 9, ln, "Sans-I", 7.5)
    return top - QR_SIZE - 6


def header(c, song: Song, page_no: str | None = None):
    s, L = song.s, song.L
    y = H - M
    aw = F.width(s["artist"], "Sans", 12)
    ts = 22.0
    while ts > 16 and F.width(s["title"], "Sans-B", ts) > W - 2 * M - aw - 14:
        ts -= 0.5
    if F.width(s["title"], "Sans-B", ts) <= W - 2 * M - aw - 14:
        F.draw(c, M, y - 18, s["title"], "Sans-B", ts)
        F.draw(c, W - M, y - 16, s["artist"], "Sans", 12, align="right")
        if s.get("album"):
            F.draw(c, W - M, y - 28, s["album"], "Sans-I", 8.5, align="right")
        y -= 36
    else:  # long title or artist: artist goes on its own line
        for ln in wrap(s["title"], "Sans-B", 20, W - 2 * M)[:2]:
            F.draw(c, M, y - 18, ln, "Sans-B", 20)
            y -= 22
        F.draw(c, M, y - 12, s["artist"], "Sans", 11)
        if s.get("album"):
            F.draw(c, W - M, y - 12, s["album"], "Sans-I", 8.5, align="right")
        y -= 20
    c.setLineWidth(1.2)
    c.line(M, y, W - M, y)
    y -= 13
    colw = (W - 2 * M) / 2
    rows = meta_rows(song)
    col = 0
    for k, v in rows:
        lw = F.width(k + ": ", "Sans-B", 9)
        full = lw + F.width(v, "Sans", 9) > colw - 6
        if full and col == 1:
            y -= 12
            col = 0
        xx = M + col * colw
        F.draw(c, xx, y, k + ":", "Sans-B", 9)
        if full:
            lines = wrap(v, "Sans", 9, W - 2 * M - lw)
            for i, ln in enumerate(lines):
                F.draw(c, xx + lw, y - i * 11, ln, "Sans", 9)
            y -= 12 + (len(lines) - 1) * 11
            col = 0
            continue
        F.draw(c, xx + lw, y, v, "Sans", 9)
        col += 1
        if col == 2:
            y -= 12
            col = 0
    if col:
        y -= 12
    # Printed lyrics are the primary sing-along view. Keep the QR only as a
    # fallback for chord-only sheets; showing it above inline lyrics wastes
    # valuable room on the first A4 page.
    has_inline_lyrics = any(
        ln.get("lyric") is not None or "chordpro" in ln
        for sec in iter_sections(song.s) for ln in sec["lines"]
    )
    if s.get("lyrics_url") and not has_inline_lyrics:
        y = lyrics_qr(c, s["lyrics_url"], L, y)
    y -= 3
    r = s.get("strum")
    if r:
        F.draw(c, M, y, L["strum"] + ":", "Sans-B", 9)
        x0 = M + F.width(L["strum"] + ":  ", "Sans-B", 9)
        F.draw(c, x0, y + 3, r["count"], "Mono", 9)
        cw = F.width("M", "Mono", 9)
        for i, ch in enumerate(r["strokes"]):
            if ch.strip():
                F.draw(c, x0 + (i + 0.5) * cw, y - 10, ch, "Mono-B", 13, align="center")
        tx = x0 + F.width(r["count"], "Mono", 9) + 16
        if r.get("note"):
            for i, ln in enumerate(wrap(r["note"], "Sans-I", 7.5, W - M - tx)[:3]):
                F.draw(c, tx, y + 2 - i * 9, ln, "Sans-I", 7.5)
        y -= 20
    c.setLineWidth(0.5)
    c.line(M, y, W - M, y)
    return y - 6


def place_chords(song: Song, chord_line: str, lyric: str, fs: float) -> list[tuple[float, str]]:
    """x offsets (from the line start) for each chord, anchored to the
    character of the lyric it sits on, so alignment survives notation changes
    and non-monospaced scripts."""
    cw = F.width("M", "Mono", fs)
    lw = F.width(lyric, "Mono", fs)
    out, end = [], -1e9
    for col, tok in C.tokens(chord_line):
        text = song.n(tok) if C.is_chord(tok) else tok
        x = F.width(lyric[:col], "Mono", fs) if col <= len(lyric) else lw + (col - len(lyric)) * cw
        x = max(x, end + cw)
        out.append((x, text))
        end = x + F.width(text, "Mono-B", fs)
    return out


def line_width(song: Song, sec: dict, ln: dict, fs: float) -> float:
    if ln.get("lyric") is not None:
        pos = place_chords(song, ln.get("chords", ""), ln["lyric"], fs)
        cend = max([x + F.width(t, "Mono-B", fs) for x, t in pos] or [0])
        return max(cend, F.width(ln["lyric"], "Mono", fs))
    cw = F.width("M", "Mono-B", fs)
    width = cue_col(song, sec, ln) * cw
    if ln.get("cue"):
        return width + F.width(ln["cue"], "Mono-I", fs * 0.92)
    return F.width(song.nline(ln.get("chords", "")), "Mono-B", fs)


def cue_col(song: Song, sec: dict, ln: dict | None = None) -> int:
    """Column of the cue: shared by the section so cues line up, unless one
    long chord line would push a short line's cue far away."""
    lens = [len(song.nline(l.get("chords", ""))) for l in sec["lines"] if l.get("lyric") is None]
    col = max(lens or [0]) + 3
    if ln is not None:
        own = len(song.nline(ln.get("chords", ""))) + 3
        if col - own > 8:
            return own
    return col


def sec_height(sec: dict, fs: float) -> float:
    h = fs * 1.9
    for ln in sec["lines"]:
        h += fs * (2.35 if ln.get("lyric") is not None else 1.45)
    return h + fs * 0.6


def col_fits(song, col, fs, avail_h, width) -> bool:
    if sum(sec_height(sec, fs) for sec in col) > avail_h:
        return False
    for sec in col:
        if F.width("[" + section_label(sec, song.L) + "]", "Sans-B", fs) > width:
            return False
        for ln in sec["lines"]:
            if line_width(song, sec, ln, fs) > width:
                return False
    return True


def layout(song: Song, avail_h: float) -> tuple[list[list[dict]], float]:
    s = song.s
    full = W - 2 * M
    half = (full - GAP) / 2
    steps = [MAX_FS - 0.25 * i for i in range(int((MAX_FS - MIN_FS) / 0.25) + 1)]
    if "columns" in s:
        cols = s["columns"]
        width = full if len(cols) == 1 else half
        for fs in steps:
            if all(col_fits(song, col, fs, avail_h, width) for col in cols):
                return cols, fs
        raise FitError("page 1 does not fit even at the minimum font size")
    secs = s["sections"]
    for fs in steps:
        # 1) one column while the text stays big
        if fs >= ONE_COL_MIN_FS and col_fits(song, secs, fs, avail_h, full):
            return [secs], fs
        # 2) two columns, preferring a cut between sections, else inside one
        for left, right in two_column_splits(song, secs, fs):
            if col_fits(song, left, fs, avail_h, half) and col_fits(song, right, fs, avail_h, half):
                return [left, right], fs
    # 3) last resort: one column with smaller text (very wide lines)
    for fs in steps:
        if fs < ONE_COL_MIN_FS and col_fits(song, secs, fs, avail_h, full):
            return [secs], fs
    raise FitError(
        "page 1 does not fit even in two columns at the minimum font size: "
        "shorten repeated sections (e.g. 'Chorus (x2)' or '(same as verse 1)')")


def two_column_splits(song: Song, secs: list[dict], fs: float):
    """Ways to split the sections in two columns, most balanced first.
    Cuts between sections come first; a cut inside a section repeats its
    label with '(cont.)' at the top of the second column."""
    between, inside = [], []
    for k in range(len(secs)):
        if k > 0:
            left, right = secs[:k], secs[k:]
            between.append((left, right))
        lines = secs[k]["lines"]
        for j in range(1, len(lines)):
            first = {**secs[k], "lines": lines[:j]}
            rest = {**secs[k], "lines": lines[j:], "section": section_label(secs[k], song.L) + " " + song.L["continued"]}
            rest.pop("type", None)
            inside.append((secs[:k] + [first], [rest] + secs[k + 1:]))

    def balance(split):
        return max(sum(sec_height(x, fs) for x in split[0]), sum(sec_height(x, fs) for x in split[1]))
    yield from sorted(between, key=balance)
    yield from sorted(inside, key=balance)


def draw_column(c, song: Song, col, x, y, fs):
    for sec in col:
        y -= fs * 1.3
        F.draw(c, x, y, "[" + section_label(sec, song.L) + "]", "Sans-B", fs)
        y -= fs * 0.6
        cw = F.width("M", "Mono-B", fs)
        for ln in sec["lines"]:
            if ln.get("lyric") is not None:
                y -= fs * 1.15
                for dx, t in place_chords(song, ln.get("chords", ""), ln["lyric"], fs):
                    F.draw(c, x + dx, y, t, "Mono-B", fs)
                y -= fs * 1.2
                F.draw(c, x, y, ln["lyric"], "Mono", fs)
                continue
            y -= fs * 1.45
            F.draw(c, x, y, song.nline(ln.get("chords", "")), "Mono-B", fs)
            if ln.get("cue"):
                F.draw(c, x + cue_col(song, sec, ln) * cw, y, ln["cue"], "Mono-I", fs * 0.92)
        y -= fs * 0.6
    return y


def page1(c, song: Song, rep: Report, page_no=None):
    y_top = header(c, song)
    notes = song.s.get("notes", [])
    notes_h = block_height(notes, W - 2 * M, 7) if notes else 0
    bottom = M + notes_h + (10 if notes else 0)
    cols, fs = layout(song, y_top - bottom)
    rep.font_size, rep.columns = fs, len(cols)
    colw = (W - 2 * M - GAP) / 2 if len(cols) == 2 else W - 2 * M
    for i, col in enumerate(cols):
        draw_column(c, song, col, M + i * (colw + GAP), y_top, fs)
    if len(cols) == 2:
        c.setLineWidth(0.3)
        xm = M + colw + GAP / 2
        c.line(xm, y_top - 4, xm, bottom + 4)
    if notes:
        c.setLineWidth(0.5)
        c.line(M, M + notes_h + 6, W - M, M + notes_h + 6)
        draw_block(c, notes, M, M + notes_h - 2, W - 2 * M, 7)
    page_number(c, page_no)


def page_number(c, page_no):
    if page_no is not None:
        F.draw(c, W / 2, 0.9 * cm, str(page_no), "Sans", 8, align="center")


# ------------------------------------------------------------------ page 2
DIAG_W, DIAG_H = 2.6 * cm, 2.9 * cm


def chord_diagram(c, song: Song, ch: dict, x: float, y: float):
    """(x, y) = top-left corner of the diagram box."""
    w, h = DIAG_W, DIAG_H
    gx0 = x + 0.45 * cm
    gw = w - 0.75 * cm
    sx = gw / 5
    gy0 = y - 0.95 * cm
    nf = 4
    sy = (h - 1.35 * cm) / nf
    F.draw(c, gx0 + gw / 2, y - 0.3 * cm, song.n(ch["name"]) + (" *" if ch.get("easy") else ""), "Sans-B", 10, align="center")
    if "frets" not in ch:
        c.setLineWidth(0.5)
        c.setDash(2, 2)
        c.rect(gx0, gy0 - nf * sy, gw, nf * sy)
        c.setDash()
        for i, ln in enumerate(wrap(song.L["no_shape"], "Sans-I", 6.5, gw - 4)):
            F.draw(c, gx0 + gw / 2, gy0 - nf * sy / 2 - i * 8, ln, "Sans-I", 6.5, align="center")
        return
    frets = ch["frets"]
    fingers = ch.get("fingers") or [0] * 6
    played = [f for f in frets if f > 0]
    base = min(played) if played and max(played) > 4 else 1
    c.setLineWidth(0.6)
    for i in range(6):
        c.line(gx0 + i * sx, gy0, gx0 + i * sx, gy0 - nf * sy)
    for j in range(nf + 1):
        c.setLineWidth(2.2 if (j == 0 and base == 1) else 0.6)
        c.line(gx0, gy0 - j * sy, gx0 + gw, gy0 - j * sy)
    if base > 1:
        F.draw(c, gx0 - 3, gy0 - sy * 0.65, str(base), "Sans", 7.5, align="right")
    if ch.get("barre"):
        fr, s1, s2 = ch["barre"]
        yy = gy0 - (fr - base + 0.5) * sy
        c.setLineWidth(sy * 0.55)
        c.setLineCap(1)
        c.line(gx0 + (s1 - 1) * sx, yy, gx0 + (s2 - 1) * sx, yy)
        c.setLineCap(0)
    for i, f in enumerate(frets):
        xx = gx0 + i * sx
        if f < 0:
            F.draw(c, xx, gy0 + 3, "x", "Sans", 8, align="center")
        elif f == 0:
            c.setLineWidth(0.7)
            c.circle(xx, gy0 + 5.5, 2.6, stroke=1, fill=0)
        else:
            yy = gy0 - (f - base + 0.5) * sy
            c.circle(xx, yy, sx * 0.36, stroke=0, fill=1)
            d = fingers[i] if i < len(fingers) else 0
            if d:
                c.setFillGray(1)
                F.draw(c, xx, yy - 2.3, "T" if d == 5 else str(d), "Sans-B", 6.5, align="center")
                c.setFillGray(0)
    strings = "EADGHe" if song.notation == "german" else "EADGBe"
    for i, n in enumerate(strings):
        F.draw(c, gx0 + i * sx, gy0 - nf * sy - 8, n, "Sans", 6)


def page2(c, song: Song, rep: Report, page_no=None):
    s, L = song.s, song.L
    y = H - M
    title = L["page2_title"].format(title=s["title"])
    tw = F.width(title, "Sans-B", 14)
    aw = F.width(s["artist"], "Sans", 9)
    if tw + aw + 14 <= W - 2 * M:
        F.draw(c, M, y - 12, title, "Sans-B", 14)
        F.draw(c, W - M, y - 12, s["artist"], "Sans", 9, align="right")
    else:
        size = max(9.0, min(14.0, 14 * (W - 2 * M) / max(tw, 1)))
        F.draw(c, M, y - 12, wrap(title, "Sans-B", size, W - 2 * M)[0], "Sans-B", size)
    y -= 20
    c.setLineWidth(1)
    c.line(M, y, W - M, y)
    y -= 12
    shapes, missing = resolve_shapes(s)
    note = [s.get("chord_shapes_note") or L["chord_shapes_note"]]
    if any(sh.get("easy") for sh in shapes):
        note.append(L["easy_shape_note"])
    y = draw_block(c, note, M, y, W - 2 * M, 8, "Sans-I") + 6
    rep.missing_shapes = missing
    per_row = 5 if len(shapes) <= 10 else 6
    bw = (W - 2 * M) / per_row
    bh = 3.3 * cm
    for k, ch in enumerate(shapes):
        r, col = divmod(k, per_row)
        chord_diagram(c, song, ch, M + col * bw + (bw - DIAG_W) / 2, y - r * bh)
    y -= ((len(shapes) + per_row - 1) // per_row) * bh + 4
    c.setLineWidth(0.5)
    c.line(M, y, W - M, y)
    y -= 16

    # footer (sources) first, so tabs know how much room they have
    src = [L["sources"] + ":"] + ["• " + f for f in s.get("sources", [])] + [L["personal_use"]]
    foot_h = block_height(src, W - 2 * M, 6.5, lead=1.2)
    legend = [L["tab_label"] + ": " + (s.get("tab_legend") or L["tab_legend"])] if s.get("tabs") else []
    tabs = s.get("tabs", [])

    def tabs_height(fs):
        h = 0
        for t in tabs:
            h += 11 + block_height([t.get("status", "")], W - 2 * M, 7.8, "Sans-I") + len(t["lines"]) * fs * 1.18 + 10
        return h + (block_height(legend, W - 2 * M, 7.8) if legend else 0)

    def tabs_wide(fs):
        return max([F.width(ln, "Mono", fs) for t in tabs for ln in t["lines"]] or [0])

    fs = 9.5
    room = y - (M + foot_h + 8)
    while fs > 6.0 and (tabs_height(fs) > room or tabs_wide(fs) > W - 2 * M):
        fs -= 0.25
    if tabs and (tabs_height(fs) > room or tabs_wide(fs) > W - 2 * M):
        raise FitError("page 2: the tabs do not fit; keep only the main riffs and mark the rest as 'see source'")
    rep.tab_font_size = fs if tabs else 0
    for t in tabs:
        F.draw(c, M, y, t["title"], "Sans-B", 10.5)
        y -= 11
        y = draw_block(c, [t.get("status", "")], M, y, W - 2 * M, 7.8, "Sans-I")
        for ln in t["lines"]:
            F.draw(c, M, y - 2, ln, "Mono", fs)
            y -= fs * 1.18
        y -= 10
    if legend:
        draw_block(c, legend, M, y, W - 2 * M, 7.8)
    c.setLineWidth(0.5)
    c.line(M, M + foot_h + 4, W - M, M + foot_h + 4)
    draw_block(c, src, M, M + foot_h - 6, W - 2 * M, 6.5, lead=1.2)
    page_number(c, page_no)


# ------------------------------------------------------------------ public
def all_text(s: dict) -> str:
    parts = []

    def walk(v):
        if isinstance(v, str):
            parts.append(v)
        elif isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
    walk(s)
    return "\n".join(parts)


def draw_song(c, s: dict, lang=None, notation=None, first_page_no=None) -> Report:
    s = normalize(s)
    song = Song(s, lang, notation)
    rep = Report(file=output_name(s))
    bad = F.unsupported(all_text(s))
    if bad:
        rep.unsupported_chars = sorted(bad)
        rep.warnings.append("no installed font can draw: " + "".join(sorted(bad))
                            + " (set CHORDBINDER_FONT to a TrueType font that covers them)")
    page1(c, song, rep, first_page_no)
    c.showPage()
    page2(c, song, rep, first_page_no + 1 if first_page_no else None)
    c.showPage()
    if rep.missing_shapes:
        rep.warnings.append("chords without a diagram (add them to chord_shapes): " + ", ".join(rep.missing_shapes))
    has_chords = bool(all_chords(s)) or any(
        "[" in (ln.get("chordpro") or "") for sec in iter_sections(s) for ln in sec["lines"])
    if not has_chords:
        rep.warnings.append("page 1 has no chords: the sheet is empty (add verified chords before printing)")
    return rep


def render(s: dict, out_path: str, lang=None, notation=None) -> Report:
    F.register()
    c = canvas.Canvas(out_path, pagesize=A4)
    c.setTitle(f"{s['artist']} - {s['title']}")
    c.setAuthor("chordbinder")
    rep = draw_song(c, s, lang, notation)
    c.save()
    rep.file = out_path
    return rep
