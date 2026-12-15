"""Make sure the `chordbinder` package is importable; install it if not.

Run from anywhere:  python .claude/skills/chordbinder/scripts/ensure_chordbinder.py
Prints one JSON line: {"ok": true, "version": "...", "installed_now": false, "unicode_fonts": true}
"""
from __future__ import annotations

import importlib
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]          # repo root when the skill lives in the repo
GIT = "git+https://github.com/mesakay/chordbinder"


def _import():
    importlib.invalidate_caches()
    return importlib.import_module("chordbinder")


def main() -> int:
    installed_now = False
    try:
        mod = _import()
    except ImportError:
        target = ["-e", str(REPO)] if (REPO / "pyproject.toml").is_file() else [GIT]
        cmd = [sys.executable, "-m", "pip", "install", "--quiet", *target]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            print(json.dumps({"ok": False, "error": proc.stderr[-800:], "command": " ".join(cmd)}))
            return 1
        installed_now = True
        mod = _import()
    from chordbinder.pdf.fonts import fonts

    print(json.dumps({"ok": True, "version": mod.__version__, "installed_now": installed_now,
                      "python": sys.executable, "unicode_fonts": fonts().unicode}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
