"""Command line: `chordbinder <command>` (or `python -m chordbinder <command>`)."""
from __future__ import annotations

import argparse
import io
import json
import sys
from dataclasses import asdict
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from . import chords as C
from . import library as lib
from . import render as R

WORKSPACE = Path("my-songbook")


def config() -> dict:
    """Optional user settings in my-songbook/config.json:
    {"lang": "es", "notation": "american", "level": "intermediate", "output_dir": "C:/Users/me/songbook"}"""
    p = WORKSPACE / "config.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _out_dir(args) -> Path:
    d = Path(args.out or config().get("output_dir") or WORKSPACE / "pdf")
    d.mkdir(parents=True, exist_ok=True)
    return d


def _load_checked(path) -> dict:
    s = lib.load(path)
    errs = lib.validate(s)
    if errs:
        raise SystemExit(f"{path}: invalid song file\n  " + "\n  ".join(errs))
    return s


def _apply_transpose(s, args):
    if getattr(args, "to_key", None) or getattr(args, "semitones", None):
        return R.transpose_song(s, semitones=args.semitones, to_key=args.to_key)
    return s


def _print_report(rep):
    d = asdict(rep)
    print(json.dumps(d, ensure_ascii=False))
    return 1 if d["warnings"] else 0


def cmd_build(args):
    status = 0
    for path in args.songs:
        s = _apply_transpose(_load_checked(path), args)
        out = _out_dir(args) / R.output_name(s)
        try:
            rep = R.render(s, str(out), args.lang or config().get("lang"), args.notation or config().get("notation"))
        except R.FitError as e:
            print(f"{path}: {e}", file=sys.stderr)
            status = 2
            continue
        status = max(status, _print_report(rep))
        if args.png:
            preview(out, Path(args.png))
    return status


def cmd_check(args):
    s = _load_checked(args.song)
    s = _apply_transpose(s, args)
    c = canvas.Canvas(io.BytesIO(), pagesize=A4)
    try:
        R.F.register()
        rep = R.draw_song(c, s, args.lang or config().get("lang"), args.notation or config().get("notation"))
    except R.FitError as e:
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
        return 2
    d = asdict(rep)
    d["ok"] = not d["warnings"]
    print(json.dumps(d, ensure_ascii=False))
    return 0 if d["ok"] else 1


def cmd_transpose(args):
    s = R.transpose_song(_load_checked(args.song), semitones=args.semitones, to_key=args.to_key)
    lib.save(s, args.output)
    used = R.all_chords(s)
    hard = [c for c in used if C.difficulty(C.shape_for(c)) >= 2]
    print(json.dumps({"key": s.get("key"), "chords": used, "barre_or_unknown": hard,
                      "capo_suggestion": dict(zip(("capo", "shapes", "score"), C.suggest_capo(used)))},
                     ensure_ascii=False))
    return 0


def cmd_capo(args):
    song = _load_checked(args.song)
    level = args.level or song.get("level") or config().get("level") or "intermediate"
    used = R.all_chords(song)
    capo, shapes, score = C.suggest_capo(used, level=level)
    print(json.dumps({"chords": used, "capo": capo, "shapes": shapes, "score": score,
                      "level": level, "score_without_capo": sum(C.difficulty(C.shape_for(c, level)) for c in used)}, ensure_ascii=False))
    return 0


def _songs(folder):
    return [_load_checked(p) for p in lib.song_files(folder)]


def cmd_index(args):
    lang = args.lang or config().get("lang") or "en"
    text = lib.index_md(_songs(args.folder), lang)
    out = Path(args.output or Path(args.folder).parent / "index.md")
    out.write_text(text, encoding="utf-8")
    print(out)
    return 0


def cmd_songbook(args):
    lang = args.lang or config().get("lang") or "en"
    reps = lib.songbook(_songs(args.folder), args.output, lang, args.notation or config().get("notation"))
    print(json.dumps({"file": args.output, "songs": len(reps),
                      "warnings": [w for r in reps for w in r.warnings]}, ensure_ascii=False))
    return 0


def cmd_migrate(args):
    new = lib.migrate_legacy(lib.load(args.old), args.lang)
    errs = lib.validate(new)
    if errs:
        raise SystemExit("migration produced an invalid file:\n  " + "\n  ".join(errs))
    lib.save(new, args.output)
    print(args.output)
    return 0


