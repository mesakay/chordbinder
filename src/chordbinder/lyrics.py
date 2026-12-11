"""Lyrics lookup adapters.

The first adapter uses LRCLIB's public API. Provider access is deliberately
isolated here so licensed providers (for example, a publisher/Musixmatch
account supplied by the application owner) can be added without changing the
song model or PDF renderer.

LRCLIB is a best-effort catalog, not a guarantee that every recording or
language exists. Results are kept in the user's private ``my-songbook`` folder.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

API_BASE = "https://lrclib.net/api"
USER_AGENT = "ChordBinder/1.1.0 (https://github.com/mesakay/chordbinder)"


class LyricsLookupError(RuntimeError):
    """A provider request failed or did not return usable lyrics."""


@dataclass(frozen=True)
class LyricsResult:
    provider: str
    record_id: int | None
    title: str
    artist: str
    album: str
    duration: int | None
    plain_lyrics: str
    synced_lyrics: str | None = None

    @property
    def source_url(self) -> str:
        return (f"https://lrclib.net/api/get/{self.record_id}"
                if self.record_id is not None else "https://lrclib.net/")


def _request_json(url: str, timeout: float = 15.0):
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urlopen(request, timeout=timeout) as response:
            if response.status != 200:
                raise LyricsLookupError(f"LRCLIB respondió HTTP {response.status}.")
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        if exc.code == 404:
            raise LyricsLookupError("No se encontró una letra para esa combinación de tema y artista.") from exc
        if exc.code == 429:
            retry = exc.headers.get("Retry-After", "unos segundos")
            raise LyricsLookupError(f"LRCLIB limitó temporalmente las consultas. Reintentá después de {retry}.") from exc
        raise LyricsLookupError(f"LRCLIB respondió HTTP {exc.code}.") from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise LyricsLookupError(f"No se pudo conectar con LRCLIB: {exc}.") from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise LyricsLookupError("LRCLIB devolvió una respuesta que no es JSON válido.") from exc


def _clean(value: str) -> str:
    return re.sub(r"[^\w]+", " ", value.casefold(), flags=re.UNICODE).strip()


def _similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, _clean(a), _clean(b)).ratio()


def _to_result(data: dict) -> LyricsResult | None:
    if not isinstance(data, dict) or data.get("instrumental"):
        return None
    text = data.get("plainLyrics")
    if not text and data.get("syncedLyrics"):
        # LRC timestamps are removed; keep the original line sequence.
        text = "\n".join(re.sub(r"^\[[0-9:.]+\]\s*", "", line).rstrip()
                           for line in data["syncedLyrics"].splitlines())
    text = (text or "").strip()
    if not text:
        return None
    return LyricsResult(
        provider="LRCLIB",
        record_id=data.get("id"),
        title=data.get("trackName") or data.get("name") or "",
        artist=data.get("artistName") or "",
        album=data.get("albumName") or "",
        duration=data.get("duration"),
        plain_lyrics=text,
        synced_lyrics=data.get("syncedLyrics"),
    )


def get_lyrics(title: str, artist: str, album: str | None = None,
               timeout: float = 15.0) -> LyricsResult:
    """Retrieve the closest exact LRCLIB record for title + artist.

    The service's exact-match endpoint is preferred. If it doesn't find a
    match, use search and require a strong title/artist match to avoid silently
    attaching lyrics from a different recording.
    """
    if not title.strip() or not artist.strip():
        raise ValueError("Indicá el título y el artista para buscar la letra.")
    params = {"track_name": title.strip(), "artist_name": artist.strip()}
    if album:
        params["album_name"] = album.strip()
    url = f"{API_BASE}/get?{urlencode(params)}"
    try:
        exact_data = _request_json(url, timeout)
        if isinstance(exact_data, dict) and exact_data.get("instrumental"):
            raise LyricsLookupError("El registro encontrado indica que la grabación es instrumental.")
        result = _to_result(exact_data)
        if result and _similarity(title, result.title) >= 0.78 and _similarity(artist, result.artist) >= 0.72:
            return result
    except LyricsLookupError as exc:
        if "HTTP 404" not in str(exc) and "No se encontró" not in str(exc):
            raise

    # Search is a fallback because the catalog may have punctuation/subtitle
    # differences. Never accept a weak or ambiguous match automatically.
    search_params = {"track_name": title.strip(), "artist_name": artist.strip()}
    results = _request_json(f"{API_BASE}/search?{urlencode(search_params)}", timeout)
    candidates = []
    for item in results if isinstance(results, list) else []:
        title_score = _similarity(title, item.get("trackName", ""))
        artist_score = _similarity(artist, item.get("artistName", ""))
        score = title_score * 0.55 + artist_score * 0.45
        if album:
            score = score * 0.85 + _similarity(album, item.get("albumName", "")) * 0.15
        if title_score >= 0.78 and artist_score >= 0.72 and item.get("id"):
            candidates.append((score, item))
    candidates.sort(key=lambda entry: entry[0], reverse=True)
    if not candidates:
        raise LyricsLookupError("No se encontró una letra suficientemente coincidente. Probá con el nombre exacto del artista o del álbum.")
    if len(candidates) > 1 and candidates[0][0] - candidates[1][0] < 0.035:
        options = "; ".join(f"{x.get('trackName')} — {x.get('artistName')} ({x.get('albumName') or 'álbum no indicado'})"
                             for _, x in candidates[:4])
        raise LyricsLookupError(f"Hay varias versiones posibles; no elegí una para evitar una letra equivocada: {options}")
    data = _request_json(f"{API_BASE}/get/{candidates[0][1]['id']}", timeout)
    result = _to_result(data)
    if not result:
        raise LyricsLookupError("La coincidencia encontrada no contiene letra.")
    return result


def lyrics_to_sections(text: str) -> list[dict]:
    """Convert plain lyrics to ChordPro-compatible sections with no chords yet.

    Blank-line-separated stanzas are preserved. Chords can then be placed in
    the ChordPro text by the research agent or edited locally by the user.
    """
    stanzas: list[list[str]] = []
    current: list[str] = []
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = raw.rstrip()
        if not line.strip():
            if current:
                stanzas.append(current)
                current = []
            continue
        current.append(line)
    if current:
        stanzas.append(current)
    return [
        {"type": "verse", "n": i, "lines": [{"chordpro": line} for line in stanza]}
        for i, stanza in enumerate(stanzas, start=1)
    ]
