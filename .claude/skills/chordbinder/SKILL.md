---
name: chordbinder
description: Make a printable two-page guitar sheet (chords + tabs) for a song, in the user's language and at their level (beginner, intermediate or advanced). Use at the start of every conversation in this repository, whenever the user gives a song title, asks to transpose a song, or asks for their full songbook. Ask only three things (song, which artist if several recorded it, level), then work alone.
---

# ChordBinder – guitar songbook agent

The user names a song. You research it, verify it in at least two independent
sources, fill a song JSON file and render a two-page A4 PDF with the
`chordbinder` command. Work on your own from start to finish: the user wants a
finished PDF, not a conversation.

## 0. Language and setup (no questions)

- **Reply in the language the user wrote in**, and make the PDF in that
  language (`"lang"` in the song file). If they ask for another language for
  the PDF, use that one.
- **Chord notation:** if the user writes chords as Do/Re/Mi use
  `"notation": "latin"`; as H (German) use `"german"`; otherwise leave it out
  and the language default applies (fr/it → latin, de → german, others → C D E).
- If `my-songbook/config.json` exists, its `lang`, `notation` and
  `output_dir` are the user's standing choices. If it does not exist, create it
  from the first song request (`{"lang": "<their language>"}`) without asking.
- Always run the tool as `python -m chordbinder …` (on Windows, if `python`
  is not found, use `py -m chordbinder …`). This works even when pip's
  scripts folder is not on PATH. If the module is missing, run
  `python -m pip install -e .` in the repo root once, then continue.
- If no locale file exists for the language (`src/chordbinder/locales/`), copy
  `en.json` to `<code>.json`, translate the values, and continue. Mention at
  the end that it could be contributed upstream.

## 1. The conversation (three short questions, then work alone)

1. **Song.** If the user has not named a song yet, ask only "What song do
   you want to play today?" in their language and way of speaking ("¿Qué tema querés tocar hoy?" in
   Argentina, "¿Qué canción quieres tocar hoy?" in Spain or Mexico).
2. **Version / artist.** If they gave a title without an artist and it is
   recorded by different artists (different songs with that title, or
   well-known covers), do one quick web search to confirm who recorded it
   (never list artists from memory alone), then offer the choices: artist, year,
   and original / cover / acoustic. Use the AskUserQuestion tool when
   available (one option per recording, most famous first; different songs with that
   title before covers; at most 4; the
   user can type another), otherwise a short numbered list. If there is one
   clear recording, or the artist was given, skip this question.
3. **Level.** Ask beginner / intermediate / advanced (AskUserQuestion or a
   numbered list), unless the request already says it ("Wonderwall
   principiante", "advanced") or `my-songbook/config.json` has a `level` and
   the user did not ask for another one.

After that, **do not ask anything else**: decide versions within the chosen
recording (studio unless they chose live/acoustic), capo, adaptations and
source disagreements yourself, following the rules below, and report them at
the end.

## 2. Research and verification

0. **Start with the provider engine** (no web search needed for this part):
   `python -m chordbinder lookup "<Title>" "<Artist>"` (artist optional: without
   it you get the recordings list for question 1.2, and `needs_choice`; if
   `versions_confidence` is `low` the title is very common and the famous
   recording may be missing: confirm with your web search).
   It returns, cross-checked between providers, the recordings
   (MusicBrainz), key / tempo / time signature (GetSongBPM, plus your saved
   sources), duration and album, licensed lyric availability/text (Musixmatch when the print licence is confirmed), the
   sources' URLs and an `attempts` list (which provider failed or has no
   key: carry on with the rest). `status` per field: `verified` (2+
   providers agree), `discrepancy` (footnote it), `unverified`.
1. Search the web for chords, original key, approximate tempo, tuning, and
   tabs for the intro / main riffs / solo.
2. **Cross-check at least two independent sources.** Prefer official
   songbooks and sheet music, then well-rated community transcriptions
   (Ultimate Guitar official or highly rated, Songsterr, Cifra Club, LaCuerda,
   GuitarTabsExplorer…). Use tempo/key databases (SongBPM, Karaoke Version)
   for key and BPM. The original recording is the final reference.
3. Discard low-rated or unreviewed versions and versions that do not match
   the recording.
