"""Discovery search (genre / country / decade) and the search agent."""
import json
from urllib.parse import parse_qs, urlsplit

import httpx

from chordbinder.models import Sheet
from chordbinder.search.agent import artist_variants, hunt, title_variants
from chordbinder.search.discover import Discoverer, ListenBrainz, genre_tags
from chordbinder.sources import MusicBrainz, SourceBlocked, SourceNotFound
from chordbinder.sources.base import HttpClient

AIDS = {"Dúo Chico": "a-small", "Gran Cantora": "a-big"}


def rec(rid, title, artist, date="1995-01-01", releases=1):
    credit = {"name": artist, "artist": {"id": AIDS.get(artist, ""), "name": artist}}
    return {"id": rid, "title": title, "score": 100, "artist-credit": [credit],
            "first-release-date": date, "releases": [{"title": "Disco", "date": date}] * releases}


def fake_mb(artists_for, recordings_for, pops=None):
    """Answers MusicBrainz / ListenBrainz depending on the Lucene query."""
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = urlsplit(str(request.url))
        if url.path.endswith("robots.txt"):
            return httpx.Response(404)
        if "listenbrainz" in url.netloc:
            body = json.loads(request.content)
            ids = body.get("artist_mbids") or body.get("recording_mbids")
            key = "artist_mbid" if "artist_mbids" in body else "recording_mbid"
            return httpx.Response(200, json=[{key: i, "total_listen_count": (pops or {}).get(i, 0)} for i in ids])
        query = parse_qs(url.query)["query"][0]
        calls.append(query)
        if url.path.endswith("/artist"):
            return httpx.Response(200, json={"artists": artists_for(query)})
        return httpx.Response(200, json={"recordings": recordings_for(query)})

    http = HttpClient(transport=httpx.MockTransport(handler), min_interval=0, retries=0)
    return Discoverer(MusicBrainz(http), ListenBrainz(http)), calls


ART = [{"id": "a-small", "name": "Dúo Chico", "score": 100, "tags": [{"name": "zamba", "count": 1}]},
       {"id": "a-big", "name": "Gran Cantora", "score": 90, "tags": [{"name": "folklore", "count": 4}]}]


def test_genre_synonyms():
    assert "chacarera" in genre_tags("Folklore") and genre_tags("vallenato") == ["vallenato"]


def test_argentine_folklore_90s_goes_through_artists_and_ranks_by_popularity():
    def recs(q):
        assert "arid:(" in q and "firstreleasedate:[1990 TO 1999]" in q
        return [rec("r1", "Zamba uno", "Dúo Chico"), rec("r2", "Canción grande", "Gran Cantora"),
                rec("r3", "Otra grande", "Gran Cantora"), rec("r4", "Zamba uno (en vivo)", "Dúo Chico")]

    d, calls = fake_mb(lambda q: ART, recs, pops={"a-big": 900, "r3": 50, "r2": 10})
    out = d.discover(genre="folklore", country="AR", decade=1990)
    assert out.strategy == "artists" and out.relaxed == [] and out.total == 3
    # most popular artist first, artists interleaved, live duplicate folded
    assert [c.title for c in out.items] == ["Otra grande", "Zamba uno", "Canción grande"]
    assert 'tag:"folklore"' in calls[0] and "country:AR" in calls[0] and 'area:"Argentina"' in calls[0]


def test_never_zero_relaxes_decade_and_says_so():
    def recs(q):
        return [] if "firstreleasedate" in q else [rec("r1", "Vieja zamba", "Gran Cantora", "1972")]

    d, _ = fake_mb(lambda q: ART, recs)
    out = d.discover(genre="folklore", country="AR", decade=1990)
    assert out.total == 1 and out.relaxed == ["decade"]


def test_relaxes_country_when_no_artist_matches_both():
    d, _ = fake_mb(lambda q: [] if "country:" in q else ART, lambda q: [rec("r1", "Tema", "Gran Cantora")])
    out = d.discover(genre="folklore", country="UY")
    assert out.total == 1 and out.relaxed == ["country"]


def test_plain_title_search_relaxes_decade():
    d, calls = fake_mb(lambda q: [], lambda q: [] if "firstreleasedate" in q else [rec("r1", "Wonderwall", "Oasis")])
    out = d.discover(title="Wonderwall", decade=1970)
    assert out.strategy == "recordings" and out.relaxed == ["decade"] and out.items[0].artist == "Oasis"


