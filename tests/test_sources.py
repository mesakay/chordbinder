import pytest

from chordbinder.models import Candidate
from chordbinder.search.disambiguation import disambiguate, format_choices, needs_choice
from chordbinder.search.engine import find_versions, gather
from chordbinder.sources import CifraClub, LaCuerda, Lrclib, MusicBrainz, WebPage
from chordbinder.sources.base import SourceBlocked, SourceNotFound, slugify

from .conftest import mock_http


def page(fixtures, name):
    return (fixtures / name).read_text(encoding="utf-8")


def test_slugify():
    assert slugify("Mercedes Sosa") == "mercedes-sosa"
    assert slugify("Canción del Árbol") == "cancion-del-arbol"
    assert slugify("Rock & Roll", "_") == "rock_and_roll"


MB = {"recordings": [
    {"id": "1", "title": "River Road", "score": 100, "artist-credit": [{"name": "Test Band"}],
     "releases": [{"title": "First Album", "date": "1999-05-01"}, {"title": "Best Of", "date": "2005"}]},
    {"id": "2", "title": "River Road", "score": 100, "artist-credit": [{"name": "Test Band"}],
     "releases": [{"title": "Greatest Hits", "date": "2010"}]},
    {"id": "3", "title": "River Road (Live)", "score": 90, "disambiguation": "live",
     "artist-credit": [{"name": "Test Band"}], "releases": [{"title": "Live in Salta", "date": "2003"}]},
    {"id": "4", "title": "River Road", "score": 95, "artist-credit": [{"name": "Other Singer"}],
     "releases": [{"title": "Roads", "date": "2015"}]},
    {"id": "5", "title": "Something Else", "score": 40, "artist-credit": [{"name": "Nobody"}]},
]}


def test_musicbrainz_versions_and_disambiguation(make_http):
    http = make_http({"https://musicbrainz.org/ws/2/recording": (200, MB)})
    cands = MusicBrainz(http).candidates("River Road")
    choices = disambiguate(cands, "River Road")
    labels = [(c.candidate.artist, c.candidate.version) for c in choices]
    assert ("Test Band", "studio") in labels and ("Test Band", "live") in labels
    assert ("Other Singer", "studio") in labels
    assert len(choices) == 3                         # reissues merged, unrelated title dropped
    studio = next(c for c in choices if c.candidate.artist == "Test Band" and c.candidate.version == "studio")
    assert studio.candidate.year == "1999"           # earliest release
    assert needs_choice(choices)
    text = format_choices(choices, "es")
    assert text.startswith("1. ") and "en vivo" in text


def test_artist_given_skips_question_when_only_one_version():
    cands = [Candidate("River Road", "Test Band", version="studio", year="1999"),
             Candidate("River Road", "Other Singer", version="studio")]
    choices = disambiguate(cands, "River Road", "Test Band")
    assert len(choices) == 1 and not needs_choice(choices, "Test Band")


def test_find_versions_survives_a_dead_source(make_http):
    http = make_http({"https://musicbrainz.org": (500, "boom")})
    choices, must, attempts = find_versions("River Road", "Test Band", sources=[MusicBrainz(http)])
    assert attempts[0].status == "error"
    assert len(choices) == 1 and choices[0].candidate.artist == "Test Band" and not must


def test_cifraclub_and_lacuerda_parse(make_http, fixtures):
    http = make_http({
        "https://www.cifraclub.com/test-band/river-road/": (200, page(fixtures, "cifraclub-page.html")),
        "https://acordes.lacuerda.net/test_band/river_road.shtml": (200, page(fixtures, "lacuerda-page.html")),
    })
    cc = CifraClub(http).sheet("River Road", "Test Band")
    lc = LaCuerda(http).sheet("River Road", "Test Band")
    assert cc.key == "G" and cc.chord_sequence()[:4] == ["G", "D", "Em", "C"]
    assert [s.kind for s in cc.sections] == ["intro", "verse", "chorus"]
    assert lc.chord_sequence() == cc.chord_sequence()     # latin notation read as American
    assert lc.sections[-1].kind == "chorus"


