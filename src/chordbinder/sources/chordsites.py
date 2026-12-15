"""Free chord websites that publish chords over lyrics as plain text.

Each site is read the way a browser would show it (one page, polite rate,
robots.txt respected). If a site blocks the request or the page layout
changes, the source raises and the search simply carries on with the others.
Pages are read for the user's personal use and never stored in the package.
"""
from __future__ import annotations

import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from rapidfuzz import fuzz

from ..models import Sheet
from ..music.chordsheet import parse_text
from .base import HttpClient, Source, SourceError, SourceNotFound, slugify


def pre_text(html: str, selectors: tuple[str, ...] = ("pre",)) -> str:
    """Text of the main <pre> block (chords sites keep the sheet there)."""
    soup = BeautifulSoup(html, "html.parser")
    for sel in selectors:
        nodes = soup.select(sel)
        if nodes:
            best = max(nodes, key=lambda n: len(n.get_text()))
            return best.get_text()
    raise SourceError("no chord sheet found in the page")


_BR = re.compile(r"<br\s*/?>[ \t]*\r?\n?", re.I)   # "<br/>" + newline = one break
_TAG = re.compile(r"<[^>]+>")
_CF_EMAIL = re.compile(r'<a[^>]*__cf_email__[^>]*>.*?</a>|\[email(?:&#160;|\s|&nbsp;)protected\]', re.I | re.S)


def markup_text(fragment: str) -> str:
    """Text of a chord sheet whose chords are marked up inline
    (``<a>Em7</a>``, ``<span>G</span>``, ``<br/>``, ``&nbsp;`` for alignment):
    keeps every column where it is, so chords stay over their syllable."""
    import html as _html
    t = _CF_EMAIL.sub("", fragment)
    t = re.sub(r"\r\n|\r|\u2028|\u2029|\x85", "\n", t)
    t = re.sub(r"<span(?:&nbsp;|\xa0|&#160;)+class=", "<span class=", t)     # broken tags (acordesweb)
    t = _BR.sub("\n", t)
    t = re.sub(r"</?(div|p)\b[^>]*>", "\n", t, flags=re.I)
    t = _TAG.sub("", t)
    t = _html.unescape(t).replace("\xa0", " ").replace("\t", "    ")
    t = re.sub(r"\r\n|\r|\u2028|\u2029|\x85|\x0b|\x0c", "\n", t)
    return re.sub(r"\n{3,}", "\n\n", t)


def sup_text(fragment: str) -> str:
    """ChordPro-like inline chords (``xx<sup>G</sup>yy``, chords-and-tabs) to
    chords-over-lyrics text."""
    out: list[str] = []
    for raw in markup_text(re.sub(r"<sup[^>]*>(.*?)</sup>", r"[\1]", fragment, flags=re.S | re.I)).split("\n"):
        chords, lyric, col = [], "", 0
        for part in re.split(r"(\[[^\]]+\])", raw):
            if part.startswith("[") and part.endswith("]"):
                chords.append((col, part[1:-1]))
            else:
                lyric += part
                col += len(part)
        if chords:
            line = ""
            for c, name in chords:
                line += " " * max(c - len(line), 1 if line else 0) + name
            out.append(line.rstrip())
        out.append(lyric.rstrip())
    return "\n".join(out)


