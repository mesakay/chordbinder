"""Multi-source search: find recordings, ask which one, collect sheets."""
from .disambiguation import Choice, disambiguate, format_choices
from .engine import Attempt, SearchResult, find_versions, gather

__all__ = ["Attempt", "Choice", "SearchResult", "disambiguate", "find_versions", "format_choices", "gather"]
