"""Lyrics preparation for the printable first A4 page.

Full text is currently accepted from user-provided files and public-domain
songs. Provider URLs are provenance metadata only: the renderer never turns
them into QR codes or substitutes them for lyric text.
"""
from __future__ import annotations

from pathlib import Path


def lyrics_to_sections(text: str) -> list[dict]:
    """Plain text -> ChordPro-ready sections, one per stanza (no chords yet).

    Blank-line-separated stanzas are preserved, in any language or script.
    """
    stanzas: list[list[str]] = []
    current: list[str] = []
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = raw.rstrip()
        if not line.strip():
            if current:
                stanzas.append(current)
                current = []
            continue
        current.append(line)
    if current:
        stanzas.append(current)
    return [
        {"type": "verse", "n": i, "lines": [{"chordpro": line} for line in stanza]}
        for i, stanza in enumerate(stanzas, start=1)
    ]


def user_lyrics_file(workspace: str | Path, artist: str, title: str) -> Path | None:
    """The user's own lyrics file for a song, if they saved one."""
    from .render import safe_filename
    p = Path(workspace) / "lyrics" / (safe_filename(f"{artist} - {title}") + ".txt")
    return p if p.is_file() else None

