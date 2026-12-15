import json

from pypdf import PdfReader

from chordbinder import cli
from chordbinder.models import Candidate
from chordbinder.search.disambiguation import disambiguate


def test_make_offline_with_file(tmp_path, examples, capsys):
    out = tmp_path / "ruta.pdf"
    saved = tmp_path / "ruta.json"
    code = cli.main(["make", "La ruta del sur", "--artist", "Ejemplo", "--file", str(examples / "la-ruta-del-sur.txt"),
                     "--offline", "--level", "principiante", "--notation", "Do", "-o", str(out),
                     "--save-json", str(saved), "--json"])
    assert code == 0
    data = json.loads(capsys.readouterr().out)
    assert data["pages"] == 2 and data["level"] == "beginner" and data["notation"] == "Do"
    assert len(PdfReader(str(out)).pages) == 2
    full = json.loads(saved.read_text(encoding="utf-8"))
    assert "Cmaj7" in {c for s in full["sections"] for ln in s["lines"] for _, c in ln["chords"]}

    # re-render the saved song at another level, notation and key
    out2 = tmp_path / "ruta-h.pdf"
    assert cli.main(["render", str(saved), "--level", "avanzado", "--notation", "H", "--transpose", "2",
                     "-o", str(out2), "--json"]) == 0
    data2 = json.loads(capsys.readouterr().out)
    assert data2["key"] == "Bm" and data2["notation"] == "H" and "C#m7b5" in data2["chords"]


def test_make_needs_choice_non_interactive(monkeypatch, capsys):
    cands = [Candidate("Same Title", "Artist One", year="1990"), Candidate("Same Title", "Artist Two", year="2001")]
    monkeypatch.setattr(cli, "find_versions",
                        lambda t, a="": (disambiguate(cands, t, a), True, []))
    code = cli.main(["make", "Same Title", "--json"])
    assert code == cli.EXIT_CHOOSE
    data = json.loads(capsys.readouterr().out)
    assert data["needs_choice"] and [c["artist"] for c in data["choices"]] == ["Artist One", "Artist Two"]


def test_make_reports_when_no_source_has_chords(monkeypatch, tmp_path, capsys):
    empty = tmp_path / "empty.txt"
    empty.write_text("just words\nno chords at all\n")
    code = cli.main(["make", "X", "--artist", "Y", "--offline", "--file", str(empty), "--json"])
    assert code == cli.EXIT_NO_CHORDS
    assert json.loads(capsys.readouterr().out)["error"] == "no_chords"


def test_parse_and_sources(tmp_path, examples, capsys):
    out = tmp_path / "ag.json"
    assert cli.main(["parse", str(examples / "amazing-grace.cho"), "--lang", "en", "-o", str(out)]) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["title"] == "Amazing Grace"
    assert cli.main(["sources", "--json"]) == 0
    names = [r["name"] for r in json.loads(capsys.readouterr().out.split("\n", 1)[1])]
    assert {"musicbrainz", "lrclib", "cifraclub", "lacuerda"} <= set(names)
