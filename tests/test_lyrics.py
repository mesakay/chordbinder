from urllib.parse import parse_qs, urlparse

from chordbinder import lyrics as L


def test_fetches_exact_lrclib_match_and_keeps_source(monkeypatch):
    seen = []
    payload = {
        "id": 321, "trackName": "Tema / Song", "artistName": "Artista",
        "albumName": "Disco", "duration": 222, "instrumental": False,
        "plainLyrics": "Primera línea\nSegunda línea", "syncedLyrics": None,
    }

    def fake_request(url, timeout=15.0):
        seen.append((url, timeout))
        return payload

    monkeypatch.setattr(L, "_request_json", fake_request)
    result = L.get_lyrics("Tema / Song", "Artista", "Disco", timeout=9)
    assert result.record_id == 321
    assert result.plain_lyrics == "Primera línea\nSegunda línea"
    assert result.source_url.endswith("/api/get/321")
    query = parse_qs(urlparse(seen[0][0]).query)
    assert query == {"track_name": ["Tema / Song"], "artist_name": ["Artista"], "album_name": ["Disco"]}
    assert seen[0][1] == 9


def test_synced_lyrics_are_converted_to_plain_lines():
    result = L._to_result({
        "id": 5, "trackName": "Song", "artistName": "Band", "instrumental": False,
        "plainLyrics": None,
        "syncedLyrics": "[00:01.20]First line\n[00:02.40]Second line\n[00:03.00]",
    })
    assert result is not None
    assert result.plain_lyrics == "First line\nSecond line"


def test_lyrics_to_sections_preserves_language_and_stanzas():
    sections = L.lyrics_to_sections("行くよ\n風の中\n\nمرحبا بالعالم\n")
    assert len(sections) == 2
    assert sections[0]["type"] == "verse"
    assert sections[0]["lines"][0] == {"chordpro": "行くよ"}
    assert sections[1]["lines"][0] == {"chordpro": "مرحبا بالعالم"}
