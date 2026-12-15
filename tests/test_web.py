"""The local web app: API endpoints, security checks and collection folder."""
import json
import threading

import httpx
import pytest

from chordbinder.pipeline import Request, make_song
from chordbinder.sources import MusicBrainz
from chordbinder.web.server import App, make_server
from chordbinder.web.settings import Settings

from .conftest import mock_http

MB = {"count": 2, "recordings": [
    {"id": "r1", "title": "La ruta del sur", "score": 100, "artist-credit": [{"name": "Ejemplo"}],
     "first-release-date": "1987-03-01", "releases": [{"title": "Caminos", "date": "1987-03-01"}],
     "tags": [{"name": "folk", "count": 3}]},
    {"id": "r2", "title": "La ruta del sur (en vivo)", "score": 90, "artist-credit": [{"name": "Ejemplo"}],
     "releases": [{"title": "En vivo", "date": "1990"}]},
]}
ARTISTS = {"artists": [{"id": "a1", "name": "Ejemplo", "country": "AR", "type": "Group", "score": 100,
                        "life-span": {"begin": "1982"}, "tags": [{"name": "rock", "count": 5}]}]}


@pytest.fixture
def server(tmp_path, examples):
    seen = {}

    def fake_make(req: Request, **kw):
        seen["req"] = req
        req.web = False
        req.files = req.files or [str(examples / "la-ruta-del-sur.txt")]
        return make_song(req, **kw)

    http = mock_http({"https://musicbrainz.org/ws/2/recording": (200, MB),
                      "https://musicbrainz.org/ws/2/artist": (200, ARTISTS)})
    settings = Settings(collection_dir=str(tmp_path / "coleccion"), path=str(tmp_path / "config.json"))
    app = App(settings, make=fake_make, musicbrainz=MusicBrainz(http))
    srv = make_server(app, 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    client = httpx.Client(base_url=f"http://127.0.0.1:{srv.server_address[1]}", timeout=30)
    yield client, app, seen
    srv.shutdown()
    srv.server_close()


def test_static_pages(server):
    client, _, _ = server
    r = client.get("/")
    assert r.status_code == 200 and "ChordBinder" in r.text and "text/html" in r.headers["content-type"]
    for f in ("app.js", "i18n.js", "drive.js", "styles.css", "pick.svg"):
        assert client.get(f"/static/{f}").status_code == 200
    assert client.get("/static/../server.py").status_code == 404


def test_search_and_artists(server):
    client, _, _ = server
    data = client.get("/api/search", params={"q": "ruta", "decade": "1980", "genre": "folk", "country": "AR"}).json()
    # genre + country: artists first, one entry per song (the studio version)
    # the only Argentine artist is tagged rock, not folk: the genre is relaxed and the page says so
    assert data["total"] == 1 and data["strategy"] == "artists" and data["relaxed"] == ["genre"]
    assert [i["version"] for i in data["items"]] == ["studio"]
    assert data["items"][0]["year"] == "1987" and data["items"][0]["tags"] == ["folk"]
    a = client.get("/api/artists", params={"q": "Ejemplo"}).json()["items"][0]
    assert a["name"] == "Ejemplo" and a["country"] == "AR" and a["tags"] == ["rock"]


def test_make_rerender_and_collection(server, tmp_path):
    client, app, seen = server
    r = client.post("/api/make", json={"title": "La ruta del sur", "artist": "Ejemplo", "level": "principiante",
                                       "notation": "Do"})
    assert r.status_code == 200, r.text
    job = r.json()
    assert job["pages"] == 2 and job["level"] == "beginner" and seen["req"].notation == "Do"
    pdf = client.get(job["pdf"])
    assert pdf.headers["content-type"] == "application/pdf" and pdf.content.startswith(b"%PDF")

    again = client.post("/api/rerender", json={"job": job["job"], "level": "advanced", "notation": "H",
                                               "transpose": 2}).json()
    assert again["level"] == "advanced" and again["notation"] == "H" and again["key"] == "Bm"
    assert "C#m7b5" in again["chords"]

    saved = client.post("/api/collection", json={"job": again["job"]}).json()
    assert saved["ok"]
    items = client.get("/api/collection").json()["items"]
    assert len(items) == 1 and items[0]["level"] == "advanced"
    assert client.get(f"/api/collection/{items[0]['id']}.pdf").content.startswith(b"%PDF")
    reopened = client.post(f"/api/collection/{items[0]['id']}/open", json={}).json()
    assert reopened["pages"] == 2
    assert client.post(f"/api/collection/{items[0]['id']}/delete", json={}).json()["ok"]
    assert client.get("/api/collection").json()["items"] == []
    assert (tmp_path / "coleccion" / ".papelera").is_dir()     # nothing is erased for good


def test_pasted_text_is_used(server):
    client, _, seen = server
    r = client.post("/api/make", json={"title": "Mi tema", "artist": "Yo", "text": "C      G\nhola mundo\n"})
    assert r.status_code == 200 and r.json()["chords"] == ["C", "G"]


def test_no_chords_is_reported(server, tmp_path):
    client, app, _ = server
    empty = tmp_path / "e.txt"
    empty.write_text("solo palabras\n", encoding="utf-8")

    def nothing(req):
        req.web, req.files = False, [str(empty)]
        return make_song(req)
    app.make = nothing
    r = client.post("/api/make", json={"title": "X", "artist": "Y"})
    assert r.status_code == 404 and r.json()["error"] == "no_chords" and r.json()["attempts"]


def test_settings_roundtrip(server, tmp_path):
    client, _, _ = server
    s = client.post("/api/settings", json={"google_client_id": "abc.apps.googleusercontent.com",
                                           "notation": "do", "collection_dir": str(tmp_path / "otra")}).json()
    assert s["notation"] == "Do" and s["collection_path"].endswith("otra")
    assert json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))["google_client_id"].startswith("abc")
    got = client.get("/api/settings").json()
    assert got["google_client_id"] == "abc.apps.googleusercontent.com" and "drive_folders" in got


