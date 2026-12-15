"""Web app settings, kept in ~/.chordbinder/config.json.

collection_dir    where saved songs go. Default: a "ChordBinder" folder inside
                  Google Drive for desktop when it is installed (so it syncs to
                  the phone and other computers), otherwise ~/ChordBinder.
google_client_id  OAuth client id for the "Guardar en Google Drive" button.
lang, notation    defaults for new sheets.
"""
from __future__ import annotations

import json
import os
import string
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

CONFIG = Path(os.environ.get("CHORDBINDER_HOME", Path.home() / ".chordbinder")) / "config.json"
_DRIVE_NAMES = ("Mi unidad", "My Drive", "Meine Ablage", "Mon Drive", "Il mio Drive", "Meu Drive")


def detect_drive_folders() -> list[str]:
    """'My Drive' folders of Google Drive for desktop on this computer."""
    found: list[Path] = []
    if sys.platform.startswith("win"):
        for letter in string.ascii_uppercase[3:]:
            for name in _DRIVE_NAMES:
                p = Path(f"{letter}:\\{name}")
                if p.is_dir():
                    found.append(p)
    cloud = Path.home() / "Library" / "CloudStorage"
    if cloud.is_dir():
        for acc in cloud.glob("GoogleDrive-*"):
            found += [acc / n for n in _DRIVE_NAMES if (acc / n).is_dir()]
    for base in (Path.home() / "Google Drive", Path.home() / "GoogleDrive"):
        found += [base / n for n in _DRIVE_NAMES if (base / n).is_dir()]
        if base.is_dir() and not any((base / n).is_dir() for n in _DRIVE_NAMES):
            found.append(base)
    return [str(p) for p in dict.fromkeys(found)]


@dataclass
class Settings:
    collection_dir: str = ""
    google_client_id: str = ""
    lang: str = "es"
    notation: str = ""
    path: str = str(CONFIG)

    @classmethod
    def load(cls, path: Path | None = None) -> Settings:
        p = Path(path or CONFIG)
        data = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
        s = cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__ and k != "path"}, path=str(p))
        if not s.google_client_id:
            s.google_client_id = os.environ.get("CHORDBINDER_GOOGLE_CLIENT_ID", "")
        return s

    def collection_path(self) -> Path:
        if self.collection_dir:
            return Path(self.collection_dir).expanduser()
        drives = detect_drive_folders()
        return Path(drives[0]) / "ChordBinder" if drives else Path.home() / "ChordBinder"

    def public(self) -> dict:
        d = asdict(self)
        d.pop("path")
        d["collection_path"] = str(self.collection_path())
        return d

    def update(self, data: dict) -> None:
        for key in ("collection_dir", "google_client_id", "lang", "notation"):
            if key in data and isinstance(data[key], str):
                setattr(self, key, data[key].strip())
        if self.notation:
            from ..music.notation import normalize_notation
            self.notation = normalize_notation(self.notation)
        p = Path(self.path)
        p.parent.mkdir(parents=True, exist_ok=True)
        data = asdict(self)
        data.pop("path")
        p.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
