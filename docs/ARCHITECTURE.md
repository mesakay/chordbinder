# Arquitectura / Architecture

```
src/chordbinder/
  models.py            LyricLine, Section, Tab, Sheet (lo que dice una fuente), Candidate, Song (resultado)
  pipeline.py          Request -> fuentes -> cross-check -> nivel -> Song (API de alto nivel)
  cli.py               chordbinder search | make | render | parse | sources | doctor | web
  web/                 app local para Chrome (server.py, settings.py, static/)
  search/
    engine.py          find_versions() y gather(): consulta cada fuente, nunca se corta por un error
    agent.py           hunt(): el agente de búsqueda; recorre las fuentes, prueba variantes del título y
                       del artista, avisa cada paso (on_event) y para cuando dos fuentes coinciden
    discover.py        búsqueda por género / país / década: artistas primero (sinónimos de género),
                       popularidad de ListenBrainz, y filtros que se aflojan en vez de devolver 0
    disambiguation.py  agrupa grabaciones (homónimos, en vivo, acústica), lista numerada
  sources/
    base.py            HttpClient (httpx, robots.txt, User-Agent, intervalo por host, reintentos) y Source
    musicbrainz.py     versiones/grabaciones (CC0)
    lrclib.py          letra: LRCLIB y lyrics.ovh (APIs públicas)
    chordsites.py      AcordesWeb, cifras.com.br, LaCuerda, chords-and-tabs, guitaretab, guitartabs.cc,
                       Cifra Club y WebPage (cualquier URL). Cuando la dirección directa falla, leen la
                       página del artista y eligen el tema más parecido (rapidfuzz). markup_text() conserva
                       las columnas de los acordes marcados con <a>/<span>/&nbsp;; sup_text() convierte
                       acordes en línea (<sup>) a "acordes encima de la letra".
    local.py           archivo del usuario (texto o ChordPro)
  music/
    chords.py          parseo, normalización, transposición, detección de tonalidad
    notation.py        C / Do / H (ida y vuelta)
    chordsheet.py      parser "acordes sobre la letra" y ChordPro, secciones multilingües, tablaturas
    shapes.py          formas abiertas, fáciles y móviles (E, A, D) con dedos y cejilla automáticos
    levels.py          principiante / intermedio / avanzado, cejilla sugerida, riff simplificado
    crosscheck.py      tonalidad de consenso, transporte, similitud (rapidfuzz), medoide, notas
  pdf/
    fonts.py           fuente Unicode del sistema (DejaVu/Noto/Arial) o Helvetica
    render.py          página 1 (ajuste de tamaño, 1-2 columnas, repeticiones) y página 2 (diagramas, tabs)
  i18n/*.json          rótulos y notas en es, en, pt, fr, it, de
```

## Agregar una fuente

```python
from chordbinder.sources.base import Source, SourceNotFound
from chordbinder.music.chordsheet import parse_text

class MiSitio(Source):
    name, kind, homepage = "misitio", "chords", "https://misitio.example"
    terms = "Lectura pública, una página por tema."

    def sheet(self, title, artist):
        url = f"{self.homepage}/{artist}/{title}"
        html = self.http.get(url).text          # respeta robots.txt y el ritmo por host
        sheet = parse_text(extraer_texto(html), title=title, artist=artist, source=self.name, url=url)
        if not sheet.sections:
            raise SourceNotFound(url)
        return sheet
```

Registrala en `sources/__init__.py` (`REGISTRY` y, si corresponde,
`DEFAULT_CHORD_SOURCES`) y agregá un test con `make_http` (ver
`tests/conftest.py`) usando una página de prueba con contenido original.

## Notas impresas

Las notas se guardan como códigos (`@capo:2`, `@transposed_source:X|A|G`) y se
traducen al imprimir (`i18n/*.json`, clave `notes`). Un idioma sin traducción
usa el inglés.