def cmd_new(args):
    s = lib.scaffold(args.artist, args.title, args.lang, args.level)
    folder = Path(args.out or WORKSPACE / "songs")
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / (R.safe_filename(f"{args.artist} - {args.title}") + ".json")
    if out.exists():
        raise SystemExit(f"{out} already exists")
    lib.save(s, out)
    print(out)
    return 0


def preview(pdf: Path, folder: Path, scale: float = 1.4) -> list[Path]:
    """PNG of every page, so the agent (or you) can look at the result."""
    try:
        import pypdfium2 as pdfium
    except ImportError:
        raise SystemExit("preview needs: pip install pypdfium2")
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    doc = pdfium.PdfDocument(str(pdf))
    for i in range(len(doc)):
        p = folder / f"{pdf.stem}-p{i + 1}.png"
        doc[i].render(scale=scale).to_pil().save(p)
        out.append(p)
    print("\n".join(map(str, out)))
    return out


def cmd_preview(args):
    preview(Path(args.pdf), Path(args.out))
    return 0


def _utf8_console() -> None:
    """Windows consoles and pipes default to cp1252: reports with accents or
    non-Latin titles would crash or print garbage. Always write UTF-8."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure") and (stream.encoding or "").lower().replace("-", "") != "utf8":
            stream.reconfigure(encoding="utf-8", errors="replace")


def main(argv=None) -> int:
    _utf8_console()
    ap = argparse.ArgumentParser(prog="chordbinder", description="Two-page guitar song sheets (chords + tabs) as PDF.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def lang_opts(p):
        p.add_argument("--lang", help="PDF language (es, en, pt, fr, it, de...). Default: the song's 'lang'.")
        p.add_argument("--notation", choices=C.NOTATIONS, help="Chord names: american (C), latin (Do), german (H).")

    def tr_opts(p):
        g = p.add_mutually_exclusive_group()
        g.add_argument("--to-key", help="Transpose to this key (e.g. Am).")
        g.add_argument("--semitones", type=int, help="Transpose by N semitones (negative = down).")

    p = sub.add_parser("build", help="Render song JSON files to PDF.")
    p.add_argument("songs", nargs="+")
    p.add_argument("-o", "--out", help="Output folder. Default: config output_dir or my-songbook/pdf")
    p.add_argument("--png", help="Also write PNG previews of each page to this folder.")
    lang_opts(p)
    tr_opts(p)
    p.set_defaults(fn=cmd_build)

    p = sub.add_parser("check", help="Validate a song and check that page 1 fits one page.")
    p.add_argument("song")
    lang_opts(p)
    tr_opts(p)
    p.set_defaults(fn=cmd_check)

    p = sub.add_parser("transpose", help="Write a transposed copy of a song.")
    p.add_argument("song")
    p.add_argument("-o", "--output", required=True)
    tr_opts(p)
    p.set_defaults(fn=cmd_transpose)

    p = sub.add_parser("capo", help="Suggest the most comfortable capo position.")
    p.add_argument("song")
    p.add_argument("--level", choices=("beginner", "intermediate", "advanced"))
    p.set_defaults(fn=cmd_capo)

    p = sub.add_parser("index", help="Write index.md for a folder of songs.")
    p.add_argument("folder")
    p.add_argument("-o", "--output")
    p.add_argument("--lang")
    p.set_defaults(fn=cmd_index)

    p = sub.add_parser("songbook", help="One PDF with every song, sorted by artist, with an index.")
    p.add_argument("folder")
    p.add_argument("-o", "--output", required=True)
    lang_opts(p)
    p.set_defaults(fn=cmd_songbook)

    p = sub.add_parser("migrate", help="Convert an old-template song file to the current schema.")
    p.add_argument("old")
    p.add_argument("-o", "--output", required=True)
    p.add_argument("--lang", default="es")
    p.set_defaults(fn=cmd_migrate)

    p = sub.add_parser("new", help="Create an empty song file to fill in.")
    p.add_argument("artist")
    p.add_argument("title")
    p.add_argument("--lang", default="en")
    p.add_argument("--level", choices=("beginner", "intermediate", "advanced"), default="intermediate")
    p.add_argument("-o", "--out")
    p.set_defaults(fn=cmd_new)

    p = sub.add_parser("preview", help="PNG of every page of a PDF.")
    p.add_argument("pdf")
    p.add_argument("-o", "--out", default="my-songbook/preview")
    p.set_defaults(fn=cmd_preview)

    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
