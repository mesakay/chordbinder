"""PDF labels in the reader's language.

Each language is one JSON file in `locales/`. A language without a file falls
back to English labels (the song content itself is still written in that
language by the agent). To add a language, copy `en.json`, translate the
values and open a pull request.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

LOCALES_DIR = Path(__file__).parent / "locales"


def available() -> list[str]:
    return sorted(p.stem for p in LOCALES_DIR.glob("*.json"))


def normalize(lang: str | None) -> str:
    """'es-AR' -> 'es', 'PT_br' -> 'pt'. Unknown codes are kept as-is."""
    return (lang or "en").replace("_", "-").split("-")[0].lower()


@lru_cache(maxsize=None)
def _load(code: str) -> dict:
    path = LOCALES_DIR / f"{code}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


@lru_cache(maxsize=None)
def labels(lang: str | None) -> dict:
    base = dict(_load("en"))
    own = _load(normalize(lang))
    for k, v in own.items():
        if isinstance(v, dict):
            base[k] = {**base.get(k, {}), **v}
        else:
            base[k] = v
    return base


def default_notation(lang: str | None) -> str:
    return labels(lang).get("notation", "american")
