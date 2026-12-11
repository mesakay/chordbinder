from chordbinder import lyrics as L


def test_lyrics_to_sections_preserves_language_and_stanzas():
    sections = L.lyrics_to_sections("行くよ\n風の中\n\nمرحبا بالعالم\n")
    assert len(sections) == 2
    assert sections[0]["type"] == "verse"
    assert sections[0]["lines"][0] == {"chordpro": "行くよ"}
    assert sections[1]["lines"][0] == {"chordpro": "مرحبا بالعالم"}


def test_user_lyrics_file_is_found(tmp_path):
    (tmp_path / "lyrics").mkdir()
    f = tmp_path / "lyrics" / "Band - Song.txt"
    f.write_text("hola", encoding="utf-8")
    assert L.user_lyrics_file(tmp_path, "Band", "Song") == f
    assert L.user_lyrics_file(tmp_path, "Band", "Other") is None


def test_no_web_lyrics_import_left():
    assert not hasattr(L, "get_lyrics")


def test_google_search_fallback_helper_is_removed():
    # A search result URL must never be used as a fake lyrics substitute in the PDF.
    assert not hasattr(L, "lyrics_search_url")