def test_lrclib_lyrics(make_http):
    http = make_http({"https://lrclib.net/api/get": (200, {"id": 7, "trackName": "River Road",
                      "artistName": "Test Band", "plainLyrics": "line one\nline two\n\nline three"})})
    sheet = Lrclib(http).sheet("River Road", "Test Band")
    assert not sheet.has_chords and len(sheet.sections) == 2


def test_robots_txt_is_respected(make_http):
    http = make_http({"https://www.cifraclub.com/": (200, "<pre>G\nla</pre>")},
                     robots="User-agent: *\nDisallow: /\n")
    with pytest.raises(SourceBlocked):
        CifraClub(http).sheet("River Road", "Test Band")


def test_gather_degrades_gracefully(make_http, fixtures):
    http = make_http({
        "https://www.cifraclub.com/": (403, "forbidden"),
        "https://acordes.lacuerda.net/test_band/river_road.shtml": (200, page(fixtures, "lacuerda-page.html")),
        "https://lrclib.net/api": (500, "down"),
    })
    res = gather("River Road", "Test Band", [CifraClub(http), LaCuerda(http), Lrclib(http)])
    status = {a.source: a.status for a in res.attempts}
    assert status == {"cifraclub": "blocked", "lacuerda": "ok", "lrclib": "error"}
    assert len(res.chord_sheets) == 1


def test_web_page_source(make_http):
    http = make_http({"https://example.org/song": (200, "<html><pre>C     G\nhola mundo</pre></html>")})
    sheet = WebPage("https://example.org/song", http).sheet("x", "y")
    assert sheet.chord_sequence() == ["C", "G"]


def test_public_apis_are_not_blocked_by_crawler_robots(make_http):
    http = make_http({"https://musicbrainz.org/ws/2/recording": (200, MB)}, robots="User-agent: *\nDisallow: /ws/\n")
    assert MusicBrainz(http).candidates("River Road")


# ------------------------------------------------------- 0.3.0 chord sites
SHEET = ("<html><body><h1>River Road</h1><pre>Sol            Re\nWalking down the river road\n"
         "Mim            Do\ncarrying a song I wrote</pre></body></html>")
INDEX = """<html><body><ul>
<li><a href="/t/test-band/other-song/">Other song</a></li>
<li><a href="/t/test-band/river-road-2.html">River Road (ver 2)</a></li>
<li><a href="https://elsewhere.example/river-road">River Road</a></li>
</ul></body></html>"""


def test_new_chord_sites(make_http):
    from chordbinder.sources import CifrasComBr, GuitarTabsCC
    http = make_http({"https://www.cifras.com.br/cifra/test-band/river-road": (200, SHEET),
                      "https://www.guitartabs.cc/tabs/t/test_band/river_road_crd.html": (200, SHEET)})
    for src in (CifrasComBr(http), GuitarTabsCC(http)):
        sheet = src.sheet("River Road", "Test Band")
        assert sheet.has_chords and sheet.source == src.name and sheet.chord_sequence()[:2] == ["G", "D"]


def test_artist_index_link_is_followed(make_http):
    from chordbinder.sources import GuitarETab
    http = make_http({"https://www.guitaretab.com/t/test-band/river-road-2.html": (200, SHEET),
                      "https://www.guitaretab.com/t/test-band/": (200, INDEX)})
    sheet = GuitarETab(http).sheet("River Road", "Test Band")
    assert sheet.url.endswith("river-road-2.html")


def test_lacuerda_falls_back_to_artist_index(make_http, fixtures):
    index = ('<html><body><h1>Test Band</h1><ul><li><a href="river_road-2">River road</a></li>'
             '<li><a href="otro">Otro tema</a></li></ul></body></html>')
    lc = "https://acordes.lacuerda.net/test_band/"
    http = make_http({lc + "river_road-2.shtml": (200, page(fixtures, "lacuerda-page.html")),
                      "https://acordes.lacuerda.net/test_band/river_road.shtml": (404, ""),
                      "https://acordes.lacuerda.net/test_band/": (200, index)})
    assert LaCuerda(http).sheet("River Road", "Test Band").url.endswith("river_road-2.shtml")


