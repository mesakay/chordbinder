# ChordBinder 🎸

**Tu propio cancionero de guitarra, en tu idioma.** Le decís a un agente de IA
el nombre de un tema; busca los acordes y la tablatura, los contrasta con al
menos dos fuentes confiables y arma una hoja A4 de dos páginas para imprimir y
guardar en una carpeta:

- **Página 1**: letra completa disponible, con los acordes alineados sobre cada
  sílaba; tonalidad, capo, afinación, tempo, rasgueo y secciones.
- **Página 2**: diagramas de todos los acordes, tablatura de la intro, riffs y
  solo, y la lista de fuentes.

En blanco y negro, gastando poca tinta, en español, inglés, portugués,
francés, italiano, alemán… y con acordes en **C, Do o H**, como hayas aprendido.

[Read in English](README.md)

## Cómo funciona

El agente es una skill de [Claude Code](https://claude.com/claude-code)
(`.claude/skills/chordbinder/SKILL.md`). El generador de PDF es una herramienta
chica en Python (`chordbinder`) que también se puede usar sola.

El agente te pregunta tres cosas: qué tema querés tocar, de qué artista si lo
grabaron varios, y tu nivel (principiante, intermedio o avanzado). También
podés decirlo todo junto: `Wonderwall Oasis principiante`. En principiante van acordes abiertos,
versiones fáciles, capo si ayuda y solo el riff principal; en avanzado, las
posiciones originales y la tablatura completa, con el solo.

**Página 1 imprime la letra con los acordes alineados cuando hay texto que se puede reproducir** (dominio público, texto aportado por el usuario o una fuente que autorice expresamente su impresión). ChordBinder no reemplaza la letra por un QR: si no hay texto imprimible, la hoja queda con los acordes y se informa la limitación.

**Página 2 contiene los diagramas de acordes y las tablaturas** de la introducción, riffs y solos que se puedan verificar. Si una parte no tiene una transcripción fiable, se marca como no verificada en vez de inventarla.

La búsqueda cubre distintos idiomas y géneros según lo que exista en las fuentes: ningún catálogo garantiza literalmente todas las canciones del mundo. Los archivos y letras importados quedan en `my-songbook/`, fuera del repositorio público.

## Instalación (3 pasos)

1. Instalá [Python 3.10+](https://www.python.org/downloads/) y
   [Claude Code](https://docs.claude.com/en/docs/claude-code/overview).
2. Bajá este repositorio e instalá la herramienta:
   ```
   git clone https://github.com/mesakay/chordbinder.git
   cd chordbinder
   python -m pip install -e .
   ```
   En Windows, si no encuentra `python`, usá `py` en su lugar.
   (Para correr también las pruebas: `python -m pip install -e ".[dev]"` y después `python -m pytest`.)
3. Abrí Claude Code en esa carpeta (`claude`). La primera vez iniciá sesión
   (`/login`) y aceptá la pregunta de si confiás en la carpeta: eso le permite al
   agente buscar en la web y usar la herramienta sin pedirte permiso cada vez.
   Después escribí el nombre de un tema.

   En Windows, si no encuentra `claude`, suele estar en
   `%USERPROFILE%\.local\bin\claude.exe`: agregá esa carpeta al PATH.

Tus temas, PDFs y preferencias quedan en `my-songbook/`, que nunca se sube
(está en `.gitignore`). Para guardar los PDFs en otra carpeta, creá
`my-songbook/config.json`:

```json
{ "lang": "es", "notation": "latin", "output_dir": "C:/Users/yo/Documents/cancionero" }
```

Con `"notation": "latin"` los acordes salen como Do, Re, Mi. También podés elegir `american` (C, D, E) o `german` (H). En los comandos se aceptan los nombres `C`, `Do` y `H` como atajos.

## Sobre las letras

**Motor multi-proveedor.** ChordBinder no depende de una sola base: `chordbinder lookup "Tema" "Artista"` consulta varios proveedores (MusicBrainz para las versiones, GetSongBPM para tonalidad y tempo, LRCLIB para la duración, Musixmatch para letras licenciadas (texto completo solo con contrato que permita imprimir y conservar), y las fuentes de acordes que el agente guardó en `my-songbook/sources/`), pasa al siguiente si uno falla y contrasta las respuestas: un dato queda *verificado* solo si coinciden dos proveedores. Guarda caché en disco y respeta el límite de consultas y los términos de cada sitio (`chordbinder providers` los muestra). Diseño: [docs/proveedores.md](docs/proveedores.md). Claves: `CHORDBINDER_GETSONGBPM_KEY`, `CHORDBINDER_MUSIXMATCH_KEY` (variable de entorno o `my-songbook/config.json` → `provider_keys`). Para importar letras completas de Musixmatch, además se requiere confirmar que el contrato habilita impresión y conservación local mediante `musixmatch_print_license_confirmed: true` en `my-songbook/config.json` o `CHORDBINDER_MUSIXMATCH_PRINT_LICENSE=1`. La clave API por sí sola no habilita ese uso.

## Comandos

```
chordbinder providers                         # qué proveedores están listos y sus términos
chordbinder lookup "Tema" ["Artista"]         # versiones, tonalidad/tempo contrastados, link a la letra
chordbinder contrast a.json b.json            # comparar acordes de dos fuentes
chordbinder prepare "Tema" "Artista" --lang es --notation Do  # JSON privado desde el motor (alias: fetch-lyrics)
chordbinder new "Artista" "Tema" --lang es     # archivo vacío para completar
chordbinder check tema.json                    # valida y controla que la página 1 entre
chordbinder build tema.json --png vistas/      # PDF (+ imágenes para revisar)
chordbinder transpose tema.json --to-key Am -o tema-Am.json
chordbinder capo tema.json                     # capo más cómodo
chordbinder index my-songbook/songs          # index.md
chordbinder songbook my-songbook/songs -o Cancionero.pdf --lang es   # todo en un PDF con índice
```

El formato de cada tema está en `src/chordbinder/schema/song.schema.json`.

## Idiomas

Los textos del PDF están en `src/chordbinder/locales/<código>.json`. Para sumar
un idioma, copiá `en.json`, traducí los valores y mandá un pull request. La letra
se conserva en su idioma original; el renderizado depende de que exista una
fuente con sus caracteres. Los alfabetos latinos, griego y cirílico están
cubiertos por las fuentes incluidas; CJK depende de una fuente del sistema.
Los sistemas de escritura RTL (árabe/hebreo) y los que requieren composición
de glifos avanzada (por ejemplo devanagari o tailandés) todavía necesitan una
integración de shaping y pruebas con hablantes nativos. Por eso, la cobertura
multilingüe es amplia pero todavía no equivale a todos los idiomas.

## Autor y licencia

Creado por **Maximiliano del Cerro**. Licencia MIT (ver `LICENSE`). Las tipografías DejaVu tienen su propia licencia libre.
Los PDFs que generes son para tu estudio personal.
