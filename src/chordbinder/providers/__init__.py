"""Multi-provider engine: versions, key/tempo, chords and licensed lyric links
from several sources, with fallback, cross-checking, cache and rate limits.
See docs/proveedores.md."""
from .base import ChordChart, Evidence, LyricsLink, Provider, ProviderError, Query, Terms, Version
from .engine import DEFAULT_ORDER, REGISTRY, Engine, build, status

__all__ = ["ChordChart", "Evidence", "LyricsLink", "Provider", "ProviderError", "Query", "Terms",
           "Version", "DEFAULT_ORDER", "REGISTRY", "Engine", "build", "status"]