def test_page_without_chords_is_not_a_hit(make_http):
    from chordbinder.sources import CifrasComBr
    http = make_http({"https://www.cifras.com.br/": (200, "<pre>only words here\nand more words</pre>")})
    with pytest.raises(SourceNotFound):
        CifrasComBr(http).sheet("River Road", "Test Band")



# Original song lines only; the markup imitates each site's layout.
# ruff: noqa: E501
AW_SONG = """<html><body><h1 class="s-title">River Road</h1><div id="chordsArea" class="chords-area">
<pre id="chordsPre">Intro: <a rel="nofollow" style="color:#fcc107">Em7</a>&nbsp;&nbsp;<a rel="nofollow">G</a><br/>
<br/>
<a rel="nofollow">Em7</a>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;<a rel="nofollow">G</a><br/>
Walking down the river road<br/>
<a rel="nofollow">REm</a>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;<a rel="nofollow">A7(4)</a><br/>
carrying a song I wrote<br/>
<span&nbsp;class="tablatura">e|<a rel="nofollow">--0--3--</a>|</span></pre></div></body></html>"""
AW_ARTIST = """<html><body><ul id="awSongList" class="aw-song-list">
<li class="aw-song-item" data-title="otra cancion"><a class="aw-song-link" href="https://acordesweb.com/cancion/test-band/otra-cancion"><span class="aw-song-name">Otra canción</span></a></li>
<li class="aw-song-item" data-title="river road"><a class="aw-song-link" href="https://acordesweb.com/cancion/test-band/rver-road"><span class="aw-song-name">River Road</span></a></li>
</ul></body></html>"""


def test_acordesweb_markup_and_artist_page(make_http):
    from chordbinder.sources import AcordesWeb
    http = make_http({"https://acordesweb.com/cancion/test-band/rver-road": (200, AW_SONG),
                      "https://acordesweb.com/artista/test-band": (200, AW_ARTIST)})
    sheet = AcordesWeb(http).sheet("River Road", "Test Band")
    assert sheet.url.endswith("/rver-road")                   # old slug with the accented letter dropped
    assert sheet.chord_sequence()[:5] == ["Em7", "G", "Em7", "G", "Dm"]
    assert "A7sus4" in sheet.chord_sequence()
    line = next(ln for sec in sheet.sections for ln in sec.lines if ln.lyric.startswith("Walking"))
    assert line.chords == [(0, "Em7"), (15, "G")]               # &nbsp; alignment kept


CIFRAS = """<html><body><song-change-key original-key="F#m" initial-key=""></song-change-key>
<div class="component-song-show-chord-content font__monospace"><song-chord chords-used="Em7 G">
<pre><strong>[Intro]</strong> <span>Em7</span>  <span>G</span>
<span class="ui">Ocultar tablatura</span>
<span>Em7</span>          <span>G</span>
Walking down the river road
</pre></song-chord></div></body></html>"""
CIFRAS_ARTIST = """<html><body><ul><li><div><a class="song-title" href="/cifra/test-band/riverroad">River Road</a></div></li>
<li><div><a class="song-title" href="/cifra/test-band/otra">Otra</a></div></li></ul></body></html>"""


def test_cifras_key_and_redirect_to_artist_page():
    import httpx

    from chordbinder.sources import CifrasComBr
    from chordbinder.sources.base import HttpClient

    def handler(request):
        url = str(request.url)
        if url.endswith("robots.txt"):
            return httpx.Response(404)
        if url.endswith("/cifra/test-band/river-road"):       # wrong slug: the site redirects to the artist
            return httpx.Response(301, headers={"location": "https://www.cifras.com.br/test-band"})
        if url.endswith("/test-band"):
            return httpx.Response(200, text=CIFRAS_ARTIST)
        if url.endswith("/cifra/test-band/riverroad"):
            return httpx.Response(200, text=CIFRAS)
        return httpx.Response(404)

    http = HttpClient(transport=httpx.MockTransport(handler), min_interval=0, retries=0)
    sheet = CifrasComBr(http).sheet("River Road", "Test Band")
    assert sheet.key == "F#m" and sheet.url.endswith("/riverroad")
    assert "Ocultar" not in "\n".join(ln.lyric for s in sheet.sections for ln in s.lines)


