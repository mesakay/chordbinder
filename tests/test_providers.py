import json

import pytest
from fake_http import FakeWeb, wonderwall_routes, MB_WONDERWALL

from chordbinder import providers as PV
from chordbinder.providers import ChordChart, Evidence, Query
from chordbinder.providers.contrast import (collapse, compare_charts, consensus, full_name,
                                            reduced_name, section_id)
from chordbinder.providers.http import HttpClient


def client(tmp_path, web, **kw):
    sleeps = []
    clock = [0.0]
    c = HttpClient(tmp_path / "cache", opener=web, sleep=lambda s: (sleeps.append(s), clock.__setitem__(0, clock[0] + s)),
                   clock=lambda: clock[0], **kw)
    return c, sleeps


def engine(tmp_path, web, keys=True, **kw):
    http, sleeps = client(tmp_path, web, **kw)
    cfg = {"provider_keys": {"getsongbpm": "k1", "musixmatch": "k2"}} if keys else {}
    return PV.build(cfg, tmp_path / "ws", http=http), http, sleeps


# ----------------------------------------------------------------- versions
def test_versions_list_original_and_covers_without_live_or_compilations(tmp_path):
    eng, _, _ = engine(tmp_path, FakeWeb(wonderwall_routes()))
    vs = eng.versions(Query("Wonderwall"))
    names = [(v["artist"], v["year"]) for v in vs]
    assert ("Oasis", "1995") in names and ("Ryan Adams", "2003") in names
    assert not any("live" in v["disambiguation"] for v in vs)
    assert not any(v["title"] == "Wonderwall Remix" for v in vs)
    oasis = next(v for v in vs if v["artist"] == "Oasis")
    assert oasis["album"] == "(What's the Story) Morning Glory?" and oasis["year"] == "1995"
    assert oasis["earliest"] is True and oasis["kind"] == "studio"
    assert vs[0]["artist"] == "Oasis"                       # most released first, not a tiny cover
    assert [v["artist"] for v in vs].index("Ryan Adams") < [v["artist"] for v in vs].index("Allred")
    assert len([v for v in vs if v["artist"] == "Oasis"]) == 1   # sound check, live, single merged
    report = eng.lookup(Query("Wonderwall"))
    assert report["needs_choice"] is True


def test_original_recording_wins_over_promo_live_and_compilation(tmp_path):
    eng, _, _ = engine(tmp_path, FakeWeb(wonderwall_routes()))
    md = eng.lookup(Query("Wonderwall", "Oasis"))["metadata"]
    assert md["year"]["value"] == "1995"
    assert md["album"]["value"] == "(What's the Story) Morning Glory?"
    assert md["duration"]["status"] == "verified"


def test_live_only_recording_is_not_listed(tmp_path):
    mb = {"recordings": [
        {"id": "a", "score": 100, "title": "Like a Stone", "length": 300000, "first-release-date": "2005-01-01",
         "artist-credit": [{"name": "Audioslave"}],
         "releases": [{"title": "AOL Sessions", "date": "2005", "status": "Official",
                       "release-group": {"primary-type": "EP", "secondary-types": ["Live"]}}]},
        {"id": "b", "score": 99, "title": "Like a Stone", "length": 294000, "first-release-date": "2002-11-18",
         "artist-credit": [{"name": "Audioslave"}],
         "releases": [{"title": "Audioslave", "date": "2002-11-18", "status": "Official",
                       "release-group": {"primary-type": "Album"}}]}]}
    eng, _, _ = engine(tmp_path, FakeWeb({"musicbrainz.org": mb}))
    vs = eng.versions(Query("Like a Stone", "Audioslave"))
    assert [(v["album"], v["year"]) for v in vs] == [("Audioslave", "2002")]


def test_lookup_exit_codes(tmp_path, monkeypatch, capsys):
    from fake_http import fake_engine_http
    from chordbinder import cli
    monkeypatch.chdir(tmp_path)
    fake_engine_http(monkeypatch)
    assert cli.main(["lookup", "Wonderwall", "Oasis"]) == 0
    capsys.readouterr()
    routes = wonderwall_routes()
    routes["musicbrainz.org"] = 503
    fake_engine_http(monkeypatch, routes)
    assert cli.main(["lookup", "Wonderwall", "--no-cache"]) == 2      # nothing at all: versions failed
    out = json.loads(capsys.readouterr().out)
    assert out["needs_choice"] is False and out["errors"] == ["musicbrainz: HTTP 503"]
    assert cli.main(["lookup", "Wonderwall", "Oasis", "--no-cache"]) == 1  # partial answer
    capsys.readouterr()
    assert cli.main(["lookup", "Yesterday", "The Beatles", "--offline", "--providers", "musicbrainz"]) == 2


