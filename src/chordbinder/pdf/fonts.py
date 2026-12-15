"""Font selection. A Unicode TrueType font (DejaVu, Noto, Arial…) is used when
one is installed, so accents, ñ, ç, ß and the strum arrows print correctly;
otherwise the built-in Helvetica/Courier are used (Latin-1 only)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

CANDIDATES = {
    "sans": ["DejaVuSans.ttf", "NotoSans-Regular.ttf", "Arial.ttf", "arial.ttf", "LiberationSans-Regular.ttf"],
    "bold": ["DejaVuSans-Bold.ttf", "NotoSans-Bold.ttf", "Arial Bold.ttf", "arialbd.ttf",
             "LiberationSans-Bold.ttf"],
    "mono": ["DejaVuSansMono.ttf", "NotoSansMono-Regular.ttf", "Courier New.ttf", "cour.ttf",
             "LiberationMono-Regular.ttf"],
    "monobold": ["DejaVuSansMono-Bold.ttf", "NotoSansMono-Bold.ttf", "Courier New Bold.ttf", "courbd.ttf",
                 "LiberationMono-Bold.ttf"],
}
SEARCH_DIRS = [
    os.environ.get("CHORDBINDER_FONT_DIR", ""),
    "/usr/share/fonts", "/usr/local/share/fonts", str(Path.home() / ".fonts"),
    str(Path.home() / ".local/share/fonts"), "/Library/Fonts", "/System/Library/Fonts",
    str(Path.home() / "Library/Fonts"), "C:/Windows/Fonts",
]
FALLBACK = {"sans": "Helvetica", "bold": "Helvetica-Bold", "mono": "Courier", "monobold": "Courier-Bold"}


@dataclass
class FontSet:
    sans: str
    bold: str
    mono: str
    monobold: str
    unicode: bool


def _find(name: str) -> Path | None:
    for d in SEARCH_DIRS:
        if not d or not os.path.isdir(d):
            continue
        for root, _dirs, files in os.walk(d):
            if name in files:
                return Path(root) / name
    return None


_cache: FontSet | None = None


def fonts() -> FontSet:
    global _cache
    if _cache:
        return _cache
    chosen = {}
    for role, names in CANDIDATES.items():
        chosen[role] = FALLBACK[role]
        for n in names:
            path = _find(n)
            if path:
                font_name = f"CB-{role}"
                try:
                    pdfmetrics.registerFont(TTFont(font_name, str(path)))
                except Exception:
                    continue
                chosen[role] = font_name
                break
    uni = all(v.startswith("CB-") for v in chosen.values())
    if not uni:   # never mix a Unicode body with Latin-1 fallbacks
        chosen = dict(FALLBACK)
    _cache = FontSet(**chosen, unicode=uni)
    return _cache


def safe(text: str, fs: FontSet) -> str:
    """Replace characters the built-in fonts cannot draw."""
    if fs.unicode:
        return text
    text = text.replace("↓", "v").replace("↑", "^").replace("—", "-").replace("…", "...").replace("→", "->")
    return text.encode("latin-1", "replace").decode("latin-1")
