import pytest

from chordbinder import chords as C


@pytest.mark.parametrize("tok", ["C", "F#m7", "Bb", "Eb7M", "Cadd9", "D/F#", "Bbº", "Am(add9)", "G5", "Bm7b5", "E4/F#"])
def test_recognises_chords(tok):
    assert C.is_chord(tok)


@pytest.mark.parametrize("tok", ["Antes", "(x4)", "|", "riff", "Chorus", "x2"])
def test_ignores_words(tok):
    assert not C.is_chord(tok)


def test_transpose_spelling_follows_key():
    assert C.transpose_key("G", 3) == "Bb"
    assert C.transpose_key("Em", 2) == "F#m"
    assert C.transpose_key("E", 2) == "F#"
    assert C.transpose_chord("A", 1, flats=True) == "Bb"
    assert C.transpose_chord("D/F#", 2, flats=False) == "E/G#"


def test_semitones_between():
    assert C.semitones_between("Gm", "Em") == 9


def test_map_line_keeps_columns_and_words():
    out = C.map_line("G5  Bbº  C6  G  (x4)", lambda t: C.to_notation(t, "latin", "es"))
    assert out.split() == ["Sol5", "Sibº", "Do6", "Sol", "(x4)"]
    # a longer name pushes the next chord but never glues them together
    assert C.map_line("C D", lambda t: C.to_notation(t, "latin", "es")) == "Do Re"


@pytest.mark.parametrize("tok,notation,lang,expected", [
    ("F#m7/C#", "latin", "es", "Fa#m7/Do#"),
    ("D", "latin", "fr", "Ré"),
    ("A", "latin", "pt", "Lá"),
    ("Bb", "german", "de", "B"),
    ("B7", "german", "de", "H7"),
    ("C", "american", "en", "C"),
])
def test_notation(tok, notation, lang, expected):
    assert C.to_notation(tok, notation, lang) == expected


def test_open_shapes_preferred():
    assert C.shape_for("G")["frets"] == [3, 2, 0, 0, 0, 3]
    assert "barre" not in C.shape_for("Em")


def test_barre_shapes():
    f = C.shape_for("F")
    assert f["frets"] == [1, 3, 3, 2, 1, 1] and f["barre"] == [1, 1, 6]
    bm = C.shape_for("Bm")
    assert bm["frets"] == [-1, 2, 4, 4, 3, 2]
    assert C.shape_for("Ab7")["frets"][0] == 4


def test_every_shape_is_playable():
    """No shape asks for a stretch beyond 4 frets."""
    for name in list(C.OPEN_SHAPES) + [r + q for r in C.SHARPS for q in ("", "m", "7", "m7", "maj7", "sus4", "5")]:
        sh = C.shape_for(name)
        if sh is None:
            continue
        fretted = [f for f in sh["frets"] if f > 0]
        assert len(sh["frets"]) == 6
        if fretted:
            assert max(fretted) - min(fretted) <= 3, name


def test_unknown_shape_is_none():
    assert C.shape_for("C13#11") is None


def test_capo_suggestion_like_a_stone_style():
    capo, shapes, _ = C.suggest_capo(["Gm", "F", "Dm", "Eb"])
    assert capo == 3 and shapes == ["Em", "D", "Bm", "C"]


def test_chordpro_alignment():
    chords, lyric = C.from_chordpro("A[G]mazing grace, how [G7]sweet the [C]sound")
    assert lyric == "Amazing grace, how sweet the sound"
    assert chords.index("G7") == lyric.index("sweet")
    assert chords.index("C") == lyric.index("sound")


def test_chordpro_adjacent_chords_do_not_collide():
    chords, lyric = C.from_chordpro("[Am][G]la")
    assert chords.split() == ["Am", "G"]


def test_beginner_gets_easy_shapes_without_full_barre():
    f = C.shape_for("F", "beginner")
    assert f["easy"] and "barre" not in f and f["frets"][:2] == [-1, -1]
    assert "barre" in C.shape_for("F", "intermediate")
    assert C.shape_for("G", "beginner")["frets"] == [3, 2, 0, 0, 0, 3]


def test_capo_suggestion_depends_on_level():
    chords = ["E", "B", "C#m", "A"]
    _, _, beginner = C.suggest_capo(chords, level="beginner")
    _, _, inter = C.suggest_capo(chords, level="intermediate")
    assert beginner <= inter