def test_security_checks(server):
    client, _, _ = server
    assert client.get("/api/settings", headers={"Host": "evil.example"}).status_code == 403
    assert client.post("/api/make", content=b"title=x", headers={"Content-Type": "text/plain"}).status_code == 400
    assert client.get("/api/sheet/../../etc/passwd.pdf").status_code == 404
    assert client.post("/api/collection", json={"job": "../../x"}).status_code == 404


def test_find_job_reports_progress(server):
    import time
    client, _, _ = server
    r = client.post("/api/find", json={"title": "La ruta del sur", "artist": "Ejemplo", "level": "intermedio"})
    assert r.status_code == 202
    fid = r.json()["find"]
    for _ in range(100):
        st = client.get(f"/api/find/{fid}").json()
        if st["state"] != "running":
            break
        time.sleep(0.1)
    assert st["state"] == "done" and st["status"] == 200 and st["result"]["pages"] == 2
    kinds = [e["type"] for e in st["events"]]
    assert kinds[0] == "try" and "hit" in kinds and kinds[-1] == "done"
    assert client.get(f"/api/find/{fid}", params={"since": len(kinds)}).json()["events"] == []
    assert client.get("/api/find/abcdef0123456789").status_code == 404


def test_interface_translated_in_every_language():
    """Every UI text exists in the six languages (genre labels may fall back)."""
    import re
    from pathlib import Path

    src = (Path(__file__).parents[1] / "src/chordbinder/web/static/i18n.js").read_text(encoding="utf-8")
    blocks = dict(re.findall(r"\n  (\w\w): \{(.*?)\n  \},", src, re.S))
    assert set(blocks) == {"es", "en", "pt", "fr", "it", "de"}
    keys = {lang: set(re.findall(r'"([\w.]+(?: [\w.]+)*)":', body)) for lang, body in blocks.items()}
    base = {k for k in keys["es"] if not k.startswith("g.")}
    assert len(base) > 150
    for lang, ks in keys.items():
        assert base <= ks, (lang, sorted(base - ks))
    app = (Path(__file__).parents[1] / "src/chordbinder/web/static/app.js").read_text(encoding="utf-8")
    for key in set(re.findall(r'\bt\("([\w.]+\w)"', app)):
        assert key in keys["es"], key
    # t() is the translation function: a local variable named t would hide it
    import re as _re
    assert not _re.search(r"\b(const|let|var)\s+t\b|\(t\)\s*=>", app), "a local 't' shadows the translation function"
