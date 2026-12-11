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
from . import lyrics as LY

WORKSPACE = Path("my-songbook")


def normalize_notation(value: str | None) -> str | None:
    """Accept both technical notation names and the musician-facing C/Do/H labels."""
    if value is None:
        return None
    aliases = {
        "american": "american", "c": "american", "c d e": "american", "c/d/e": "american",
        "latin": "latin", "do": "latin", "do re mi": "latin", "do/re/mi": "latin",
        "german": "german", "h": "german",
    }
    key = value.strip().casefold()
    if key not in aliases:
        raise argparse.ArgumentTypeError("Usá C/D/E (american), Do/Re/Mi (latin) o H (alemana).")
    return aliases[key]


def config() -> dict:
    """Optional user settings in my-songbook/config.json:
    {"lang": "es", "notation": "american", "level": "intermediate",
     "musixmatch_print_license_confirmed": false, "output_dir": "C:/Users/me/songbook"}

    Set musixmatch_print_license_confirmed=true only if the account's current
    Musixmatch contract explicitly permits full lyric reproduction, local
    storage and printing in this application. The API key alone is not a licence.
    """
    p = WORKSPACE / "config.json"
    data = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    if data.get("notation"):
        data["notation"] = normalize_notation(data["notation"])
    return data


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
            rep = R.render(s, str(out), args.lang or config().get("lang"), normalize_notation(args.notation) or config().get("notation"))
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
        rep = R.draw_song(c, s, args.lang or config().get("lang"), normalize_notation(args.notation) or config().get("notation"))
    except R.FitError as e:
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
        return 2
    d = asdict(rep)
    d["ok"] = not d["warnings"]
    print(json.dumps(d, ensure_ascii=False))
    return 0 if d["ok"] else 1


def _engine(args):
    from . import providers as PV
    return PV.build(config(), WORKSPACE, offline=getattr(args, "offline", False),
                    use_cache=not getattr(args, "no_cache", False),
                    only=getattr(args, "providers", None))


def _query(args):
    from .providers import Query
    return Query(title=args.title, artist=getattr(args, "artist", None) or "",
                 album=getattr(args, "album", None) or "", duration=getattr(args, "duration", None))


def _ready(eng, name) -> bool:
    return any(p.name == name and p.available() is None for p in eng.providers)


def cmd_providers(args):
    from . import providers as PV
    eng = _engine(args)
    print(json.dumps(PV.status(eng.providers), ensure_ascii=False, indent=2))
    return 0


def cmd_lookup(args):
    """Versions, cross-checked music metadata, chords and licensed lyric availability."""
    eng = _engine(args)
    report = eng.lookup(_query(args))
    http = next((p.http for p in eng.providers if p.http is not None), None)
    if http is not None:
        report["network"] = {"requests": http.requests, "cache_hits": http.cache_hits,
                             "cache_dir": str(http.cache_dir) if http.use_cache else None}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    # 0 = every provider answered; 1 = some failed (partial answer); 2 = nothing found
    found = report.get("versions") or any(report.get(k) for k in ("metadata", "lyrics_link", "lyrics_text"))
    if not found:
        return 2
    return 1 if report["errors"] else 0


def cmd_contrast(args):
    from .providers import ChordChart
    from .providers.contrast import compare_charts
    charts = []
    for path in args.files:
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        charts.append(ChordChart(provider=d.get("provider") or Path(path).stem, url=d.get("url", ""),
                                 key=d.get("key", ""), capo=int(d.get("capo") or 0),
                                 sections=dict(d.get("sections") or {})))
    res = compare_charts(charts, args.key)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res["status"] == "verified" else 1


_STATUS_ES = {"verified": "verificado", "discrepancy": "fuentes con diferencias", "unverified": "sin verificar"}


