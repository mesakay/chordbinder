# Cancionero 🎸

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
(`.claude/skills/cancionero/SKILL.md`). El generador de PDF es una herramienta
chica en Python (`cancionero`) que también se puede usar sola.

Solo te pregunta algo cuando un título corresponde a canciones distintas de
distintos artistas. Todo lo demás (qué versión, capo, adaptaciones) lo decide
y te lo cuenta al final.

## Instalación (3 pasos)

1. Instalá [Python 3.9+](https://www.python.org/downloads/) y
   [Claude Code](https://docs.claude.com/en/docs/claude-code/overview).
2. Bajá este repositorio e instalá la herramienta:
   ```
   git clone https://github.com/<vos>/cancionero.git
   cd cancionero
   pip install -e .
   ```
3. Abrí Claude Code en esa carpeta (`claude`) y escribí el nombre de un tema.

Tus temas, PDFs y preferencias quedan en `mi-cancionero/`, que nunca se sube
(está en `.gitignore`). Para guardar los PDFs en otra carpeta, creá
`mi-cancionero/config.json`:

```json
{ "lang": "es", "notation": "american", "output_dir": "C:/Users/yo/Documents/cancionero" }
```

Con `"notation": "latin"` los acordes salen como Do, Re, Mi.

## Sobre las letras

Las letras tienen derechos de autor, así que ni el agente ni este repositorio
las copian. Cada renglón muestra sus acordes y las primeras palabras como guía,
más un link a una página de letras con licencia. Si tenés la letra, guardala en
`mi-cancionero/letras/Artista - Tema.txt` y el agente pone los acordes arriba
de cada sílaba en tu copia privada. Los temas de dominio público (ver
`examples/`) pueden llevar la letra completa.

## Comandos

```
cancionero new "Artista" "Tema" --lang es     # archivo vacío para completar
cancionero check tema.json                    # valida y controla que la página 1 entre
cancionero build tema.json --png vistas/      # PDF (+ imágenes para revisar)
cancionero transpose tema.json --to-key Am -o tema-Am.json
cancionero capo tema.json                     # capo más cómodo
cancionero index mi-cancionero/temas          # indice.md
cancionero songbook mi-cancionero/temas -o Cancionero.pdf --lang es   # todo en un PDF con índice
```

El formato de cada tema está en `src/cancionero/schema/song.schema.json`.

## Idiomas

Los textos del PDF están en `src/cancionero/locales/<código>.json`. Para sumar
un idioma, copiá `en.json`, traducí los valores y mandá un pull request.

## Licencia

MIT (ver `LICENSE`). Las tipografías DejaVu tienen su propia licencia libre.
Los PDFs que generes son para tu estudio personal.
