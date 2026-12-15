"""A chord sheet the user already has (text, ChordPro or tab file)."""
from __future__ import annotations

from pathlib import Path

from ..models import Sheet
from ..music.chordsheet import parse_text
from .base import Source, SourceNotFound


class LocalFile(Source):
    kind = "chords"
    terms = "The user's own file."

    def __init__(self, path: str | Path, name: str | None = None):
        self.path = Path(path)
        self.name = name or f"file:{self.path.name}"
        self.http = None

    def sheet(self, title: str, artist: str) -> Sheet:
        if not self.path.is_file():
            raise SourceNotFound(f"{self.path} does not exist")
        text = self.path.read_text(encoding="utf-8", errors="replace")
        sheet = parse_text(text, title=title, artist=artist, source=self.name, url=str(self.path))
        if not sheet.sections and not sheet.tabs:
            raise SourceNotFound(f"{self.path}: no chords, lyrics or tabs found")
        return sheet
