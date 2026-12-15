"""One-line stanzas rebuilt, choruses found, repeated lines get their chords.
Lyrics here are made up for the test."""
from chordbinder.models import LyricLine, Section, Sheet
from chordbinder.music.chordsheet import parse_text
from chordbinder.music.structure import fill_repeated_lines, mark_choruses, regroup_stanzas

VERSE1 = ["walking down the river road", "carrying a heavy load", "sun is setting on the hill",
          "and the evening air is still"]
CHORUS = ["oh my little piece of sky", "you are the apple of my eye", "you keep a box of broken hearts",
          "and you light me up in parts"]
VERSE2 = ["morning comes with silver rain", "calling out your name again", "every window every door",
          "tells me what I'm waiting for"]


def spaced_sheet() -> str:
    """A site that puts a blank line after every line; the chorus has chords only once."""
    out = []
    for i, ln in enumerate(VERSE1 + CHORUS):
        out += [["G     C", "Em    D"][i % 2], ln, ""]
    for ln in VERSE2:
        out += ["Am    C", ln, ""]
    for ln in CHORUS:
        out += [ln, ""]
    return "\n".join(out)


def lyrics_sheet() -> Sheet:
    secs = [Section("verse", "", [LyricLine(x) for x in block]) for block in (VERSE1, CHORUS, VERSE2, CHORUS)]
    return Sheet(title="", artist="", source="lrclib", sections=secs, has_chords=False)


def test_one_line_stanzas_are_joined_using_the_lyrics_breaks():
    sheet = parse_text(spaced_sheet())
    assert len(sheet.sections) == 16                    # the bug: one "Estrofa" per line
    assert regroup_stanzas(sheet.sections, [lyrics_sheet()])
    assert [len(s.lines) for s in sheet.sections] == [4, 4, 4, 4]
    assert mark_choruses(sheet.sections) == 2
    assert [s.kind for s in sheet.sections] == ["verse", "chorus", "verse", "chorus"]


def test_without_lyrics_source_lines_are_grouped_by_four():
    sheet = parse_text(spaced_sheet())
    assert regroup_stanzas(sheet.sections, [])
    assert [len(s.lines) for s in sheet.sections] == [4, 4, 4, 4]


def test_repeated_lines_get_the_chords_of_their_first_time():
    sheet = parse_text(spaced_sheet())
    regroup_stanzas(sheet.sections, [lyrics_sheet()])
    assert not sheet.sections[3].chord_sequence()
    assert fill_repeated_lines(sheet.sections) == 4
    assert sheet.sections[3].chord_sequence() == sheet.sections[1].chord_sequence()


def test_ad_libs_do_not_hide_a_repeated_line():
    secs = [Section("verse", "", [LyricLine("oh my little piece of sky", [(0, "G"), (8, "C")])]),
            Section("verse", "", [LyricLine("Oh, my little piece of sky (yeah, yeah)")])]
    assert fill_repeated_lines(secs) == 1
    assert secs[1].lines[0].chord_names == ["G", "C"]


def test_normal_sheets_are_left_alone():
    text = "\n".join(["G  C", VERSE1[0], "Em D", VERSE1[1], "", "G  C", CHORUS[0], "Em D", CHORUS[1]])
    sheet = parse_text(text)
    before = [len(s.lines) for s in sheet.sections]
    assert not regroup_stanzas(sheet.sections, [lyrics_sheet()])
    assert [len(s.lines) for s in sheet.sections] == before
