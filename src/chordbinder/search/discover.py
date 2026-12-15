"""Discovery search for the browser app: "Argentine folklore from the 90s".

Tags and release countries are rarely filled in on single *recordings*, so
asking MusicBrainz for recordings that have all of them at once returns
almost nothing. Instead:

1. find the **artists** that match the genre (with synonyms) and country;
2. rank them by popularity (ListenBrainz listen counts, open data);
3. fetch their recordings in the chosen decade in one query;
4. rank the songs by popularity and interleave artists so the page shows
   variety;
5. if something still comes back empty, relax one filter at a time and say
   which one was relaxed. It never answers "0 songs" while a looser search
   has results.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

import httpx

from ..models import Candidate
from ..sources.base import HttpClient, SourceError
from ..sources.musicbrainz import API as RECORDING_API
from ..sources.musicbrainz import ARTIST_API, MusicBrainz, _q

RG_API = "https://musicbrainz.org/ws/2/release-group"

LB_API = "https://api.listenbrainz.org/1"

# genre id (as used by the app's chips) -> MusicBrainz tags that mean the same
GENRE_TAGS: dict[str, list[str]] = {
    "folklore": ["folklore", "folclore", "folklore argentino", "folclore argentino", "argentine folk",
                 "argentine folklore", "zamba", "chacarera", "chamamé", "chamame", "música folklórica",
                 "musica folklorica", "nueva canción", "andean", "música andina", "cueca", "vidala",
                 "carnavalito", "huayno", "gato", "malambo"],
    "rock": ["rock", "rock nacional", "rock en español", "latin rock", "spanish rock", "argentine rock",
             "hard rock", "alternative rock", "classic rock"],
    "rock en español": ["rock en español", "rock nacional", "latin rock", "spanish rock", "argentine rock",
                        "rock latino", "rock argentino", "rock uruguayo", "rock chileno", "rock mexicano"],
    "samba": ["samba", "mpb", "pagode", "bossa nova"],
    "pop": ["pop", "latin pop", "pop rock", "pop latino", "synthpop", "dance-pop"],
    "tango": ["tango", "tango argentino", "argentine tango", "nuevo tango", "tango nuevo", "milonga"],
    "cumbia": ["cumbia", "cumbia villera", "cumbia santafesina", "tropical", "cuarteto"],
    "cuarteto": ["cuarteto", "cumbia", "tropical"],
    "bossa nova": ["bossa nova", "mpb", "samba", "música popular brasileira"],
    "blues": ["blues", "blues rock", "electric blues", "delta blues"],
    "jazz": ["jazz", "vocal jazz", "jazz standards", "swing"],
    "country": ["country", "americana", "country rock", "bluegrass"],
    "reggae": ["reggae", "roots reggae", "ska"],
    "metal": ["metal", "heavy metal", "thrash metal", "hard rock"],
    "punk": ["punk", "punk rock", "pop punk"],
    "indie": ["indie", "indie rock", "indie pop", "alternative"],
    "soul": ["soul", "r&b", "funk", "motown"],
    "balada": ["ballad", "balada", "bolero", "latin pop", "romantic"],
    "bolero": ["bolero", "trova", "ballad"],
    "trova": ["trova", "nueva trova", "nueva canción", "singer-songwriter", "cantautor"],
    "folk": ["folk", "folk rock", "singer-songwriter", "acoustic", "americana"],
    "ranchera": ["ranchera", "mariachi", "regional mexicano", "norteño"],
    "salsa": ["salsa", "son cubano", "tropical"],
    "mpb": ["mpb", "música popular brasileira", "bossa nova", "samba"],
    "flamenco": ["flamenco", "rumba flamenca", "nuevo flamenco", "copla"],
    "chanson": ["chanson", "chanson française", "french pop", "variété française"],
    "cantautori": ["cantautori", "cantautore", "canzone d'autore", "italian singer-songwriter", "musica d'autore"],
    "schlager": ["schlager", "deutschpop", "liedermacher"],
    "gospel": ["gospel", "spiritual", "christian", "worship"],
    "fado": ["fado", "portuguese folk"],
}

# regional genres: with no country chosen, look for their artists where the genre lives
# (otherwise "folklore" brings a Finnish metal band tagged "folklore")
GENRE_HOME: dict[str, list[str]] = {
    "folklore": ["AR", "CL", "UY", "PE", "BO", "PY", "EC", "VE", "CO", "MX"],
    "tango": ["AR", "UY"], "cuarteto": ["AR"], "cumbia": ["CO", "AR", "PE", "MX", "UY", "CL"],
    "rock en español": ["AR", "MX", "ES", "CL", "UY", "CO", "PE", "VE"],
    "bossa nova": ["BR"], "samba": ["BR"], "mpb": ["BR"], "fado": ["PT"], "flamenco": ["ES"],
    "ranchera": ["MX"], "trova": ["CU", "MX", "AR", "UY", "CL", "ES"], "chanson": ["FR", "BE", "CH", "CA"],
    "cantautori": ["IT"], "schlager": ["DE", "AT", "CH"], "salsa": ["CU", "PR", "CO", "VE", "US"],
}

# country code -> area name (MusicBrainz artists may carry only the area)
AREAS = {"AR": "Argentina", "UY": "Uruguay", "CL": "Chile", "MX": "Mexico", "ES": "Spain", "BR": "Brazil",
         "CO": "Colombia", "PE": "Peru", "VE": "Venezuela", "CU": "Cuba", "US": "United States",
         "GB": "United Kingdom", "IE": "Ireland", "AU": "Australia", "CA": "Canada", "PY": "Paraguay",
         "BO": "Bolivia", "EC": "Ecuador", "IT": "Italy", "FR": "France", "DE": "Germany", "PT": "Portugal"}


def genre_tags(genre: str) -> list[str]:
    g = genre.strip().lower()
    return GENRE_TAGS.get(g, [g]) if g else []


@dataclass
class Discovery:
    items: list[Candidate] = field(default_factory=list)
    total: int = 0
    relaxed: list[str] = field(default_factory=list)   # filters that had to be loosened
    strategy: str = "recordings"                        # recordings | artists


class ListenBrainz:
    """Open listening statistics (no key). Only used to sort results."""

    def __init__(self, http: HttpClient | None = None):
        self.http = http or HttpClient(min_interval=0.3)

    def _post(self, path: str, payload: dict) -> list[dict]:
        cache = getattr(self.http, "cache", None)
        key = cache.key("POST", f"{LB_API}{path}", None, payload) if cache else None
        body = cache.get(key) if key else None
        if body is None:
            r = None
            for attempt in range(2):            # ListenBrainz is sometimes slow too: one retry
                try:
                    r = self.http.client.post(f"{LB_API}{path}", json=payload)
                    break
                except httpx.HTTPError as e:
                    if attempt:
                        raise SourceError(f"listenbrainz {path}: {e.__class__.__name__}") from e
            if r.status_code >= 400:
                raise SourceError(f"listenbrainz {path}: HTTP {r.status_code}")
            body = r.content
            if key:
                cache.put(key, body)
        data = json.loads(body)
        return data if isinstance(data, list) else data.get("payload", data.get("results", []))

    def artist_popularity(self, mbids: list[str]) -> dict[str, int]:
        rows = self._post("/popularity/artist", {"artist_mbids": mbids})
        return {r.get("artist_mbid", ""): int(r.get("total_listen_count") or 0) for r in rows}

    def recording_popularity(self, mbids: list[str]) -> dict[str, int]:
        rows = self._post("/popularity/recording", {"recording_mbids": mbids})
        return {r.get("recording_mbid", ""): int(r.get("total_listen_count") or 0) for r in rows}


# MusicBrainz "special purpose" artists: not a performer anyone wants a chord sheet from
_PLACEHOLDER_IDS = {"89ad4ac3-39f7-470e-963a-56509c546377",   # Various Artists
                    "125ec42a-7229-4250-afc5-e057484327fe",   # [unknown]
                    "f731ccc4-e22a-43af-a747-64213329e088",   # [anonymous]
                    "33cf029c-63b0-41a0-9855-be2a3665fb3b",   # [data]
                    "eec63d3c-3b81-4ad4-b1e4-7c147d4d2b61"}   # [no artist]


def _placeholder(artist) -> bool:
    if isinstance(artist, dict):
        aid, name = artist.get("id", ""), artist.get("name", "")
    else:
        aid, name = getattr(artist, "artist_id", "") or "", getattr(artist, "artist", "") or ""
    name = name.strip().lower()
    bracketed = name.startswith("[") and name.endswith("]") and name != "[traditional]"
    return aid in _PLACEHOLDER_IDS or name in ("various artists", "") or bracketed


def _safe(fn, default):
    try:
        return fn()
    except (SourceError, ValueError, KeyError, TypeError, OSError):
        return default
    except Exception:  # noqa: BLE001 - popularity is optional, never break the search
        return default


_SMALL = {"y", "and", "the", "los", "las", "con", "feat", "ft", "his", "orchestra", "orquesta", "quinteto",
          "quintet", "trio", "trío", "su", "sus", "et", "son", "typica", "típica", "tipica", "conjunto", "band"}


def _family(artist: str) -> str:
    """Same key for the variants of one artist's name ("Astor Piazzolla y su
    Quinteto", "Piazzolla & Pugliese" -> "piazzolla"; "Aníbal Troilo Pichuco y
    Goyeneche" -> "troilo"): the surname of the first credited name."""
    first = re.split(r"\s*(?:,|&|/|\bfeat\.?|\bft\.?|\bcon\b|\bwith\b|\by\b|\band\b|\bet\b)\s*", artist.lower())[0]
    words = [w for w in re.findall(r"[^\W\d_]+", first) if w not in _SMALL and len(w) > 2]
    if not words:
        return artist.lower()
    return words[1] if len(words) > 1 else words[0]


