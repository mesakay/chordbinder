# Changelog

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
