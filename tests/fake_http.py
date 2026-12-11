"""Offline stand-ins for the provider APIs, shaped like their real responses.
No real lyrics: LRCLIB's lyric fields hold a marker string so tests can prove
ChordBinder never keeps them."""
from __future__ import annotations

import io
import json
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

MB_WONDERWALL = {"recordings": [
    {"id": "mb-1", "score": 100, "title": "Wonderwall", "length": 258773, "disambiguation": "",
     "first-release-date": "1995-10-02",
     "artist-credit": [{"name": "Oasis", "joinphrase": ""}],
     "releases": [{"title": "(What's the Story) Morning Glory?", "date": "1995-10-02", "status": "Official",
                   "release-group": {"primary-type": "Album"}}]},
    {"id": "mb-2", "score": 98, "title": "Wonderwall", "length": 259000, "disambiguation": "",
     "first-release-date": "1998-11-02", "artist-credit": [{"name": "Oasis"}],
     "releases": [{"title": "Stop the Clocks", "date": "2006-11-20", "status": "Official",
                   "release-group": {"primary-type": "Album", "secondary-types": ["Compilation"]}}]},
    {"id": "mb-3", "score": 95, "title": "Wonderwall", "length": 243000, "disambiguation": "",
     "first-release-date": "2003-07-08", "artist-credit": [{"name": "Ryan Adams"}],
     "releases": [{"title": "Love Is Hell", "date": "2003-07-08", "status": "Official",
                   "release-group": {"primary-type": "EP"}}]},
    {"id": "mb-4", "score": 90, "title": "Wonderwall", "length": 300000, "disambiguation": "live, 2009",
     "first-release-date": "2009-01-01", "artist-credit": [{"name": "Oasis"}], "releases": []},
    {"id": "mb-6", "score": 100, "title": "Wonderwall", "length": 255000, "disambiguation": "",
     "first-release-date": "1996-03-01", "artist-credit": [{"name": "Oasis"}],
     "releases": [{"title": "Sound Check Volume 2", "date": "1996-03-01", "status": "Promotion",
                   "release-group": {"primary-type": "Album"}}]},
    {"id": "mb-7", "score": 100, "title": "Wonderwall", "length": 258000, "disambiguation": "",
     "first-release-date": "1995-10-30", "artist-credit": [{"name": "Oasis"}],
     "releases": [{"title": "Wonderwall", "date": "1995-10-30", "status": "Official",
                   "release-group": {"primary-type": "Single"}},
                  {"title": "Time Flies… 1994–2009", "date": "2010-06-14", "status": "Official",
                   "release-group": {"primary-type": "Album", "secondary-types": ["Compilation"]}}]},
    {"id": "mb-8", "score": 100, "title": "Wonderwall", "length": 192000, "disambiguation": "",
     "first-release-date": "2012-01-01", "artist-credit": [{"name": "Allred"}],
     "releases": [{"title": "Covers", "date": "2012", "status": "Official",
                   "release-group": {"primary-type": "Album"}}]},
    {"id": "mb-9", "score": 100, "title": "Wonderwall", "length": 250000, "disambiguation": "",
     "first-release-date": "1996-01-01", "artist-credit": [{"name": "Oasis"}],
     "releases": [{"title": "Live at Knebworth", "date": "1996-08-10", "status": "Official",
                   "release-group": {"primary-type": "Album", "secondary-types": ["Live"]}}]},
    {"id": "mb-5", "score": 80, "title": "Wonderwall Remix", "length": 200000,
     "artist-credit": [{"name": "DJ Nobody"}], "releases": []},
]}

LRCLIB = [{"id": 77, "trackName": "Wonderwall", "artistName": "Oasis",
           "albumName": "(What's the Story) Morning Glory?", "duration": 258.0, "instrumental": False,
           "plainLyrics": "SECRET LYRIC LINE", "syncedLyrics": "[00:01.00]SECRET LYRIC LINE"}]

GSB_SEARCH = {"search": [{"id": "g1", "title": "Wonderwall", "uri": "https://getsongbpm.com/song/wonderwall/g1",
                          "artist": {"name": "Oasis"}}]}
GSB_SONG = {"song": {"id": "g1", "title": "Wonderwall", "uri": "https://getsongbpm.com/song/wonderwall/g1",
                     "tempo": "87", "time_sig": "4/4", "key_of": "F♯m", "artist": {"name": "Oasis"}}}

MXM = {"message": {"header": {"status_code": 200}, "body": {"track": {
    "track_id": 1, "track_name": "Wonderwall", "artist_name": "Oasis",
    "album_name": "(What's the Story) Morning Glory?", "track_length": 258, "has_lyrics": 1,
    "instrumental": 0, "track_share_url": "https://www.musixmatch.com/lyrics/Oasis/Wonderwall?utm_source=x",
    "lyrics_body": "SECRET LYRIC LINE"}}}}


class _Resp(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


class FakeWeb:
    """routes: {substring_of_url: payload | int(status code) | Exception}"""

    def __init__(self, routes):
        self.routes = routes
        self.calls: list[str] = []
        self.headers: list[dict] = []

    def __call__(self, request, timeout=None):
        url = request.full_url
        self.calls.append(url)
        self.headers.append(dict(request.header_items()))
        for key, payload in self.routes.items():
            if key in url:
                if callable(payload) and not isinstance(payload, type):
                    payload = payload(url)
                if isinstance(payload, Exception):
                    raise payload
                if isinstance(payload, int):
                    raise HTTPError(url, payload, "err", {"Retry-After": "0"}, None)
                return _Resp(json.dumps(payload).encode())
        raise HTTPError(url, 404, "not found", {}, None)


def wonderwall_routes():
    def gsb(url):
        q = parse_qs(urlsplit(url).query)
        assert q.get("api_key"), "GetSongBPM needs the key"
        return GSB_SONG if "/song/" in url else GSB_SEARCH
    def mxm(url):
        if "track.lyrics.get" in url:
            return {"message": {"header": {"status_code": 200}, "body": {"lyrics": {
                "lyrics_body": "AUTHORIZED TEST VERSE\nAUTHORIZED TEST CHORUS",
                "lyrics_copyright": "Test copyright attribution", "restricted": 0,
                "lyrics_language": "en", "backlink_url": "https://www.musixmatch.com/lyrics/Oasis/Wonderwall"
            }}}}
        return MXM
    return {"musicbrainz.org": MB_WONDERWALL, "lrclib.net": LRCLIB,
            "getsongbpm.com": gsb, "musixmatch.com": mxm}


def fake_engine_http(monkeypatch, routes=None):
    """Make every HttpClient created by the engine use FakeWeb and never sleep."""
    from chordbinder.providers import http as H
    web = FakeWeb(routes or wonderwall_routes())
    orig = H.HttpClient.__init__

    def init(self, *a, **kw):
        kw.setdefault("opener", web)
        kw.setdefault("sleep", lambda s: None)
        orig(self, *a, **kw)
    monkeypatch.setattr(H.HttpClient, "__init__", init)
    return web
