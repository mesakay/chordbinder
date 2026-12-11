# Changelog

## 1.2.3
- Added Musixmatch full-lyrics retrieval through the licensed `track.lyrics.get` endpoint after matching the exact recording.
- Full-text import is disabled by default. It requires explicit confirmation that the account contract permits reproduction, local retention and printing (`musixmatch_print_license_confirmed` or `CHORDBINDER_MUSIXMATCH_PRINT_LICENSE=1`). An API key alone is not a licence.
- Licensed lyric responses are excluded from the HTTP cache; restricted or visibly truncated responses are not presented as complete lyrics.
- `prepare` imports eligible text into ChordPro sections for direct printing on A4 page 1; copyright and attribution metadata are retained in the song sources.
- No Google lookup is used as a lyric source or QR fallback. The PDF never substitutes a QR for the requested lyrics.
- Added tests for licensed full-text import, cache exclusion and the default-off permission gate.

## 1.2.2
- Removed QR-code and Google-search fallbacks from both A4 pages. A QR/link is no longer used as a substitute for printed lyrics.
- `prepare` keeps a licensed lyrics-page URL only as source metadata; it does not place it in the PDF.
- The first A4 page prints inline lyrics when authorized text is present; otherwise it remains a clean chord sheet and reports that printable lyrics were unavailable.
- Updated Claude Code instructions and Spanish/English documentation to prevent the QR fallback from being reintroduced.

## 1.2.1 - 2026-12-11

- `prepare` now always gives the player a lyrics destination: an authorized
  provider page when one is found, otherwise a multilingual Google search QR.
- Full lyric printing remains available for public-domain, user-supplied, or
  explicitly licensed full-text content; no unlicensed lyrics are scraped.
- The A4 renderer keeps inline lyrics on page 1 and suppresses a redundant QR.

## 1.2.0

- Multi-provider engine (`src/chordbinder/providers/`, design in
  `docs/proveedores.md`): MusicBrainz (recordings, year, album, length),
  GetSongBPM (key, tempo, time signature), LRCLIB (length, album,
  instrumental), Musixmatch (licensed lyrics link) and local sources saved by
  the agent (chords/tabs read on chord sites). Fallback when a provider fails
  or has no key, cross-checking (a value is verified when two providers
  agree; disagreements are reported), chord-chart comparison across capo,
  key and spelling, on-disk cache, per-host rate limits and retries.
- New commands: `providers`, `lookup`, `contrast`, `prepare` (`fetch-lyrics`
  is now an alias).
- `fetch-lyrics` no longer imports lyric text from LRCLIB: LRCLIB's lyrics are
  user-contributed without a licence, so only its metadata is used and the
  text is dropped before caching. Copyrighted songs get a QR to a licensed
  lyrics page; full lyrics only from the user's own text or public domain.

## 1.1.0

- Added a lyrics-provider adapter with LRCLIB lookup, exact-match validation,
  candidate disambiguation, timeout/error handling and source attribution.
- Added `chordbinder fetch-lyrics "Title" "Artist"` to import lyrics into the
  private `my-songbook/songs/` folder as ChordPro lines while preserving stanza
  breaks. The AI workflow can then add researched chords and tabs.
- Updated the song-building skill so page 1 prioritizes lyrics with chords and
  page 2 contains chord diagrams and verified intro/riff/solo tablature.
- The PDF renderer now suppresses the redundant lyrics QR when inline lyrics
  are present, while preserving the QR fallback for chord-only sheets.
- Added friendly notation aliases: `C` / `american`, `Do` / `latin`, and `H` /
  `german` in CLI options and user configuration.
- Added tests for lyrics lookup/import, aliases and the two-page print layout.

## Known coverage limits

LRCLIB is a best-effort initial lyrics source, not a complete catalog of every
song. Chords, tabs and riffs still require reliable sources for the selected
recording. Some complex writing systems also require additional font shaping
support; see the language notes in the README files.