def test_listenbrainz_failure_does_not_break_search():
    def handler(request):
        if "listenbrainz" in str(request.url):
            return httpx.Response(500)
        if "/artist" in request.url.path:
            return httpx.Response(200, json={"artists": ART})
        return httpx.Response(200, json={"recordings": [rec("r1", "Tema", "Gran Cantora")]})

    http = HttpClient(transport=httpx.MockTransport(handler), min_interval=0, retries=0, respect_robots=False)
    out = Discoverer(MusicBrainz(http), ListenBrainz(http)).discover(genre="folklore", country="AR")
    assert out.total == 1


# ----------------------------------------------------------------- agent
def test_title_variants():
    v = title_variants("Don't Look Back in Anger (Remastered 2014)")
    assert v[0] == "Don't Look Back in Anger (Remastered 2014)"
    assert "Don't Look Back in Anger" in v and "Dont Look Back in Anger" in v
    assert "Wonderwall" in title_variants("Wonderwall - Remastered")
    assert artist_variants("The Beatles") == ["The Beatles", "Beatles"]


class FakeSource:
    def __init__(self, name, has=(), blocked=False, kind="chords"):
        self.name, self.kind, self.homepage = name, kind, f"https://www.{name}.com"
        self.has, self.blocked, self.calls = set(has), blocked, []

    def sheet(self, title, artist):
        self.calls.append(title)
        if self.blocked:
            raise SourceBlocked("403")
        if title not in self.has:
            raise SourceNotFound("404")
        return Sheet(title=title, artist=artist, source=self.name, has_chords=self.kind != "lyrics")


def test_agent_keeps_looking_and_tries_variants():
    blocked = FakeSource("blocked", blocked=True)
    a = FakeSource("a")
    b = FakeSource("b", has={"Song"})
    lyrics = FakeSource("lyr", has={"Song (Live)"}, kind="lyrics")
    events = []
    res = hunt("Song (Live)", "Band", [blocked, a, b, lyrics], on_event=events.append)
    assert [s.source for s in res.chord_sheets] == ["b"]
    assert blocked.calls == ["Song (Live)"]                 # a blocked site is not asked again
    assert res.chord_sheets[0].title == "Song (Live)"        # the user's spelling is kept
    kinds = [e["type"] for e in events]
    assert "stage" in kinds and kinds[-1] == "done" and events[-1]["found"]
    assert any(e["type"] == "miss" and e["status"] == "blocked" for e in events)


def test_agent_stops_after_two_sources_agree():
    srcs = [FakeSource(n, has={"Song"}) for n in "abcd"]
    res = hunt("Song", "Band", srcs)
    assert len(res.chord_sheets) == 2 and srcs[2].calls == [] and srcs[3].calls == []


def test_rock_band_with_one_folk_tag_is_not_folklore():
    arts = [{"id": "rock", "name": "Banda de Rock", "score": 100, "tags": [{"name": "rock", "count": 9}]},
            {"id": "folk", "name": "Cantora", "score": 80, "tags": [{"name": "zamba", "count": 3}]}]
    d, _ = fake_mb(lambda q: arts, lambda q: [rec("r1", "Tema", "Cantora")])
    assert [a["id"] for a in d.find_artists(["zamba"], "AR")] == ["folk"]


def test_title_search_puts_the_famous_artist_first():
    def recs(q):
        r = [rec("c1", "Song", "Cover Band", "2005", 3), rec("o1", "Song", "Famous", "1995", 1)]
        r[0]["artist-credit"][0]["artist"] = {"id": "cover"}
        r[1]["artist-credit"][0]["artist"] = {"id": "famous"}
        return r

    d, _ = fake_mb(lambda q: [], recs, pops={"famous": 1000, "cover": 3})
    assert d.discover(title="Song").items[0].artist == "Famous"


def test_chord_line_with_a_short_note():
    from chordbinder.music.chordsheet import chord_line
    assert [c for _, c in chord_line("Bm      G      D      A      (2x)")] == ["Bm", "G", "D", "A"]
    assert chord_line("Bm  G  D  A   intro") and chord_line("G   pasa") is None
    assert chord_line("la la la") is None and chord_line("LA  MI  (2 veces)")


def test_title_search_puts_the_original_before_a_famous_cover():
    def recs(q):
        r = [rec("c1", "Song", "Famous Cover", "2018", 1), rec("o1", "Song", "Original Band", "1990", 4),
             rec("o2", "Song (live)", "Original Band", "1997", 2)]
        for x, aid in zip(r, ["cover", "orig", "orig"], strict=True):
            x["artist-credit"][0]["artist"] = {"id": aid}
        return r

    d, _ = fake_mb(lambda q: [], recs, pops={"cover": 9_000_000, "orig": 400_000})
    assert d.discover(title="Song").items[0].artist == "Original Band"


