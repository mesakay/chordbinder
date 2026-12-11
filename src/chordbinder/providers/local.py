"""Evidence saved on disk by the agent or the user.

Chord sites (Cifraclub, LaCuerda, Ultimate Guitar, Songsterr...) have no
public API and their terms don't allow automated downloading. The agent
reads them in a browser, like a person would, and saves what it read as one
JSON file per source in `my-songbook/sources/`:

    {"title": "Wonderwall", "artist": "Oasis", "provider": "cifraclub",
     "url": "https://...", "key": "F#m", "capo": 2, "tempo": 87,
     "sections": {"intro": ["Em7", "G", "Dsus4", "A7sus4"], ...},
     "tabs": [...]}

Each file counts as one independent source when chords are cross-checked.
Lyric text is never read from these files.
"""
from __future__ import annotations

import json
from pathlib import Path

from .base import ChordChart, Evidence, Provider, Query, Terms
from .match import matches


class LocalSources(Provider):
    name = "local"
    kinds = frozenset({"metadata", "chords", "lyrics_link"})
    terms = Terms(access="local", rate_limit_s=0.0,
                  note="Acordes y tabs que el agente leyó en el navegador (Cifraclub, LaCuerda...) "
                       "guardados en my-songbook/sources/, uno por fuente.")

    def __init__(self, http=None, config=None, folder: str | Path = "my-songbook/sources"):
        super().__init__(http, config)
        self.folder = Path(folder)

    def available(self):
        return None

    def _files(self, q: Query) -> list[dict]:
        out = []
        if not self.folder.is_dir():
            return out
        for f in sorted(self.folder.glob("*.json")):
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(d, dict) and matches(q.title, q.artist, d.get("title", ""), d.get("artist", "")):
                d.setdefault("provider", f.stem)
                out.append(d)
        return out

    @staticmethod
    def _label(d: dict) -> str:
        return str(d.get("provider") or "local")

    def metadata(self, q: Query) -> list[Evidence]:
        out = []
        for d in self._files(q):
            for field in ("key", "tempo", "time_signature", "tuning", "capo"):
                if d.get(field) not in (None, ""):
                    out.append(Evidence(field, d[field], self._label(d), d.get("url", "")))
        return out

    def chords(self, q: Query) -> list[ChordChart]:
        return [ChordChart(provider=self._label(d), url=d.get("url", ""), key=d.get("key", ""),
                           capo=int(d.get("capo") or 0), sections=dict(d.get("sections") or {}),
                           tabs=list(d.get("tabs") or []))
                for d in self._files(q) if d.get("sections")]

    def lyrics_link(self, q: Query):
        from .base import LyricsLink
        for d in self._files(q):
            if d.get("lyrics_url") and d.get("lyrics_licensed"):
                return LyricsLink(d["lyrics_url"], self._label(d), licensed=True)
        return None
