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


def test_check_uses_the_same_config_as_build(tmp_path, monkeypatch, capsys):
    """check must measure with the notation/language build will use."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "my-songbook").mkdir()
    (tmp_path / "my-songbook" / "config.json").write_text('{"lang": "es", "notation": "latin"}', encoding="utf-8")
    song = {"title": "T", "artist": "A", "sections": [{"type": "verse", "lines": [{"chords": "G7 C", "cue": "…"}]}]}
    f = tmp_path / "s.json"
    f.write_text(json.dumps(song), encoding="utf-8")
    from chordbinder import render as R
    seen = {}
    real = R.draw_song

    def spy(c, s, lang=None, notation=None, **kw):
        seen["lang"], seen["notation"] = lang, notation
        return real(c, s, lang, notation, **kw)
    monkeypatch.setattr(R, "draw_song", spy)
    assert cli.main(["check", str(f)]) == 0
    assert seen == {"lang": "es", "notation": "latin"}


def test_preview_works_with_the_basic_install(tmp_path):
    """The agent always looks at PNG previews: they must not need extras."""
    from importlib.metadata import requires
    deps = " ".join(r for r in requires("chordbinder") if "extra ==" not in r)
    assert "pypdfium2" in deps and "pillow" in deps
    out = tmp_path / "pdf"
    assert cli.main(["build", str(EXAMPLES / "amazing-grace.json"), "-o", str(out), "--png", str(tmp_path / "png")]) == 0
    assert len(list((tmp_path / "png").glob("*.png"))) == 2


def test_fetch_lyrics_uses_engine_and_never_copies_lyrics(monkeypatch, tmp_path, capsys):
    from fake_http import fake_engine_http
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CHORDBINDER_GETSONGBPM_KEY", "k1")
    monkeypatch.setenv("CHORDBINDER_MUSIXMATCH_KEY", "k2")
    fake_engine_http(monkeypatch)
    out = tmp_path / "songs"
    assert cli.main(["fetch-lyrics", "Wonderwall", "Oasis", "--notation", "Do", "-o", str(out)]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True and payload["lyrics_lines"] == 0
    song = lib.load(out / "Oasis - Wonderwall.json")
    assert song["notation"] == "latin"
    assert song["lyrics_url"] == "https://www.musixmatch.com/lyrics/Oasis/Wonderwall"
    assert payload["lyrics_destination"] == "no_printable_lyrics_source"
    assert song["key"] == "F#m" and song["tempo"] == "87"
    assert "chordpro" not in json.dumps(song)
    assert any("getsongbpm.com" in s for s in song["sources"])
    assert song["notes"] == ["Tonalidad: F#m (sin verificar, getsongbpm)", "Tempo: 87 (sin verificar, getsongbpm)"]
    assert lib.validate(song) == []
    # nothing from LRCLIB's lyric text, and no API key, reached the cache
    cache = "".join(f.read_text(encoding="utf-8") for f in (tmp_path / "my-songbook" / ".cache").rglob("*.json"))
    assert cache and "SECRET LYRIC LINE" not in cache and "k1" not in cache and "k2" not in cache


def test_prepare_imports_musixmatch_full_text_only_with_explicit_print_license(monkeypatch, tmp_path, capsys):
    from fake_http import fake_engine_http
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CHORDBINDER_GETSONGBPM_KEY", "k1")
    monkeypatch.setenv("CHORDBINDER_MUSIXMATCH_KEY", "k2")
    fake = fake_engine_http(monkeypatch)
    (tmp_path / "my-songbook").mkdir()
    (tmp_path / "my-songbook" / "config.json").write_text(
        '{"musixmatch_print_license_confirmed": true}', encoding="utf-8")
    out = tmp_path / "songs"
    assert cli.main(["prepare", "Wonderwall", "Oasis", "-o", str(out)]) == 0
    payload = json.loads(capsys.readouterr().out)
    song = lib.load(out / "Oasis - Wonderwall.json")
    assert payload["lyrics_destination"] == "musixmatch_licensed_api"
    assert payload["lyrics_lines"] == 2
    assert song["sections"][0]["lines"][0]["chordpro"] == "AUTHORIZED TEST VERSE"
    # Simulate the chord-research step: chord tags are aligned over lyric words.
    song["sections"][0]["lines"][0]["chordpro"] = "[Em]AUTHORIZED TEST VERSE"
    song["sections"][0]["lines"][1]["chordpro"] = "[G]AUTHORIZED TEST CHORUS"
    lib.save(song, out / "Oasis - Wonderwall.json")
    assert "Test copyright attribution" in song["sources"]
    lyric_requests = [u for u in fake.calls if "track.lyrics.get" in u]
    assert len(lyric_requests) == 1
    cache_text = "".join(f.read_text(encoding="utf-8") for f in (tmp_path / "my-songbook" / ".cache").rglob("*.json"))
    assert "AUTHORIZED TEST VERSE" not in cache_text
    pdf_dir = tmp_path / "pdf"
    assert cli.main(["build", str(out / "Oasis - Wonderwall.json"), "-o", str(pdf_dir)]) == 0
    pdf = pdf_dir / "Oasis - Wonderwall.pdf"
    assert pdf.is_file() and pdf.stat().st_size > 1000


def test_fetch_lyrics_with_user_text(monkeypatch, tmp_path, capsys):
    from fake_http import fake_engine_http
    monkeypatch.chdir(tmp_path)
    fake_engine_http(monkeypatch)
    own = tmp_path / "mine.txt"
    own.write_text("First line\nSecond line\n\nThird stanza\n", encoding="utf-8")
    out = tmp_path / "songs"
    assert cli.main(["prepare", "My Song", "My Artist", "--lyrics-file", str(own), "-o", str(out)]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["lyrics_lines"] == 3
    assert payload["lyrics_destination"] == "user_file"
    song = lib.load(out / "My Artist - My Song.json")
    assert song["sections"][1]["lines"][0] == {"chordpro": "Third stanza"}
    assert lib.validate(song) == []


def test_notation_aliases_and_config(tmp_path, monkeypatch):
    from chordbinder.cli import normalize_notation
    assert normalize_notation("C") == "american"
    assert normalize_notation("Do/Re/Mi") == "latin"
    assert normalize_notation("H") == "german"
    monkeypatch.chdir(tmp_path)
    (tmp_path / "my-songbook").mkdir()
    (tmp_path / "my-songbook" / "config.json").write_text('{"notation":"Do"}', encoding="utf-8")
    assert cli.config()["notation"] == "latin"


def test_fetch_lyrics_offline_without_cache_still_creates_song(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    out = tmp_path / "songs"
    assert cli.main(["fetch-lyrics", "Missing", "Artist", "--offline", "-o", str(out)]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert any(a["result"] == "error" for a in payload["attempts"])
    assert any("No se obtuvo texto completo" in n for n in payload["warnings"])



def test_prepare_does_not_insert_a_google_qr_when_no_printable_lyrics(monkeypatch, tmp_path, capsys):
    from fake_http import fake_engine_http
    monkeypatch.chdir(tmp_path)
    fake_engine_http(monkeypatch)
    # Force the lookup report to contain no lyrics provider result.
    monkeypatch.setenv("CHORDBINDER_MUSIXMATCH_KEY", "")
    monkeypatch.setenv("CHORDBINDER_GETSONGBPM_KEY", "")
    out = tmp_path / "songs"
    assert cli.main(["prepare", "Song Without Match", "Unknown Artist", "--offline", "-o", str(out)]) == 0
    payload = json.loads(capsys.readouterr().out)
    song = lib.load(out / "Unknown Artist - Song Without Match.json")
    assert payload["lyrics_destination"] == "no_printable_lyrics_source"
    assert "lyrics_url" not in song
    assert any("No se obtuvo texto completo" in warning for warning in payload["warnings"])

def test_existing_song_is_not_overwritten(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    out = tmp_path / "songs"
    assert cli.main(["prepare", "X", "Y", "--offline", "-o", str(out)]) == 0
    capsys.readouterr()
    assert cli.main(["prepare", "X", "Y", "--offline", "-o", str(out)]) == 2
    assert json.loads(capsys.readouterr().out)["ok"] is False
