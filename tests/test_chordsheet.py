from chordbinder.music.chordsheet import chord_line, parse_text, section_header, to_chordpro


def test_chords_over_lyrics_keep_exact_column():
    text = "G       D\nWalking down the road\n"
    sheet = parse_text(text)
    line = sheet.sections[0].lines[0]
    assert line.lyric == "Walking down the road"
    assert line.chords == [(0, "G"), (8, "D")]
    assert line.lyric[8:].startswith("down")          # D falls exactly on "down"


def test_latin_chords_are_read_as_american():
    sheet = parse_text("Sol      Re   Mim\nuna línea de prueba\n")
    assert sheet.sections[0].lines[0].chord_names == ["G", "D", "Em"]


def test_chordpro():
    sheet = parse_text("{title: Test}\n{key: G}\n{time: 3/4}\n{soc}\n[G]Hola [D7]mun[Em]do\n{eoc}\n")
    assert sheet.title == "Test" and sheet.key == "G" and sheet.time_signature == "3/4"
    ln = sheet.sections[0].lines[0]
    assert sheet.sections[0].kind == "chorus"
    assert ln.lyric == "Hola mundo" and ln.chords == [(0, "G"), (5, "D7"), (8, "Em")]


def test_headers_in_several_languages():
    for text, kind in [("[Chorus]", "chorus"), ("Coro:", "chorus"), ("Estribillo", "chorus"),
                       ("Refrão", "chorus"), ("[Estrofa 2]", "verse"), ("Strophe 1:", "verse"),
                       ("Puente", "bridge"), ("[Solo]", "solo"), ("Intro: C G", "intro"), ("Final:", "outro")]:
        h = section_header(text)
        assert h and h[0] == kind, text


def test_lyric_is_not_a_header():
    assert section_header("Final de la noche y el mar") is None
    assert section_header("[G] [C]") is None


def test_chord_line_detection():
    assert chord_line("G   D/F#  Em  | C  (x2)")
    assert chord_line("Go down the road") is None


def test_metadata_tabs_and_sections(fixtures):
    sheet = parse_text((fixtures / "original-c-other-key.txt").read_text(encoding="utf-8"))
    assert [s.kind for s in sheet.sections] == ["intro", "verse", "chorus"]
    assert len(sheet.tabs) == 1 and len(sheet.tabs[0].lines) == 6
    capo = parse_text((fixtures / "original-b-capo.txt").read_text(encoding="utf-8"))
    assert capo.capo == 2


def test_roundtrip_chordpro(examples):
    sheet = parse_text((examples / "la-ruta-del-sur.txt").read_text(encoding="utf-8"))
    again = parse_text(to_chordpro(sheet))
    assert again.chord_sequence() == sheet.chord_sequence()
