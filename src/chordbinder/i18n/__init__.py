"""Translations for printed labels. English is the fallback for missing keys."""
from __future__ import annotations

import json
from functools import cache
from importlib import resources

DEFAULT_NOTATION = {"es": "Do", "pt": "Do", "it": "Do", "fr": "Do", "de": "H"}


def _merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in over.items():
        out[k] = _merge(base[k], v) if isinstance(v, dict) and isinstance(base.get(k), dict) else v
    return out


@cache
def labels(lang: str = "es") -> dict:
    root = resources.files(__package__)
    en = json.loads((root / "en.json").read_text(encoding="utf-8"))
    code = (lang or "en").split("-")[0].lower()
    f = root / f"{code}.json"
    if code == "en" or not f.is_file():
        return en
    return _merge(en, json.loads(f.read_text(encoding="utf-8")))


def available() -> list[str]:
    return sorted(p.name[:-5] for p in resources.files(__package__).iterdir() if p.name.endswith(".json"))


def note_text(note: str, lang: str) -> str:
    """Notes are stored as '@code:arg1|arg2' so they can be printed in any
    language; free text is returned unchanged."""
    if not note.startswith("@"):
        return note
    code, _, args = note[1:].partition(":")
    L = labels(lang)
    tpl = L["notes"].get(code)
    if not tpl:
        return note
    # section kinds ("chorus") are printed in the sheet's language ("Estribillo")
    parts = [L["sections"].get(a[6:], a[6:]) or a[6:] if a.startswith("§kind:") else a for a in args.split("|")]
    return tpl.format(*parts) if args else tpl
