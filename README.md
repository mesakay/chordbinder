# ChordBinder

*Your own guitar songbook in any language: an AI agent finds and cross-checks
chords and tabs, and prints clean two-page PDFs.*

**[Español](#español) · [English](#english)**

Autor / author: Maximiliano del Cerro · Licencia / license: MIT · **Gratis y de código abierto / free and open source**

**[⬇ Descargar / Download (ZIP)](https://github.com/mesakay/chordbinder/archive/refs/heads/main.zip)** · doble clic en `iniciar.bat` (Windows) o `iniciar.command` (Mac/Linux) / double-click `iniciar.bat` or `iniciar.command`.

> ChordBinder busca acordes y letras en sitios públicos en el momento, para tu estudio personal. No incluye ni
> distribuye letras: son de sus autores. / ChordBinder fetches chords and lyrics from public sites at run time, for
> personal study. It ships no lyrics; they belong to their authors.

---

## Español

ChordBinder es a la vez un **paquete de Python** (CLI y módulo) y un **skill
de Claude Code**. Le pedís un tema y te devuelve un PDF A4 de **exactamente
dos páginas**:

| Página 1 | Página 2 |
|---|---|
| Título, artista, tonalidad, tempo y compás (si se conocen), cejilla, notación y nivel. Letra completa por estrofas / estribillos / puente con cada acorde **encima de la sílaba donde entra**. | Diagrama de cada acorde usado (cuerdas, trastes, dedos, cejilla, nombre en la notación elegida), rasgueo sugerido, **tablatura de los riffs** en monoespaciado y notas breves del cruce de fuentes. |

### Qué hace

1. **Busca el tema** en MusicBrainz y, si hay homónimos o versiones (en vivo,
   acústica…), **se detiene y muestra una lista numerada** para que elijas.
2. **Busca como un agente** en varias fuentes gratuitas (AcordesWeb,
   cifras.com.br, LaCuerda, chords-and-tabs, guitaretab, guitartabs.cc, Cifra
   Club; LRCLIB y lyrics.ovh para la letra; cualquier URL o archivo que le
   pases). Si un sitio no tiene el tema, lee la lista de temas del artista y
   prueba otras formas de escribirlo, avisando cada paso. Si una fuente falla o
   bloquea, sigue con las demás.
3. **Cruza las fuentes**: detecta la tonalidad de cada una (teniendo en cuenta
   la cejilla), transporta todo a la tonalidad en la que coinciden más fuentes,
   compara progresiones con `rapidfuzz`, elige la versión más consistente y
   anota discrepancias, letras incompletas y ajustes de tonalidad.
4. **Adapta al nivel**: Principiante (acordes abiertos, cejilla si evita
   cejillas de dedo, riff sin técnicas), Intermedio (cejillas e inversiones
   útiles, riff con técnicas), Avanzado (voicings extendidos y el riff completo).
5. **Convierte la notación**: **Do** (Do Re Mi), **C** (C D E) u **H**
   (alemana: H = Si, B = Sib), en la letra, el encabezado y los diagramas.
6. **Imprime el PDF**: elige el tamaño de letra más grande que entra, pasa a
   dos columnas si hace falta y, si aun así no entra, imprime una sola vez las
   secciones repetidas. Nunca genera 1 ni 3 páginas.

### Instalación

```bash
pip install git+https://github.com/mesakay/chordbinder
# o, desde una copia del repositorio:
pip install -e ".[dev]"
chordbinder doctor          # verifica dependencias y fuentes tipográficas
```

Requiere Python 3.10+. Dependencias (en `pyproject.toml`): `httpx`,
`beautifulsoup4`, `rapidfuzz`, `reportlab`; para desarrollo `pytest`, `ruff`,
`pypdf`. Para acentos y flechas de rasgueo conviene tener instaladas las
fuentes DejaVu o Noto (si no, se usa Helvetica).

### App en Chrome (la forma más fácil)

![Buscador](docs/app-buscador.png)

1. Instalá Python 3.10 o más nuevo (en Windows, tildá «Add Python to PATH»).
2. [Bajá el ZIP](https://github.com/mesakay/chordbinder/archive/refs/heads/main.zip) (o **Code → Download ZIP** en GitHub) y descomprimilo.
3. Doble clic en **`iniciar.bat`** (Windows) o **`iniciar.command`** (Mac/Linux). La primera vez instala
   todo solo, después abre Chrome en `http://localhost:8765`.

Desde la app:

- **Al entrar** aparece el logo animado mientras carga y después elegís el **idioma** (español, English,
  português, français, italiano, Deutsch). Toda la app y las hojas quedan en ese idioma; se cambia cuando
  quieras con el botón del globo, arriba. Tildando «Recordar mi idioma» no vuelve a preguntar.
- **Filtros universales y editables:** décadas desde 1920, géneros de todo el mundo (más «Otro género» para
  escribir el que quieras) y países según tu idioma, más «Otro país» con la lista completa. Todo entra en la
  ventana, también en el celular: nada se sale por los costados.
- **Buscador** por tema, artista o todo junto, con filtros por **década**, **género** y **país**. Al buscar un
  artista aparecen sus fichas y, con un clic, todos sus temas. Los homónimos y las versiones en vivo o acústicas
  aparecen por separado para que elijas.
- **Ficha del tema:** elegís nivel (Principiante / Intermedio / Avanzado) y notación (Do / C / H) y tocás
  **«Armar mis 2 hojas A4»**. Ves la vista previa y podés cambiar nivel, notación o transportar ± medio tono al
  instante, sin volver a buscar.
- **Imprimir** (las dos hojas A4), **Descargar PDF**, **Guardar en mi colección** y **Guardar en Google Drive**.
- Si ninguna fuente tiene los acordes, la app te dice cuáles probó y podés pegar la dirección de una página o
  el texto de los acordes.
- **Mi colección:** tus temas guardados, para abrir, imprimir, cambiar de nivel o quitar (van a una papelera
  dentro de la carpeta, nada se borra del todo).

![Hojas](docs/app-hojas.png)

La app corre solo en tu computadora (`127.0.0.1`); nadie más puede entrar. También se abre con
`chordbinder web` (`--port`, `--no-browser`).

### Google Drive: tu colección en todos tus dispositivos

Hay dos formas, y podés usar las dos:

**A. Carpeta sincronizada (sin claves).** Instalá [Google Drive para escritorio](https://www.google.com/drive/download/).
ChordBinder la detecta y guarda tu colección en `Mi unidad/ChordBinder`; Drive la sincroniza sola y la abrís
desde el celular con la app de Google Drive. (En **Ajustes** podés elegir otra carpeta.)

**B. Botón «Guardar en Google Drive» (desde el navegador).** Sube el PDF a una carpeta *ChordBinder* de tu
Drive y la pestaña *Google Drive* de «Mi colección» lista lo que subiste. Usa el permiso `drive.file`: la app
solo ve los archivos que ella misma creó, nunca el resto de tu Drive. Necesita un *Client ID* de Google,
gratis, que se crea una sola vez:

1. Entrá a [console.cloud.google.com](https://console.cloud.google.com/) y creá un proyecto (por ejemplo «ChordBinder»).
2. **APIs y servicios → Biblioteca →** buscá **Google Drive API** y activala.
3. **Google Auth Platform → Branding / Público (Audience):** tipo *Externo*, nombre de la app y tu correo; en
   *Usuarios de prueba* agregá las cuentas de Google que la van a usar.
4. **Google Auth Platform → Clientes → Crear cliente →** tipo *Aplicación web*. En **Orígenes de JavaScript
   autorizados** agregá `http://localhost:8765` y `http://127.0.0.1:8765`.
5. Copiá el **ID de cliente** (`…apps.googleusercontent.com`) y pegalo en **Ajustes** de la app (o en la
   variable de entorno `CHORDBINDER_GOOGLE_CLIENT_ID`).

El ID de cliente no es secreto (no hay contraseña de cliente en este flujo). Mientras la app está en modo
*prueba* solo pueden usarla las cuentas agregadas en el paso 3; para abrirla a cualquiera hay que publicarla
en esa misma pantalla. Los ajustes se guardan en `~/.chordbinder/config.json`.

### Uso por línea de comandos

```bash
# 1) ¿Qué versiones hay?
chordbinder search "Zamba de mi esperanza"
# 1. Zamba de mi esperanza — Artista A (Álbum, 1964, original) [musicbrainz]
# 2. Zamba de mi esperanza — Artista B (…, en vivo) [musicbrainz]

# 2) Generar el PDF (interactivo: pregunta versión, nivel y notación)
chordbinder make "Zamba de mi esperanza"

# No interactivo (ideal para agentes y scripts)
chordbinder make "Zamba de mi esperanza" --choice 1 --level principiante --notation Do --yes

# Con tus propias fuentes (archivo de texto o ChordPro, o una página web)
chordbinder make "La ruta del sur" --artist "Ejemplo" --file examples/la-ruta-del-sur.txt --offline
chordbinder make "Mi tema" --artist "Alguien" --url "https://…/acordes-de-mi-tema"

# Re-imprimir en otro nivel, otra notación o transportado, sin volver a buscar
chordbinder make "…" --choice 1 --save-json songbook/tema.json
chordbinder render songbook/tema.json --level avanzado --notation H --transpose -2

chordbinder parse mi-hoja.txt -o tema.json   # convertir texto/ChordPro a JSON
chordbinder sources                          # fuentes disponibles y sus términos
```

Opciones comunes: `--lang` (es, en, pt, fr, it, de), `--json` (salida para
agentes), `-o` (ruta del PDF; por defecto `songbook/Artista - Tema (Nivel).pdf`).
Códigos de salida: `0` listo · `2` error · `3` hay que elegir versión · `4`
ninguna fuente devolvió acordes.

### Uso como módulo

```python
from chordbinder.pipeline import Request, make_song
from chordbinder.pdf import render_pdf

song, report = make_song(Request("La ruta del sur", "Ejemplo", level="beginner", notation="Do",
                                 files=["examples/la-ruta-del-sur.txt"], web=False))
render_pdf(song, "la-ruta-del-sur.pdf")
print(report["crosscheck"]["notes"])
```

### Uso como skill de Claude Code

El skill está en `.claude/skills/chordbinder/` (`SKILL.md` + un script que
instala/verifica el paquete). Abrí Claude Code en este repositorio y pedí, por
ejemplo, *"quiero aprender Zamba de mi esperanza, nivel principiante"*. Claude:

1. verifica/instala el paquete (`scripts/ensure_chordbinder.py`);
2. busca el tema y, si hay homónimos o versiones, te muestra la lista numerada;
3. te pregunta nivel y notación (ofrece **Do** y **C**; **H** si la pedís);
4. ejecuta `chordbinder make … --json`, revisa que sean 2 páginas y te resume
   fuentes, tonalidad, cejilla y ajustes.

Para usarlo en otros proyectos, copiá `.claude/skills/chordbinder/` a
`~/.claude/skills/` (el script instala el paquete desde GitHub).

**Herramientas y plugins de Claude Code** que usa el skill:

| Herramienta | ¿Necesaria? | Para qué |
|---|---|---|
| Bash | sí | ejecutar `chordbinder` y el script de instalación |
| AskUserQuestion | recomendada | elegir homónimo, nivel y notación |
| WebSearch / WebFetch (incluidas en Claude Code) | recomendadas | encontrar páginas de acordes cuando las fuentes integradas fallan |
| Claude in Chrome o navegador integrado | opcional | leer páginas que bloquean scripts y guardar el texto para `--file` |
| GitHub (`gh` o la app de Claude en `mesakay`) | solo mantenimiento | issues y pull requests del repositorio |

No hace falta ningún servidor MCP ni API paga. `.claude/settings.json`
pre-autoriza los comandos `chordbinder` y la búsqueda web.

### Fuentes y derechos de autor

| Fuente | Qué aporta | Acceso |
|---|---|---|
| MusicBrainz | versiones, artista, álbum, año | API abierta (CC0), 1 consulta/s |
| ListenBrainz | popularidad (para ordenar resultados) | API abierta |
| LRCLIB, lyrics.ovh | letra (texto) | APIs públicas gratuitas |
| AcordesWeb | acordes sobre la letra (~390.000 temas) | página pública |
| cifras.com.br | acordes, tonalidad original | página pública |
| LaCuerda | acordes sobre la letra (fuerte en español) | página pública |
| chords-and-tabs, guitaretab, guitartabs.cc | acordes (fuertes en inglés) | páginas públicas |
| Cifra Club | acordes sobre la letra, tablaturas | página pública (a veces bloquea) |
| `--url` / `--file` | lo que elijas | tu página o tu archivo |

ChordBinder lee las fuentes **en el momento** y solo para tu estudio personal:
no trae letras ni tablaturas incluidas, respeta `robots.txt`, se identifica y
espera entre pedidos. No compartas ni publiques los PDF de temas con derechos
de autor. Los ejemplos del repositorio son de dominio público (*Amazing
Grace*, 1779) o canciones originales escritas para el proyecto.

Para agregar una fuente: creá una clase en `src/chordbinder/sources/` que
herede de `Source` (implementá `sheet()` o `candidates()`) y registrala en
`REGISTRY`. Ver `docs/ARCHITECTURE.md`.

### Pruebas

```bash
pip install -e ".[dev]"
pytest          # sin red: las fuentes se simulan con httpx.MockTransport
ruff check .
```

---

## English

ChordBinder is both a **Python package** (CLI and module) and a **Claude Code
skill**. Ask for a song and get an A4 PDF of **exactly two pages**: page 1 has
the header (title, artist, key, tempo/time, capo, notation, level) and the full
lyrics with every chord **above the syllable where it changes**; page 2 has a
diagram for every chord, a strumming hint, the **riff tablature** and short
cross-check notes.

**How it works.** It looks the title up in MusicBrainz and, when several songs
or versions share it, **stops and shows a numbered list**. It then reads several
free sources like an agent (AcordesWeb, cifras.com.br, LaCuerda, chords-and-tabs,
guitaretab, guitartabs.cc, Cifra Club; LRCLIB and lyrics.ovh for lyrics; any `--url`
or `--file`): when a site lacks the song it reads the artist's song list and tries
other spellings, reporting each step, and degrades gracefully when one fails or blocks. It **cross-checks** them: detects
each source's sounding key (capo included), transposes all to the key most
sources agree on, compares progressions with `rapidfuzz`, picks the most
consistent version and notes discrepancies, incomplete lyrics and key changes.
It adapts the song to **Beginner / Intermediate / Advanced**, converts chord
names to **C**, **Do** or **H** (German), and lays the PDF out with the largest
font that fits, two columns or folded repeats when needed — never one page,
never three.

**Install:** `pip install git+https://github.com/mesakay/chordbinder` (or
`pip install -e ".[dev]"` from a checkout), then `chordbinder doctor`.

**Chrome app:** download the repo and double-click `iniciar.bat` (Windows) or `iniciar.command`
(macOS/Linux), or run `chordbinder web`. It opens `http://localhost:8765` with an animated loading screen and a
language picker (es, en, pt, fr, it, de; change it any time from the globe button), then a search by song, artist,
decade, genre and country; a song panel to pick level and notation and build the two A4 pages (live preview,
instant re-level / notation / transpose); print, download, save to your collection and save to Google Drive.
The collection lives in a folder (Google Drive for desktop's *My Drive/ChordBinder* when installed, so it syncs
to every device) and, with an OAuth *Web application* client id (JavaScript origins `http://localhost:8765`
and `http://127.0.0.1:8765`, scope `drive.file`), in a *ChordBinder* folder of the user's Drive. Setup steps
are in the Spanish section «Google Drive». The server only listens on 127.0.0.1.

**CLI:**

```bash
chordbinder search "Amazing Grace" --lang en
chordbinder make "Amazing Grace" --choice 1 --level beginner --notation C --lang en --yes
chordbinder make "Amazing Grace" --artist "John Newton" --file examples/amazing-grace.cho --offline --lang en
chordbinder render song.json --level advanced --notation H --transpose 2
```

Exit codes: `0` ok · `2` error · `3` the user must pick a version · `4` no
source returned chords.

**Claude Code skill:** `.claude/skills/chordbinder/SKILL.md`. Open Claude Code
in this repo and say *"I want to learn Amazing Grace, beginner"*. Claude
installs/checks the package, shows the homonym list when needed, asks for level
and notation (Do and C offered, H on request), runs `chordbinder make --json`,
checks the PDF has two pages and summarises sources and adjustments. Tools: Bash
(required), AskUserQuestion, WebSearch/WebFetch (recommended), a browser tool
(optional), GitHub only for maintainers. No MCP server or paid API is needed.

**Copyright:** lyrics, chords and tabs are fetched at run time for the user's
personal study; nothing copyrighted ships with the package. Sources are read
politely (robots.txt, identifying User-Agent, rate limits). Examples are public
domain or original.

**Tests:** `pytest` (offline, sources mocked) and `ruff check .`.
