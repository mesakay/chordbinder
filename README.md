# Cancionero 🎸

**Your own guitar songbook, in your language.** Tell an AI agent the name of a
song; it looks up the chords and tabs, checks them against at least two
reliable sources, and prints a clean two-page A4 sheet you can keep in a binder:

- **Page 1** – the whole song on one sheet (no page turns): key, capo, tuning,
  tempo, strumming, and every section with its chords.
- **Page 2** – diagrams for every chord, tabs for the intro, riffs and solo,
  and the list of sources.

Black and white, ink-friendly, in Spanish, English, Portuguese, French,
Italian, German… and chords as **C, Do or H** depending on how you learned.

[Leer en español](README.es.md)

## How it works

The agent is a [Claude Code](https://claude.com/claude-code) skill
(`.claude/skills/cancionero/SKILL.md`). The PDF generator is a small Python
tool (`cancionero`) that also works on its own.

```
you:    Wonderwall
agent:  (searches, cross-checks 2+ sources, writes the song file, renders and
         checks the PDF)
        Done: key F#m, capo 2 (Em shapes)… saved to mi-cancionero/pdf/Oasis - Wonderwall.pdf
```

It only asks a question when a title belongs to different songs by different
artists. Everything else (which version, capo, adaptations) it decides and
tells you.

## Install (3 steps)

1. Install [Python 3.9+](https://www.python.org/downloads/) and
   [Claude Code](https://docs.claude.com/en/docs/claude-code/overview).
2. Get this repository and install the tool:
   ```
   git clone https://github.com/<you>/cancionero.git
   cd cancionero
   pip install -e .
   ```
3. Open Claude Code in that folder (`claude`) and type the name of a song,
   in any language.

Your songs, PDFs and settings live in `mi-cancionero/`, which is never
uploaded (it is in `.gitignore`). To save the PDFs somewhere else, create
`mi-cancionero/config.json`:

```json
{ "lang": "en", "notation": "american", "output_dir": "C:/Users/me/Documents/songbook" }
```

## About lyrics

Song lyrics are copyrighted, so neither the agent nor this repository copies
them. Each line shows its chords and the first words as a cue, plus a link to a
licensed lyrics page. If you have the lyrics yourself, put them in
`mi-cancionero/letras/Artist - Title.txt` and the agent will place the chords
over the right syllables in your private copy. Public-domain songs (see
`examples/`) can include full lyrics.

## The command-line tool

```
cancionero new "Artist" "Title" --lang es     # empty song file to fill
cancionero check song.json                    # validate + make sure page 1 fits
cancionero build song.json --png previews/    # PDF (+ PNG previews)
cancionero build song.json --lang de          # same song, German labels and H notation
cancionero transpose song.json --to-key Am -o song-Am.json
cancionero capo song.json                     # most comfortable capo position
cancionero index mi-cancionero/temas          # index.md (title, artist, key, difficulty, date)
cancionero songbook mi-cancionero/temas -o Songbook.pdf   # everything in one PDF, with contents
cancionero preview file.pdf
```

Song files follow a JSON schema: `src/cancionero/schema/song.schema.json`.
Chords are stored in American notation and converted when printing. Lines can
be written as `{"chords": "G  C", "cue": "First words…"}` or, for lyrics you
own or public-domain songs, in ChordPro style: `{"chordpro": "A[G]mazing grace"}`.
Common open and barre chords are drawn automatically; add `chord_shapes` only
for unusual voicings.

## Languages

PDF labels live in `src/cancionero/locales/<code>.json`. To add a language,
copy `en.json`, translate the values and open a pull request (the tests check
that every key is there). Languages without a file fall back to English
labels; the agent can create the file on the fly.

Fonts: DejaVu is bundled (Latin, Greek, Cyrillic). For Chinese, Japanese or
Korean the tool uses a TrueType font installed on your system (MS Gothic,
Microsoft YaHei, Malgun Gothic, WenQuanYi…), or the one you set in the
`CANCIONERO_FONT` environment variable. Right-to-left scripts (Arabic, Hebrew)
and scripts that need glyph shaping (Devanagari, Thai) are not supported yet –
contributions welcome.

## Development

```
pip install -e ".[dev]"
pytest
```

Tests cover chord parsing, transposition, notation, the shape library, the
schema, every locale, and the PDFs themselves (two pages, nothing outside the
margins, chords over the right syllable, long songs still fit on page 1). They
run on Windows, macOS and Linux on every push.

Rules for contributions: no copyrighted lyrics, tabs or PDFs in the
repository. Only public-domain songs go in `examples/`, marked
`"license": "public-domain"`.

## License

MIT (see `LICENSE`). The DejaVu fonts keep their own free license.
The PDFs you make are for your personal study.
