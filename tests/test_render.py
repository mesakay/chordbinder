import io

import pdfplumber
import pytest
from reportlab.lib.units import cm

from chordbinder import render as R
from conftest import long_song

MIN_MARGIN = 1.5 * cm


def build(song, tmp_path, **kw):
    out = tmp_path / "out.pdf"
    rep = R.render(song, str(out), **kw)
    return out, rep


def chars_inside_margins(page):
    for ch in page.chars:
        if ch["text"].strip():
            assert ch["x0"] >= MIN_MARGIN - 0.5, ch
            assert ch["x1"] <= page.width - MIN_MARGIN + 0.5, ch
            assert ch["top"] >= MIN_MARGIN - 0.5, ch
            assert ch["bottom"] <= page.height - MIN_MARGIN + 0.5, ch


@pytest.mark.parametrize("name", ["amazing-grace", "frere-jacques", "arroz-con-leche"])
def test_examples_render_two_pages_inside_margins(name, example, tmp_path):
    out, rep = build(example(name), tmp_path)
    assert rep.warnings == []
    with pdfplumber.open(out) as pdf:
        assert len(pdf.pages) == 2
        for p in pdf.pages:
            chars_inside_margins(p)


def test_chords_sit_over_their_syllable(example, tmp_path):
    out, _ = build(example("amazing-grace"), tmp_path)
    with pdfplumber.open(out) as pdf:
        words = pdf.pages[0].extract_words()
    sweet = next(w for w in words if w["text"] == "sweet")
    g7 = next(w for w in words if w["text"] == "G7" and w["bottom"] < sweet["top"] and sweet["top"] - w["bottom"] < 20)
    assert abs(g7["x0"] - sweet["x0"]) < 1.0


def test_latin_notation_and_french_labels(example, tmp_path):
    out, _ = build(example("frere-jacques"), tmp_path)
    with pdfplumber.open(out) as pdf:
        p1 = pdf.pages[0].extract_text()
        p2 = pdf.pages[1].extract_text()
    assert "Sol7" in p1 and "Tonalité" in p1 and "Couplet" in p1
    assert "accords et tablature" in p2


def test_language_override(example, tmp_path):
    out, _ = build(example("amazing-grace"), tmp_path, lang="de")
    with pdfplumber.open(out) as pdf:
        text = pdf.pages[0].extract_text()
    assert "Tonart" in text and "Strophe 1" in text


def test_long_song_still_fits_one_page(tmp_path):
    out, rep = build(long_song(10, 8), tmp_path)
    assert rep.columns == 2 and rep.font_size >= R.MIN_FS
    with pdfplumber.open(out) as pdf:
        assert len(pdf.pages) == 2
        chars_inside_margins(pdf.pages[0])


def test_too_long_song_fails_loudly(tmp_path):
    with pytest.raises(R.FitError):
        build(long_song(30, 10), tmp_path)


def test_wide_lines_shrink_instead_of_being_cut(tmp_path):
    song = long_song(2, 3)
    song["sections"][0]["lines"][0]["cue"] = "a rather long cue " * 3
    out, rep = build(song, tmp_path)
    assert rep.font_size < R.MAX_FS
    with pdfplumber.open(out) as pdf:
        chars_inside_margins(pdf.pages[0])


def test_transpose_recomputes_diagrams(example):
    song = R.transpose_song(example("amazing-grace"), to_key="A")
    assert song["key"] == "A"
    assert R.all_chords(song) == ["A", "D", "E", "A7"]
    shapes, missing = R.resolve_shapes(song)
    assert missing == []
    assert "not transposed" in song["tabs"][0]["status"]


def test_unknown_chord_gets_placeholder_and_warning(tmp_path):
    song = long_song(1, 1)
    song["sections"][0]["lines"][0]["chords"] = "C13#11"
    out, rep = build(song, tmp_path)
    assert rep.missing_shapes == ["C13#11"] and rep.warnings


def test_non_latin_scripts(tmp_path):
    song = long_song(1, 2)
    song["title"] = "Песня – Τραγούδι"
    out, rep = build(song, tmp_path)
    assert rep.unsupported_chars == []
    cjk = long_song(1, 2)
    cjk["title"] = "さくら"
    out, rep = build(cjk, tmp_path)
    if R.F._find_fallback() is None:
        pytest.skip("no CJK TrueType font installed")
    assert rep.unsupported_chars == []


def test_one_very_long_section_is_split_across_columns(tmp_path):
    """A single 50-line section must still fit (cut inside the section)."""
    song = long_song(1, 50)
    out, rep = build(song, tmp_path)
    assert rep.columns == 2 and rep.font_size >= R.MIN_FS
    with pdfplumber.open(out) as pdf:
        assert len(pdf.pages) == 2
        chars_inside_margins(pdf.pages[0])
        assert "(cont.)" in pdf.pages[0].extract_text()