# ----------------------------------------------------------------- metadata
def test_lookup_cross_checks_and_keeps_sources(tmp_path):
    eng, http, _ = engine(tmp_path, FakeWeb(wonderwall_routes()))
    r = eng.lookup(Query("Wonderwall", "Oasis"))
    md = r["metadata"]
    assert md["duration"]["status"] == "verified"           # MB 259, LRCLIB 258, MXM 258
    assert set(md["duration"]["agree"]) >= {"musicbrainz", "lrclib", "musixmatch"}
    assert md["album"]["status"] == "verified"                 # MusicBrainz + Musixmatch
    assert md["key"]["value"] == "F#m" and md["key"]["status"] == "unverified"   # one source only
    assert md["tempo"]["value"] == 87
    assert r["lyrics_link"] == {"url": "https://www.musixmatch.com/lyrics/Oasis/Wonderwall",
                                "provider": "musixmatch", "licensed": True, "note": ""}
    assert "https://getsongbpm.com/song/wonderwall/g1" in r["sources"]
    assert any("getsongbpm.com" in a for a in r["attribution"])


def test_no_lyric_text_or_keys_anywhere(tmp_path):
    web = FakeWeb(wonderwall_routes())
    eng, _, _ = engine(tmp_path, web)
    r = eng.lookup(Query("Wonderwall", "Oasis"))
    assert "SECRET LYRIC LINE" not in json.dumps(r)
    cached = "".join(f.read_text(encoding="utf-8") for f in (tmp_path / "cache").glob("*.json"))
    assert cached and "SECRET LYRIC LINE" not in cached
    assert "k1" not in cached and "k2" not in cached
    assert "k1" not in json.dumps(r) and "k2" not in json.dumps(r)
    assert not any("track.lyrics.get" in u for u in web.calls)  # no full-text request without print licence


def test_missing_key_falls_back_to_other_providers(tmp_path):
    eng, _, _ = engine(tmp_path, FakeWeb(wonderwall_routes()), keys=False)
    r = eng.lookup(Query("Wonderwall", "Oasis"))
    skipped = {a["provider"] for a in r["attempts"] if a["result"] == "skipped"}
    assert skipped == {"getsongbpm", "musixmatch"}
    assert r["metadata"]["duration"]["status"] == "verified"
    assert r["lyrics_link"] is None


def test_provider_error_is_recorded_and_others_still_answer(tmp_path):
    routes = wonderwall_routes()
    routes["musicbrainz.org"] = 500
    eng, http, sleeps = engine(tmp_path, FakeWeb(routes))
    r = eng.lookup(Query("Wonderwall", "Oasis"))
    errors = [a for a in r["attempts"] if a["result"] == "error"]
    assert errors and all(a["provider"] == "musicbrainz" for a in errors)
    assert "HTTP 500" in errors[0]["reason"]
    assert r["metadata"]["duration"]["agree"]                 # LRCLIB + Musixmatch
    assert r["lyrics_link"]


def test_discrepancy_is_reported(tmp_path):
    ev = [Evidence("key", "F#m", "getsongbpm"), Evidence("key", "Gbm", "cifraclub"),
          Evidence("key", "A", "lacuerda"), Evidence("tempo", 87, "getsongbpm"), Evidence("tempo", 174, "songbpm")]
    res = consensus(ev, ["getsongbpm"])
    assert res["key"].status == "discrepancy" and res["key"].value == "F#m"
    assert res["key"].disagree == [{"provider": "lacuerda", "value": "A", "url": ""}]
    assert res["tempo"].status == "verified"                 # double time counts as the same tempo


# --------------------------------------------------------------------- http
def test_cache_avoids_second_request(tmp_path):
    web = FakeWeb({"musicbrainz.org": MB_WONDERWALL})
    http, _ = client(tmp_path, web)
    url = "https://musicbrainz.org/ws/2/recording?query=x"
    assert http.get_json(url) == http.get_json(url)
    assert len(web.calls) == 1 and http.cache_hits == 1


def test_rate_limit_spaces_requests_per_host(tmp_path):
    web = FakeWeb({"musicbrainz.org": {}, "lrclib.net": []})
    http, sleeps = client(tmp_path, web, use_cache=False)
    http.get_json("https://musicbrainz.org/a", interval=1.1)
    http.get_json("https://lrclib.net/a", interval=1.1)      # another host: no wait
    http.get_json("https://musicbrainz.org/b", interval=1.1)
    assert sleeps == [pytest.approx(1.1)]


def test_retries_on_429_then_gives_up(tmp_path):
    web = FakeWeb({"musicbrainz.org": 429})
    http, sleeps = client(tmp_path, web, retries=2)
    with pytest.raises(PV.ProviderError):
        http.get_json("https://musicbrainz.org/x")
    assert len(web.calls) == 3


