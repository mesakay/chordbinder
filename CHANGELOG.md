# Changelog

## 2.0.0 — 2026-12-15

- Nueva línea principal del repositorio: la app web en Chrome (antes publicada como 0.3.5) reemplaza a la
  versión 1.2.3 basada solo en el skill de Claude Code. Se renumera a 2.0.0 para que la versión no baje.
- Mismo contenido que 0.3.5 (abajo).

## 0.3.5 — 2026-12-15

- La hoja trae solo letra y acordes: ya no se imprimen rótulos «Estrofa 1 … Estrofa 48» ni «Estribillo»,
  así entra más canción en la página. Una parte repetida que no entra se indica con sus primeras palabras.
- Si la fuente separa cada renglón con una línea en blanco, las estrofas se rearman con los cortes de la letra
  (LRCLIB) o de a cuatro renglones.
- Un renglón que se repite sin acordes (el estribillo escrito con acordes una sola vez) lleva los acordes de la
  primera vez.
- «Creep»: Radiohead primero, aunque esté más allá de los primeros 100 discos con ese nombre.
- Los créditos genéricos de MusicBrainz («[unknown]», «Various Artists») ya no aparecen como artista.

## 0.3.4 — 2026-12-12

- Pantalla de entrada: el logo (la púa) entra girando, las cuerdas vibran y se llena una barra de carga.
- Después, elección de idioma (es, en, pt, fr, it, de) con opción de recordarlo. Toda la interfaz está
  traducida y el idioma también se usa para las hojas y la notación por defecto (Do, C o H).
- Botón de idioma en la barra de arriba para cambiarlo en cualquier momento.
- Filtros más universales: décadas desde 1920, 30 géneros de todo el mundo (los más comunes a la vista,
  el resto con «+18»), «Otro género» libre, países rápidos según el idioma y «Otro país» con todos.
- Si el programa está cerrado, la app lo dice («ChordBinder está cerrado: abrí iniciar.bat») en vez de culpar a internet.
- La búsqueda aguanta que MusicBrainz tarde: si una consulta se cae se sigue con las demás, reintenta sola una vez y, si igual falla, lo dice claro. Las búsquedas viejas ya no pisan a la última (al tocar filtros rápido).
- Búsquedas más rápidas: las respuestas de MusicBrainz y ListenBrainz se guardan dos semanas en disco
  (`~/.chordbinder/cache`, solo datos de temas, nunca letras ni acordes), así una búsqueda repetida sale al
  instante aunque se haya cerrado el programa. Mientras espera, la app avisa que la primera vez puede tardar.
- Mejor orden: con década se buscan primero artistas activos en esa época; los géneros regionales
  (folklore, tango, bossa nova, fado…) sin país se buscan donde viven; cada artista entra por turno
  (los dúos cuentan para quien los encontró); sin datos de popularidad no se adivina "el original".
- Buscar un título trae también a quien lo publicó como single o disco («Creep»: Radiohead primero), y con década se
  sigue preguntando artista por artista hasta juntar 10 con temas de esa época.
- `tools/stress_search.py`: prueba de estrés con ~40 combinaciones de filtros contra MusicBrainz.
- Nada se sale de la pantalla: los filtros bajan de renglón en vez de desplazarse de costado, y la barra
  de arriba, el buscador y la ficha del tema se acomodan al ancho (probado de 320 a 1280 px).

## 0.3.3 — 2026-12-12

- Si queda abierta una ChordBinder vieja, la nueva ya no comparte el puerto con ella (en Windows el navegador
  seguía hablando con la vieja): avisa y se abre en otro puerto; si es la misma versión, solo abre el navegador.
- La versión se ve al lado del nombre, arriba a la izquierda.
- "Carlos Gardel feat. Terig Tucci": se busca primero con el artista principal.

## 0.3.2 — 2026-12-12

- Las partes que se repiten sin acordes en la página (el estribillo escrito una sola vez con acordes) llevan
  los acordes de su primera aparición, con una nota en la hoja.