def test_artist_name_variants_are_one_family():
    from chordbinder.search.discover import _family
    assert _family("Astor Piazzolla y su Quinteto") == _family("Piazzolla & Pugliese") == "piazzolla"


def test_dash_chords_and_repeated_chorus_gets_its_chords():
    from chordbinder.music.chordsheet import chord_line, fill_repeated_chords, parse_text
    assert [c for _, c in chord_line("Bm-G-D-A  (x2)")] == ["Bm", "G", "D", "A"]
    text = ("[Coro]\nG          D\nsing it slow\nEm         C\nsing it low\n\n"
            "[Estrofa]\nG     D\nwalking on\n\n[Coro]\nsing it slow\nsing it low\n")
    sheet = parse_text(text, title="t", artist="a", source="s")
    assert fill_repeated_chords(sheet.sections) == 1
    last = sheet.sections[-1]
    assert last.kind == "chorus" and [c for ln in last.lines for _, c in ln.chords] == ["G", "D", "Em", "C"]


def test_agent_uses_the_main_artist_of_a_feat_credit():
    src = FakeSource("a", has={"Song"})
    calls = []
    orig = src.sheet
    src.sheet = lambda t, a: calls.append(a) or orig(t, a)
    res = hunt("Song", "Main Singer feat. Guest", [src])
    assert calls[0] == "Main Singer" and res.chord_sheets[0].artist == "Main Singer feat. Guest"


def test_one_slow_query_does_not_sink_the_search():
    from chordbinder.models import Candidate
    from chordbinder.search.discover import Discoverer
    from chordbinder.sources.base import SourceError

    class Flaky(Discoverer):
        def _recordings(self, ids, decade, text, title):
            if ids[0] == "b":
                raise SourceError("musicbrainz.org: ConnectTimeout: timed out")
            return [Candidate(title="Tema " + ids[0], artist="Artista " + ids[0])]

    d = Flaky(None)
    got = d.recordings(["a", "b", "c"], 1970)
    assert [c.title for c in got] == ["Tema a", "Tema c"]

    class Down(Flaky):
        def _recordings(self, ids, decade, text, title):
            raise SourceError("musicbrainz.org: ConnectTimeout: timed out")

    d = Down(None)
    import pytest
    with pytest.raises(SourceError):
        d.recordings(["a", "b"], None)


def test_decade_prefers_artists_active_then_and_falls_back():
    seen = []

    def artists(q):
        seen.append(q)
        return [] if "begin:" in q else ART            # nobody with dates: plain query again

    d, _ = fake_mb(artists, lambda q: [rec("r1", "Tema", "Gran Cantora", "1975")])
    out = d.discover(country="AR", decade=1970)
    assert out.total == 1
    assert "begin:[* TO 1979-12-31]" in seen[0] and "(ended:false OR end:[1970 TO *])" in seen[0]
    assert "begin:" not in seen[1]


def test_regional_genre_without_country_looks_where_it_lives():
    seen = []
    d, _ = fake_mb(lambda q: seen.append(q) or ART, lambda q: [rec("r1", "Tema", "Gran Cantora")])
    d.discover(genre="folklore")
    assert "country:AR" in seen[0] and "country:FI" not in seen[0]


def test_interleaves_by_the_artist_whose_query_found_it():
    def recs(q):
        if "a-big" in q:
            return [rec("r1", "Uno", "Gran Cantora"), rec("r2", "Dos", "Gran Cantora"),
                    rec("r5", "Con amigo", "Amigo Famoso & Gran Cantora")]
        return [rec("r3", "Tres", "Dúo Chico"), rec("r4", "Cuatro", "Dúo Chico")]

    d, _ = fake_mb(lambda q: ART, recs, pops={"a-big": 900})
    items = d.discover(genre="folklore", country="AR").items
    # the duet found by Gran Cantora's query waits its turn with her songs
    assert [c.artist for c in items][:4] == ["Gran Cantora", "Dúo Chico", "Gran Cantora", "Dúo Chico"]


def test_disk_cache_makes_the_second_search_free(tmp_path):
    from chordbinder.sources.cache import DiskCache
    n = {"mb": 0}

    def handler(request):
        if "listenbrainz" in str(request.url):
            return httpx.Response(200, json=[])
        n["mb"] += 1
        if "/artist" in request.url.path:
            return httpx.Response(200, json={"artists": ART})
        return httpx.Response(200, json={"recordings": [rec("r1", "Tema", "Gran Cantora")]})

    def make():
        http = HttpClient(transport=httpx.MockTransport(handler), min_interval=0, retries=0,
                          cache=DiskCache(tmp_path))
        return Discoverer(MusicBrainz(http), ListenBrainz(http))

    assert make().discover(genre="tango", country="AR").total == 1
    first = n["mb"]
    assert make().discover(genre="tango", country="AR").total == 1     # new app = after a restart
    assert first > 0 and n["mb"] == first