def cmd_fetch_lyrics(args):
    """Create a private song file with licensed, public-domain or user lyrics.

    Musixmatch full-text import requires an explicit print/storage licence
    confirmation in config.json or CHORDBINDER_MUSIXMATCH_PRINT_LICENSE=1.
    The provider response is not cached; only an operator-confirmed licensed
    response is copied into the user's private song file for PDF generation.
    """
    from .providers import Query
    eng = _engine(args)
    report = eng.lookup(Query(args.title, args.artist, args.album or ""), with_versions=False)
    meta = report.get("metadata", {})

    lang = args.lang or config().get("lang") or "es"
    level = args.level or config().get("level") or "intermediate"
    song = lib.scaffold(args.artist, args.title, lang, level)
    notes = []

    from . import i18n
    L = i18n.labels(lang)

    def take(field, note=True):
        r = meta.get(field)
        if not r:
            return None
        if note and r["status"] != "verified":
            label = L.get(field, field)
            if r["disagree"]:
                extra = "; ".join(f"{d['provider']}: {d['value']}" for d in r["disagree"])
                notes.append(f"{label}: {r['value']} ({', '.join(r['agree'])}). {L['other_sources']}: {extra}")
            else:
                notes.append(f"{label}: {r['value']} ({L['unverified']}, {', '.join(r['agree'])})")
        return r["value"]

    if take("album", note=False):
        song["album"] = meta["album"]["value"]
    elif args.album:
        song["album"] = args.album
    if take("key"):
        song["key"] = meta["key"]["value"]
    if take("tempo"):
        song["tempo"] = str(meta["tempo"]["value"])
    instrumental = bool(meta.get("instrumental", {}).get("value"))

    own = None
    if args.lyrics_file:
        own = Path(args.lyrics_file)
    else:
        from .lyrics import user_lyrics_file
        own = user_lyrics_file(WORKSPACE, args.artist, args.title)
    lyric_text = None
    if own:
        lyric_text = own.read_text(encoding="utf-8")
        lyrics_destination = "user_file"
    elif report.get("lyrics_text"):
        licensed = report["lyrics_text"]
        lyric_text = licensed["text"]
        lyrics_destination = "musixmatch_licensed_api"
        if licensed.get("url"):
            song["sources"].append(licensed["url"])
        if licensed.get("attribution"):
            song["sources"].append(licensed["attribution"])
        if licensed.get("copyright"):
            song["sources"].append(licensed["copyright"])
        song["notes"].append("Letra obtenida mediante API licenciada de Musixmatch; revisar atribución y condiciones del contrato.")
    else:
        lyrics_destination = "no_printable_lyrics_source"
    if lyric_text:
        song["sections"] = LY.lyrics_to_sections(lyric_text)
    link = report.get("lyrics_link")
    if link:
        # Provenance only; never replace printed lyrics with a QR or web link.
        song["lyrics_url"] = link["url"]
    song["sources"] = list(dict.fromkeys(song.get("sources", []) + report.get("sources", []) + report.get("attribution", [])))
    song["notes"].extend(notes)
    notation = normalize_notation(args.notation) if args.notation else config().get("notation")
    if notation:
        song["notation"] = notation
    folder = Path(args.out or WORKSPACE / "songs")
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / (R.safe_filename(f"{args.artist} - {args.title}") + ".json")
    if out.exists() and not args.force:
        print(json.dumps({"ok": False, "error": f"{out} ya existe; usá --force para reemplazarlo."}, ensure_ascii=False))
        return 2
    errs = lib.validate(song)
    if errs:
        print(json.dumps({"ok": False, "error": "El tema generado no pasó la validación.", "details": errs}, ensure_ascii=False))
        return 2
    lib.save(song, out)
    warnings = []
    if not lyric_text:
        warnings.append(
            "No se obtuvo texto completo habilitado para impresión. Para importar letras de Musixmatch, "
            "configurá musixmatch_print_license_confirmed=true únicamente si tu contrato permite "
            "reproducir, imprimir y conservar el texto; o usá una letra propia/de dominio público. "
            "No se agrega QR como sustituto."
        )
    if not song.get("key") or not song.get("tempo"):
        warnings.append("Sin tonalidad/tempo de los proveedores"
                        + (" (falta CHORDBINDER_GETSONGBPM_KEY)" if not _ready(eng, "getsongbpm") else "")
                        + ": tomalos de las fuentes de acordes.")
    if report.get("chords", {}).get("status") != "verified":
        warnings.append("Acordes todavía sin contrastar: guardá al menos dos fuentes en my-songbook/sources/ "
                        "y completá las secciones antes de imprimir.")
    print(json.dumps({
        "ok": True, "file": str(out), "key": song.get("key"), "tempo": song.get("tempo"),
        "album": song.get("album"), "lyrics_url": song.get("lyrics_url"),
        "lyrics_destination": lyrics_destination,
        "lyrics_lines": sum(len(x["lines"]) for x in song["sections"]) if lyric_text else 0,
        "chords": report.get("chords", {}).get("status"), "notes": notes, "instrumental": instrumental,
        "warnings": warnings, "errors": report.get("errors", []),
        "attempts": report.get("attempts", []),
        "message": "Tema creado. Falta contrastar y ubicar acordes, y añadir riffs/tablaturas verificables."
    }, ensure_ascii=False))
    return 0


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
    reps = lib.songbook(_songs(args.folder), args.output, lang, normalize_notation(args.notation) or config().get("notation"))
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
        p.add_argument("--notation", type=normalize_notation,
                       metavar="C|Do|H", help="Nomenclatura de acordes: C/D/E, Do/Re/Mi o H (alemana).")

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

    def engine_opts(p):
        p.add_argument("--offline", action="store_true", help="Sin red: usar solo la caché.")
        p.add_argument("--no-cache", action="store_true", help="No leer ni escribir la caché.")
        p.add_argument("--providers", type=lambda v: [x.strip() for x in v.split(",") if x.strip()],
                       help="Proveedores en orden, separados por comas (por defecto: config.json o todos).")

    p = sub.add_parser("providers", help="Estado y términos de uso de cada proveedor.")
    engine_opts(p)
    p.set_defaults(fn=cmd_providers)

    p = sub.add_parser("lookup", help="Versiones, tonalidad/tempo contrastados, acordes y disponibilidad de letra (JSON).")
    p.add_argument("title")
    p.add_argument("artist", nargs="?", default="")
    p.add_argument("--album")
    p.add_argument("--duration", type=int, help="Duración en segundos, para elegir la grabación.")
    engine_opts(p)
    p.set_defaults(fn=cmd_lookup)

    p = sub.add_parser("contrast", help="Comparar acordes de dos o más fuentes guardadas (my-songbook/sources/*.json).")
    p.add_argument("files", nargs="+")
    p.add_argument("--key", help="Tonalidad de referencia.")
    p.set_defaults(fn=cmd_contrast)

    for name in ("prepare", "fetch-lyrics"):
        p = sub.add_parser(name, help="Crear el tema privado con datos musicales y letra imprimible cuando esté disponible.")
        p.add_argument("title", help="Título exacto o aproximado del tema.")
        p.add_argument("artist", help="Artista o intérprete.")
        p.add_argument("--album", help="Álbum para mejorar la coincidencia.")
        p.add_argument("--lyrics-file", help="Texto propio o de dominio público para la letra completa.")
        p.add_argument("--lang", help="Idioma de los rótulos del PDF (por defecto, config.json o español).")
        p.add_argument("--level", choices=("beginner", "intermediate", "advanced"), help="Nivel (por defecto, config.json o intermedio).")
        p.add_argument("--notation", type=normalize_notation, metavar="C|Do|H", help="Nomenclatura de acordes.")
        p.add_argument("-o", "--out", help="Carpeta de salida (por defecto my-songbook/songs).")
        p.add_argument("--force", action="store_true", help="Reemplazar un JSON existente con el mismo nombre.")
        engine_opts(p)
        p.set_defaults(fn=cmd_fetch_lyrics)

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
