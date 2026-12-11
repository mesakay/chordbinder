import json

from chordbinder import cli, library as lib
from conftest import EXAMPLES

LEGACY = {
    "titulo": "Tema", "artista": "Artista", "archivo": "Artista - Tema.pdf",
    "meta": [["Tonalidad", "G"]],
    "rasgueo": {"conteo": "1 2", "golpes": "↓ ↑", "nota": "n"},
    "columnas": [[{"seccion": "Intro", "lineas": [{"acordes": "G C", "texto": "(x2)"}]}]],
    "acordes": [{"nombre": "G (abierto)", "trastes": [3, 2, 0, 0, 0, 3], "dedos": [2, 1, 0, 0, 0, 3]}],
    "tablaturas": [{"titulo": "Riff", "estado": "sin verificar", "lineas": ["e|--0--|"]}],
    "fuentes": ["https://example.org"],
}


def test_migrate_legacy(tmp_path):
    old = tmp_path / "old.json"
    old.write_text(json.dumps(LEGACY), encoding="utf-8")
    new = tmp_path / "new.json"
    assert cli.main(["migrate", str(old), "-o", str(new)]) == 0
    s = lib.load(new)
    assert lib.validate(s) == []
    assert s["columns"][0][0]["lines"][0] == {"chords": "G C", "cue": "(x2)"}
    assert s["chord_shapes"][0]["name"] == "G (abierto)"


def test_build_check_index_songbook(tmp_path, capsys):
    songs = sorted(map(str, EXAMPLES.glob("*.json")))
    assert cli.main(["build", *songs, "-o", str(tmp_path / "pdf")]) == 0
    assert len(list((tmp_path / "pdf").glob("*.pdf"))) == len(songs)
    assert cli.main(["check", songs[0]]) == 0
    assert cli.main(["index", str(EXAMPLES), "-o", str(tmp_path / "index.md"), "--lang", "es"]) == 0
    md = (tmp_path / "index.md").read_text(encoding="utf-8")
    assert "| Tema | Artista |" in md and "Amazing Grace" in md
    book = tmp_path / "book.pdf"
    assert cli.main(["songbook", str(EXAMPLES), "-o", str(book), "--lang", "es"]) == 0
    import pdfplumber
    with pdfplumber.open(book) as pdf:
        assert len(pdf.pages) == 1 + 2 * len(songs)
        assert "Índice" in pdf.pages[0].extract_text()


def test_new_and_capo(tmp_path, capsys):
    assert cli.main(["new", "Some Artist", "Some Song", "--lang", "pt", "-o", str(tmp_path)]) == 0
    s = lib.load(tmp_path / "Some Artist - Some Song.json")
    assert s["lang"] == "pt" and lib.validate(s) == []
    capsys.readouterr()
    assert cli.main(["capo", str(EXAMPLES / "amazing-grace.json")]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["capo"] == 0


def test_reports_survive_a_cp1252_console(tmp_path):
    """Windows pipes use cp1252: a non-Latin title must not crash the report."""
    import subprocess
    import sys
    song = {"title": "さくら – Песня – Frère", "artist": "Тест", "lang": "en",
            "sections": [{"section": "A", "lines": [{"chords": "C G", "cue": "…"}]}]}
    f = tmp_path / "s.json"
    f.write_text(json.dumps(song, ensure_ascii=False), encoding="utf-8")
    env = {**__import__("os").environ, "PYTHONIOENCODING": "cp1252"}
    r = subprocess.run([sys.executable, "-m", "chordbinder", "check", str(f)],
                       capture_output=True, env=env)
    assert r.returncode in (0, 1), r.stderr.decode("utf-8", "replace")
    assert "Песня" in r.stdout.decode("utf-8")