def test_title_search_brings_the_artist_who_released_it():
    """'Creep': the 100 equal-scored recordings may all be covers; the release groups
    named Creep point to Radiohead, who goes first."""
    def handler(request):
        url = urlsplit(str(request.url))
        if "listenbrainz" in url.netloc:
            body = json.loads(request.content)
            return httpx.Response(200, json=[{"artist_mbid": i, "total_listen_count": 5000 if i == "rh" else 3}
                                             for i in body.get("artist_mbids", [])])
        q = parse_qs(url.query)["query"][0]
        if url.path.endswith("/release-group"):
            return httpx.Response(200, json={"release-groups": [
                {"title": "Creep", "artist-credit": [{"artist": {"id": "rh", "name": "Radiohead"}}]}]})
        if "arid:(rh" in q:
            r = rec("x1", "Creep", "Radiohead", "1992-09-21", releases=9)
            r["artist-credit"][0]["artist"]["id"] = "rh"
            return httpx.Response(200, json={"recordings": [r]})
        covers = [rec(f"c{i}", "Creep", f"Cover Band {i}", "2005-01-01") for i in range(5)]
        for i, c in enumerate(covers):
            c["artist-credit"][0]["artist"]["id"] = f"cb{i}"
        return httpx.Response(200, json={"recordings": covers})

    http = HttpClient(transport=httpx.MockTransport(handler), min_interval=0, retries=0)
    items = Discoverer(MusicBrainz(http), ListenBrainz(http)).discover(title="creep").items
    assert items[0].artist == "Radiohead" and len(items) == 6


def test_title_search_reads_several_pages_of_release_groups():
    """The famous 'Creep' release group can sit past the first 100 equal-scored ones."""
    pages = []

    def handler(request):
        url = urlsplit(str(request.url))
        if "listenbrainz" in url.netloc:
            body = json.loads(request.content)
            assert len(body.get("artist_mbids", [])) <= 100
            return httpx.Response(200, json=[{"artist_mbid": i, "total_listen_count": 9000 if i == "rh" else 3}
                                             for i in body.get("artist_mbids", [])])
        qs = parse_qs(url.query)
        q = qs["query"][0]
        if url.path.endswith("/release-group"):
            off = int(qs.get("offset", ["0"])[0])
            pages.append(off)
            if off == 0:
                groups = [{"title": "Creep", "artist-credit": [{"artist": {"id": f"x{i}", "name": f"X {i}"}}]}
                          for i in range(100)]
            else:
                groups = [{"title": "Creep", "artist-credit": [{"artist": {"id": "rh", "name": "Radiohead"}}]}]
            return httpx.Response(200, json={"count": 101, "release-groups": groups})
        if "arid:(" in q and "rh" in q:
            r = rec("x1", "Creep", "Radiohead", "1992-09-21", releases=9)
            r["artist-credit"][0]["artist"]["id"] = "rh"
            return httpx.Response(200, json={"recordings": [r]})
        return httpx.Response(200, json={"recordings": []})

    http = HttpClient(transport=httpx.MockTransport(handler), min_interval=0, retries=0)
    items = Discoverer(MusicBrainz(http), ListenBrainz(http)).discover(title="creep").items
    assert pages == [0, 100]
    assert items and items[0].artist == "Radiohead"


def test_unknown_and_various_artists_are_left_out():
    def handler(request):
        url = urlsplit(str(request.url))
        if "listenbrainz" in url.netloc:
            return httpx.Response(200, json=[])
        if url.path.endswith("/release-group"):
            return httpx.Response(200, json={"count": 0, "release-groups": []})
        good = rec("g1", "Reloj", "Los Panchos", "1960-01-01")
        unk = rec("u1", "Reloj", "[unknown]", "1965-01-01", releases=40)
        unk["artist-credit"][0]["artist"]["id"] = "125ec42a-7229-4250-afc5-e057484327fe"
        va = rec("v1", "Reloj", "Various Artists", "1970-01-01", releases=40)
        return httpx.Response(200, json={"recordings": [unk, va, good]})

    http = HttpClient(transport=httpx.MockTransport(handler), min_interval=0, retries=0)
    items = Discoverer(MusicBrainz(http), ListenBrainz(http)).discover(title="reloj").items
    assert [c.artist for c in items] == ["Los Panchos"]
