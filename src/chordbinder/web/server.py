"""Local web app: `chordbinder web` opens ChordBinder in Chrome.

Everything runs on the user's computer: the browser talks to this small
server on 127.0.0.1, which searches the sources, cross-checks them and makes
the two-page PDF with the same code as the CLI. The personal collection is a
folder (by default inside Google Drive for desktop when it is installed, so
it syncs to every device) and, optionally, the user's Google Drive through
the browser (see static/drive.js).
"""
from __future__ import annotations

import inspect
import json
import mimetypes
import os
import re
import secrets
import shutil
import socket
import tempfile
import threading
import time
import webbrowser
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .. import __version__
from ..i18n import DEFAULT_NOTATION
from ..models import Song
from ..music.levels import adapt, normalize_level
from ..music.notation import normalize_notation
from ..pdf import render_pdf
from ..pipeline import NoChordsFound, Request, make_song
from ..search.disambiguation import VERSION_LABELS
from ..search.discover import Discoverer, ListenBrainz
from ..sources import HttpClient, MusicBrainz, SourceError
from ..sources.cache import DiskCache
from .settings import Settings, detect_drive_folders

_ID = re.compile(r"^[a-f0-9]{8,32}$")


class App:
    """State shared by every request: settings, generated sheets, sources."""

    def __init__(self, settings: Settings, *, make=make_song, musicbrainz: MusicBrainz | None = None):
        self.settings = settings
        self.make = make
        # API answers kept on disk for two weeks: a repeated search is instant, also after a restart
        self.mb = musicbrainz or MusicBrainz(HttpClient(min_interval=1.1, cache=DiskCache()))
        self.discoverer = Discoverer(self.mb, ListenBrainz(self.mb.http))
        self.finds: dict[str, dict] = {}
        self.work = Path(tempfile.mkdtemp(prefix="chordbinder-web-"))
        self.jobs: dict[str, dict] = {}
        self.lock = threading.Lock()

    # ------------------------------------------------------------ search
    def search(self, q: dict) -> dict:
        decade = int(q["decade"]) if q.get("decade", "").isdigit() else None
        offset = int(q.get("offset") or 0)
        found = self.discoverer.discover(text=q.get("q", ""), title=q.get("title", ""), artist=q.get("artist", ""),
                                         decade=decade, genre=q.get("genre", ""), country=q.get("country", ""),
                                         artist_id=q.get("artist_id", ""), limit=40, offset=offset)
        items = [{"title": c.title, "artist": c.artist, "album": c.album, "year": c.year,
                  "version": c.version, "version_label": VERSION_LABELS["es"].get(c.version, c.version),
                  "tags": c.tags, "length": c.length, "id": c.ref} for c in found.items]
        return {"items": items, "total": found.total, "offset": offset, "relaxed": found.relaxed,
                "strategy": found.strategy}

    def artists(self, q: dict) -> dict:
        return {"items": self.mb.artists(q.get("q", ""))}

    # -------------------------------------------------------------- make
    def _new_job(self, song: Song, full: dict, report: dict) -> dict:
        job = secrets.token_hex(8)
        folder = self.work / job
        folder.mkdir()
        fit = render_pdf(song, str(folder / "sheet.pdf"))
        (folder / "full.json").write_text(json.dumps(full, ensure_ascii=False), encoding="utf-8")
        info = {"job": job, "pdf": f"/api/sheet/{job}.pdf", "pages": fit.pages, "title": song.title,
                "artist": song.artist, "key": song.key, "capo": song.capo, "level": song.level,
                "notation": song.notation, "lang": song.lang, "chords": song.chords_used(),
                "notes": song.notes, "tabs": len(song.tabs), "album": song.album, "year": song.year,
                "attempts": report.get("attempts", []), "primary": report.get("crosscheck", {}).get("primary")}
        with self.lock:
            self.jobs[job] = info
        return info

    def _request(self, body: dict) -> Request | None:
        title = (body.get("title") or "").strip()
        artist = (body.get("artist") or "").strip()
        if not title or not artist:
            return None
        lang = body.get("lang") or self.settings.lang
        files = []
        if (body.get("text") or "").strip():
            pasted = self.work / f"pasted-{secrets.token_hex(4)}.txt"
            pasted.write_text(body["text"], encoding="utf-8")
            files.append(str(pasted))
        urls = [u for u in (body.get("urls") or []) if isinstance(u, str) and u.startswith(("http://", "https://"))]
        return Request(title=title, artist=artist, level=normalize_level(body.get("level")),
                       notation=body.get("notation") or self.settings.notation or DEFAULT_NOTATION.get(lang, "C"),
                       lang=lang, files=files, urls=urls, album=body.get("album") or "",
                       year=str(body.get("year") or ""), web=not body.get("offline"))

    def _run(self, req: Request, on_event=None) -> tuple[int, dict]:
        try:
            params = inspect.signature(self.make).parameters
            takes_events = "on_event" in params or any(p.kind is p.VAR_KEYWORD for p in params.values())
            if on_event is not None and takes_events:
                song, report = self.make(req, on_event=on_event)
            else:
                song, report = self.make(req)
        except NoChordsFound as e:
            return 404, {"error": "no_chords", "attempts": e.result.report(),
                         "message": "Ninguna fuente devolvió acordes para este tema."}
        full = report.pop("full_song", None) or song.to_dict()
        return 200, self._new_job(song, full, report)

    def make_sheet(self, body: dict) -> tuple[int, dict]:
        req = self._request(body)
        if req is None:
            return 400, {"error": "missing", "message": "Falta el tema o el artista."}
        return self._run(req)

    # ------------------------------------------- agent search (background)
    def start_find(self, body: dict) -> tuple[int, dict]:
        """Start the search agent in the background; the page polls
        :meth:`find_status` and shows every step ("sigo buscando en …")."""
        req = self._request(body)
        if req is None:
            return 400, {"error": "missing", "message": "Falta el tema o el artista."}
        fid = secrets.token_hex(8)
        state = {"state": "running", "events": [], "status": None, "result": None, "started": time.time()}
        with self.lock:
            # forget finished searches older than an hour
            for k in [k for k, v in self.finds.items() if time.time() - v["started"] > 3600]:
                self.finds.pop(k, None)
            self.finds[fid] = state

        def on_event(ev: dict) -> None:
            with self.lock:
                state["events"].append(ev)

        def work() -> None:
            try:
                status, result = self._run(req, on_event)
            except Exception as e:  # noqa: BLE001 - report, never kill the server
                status, result = 500, {"error": "internal", "message": f"{e.__class__.__name__}: {e}"}
            with self.lock:
                state.update(state="done" if status == 200 else "failed", status=status, result=result)

        threading.Thread(target=work, daemon=True, name=f"find-{fid}").start()
        return 202, {"find": fid}

    def find_status(self, fid: str, since: int = 0) -> tuple[int, dict]:
        with self.lock:
            state = self.finds.get(fid)
            if state is None:
                return 404, {"error": "unknown_find"}
            return 200, {"state": state["state"], "events": state["events"][since:], "next": len(state["events"]),
                         "status": state["status"], "result": state["result"]}

    def rerender(self, body: dict) -> tuple[int, dict]:
        job = body.get("job", "")
        if not _ID.match(job) or job not in self.jobs:
            return 404, {"error": "unknown_job"}
        full = json.loads((self.work / job / "full.json").read_text(encoding="utf-8"))
        song = Song.from_dict(full)
        if body.get("notation"):
            song.notation = normalize_notation(body["notation"])
        if body.get("lang"):
            song.lang = body["lang"]
        level = normalize_level(body.get("level") or song.level)
        song = adapt(song, level)
        if body.get("transpose"):
            from ..cli import _transpose_song
            song = _transpose_song(song, int(body["transpose"]))
        prev = self.jobs[job]
        return 200, self._new_job(song, full, {"attempts": prev.get("attempts", []),
                                               "crosscheck": {"primary": prev.get("primary")}})

    # -------------------------------------------------------- collection
    def _index_path(self) -> Path:
        return self.settings.collection_path() / "collection.json"

    def collection(self) -> dict:
        p = self._index_path()
        items = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else []
        folder = self.settings.collection_path()
        items = [i for i in items if (folder / i["file"]).is_file()]
        return {"items": items, "folder": str(folder)}

    def save(self, body: dict) -> tuple[int, dict]:
        job = body.get("job", "")
        if not _ID.match(job) or job not in self.jobs:
            return 404, {"error": "unknown_job"}
        info = self.jobs[job]
        folder = self.settings.collection_path()
        folder.mkdir(parents=True, exist_ok=True)
        base = _safe(f"{info['artist']} - {info['title']} ({info['level']}, {info['notation']})")
        shutil.copyfile(self.work / job / "sheet.pdf", folder / f"{base}.pdf")
        shutil.copyfile(self.work / job / "full.json", folder / f"{base}.json")
        data = self.collection()["items"]
        item_id = secrets.token_hex(6)
        data = [i for i in data if i["file"] != f"{base}.pdf"]
        data.append({"id": item_id, "file": f"{base}.pdf", "song": f"{base}.json", "title": info["title"],
                     "artist": info["artist"], "level": info["level"], "notation": info["notation"],
                     "key": info["key"], "capo": info["capo"], "year": info.get("year", ""),
                     "added": date.today().isoformat()})
        self._index_path().write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        return 200, {"ok": True, "id": item_id, "file": str(folder / f"{base}.pdf")}

    def delete(self, item_id: str) -> tuple[int, dict]:
        data = self.collection()["items"]
        keep = [i for i in data if i["id"] != item_id]
        if len(keep) == len(data):
            return 404, {"error": "not_found"}
        gone = next(i for i in data if i["id"] == item_id)
        folder = self.settings.collection_path()
        trash = folder / ".papelera"
        trash.mkdir(exist_ok=True)
        for name in (gone["file"], gone.get("song", "")):
            if name and (folder / name).is_file():
                shutil.move(str(folder / name), str(trash / name))
        self._index_path().write_text(json.dumps(keep, ensure_ascii=False, indent=1), encoding="utf-8")
        return 200, {"ok": True}

    def open_saved(self, item_id: str) -> tuple[int, dict]:
        """Load a saved song as a job so it can be re-rendered or uploaded."""
        item = next((i for i in self.collection()["items"] if i["id"] == item_id), None)
        if not item or not item.get("song"):
            return 404, {"error": "not_found"}
        full = json.loads((self.settings.collection_path() / item["song"]).read_text(encoding="utf-8"))
        song = adapt(Song.from_dict(full), item["level"])
        song.notation = item["notation"]
        return 200, self._new_job(song, full, {})


