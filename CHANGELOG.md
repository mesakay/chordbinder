# Changelog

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
