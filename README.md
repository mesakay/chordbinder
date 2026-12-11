# ChordBinder 🎸

**Your own guitar songbook, in your language.** Tell an AI agent the name of a
song; it looks up the chords and tabs, checks them against at least two
reliable sources, and prints a clean two-page A4 sheet you can keep in a binder:

- **Page 1** – available song lyrics with chords aligned over the matching
  syllables, plus key, capo, tuning, tempo, strumming and song sections.
- **Page 2** – diagrams for every chord, tabs for the intro, riffs and solo,
  and the list of sources.

Black and white, ink-friendly, in Spanish, English, Portuguese, French,
Italian, German… and chords as **C, Do or H** depending on how you learned.

[Leer en español](README.es.md)

## How it works

The agent is a [Claude Code](https://claude.com/claude-code) skill
(`.claude/skills/chordbinder/SKILL.md`). The PDF generator is a small Python
tool (`chordbinder`) that also works on its own.

```
you:    Wonderwall
agent:  (searches, cross-checks 2+ sources, writes the song file, renders and
         checks the PDF)
        Done: key F#m, capo 2 (Em shapes)… saved to my-songbook/pdf/Oasis - Wonderwall.pdf
```

The agent asks three things: what song you want to play, which artist when
several recorded it, and your level (beginner, intermediate or advanced).
You can also say it all at once: `Wonderwall Oasis beginner`. Beginners get open chords, easy shapes, a capo when
it helps and only the main riff; advanced players get the original voicings
and the full tabs, solo included.

**Page 1 prints lyrics with chords aligned over the words when printable text is available** (public domain, user-provided text, or a source that expressly permits printing). ChordBinder never substitutes a QR code for the requested lyrics: when no printable text is available, the page remains a clean chord sheet and the limitation is reported.

**Page 2 contains chord diagrams and verifiable tablature** for the intro, riffs and solos. Unverified parts are labelled rather than guessed. The search works across genres and languages where sources exist, but no catalog can guarantee every recording in the world.

## Install (3 steps)

1. Install [Python 3.10+](https://www.python.org/downloads/) and
   [Claude Code](https://docs.claude.com/en/docs/claude-code/overview).
2. Get this repository and install the tool:
   ```
   git clone https://github.com/mesakay/chordbinder.git
   cd chordbinder
   python -m pip install -e .
   ```
   On Windows, if `python` is not found, use `py` instead of `python`.
   (To also run the tests: `python -m pip install -e ".[dev]"` and then `python -m pytest`.)
3. Open Claude Code in that folder (`claude`). The first time, sign in
   (`/login`) and accept the question about trusting the folder: that is what
   lets the agent search the web and run the tool without asking each time.
   Then type the name of a song, in any language.

   On Windows, if `claude` is not found, it is usually in
   `%USERPROFILE%\.local\bin\claude.exe`; add that folder to your PATH.

Your songs, PDFs and settings live in `my-songbook/`, which is never
uploaded (it is in `.gitignore`). To save the PDFs somewhere else, create
`my-songbook/config.json`:

```json
{ "lang": "en", "notation": "american", "output_dir": "C:/Users/me/Documents/songbook" }
```

## About lyrics

**Multi-provider engine.** ChordBinder doesn't depend on a single database: `chordbinder lookup "Title" "Artist"` asks several providers (MusicBrainz for recordings, GetSongBPM for key and tempo, LRCLIB for duration, Musixmatch for licensed lyrics (full text only when the account contract permits printing and local retention), plus the chord sources the agent saved in `my-songbook/sources/`), falls back when one fails, and cross-checks the answers: a value is *verified* only when two providers agree. Answers are cached on disk and each site's rate limit and terms of use are respected (`chordbinder providers` lists them). Design: [docs/proveedores.md](docs/proveedores.md). Keys: `CHORDBINDER_GETSONGBPM_KEY`, `CHORDBINDER_MUSIXMATCH_KEY` (environment or `my-songbook/config.json` → `provider_keys`). Full Musixmatch lyric import additionally requires explicit confirmation that the account contract permits printing and local retention: `musixmatch_print_license_confirmed: true` in `my-songbook/config.json` or `CHORDBINDER_MUSIXMATCH_PRINT_LICENSE=1`. An API key alone does not grant those rights.

## The command-line tool

```
chordbinder providers                         # which providers are ready, and their terms
chordbinder lookup "Title" ["Artist"]         # recordings, key/tempo cross-checked, lyric availability
chordbinder contrast a.json b.json            # compare two chord sources
chordbinder prepare "Title" "Artist" --lang es --notation Do  # private song JSON from the engine (alias: fetch-lyrics)
chordbinder new "Artist" "Title" --lang es     # empty song file to fill
chordbinder check song.json                    # validate + make sure page 1 fits
chordbinder build song.json --png previews/    # PDF (+ PNG previews)
chordbinder build song.json --lang de          # same song, German labels and H notation
chordbinder transpose song.json --to-key Am -o song-Am.json
chordbinder capo song.json                     # most comfortable capo position
chordbinder index my-songbook/songs          # index.md (title, artist, key, difficulty, date)
chordbinder songbook my-songbook/songs -o Songbook.pdf   # everything in one PDF, with contents
chordbinder preview file.pdf
```

Song files follow a JSON schema: `src/chordbinder/schema/song.schema.json`.
Chords are stored in American notation and converted when printing. Choose
`--notation C` / `american` for C-D-E, `--notation Do` / `latin` for Do-Re-Mi,
or `--notation H` / `german` for German notation. Lines can be written as
`{"chords": "G  C", "cue": "(x2)"}` or in ChordPro style:
`{"chordpro": "A[G]mazing grace"}`.
Common open and barre chords are drawn automatically; add `chord_shapes` only
for unusual voicings.

## Languages

PDF labels live in `src/chordbinder/locales/<code>.json`. To add a language,
copy `en.json`, translate the values and open a pull request (the tests check
that every key is there). Languages without a file fall back to English
labels; the agent can create the file on the fly.

Fonts: DejaVu is bundled (Latin, Greek, Cyrillic). For Chinese, Japanese or
Korean the tool uses a TrueType font installed on your system (MS Gothic,
Microsoft YaHei, Malgun Gothic, WenQuanYi…), or the one you set in the
`CHORDBINDER_FONT` environment variable. Right-to-left scripts (Arabic, Hebrew)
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

## Author and license

Created by **Maximiliano del Cerro**. MIT license (see `LICENSE`). The DejaVu fonts keep their own free license.
The PDFs you make are for your personal study.