def test_offline_uses_stale_cache(tmp_path):
    web = FakeWeb({"lrclib.net": [{"id": 1}]})
    http, _ = client(tmp_path, web)
    http.get_json("https://lrclib.net/x", ttl=0)
    off, _ = client(tmp_path, FakeWeb({}), offline=True)
    assert off.get_json("https://lrclib.net/x", ttl=0) == [{"id": 1}]
    with pytest.raises(PV.ProviderError):
        off.get_json("https://lrclib.net/never-seen")


def test_user_agent_identifies_app(tmp_path):
    web = FakeWeb({"musicbrainz.org": {}})
    http, _ = client(tmp_path, web)
    http.get_json("https://musicbrainz.org/ws/2/x")
    ua = web.headers[0].get("User-agent")
    assert ua.startswith("ChordBinder/") and "github.com/mesakay/chordbinder" in ua


# ------------------------------------------------------------------- chords
def test_chord_names_normalize():
    assert full_name("Gb") == "F#" and full_name("Amin7") == "Am7" and full_name("CM7") == "Cmaj7"
    assert reduced_name("A7sus4") == "A" and reduced_name("Em7") == "Em" and reduced_name("Bdim") == "Bdim"
    assert collapse(["G", "D", "G", "D"]) == ["G", "D"]
    assert section_id("Estribillo") == "chorus 1" and section_id("Verse 2") == "verse 2"


def chart(p, key, capo, **secs):
    return ChordChart(provider=p, url=f"https://{p}.example/x", key=key, capo=capo, sections=secs)


def test_charts_agree_across_capo_and_spelling():
    a = chart("cifraclub", "F#m", 2, intro=["Em7", "G", "Dsus4", "A7sus4"], estribillo=["C", "D", "Em"])
    b = chart("lacuerda", "F#m", 0, intro=["F#m7", "A", "Esus4", "B7sus4"] * 2, chorus=["D", "E", "F#m"])
    res = compare_charts([a, b])
    assert res["status"] == "verified"
    assert {s["section"]: s["status"] for s in res["sections"]} == {"intro": "match", "chorus 1": "match"}


def test_charts_with_other_key_are_transposed_and_extensions_tolerated():
    a = chart("one", "Am", 0, verse=["Am", "F", "C", "G"])
    b = chart("two", "Em", 0, verse=["Em7", "Cmaj7", "G", "D"])     # same song written a 5th up
    res = compare_charts([a, b])
    assert res["status"] == "verified"
    assert res["sections"][0]["status"] == "match_reduced"


def test_charts_disagreement_is_located():
    a = chart("one", "C", 0, chorus=["C", "G", "Am", "F"], bridge=["Dm", "G"])
    b = chart("two", "C", 0, chorus=["C", "G", "Em", "F"])
    res = compare_charts([a, b])
    assert res["status"] == "discrepancy"
    secs = {s["section"]: s for s in res["sections"]}
    assert secs["chorus 1"]["differences"][0] == {"provider": "two", "kind": "replace", "position": 3,
                                                  "reference": ["Am"], "other": ["Em"]}
    assert secs["bridge"]["status"] == "single_source"


def test_single_chart_is_unverified():
    assert compare_charts([chart("one", "C", 0, verse=["C"])])["status"] == "unverified"
    assert compare_charts([])["status"] == "unverified"


def test_local_sources_feed_the_engine(tmp_path):
    src = tmp_path / "ws" / "sources"
    src.mkdir(parents=True)
    for name, data in {
        "cifraclub": {"key": "F#m", "capo": 2, "sections": {"intro": ["Em7", "G", "Dsus4", "A7sus4"]}},
        "lacuerda": {"key": "F#m", "sections": {"intro": ["F#m7", "A", "Esus4", "B7sus4"]}},
        "otro-tema": {"title": "Otro", "artist": "Oasis", "sections": {"intro": ["C"]}},
    }.items():
        data.setdefault("title", "Wonderwall")
        data.update(artist="Oasis", provider=name, url=f"https://{name}.example/w")
        (src / f"oasis-wonderwall-{name}.json").write_text(json.dumps(data), encoding="utf-8")
    eng, _, _ = engine(tmp_path, FakeWeb(wonderwall_routes()))
    r = eng.lookup(Query("Wonderwall", "Oasis"))
    assert r["chords"]["status"] == "verified"
    assert len(r["chords"]["sources"]) == 2
    assert r["metadata"]["key"]["status"] == "verified"      # GetSongBPM + Cifraclub + LaCuerda
    assert "https://cifraclub.example/w" in r["sources"]


def test_providers_status_lists_terms(tmp_path):
    eng, _, _ = engine(tmp_path, FakeWeb({}), keys=False)
    st = {s["provider"]: s for s in PV.status(eng.providers)}
    assert st["musicbrainz"]["ready"] and st["musicbrainz"]["rate_limit_s"] >= 1
    assert not st["getsongbpm"]["ready"] and "CHORDBINDER_GETSONGBPM_KEY" in st["getsongbpm"]["reason"]
    assert st["lrclib"]["lyrics_text"] is False and st["musixmatch"]["lyrics_text"] is True