def _meta(html: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    return {"page_title": title}


class WebPage(Source):
    """Any URL given by the user: the biggest <pre> block (or the page text)."""

    name = "web"
    kind = "chords"
    terms = "A page the user chose to read."

    def __init__(self, url: str, http: HttpClient | None = None, name: str | None = None):
        super().__init__(http)
        self.url = url
        if name:
            self.name = name

    def sheet(self, title: str, artist: str) -> Sheet:
        html = self.http.get(self.url).text
        try:
            text = pre_text(html)
        except SourceError:
            text = BeautifulSoup(html, "html.parser").get_text("\n")
        sheet = parse_text(text, title=title, artist=artist, source=self.name, url=self.url)
        if not sheet.sections:
            raise SourceNotFound(f"{self.url}: no chords or lyrics found")
        return sheet


class CifraClub(Source):
    """Cifra Club (cifraclub.com / .com.br): huge free community catalogue in
    Portuguese, Spanish and English; the sheet lives in <pre>."""

    name = "cifraclub"
    kind = "chords"
    homepage = "https://www.cifraclub.com"
    terms = "Free to read; read one page at a time for personal use."
    base = "https://www.cifraclub.com"

    def url(self, title: str, artist: str) -> str:
        return f"{self.base}/{slugify(artist)}/{slugify(title)}/"

    def sheet(self, title: str, artist: str) -> Sheet:
        url = self.url(title, artist)
        html = self.http.get(url).text
        text = pre_text(html)
        sheet = parse_text(text, title=title, artist=artist, source=self.name, url=url)
        m = re.search(r'id="cifra_tom"[^>]*>.*?<a[^>]*>([^<]+)</a>', html, re.S)
        if m and not sheet.key:
            from ..music.chordsheet import _chord_token
            sheet.key = _chord_token(m.group(1).strip()) or sheet.key
        if not sheet.sections:
            raise SourceNotFound(f"{url}: empty sheet")
        return sheet


_ARTICLES = re.compile(r"^(the|los|las|el|la|les|le|os|as|o|a)\s+", re.I)


def _simple(text: str) -> str:
    """Comparable form: lowercase ASCII words, no brackets or punctuation."""
    return slugify(re.sub(r"\(.*?\)|\[.*?\]", " ", text), " ")


def _compact(text: str) -> str:
    return _simple(text).replace(" ", "")


def _match_score(want: str, text: str) -> float:
    a, b = _simple(want), _simple(text)
    if not a or not b:
        return 0.0
    if a.replace(" ", "") == b.replace(" ", ""):          # "ji ji ji" == "jijiji"
        return 100.0
    score = fuzz.ratio(a, b)                               # "de msica ligera" ~ "de musica ligera"
    if b.startswith(a) and len(b) - len(a) <= 12:
        score = max(score, 92.0)                           # "wonderwall chords", "wonderwall ver 2"
    return score


def find_song_link(html: str, page_url: str, title: str, *, href_must: str = "", cutoff: float = 85,
                   select: str = "a[href]", keep=None, clean=None) -> str:
    """On an artist page, the link whose text (or file name) best matches
    ``title``. Raises SourceNotFound when nothing is close enough."""
    soup = BeautifulSoup(html, "html.parser")
    best, best_score = "", 0.0
    for a in soup.select(select):
        href = urljoin(page_url, a.get("href", ""))
        if href_must and href_must not in href:
            continue
        text = a.get("data-title") or a.get_text(" ", strip=True)
        if keep and not keep(text):
            continue
        if clean:
            text = clean(text)
        name = href.rstrip("/").rsplit("/", 1)[-1].rsplit(".", 1)[0]
        name = re.sub(r"[-_]\d+$", "", name)
        score = max(_match_score(title, text), _match_score(title, name.replace("_", " ").replace("-", " ")))
        if score > best_score:
            best, best_score = href, score
    if best_score < cutoff:
        raise SourceNotFound(f"{page_url}: no link for '{title}'")
    return best


def artist_slugs(artist: str, sep: str = "-") -> list[str]:
    """Slugs a site may use for an artist: full name, without article."""
    out = [slugify(artist, sep)]
    bare = _ARTICLES.sub("", artist)
    if bare != artist:
        out.append(slugify(bare, sep))
    return [o for i, o in enumerate(out) if o and o not in out[:i]]


def _finish(text: str, url: str, title: str, artist: str, name: str, key: str | None = None) -> Sheet:
    sheet = parse_text(text, title=title, artist=artist, source=name, url=url)
    if key and not sheet.key:
        from ..music.chordsheet import _chord_token
        sheet.key = _chord_token(key) or sheet.key
    if not sheet.sections or not sheet.has_chords:
        raise SourceNotFound(f"{url}: no chords in the page")
    return sheet


def _sheet_from(http: HttpClient, url: str, title: str, artist: str, name: str,
                selectors: tuple[str, ...] = ("pre",)) -> Sheet:
    html = http.get(url).text
    soup = BeautifulSoup(html, "html.parser")
    for sel in selectors:
        nodes = soup.select(sel)
        if nodes:
            node = max(nodes, key=lambda n: len(n.get_text()))
            return _finish(markup_text(node.decode_contents()), url, title, artist, name)
    raise SourceNotFound(f"{url}: no chord sheet in the page")


class AcordesWeb(Source):
    """acordesweb.com: Spanish-language catalogue of ~390,000 songs (robots.txt
    allows everything). The artist page lists every song; the sheet is in
    ``pre#chordsPre`` with chords in ``<a>`` tags."""

    name = "acordesweb"
    kind = "chords"
    homepage = "https://acordesweb.com"
    terms = "Free to read; read one page at a time for personal use."
    base = "https://acordesweb.com"

    def song_url(self, artist_slug: str, title: str) -> str:
        return f"{self.base}/cancion/{artist_slug}/{slugify(title)}"

    def _read(self, url: str, title: str, artist: str) -> Sheet:
        html = self.http.get(url).text
        soup = BeautifulSoup(html, "html.parser")
        node = soup.select_one("pre#chordsPre") or soup.select_one("#chordsArea pre")
        if node is None:
            raise SourceNotFound(f"{url}: no chord sheet in the page")
        return _finish(markup_text(node.decode_contents()), url, title, artist, self.name)

    def sheet(self, title: str, artist: str) -> Sheet:
        last: Exception = SourceNotFound(f"acordesweb: {artist} not found")
        for a in artist_slugs(artist):
            try:
                return self._read(self.song_url(a, title), title, artist)
            except SourceNotFound as e:
                last = e
            # the file name may differ (old slugs drop accented letters): use the artist page
            index = f"{self.base}/artista/{a}"
            try:
                page = self.http.get(index).text
                link = find_song_link(page, index, title, select="ul#awSongList a.aw-song-link, a[href*='/cancion/']",
                                      href_must=f"/cancion/{a}/")
            except SourceNotFound as e:
                last = e
                continue
            if link != self.song_url(a, title):
                return self._read(link, title, artist)
        raise last


class CifrasComBr(Source):
    """cifras.com.br: big free catalogue (Brazilian, Latin American and
    international). Chords are ``<span>`` inside the ``<pre>``; the page also
    states the original key. A wrong song address redirects to the artist page,
    where the right link is looked up."""

    name = "cifras"
    kind = "chords"
    homepage = "https://www.cifras.com.br"
    terms = "Free to read; read one page at a time for personal use (no search pages, per robots.txt)."
    base = "https://www.cifras.com.br"

    def url(self, title: str, artist: str) -> str:
        return f"{self.base}/cifra/{slugify(artist)}/{slugify(title)}"

    def _parse(self, html: str, url: str, title: str, artist: str) -> Sheet:
        soup = BeautifulSoup(html, "html.parser")
        node = soup.select_one("song-chord pre") or soup.select_one(".component-song-show-chord-content pre")
        if node is None:
            nodes = soup.select("pre")
            if not nodes:
                raise SourceNotFound(f"{url}: no chord sheet in the page")
            node = max(nodes, key=lambda n: len(n.get_text()))
        for ui in node.select("span[class], button"):          # "hide tablature" and other controls
            ui.decompose()
        key = None
        k = soup.select_one("song-change-key[original-key]")
        if k is not None:
            key = k.get("original-key")
        else:
            m = re.search(r'"musicalKey"\s*:\s*"([^"]+)"', html)
            key = m.group(1) if m else None
        return _finish(markup_text(node.decode_contents()), url, title, artist, self.name, key)

    def sheet(self, title: str, artist: str) -> Sheet:
        url = self.url(title, artist)
        r = self.http.get(url)
        if "/cifra/" in str(r.url):
            return self._parse(r.text, str(r.url), title, artist)
        # redirected to the artist page: the song has another file name there
        index = str(r.url)
        link = find_song_link(r.text, index, title, select="a.song-title[href*='/cifra/'], a[href*='/cifra/']",
                              href_must="/cifra/")
        if link.rstrip("/") == url.rstrip("/"):
            raise SourceNotFound(f"{url}: not found")
        r = self.http.get(link)
        return self._parse(r.text, link, title, artist)


def _lacuerda_stub(html: str) -> bool:
    """LaCuerda answers 200 with a tiny "aqui llega:…" page for unknown artists."""
    return len(html) < 120 or html.lstrip().lower().startswith("aqui llega")


class LaCuerda(Source):
    """LaCuerda.net: Spanish-language community chords. The artist page lists
    the songs; ``<song>.shtml`` is the first version, with chords in ``<A>``
    inside ``#t_body PRE``. Artist slugs drop articles ("chalchaleros") or
    are shortened ("patricio_rey"): the letter index resolves them."""

    name = "lacuerda"
    kind = "chords"
    homepage = "https://acordes.lacuerda.net"
    terms = "Free to read; read one page at a time for personal use."
    base = "https://acordes.lacuerda.net"

    def url(self, title: str, artist: str) -> str:
        return f"{self.base}/{slugify(artist, '_')}/{slugify(title, '_')}.shtml"

    def _artist_page(self, artist: str) -> tuple[str, str]:
        for a in artist_slugs(artist, "_"):
            index = f"{self.base}/{a}/"
            try:
                html = self.http.get(index).text
            except SourceNotFound:
                continue
            if not _lacuerda_stub(html):
                return index, html
        # look the artist up in the letter index (e.g. "Los Redondos" -> /patricio_rey/)
        bare = _ARTICLES.sub("", artist).strip()
        letter = slugify(bare, "_")[:1]
        if not letter:
            raise SourceNotFound(f"lacuerda: no artist {artist}")
        letter = "_num" if letter.isdigit() else letter
        idx_url = f"{self.base}/tabs/{letter}/"
        link = find_song_link(self.http.get(idx_url).text, idx_url, bare, select="ul#i_main a[href], a[href]",
                              cutoff=80)
        html = self.http.get(link).text
        if _lacuerda_stub(html):
            raise SourceNotFound(f"lacuerda: no artist {artist}")
        return link, html

    def _read(self, url: str, title: str, artist: str) -> Sheet:
        html = self.http.get(url).text
        m = re.search(r"<div id=['\"]?t_body['\"]?>\s*<pre>(.*?)</pre>", html, re.I | re.S)
        if m:
            return _finish(markup_text(m.group(1)), url, title, artist, self.name)
        soup = BeautifulSoup(html, "html.parser")
        nodes = [n for n in soup.select("pre") if n.get_text(strip=True)]
        if not nodes:
            raise SourceNotFound(f"{url}: no chord sheet in the page")
        node = max(nodes, key=lambda n: len(n.get_text()))
        return _finish(markup_text(node.decode_contents()), url, title, artist, self.name)

    def sheet(self, title: str, artist: str) -> Sheet:
        url = self.url(title, artist)
        try:
            return self._read(url, title, artist)
        except SourceNotFound:
            pass
        index, html = self._artist_page(artist)
        link = find_song_link(html, index, title, href_must=index)
        link = re.sub(r"\.shtml$", "", link.rstrip("/")) + ".shtml"
        if link == url:
            raise SourceNotFound(f"{url}: no chords in the page")
        return self._read(link, title, artist)


class ChordsAndTabs(Source):
    """chords-and-tabs.net: large international archive; chords are inline
    ``<sup>`` marks inside the words (converted to chords over lyrics)."""

    name = "chordsandtabs"
    kind = "chords"
    homepage = "https://www.chords-and-tabs.net"
    terms = "Free to read; read one page at a time for personal use."
    base = "https://www.chords-and-tabs.net"

    def sheet(self, title: str, artist: str) -> Sheet:
        last: Exception = SourceNotFound(f"chords-and-tabs: {artist} not found")
        for a in artist_slugs(artist):
            index = f"{self.base}/songs/by/{a}"
            try:
                html = self.http.get(index).text
                prefix = f"/song/name/{a}-"
                soup = BeautifulSoup(html, "html.parser")
                # compare the song part of the slug (oasis-wonderwall-3 -> wonderwall); "mr-wonderwall" loses
                best, best_score = "", 0.0
                for link in soup.select("a[href*='/song/name/']"):
                    href = urljoin(index, link["href"])
                    if prefix not in href:
                        continue
                    song = re.sub(r"-\d+$", "", href.split(prefix, 1)[1])
                    score = max(_match_score(title, song.replace("-", " ")),
                                _match_score(title, link.get_text(" ", strip=True)))
                    if score > best_score:
                        best, best_score = href, score
                if best_score < 85:
                    raise SourceNotFound(f"{index}: no link for '{title}'")
                page = self.http.get(best).text
            except SourceNotFound as e:
                last = e
                continue
            soup = BeautifulSoup(page, "html.parser")
            view = soup.select_one(".xte-view") or soup.select_one("#snippet--snippetXteView")
            blocks = view.select("div.song") if view else []
            if not blocks:
                raise SourceNotFound(f"{best}: no chord sheet in the page")
            text = "\n\n".join(sup_text(b.decode_contents()) for b in blocks)
            return _finish(text, best, title, artist, self.name)
        raise last


class GuitarTabsCC(Source):
    """guitartabs.cc: English-language chord archive (``_crd.html`` pages,
    chords in ``pre a.ch``). Asks for 3 s between requests."""

    name = "guitartabs"
    kind = "chords"
    homepage = "https://www.guitartabs.cc"
    terms = "Free to read; read one page at a time for personal use (Crawl-delay 3)."
    base = "https://www.guitartabs.cc"

    def url(self, title: str, artist: str) -> str:
        a = slugify(_ARTICLES.sub("", artist) if artist.lower().startswith("the ") else artist, "_")
        return f"{self.base}/tabs/{a[:1]}/{a}/{slugify(title, '_')}_crd.html"

    def sheet(self, title: str, artist: str) -> Sheet:
        return _sheet_from(self.http, self.url(title, artist), title, artist, self.name)


class GuitarETab(Source):
    """guitaretab.com: ``all.htm`` lists every song of the artist; we follow
    the "chords" link whose name matches and read its ``<pre>``."""

    name = "guitaretab"
    kind = "chords"
    homepage = "https://www.guitaretab.com"
    terms = "Free to read; read one page at a time for personal use."
    base = "https://www.guitaretab.com"

    def artist_url(self, artist: str) -> str:
        a = slugify(artist)
        return f"{self.base}/{a[:1]}/{a}/"

    def sheet(self, title: str, artist: str) -> Sheet:
        folder = self.artist_url(artist)
        html = ""
        for index in (folder + "all.htm", folder):
            try:
                html = self.http.get(index).text
                break
            except SourceNotFound:
                continue
        if not html:
            raise SourceNotFound(f"{folder}: artist not found")
        link = find_song_link(html, folder, title, href_must=folder,
                              keep=lambda t: not re.search(r"\b(tab|bass|drum|drums|ukulele)\s*$", t, re.I),
                              clean=lambda t: re.sub(r"\s*\b(chords?|crd)\s*$", "", t, flags=re.I))
        return _sheet_from(self.http, link, title, artist, self.name,
                           ("pre.js-tab-fit-to-screen", ".gt-tab-content pre", "pre"))