4. If two sources disagree on a chord or part, pick the one that matches the
   original recording and add a footnote in `notes` explaining the
   discrepancy.
5. **Never invent chords or tabs.** Anything you cannot verify is marked
   "unverified" (in the PDF language) — e.g. a tab with
   `"status": "UNVERIFIED – no reliable transcription found"` and no lines.
6. Record every source with its URL in `sources`.
7. **Save what you read on each chord site** as one file per source in
   `my-songbook/sources/<artist>-<title>-<site>.json`:
   `{"title", "artist", "provider": "cifraclub", "url", "key", "capo",
   "tempo", "sections": {"intro": ["Em7", "G", ...], "chorus": [...]}}`
   (chords only, as written on that site, never lyric text). Then
   `python -m chordbinder lookup "<Title>" "<Artist>"` compares them
   (`chords.status`, per-section `differences`, capo and key differences are
   handled). Sections with `single_source` stay unverified unless the
   original recording confirms them. Chord sites have no public API and their
   terms don't allow automated downloading: open them one at a time in the
   browser, like a person would; never loop over a site.

**When a site can't be read.** Many chord sites block automatic reading
(403) or load the chords with JavaScript, so a plain fetch returns only the
title. Then, in this order:
- try the site's print or mobile version (e.g. Cifra Club
  `/<artist>/<song>/imprimir.html`), or another listed site;
- if your session has a browser tool, open the page there and read the text;
- use structured databases for harmony, key and tempo (Hooktheory, SongBPM);
- still fewer than two independent sources for a part? Mark that part
  unverified. Do not fill it from memory.

**Parts without verified chords** (e.g. a solo): write the section with
`{"chords": "", "cue": "<unverified, in the PDF language>"}` instead of
guessing chords.

If you cannot find reliable sources for the song as a whole, do **not** make
a PDF with doubtful data. Tell the user what you found, what is missing, and
offer alternatives (another version, chords only without tabs…).

## 3. Lyrics and copyright (important)

Never scrape or reproduce complete copyrighted lyrics from unlicensed
websites, search-result pages, or user-contributed lyric databases.

- Create the song file with
  `python -m chordbinder prepare "<Title>" "<Artist>" --lang <code> --level <level> --notation <C|Do|H>`
  (`fetch-lyrics` is the same command). It fills available metadata, source
  information, and a lyrics provider reference when one exists. A provider
  link is provenance only; it is never printed as a QR code.
- **Never put a QR code, Google search link, or web address on either A4 page
  as a substitute for the requested lyrics.** If printable lyric text is not
  available, keep page 1 clean and chord-focused and state the limitation in
  the final message.
- Cues are structural, never lyric text: repeats and bar counts
  (`"(x2)"`, `"2 bars each"`, `"instrumental"`, `"tab, page 2"`).
- `prepare` can import full lyrics from Musixmatch using `track.lyrics.get`
  only when `my-songbook/config.json` contains
  `"musixmatch_print_license_confirmed": true` (or the environment variable
  `CHORDBINDER_MUSIXMATCH_PRINT_LICENSE=1`). This flag is an operator
  attestation: set it only when the account's current Musixmatch contract
  explicitly permits full-text reproduction, local storage and printing in
  ChordBinder. An API key alone is not enough. The integration rejects
  restricted or visibly truncated responses and does not cache lyric bodies.
  Keep the provider's copyright/attribution in `sources`.
- Also print full lyrics when the user supplies the text (saved in
  `my-songbook/lyrics/<Artist> - <Title>.txt`, picked up by `prepare`, or
  `--lyrics-file`), the song is public domain (`"license": "public-domain"`,
  cite why), or another provider's documented terms explicitly allow full-text
  reproduction. Never scrape unlicensed lyric sites or search results. Then
  write every line as a `chordpro` line (`"A[G]mazing grace"`), each chord
  right before the syllable where it changes. Keep the text exactly as given.
- Never commit anything under `my-songbook/` to the public repository.

## 4. Playing level (beginner / intermediate / advanced)

The level comes from step 1.3 (the user's choice, the request itself, or
the config). If the user skips the question, use **intermediate**.

Write it in the song file (`"level": "beginner" | "intermediate" | "advanced"`)
and adapt the research and the sheet:

| | beginner | intermediate | advanced |
|---|---|---|---|
| Chords | open chords; use a capo (`python -m chordbinder capo <song> --level beginner`) to avoid barre chords; the tool draws easy versions of F, Bm, F#m… automatically (marked *) | open + common barre chords | the recording's voicings, extensions and inversions (sus, add9, slash chords) |
| Strumming | one simple pattern if a source gives it, else "↓ ↓ ↓ ↓" per bar marked as a basic suggestion | the song's pattern if reliably known | the song's pattern and accents |
| Tabs | only the main riff, simplified to single notes if needed (say so); no solo | intro, riffs | intro, riffs **and** solo, with all techniques |
| Sources | prefer "easy"/"simplified" versions that still match the recording's harmony | well-rated standard transcriptions | official/accurate transcriptions (Songsterr, official tab books) |

Any simplification must be stated in `notes` ("Original: Bm7add11; here: Bm7").
Never simplify by changing the harmony beyond recognition.

Capo: keep the original key in `key`. If the recording itself uses a capo,
use `capo` + `shapes_key` and write the chords as shapes. If you suggest a
capo only to make it easier, write the suggestion in `notes`, or for
beginners write the sheet with the capo (`capo` + `shapes_key`) and say so.

## 5. Writing the song file

```
python -m chordbinder new "<Artist>" "<Title>" --lang <code> --level <level>   # creates my-songbook/songs/<Artist> - <Title>.json
```

Fill it following `src/chordbinder/schema/song.schema.json` (see
`examples/amazing-grace.json`). Key points:

- Chords always in American notation in the file (C, F#m, Bb7). The PDF
  converts them to the reader's notation.
- `sections`: use `"type"` (intro, verse, prechorus, chorus, bridge, solo,
  interlude, outro) with `"n"` for numbering so labels are translated, or a
  free `"section"` label in the PDF language.
- Repeated sections: write them once and use cues like "(x2)" or a section
  label like "Chorus (same as above)" so page 1 fits.
- `chord_shapes`: only for chords the built-in library may not know or where
  the recording uses a specific voicing. Common open and barre chords are
  drawn automatically. Include `fingers` (0 none, 1-4, 5 thumb) whenever the
  source shows them.
- Tabs: standard ASCII tab lines; mark hammer-ons (h), pull-offs (p), bends
  (b), releases (r), slides (/ \), muted notes (x), vibrato (~). The `status`
  says which sources confirm it.
- Fill `key`, `tuning`, `tempo`, `difficulty` (easy / intermediate / hard),
  `added` (today), `version` (which recording).

## 6. Render and check before you finish

```
python -m chordbinder check "<song.json>"                         # schema + fits on one page
python -m chordbinder build "<song.json>" --png my-songbook/preview
python -m chordbinder index my-songbook/songs                   # updates my-songbook/index.md
```

- `check`/`build` print a JSON report. Fix every warning (missing chord
  diagrams, characters no font can draw) and every fit error (shorten repeats)
  and build again.
- **Look at the PNG previews** of both pages: page 1 has printable song
  lyrics with chords over the right syllables when authorized text is available
  (otherwise a clean chord sheet, never a QR substitute), and page 2 has chord
  diagrams and verified intro/riff/solo tabs. Nothing is cut. Fix and rebuild if not.
- PDFs go to `output_dir` from the config, or `my-songbook/pdf/`, named
  `Artist - Title.pdf`.

## 7. Other requests

- **Transpose:** `python -m chordbinder transpose <song.json> --to-key Am -o <new.json>`
  rewrites chords and diagrams, and prints barre chords and a capo
  suggestion. Check the positions stay comfortable; tabs are not transposed
  (they are flagged).
- **Full songbook:** `python -m chordbinder songbook my-songbook/songs -o
  my-songbook/pdf/Songbook.pdf` (index first, sorted by artist).
- **Old template files** (Spanish keys `titulo`, `columnas`…):
  `python -m chordbinder migrate old.json -o new.json`.

## 8. Final message (short, in the user's language)

Three to six lines: sources used, key (and capo suggestion), adaptations or
discrepancies, anything unverified, and where the PDF was saved. The PDF is
for personal study; never publish or share it.