def test_continued_label_is_translated(tmp_path):
    song = long_song(1, 50)
    out, _ = build(song, tmp_path, lang="es")
    with pdfplumber.open(out) as pdf:
        assert "(sigue)" in pdf.pages[0].extract_text()


def test_own_shape_without_fingers_borrows_them():
    song = long_song(1, 1)
    song["chord_shapes"] = [{"name": "Am", "frets": [-1, 0, 2, 2, 1, 0]}]
    shapes, _ = R.resolve_shapes(song)
    am = next(s for s in shapes if s["name"] == "Am")
    assert am["fingers"] == [0, 0, 2, 3, 1, 0]


def test_short_line_cue_is_not_pushed_far_right():
    song = R.Song({"title": "t", "artist": "a", "sections": []})
    sec = {"section": "x", "lines": [{"chords": "G  D  Em  C  G  D  Em  C  G", "cue": "a"}, {"chords": "G", "cue": "(x2)"}]}
    assert R.cue_col(song, sec, sec["lines"][1]) == 4
    assert R.cue_col(song, sec, sec["lines"][0]) == len(sec["lines"][0]["chords"]) + 3


def test_unverified_section_without_chords(tmp_path):
    song = long_song(1, 1)
    song["sections"].append({"type": "solo", "lines": [{"chords": "", "cue": "UNVERIFIED"}]})
    out, rep = build(song, tmp_path)
    with pdfplumber.open(out) as pdf:
        assert "UNVERIFIED" in pdf.pages[0].extract_text()


@pytest.mark.parametrize("level,label", [("beginner", "principiante"), ("advanced", "avanzado")])
def test_level_is_shown_and_changes_diagrams(level, label, tmp_path):
    song = long_song(1, 2)
    song["sections"][0]["lines"][0]["chords"] = "F   Bm   G"
    song["level"] = level
    out, rep = build(song, tmp_path, lang="es")
    with pdfplumber.open(out) as pdf:
        p1, p2 = pdf.pages[0].extract_text(), pdf.pages[1].extract_text()
    assert "Nivel: " + label in p1
    assert ("versión fácil" in p2) == (level == "beginner")


def test_inline_lyrics_take_priority_over_redundant_lyrics_qr(tmp_path):
    import json
    from pathlib import Path

    import pdfplumber

    from chordbinder.render import render

    root = Path(__file__).resolve().parents[1]
    song = json.loads((root / "examples" / "amazing-grace.json").read_text(encoding="utf-8"))
    song["lyrics_url"] = "https://example.com/lyrics/amazing-grace"
    out = tmp_path / "qr.pdf"
    rep = render(song, str(out))
    assert not rep.warnings
    with pdfplumber.open(out) as pdf:
        page = pdf.pages[0]
        text = page.extract_text()
        assert "Amazing grace" in text
        assert "example.com/lyrics/amazing-grace" not in text


def test_lyrics_url_is_never_rendered_as_a_qr_fallback(tmp_path):
    song = {
        "title": "Instrumental", "artist": "Guitarist",
        "lyrics_url": "https://example.com/lyrics/instrumental",
        "sections": [{"type": "intro", "lines": [{"chords": "Em C G D", "cue": "(x2)"}]}],
    }
    out, rep = build(song, tmp_path)
    assert not rep.warnings
    with pdfplumber.open(out) as pdf:
        text = pdf.pages[0].extract_text()
        assert "example.com/lyrics/instrumental" not in text
        assert "Escaneá" not in text
        assert len(pdf.pages) == 2


def test_two_page_song_places_lyrics_on_page_one_and_tabs_on_page_two(tmp_path):
    song = {
        "title": "Canción de prueba", "artist": "Artista", "lang": "es",
        "notation": "latin", "key": "G",
        "lyrics_url": "https://example.com/lyrics",
        "sections": [{"type": "verse", "n": 1, "lines": [
            {"chordpro": "[G]Hola [C]mundo"},
            {"chordpro": "[D]Otra [G]vez"},
        ]}],
        "tabs": [{"title": "Riff principal", "status": "Verificado", "lines": ["e|--3--5--|", "B|--3--5--|"]}],
    }
    out, rep = build(song, tmp_path)
    assert not rep.warnings
    with pdfplumber.open(out) as pdf:
        assert len(pdf.pages) == 2
        first, second = pdf.pages[0].extract_text(), pdf.pages[1].extract_text()
    assert "Hola mundo" in first and "Do" in first
    assert "example.com/lyrics" not in first
    assert "Riff principal" in second and "e|--3--5--|" in second
    assert "acordes y tablatura" in second


def test_empty_sheet_is_reported(tmp_path):
    song = {"title": "Vacía", "artist": "Nadie",
            "sections": [{"type": "intro", "lines": [{"chords": "", "cue": ""}]}]}
    out, rep = build(song, tmp_path)
    assert any("no chords" in w for w in rep.warnings)
