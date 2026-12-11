"""GetSongBPM: published key, tempo and time signature.

Free API key (https://getsongbpm.com/api). Terms: a visible link back to
getsongbpm.com, which ChordBinder prints in the sources list.
"""
from __future__ import annotations

from urllib.parse import urlencode

from .base import Evidence, Provider, Query, Terms
from .http import DAY
from .match import matches

API = "https://api.getsongbpm.com"


def normalize_key(value: str) -> str:
    """'F♯m' -> 'F#m', 'B♭' -> 'Bb', 'E minor' -> 'Em'."""
    k = (value or "").strip().replace("♯", "#").replace("♭", "b")
    low = k.casefold()
    for word, suffix in ((" minor", "m"), (" min", "m"), (" major", ""), (" maj", "")):
        if low.endswith(word):
            return k[: -len(word)].strip() + suffix
    return k


class GetSongBPM(Provider):
    name = "getsongbpm"
    kinds = frozenset({"metadata"})
    key_env = "CHORDBINDER_GETSONGBPM_KEY"
    terms = Terms(access="api", terms_url="https://getsongbpm.com/api", rate_limit_s=1.0,
                  attribution="Tempo y tonalidad: GetSongBPM (https://getsongbpm.com)",
                  note="Tonalidad, tempo y compás. Clave gratuita; exige enlace a getsongbpm.com.")

    def _get(self, path: str, params: dict):
        public = f"{API}{path}?{urlencode(params)}"
        url = f"{API}{path}?{urlencode({**params, 'api_key': self.api_key()})}"
        return self.http.get_json(url, cache_key=public, ttl=30 * DAY,
                                  interval=self.terms.rate_limit_s, provider=self.name)

    def metadata(self, q: Query) -> list[Evidence]:
        if not q.artist:
            return []
        data = self._get("/search/", {"type": "both", "lookup": f"song:{q.title} artist:{q.artist}"}) or {}
        hits = data.get("search") if isinstance(data.get("search"), list) else []
        best, best_score = None, 0.0
        for h in hits:
            artist = (h.get("artist") or {}).get("name", "")
            s = matches(q.title, q.artist, h.get("title", ""), artist)
            if s > best_score:
                best, best_score = h, s
        if not best:
            return []
        song = best
        if not best.get("tempo"):
            song = (self._get("/song/", {"id": best["id"]}) or {}).get("song") or best
        page = song.get("uri") or best.get("uri") or "https://getsongbpm.com"
        out = []
        if song.get("key_of"):
            out.append(Evidence("key", normalize_key(song["key_of"]), self.name, page))
        try:
            if song.get("tempo"):
                out.append(Evidence("tempo", int(float(song["tempo"])), self.name, page))
        except (TypeError, ValueError):
            pass
        if song.get("time_sig"):
            out.append(Evidence("time_signature", str(song["time_sig"]), self.name, page))
        return out