- Acordes unidos con guiones ("Bm-G-D-A") se leen como acordes.
- Buscar un título pone primero la versión original (Soda Stereo antes que el cover de Coldplay).
- Buscador por género: un tema por artista a la vez y las variantes de nombre del mismo artista
  ("Piazzolla y su Quinteto", "Piazzolla & Pugliese") cuentan como uno, así la lista tiene variedad.

## 0.3.1 — 2026-12-12

- Líneas de acordes con una nota al final ("Bm G D A (2x)", "intro", "2 veces") ya no se pierden: con eso
  De música ligera y Demoliendo hoteles salen completos.
- "la la la" en la letra ya no se lee como acordes (Do/Re/Mi solo con mayúscula).
- Tonalidad: si la página dice "A" pero los acordes giran en Am, gana Am; nunca más "Fsus4" como tonalidad.
- Folklore sin rock colado (sinónimos más precisos y artistas ordenados por cuánto son de ese género);
  en tango ya no entra electrotango.
- Buscar un título muestra primero al artista original y famoso (Oasis antes que los covers).
- Las notas de la hoja nombran las partes en el idioma elegido (no "Refrão").

## 0.3.0 — 2026-12-12

- **Agente de búsqueda**: si un tema no aparece en la primera fuente, sigue con las demás, lee la lista de
  temas de cada artista y prueba otras formas de escribir título y artista ("(Remastered)", "Don't"/"Dont",
  "Los …"). La app muestra cada paso en vivo ("no está acá, sigo buscando en…"); el CLI lo muestra en stderr.
  Para en cuanto dos fuentes coinciden.
- **Fuentes nuevas**: AcordesWeb (principal, ~390.000 temas), cifras.com.br (con la tonalidad original),
  chords-and-tabs.net, guitaretab.com, guitartabs.cc y lyrics.ovh (letra). LaCuerda encuentra artistas
  con otro nombre en el sitio (índice por letra) y la versión correcta del tema.
- **Buscador por género, país y década**: busca primero los artistas (con sinónimos: folklore → zamba,
  chacarera, chamamé…), los ordena por popularidad (ListenBrainz) y trae sus temas de esa década. Si no hay
  nada, afloja un filtro y lo avisa: nunca más "0 temas" cuando hay resultados cercanos.
- Acordes con paréntesis (A7(4), Em7(b5), C(9)) y respeto del `Crawl-delay` de cada sitio.
- Plan B en la app: botón para buscar la página en Google y pegar la dirección.

## 0.2.0 — 2026-12-11

- App en Chrome (`chordbinder web`, `iniciar.bat`, `iniciar.command`): buscador por tema, artista, década,
  género y país; ficha con nivel, notación y transporte en vivo; vista previa; imprimir y descargar las 2 hojas A4.
- Colección personal en una carpeta (por defecto la de Google Drive para escritorio) y en Google Drive desde el
  navegador (permiso `drive.file`).
- Servidor local solo en 127.0.0.1, con control de Host y JSON obligatorio en los POST.

## 0.1.1 — 2026-12-11

- Las APIs públicas (MusicBrainz, LRCLIB) ya no se saltean por el robots.txt del sitio (pensado para crawlers):
  `search` sin artista vuelve a listar versiones.
- `search` explica por qué no encontró grabaciones (qué fuente falló y cómo).
- Tests: archivos leídos como UTF-8 (fallaban en Windows con "Refrão").

## 0.1.0 — 2026-12-11

- Primera versión: paquete Python + skill de Claude Code.
- Búsqueda de versiones en MusicBrainz con lista numerada para homónimos y versiones (en vivo, acústica).
- Fuentes gratuitas: Cifra Club, LaCuerda, LRCLIB, cualquier URL (`--url`) o archivo (`--file`); degradación
  elegante y respeto de robots.txt.
- Cruce de fuentes: tonalidad de consenso (con cejilla), transporte, similitud con rapidfuzz, notas de
  discrepancias y de letras incompletas; las tablaturas en otra tonalidad no se mezclan.
- Niveles Principiante / Intermedio / Avanzado; notación Do, C y H; transposición.
- PDF A4 de exactamente 2 páginas: letra con acordes sobre la sílaba; diagramas, rasgueo y tablaturas.
- Rótulos en es, en, pt, fr, it, de.
