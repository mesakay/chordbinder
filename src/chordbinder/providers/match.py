"""Fuzzy title/artist matching shared by providers."""
from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher

_PAREN = re.compile(r"\s*[\(\[][^)\]]*[\)\]]")
_FEAT = re.compile(r"\s+(feat\.?|ft\.?|featuring)\s+.*$", re.I)


def norm(text: str, keep_parens: bool = False) -> str:
    t = unicodedata.normalize("NFKD", text or "")
    t = "".join(c for c in t if not unicodedata.combining(c)).casefold()
    t = _FEAT.sub("", t)
    if not keep_parens:
        t = _PAREN.sub("", t)
    t = re.sub(r"^the\s+", "", t)
    t = t.replace("&", " and ")
    return re.sub(r"[^\w]+", " ", t, flags=re.UNICODE).strip()


def similarity(a: str, b: str) -> float:
    a, b = norm(a), norm(b)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    return SequenceMatcher(None, a, b).ratio()


def matches(q_title: str, q_artist: str, title: str, artist: str,
            title_min: float = 0.82, artist_min: float = 0.75) -> float:
    """Score 0..1, or 0 when it isn't the same song."""
    ts = similarity(q_title, title)
    if ts < title_min:
        return 0.0
    if not q_artist:
        return ts
    as_ = similarity(q_artist, artist)
    if as_ < artist_min:
        return 0.0
    return 0.55 * ts + 0.45 * as_