LACUERDA = """<html><body><div id=tH1><h1><a class=r href='river_road'>River Road</a></h1></div>
<div id=tH4><pre id='tCode'></pre></div>
<div id=t_body><PRE>Intro<div></div>
<A>Bm</A>      <A>G</A>
Walking down the river road
<div></div>
<A>D</A>         <A>A</A>
carrying a song I wrote
</PRE></div></body></html>"""


def test_lacuerda_resolves_artist_through_letter_index(make_http):
    stub = "aqui llega:../tabs/l/los_test/index.html"
    letter = ('<html><body><ul id="i_main"><li><a href="/caminantes/"><em>Los</em> Caminantes</a></li>'
              '<li><a href="/tbanda/">Tbanda</a></li></ul></body></html>')
    artist = ('<html><body><h1>Caminantes</h1><ul><li><a href="river_road">River Road</a></li>'
              '<li><a href="otro">Otro</a></li></ul></body></html>')
    base = "https://acordes.lacuerda.net/"
    http = make_http({base + "los_caminantes/": (200, stub), base + "caminantes/river_road.shtml": (200, LACUERDA),
                      base + "caminantes/": (200, artist), base + "tabs/c/": (200, letter)})
    sheet = LaCuerda(http).sheet("River Road", "Los Caminantes")
    assert sheet.url == base + "caminantes/river_road.shtml"
    assert sheet.chord_sequence() == ["Bm", "G", "D", "A"]


def test_chords_and_tabs_inline_sup():
    from chordbinder.sources import ChordsAndTabs
    artist = ('<ol><li><a href="/song/name/test-band-mr-river-road">Mr River Road</a></li>'
              '<li><a href="/song/name/test-band-river-road-3">River Road</a></li></ol>')
    song = ('<div id="snippet--snippetXteView" class="xte-view"><div class="song">Wal<sup>Em7</sup>king down the '
            '<sup>G</sup>river road<br>carrying a <sup>D</sup>song I wrote</div></div>')
    http = mock_http({"https://www.chords-and-tabs.net/songs/by/test-band": (200, artist),
                      "https://www.chords-and-tabs.net/song/name/test-band-river-road-3": (200, song)})
    sheet = ChordsAndTabs(http).sheet("River Road", "Test Band")
    first = sheet.sections[0].lines[0]
    assert first.lyric == "Walking down the river road" and first.chords == [(3, "Em7"), (17, "G")]


def test_guitaretab_picks_the_chords_row(make_http):
    from chordbinder.sources import GuitarETab
    rows = ('<div class="gt-list__row"><div class="gt-list__cell-title"><a class="gt-link" href="/t/test-band/1.html">'
            'River Road tab</a></div></div><div class="gt-list__row"><div class="gt-list__cell-title">'
            '<a class="gt-link" href="/t/test-band/2.html">River Road chords</a></div></div>')
    page = ('<div class="gt-tab-content"><pre class="js-tab-fit-to-screen"><span class="js-tab-row">'
            '<span class="gt-chord js-tab-ch">G</span>      <span class="gt-chord js-tab-ch">D</span></span>\n'
            '<span class="js-tab-row">Walking down the river road</span></pre></div>')
    http = make_http({"https://www.guitaretab.com/t/test-band/all.htm": (200, rows),
                      "https://www.guitaretab.com/t/test-band/2.html": (200, page)})
    assert GuitarETab(http).sheet("River Road", "Test Band").chord_sequence() == ["G", "D"]
