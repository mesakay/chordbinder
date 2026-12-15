---
name: chordbinder
description: Make a printable two-page A4 guitar sheet (page 1 lyrics with chords, page 2 chord diagrams and riff tabs) for any song, in any language, at beginner, intermediate or advanced level, with C, Do or H chord names. Use when the user names a song they want to learn or play on guitar, asks for chords, tabs or a songbook PDF.
---

# ChordBinder skill

The user wants to learn a song on guitar. You drive the `chordbinder` Python
package: it searches several free sources, cross-checks chords and tabs, adapts
them to the user's level and prints an A4 PDF of **exactly two pages**.
Talk to the user in their language (rioplatense Spanish if they write "querés").

## 0. Setup (once per session, silently)

```bash
python .claude/skills/chordbinder/scripts/ensure_chordbinder.py
```

It installs the package if needed (`pip install -e .` in this repo, or from
GitHub elsewhere) and prints JSON. If `"ok": false`, show the error and the
command it tried. If `"unicode_fonts": false`, tell the user that installing
DejaVu or Noto fonts improves accents and arrows (the PDF still works).
Use `python -m chordbinder …` if the `chordbinder` script is not on PATH
(`py -m chordbinder …` on Windows).

## 1. Which song (homonyms and versions)

If the user has not named a song, ask: "¿Qué tema querés aprender?".

```bash
chordbinder search "<title>" [--artist "<artist>"] --lang <code> --json
```

- `needs_choice: true` → **stop and show the numbered list** (title, artist,
  album/year, original / en vivo / acústica, source). Use AskUserQuestion when
  available (max 4 options, the user can type another number), otherwise a
  plain numbered list. Never pick for them.
- `needs_choice: false` → continue with that recording (mention it in one line
  so they can correct you).
- No results / MusicBrainz unreachable → ask for the artist and continue with
  `--artist`.

## 2. Level and notation

Unless the request already says it, ask both in **one** question:

- Nivel: **Principiante** (open chords, capo if it avoids barre chords, riff
  without techniques), **Intermedio** (barre chords and useful inversions,
  riff with techniques), **Avanzado** (extended voicings and the full riff:
  slides, hammer-ons, pull-offs, bends, palm mute, syncopation).
- Notación: offer **Do** (Do Re Mi) and **C** (C D E). Use **H** (German:
  H = B, B = Bb) only if the user asks for it. Default: Do for Spanish,
  Portuguese, Italian and French; C otherwise.

## 3. Build the PDF

```bash
chordbinder make "<title>" --choice <N> --level <beginner|intermediate|advanced> \
  --notation <Do|C|H> --lang <code> --yes --json \
  -o "songbook/<Artist> - <Title> (<Level>).pdf" --save-json "songbook/<Artist> - <Title>.json"
```

(`--artist "<artist>"` instead of `--choice` when the artist is unambiguous.)

Exit codes:
- `0` done. Check `pages == 2` and read `notes` (key agreements, transposed
  sources, simplified chords, capo, omitted riffs).
- `3` the user must choose a version → go back to step 1 with the list.
- `4` no source returned chords. `make` already searched AcordesWeb, cifras.com.br, LaCuerda,
  chords-and-tabs, guitaretab, guitartabs.cc and Cifra Club, read each artist's song list and tried
  other spellings of the title and artist (its progress is on stderr). Tell the user you keep looking, then:
  1. Use **WebSearch** to find one or two free pages with the chords as text
     for the chosen recording.
  2. Re-run `make` adding `--url "<page>"` (repeatable). ChordBinder reads
     the page itself, respecting robots.txt.
  3. If pages still cannot be read, ask the user to paste the chord sheet, save
     it to `songbook/sources/<title>.txt` and pass `--file` (text with chords
     over lyrics, or ChordPro, both work).
  Never invent chords or tabs from memory: if fewer than two sources agree, the
  PDF says so in its notes and you must say so too.

To change level, notation or key later without searching again:

```bash
chordbinder render "songbook/<Artist> - <Title>.json" --level avanzado --notation H --transpose -2
```

## Browser app

If the user prefers clicking to chatting, tell them to double-click `iniciar.bat` (Windows) or
`iniciar.command` (macOS/Linux), or run `chordbinder web`: it opens the search, preview, print and
collection screens in Chrome at http://localhost:8765.

## 4. Answer (short, in the user's language)

Three to five lines: the PDF path, the recording chosen, key (and capo), level
and notation, which sources agreed and anything adjusted or unverified (from
`notes`). Offer the other levels in one line.

## Rules

- Lyrics, chords and tabs are fetched at run time **for the user's personal
  study**. Never commit `songbook/` or generated PDFs to a repository and never
  paste a full copyrighted lyric in the chat: hand over the PDF.
- Be polite to sources: one search per song, no loops over a site, no bypassing
  blocks or robots.txt.
- The PDF must always be two A4 pages; if `pages != 2` report a bug.

## Tools this skill uses

| Tool | Required | What for |
|---|---|---|
| Bash | yes | run `chordbinder` and the setup script |
| AskUserQuestion | recommended | homonym / level / notation choices |
| WebSearch, WebFetch | recommended | find chord pages when the built-in sources fail (exit 4) |
| Claude in Chrome / built-in browser | optional | read a page that blocks scripts, then save its text and use `--file` |
| GitHub (gh CLI or the Claude GitHub App) | maintainers only | issues and pull requests on `mesakay/chordbinder` |

No MCP server or paid API is needed.
