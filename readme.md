<div align="center">
  <img src="docs/app-icon.png" alt="TrackTab app icon" width="128">
</div>

<h1 align="center">
  TrackTab — Music Library Toolkit by sgt.works
</h1>

<p align="center">
  <a href="https://github.com/sebssch/TrackTab/releases/latest"><img src="https://img.shields.io/github/v/release/sebssch/TrackTab?label=latest%20release" alt="Latest release"></a>
  <a href="https://github.com/sebssch/TrackTab/releases"><img src="https://img.shields.io/github/downloads/sebssch/TrackTab/total?label=Downloads" alt="Downloads"></a>
  <a href="readme.md"><img src="https://img.shields.io/badge/Language-English-blue" alt="English"></a>
  <a href="readme.de.md"><img src="https://img.shields.io/badge/Sprache-Deutsch-blue" alt="Deutsch"></a>
  <img src="https://komarev.com/ghpvc/?username=sebssch&repo=TrackTab&label=Views&color=blue&style=flat" alt="README views">
</p>

<p align="center">
  <a href="manual.md">Manual</a> ·
  <a href="installation.md">Installation</a> ·
  <a href="changelog.md">Changelog</a>
</p>

<p align="center">
  <b>TrackTab is a Mac app for your music library: check quality, maintain tags, set cues and sync with Music.app and Rekordbox.</b>
</p>

![TrackTab starts, opens a track in the DJ view and sets five cues with Auto Cue](docs/tracktab-auto-cue.en.gif)

*One click on Auto Cue: beat grid, phrases and cues are set.*

## What is TrackTab?

Looking after a music collection often means switching between Music.app, a tag editor, an analysis tool and Rekordbox. TrackTab brings these steps together in one place. You check new tracks, rename them consistently, complete their tags and see for every track whether it is already in Music.app and Rekordbox.

Music.app, Rekordbox and Mixed In Key are optional. TrackTab also works on its own.

## Highlights

- **Check bitrates:** finds files that have probably just been upscaled and shows the spectrogram
- **DJ view with Auto Cue:** edit beat grid, phrases and cues, or have cues suggested in your own style
- **Sync with Music.app and Rekordbox:** link playlists, transfer tags, find moved files again
- **Tags and covers:** edit many tracks at once, with online suggestions and find & replace
- **Local analysis:** BPM, key, genre, mood and energy, without uploading anything
- **Playlist generator:** builds a set along an energy curve
- **Stems:** separates vocals and instrumental right on your Mac
- **Backup and moving:** backs up TrackTab, Rekordbox and your music, also for switching to a new Mac

![Spectrogram of a track with cutoff line](docs/en/042-pruefliste-spectrum.png)

*Checking bitrates: the file claims 320 kbps, but there is nothing above 15.4 kHz.*

![Playlist generator with energy curve](docs/en/037-playlist-builder-output.png)

*Playlist generator: a set along an energy curve.*

## Who is TrackTab for?

- **DJs using Rekordbox** who prepare tracks and want to keep their collection clean
- **Collectors with their own music files** who want to stay on top of quality, tags and duplicates

## How TrackTab runs

TrackTab runs locally on your Mac and opens in your browser, preferably Safari. All analysis happens on your computer. You only need the internet for extras such as online suggestions, the update check and the one-time download of the stem model.

The ready-made app (version 2.6.0) needs a Mac with Apple Silicon and macOS 27. On older systems and Intel Macs you can run TrackTab from the terminal, with fewer functions.

→ [Installation](installation.md) · [Quick start](quickstart.md)

---

## Features

<details>
<summary><b>New files & scanning the library</b> — detect new tracks, add them, find moved files again</summary>

TrackTab notices new audio files in your music folders by itself (iTunes purchases, tracks dropped in by hand), including those added while TrackTab was closed. A notice shows how many; **Add** measures only these files (cutoff, loudness, BPM & key, genre), adds missing ones to Music.app, looks them up in Rekordbox and takes missing covers from Music.app.

“Scan library” has three tabs: **New files**, **Update** (measure changed files, catch up on missing measurements) and **Full** (measure everything again). Moved or renamed files are found again instead of showing up as a new track plus “File missing” — playlists, cues, measurements and the Rekordbox assignment move along.

![Notice about new files](docs/en/057-neue-dateien.png)