def _safe(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|]+', "", name).strip()[:150] or "tema"


# ---------------------------------------------------------------- HTTP
class Handler(BaseHTTPRequestHandler):
    app: App
    server_version = f"ChordBinder/{__version__}"

    def log_message(self, fmt, *args):  # quiet console
        pass

    # security: only answer requests addressed to this machine
    def _host_ok(self) -> bool:
        host = (self.headers.get("Host") or "").split(":")[0]
        return host in ("127.0.0.1", "localhost")

    def _json(self, status: int, data) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _file(self, path: Path, ctype: str | None = None, download: str | None = None) -> None:
        if not path.is_file():
            return self._json(404, {"error": "not_found"})
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype or mimetypes.guess_type(path.name)[0] or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        if download:
            self.send_header("Content-Disposition", f'inline; filename="{download}"')
        self.end_headers()
        self.wfile.write(data)

    def _body(self) -> dict:
        if not (self.headers.get("Content-Type") or "").startswith("application/json"):
            raise ValueError("JSON body required")
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}") if n else {}

    def do_GET(self):  # noqa: N802
        if not self._host_ok():
            return self._json(403, {"error": "forbidden_host"})
        url = urlsplit(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        path = url.path
        app = self.app
        try:
            if path in ("/", "/index.html"):
                return self._static("index.html")
            if path.startswith("/static/"):
                return self._static(path[len("/static/"):])
            if path == "/api/search":
                return self._json(200, app.search(q))
            if path == "/api/artists":
                return self._json(200, app.artists(q))
            if path == "/api/settings":
                return self._json(200, app.settings.public() | {"version": __version__,
                                                                 "drive_folders": detect_drive_folders()})
            if path == "/api/collection":
                return self._json(200, app.collection())
            m = re.match(r"^/api/find/([a-f0-9]+)$", path)
            if m:
                since = int(q["since"]) if q.get("since", "").isdigit() else 0
                return self._json(*app.find_status(m.group(1), since))
            m = re.match(r"^/api/sheet/([a-f0-9]+)\.pdf$", path)
            if m and m.group(1) in app.jobs:
                info = app.jobs[m.group(1)]
                return self._file(app.work / m.group(1) / "sheet.pdf", "application/pdf",
                                  _safe(f"{info['artist']} - {info['title']}") + ".pdf")
            m = re.match(r"^/api/collection/([a-f0-9]+)\.pdf$", path)
            if m:
                item = next((i for i in app.collection()["items"] if i["id"] == m.group(1)), None)
                if item:
                    return self._file(app.settings.collection_path() / item["file"], "application/pdf", item["file"])
            return self._json(404, {"error": "not_found"})
        except SourceError as e:
            return self._json(502, {"error": "source", "message": str(e)})

    def do_POST(self):  # noqa: N802
        if not self._host_ok():
            return self._json(403, {"error": "forbidden_host"})
        try:
            body = self._body()
        except (ValueError, json.JSONDecodeError):
            return self._json(400, {"error": "bad_request"})
        path = urlsplit(self.path).path
        app = self.app
        try:
            if path == "/api/make":
                return self._json(*app.make_sheet(body))
            if path == "/api/find":
                return self._json(*app.start_find(body))
            if path == "/api/rerender":
                return self._json(*app.rerender(body))
            if path == "/api/collection":
                return self._json(*app.save(body))
            if path == "/api/settings":
                app.settings.update(body)
                return self._json(200, app.settings.public())
            m = re.match(r"^/api/collection/([a-f0-9]+)/(open|delete)$", path)
            if m:
                return self._json(*(app.open_saved(m.group(1)) if m.group(2) == "open" else app.delete(m.group(1))))
            return self._json(404, {"error": "not_found"})
        except ValueError as e:
            return self._json(400, {"error": "bad_request", "message": str(e)})
        except SourceError as e:
            return self._json(502, {"error": "source", "message": str(e)})

    def _static(self, name: str):
        root = resources.files("chordbinder.web") / "static"
        if ".." in name or name.startswith("/"):
            return self._json(404, {"error": "not_found"})
        target = root / name
        if not target.is_file():
            return self._json(404, {"error": "not_found"})
        data = target.read_bytes()
        self.send_response(200)
        ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype.endswith("javascript"):
            ctype += "; charset=utf-8"
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)


