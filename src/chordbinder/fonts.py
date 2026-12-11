"""Fonts: DejaVu (bundled) for Latin, Greek and Cyrillic scripts, plus an
automatic fallback font from the system for scripts DejaVu does not cover
(Chinese, Japanese, Korean...). Text is drawn in runs, switching font per
character when needed, so mixed-script lines still work.

Right-to-left scripts (Arabic, Hebrew) and scripts that need glyph shaping
(Devanagari, Thai...) are not shaped by ReportLab; see the README.
"""
from __future__ import annotations

import os
from pathlib import Path

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

FONT_DIR = Path(__file__).parent / "fonts"
FACES = {
    "Sans": "DejaVuSans.ttf",
    "Sans-B": "DejaVuSans-Bold.ttf",
    "Sans-I": "DejaVuSans-Oblique.ttf",
    "Mono": "DejaVuSansMono.ttf",
    "Mono-B": "DejaVuSansMono-Bold.ttf",
    "Mono-I": "DejaVuSansMono-Oblique.ttf",
}

# TrueType fonts with wide coverage (ReportLab cannot read CFF/OTF outlines).
FALLBACK_CANDIDATES = [
    # Windows
    ("C:/Windows/Fonts/msgothic.ttc", 0),
    ("C:/Windows/Fonts/msyh.ttc", 0),
    ("C:/Windows/Fonts/simsun.ttc", 0),
    ("C:/Windows/Fonts/malgun.ttf", None),
    ("C:/Windows/Fonts/ARIALUNI.TTF", None),
    # macOS
    ("/Library/Fonts/Arial Unicode.ttf", None),
    ("/System/Library/Fonts/Supplemental/Arial Unicode.ttf", None),
    # Linux
    ("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc", 0),
    ("/usr/share/fonts/truetype/wqy/wqy-microhei.ttc", 0),
    ("/usr/share/fonts/truetype/fonts-japanese-gothic.ttf", None),
    ("/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf", None),
    ("/usr/share/fonts/truetype/unfonts-core/UnDotum.ttf", None),
]

_registered = False
_fallback: str | None = None
_fallback_tried = False


def register() -> None:
    global _registered
    if _registered:
        return
    for name, fname in FACES.items():
        pdfmetrics.registerFont(TTFont(name, str(FONT_DIR / fname)))
    _registered = True


def _covers(font_name: str, ch: str) -> bool:
    return ord(ch) in pdfmetrics.getFont(font_name).face.charToGlyph


def _find_fallback() -> str | None:
    global _fallback, _fallback_tried
    if _fallback_tried:
        return _fallback
    _fallback_tried = True
    env = os.environ.get("CHORDBINDER_FONT")
    cands = ([(env, 0 if env.lower().endswith(".ttc") else None)] if env else []) + FALLBACK_CANDIDATES
    for path, idx in cands:
        if not path or not os.path.exists(path):
            continue
        try:
            kw = {"subfontIndex": idx} if idx is not None else {}
            pdfmetrics.registerFont(TTFont("Fallback", path, **kw))
            _fallback = "Fallback"
            break
        except Exception:  # unreadable (e.g. CFF outlines): try the next one
            continue
    return _fallback


def missing_chars(text: str, font: str = "Sans") -> set[str]:
    register()
    return {ch for ch in set(text) if ch.strip() and not _covers(font, ch)}


def runs(text: str, font: str) -> list[tuple[str, str]]:
    """Split text into (substring, font) runs."""
    register()
    out: list[tuple[str, str]] = []
    fb = None
    for ch in text:
        f = font
        if ch.strip() and not _covers(font, ch):
            fb = fb or _find_fallback()
            if fb and _covers(fb, ch):
                f = fb
        if out and out[-1][1] == f:
            out[-1] = (out[-1][0] + ch, f)
        else:
            out.append((ch, f))
    return out


def width(text: str, font: str, size: float) -> float:
    return sum(pdfmetrics.stringWidth(t, f, size) for t, f in runs(text, font))


def draw(c, x: float, y: float, text: str, font: str, size: float, align: str = "left") -> float:
    """Draw text with per-character font fallback. Returns the width drawn."""
    w = width(text, font, size)
    if align == "right":
        x -= w
    elif align == "center":
        x -= w / 2
    for t, f in runs(text, font):
        c.setFont(f, size)
        c.drawString(x, y, t)
        x += pdfmetrics.stringWidth(t, f, size)
    return w


def unsupported(text: str) -> set[str]:
    """Characters no available font can draw (they would print as boxes)."""
    miss = missing_chars(text)
    if not miss:
        return set()
    fb = _find_fallback()
    return {ch for ch in miss if not (fb and _covers(fb, ch))}
