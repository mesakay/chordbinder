"""Common types for song-data providers.

Every value a provider returns travels with the provider name and the URL it
came from, so the engine can cross-check sources and the PDF can list them.
"""
from __future__ import annotations

from dataclasses import dataclass, field

KINDS = ("versions", "metadata", "lyrics_link", "lyrics_text", "chords")


class ProviderError(RuntimeError):
    """A provider could not answer (network, rate limit, bad data...)."""


@dataclass(frozen=True)
class Terms:
    """How a source may be used. Shown by `chordbinder providers`."""
    access: str                 # "api", "local"
    terms_url: str = ""
    rate_limit_s: float = 1.0   # minimum seconds between requests to the host
    attribution: str = ""       # text/link that must accompany the data
    lyrics_text: bool = False   # may full lyric text be stored/printed?
    note: str = ""


@dataclass(frozen=True)
class Query:
    title: str
    artist: str = ""
    album: str = ""
    duration: int | None = None   # seconds, to pick the right recording
    lang: str = ""


@dataclass(frozen=True)
class Version:
    title: str
    artist: str
    year: str = ""
    album: str = ""
    duration: int | None = None
    disambiguation: str = ""     # "acoustic", "live", ...
    provider: str = ""
    url: str = ""
    score: float = 0.0
    kind: str = ""               # "studio", "compilation", "unknown"
    releases: int = 0            # how many releases carry it (a popularity hint)
    earliest: bool = False       # the first recording of this title in the list


@dataclass(frozen=True)
class Evidence:
    field: str          # "key", "tempo", "duration", "album", "year", "time_signature", "instrumental"
    value: object
    provider: str
    url: str = ""


@dataclass(frozen=True)
class LyricsLink:
    url: str
    provider: str
    licensed: bool
    note: str = ""


@dataclass
class ChordChart:
    """Chords for a recording, section by section, as one source reads them."""
    provider: str
    url: str
    key: str = ""
    capo: int = 0
    sections: dict[str, list[str]] = field(default_factory=dict)  # "verse": ["Em7", "G", ...]
    tabs: list[dict] = field(default_factory=list)


class Provider:
    name = "provider"
    kinds: frozenset[str] = frozenset()
    terms = Terms(access="api")
    key_env: str | None = None      # environment variable holding the API key

    def __init__(self, http=None, config: dict | None = None):
        self.http = http
        self.config = config or {}

    # -- configuration ----------------------------------------------------
    def api_key(self) -> str | None:
        import os
        if not self.key_env:
            return None
        keys = self.config.get("provider_keys") or {}
        return os.environ.get(self.key_env) or keys.get(self.name)

    def available(self) -> str | None:
        """None when ready to use, otherwise the reason it can't be used."""
        if self.key_env and not self.api_key():
            return f"falta la clave ({self.key_env})"
        return None

    # -- answers (override what the provider supports) ----------------------
    def versions(self, q: Query) -> list[Version]:
        return []

    def metadata(self, q: Query) -> list[Evidence]:
        return []

    def lyrics_link(self, q: Query) -> LyricsLink | None:
        return None

    def lyrics_text(self, q: Query) -> dict | None:
        """Full lyric text only when the provider's terms permit its use."""
        return None

    def chords(self, q: Query) -> list[ChordChart]:
        return []
