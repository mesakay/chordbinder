"""MusicBrainz: which recordings of a title exist (artist, year, album, length).

Open data (CC0), no key. Terms: about 1 request per second and a User-Agent
that identifies the application.

A popular song has dozens of recordings by the same artist (album, single,
live, sound checks, remasters, compilations). The original is found by:
1. asking twice: once only for official album releases (where the studio
   recording lives) and once without filters, then merging;
2. dropping recordings that only appear on live/promo releases;
3. per artist, taking the earliest *studio* release as "the" recording, and
   counting how many releases carry the song (popularity, to rank versions).
"""
from __future__ import annotations

import math
import re
from dataclasses import replace
from urllib.parse import urlencode

from .base import Evidence, Provider, ProviderError, Query, Terms, Version
from .http import DAY
from .match import matches, norm

API = "https://musicbrainz.org/ws/2/recording"
_NOT_STUDIO = {"Live", "Remix", "DJ-mix", "Demo", "Interview", "Spokenword", "Audio drama", "Mixtape/Street"}
_LIVE_WORDS = ("live", "en vivo", "ao vivo", "en directo", "dal vivo", "unplugged", "sound check", "soundcheck")
_SKIP_WORDS = _LIVE_WORDS + ("demo", "rehearsal", "dj-mix", "dj mix", "mixtape", "remix", "karaoke",
                             "a cappella", "acapella", "8-bit", "lullaby", "tribute")


def _has(text: str, words) -> bool:
    t = (text or "").casefold()
    return any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", t) for w in words)


def _lucene(text: str) -> str:
    return '"' + text.replace("\\", " ").replace('"', " ") + '"'


