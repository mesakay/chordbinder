# ChordBinder 🎸

**Tu propio cancionero de guitarra, en tu idioma.** Le decís a un agente de IA
el nombre de un tema; busca los acordes y la tablatura, los contrasta con al
menos dos fuentes confiables y arma una hoja A4 de dos páginas para imprimir y
guardar en una carpeta:

- **Página 1**: el tema completo en una sola hoja (sin dar vuelta la página):
  tonalidad, capo, afinación, tempo, rasgueo y todas las partes con sus acordes.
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

Por último, si querés cantar, te pide que pegues la letra (copiada de cualquier página de letras) y te pone cada acorde sobre la sílaba donde cambia. Esa letra queda solo en tu copia (`my-songbook/lyrics/`).

Después de esas preguntas no te pregunta nada más: lo demás (capo,
adaptaciones) lo decide y te lo cuenta al final.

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
{ "lang": "es", "notation": "american", "output_dir": "C:/Users/yo/Documents/cancionero" }
```

Con `"notation": "latin"` los acordes salen como Do, Re, Mi.

## Sobre las letras

Las letras tienen derechos de autor, así que ni el agente ni este repositorio
las copian. Cada renglón muestra sus acordes con guías de estructura (repeticiones, compases, "tab en pág. 2"),
más un link a una página de letras con licencia. Si tenés la letra, guardala en
`my-songbook/lyrics/Artista - Tema.txt` y el agente pone los acordes arriba
de cada sílaba en tu copia privada. Los temas de dominio público (ver
`examples/`) pueden llevar la letra completa.

## Comandos

```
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
un idioma, copiá `en.json`, traducí los valores y mandá un pull request.

## Autor y licencia

Creado por **Maximiliano del Cerro**. Licencia MIT (ver `LICENSE`). Las tipografías DejaVu tienen su propia licencia libre.
Los PDFs que generes son para tu estudio personal.
