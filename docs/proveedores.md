# Motor multi-proveedor (ChordBinder 1.2)

Objetivo: que ChordBinder no dependa de una sola base. Cada dato de un tema
(versión/grabación, tonalidad, tempo, duración, acordes, tablaturas, enlace a
la letra) puede venir de varios proveedores; el motor los consulta en orden,
cae al siguiente si uno falla y **contrasta** lo que devuelven antes de darlo
por válido.

## 1. Piezas

```
chordbinder/providers/
  base.py        Provider, Query, Evidence, Terms (términos de uso de cada fuente)
  http.py        cliente HTTP con caché en disco, límite por host, reintentos
  engine.py      registro, orden y fallback, informe de lo que se consultó
  contrast.py    contraste de acordes entre fuentes (consenso / discrepancias)
  musicbrainz.py versiones: artista, año, álbum, duración (sin clave)
  lrclib.py      duración, álbum, si es instrumental (la letra NO se usa)
  getsongbpm.py  tonalidad y tempo (clave gratuita + enlace obligatorio)
  musixmatch.py  enlace con licencia a la letra (clave); nunca guarda el texto
  local.py       evidencia guardada por el agente o el usuario (acordes, tabs)
```

## 2. Interfaz de proveedor

```python
class Provider:
    name: str                 # "musicbrainz"
    kinds: set[str]           # {"versions", "metadata", "lyrics_link", "chords", "tabs"}
    terms: Terms              # cómo se puede usar (ver punto 5)
    def available(self) -> str | None   # None = listo; si no, motivo ("falta clave")
    def versions(self, q) -> list[Version]
    def metadata(self, q) -> list[Evidence]   # key, tempo, duration, album, year...
    def lyrics_link(self, q) -> LyricsLink | None
    def chords(self, q) -> list[ChordChart]
```

Cada respuesta es `Evidence(field, value, provider, url, confidence)`: el
valor siempre viaja con su fuente, así el PDF lista las fuentes reales.

## 3. Fallback y orden

- Los proveedores se ordenan por prioridad (configurable en
  `my-songbook/config.json` → `"providers": ["musicbrainz", ...]`).
- Para cada pregunta el motor recorre los que la responden. Un error de red,
  un 429/503 o una clave faltante **no corta**: se anota en el informe
  (`attempts`) y se sigue con el próximo.
- Para datos que se contrastan (tonalidad, tempo, acordes) no se detiene en el
  primero: junta todos los disponibles hasta un tope y después decide.

## 4. Contraste entre fuentes

- **Metadatos** (tonalidad, tempo, duración): se normalizan (enarmonías,
  `Am` = `A minor`, tempo ±3 BPM, duración ±3 s). Si ≥2 fuentes
  independientes coinciden → `verificado`; si discrepan → se elige la que
  coincide con la grabación elegida y se deja una nota; si hay una sola →
  `sin verificar`.
- **Acordes**: cada fuente aporta una secuencia por sección. Se transportan a
  una tonalidad común, se normalizan (`C#`=`Db`, `Amin`=`Am`; extensiones
  opcionales como `7`/`sus` se comparan también "reducidas") y se alinean
  (difflib). Resultado por sección: `coinciden`, `difieren en …` (lista de
  acordes y posición) o `una sola fuente`. Nunca se completa un hueco de
  memoria.

## 5. Términos de uso: qué se hace con cada fuente

| Fuente | Acceso | Qué tomamos | Límite |
|---|---|---|---|
| MusicBrainz | API pública, sin clave | versiones, año, álbum, duración | 1 consulta/s, User-Agent con contacto |
| LRCLIB | API pública, sin clave | duración, álbum, instrumental | moderado (0,5 s); **la letra no se guarda** |
| GetSongBPM | API, clave gratuita | tonalidad, tempo, compás | enlace a getsongbpm.com obligatorio |
| Musixmatch | API, clave | `track_share_url` (referencia a la página de letra) | no ofrece texto imprimible en esta integración |
| Cifraclub, LaCuerda, Ultimate Guitar, Songsterr | sin API pública; sus términos no permiten bajar el sitio automáticamente | el agente los abre en el navegador como haría una persona y guarda los acordes que leyó con la URL (proveedor `local`) | uno por vez |
| Usuario / dominio público | archivos propios | todo, incluida la letra | — |

**Letras**: el motor imprime texto completo cuando es de dominio público, lo
aporta el usuario o una API concede expresamente permiso para reproducirlo.
No extrae ni copia letras completas desde sitios no licenciados. La URL de
Musixmatch queda como metadato de procedencia; nunca se imprime un QR, enlace
ni búsqueda web en las hojas A4 para sustituir la letra.

## 6. Caché y límites

- Caché en disco en `my-songbook/.cache/providers/` (JSON por URL, con fecha).
  Vida útil: 30 días para metadatos, 7 para búsquedas. `--no-cache` la saltea.
- Límite por host (intervalo mínimo entre consultas) y reintento con espera
  (respeta `Retry-After`) hasta 2 veces ante 429/503.
- Sin red: el motor usa la caché y lo dice en el informe.

## 7. Claves

Variables de entorno o `my-songbook/config.json` (nunca en el repo):
`CHORDBINDER_GETSONGBPM_KEY`, `CHORDBINDER_MUSIXMATCH_KEY`.
Sin clave, ese proveedor figura como "no configurado" y el resto sigue.

## 8. Comandos

- `chordbinder providers` – estado de cada proveedor y sus términos.
- `chordbinder lookup "Tema" ["Artista"]` – versiones + tonalidad/tempo
  contrastados + enlace a la letra, en JSON (lo usa el agente).
- `chordbinder contrast fuente1.json fuente2.json` – compara acordes.
- `chordbinder prepare` – crea el tema con datos contrastados e incorpora un
  archivo de letra propio si se proporciona. No agrega QR ni enlaces a las
  hojas A4 cuando falta texto imprimible.
