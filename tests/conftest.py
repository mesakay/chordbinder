import json
from pathlib import Path

import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


@pytest.fixture
def example():
    def load(name):
        return json.loads((EXAMPLES / f"{name}.json").read_text(encoding="utf-8"))
    return load


def long_song(n_sections=12, lines=8):
    """Synthetic song (no real lyrics) to stress the one-page rule."""
    secs = []
    for i in range(n_sections):
        secs.append({"section": f"Part {i + 1}", "lines": [
            {"chords": "Am      F       C       G", "cue": f"line {j + 1}…"} for j in range(lines)]})
    return {"title": "Stress test", "artist": "Nobody", "lang": "en", "key": "Am", "sections": secs}
sys.path.insert(0, str(Path(__file__).parent))