def _key(c: Candidate) -> tuple[str, str]:
    t = re.sub(r"\s*[\(\[].*?[\)\]]", "", c.title.lower()).strip()
    return t, c.artist.lower()


class Discoverer:
    batch = 1          # artists per recordings query: one each, so nobody fills the page alone
    batches = 10       # artists that must give songs (MusicBrainz allows 1 query per second)
    max_queries = 18   # ...asking at most this many
    per_query = 25

    def __init__(self, mb: MusicBrainz, lb: ListenBrainz | None = None, *, max_artists: int = 10):
        self.mb = mb
        self.lb = lb
        self.max_artists = max_artists
        self._cache: dict[tuple, Discovery] = {}
        self._group: dict[str, str] = {}      # recording -> artist id whose query found it

    # ------------------------------------------------------------ artists
    def find_artists(self, tags: list[str], country: str, decade: int | None = None,
                     homes: list[str] | tuple = ()) -> list[dict]:
        """Artists of a genre and/or country. With a decade, artists active in
        it come first (begin before its end, not ended before it starts), so
        "Argentina + 70s" is not filled by stars who started in 2000."""
        parts = []
        if tags:
            parts.append("(" + " OR ".join(f"tag:{_q(t)}" for t in tags) + ")")
        countries = [country.upper()] if country else [c.upper() for c in homes]
        if countries:
            alts = []
            for c in countries:
                alts.append(f"country:{c}")
                if AREAS.get(c):
                    alts.append(f"area:{_q(AREAS[c])}")
            parts.append("(" + " OR ".join(alts) + ")")
        if not parts:
            return []
        base = " AND ".join(parts)
        if decade:
            alive = f" AND begin:[* TO {decade + 9}-12-31] AND (ended:false OR end:[{decade} TO *])"
            try:
                found = self._artists(base + alive, tags)
                if len(found) >= 5:
                    return found
            except SourceError:
                pass                        # a slow or refused query: fall back to the plain one
        return self._artists(base, tags)

    def _artists(self, query: str, tags: list[str]) -> list[dict]:
        data = self.mb.http.get(ARTIST_API, api=True, query=query, fmt="json", limit="100").json()
        out = []
        tagset = {t.lower() for t in tags}
        for a in data.get("artists", []):
            atags = {t["name"].lower(): max(int(t.get("count", 0)), 1) for t in a.get("tags") or []}
            hit = sum(c for t, c in atags.items() if t in tagset)
            share = hit / sum(atags.values()) if atags else 0.0
            if tags and atags and not hit:
                continue                    # matched through an alias or the area only: not this genre
            out.append({"id": a["id"], "name": a.get("name", ""), "score": int(a.get("score", 0)),
                        "match": hit, "share": share if tags else 1.0})
        return out

    def rank_artists(self, artists: list[dict]) -> list[dict]:
        pop = _safe(lambda: self.lb.artist_popularity([a["id"] for a in artists]), {}) if self.lb else {}
        for a in artists:
            a["pop"] = pop.get(a["id"], 0)
        # popular AND mostly this genre: a rock band with one "folk" tag sinks below a folk singer
        return sorted(artists, key=lambda a: (-(a["pop"] + 1) * max(a.get("share", 1.0), 0.02) ** 2,
                                              -a["match"], -a["score"]))

    # --------------------------------------------------------- recordings
    def recordings(self, artist_ids: list[str], decade: int | None, text: str = "", title: str = "") -> list[Candidate]:
        """Recordings of these artists, a few artists per query so that one
        prolific artist cannot fill all 100 results."""
        out: list[Candidate] = []
        failed: SourceError | None = None
        ok = useful = 0
        # ask artist by artist until 10 of them gave songs (an artist with nothing in the chosen
        # decade does not count), at most 18 questions
        for i in range(0, min(len(artist_ids), self.batch * self.max_queries), self.batch):
            if useful >= self.batches:
                break
            try:
                got = self._recordings(artist_ids[i:i + self.batch], decade, text, title)
                for c in got:                 # remember whose query found it, to interleave by artist
                    self._group.setdefault(c.ref or f"{c.title}|{c.artist}", artist_ids[i])
                out += got
                ok += 1
                useful += bool(got)
            except SourceError as e:      # one slow answer must not sink the whole search
                failed = e
        if failed and not ok:
            raise failed
        return out

    def _recordings(self, artist_ids: list[str], decade: int | None, text: str, title: str) -> list[Candidate]:
        parts = ["arid:(" + " OR ".join(artist_ids) + ")"]
        if decade:
            parts.append(f"firstreleasedate:[{decade} TO {decade + 9}]")
        if title:
            parts.append(f"recording:{_q(title)}")
        if text:
            parts.append(f"({_q(text)} OR recording:{_q(text)})")
        query = " AND ".join(parts) + " AND video:false"
        data = self.mb.http.get(RECORDING_API, api=True, query=query, fmt="json", limit=str(self.per_query)).json()
        return [self.mb._candidate(r) for r in data.get("recordings", [])]

    def rank_recordings(self, cands: list[Candidate], artist_order: list[str],
                        by_id: bool = False) -> list[Candidate]:
        """Unique recordings, interleaved artist by artist in ``artist_order``
        (names, or artist ids when ``by_id``: then "Mulligan & Piazzolla" found
        by Piazzolla's query counts as Piazzolla)."""
        uniq: dict[tuple[str, str], Candidate] = {}
        for c in cands:
            if _placeholder(c):
                continue
            k = _key(c)
            prev = uniq.get(k)
            if prev is None or (c.version == "studio" and prev.version != "studio") or \
                    (c.version == prev.version and c.releases > prev.releases):
                uniq[k] = c
        items = list(uniq.values())
        pop = _safe(lambda: self.lb.recording_popularity([c.ref for c in items]), {}) if self.lb else {}
        for c in items:
            c.score = float(pop.get(c.ref, 0)) + c.releases     # popularity, then how often it was released
        # interleave artists (most popular artist first) so one name does not fill the page
        groups: dict[str, list[Candidate]] = {}
        ids = set(artist_order) if by_id else set()

        def gkey(c: Candidate) -> str:
            if by_id:
                if c.artist_id in ids:
                    return c.artist_id
                return self._group.get(c.ref or f"{c.title}|{c.artist}") or _family(c.artist)
            return _family(c.artist)
        for c in sorted(items, key=lambda c: -c.score):
            groups.setdefault(gkey(c), []).append(c)
        rank: dict[str, int] = {}
        for i, name in enumerate(artist_order):
            rank.setdefault(name if by_id else _family(name), i)
        order = sorted(groups, key=lambda a: (rank.get(a, 999), -groups[a][0].score))
        out: list[Candidate] = []
        while any(groups.values()):
            for a in order:
                if groups[a]:
                    out.append(groups[a].pop(0))
        return out

    # --------------------------------------------------------------- main
    def discover(self, *, text: str = "", title: str = "", artist: str = "", artist_id: str = "",
                 decade: int | None = None, genre: str = "", country: str = "", limit: int = 40,
                 offset: int = 0) -> Discovery:
        key = (text, title, artist, artist_id, decade, genre.lower(), country.upper())
        if key not in self._cache:
            self._cache[key] = self._discover(text=text, title=title, artist=artist, artist_id=artist_id,
                                              decade=decade, genre=genre, country=country)
            if len(self._cache) > 64:
                self._cache.pop(next(iter(self._cache)))
        full = self._cache[key]
        return Discovery(items=full.items[offset:offset + limit], total=full.total, relaxed=full.relaxed,
                         strategy=full.strategy)

    def _title_artists(self, title: str, decade: int | None) -> list[Candidate]:
        """Recordings of a title by the artists who released it as a single or album
        ("Creep": Radiohead, TLC). The plain recording search returns 100 of hundreds
        of equal-scored covers and may leave the famous one out."""
        # MusicBrainz scores every "Creep" the same and returns them in no useful order, so
        # read up to 400 release groups and let ListenBrainz popularity pick the famous ones
        ids: list[str] = []
        for page in range(4):
            data = self.mb.http.get(RG_API, api=True, query=f"releasegroup:{_q(title)}", fmt="json",
                                    limit="100", offset=str(page * 100)).json()
            groups = data.get("release-groups", [])
            for rg in groups:
                credit = (rg.get("artist-credit") or [{}])[0].get("artist") or {}
                if credit.get("id") and credit["id"] not in ids and not _placeholder(credit):
                    ids.append(credit["id"])
            if len(groups) < 100 or (page + 1) * 100 >= int(data.get("count") or 0):
                break
        if not ids:
            return []
        pop: dict[str, int] = {}
        if self.lb:
            for i in range(0, len(ids), 100):
                pop.update(_safe(lambda chunk=ids[i:i + 100]: self.lb.artist_popularity(chunk), {}))
        top = sorted(ids, key=lambda i: -pop.get(i, 0))[:4]
        parts = [f"recording:{_q(title)}", "arid:(" + " OR ".join(top) + ")"]
        if decade:
            parts.append(f"firstreleasedate:[{decade} TO {decade + 9}]")
        data = self.mb.http.get(RECORDING_API, api=True, query=" AND ".join(parts) + " AND video:false",
                                fmt="json", limit="50").json()
        return [self.mb._candidate(r, title) for r in data.get("recordings", [])]

    def _direct(self, **kw) -> list[Candidate]:
        cands, _ = self.mb.explore(limit=100, **kw)
        song = kw.get("title") or kw.get("text")
        if song and not (kw.get("artist") or kw.get("artist_id") or kw.get("genre") or kw.get("country")):
            known = {c.ref for c in cands}
            cands += [c for c in _safe(lambda: self._title_artists(song, kw.get("decade")), [])
                      if c.ref not in known]
        # the artist with most recordings of a title (live, remasters…) and the earliest one is
        # usually the original: list them first, covers after
        per_artist: dict[str, int] = {}
        first_year: dict[str, int] = {}
        for c in cands:
            a = c.artist.lower()
            per_artist[a] = per_artist.get(a, 0) + 1 + c.releases
            if c.year.isdigit():
                first_year[a] = min(first_year.get(a, 9999), int(c.year))
        ids = {c.artist.lower(): c.artist_id for c in cands if c.artist_id}
        pop = _safe(lambda: self.lb.artist_popularity(sorted(set(ids.values()))), {}) if self.lb and ids else {}
        apop = {a: pop.get(i, 0) for a, i in ids.items()}
        # the famous artist first (Oasis before the covers), then the one with most versions
        order = sorted(per_artist, key=lambda a: (-apop.get(a, 0), -per_artist[a], first_year.get(a, 9999)))
        # ...but the original comes before a more famous cover (Soda Stereo before Coldplay): the earliest
        # recording among artists that are reasonably well known
        top = max(apop.values(), default=0)
        # without popularity data (ListenBrainz down) the dates alone are not trusted: an obscure
        # artist with a wrong early date would jump to the top; then the most recorded artist leads
        known = [a for a in order if apop.get(a, 0) >= top * 0.01 or per_artist[a] >= 3] if top else []
        dated = [a for a in known if a in first_year]
        if dated:
            original = min(dated, key=lambda a: (first_year[a], -apop.get(a, 0)))
            order.remove(original)
            order.insert(0, original)
        return self.rank_recordings(cands, order)

    def _discover(self, *, text, title, artist, artist_id, decade, genre, country) -> Discovery:
        tags = genre_tags(genre)
        if (genre or country) and not (artist or artist_id):
            return self._by_artists(tags, country, decade, text, title, genre=genre)
        # plain search (song, artist, decade): recordings directly, then relax
        kw = dict(text=text, title=title, artist=artist, artist_id=artist_id, decade=decade,
                  genre=genre, country=country)
        for relax in ([], ["genre"], ["genre", "country"], ["genre", "country", "decade"]):
            q = dict(kw)
            for f in relax:
                q[f] = None if f == "decade" else ""
            if relax and all(not kw[f] for f in relax):
                continue
            items = self._direct(**q)
            if items:
                return Discovery(items, len(items), [f for f in relax if kw[f]], "recordings")
        return Discovery()

    def _by_artists(self, tags, country, decade, text, title, genre: str = "") -> Discovery:
        relaxed: list[str] = []
        homes = GENRE_HOME.get((genre or "").lower(), []) if not country else []
        artists = self.find_artists(tags, country, decade, homes)
        if not artists and homes:
            artists = self.find_artists(tags, "", decade)                     # the genre anywhere
        if not artists and tags and country:
            artists, relaxed = self.find_artists(tags, "", decade), ["country"]      # same genre, anywhere
        if not artists and tags and country:
            artists, relaxed = self.find_artists([], country, decade), ["genre"]     # same country, any genre
        if not artists:
            return Discovery(relaxed=relaxed, strategy="artists")
        ranked = self.rank_artists(artists)[: self.max_queries]
        ids = [a["id"] for a in ranked]
        cands = self.recordings(ids, decade, text, title)
        if not cands and decade:
            # widen the decade by five years each side, then drop it
            wide = self.recordings(ids, None, text, title)
            near = [c for c in wide if c.year.isdigit() and decade - 5 <= int(c.year) <= decade + 14]
            cands = near or wide
            relaxed.append("decade")
        if not cands and (text or title):
            cands = self.recordings(ids, decade, "", "")
            relaxed.append("text")
        items = self.rank_recordings(cands, ids, by_id=True)
        return Discovery(items, len(items), relaxed, "artists")