→ [Details in the manual](manual.md#scanning-the-library) · [Screenshot](docs/en/008-scan-bibliothek.png)

</details>

<details>
<summary><b>Single check of new files</b> — check files before they enter the library</summary>

Files outside the library, including whole folders, can be opened, measured, tagged, renamed, converted and then imported into Music.app. Every opened file is compared with the library right away: if a copy already exists there, the row is labelled **Already in library** (same audio) or **Already in library?** (artist, title and length match).

![Single check of opened files](docs/en/017-einzelpruefung.png)

→ [Details in the manual](manual.md#single-check-of-new-files-not-in-the-library)

</details>

<details>
<summary><b>DJ view</b> — beat grid, ramps, phrases, cues, Rekordbox sync</summary>

A view of its own for TrackTab, Music and Rekordbox lists: edit hot cues, memory cues, gapless loops, beat grid (including tempo changes and ramps for transition tracks) and phrases, similar to Rekordbox. TrackTab also detects tempo, bars and phrases (Intro, Up/Verse, Down/Bridge, Chorus, Outro) itself, without Rekordbox: with a fixed tempo, with tempo changes and ramps or automatically, with undo and keyboard shortcuts. A vocal strip shows where the track has vocals (from Rekordbox or TrackTab’s own acapella analysis). The **history** shows for each track what was measured, edited and synced with Rekordbox, and when. Saves to its own database; sync with Rekordbox in both directions at the push of a button, with a preview of both versions when they differ and with confirmation and backup before writing. Waveform source, colour and metronome sound are adjustable. The own detection only runs on Apple Silicon Macs from macOS 14; existing Rekordbox data takes precedence on request.

![DJ view with ramp](docs/en/030-dj-ansicht-ramp.png)

→ [Details in the manual](manual.md#dj-view) · [Beat grid & phrases](manual.md#beat-grid-and-phrases) · [Screenshot](docs/en/031-dj-ansicht.png) · [Screenshot: writing to Rekordbox](docs/en/034-rekordbox-schreiben.png) · [Screenshot: settings](docs/en/040-dj-ansicht-settings.png)

</details>

<details>
<summary><b>Converter</b> — MP3, AAC, AIFF, WAV, FLAC and ALAC, without “upscaling”</summary>

Converts selected tracks (also several at once) to MP3 320 kbit/s CBR, AAC 256 kbit/s (Apple’s encoder) or losslessly to AIFF, WAV, FLAC and ALAC (bit depth of the source is kept). You choose which formats the dialog offers. Prevents “upscaling”: an already lossy file cannot be converted to a lossless format, an MP3 below 320 kbit/s cannot be re-encoded up to 320 kbit/s — such tracks are skipped and reported at the end. Tags and cover are carried over, the converted file is always automatically added to Music.app in the main table (regardless of whether the original was already there — not in the single check). A switch in the popup determines whether the original then goes to the Trash and is replaced in Music.app/Rekordbox (default), or stays untouched and the converted file is added to the library as a separate, additional track.

<img src="docs/en/011-konverter.png" alt="Converter dialog with target formats" width="560">

→ [Details in the manual](manual.md#converter)

</details>

<details>
<summary><b>Edit metadata</b> — tags and cover in the file, with online suggestions</summary>

Title, artist, album, album artist, composer, genre, year, BPM, key, comment and cover can be edited directly in the audio file. The key appears as a column in the colours of the Camelot wheel (notation selectable: Camelot, Open Key or note names).

With one click, matching online suggestions from iTunes, Deezer and MusicBrainz can be fetched based on the file name and applied. Alternatively, a manual search is possible too.

Changes are written directly to the file and then synchronised with the Music.app library. Several tracks can be tagged at once (like in Music.app). **Find & replace** changes terms in many tags at once, with a preview; saved as a replace rule, TrackTab reports future matches by itself. Rules for promo words, video additions (“(Official Video)”) and underscores are included.

![Tags dialog with online suggestions](docs/en/006-metadaten-edit.png)

![Find & replace with preview](docs/en/045-suchen-ersetzen.png)

→ [Details in the manual](manual.md#editing-tags) · [Find & replace](manual.md#find--replace) · [Screenshot: genre suggestions](docs/en/027-genre-vorschlag.png)

</details>

<details>
<summary><b>Issues (metadata problems)</b> — find broken tags and fix them with Quick Fix</summary>

A check of its own, independent of the quality verdict, for damaged/untidy tags — e.g. control characters in the artist field, old ID3 versions, unresolved genre codes, missing cover or broken umlauts. Unambiguously safe cases can be fixed at the push of a button with “Quick Fix” (individually, for all files with the same error at once, or as a column of its own); ambiguous cases jump straight into the tags dialog.

![List of issues](docs/en/026-auffaeligkeiten.png)

→ [Details in the manual](manual.md#issues-metadata-problems)

</details>

<details>
<summary><b>BPM & key analysis</b> — measure tempo and key locally</summary>

Measures tempo and key directly from the audio (locally, without Mixed In Key) and writes them according to adjustable rules into the BPM field, key field and comment. For selected tracks of the library and of the single checks, automatically for new single checks if desired. Apple Silicon Macs only.

→ [Details in the manual](manual.md#key) · [Screenshot: settings](docs/en/041-genre-tonart-bpm-settings.png)

</details>

<details>
<summary><b>Genre, mood & energy</b> — detect style, mood and energy locally</summary>

Detects a track’s style (400 Discogs styles, e.g. “Electro House 69 %”), its mood (aggressive, happy, party, relaxed, sad plus DJ moods such as energetic, deep, dark, melodic) and an energy of 1–10 — locally with the [Essentia models](https://essentia.upf.edu/models.html) of the MTG, without upload. Genre suggestions appear in the tags dialog to apply with one click, energy and mood as columns of their own; your own tags share one field with the moods. If you wish, energy (in the comment) as well as mood and your own tags (mood field) are also written to the file. Apple Silicon Macs from macOS 14 only; models under CC BY-NC-SA 4.0 (non-commercial).

![Genre suggestions in the tags dialog](docs/en/027-genre-vorschlag.png)

→ [Details in the manual](manual.md#genre-mood-and-energy)

</details>

<details>
<summary><b>Auto Cue</b> — set cues automatically, learned from your own</summary>

Sets a track’s hot and memory cues itself (Break 1, last drop, Intro, Outro and others) based on beat grid and phrases. The model learns from your own cues set by hand — you train it in the settings or import one. The slot assignment (which spot on which hot cue with which colour, optionally as a loop) is yours to define. If a track already has cues, they stay until you apply the suggestion after a preview.

![Auto Cue preview](docs/en/056-auto-cue-vorschau.png)

→ [Details in the manual](manual.md#auto-cue) · [Screenshot: models & training](docs/en/032-dj-autocue-model.png) · [Screenshot: slot assignment](docs/en/033-dj-autocue-setting.png)

</details>

<details>
<summary><b>Find duplicates</b> — duplicate tracks by audio match or artist + title + duration</summary>

Identifies duplicate tracks by identical audio (even if their tags differ) or the combination of *artist + title + duration* (e.g. the same song once as MP3 and once as FLAC). The best copy is preselected to keep.

![List of found duplicates](docs/en/014-duplikate.png)

→ [Details in the manual](manual.md#the-sidebar)

</details>

<details>
<summary><b>Playlist generator</b> — build sets along an energy curve</summary>

Builds a set along a draggable energy curve. In addition there are mood dials (Dark, Deep, Groovy, Melodic …), transition rules for BPM (±0 to ±7, half/double tempo) and key (similar, safe matches only, or Harmonic Mixing with occasional jumps) and a track pool that works like the search (e.g. `/Genre House /BPM 120-128 /Add 30d`, also as input fields via “Advanced”), plus a source playlist. If you enter a target time, the generator determines the number of tracks itself. Locked slots stay in place on re-roll; the estimated set playing time is shown alongside. The result is a real playlist (M3U export, drag onto other lists). Needs the genre/mood analysis.

![Playlist generator: energy curve and slots](docs/en/037-playlist-builder-output.png)

→ [Details in the manual](manual.md#playlist-generator) · [Screenshot: settings](docs/en/036-playlist-builder.png)

</details>

<details>
<summary><b>Global search & categories</b> — typo-tolerant search with parameters and filters</summary>

Searches the whole library with targeted narrowing via categories and filters. Via “Advanced” all search parameters are also available as input fields.

![Advanced search](docs/en/016-2-erweiterte-suche.png)

→ [Details in the manual](manual.md#searching-and-filtering) · [Screenshot](docs/en/016-suchparameter.png)

</details>

<details>
<summary><b>Smart playlists</b> — rule-based lists like in Apple Music</summary>

Rule-based lists modelled on Apple Music: “matches all/any” rules on status, format, cutoff, BPM, key, year, loudness, file size, number of hot/memory cues, Music.app and Rekordbox presence and more, with a limit on number, playing time or storage size. Calculated at start and when you click the list, with a live preview in the rule editor.

![Rule editor of a smart playlist](docs/en/007-playlist-smart-regeln.png)

→ [Details in the manual](manual.md#smart-playlists)

</details>

<details>
<summary><b>Bitrate analysis</b> — expose fake transcodes via cutoff analysis</summary>

Spectral cutoff analysis (MP3, M4A, FLAC, WAV, AIFF). It exposes upscaled/transcoded files. A spectrogram with a cutoff line shows the limit with one click. Analysis results can be filtered by **Fake**, **Suspicious**, **OK**.

Direct re-encoding to the measured bitrate, or manually entering the desired bitrate, is possible.

*Important: the result is a review list, not a verdict. A low cutoff can also come from a band-limited master, a vinyl rip or an old recording.*

![Spectrogram with cutoff line](docs/en/042-pruefliste-spectrum.png)

→ [Details in the manual](manual.md#is-the-bitrate-correct) · [Screenshot: review list](docs/en/002-bearbeiten-view.png) · [Screenshot: correct bitrate](docs/en/018-bitrate-korrigieren.png)

</details>

<details>
<summary><b>Syncing Music.app & Rekordbox</b> — what is where, paths and tags kept in step</summary>

Shows per track whether it is already in Music.app or [Rekordbox](https://rekordbox.com/). Syncing runs from the “…” menu of each branch in the sidebar tree: “Sync with Music.app” cleans up entries without a file and duplicate entries, “Sync with Rekordbox” reads the collection, beat grid, phrases and cues (read-only). If Music.app renames a file after a tag change, TrackTab carries the path along in TrackTab and Rekordbox. Writing is collected in “Write to Rekordbox …”: pending changes, differing metadata and moved files. This only works while Rekordbox is closed, and only after a backup of its database.

<img src="docs/en/054-rekordbox-vormerkungen.png" alt="Write to Rekordbox window with queued changes" width="560">

→ [Syncing Rekordbox](manual.md#syncing-rekordbox) · [Syncing Music.app](manual.md#syncing-musicapp) · [Screenshot](docs/en/034-rekordbox-schreiben.png)

</details>

<details>
<summary><b>Backup & moving</b> — back up TrackTab, Rekordbox and music, move to a new Mac</summary>

TrackTab backs up its database automatically when you quit. The **full backup** can also include Rekordbox and your music folders, ideally on an external drive. It runs daily, weekly, every two weeks, monthly or manually, as long as TrackTab is open. Later backups only copy new and changed music files, and every backup is verified afterwards. It is not encrypted.

**New Mac:** TrackTab reads the backup, matches the tracks again and corrects the paths in Rekordbox if you like (tested with Rekordbox 7.3.0). Playlists, cues and measurements are kept.

<img src="docs/en/062-backup-plaene.png" alt="Backup plan with three existing backups" width="640">

→ [Details in the manual](manual.md#backup) · [Full backup](manual.md#full-backup) · [Moving](manual.md#moving-to-a-new-mac)

</details>

<details>
<summary><b>Waveform for listening</b> — coloured waveform with hot cues</summary>

Shows the file’s waveform. Contains hot and memory cues from Rekordbox (if present), and shows the waveform itself in colour (RGB or 3-band, adjustable) instead of grey if the track is analysed in Rekordbox.

Number keys **1–8** jump to hot cue A–H. In Edit and Player, cues are only displayed; they can be edited in the DJ view.

![Expanded track with waveform](docs/en/005-waveform.png)

→ [Details in the manual](manual.md#listening-with-the-waveform)

</details>

<details>
<summary><b>Stems (acapella & instrumental)</b> — separate vocals and accompaniment locally</summary>

Separates a track locally into vocals and accompaniment (Demucs, no upload). Only after a listening preview and your approval is it saved, in the format of the original: tags and cover from the main track, title suffix and genre “Acapella”/“Instrumental”, then entry in TrackTab, Music and — with the main track’s beat grid — Rekordbox. Apple Silicon Macs only. The model (weights for scientific/non-commercial use only) is not part of the app and is loaded once in the settings.

<img src="docs/en/039-stem-speichern.png" alt="Listening preview of the separated stems" width="560">

→ [Details in the manual](manual.md#creating-stems-acapella--instrumental) · [Screenshot: settings](docs/en/035-settings-stems.png) · [Screenshot: dialog](docs/en/038-stem-generieren.png)

</details>

<details>
<summary><b>Rename files automatically</b> — uniform file names by your own pattern</summary>

Builds a uniform file name from the metadata by a freely configurable pattern (default `{artist}_{title}_{bpm}_{key}_{bitrate}_{year}` → `daft-punk_get-lucky_116bpm_8a_320kbps_2013.mp3`). Underscore separates the categories, hyphen the words within them; a placeholder without a value drops its category entirely — with lossless formats, that means the bitrate.

Intended for freshly bought tracks: in the single checks, only what does **not** yet lie in one of the library folders is renamed. Library tracks you rename via the row menu or the bulk bar; TrackTab carries Music.app and Rekordbox along. The assignment in TrackTab is carried along immediately, so the tracks stay editable without detours.

→ [Details in the manual](manual.md#renaming-files-automatically)

</details>

<details>
<summary><b>Quick access via icon</b> — programs and shops per track with one click</summary>

Quick actions can be set individually in the settings. The stored programs are then shown with their respective icon for every track:

- Open in [Mixed In Key](https://mixedinkey.com/)
- Open in the audio editor (e.g. [iZotope RX](https://www.izotope.com/products/rx-advanced), [Audacity](https://www.audacityteam.org/))
- Open in the configured DAW (e.g. [Logic](https://www.apple.com/logic-pro/), [Ableton](https://www.ableton.com/) – only visible if configured)
- The selected track is searched directly on the stored platforms, each search page with its favicon as icon. Beatport, SoundCloud, DJ City, Zip DJ, iTunes Store and YouTube are available by default. More platforms can be added at any time in the settings.

→ [Details in the manual](manual.md#the-button-bar)

</details>

<details>
<summary><b>Playlists & folders</b> — your own playlists and nested folders</summary>

Sidebar with list tree, adjustable in width and the same in all views. Your own playlists and nested folders, tracks in via drag & drop or a selection dialog, free order by dragging, undo/redo per playlist (also Cmd+Z), duplicate (including whole folders with their contents) and queue. Export as **CSV** and **M3U8** from whole lists, filtered results or individual tracks.

→ [Details in the manual](manual.md#playlists-and-folders) · [Screenshot](docs/en/015-neue-plalist.png)

</details>

<details>
<summary><b>Status lists</b> — fixed lists per review status</summary>

For every status (OK, Suspicious, Fake, Unclear, Manually corrected), TrackTab brings a fixed, read-only list in the “Review lists” folder. Within any list, the status can additionally be narrowed via the `/Status` search parameter.

→ [Details in the manual](manual.md#the-sidebar)

</details>

<details>
<summary><b>Music.app & Rekordbox playlists</b> — show, edit and link them in the same tree</summary>

Playlist trees from Music.app and Rekordbox appear in the same tree (folders and smart playlists included). Playlists can be created, duplicated, renamed, moved and deleted there, and tracks dragged in — new Rekordbox tracks bring TrackTab’s beat grid, phrases and cues along. If Rekordbox is open, TrackTab queues most changes and transfers them at the push of a button once it is closed. **Linked playlists** keep a TrackTab list in step with one playlist each in Music.app and Rekordbox. Tracks without a file in TrackTab (e.g. Apple Music cloud titles) appear at their place and are marked.

![Playlist from Music.app in TrackTab](docs/en/025-fremde-playlisten.png)

→ [Details in the manual](manual.md#playlists-from-other-apps) · [Screenshot](docs/en/021-playlisten-baum.png)

</details>

<details>
<summary><b>Favorites</b> — coloured favorite lists for labelling</summary>

Up to 4 of your own playlists can be marked as a favorite list (e.g. “Buy new”, “In cart”, “To edit”) to label tracks. A track can be in several favorite lists at once – independent of statuses like *Hidden* or *Manually corrected*.

→ [Details in the manual](manual.md#favorite-playlists)

</details>

<details>
<summary><b>Views: Edit, Player & DJ</b> — three views and a media player</summary>

Switchable between the full Edit view, a reduced Player view for pure listening and the DJ view. The list tree stays fully usable in all views and keeps its selection. A fixed media player (play/pause, previous/next, shuffle, track/list repeat, queue across the whole list, sortable via drag & drop) keeps running across views, including a waveform display with hot-cue jumps in the Edit view.

![Player view](docs/en/001-player-view.png)

→ [Details in the manual](manual.md#views-edit-player-and-dj) · [Screenshot: queue](docs/en/012-warteschlange.png)

</details>

<details>
<summary><b>Column views</b> — save columns under your own names</summary>

Visible columns, their order and their width can be saved under your own names and assigned to lists, folders and whole branches — a list takes over its folder’s view as long as it has none of its own. All others use the default of their view (“Edit” or “Player”); there are separate defaults for review lists, issues and the single check.

![Column menu](docs/en/022-spalten-anbpassen.png)

→ [Details in the manual](manual.md#customising-columns)

</details>

<details>
<summary><b>German & English</b> — two languages, automatic or fixed</summary>

The interface is available in German and English. The language can be fixed in the settings under “Appearance and search” or set to “Automatic” – then TrackTab follows your browser’s language setting. If that is neither German nor English, German is shown.

→ [Details in the manual](manual.md#settings)

</details>

<details>
<summary><b>Find & delete orphaned folders</b> — tidy up empty directories</summary>

Searches the configured library folders for empty directories (also counts as empty if only a `.DS_Store` file is present) and, after confirmation, moves them to the Trash.

→ [Details in the manual](manual.md#orphaned-folders)

</details>

<details>
<summary><b>Access protection</b> — only approved browsers can reach the library</summary>

Only browsers that TrackTab opens itself or that you approve can see your library. Other programs and user accounts on the same Mac end up on a locked page; “Request access” asks for approval there, which you confirm in a macOS dialog.

→ [Details in the manual](manual.md#access-to-tracktab)

</details>

<details>
<summary><b>Log</b> — every edit logged</summary>

Logs every edit performed without gaps in one log file per day.

</details>

<details>
<summary><b>Statistics</b> — usage and library in numbers</summary>

Two tabs with cards and ring charts. **Usage:** evaluation from the log and the actual listening time — actions per month, total playing time as well as most-played titles, artists and genres. **Library:** stock, distribution, additions and how many tracks are also in Music.app and Rekordbox. From the most-played titles, a playlist with the top 50 of a year can be created directly.

<img src="docs/en/013-1-statistik-bib.png" alt="Statistics, Library tab" width="560">

→ [Details in the manual](manual.md#statistics) · [Screenshot: usage](docs/en/013-statistik.png) · [Screenshot: Rekordbox](docs/en/020-statistik-rekordbox.png)

</details>

<details>
<summary><b>Clean-up</b> — unify genre, album and artist</summary>

Lists of their own for genre, album and artist in the sidebar, grouped by the respective value, including a bubble overview and automatic merge suggestions (spaces, upper/lower case, typos, variants). A value can be renamed for all affected tracks at once — written into the file tags as well as, where applicable, into Music.app and Rekordbox, so that all three places stay in step.

![Suggestions for merging albums](docs/en/028-album-clean-up-vorschlaege.png)

→ [Details in the manual](manual.md#genre-album-artist--correction-suggestions)

</details>


---

## Further documentation

The documentation is available in English and German, the technical reference in German only.

- **QuickStart** (a simple start up to your first playlist, then the measurements): [quickstart.md](quickstart.md) · German: [quickstart.de.md](quickstart.de.md)
- **Manual** (pure user guide without technical details): [manual.md](manual.md) · German: [manual.de.md](manual.de.md)
- **Installation** (ready-made app, own build, terminal): [installation.md](installation.md) · German: [installation.de.md](installation.de.md)
- **Technical functions** (reference for further development: algorithms, formulas, architecture; German only): [technical_functions.de.md](technical_functions.de.md)
- **Change history**: [changelog.md](changelog.md) · German: [changelog.de.md](changelog.de.md)
- **Latest release** (download of the `.dmg`): [GitHub Releases](https://github.com/sebssch/TrackTab/releases/latest)

## Support

This project has swallowed countless hours of work and a great many tokens (Claude.ai).

Do you like TrackTab? Then I would appreciate a small donation: [paypal.me/SGabler](https://paypal.me/SGabler)

## Licence

GPL-3.0-or-later — see [LICENSE](LICENSE) and [NOTICE.md](NOTICE.md). © 2026 Sebastian Gabler (sgt.works). Third-party software and models are under their own licences ([THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md), texts in [licenses/](licenses/)); the models for stem separation (Demucs) and genre/mood (Essentia) may only be used non-commercially.

The web UI icons come from the [Lucide](https://lucide.dev/icons/) set (ISC licence), vendored locally
in `app/webui/lucide-icons.js`.
