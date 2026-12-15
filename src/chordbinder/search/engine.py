"""Run every source, degrade gracefully, and report what happened."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from ..models import Candidate, Sheet
from ..sources import REGISTRY, HttpClient, Source, SourceBlocked, SourceError, SourceNotFound
from .disambiguation import Choice, disambiguate, needs_choice


@dataclass
class Attempt:
    source: str
    status: str          # ok | not_found | blocked | error
    detail: str = ""


@dataclass
class SearchResult:
    sheets: list[Sheet] = field(default_factory=list)
    attempts: list[Attempt] = field(default_factory=list)

    @property
    def chord_sheets(self) -> list[Sheet]:
        return [s for s in self.sheets if s.has_chords]

    def report(self) -> list[dict]:
        return [a.__dict__ for a in self.attempts]


def _try(source_name: str, fn, attempts: list[Attempt]):
    try:
        out = fn()
    except SourceNotFound as e:
        attempts.append(Attempt(source_name, "not_found", str(e)))
    except SourceBlocked as e:
        attempts.append(Attempt(source_name, "blocked", str(e)))
    except SourceError as e:
        attempts.append(Attempt(source_name, "error", str(e)))
    except Exception as e:  # a broken parser must never stop the search
        attempts.append(Attempt(source_name, "error", f"{e.__class__.__name__}: {e}"))
    else:
        attempts.append(Attempt(source_name, "ok"))
        return out
    return None


def find_versions(title: str, artist: str = "", *, sources: Iterable[Source] | None = None,
                  http: HttpClient | None = None) -> tuple[list[Choice], bool, list[Attempt]]:
    """Return (choices, must_ask_user, attempts)."""
    attempts: list[Attempt] = []
    cands: list[Candidate] = []
    for src in sources if sources is not None else [REGISTRY["musicbrainz"](http)]:
        got = _try(src.name, lambda s=src: s.candidates(title, artist), attempts)
        cands.extend(got or [])
    if not cands and artist:
        cands = [Candidate(title=title, artist=artist, source="user")]
    choices = disambiguate(cands, title, artist)
    return choices, needs_choice(choices, artist), attempts


def gather(title: str, artist: str, sources: Iterable[Source]) -> SearchResult:
    """Ask every chord / lyrics source for the song; never stop on a failure."""
    res = SearchResult()
    for src in sources:
        sheet = _try(src.name, lambda s=src: s.sheet(title, artist), res.attempts)
        if sheet is not None:
            res.sheets.append(sheet)
    return res