class _Server(ThreadingHTTPServer):
    # Windows lets several programs share a port with SO_REUSEADDR: an old ChordBinder
    # left open would keep answering. Ask for the port exclusively instead.
    allow_reuse_address = os.name != "nt"
    daemon_threads = True

    def server_bind(self):
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def make_server(app: App, port: int = 8765) -> ThreadingHTTPServer:
    handler = type("BoundHandler", (Handler,), {"app": app})
    return _Server(("127.0.0.1", port), handler)


def running_version(port: int) -> str | None:
    """Version of a ChordBinder already answering on ``port`` (None if none)."""
    import urllib.request
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/settings", timeout=2) as r:
            return json.loads(r.read().decode("utf-8")).get("version") or "?"
    except (OSError, ValueError):
        return None


def open_browser(url: str) -> None:
    """Prefer Chrome; fall back to the default browser."""
    for name in ("chrome", "google-chrome", "chromium", "windows-default", "macosx"):
        try:
            webbrowser.get(name).open(url)
            return
        except webbrowser.Error:
            continue
    webbrowser.open(url)


def serve(port: int = 8765, *, browser: bool = True, settings: Settings | None = None) -> None:
    other = running_version(port)
    if other == __version__:
        print(f"ChordBinder {__version__} ya está abierto: lo muestro en el navegador.")
        if browser:
            open_browser(f"http://localhost:{port}/")
        return
    if other:
        print(f"ATENCIÓN: hay otra ChordBinder (versión {other}) abierta en el puerto {port}.")
        print("Cerrá esa ventana negra cuando puedas. Esta versión se abre en otro puerto.")
    app = App(settings or Settings.load())
    srv = None
    for p in [port] + list(range(port + 1, port + 20)):
        try:
            srv = make_server(app, p)
            break
        except OSError:
            continue
    if srv is None:
        raise OSError(f"no free port between {port} and {port + 19}")
    url = f"http://localhost:{srv.server_address[1]}/"
    print(f"ChordBinder {__version__} → {url}  (Ctrl+C para cerrar)")
    print(f"Colección: {app.settings.collection_path()}")
    if browser:
        threading.Timer(0.6, open_browser, args=(url,)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
        shutil.rmtree(app.work, ignore_errors=True)
        time.sleep(0.1)
