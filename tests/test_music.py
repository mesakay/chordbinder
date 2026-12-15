import pytest

from chordbinder.models import Tab
from chordbinder.music.chords import detect_key, interval, normalize, parse, transpose, transpose_key
from chordbinder.music.levels import best_capo, normalize_level, simplify_chord, simplify_tab
from chordbinder.music.notation import from_notation, normalize_notation, to_notation
from chordbinder.music.shapes import FORMS, shape_for


@pytest.mark.parametrize("tok,expected", [
    ("C", "C"), ("Am7", "Am7"), ("F#m7b5", "F#m7b5"), ("Bbmaj7", "Bbmaj7"), ("G/B", "G/B"),
    ("Dsus", "Dsus4"), ("C7M", "Cmaj7"), ("Amin", "Am"), ("Eº", "Edim"), ("A2", "Asus2"),
])
def test_parse_and_normalize(tok, expected):
    assert normalize(tok) == expected


@pytest.mark.parametrize("tok", ["Hello", "Am I", "x2", "|", "Cancion", ""])
def test_not_chords(tok):
    assert parse(tok) is None


def test_transpose():
    assert transpose("Am7", 2) == "Bm7"
    assert transpose("G/B", -2) == "F/A"
    assert transpose("E", 1, flats=True) == "F"
    assert transpose("A", 1, flats=True) == "Bb"
    assert transpose_key("G", 3) == "Bb"
    assert transpose_key("Em", 2) == "F#m"
    assert interval("G", "A") == 2


@pytest.mark.parametrize("prog,key", [
    (["G", "D", "Em", "C", "G"], "G"),
    (["Am", "F", "C", "G", "E7", "Am"], "Am"),
    (["F", "Bb", "C", "F"], "F"),
])
def test_detect_key(prog, key):
    assert detect_key(prog) == key


@pytest.mark.parametrize("chord,c,do,h", [
    ("C", "C", "Do", "C"), ("F#m7", "F#m7", "Fa#m7", "F#m7"), ("B", "B", "Si", "H"),
    ("Bb", "Bb", "Sib", "B"), ("Bm/A", "Bm/A", "Sim/La", "Hm/A"), ("G7", "G7", "Sol7", "G7"),
])
def test_notations(chord, c, do, h):
    assert to_notation(chord, "C") == c
    assert to_notation(chord, "Do") == do
    assert to_notation(chord, "H") == h
    assert from_notation(do) == chord


def test_from_notation_keeps_american():
    assert from_notation("Fadd9") == "Fadd9"
    assert from_notation("Fa7") == "F7"
    assert from_notation("Hm") == "Bm"


@pytest.mark.parametrize("v,n", [("do", "Do"), ("latina", "Do"), ("C", "C"), ("american", "C"), ("H", "H"),
                                 ("alemana", "H")])
def test_normalize_notation(v, n):
    assert normalize_notation(v) == n


def test_normalize_notation_rejects():
    with pytest.raises(ValueError):
        normalize_notation("klingon")


@pytest.mark.parametrize("v,n", [("principiante", "beginner"), ("Intermedio", "intermediate"),
                                 ("avanzado", "advanced"), ("3", "advanced")])
def test_levels(v, n):
    assert normalize_level(v) == n


def test_simplify_by_level():
    assert simplify_chord("Cmaj7", "beginner") == "C"
    assert simplify_chord("G/B", "beginner") == "G"
    assert simplify_chord("Am7", "beginner") == "Am7"       # open shape, easy
    assert simplify_chord("F#m7", "beginner") == "F#m"
    assert simplify_chord("C9", "intermediate") == "C7"
    assert simplify_chord("G/B", "intermediate") == "G/B"
    assert simplify_chord("Ebmaj9", "advanced") == "Ebmaj9"


def test_capo_for_beginners():
    assert best_capo(["G", "C", "D", "Em"], "beginner") == 0
    assert best_capo(["Eb", "Ab", "Bb", "Cm"], "beginner") == 1     # D G A Bm shapes
    assert best_capo(["B", "E", "F#", "G#m"], "beginner") == 4      # G C D Em shapes


def test_simplify_tab_removes_techniques():
    t = simplify_tab(Tab("Riff", ["e|-5h7-8p5-7b9r7-|", "B|-5/7-(5)-~-----|"]))
    assert "h" not in "".join(t.lines) and "b" not in t.lines[0][2:] and "/" not in t.lines[1]
    assert t.lines[0].startswith("e|") and len(t.lines[0]) == len("e|-5h7-8p5-7b9r7-|")


ROOTS = ["C", "C#", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]


@pytest.mark.parametrize("root", ROOTS)
def test_every_chord_has_a_valid_shape(root):
    qualities = {q for form, _ in FORMS for q in form}
    for q in qualities:
        for level in ("beginner", "intermediate", "advanced"):
            sh = shape_for(root + q, level)
            assert sh is not None, root + q
            assert len(sh.frets) == 6 and all(f == -1 or 0 <= f <= 16 for f in sh.frets)
            played = [f for f in sh.frets if f > 0]
            assert not played or max(played) - min(played) <= 4, (root + q, sh.frets)


def test_beginner_shapes_avoid_barre():
    assert shape_for("F", "beginner").barre is None
    assert shape_for("Bm", "beginner").barre is None
    assert shape_for("F", "intermediate").barre is not None