class MusicBrainz(Provider):
    name = "musicbrainz"
    kinds = frozenset({"versions", "metadata"})
    terms = Terms(access="api", terms_url="https://musicbrainz.org/doc/MusicBrainz_API/Rate_Limiting",
                  rate_limit_s=1.1, attribution="Datos de MusicBrainz (CC0)",
                  note="Versiones, año, álbum y duración. Sin clave.")

    def _get(self, query: str) -> list[dict]:
        url = API + "?" + urlencode({"query": query, "fmt": "json", "limit": 100})
        data = self.http.get_json(url, ttl=7 * DAY, interval=self.terms.rate_limit_s, provider=self.name)
        return (data or {}).get("recordings") or []

    def _query(self, title: str, artist: str = "") -> str:
        parts = [f"recording:{_lucene(title)}"]
        if artist:
            parts.append(f"artist:{_lucene(artist)}")
        return " AND ".join(parts)

    def _strict(self, title: str, artist: str) -> list[dict]:
        """Official album releases only: where the studio original lives."""
        try:
            return self._get(self._query(title, artist) + " AND status:official AND primarytype:album")
        except ProviderError:
            return []

    def _search(self, q: Query) -> list[dict]:
        if q.artist:
            recs = self._strict(q.title, q.artist)
            if not any(self._classify(r)[0] == "studio" for r in recs):
                recs = recs + self._get(self._query(q.title, q.artist))   # e.g. only ever a single
            return self._dedupe(recs)
        # No artist: a famous song's original is often past the first page,
        # buried under hundreds of covers. Find the artists who recorded the
        # title most often, then ask for each of them.
        loose = self._get(self._query(q.title))
        weight: dict[str, list] = {}
        for rec in loose:
            a = self._artist(rec)
            if a and matches(q.title, "", rec.get("title", ""), a):
                w = weight.setdefault(a, [0, 0])
                w[0] += 1
                w[1] += len(rec.get("releases") or [])
        top = sorted(weight, key=lambda a: weight[a], reverse=True)[:4]
        recs = list(loose)
        for a in top:
            recs += self._strict(q.title, a)
        return self._dedupe(recs)

    @staticmethod
    def _dedupe(recs: list[dict]) -> list[dict]:
        seen, out = set(), []
        for rec in recs:
            if rec.get("id") not in seen:
                seen.add(rec.get("id"))
                out.append(rec)
        return out

    @staticmethod
    def _artist(rec: dict) -> str:
        return "".join(c.get("name", "") + c.get("joinphrase", "") for c in rec.get("artist-credit") or [])

    @staticmethod
    def _classify(rec: dict) -> tuple[str, dict | None]:
        """('studio'|'compilation'|'live'|'unknown', earliest studio-ish release)."""
        rels = rec.get("releases") or []
        if not rels:
            return "unknown", None
        studio, comp = [], []
        for rel in rels:
            if rel.get("status", "Official") not in ("Official", None):
                continue                      # promotion, bootleg, pseudo-release
            rg = rel.get("release-group") or {}
            sec = set(rg.get("secondary-types") or [])
            if sec & _NOT_STUDIO or _has(rel.get("title", ""), _LIVE_WORDS):
                continue
            (comp if "Compilation" in sec else studio).append(rel)
        key = lambda r: r.get("date") or "9999"
        if studio:
            # an album beats a single released the same year
            return "studio", min(studio, key=lambda r: (key(r)[:4], (r.get("release-group") or {}).get("primary-type") != "Album", key(r)))
        if comp:
            return "compilation", min(comp, key=key)
        return "live", None

    def versions(self, q: Query) -> list[Version]:
        groups: dict[tuple, dict] = {}
        for rec in self._search(q):
            artist = self._artist(rec)
            score = matches(q.title, q.artist, rec.get("title", ""), artist)
            if not score:
                continue
            dis = (rec.get("disambiguation") or "").strip()
            if _has(dis, _SKIP_WORDS):
                continue
            kind, rel = self._classify(rec)
            if kind == "live":
                continue
            year = ((rel or {}).get("date") or rec.get("first-release-date") or "")[:4]
            length = rec.get("length")
            v = Version(title=rec.get("title", ""), artist=artist, year=year,
                        album=(rel or {}).get("title", ""), disambiguation=dis,
                        duration=round(length / 1000) if length else None, provider=self.name,
                        url=f"https://musicbrainz.org/recording/{rec.get('id')}",
                        score=score, kind=kind, releases=len(rec.get("releases") or []))
            main = ((rec.get("artist-credit") or [{}])[0].get("name") or artist)
            k = (norm(main), norm(v.title), norm(dis))
            g = groups.setdefault(k, {"best": None, "releases": 0})
            g["releases"] += v.releases
            best = g["best"]
            rank = lambda x: ({"studio": 0, "compilation": 1, "unknown": 2}[x.kind], x.year or "9999", not x.album)
            if best is None or rank(v) < rank(best):
                g["best"] = v
        if not groups:
            return []
        top = max(g["releases"] for g in groups.values()) or 1
        first_year: dict[str, str] = {}
        for g in groups.values():
            b = g["best"]
            if b.year and b.kind != "unknown":
                t = norm(b.title)
                first_year[t] = min(first_year.get(t, "9999"), b.year)
        out = []
        for g in groups.values():
            b = g["best"]
            popularity = math.log1p(g["releases"]) / math.log1p(top)
            studio_bonus = {"studio": 0.1, "compilation": 0.05, "unknown": 0.0}[b.kind]
            out.append(replace(b, releases=g["releases"],
                               earliest=bool(b.year) and b.year == first_year.get(norm(b.title)),
                               score=round(0.4 * b.score + 0.5 * popularity + studio_bonus, 3)))
        return sorted(out, key=lambda v: (-v.score, v.year or "9999"))[:12]

    def metadata(self, q: Query) -> list[Evidence]:
        if not q.artist:
            return []
        vs = [v for v in self.versions(q) if not v.disambiguation and v.kind == "studio"]
        if not vs:
            return []
        v = min(vs, key=lambda x: (x.year or "9999", -x.releases))   # the original recording
        out = []
        if v.duration:
            out.append(Evidence("duration", v.duration, self.name, v.url))
        if v.year:
            out.append(Evidence("year", v.year, self.name, v.url))
        if v.album:
            out.append(Evidence("album", v.album, self.name, v.url))
        return out
