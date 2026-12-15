from chordbinder.models import LyricLine, Section, Sheet
from chordbinder.music.chordsheet import parse_text
from chordbinder.music.crosscheck import crosscheck, similarity, sounding_key


def load(fixtures, name, source):
    return parse_text((fixtures / name).read_text(encoding="utf-8"), source=source)


def test_capo_and_other_key_are_recognised_as_the_same_song(fixtures):
    a = load(fixtures, "original-a.txt", "A")
    b = load(fixtures, "original-b-capo.txt", "B")
    c = load(fixtures, "original-c-other-key.txt", "C")
    assert sounding_key(a) == "G" and sounding_key(b) == "G" and sounding_key(c) == "A"
    assert similarity(a, b) == 1.0
    res = crosscheck([a, b, c], title="River Road", artist="Test")
    assert res.sounding_key == "G"
    assert any(n.startswith("@transposed_source:C|A|G") for n in res.song.notes)
    assert res.similarity["C"] == 1.0          # once transposed it matches
    assert res.primary in ("A", "B")
    # C's riff is in A: it must not be printed over a song in G
    assert not res.song.tabs
    assert any(n.startswith("@tabs_other_key:C|A") for n in res.song.notes)


def test_tabs_borrowed_from_a_source_in_the_same_key(fixtures):
    a = load(fixtures, "original-a.txt", "A")
    c = parse_text((fixtures / "original-c-other-key.txt").read_text(encoding="utf-8"), source="C")
    c2 = parse_text((fixtures / "original-c-other-key.txt").read_text(encoding="utf-8").split("[Riff]")[0], source="C2")
    res = crosscheck([c2, c, a])
    assert res.sounding_key == "A" and res.song.tabs
    assert res.primary == "C" or any(n.startswith("@tabs_from:C") for n in res.song.notes)


def test_discrepancy_is_reported(fixtures):
    a = load(fixtures, "original-a.txt", "A")
    b = load(fixtures, "original-a.txt", "B")
    wrong = parse_text((fixtures / "original-a.txt").read_text(encoding="utf-8").replace("Em", "Bm"), source="W")
    res = crosscheck([a, b, wrong])
    assert res.primary in ("A", "B")
    assert res.similarity["W"] < res.similarity["A"]


def test_incomplete_lyrics_are_flagged(fixtures):
    a = load(fixtures, "original-a.txt", "A")
    lyrics = Sheet("River Road", "Test", "lyricsdb", has_chords=False, sections=[
        Section("verse", "", [LyricLine(x) for x in ["Walking down the river road", "carrying a song I wrote",
                                                     "Sing it slow", "sing it low", "one more line",
                                                     "and another line", "and the last one"]])])
    res = crosscheck([a, lyrics])
    notes = " ".join(res.song.notes)
    assert "@lyrics_from:lyricsdb" in notes and "@lyrics_incomplete:A|lyricsdb" in notes


def test_single_source_note(fixtures):
    res = crosscheck([load(fixtures, "original-a.txt", "A")])
    assert "@single_source:A" in res.song.notes
