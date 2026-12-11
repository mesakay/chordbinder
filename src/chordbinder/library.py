"""Working with a folder of songs: validation, index.md, full songbook PDF,
and migration of the old Spanish-keyed template files."""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

from jsonschema import Draft202012Validator
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from . import fonts as F
from . import i18n
from .render import M, W, H, draw_song, output_name, Song

SCHEMA_PATH = Path(__file__).parent / "schema" / "song.schema.json"


def load(path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save(song: dict, path) -> None:
    Path(path).write_text(json.dumps(song, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def validate(song: dict) -> list[str]:
    v = Draft202012Validator(json.loads(SCHEMA_PATH.read_text(encoding="utf-8")))
    return [f"{'/'.join(map(str, e.absolute_path)) or '(root)'}: {e.message}"
            for e in sorted(v.iter_errors(song), key=lambda e: list(e.absolute_path))]


def song_files(folder) -> list[Path]:
    return sorted(Path(folder).glob("*.json"))


def display_key(s: dict, lang: str, notation: str | None = None) -> str:
    """Key for indexes: the 'key' field, or a header row labelled like a key."""
    if s.get("key"):
        k = Song(s, lang, notation).n(s["key"])
        return k + (f" (capo {s['capo']})" if s.get("capo") else "")
    for label, value in s.get("meta", []):
        if any(w in label.lower() for w in ("tonalidad", "key", "tom", "tonalit", "tonart")):
            return re.sub(r"\s*\[\d+\]", "", value)
    return ""


def sort_key(s: dict):
    return (s["artist"].casefold(), s["title"].casefold())


# ------------------------------------------------------------------ index.md
def index_md(songs: list[dict], lang: str) -> str:
    L = i18n.labels(lang)
    rows = [f"# {L['songbook_index']} – {L['songbook_title']}", "",
            f"| {L['col_title']} | {L['col_artist']} | {L['col_key']} | {L['col_difficulty']} | {L['col_added']} |",
            "|---|---|---|---|---|"]
    for s in sorted(songs, key=sort_key):
        key = display_key(s, lang)
        diff = L["difficulty"].get(s.get("difficulty", ""), s.get("difficulty", ""))
        rows.append(f"| {s['title']} | {s['artist']} | {key} | {diff} | {s.get('added', '')} |")
    return "\n".join(rows) + "\n"


# ------------------------------------------------------------------ songbook
def songbook(songs: list[dict], out_path, lang: str, notation: str | None = None) -> list:
    """One PDF: index page(s) first, then every song (2 pages each), sorted
    by artist. Page numbers at the bottom."""
    F.register()
    L = i18n.labels(lang)
    songs = sorted(songs, key=sort_key)
    per_page = 38
    index_pages = max(1, -(-len(songs) // per_page))
    c = canvas.Canvas(str(out_path), pagesize=A4)
    c.setTitle(L["songbook_title"])
    first = index_pages + 1
    for p in range(index_pages):
        y = H - M
        F.draw(c, M, y - 20, L["songbook_title"], "Sans-B", 24)
        F.draw(c, M, y - 40, L["songbook_index"], "Sans", 13)
        y -= 62
        F.draw(c, M, y, L["col_artist"], "Sans-B", 9)
        F.draw(c, M + 6.2 * 28.35, y, L["col_title"], "Sans-B", 9)
        F.draw(c, W - M - 4.6 * 28.35, y, L["col_key"], "Sans-B", 9)
        F.draw(c, W - M, y, L["col_page"], "Sans-B", 9, align="right")
        c.setLineWidth(0.5)
        c.line(M, y - 4, W - M, y - 4)
        y -= 17
        for i, s in enumerate(songs[p * per_page:(p + 1) * per_page]):
            n = p * per_page + i
            F.draw(c, M, y, s["artist"][:34], "Sans", 9.5)
            F.draw(c, M + 6.2 * 28.35, y, s["title"][:36], "Sans", 9.5)
            k = display_key(s, lang, notation)
            while k and F.width(k, "Sans", 9.5) > 3.6 * 28.35:
                k = k[:-2] + "…"
            F.draw(c, W - M - 4.6 * 28.35, y, k, "Sans", 9.5)
            F.draw(c, W - M, y, str(first + 2 * n), "Sans", 9.5, align="right")
            y -= 17
        c.showPage()
    reports = []
    for n, s in enumerate(songs):
        reports.append(draw_song(c, s, lang, notation, first_page_no=first + 2 * n))
    c.save()
    return reports


# ------------------------------------------------------------------ migrate
def migrate_legacy(old: dict, lang: str = "es") -> dict:
    """Old template (titulo, artista, columnas...) -> schema v1."""
    def line(l):
        out = {"chords": l.get("acordes", "")}
        if l.get("letra") is not None:
            out["lyric"] = l["letra"]
        elif l.get("texto"):
            out["cue"] = l["texto"]
        return out

    def sec(x):
        return {"section": x["seccion"], "lines": [line(l) for l in x["lineas"]]}

    new = {"schema_version": 1, "lang": lang, "title": old["titulo"], "artist": old["artista"]}
    if old.get("album"):
        new["album"] = old["album"]
    if old.get("archivo"):
        new["file"] = old["archivo"]
    if old.get("meta"):
        new["meta"] = [list(m) for m in old["meta"]]
    if old.get("rasgueo"):
        r = old["rasgueo"]
        new["strum"] = {"count": r["conteo"], "strokes": r["golpes"]}
        if r.get("nota"):
            new["strum"]["note"] = r["nota"]
    new["columns"] = [[sec(x) for x in col] for col in old["columnas"]]
    if old.get("notas"):
        new["notes"] = old["notas"]
    if old.get("acordes"):
        shapes = []
        for a in old["acordes"]:
            sh = {"name": a["nombre"], "frets": a["trastes"]}
            if a.get("dedos"):
                sh["fingers"] = a["dedos"]
            if a.get("cejilla"):
                sh["barre"] = a["cejilla"]
            shapes.append(sh)
        new["chord_shapes"] = shapes
    if old.get("diagramas_nota"):
        new["chord_shapes_note"] = old["diagramas_nota"]
    if old.get("tablaturas"):
        new["tabs"] = [{"title": t["titulo"], "status": t["estado"], "lines": t["lineas"]} for t in old["tablaturas"]]
    if old.get("leyenda_tab"):
        new["tab_legend"] = old["leyenda_tab"]
    if old.get("fuentes"):
        new["sources"] = old["fuentes"]
    return new


def scaffold(artist: str, title: str, lang: str, level: str = "intermediate") -> dict:
    """Empty song file for the agent to fill."""
    return {
        "schema_version": 1, "lang": i18n.normalize(lang), "title": title, "artist": artist,
        "version": "", "key": "", "capo": 0, "tuning": "standard", "tempo": "",
        "level": level, "difficulty": level, "added": date.today().isoformat(),
        "sections": [{"type": "intro", "lines": [{"chords": "", "cue": ""}]}],
        "notes": [], "tabs": [], "sources": [],
    }
