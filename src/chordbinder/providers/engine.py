"""The engine: asks every provider that can answer, falls back on errors,
cross-checks the answers and reports where each value came from."""
from __future__ import annotations

import os
from dataclasses import asdict
from pathlib import Path

from .base import Provider, ProviderError, Query
from .contrast import UNVERIFIED, compare_charts, consensus
from .getsongbpm import GetSongBPM
from .http import HttpClient
from .local import LocalSources
from .lrclib import LRCLib
from .match import norm
from .musicbrainz import MusicBrainz
from .musixmatch import Musixmatch

REGISTRY: dict[str, type[Provider]] = {
    p.name: p for p in (LocalSources, MusicBrainz, GetSongBPM, Musixmatch, LRCLib)
}
DEFAULT_ORDER = ["local", "musicbrainz", "getsongbpm", "musixmatch", "lrclib"]


class Engine:
    def __init__(self, providers: list[Provider]):
        self.providers = providers
        self.attempts: list[dict] = []

    @property
    def order(self) -> list[str]:
        return [p.name for p in self.providers]

    def _ask(self, kind: str, method: str, q: Query) -> list[tuple[Provider, object]]:
        """Call `method` on every ready provider that supports `kind`.
        Failures are recorded and skipped (fallback to the next one)."""
        answers = []
        for p in self.providers:
            if kind not in p.kinds:
                continue
            why = p.available()
            if why:
                self.attempts.append({"provider": p.name, "kind": kind, "result": "skipped", "reason": why})
                continue
            try:
                res = getattr(p, method)(q)
            except ProviderError as exc:
                self.attempts.append({"provider": p.name, "kind": kind, "result": "error", "reason": str(exc)})
                continue
            empty = res is None or res == []
            self.attempts.append({"provider": p.name, "kind": kind, "result": "empty" if empty else "ok"})
            if not empty:
                answers.append((p, res))
        return answers

    # ------------------------------------------------------------------
    def versions(self, q: Query) -> list[dict]:
        seen: dict[tuple, dict] = {}
        for _, vs in self._ask("versions", "versions", q):
            for v in vs:
                k = (norm(v.artist), norm(v.title), norm(v.disambiguation))
                if k not in seen or (v.year and v.year < (seen[k]["year"] or "9999")):
                    seen[k] = asdict(v)
        return sorted(seen.values(), key=lambda v: (-v["score"], v["year"] or "9999"))

    def lyrics_link(self, q: Query) -> dict | None:
        for p, link in self._ask("lyrics_link", "lyrics_link", q):
            if link.licensed:
                return asdict(link)
        return None

    def lyrics_text(self, q: Query) -> dict | None:
        for _, lyric in self._ask("lyrics_text", "lyrics_text", q):
            if isinstance(lyric, dict) and lyric.get("text"):
                return lyric
        return None

    def lookup(self, q: Query, *, with_versions: bool = True) -> dict:
        """Everything ChordBinder can learn about one recording, cross-checked."""
        self.attempts = []
        report: dict = {"query": asdict(q)}
        if with_versions:
            report["versions"] = self.versions(q)
            if not q.artist:
                vs = report["versions"]
                artists = {norm(v["artist"]) for v in vs}
                report["needs_choice"] = len(artists) > 1
                # A clear original carries many releases; a very common title
                # (hymns, "Hallelujah"...) buries it under same-named songs.
                clear = bool(vs) and vs[0].get("earliest") and vs[0].get("releases", 0) >= 20
                report["versions_confidence"] = "high" if clear else "low"
                if not clear:
                    report["versions_note"] = ("Título muy común: la lista puede no incluir la grabación más "
                                               "conocida. Confirmá con una búsqueda web antes de ofrecer opciones.")
        if q.artist:
            evidence = [e for _, ev in self._ask("metadata", "metadata", q) for e in ev]
            fields = consensus(evidence, self.order)
            report["metadata"] = {k: asdict(v) for k, v in fields.items()}
            charts = [c for _, cs in self._ask("chords", "chords", q) for c in cs]
            key = fields["key"].value if "key" in fields and fields["key"].status != UNVERIFIED else None
            report["chords"] = compare_charts(charts, key)
            report["lyrics_link"] = self.lyrics_link(q)
            report["lyrics_text"] = self.lyrics_text(q)
            sources = []
            for v in fields.values():
                sources += v.urls
            sources += [s["url"] for s in report["chords"]["sources"] if s["url"]]
            if report["lyrics_link"]:
                sources.append(report["lyrics_link"]["url"])
            if report["lyrics_text"]:
                if report["lyrics_text"].get("url"):
                    sources.append(report["lyrics_text"]["url"])
                if report["lyrics_text"].get("attribution"):
                    sources.append(report["lyrics_text"]["attribution"])
                if report["lyrics_text"].get("copyright"):
                    sources.append(report["lyrics_text"]["copyright"])
            report["sources"] = list(dict.fromkeys(sources))
            report["attribution"] = [p.terms.attribution for p in self.providers
                                     if p.terms.attribution and any(a["provider"] == p.name and a["result"] == "ok"
                                                                    for a in self.attempts)]
        report["attempts"] = self.attempts
        report["errors"] = [a["reason"] for a in self.attempts if a["result"] == "error"]
        return report


def status(providers: list[Provider]) -> list[dict]:
    return [{"provider": p.name, "kinds": sorted(p.kinds), "ready": p.available() is None,
             "reason": p.available(), **asdict(p.terms)} for p in providers]


def build(config: dict | None = None, workspace: str | Path = "my-songbook", *,
          offline: bool = False, use_cache: bool = True, http: HttpClient | None = None,
          only: list[str] | None = None) -> Engine:
    config = config or {}
    ws = Path(workspace)
    http = http or HttpClient(ws / ".cache" / "providers", offline=offline, use_cache=use_cache)
    names = only or config.get("providers") or DEFAULT_ORDER
    disabled = set(config.get("providers_disabled") or [])
    out = []
    for n in names:
        if n in disabled or n not in REGISTRY:
            continue
        cls = REGISTRY[n]
        out.append(cls(http, config, folder=ws / "sources") if cls is LocalSources else cls(http, config))
    return Engine(out)