def test_config_order_and_disable(tmp_path):
    eng = PV.build({"providers": ["lrclib", "musicbrainz"], "providers_disabled": ["lrclib"]}, tmp_path)
    assert eng.order == ["musicbrainz"]


def _rec(rid, artist, album, date, n_releases=1, secondary=None, dis="", status="Official", length=250000):
    rels = [{"title": album, "date": date, "status": status,
             "release-group": {"primary-type": "Album", "secondary-types": secondary or []}}]
    rels += [{"title": f"{album} (reissue {i})", "date": "2020", "status": "Official",
              "release-group": {"primary-type": "Album", "secondary-types": ["Compilation"]}}
             for i in range(n_releases - 1)]
    return {"id": rid, "score": 100, "title": "Wonderwall", "length": length, "disambiguation": dis,
            "first-release-date": date, "artist-credit": [{"name": artist}], "releases": rels}


def test_without_artist_the_famous_original_is_found_past_the_covers(tmp_path):
    from urllib.parse import unquote_plus
    loose = {"recordings": [
        _rec("c1", "The Cooltrane Quartet", "Cool Jazz Blends", "2014", 9),
        _rec("c2", "Straight No Chaser", "With a Twist", "2010", 7),
        _rec("o1", "Oasis", "Sound Check Volume 2", "1996", 1, status="Promotion"),
        _rec("o2", "Oasis", "Live Forever", "1996", 2, secondary=["Live"]),
        _rec("o3", "Oasis", "Knebworth", "1996", 1, dis="live, 1996-08-10"),
        _rec("d1", "Danni Carlos", "Ao Vivo", "2005", 3),
        _rec("x1", "Someone", "Alive in Spirit", "2001", 1),
    ]}
    oasis = {"recordings": [_rec("o9", "Oasis", "(What's the Story) Morning Glory?", "1995-10-02", 323, length=258773),
                            _rec("o8", "Oasis", "Summertime: The Mixtape, Volume 4", "2013", 1,
                                 dis="part of “Summertime: The Mixtape, 4” DJ-mix")]}

    def mb(url):
        q = unquote_plus(url)
        if 'artist:"Oasis"' in q:
            return oasis
        if "artist:" in q:
            return {"recordings": []}
        return loose
    eng, _, _ = engine(tmp_path, FakeWeb({"musicbrainz.org": mb}))
    vs = eng.versions(Query("Wonderwall"))
    assert (vs[0]["artist"], vs[0]["year"], vs[0]["album"]) == ("Oasis", "1995", "(What's the Story) Morning Glory?")
    assert vs[0]["earliest"] is True
    assert not any(v["artist"] == "Danni Carlos" for v in vs)          # "Ao Vivo" is live
    assert any(v["album"] == "Alive in Spirit" for v in vs)             # "Alive" is not "live"
    assert not any("Mixtape" in v["album"] for v in vs)
    assert eng.lookup(Query("Wonderwall"))["versions_confidence"] == "high"


def test_common_title_without_clear_original_is_flagged(tmp_path):
    hymns = {"recordings": [_rec(f"h{i}", f"Choir {i}", f"Hymns {i}", f"19{70 + i}", 2) for i in range(5)]}
    for r in hymns["recordings"]:
        r["title"] = "Hallelujah"
    eng, _, _ = engine(tmp_path, FakeWeb({"musicbrainz.org": hymns}))
    r = eng.lookup(Query("Hallelujah"))
    assert r["versions_confidence"] == "low" and "búsqueda web" in r["versions_note"]


def test_featured_artist_credit_is_grouped_with_main_artist(tmp_path):
    a = _rec("s1", "Soda Stereo", "Signos", "1986", 50)
    b = _rec("s2", "Soda Stereo", "Lo esencial de Soda Stereo", "2009", 3, secondary=["Compilation"])
    b["artist-credit"] = [{"name": "Soda Stereo", "joinphrase": " con "}, {"name": "Fabián Quintiero"}]
    eng, _, _ = engine(tmp_path, FakeWeb({"musicbrainz.org": {"recordings": [a, b]}}))
    vs = eng.versions(Query("Wonderwall", "Soda Stereo"))
    assert len(vs) == 1 and vs[0]["album"] == "Signos"


def test_not_found_is_cached_too(tmp_path):
    web = FakeWeb({})
    http, _ = client(tmp_path, web)
    assert http.get_json("https://lrclib.net/api/get/1") is None
    assert http.get_json("https://lrclib.net/api/get/1") is None
    assert len(web.calls) == 1
