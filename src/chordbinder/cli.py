"""Command line interface (interactive and non-interactive).

    chordbinder search "Wonderwall"                 # numbered list of versions
    chordbinder make "Wonderwall" --choice 1 --level principiante --notation Do
    chordbinder make "Amazing Grace" --artist "John Newton" --file examples/amazing-grace.cho --offline
    chordbinder render song.json --notation H
    chordbinder parse my-sheet.txt -o song.json
    chordbinder sources | doctor

Exit codes: 0 ok · 2 error · 3 the user must choose a version (list printed)
· 4 no source returned chords.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import re
import sys
from pathlib import Path

from . import __version__
from .i18n import DEFAULT_NOTATION, labels
from .models import Song
from .music.chords import key_prefers_flats, transpose, transpose_key
from .music.chordsheet import parse_text
from .music.crosscheck import crosscheck
from .music.levels import adapt, normalize_level
from .music.notation import normalize_notation
from .pdf import render_pdf
from .pipeline import NoChordsFound, Request, make_song
from .search.disambiguation import format_choices
from .search.engine import find_versions
from .sources import REGISTRY

EXIT_OK, EXIT_ERROR, EXIT_CHOOSE, EXIT_NO_CHORDS = 0, 2, 3, 4

PROMPTS = {
    "es": {"choose": "Hay varias canciones o versiones con ese nombre. ¿Cuál querés? [1-{n}]: ",
           "level": "Nivel: 1) Principiante  2) Intermedio  3) Avanzado [2]: ",
           "notation": "Notación: 1) Do (Do Re Mi)  2) C (C D E)  3) H (alemana) [{d}]: "},
    "en": {"choose": "Several songs or versions share that title. Which one? [1-{n}]: ",
           "level": "Level: 1) Beginner  2) Intermediate  3) Advanced [2]: ",
           "notation": "Notation: 1) Do (Do Re Mi)  2) C (C D E)  3) H (German) [{d}]: "},
}


def _p(lang: str) -> dict:
    return PROMPTS.get(lang, PROMPTS["en"])


def _interactive(args) -> bool:
    return sys.stdin.isatty() and not getattr(args, "yes", False) and not getattr(args, "json", False)


def _ask(prompt: str, valid: dict[str, str], default: str) -> str:
    while True:
        ans = input(prompt).strip().lower() or default
        if ans in valid:
            return valid[ans]
        print("?")


def _safe_name(text: str) -> str:
    return re.sub(r'[\\/:*?"<>|]+', "", text).strip() or "song"


def _default_out(song: Song) -> Path:
    L = labels(song.lang)
    lvl = L["levels"].get(song.level, song.level)
    return Path("songbook") / f"{_safe_name(song.artist)} - {_safe_name(song.title)} ({lvl}).pdf"


def _transpose_song(song: Song, semitones: int) -> Song:
    if not semitones:
        return song
    new_key = transpose_key(song.key, semitones) if song.key else None
    flats = key_prefers_flats(new_key)
    for s in song.sections:
        s.lines = [type(ln)(ln.lyric, [(c, transpose(ch, semitones, flats)) for c, ch in ln.chords])
                   for ln in s.lines]
    if song.key:
        song.notes.append(f"@transposed:{song.key}|{new_key}")
        song.key = new_key
    if song.tabs:
        song.notes.append("@tabs_not_transposed")
    return song


def _emit(args, data: dict, text: str | None = None) -> None:
    if getattr(args, "json", False) or text is None:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print(text)


# ----------------------------------------------------------------- search
def cmd_search(args) -> int:
    choices, must, attempts = find_versions(args.title, args.artist or "")
    data = {"title": args.title, "artist": args.artist, "needs_choice": must,
            "choices": [c.to_dict() for c in choices], "attempts": [a.__dict__ for a in attempts]}
    if not choices:
        why = "; ".join(f"{a.source}: {a.status} {a.detail}" for a in attempts if a.status != "ok")
        _emit(args, data, "No se encontraron grabaciones" + (f" ({why})" if why else "")
              + ". Indicá el artista con --artist.")
        return EXIT_ERROR
    _emit(args, data, format_choices(choices, args.lang))
    return EXIT_OK


# ------------------------------------------------------------------- make
def _progress(ev: dict) -> None:
    """Search-agent steps on stderr, so a person (or Claude) sees it keep looking."""
    t = ev.get("type")
    if t == "try":
        print(f"  … {ev['label']}: {ev['title']} / {ev['artist']}", file=sys.stderr)
    elif t == "miss":
        print(f"    ✗ {ev['label']}: {ev['status']}", file=sys.stderr)
    elif t == "hit":
        print(f"    ✔ {ev['label']}" + ("" if ev.get("chords") else " (lyrics)"), file=sys.stderr)
    elif t == "stage":
        print("  not found yet: trying other spellings of the title and artist…", file=sys.stderr)


def cmd_make(args) -> int:
    lang = args.lang
    title, artist, album, year = args.title, args.artist or "", "", ""
    need_lookup = not args.offline and (not artist or args.choice)
    if need_lookup:
        choices, must, attempts = find_versions(title, artist)
        if choices and (must or args.choice):
            if args.choice:
                if not 1 <= args.choice <= len(choices):
                    print(f"--choice must be between 1 and {len(choices)}", file=sys.stderr)
                    return EXIT_ERROR
                picked = choices[args.choice - 1]
            elif _interactive(args):
                print(format_choices(choices, lang))
                n = _ask(_p(lang)["choose"].format(n=len(choices)),
                         {str(i): str(i) for i in range(1, len(choices) + 1)}, "1")
                picked = choices[int(n) - 1]
            else:
                _emit(args, {"needs_choice": True, "choices": [c.to_dict() for c in choices]},
                      format_choices(choices, lang) + "\n\n→ volvé a ejecutar con --choice N")
                return EXIT_CHOOSE
            c = picked.candidate
            title, artist, album, year = c.title, c.artist, c.album, c.year
        elif choices:
            c = choices[0].candidate
            title, artist, album, year = c.title, c.artist, c.album, c.year
        elif not artist:
            print("No pude identificar el tema (¿sin conexión?). Indicá el artista con --artist.",
                  file=sys.stderr)
            return EXIT_ERROR
    if not artist:
        artist = "?"

    level = args.level
    if level is None and _interactive(args):
        level = _ask(_p(lang)["level"], {"1": "beginner", "2": "intermediate", "3": "advanced"}, "2")
    level = normalize_level(level)
    notation = args.notation
    default_n = DEFAULT_NOTATION.get(lang, "C")
    if notation is None and _interactive(args):
        notation = _ask(_p(lang)["notation"].format(d={"Do": 1, "C": 2, "H": 3}[default_n]),
                        {"1": "Do", "2": "C", "3": "H"}, str({"Do": 1, "C": 2, "H": 3}[default_n]))
    req = Request(title=title, artist=artist, level=level, notation=notation, lang=lang,
                  files=args.file or [], urls=args.url or [], web=not args.offline,
                  album=album, year=year)
    if args.sources:
        names = tuple(x.strip() for x in args.sources.split(","))
        req.chord_sources = tuple(n for n in names if n in REGISTRY and REGISTRY[n].kind == "chords")
        req.lyric_sources = tuple(n for n in names if n in REGISTRY and REGISTRY[n].kind == "lyrics")
    try:
        song, report = make_song(req, on_event=_progress)
    except NoChordsFound as e:
        _emit(args, {"ok": False, "error": "no_chords", "attempts": e.result.report()},
              "Ninguna fuente devolvió acordes para este tema:\n"
              + "\n".join(f"  - {a.source}: {a.status} {a.detail}" for a in e.result.attempts)
              + "\nProbá con --url <página de acordes> o --file <archivo de texto/ChordPro>.")
        return EXIT_NO_CHORDS
    song = _transpose_song(song, args.transpose or 0)
    return _finish(args, song, report)


def _finish(args, song: Song, report: dict) -> int:
    out = Path(args.output) if args.output else _default_out(song)
    out.parent.mkdir(parents=True, exist_ok=True)
    fit = render_pdf(song, str(out))
    full = report.pop("full_song", None)
    if args.save_json:
        Path(args.save_json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.save_json).write_text(json.dumps(full or song.to_dict(), ensure_ascii=False, indent=1),
                                        encoding="utf-8")
    data = {"ok": True, "pdf": str(out), "pages": fit.pages, "title": song.title, "artist": song.artist,
            "key": song.key, "capo": song.capo, "level": song.level, "notation": song.notation,
            "chords": song.chords_used(), "layout": fit.__dict__, "notes": song.notes, **report}
    text = (f"✔ PDF listo: {out} ({fit.pages} páginas A4)\n"
            f"  {song.title} — {song.artist} · tonalidad {song.key or '?'}"
            + (f" · cejilla {song.capo}" if song.capo else "")
            + f" · nivel {song.level} · notación {song.notation}")
    _emit(args, data, text)
    return EXIT_OK


# ----------------------------------------------------------------- render
def cmd_render(args) -> int:
    song = Song.from_dict(json.loads(Path(args.song).read_text(encoding="utf-8")))
    if args.lang:
        song.lang = args.lang
    if args.notation:
        song.notation = normalize_notation(args.notation)
    # saved songs keep the full (unsimplified) chords: adapt to the level now
    song = adapt(song, normalize_level(args.level or song.level))
    song = _transpose_song(song, args.transpose or 0)
    return _finish(args, song, {})


def cmd_parse(args) -> int:
    text = Path(args.file).read_text(encoding="utf-8", errors="replace")
    sheet = parse_text(text, title=args.title or "", artist=args.artist or "", source=Path(args.file).name)
    cc = crosscheck([sheet], title=args.title or sheet.title or Path(args.file).stem,
                    artist=args.artist or sheet.artist or "?")
    song = cc.song
    song.lang = args.lang
    song.notation = normalize_notation(args.notation, DEFAULT_NOTATION.get(args.lang, "C"))
    song.level = normalize_level(args.level)
    data = json.dumps(song.to_dict(), ensure_ascii=False, indent=1)
    if args.output:
        Path(args.output).write_text(data, encoding="utf-8")
        print(args.output)
    else:
        print(data)
    return EXIT_OK


def cmd_sources(args) -> int:
    rows = [{"name": n, "kind": c.kind, "homepage": c.homepage, "terms": c.terms} for n, c in REGISTRY.items()]
    rows += [{"name": "file", "kind": "chords", "homepage": "", "terms": "--file: your own text/ChordPro file"},
             {"name": "web", "kind": "chords", "homepage": "", "terms": "--url: any chord page you choose"}]
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    else:
        for r in rows:
            print(f"{r['name']:<12} {r['kind']:<9} {r['homepage']:<32} {r['terms']}")
    return EXIT_OK


def cmd_web(args) -> int:
    from .web import serve
    serve(args.port, browser=not args.no_browser)
    return EXIT_OK


def cmd_doctor(args) -> int:
    import importlib

    from .pdf.fonts import fonts
    ok = True
    for mod in ("httpx", "bs4", "rapidfuzz", "reportlab"):
        try:
            m = importlib.import_module(mod)
            print(f"✔ {mod} {getattr(m, '__version__', '')}")
        except ImportError:
            ok = False
            print(f"✘ {mod} missing → pip install chordbinder")
    f = fonts()
    print(f"✔ fonts: {f.sans}" + ("" if f.unicode else " (Latin-1 only: install DejaVu or Noto fonts)"))
    if args.network:
        from .sources.base import HttpClient
        http = HttpClient(retries=0, respect_robots=False)
        for name, cls in REGISTRY.items():
            url = cls.homepage or ""
            try:
                http.get(url)
                print(f"✔ {name}: reachable")
            except Exception as e:  # noqa: BLE001
                print(f"✘ {name}: {e}")
    return EXIT_OK if ok else EXIT_ERROR


# ------------------------------------------------------------------- main
def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="chordbinder", description="Two-page A4 guitar sheets (chords + tabs).")
    ap.add_argument("--version", action="version", version=f"chordbinder {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p, out=True):
        p.add_argument("--lang", default="es", help="Language of the PDF labels (es, en, pt, fr, it, de).")
        p.add_argument("--notation", help="C, Do or H (default: Do for es/pt/it/fr, H for de, else C).")
        p.add_argument("--level", help="principiante | intermedio | avanzado (beginner/intermediate/advanced).")
        p.add_argument("--json", action="store_true", help="Machine-readable output (for agents).")
        if out:
            p.add_argument("-o", "--output", help="PDF path (default: songbook/<Artist> - <Title> (<level>).pdf)")
            p.add_argument("--save-json", help="Also save the cross-checked song as JSON.")
            p.add_argument("--transpose", type=int, default=0, help="Transpose by N semitones.")

    p = sub.add_parser("search", help="List the songs/versions that match a title.")
    p.add_argument("title")
    p.add_argument("--artist")
    p.add_argument("--lang", default="es")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_search)

    p = sub.add_parser("make", help="Find, cross-check and print a song (2-page A4 PDF).")
    p.add_argument("title")
    p.add_argument("--artist")
    p.add_argument("--choice", type=int, help="Number from the `search` list.")
    p.add_argument("--file", action="append", help="Your own chord sheet (text or ChordPro). Repeatable.")
    p.add_argument("--url", action="append", help="A chord page to read. Repeatable.")
    p.add_argument("--sources", help="Comma-separated online sources (default: all; see `sources`).")
    p.add_argument("--offline", action="store_true", help="Use only --file sources, no internet.")
    p.add_argument("-y", "--yes", action="store_true", help="Never ask questions (use defaults).")
    common(p)
    p.set_defaults(fn=cmd_make)

    p = sub.add_parser("render", help="Print a saved song JSON (re-level, re-notate, transpose).")
    p.add_argument("song")
    common(p)
    p.set_defaults(fn=cmd_render, lang=None)

    p = sub.add_parser("parse", help="Convert a text/ChordPro sheet into song JSON.")
    p.add_argument("file")
    p.add_argument("--title")
    p.add_argument("--artist")
    p.add_argument("--lang", default="es")
    p.add_argument("--notation")
    p.add_argument("--level", default="intermediate")
    p.add_argument("-o", "--output")
    p.set_defaults(fn=cmd_parse)

    p = sub.add_parser("sources", help="List the available sources and their terms.")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_sources)

    p = sub.add_parser("web", help="Open the ChordBinder app in Chrome (local, http://localhost:8765).")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--no-browser", action="store_true", help="Don't open the browser automatically.")
    p.set_defaults(fn=cmd_web)

    p = sub.add_parser("doctor", help="Check dependencies, fonts and (optionally) network access.")
    p.add_argument("--network", action="store_true")
    p.set_defaults(fn=cmd_doctor)
    return ap


def _utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            with contextlib.suppress(ValueError, OSError):
                stream.reconfigure(encoding="utf-8", errors="replace")


def main(argv: list[str] | None = None) -> int:
    _utf8()
    args = build_parser().parse_args(argv)
    try:
        return args.fn(args)
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return EXIT_ERROR
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
