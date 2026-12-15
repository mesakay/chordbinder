import pytest
from pypdf import PdfReader
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase.pdfmetrics import stringWidth

from chordbinder.models import LyricLine, Section, Song, Tab
from chordbinder.music.chordsheet import parse_text
from chordbinder.music.crosscheck import crosscheck
from chordbinder.music.levels import adapt
from chordbinder.pdf import render_pdf
from chordbinder.pdf.fonts import fonts
from chordbinder.pdf.render import Page1


def song_from(path, **kw):
    sheet = parse_text(path.read_text(encoding="utf-8"), source="example")
    s = crosscheck([sheet], title=kw.pop("title", "Test"), artist=kw.pop("artist", "Test")).song
    for k, v in kw.items():
        setattr(s, k, v)
    return s


def assert_two_a4_pages(path):
    reader = PdfReader(str(path))
    assert len(reader.pages) == 2
    for p in reader.pages:
        assert abs(float(p.mediabox.width) - A4[0]) < 1 and abs(float(p.mediabox.height) - A4[1]) < 1
    return reader


@pytest.mark.parametrize("level", ["beginner", "intermediate", "advanced"])
@pytest.mark.parametrize("notation", ["C", "Do", "H"])
def test_examples_render_two_pages(tmp_path, examples, level, notation):
    for name in ("amazing-grace.cho", "la-ruta-del-sur.txt"):
        song = adapt(song_from(examples / name, notation=notation, lang="es"), level)
        out = tmp_path / f"{name}-{level}-{notation}.pdf"
        rep = render_pdf(song, str(out))
        assert rep.pages == 2 and not rep.chords_without_diagram
        reader = assert_two_a4_pages(out)
        text = reader.pages[0].extract_text()
        assert {"C": "Tonalidad: ", "Do": "Tonalidad: ", "H": "Tonalidad: "}[notation] in text


def test_notation_is_printed(tmp_path, examples):
    song = song_from(examples / "la-ruta-del-sur.txt", notation="Do", lang="es")
    render_pdf(song, str(tmp_path / "do.pdf"))
    p1 = PdfReader(str(tmp_path / "do.pdf")).pages[0].extract_text()
    assert "Lam" in p1 and "Fa" in p1 and "Nivel: Intermedio" in p1
    song.notation = "H"
    song.sections[0].lines[0].chords.append((40, "B"))
    render_pdf(song, str(tmp_path / "h.pdf"))
    assert "H" in PdfReader(str(tmp_path / "h.pdf")).pages[0].extract_text()


def _long_song(verses=30, lines=6):
    secs = []
    for v in range(verses):
        secs.append(Section("verse", "", [LyricLine(f"line {i} of verse {v}, with some words to sing along",
                                                    [(0, "G"), (12, "C"), (30, "D7")]) for i in range(lines)]))
        secs.append(Section("chorus", "", [LyricLine("this is the chorus, it repeats every time", [(0, "Em"),
                                                                                                 (20, "C")])] * 4))
    tabs = [Tab(f"Riff {i}", ["e|" + "-0-2-3" * 12 + "|"] * 6) for i in range(12)]
    return Song("Very Long Song", "Stress Test", key="G", sections=secs, tabs=tabs, lang="en", notation="C")


def test_very_long_song_still_two_pages(tmp_path):
    rep = render_pdf(_long_song(), str(tmp_path / "long.pdf"))
    assert_two_a4_pages(tmp_path / "long.pdf")
    assert rep.page1_columns == 2 and rep.folded_repeats
    assert rep.tabs_dropped > 0


def test_tiny_song_and_no_tabs(tmp_path):
    song = Song("Tiny", "Me", sections=[Section("verse", "", [LyricLine("la la", [(0, "C")])])], lang="pt")
    rep = render_pdf(song, str(tmp_path / "tiny.pdf"))
    reader = assert_two_a4_pages(tmp_path / "tiny.pdf")
    assert rep.page1_font_size >= 12
    assert "tablatura" in reader.pages[1].extract_text().lower()


def test_many_chords_get_diagrams(tmp_path):
    chords = ["C", "Cmaj7", "C9", "Dm7", "Ebdim", "E7sus4", "F#m7b5", "G13", "Abaug", "Am9", "Bbmaj9", "B7#9",
              "C#m6", "D/F#", "Gadd9", "Esus2", "F6", "Bb5", "Dm/F", "A7b9", "G#m", "Fm", "Cm7", "Gm6"]
    lines = [LyricLine("word " * 6, [(i * 5, c) for i, c in enumerate(chords[k:k + 6])])
             for k in range(0, len(chords), 6)]
    song = Song("Chords", "Me", sections=[Section("verse", "", lines)], level="advanced")
    rep = render_pdf(song, str(tmp_path / "c.pdf"))
    assert rep.chords_without_diagram == []
    assert_two_a4_pages(tmp_path / "c.pdf")


def test_chord_is_drawn_over_its_syllable():
    f = fonts()
    song = Song("x", "y")
    p1 = Page1(song, f)
    ln = LyricLine("Walking down the road", [(0, "G"), (8, "D")])
    xs = p1.chord_xs(ln, 11)
    assert xs[0][0] == 0
    assert xs[1][0] == pytest.approx(stringWidth("Walking ", f.sans, 11))


def test_impossible_song_is_truncated_not_spilled(tmp_path):
    secs = [Section("verse", "", [LyricLine(f"unique line {v}-{i} with words", [(0, "A")]) for i in range(8)])
            for v in range(60)]
    song = Song("Endless", "Me", sections=secs)
    rep = render_pdf(song, str(tmp_path / "endless.pdf"))
    assert_two_a4_pages(tmp_path / "endless.pdf")
    assert rep.truncated_lines > 0


def test_very_long_line_is_wrapped_with_its_chords(tmp_path):
    words = " ".join(f"palabra{i}" for i in range(40))
    col = words.index("palabra30")
    song = Song("Long line", "Me", sections=[Section("verse", "", [LyricLine(words, [(0, "C"), (col, "G")])])])
    rep = render_pdf(song, str(tmp_path / "wide.pdf"))
    assert rep.truncated_lines == 0
    from chordbinder.pdf.render import split_long_lines
    lines = split_long_lines(song).sections[0].lines
    assert len(lines) > 1
    g = next(ln for ln in lines if any(ch == "G" for _, ch in ln.chords))
    c = next(c for c, ch in g.chords if ch == "G")
    assert g.lyric[c:].startswith("palabra30")


def test_sheet_has_no_section_headings(tmp_path):
    """Only lyrics and chords: no "ESTROFA 3" / "ESTRIBILLO" lines taking room."""
    from pypdf import PdfReader
    secs = [Section("verse", "", [LyricLine("la la la", [(0, "C")])]),
            Section("chorus", "", [LyricLine("oh oh oh", [(0, "G")])]),
            Section("verse", "", [LyricLine("le le le", [(0, "Am")])])]
    song = Song("Sin rótulos", "Yo", key="C", sections=secs, lang="es", notation="Do")
    render_pdf(song, str(tmp_path / "s.pdf"))
    text = PdfReader(str(tmp_path / "s.pdf")).pages[0].extract_text().upper()
    assert "LA LA LA" in text and "ESTROFA" not in text and "ESTRIBILLO" not in text
