import json

import pytest

from chordbinder import i18n, library as lib
from conftest import EXAMPLES, ROOT


@pytest.mark.parametrize("path", sorted(EXAMPLES.glob("*.json")), ids=lambda p: p.name)
def test_examples_are_valid_and_public_domain(path):
    song = json.loads(path.read_text(encoding="utf-8"))
    assert lib.validate(song) == []
    # the public repository only ships songs that may be shared
    assert song.get("license") == "public-domain"


def test_invalid_song_is_reported():
    errs = lib.validate({"title": "x", "artist": "y", "sections": [{"lines": [{"cue": "no chords"}]}]})
    assert errs


def test_lyric_and_cue_are_exclusive():
    bad = {"title": "x", "artist": "y", "sections": [{"section": "A", "lines": [{"chords": "C", "cue": "a", "lyric": "b"}]}]}
    assert lib.validate(bad)


def test_all_locales_have_the_same_keys():
    base = json.loads((i18n.LOCALES_DIR / "en.json").read_text(encoding="utf-8"))
    for code in i18n.available():
        loc = json.loads((i18n.LOCALES_DIR / f"{code}.json").read_text(encoding="utf-8"))
        assert set(loc) == set(base), code
        for k, v in base.items():
            if isinstance(v, dict):
                assert set(loc[k]) == set(v), (code, k)


def test_unknown_language_falls_back_to_english():
    assert i18n.labels("sw")["key"] == "Key"
    assert i18n.labels("es-AR")["key"] == "Tonalidad"


def test_no_pdfs_or_private_songs_in_repo():
    tracked = [p for p in ROOT.rglob("*") if ".git" not in p.parts and "my-songbook" not in p.parts]
    assert not [p for p in tracked if p.suffix.lower() == ".pdf"]
    gitignore = (ROOT / ".gitignore").read_text()
    assert "my-songbook/" in gitignore


def test_claude_md_defines_the_three_question_flow():
    text = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
    assert "Qué tema querés tocar hoy" in text
    assert "Pick the version" in text and "Pick the level" in text
    assert "SKILL.md" in text
    assert "chordbinder lookup" in text and "Never put a QR code" in text
    skill = (ROOT / ".claude" / "skills" / "chordbinder" / "SKILL.md").read_text(encoding="utf-8")
    assert "fetch-lyrics" in skill and "chordbinder prepare" in skill
    assert "my-songbook/sources/" in skill
    assert "Never scrape or reproduce complete copyrighted lyrics" in skill and "unlicensed" in skill
