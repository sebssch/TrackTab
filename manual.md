# Manual

*Deutsche Fassung: [manual.de.md](manual.de.md)*

This manual explains how to use TrackTab — without technical details. It is written for everyone who wants to check, tidy up and maintain their music library.

Other documents:

- **[readme.md](readme.md)** — short introduction with screenshots.
- **[quickstart.md](quickstart.md)** — a simple start up to your first playlist, then the measurements.
- **[installation.md](installation.md)** — setup: ready-made app, your own build or terminal.
- **[Technical functions](technical_functions.de.md)** — in-depth knowledge for further development: analysis algorithms, formulas, system architecture *(German)*.
- **[changelog.md](changelog.md)** — what changed from version to version.

---

## Table of contents

- [Operating modes](#operating-modes)
  - [1. Ready-made app (installation via a .dmg file)](#1-ready-made-app-installation-via-a-dmg-file)
  - [2. Your own app build](#2-your-own-app-build)
  - [3. Running from the terminal](#3-running-from-the-terminal)
- [Installing as your own app](#installing-as-your-own-app)
- [Access to TrackTab](#access-to-tracktab)
- [The web interface](#the-web-interface)
  - [Views: Edit, Player and DJ](#views-edit-player-and-dj)
- [Settings](#settings)
- [Is the bitrate correct?](#is-the-bitrate-correct)
- [Correcting the bitrate](#correcting-the-bitrate)
- [Loudness of tracks](#loudness-of-tracks)
- [Supported file formats](#supported-file-formats)
- [Scanning the library](#scanning-the-library)
- [Syncing Rekordbox](#syncing-rekordbox)
- [Syncing Music.app](#syncing-musicapp)
- [The media player](#the-media-player)
- [The sidebar](#the-sidebar)
- [Playlists and folders](#playlists-and-folders)
- [Favorite playlists](#favorite-playlists)
- [Smart playlists](#smart-playlists)
- [Playlist generator](#playlist-generator)
- [Playlists from other apps](#playlists-from-other-apps)
- [Searching and filtering](#searching-and-filtering)
- [Customising columns](#customising-columns)
- [The button bar](#the-button-bar)
- [Listening with the waveform](#listening-with-the-waveform)
- [Key](#key)
- [Beat grid and phrases](#beat-grid-and-phrases)
- [DJ view](#dj-view)
  - [Auto Cue](#auto-cue)
  - [Syncing with Rekordbox](#syncing-with-rekordbox)
- [Genre, mood and energy](#genre-mood-and-energy)
- [Creating stems (acapella & instrumental)](#creating-stems-acapella--instrumental)
- [Editing tags](#editing-tags)
- [Find & replace](#find--replace)
- [Issues (metadata problems)](#issues-metadata-problems)
- [Converter](#converter)
- [Single check of new files (not in the library)](#single-check-of-new-files-not-in-the-library)
- [Comment field](#comment-field)
- [Renaming files automatically](#renaming-files-automatically)
- [Statistics](#statistics)
- [Genre, album, artist + correction suggestions](#genre-album-artist--correction-suggestions)
- [Hiding tracks](#hiding-tracks)
- [Deleted and moved files](#deleted-and-moved-files)
- [Orphaned folders](#orphaned-folders)
- [Backup](#backup)
- [Moving to a new Mac](#moving-to-a-new-mac)
- [Limits](#limits)

---

## Operating modes

There are three ways to use TrackTab. The ready-made app (installed via a .dmg file) uses the data folder `~/Library/Application Support/TrackTab/`. Your own app build automatically creates its own, separate data folder (`TrackTab-Build`) and also runs on a different port — whether you open it straight from `dist/` or start it through the shortcut that `build_app.sh` creates in Applications. That way you can have both versions open at the same time (e.g. a fixed version for your real library and one for testing new changes) without them sharing data or a port. Running from the terminal straight from the source code, on the other hand, keeps its database and settings in the project folder itself — so it also runs with its own, separate state.

### 1. Ready-made app (installation via a .dmg file)

The easiest way, no terminal at all — open the .dmg, drag the app into the Applications folder, allow it once in the System Settings at the first start. Requirement: a Mac with an Apple Silicon processor. Step-by-step instructions: [installation.md](installation.md#1-installation-via-dmg-file-macos).

### 2. Your own app build

You build your own double-clickable app from the source code — after that you no longer need the terminal, not even to start or quit it. Step-by-step instructions: [installation.md](installation.md#2-your-own-app-build-compiling-from-source).

### 3. Running from the terminal

You start TrackTab directly with a command in the terminal. This is the quickest way to get started and also suits you if you want to run individual steps on their own (only scan, only regenerate the report, …). Requirements and all commands: [installation.md](installation.md#3-running--operating-from-the-terminal).

---

## Installing as your own app

No matter which of the three ways you start TrackTab: the interface first opens as a normal tab in your browser. You can additionally install it as a standalone app — it then runs in its own window without an address bar and tabs, with its own icon in the Dock, just like a normally installed app.

- **Chrome / Edge:** Click the install icon in the address bar (to the right of the URL) and confirm.
- **Safari (macOS Sonoma or newer):** Menu *File → Add to Dock…*.

Installing is a one-time step. After that you open TrackTab via the new Dock icon instead of the browser.

> [!important]
> The installed app still needs the local server running in the background (see [Operating modes](#operating-modes)) — if it is not running, the PWA shows the TrackTab icon with a **Start** button. That starts the app straight from this window (only if TrackTab is installed as a built app, not when running from the terminal); the page reloads automatically as soon as the server is ready. After a deliberate **Quit** via the button of the same name in the interface, you also land on exactly this screen as soon as the server has actually stopped.

---

## Access to TrackTab

TrackTab opens its interface in your browser and approves that browser automatically. Other browsers, programs and user accounts on the same Mac cannot reach your library; they see a locked page.

![Lock page with the button to request access](docs/050-zugriff-sperrseite.png)

To use TrackTab in another browser or as a Dock app, open the address there and click **Request access**. macOS shows a dialog with a number. If it matches the number on the page, click **Allow**. The approval is valid for this browser for just over a year. If the dialog appears without you having requested anything, deny it.

**Several user accounts on one Mac:** every account has its own TrackTab with its own library and settings, and both can run at the same time. The Dock app is tied to a fixed address: if it shows the locked page because the other account’s TrackTab is running there, open TrackTab via its app icon. Anyone who opens the address of your TrackTab only sees the number on the locked page. The dialog for allowing it appears in your account. Without a click it closes after 80 seconds and the request counts as denied.

**Revoking approvals:** quit TrackTab, delete the file `access.key` in the `data` folder of your [data folder](#operating-modes) and start TrackTab again. All browsers then lose their approval. The browser that TrackTab opens itself is approved again right away; all others have to request access again. Individual browsers cannot be blocked.

---

## The web interface

No matter whether started from the terminal (`serve`) or via the built app: a small server runs in the background, exclusively on your own computer (`127.0.0.1`) — none of it is reachable over the internet. This is necessary so that hidden tracks can be saved and music files can be delivered for listening; a plain HTML file cannot do that.

### Views: Edit, Player and DJ

There are three views: Player, DJ and Edit. Column order, hidden columns and column width are saved separately for each view — changes in the Player view do not affect the Edit view and vice versa. Playback itself, however, carries across views: switching between Edit and Player interrupts neither running music nor the queue.

At the top right you switch between the views:

- **Edit** — the full interface with all lists, filters and row actions (default).

  ![Edit view](docs/002-bearbeiten-view.png)

  *The Edit view.*

- **Player** — a heavily reduced view for pure listening: library management, single checks and export buttons are hidden. The sidebar with the list tree stays fully visible and usable, and the chosen list stays selected when you switch. In each row only Play, Add to queue, “Open Music” and Favorites remain visible.


> [!tip]
> While a scan is running you cannot switch to the Player view.

  ![Player view](docs/001-player-view.png)

  *The reduced Player view.*

- **DJ** — shows TrackTab’s own lists and the lists from Music.app and Rekordbox, including dragging onto their playlists and removing via the bar. Titles there that TrackTab does not know are marked as in Edit with “not in TrackTab” or “no local file” and cannot be expanded or edited. An expanded track opens the editor for cues, loops, beat grid and phrases, see [DJ view](#dj-view). You cannot switch here during a scan either. You can also open **Scan library** (database icon at the top right) from here. You open files as in Edit via the folder icon or by drag & drop; the [single check](#single-check-of-new-files-not-in-the-library) then appears above the list with all its functions.

## Settings

Under the gear icon you adjust library paths, analysis sensitivity, class limits, external programs (audio editor, DAW, Mixed In Key, Music app, Rekordbox) and further options. On the left you choose the page; the search field above it finds every setting by name or help text. A dot in the navigation marks pages with changes not yet saved. Anything that differs from the default is labelled “changed” right at the field. Short explanations of a field are shown by the **?** after its name (hover or click it), longer ones are shown directly below the field. Most groups can be reset individually to the default with **Reset** at the top right.

![Settings dialog](docs/003-einstellungen.png)

*The settings dialog.*

The pages at a glance:

| Page | What can be set there |
|---|---|
| **Library** | Music folders, file extensions, excluded folders, detection of new files, minimum duration, how many files the scan measures at once (smaller = your Mac stays more responsive during the scan, the scan takes longer) |
| **Appearance and search** | **Language & font:** language, keyboard layout, font size. **Design:** accent colour, colour scheme, waveform colour. **Behaviour:** filter bar, infinite scrolling, browser, update notice at start-up. **Search:** typo tolerance, minimum characters for autocomplete, default search filters (see [Searching and filtering](#searching-and-filtering)) |
| **Column views** | Defaults for Edit, Player, review lists and single check; edit the columns of each view, create new views, rename and delete your own (see [Customising columns](#customising-columns)) |
| **Backup and log** | Full backup and move, create and restore a database backup, open the backup folder and the folder of the change log |
| **Files and comment** | Name pattern for automatic renaming (see [Renaming files automatically](#renaming-files-automatically)), pattern for the [comment field](#comment-field), target formats for conversion |
| **Title clean-up** | [Replace rules](#replace-rules) and more title checks |
| **DJ view** | Source, colour and background of the waveform, metronome sound, vocals, beat grid and phrases (see [DJ view](#dj-view)) |
| **Auto Cue** | How certain Auto Cue must be for each spot, manage models, train your own model (see [Auto Cue](#auto-cue)) |
| **Cue layout** | Which spot Auto Cue puts on which hot cue and memory cue, with name, colour and loop (see [Slot assignment](#slot-assignment)) |
| **BPM, key and genre** | At the top the length limit for all analyses, below it one section each for key, BPM, genre and mood & energy: whether it is measured, whether new single checks are measured automatically and what is written to the file. The Key section also holds the key notation (Camelot, Open Key, note names), see [Key](#key) and [Genre, mood and energy](#genre-mood-and-energy) |
| **Stems** | Load or remove the separation model, title suffix and genre of the new files, length limit (see [Creating stems](#creating-stems-acapella--instrumental)) |
| **Quality check** | **Analysis:** cutoff and class limits per format. **Loudness:** LUFS reference range, true-peak warning threshold (see [Is the bitrate correct?](#is-the-bitrate-correct)). The defaults are measured and usually fit |
| **Music.app** | Choose the Music app, take covers from Music.app |
| **Rekordbox** | Rekordbox app, quality check on import with minimum cutoff, transfer moods and own tags as “My Tag” (see [Genre, mood and energy](#genre-mood-and-energy)), transfer stems to Rekordbox, open the Rekordbox backup folder. Without a selected Rekordbox installation everything except the program choice is greyed out |
| **Programs and shops** | **External programs:** audio editor, DAW, Mixed In Key. **Shops:** which platforms appear as search icons in the button bar and in which order (drag by the handle, then save; see [The button bar](#the-button-bar)) |

![Programs and shops settings](docs/061-settings-shops.png)

*External programs and the order of the shop icons.*

> [!tip]
> If the Music app is selected on the “Music.app” page, these two options should be enabled in Music.app itself (Settings → Files): “Keep Music Media folder organized” and “Copy files to Music Media folder when adding to library”. Only then does Music.app reliably put imported files into its own media folder, and TrackTab can automatically follow path changes made by Music.app (renaming, reorganising).
>
> ![Recommended Music.app settings](docs/apple-music-config.png)

At the bottom of the dialog's sidebar, the running version number is shown in small type, along with a link “Check for updates” — a click compares it with the newest version published on GitHub and reports via popup whether a new version is available or the application is already up to date. In addition, TrackTab checks once by itself when the app starts and only shows a notice with the changes if there is a newer version (“Ignore this version” hides it until an even newer one appears). You can turn this off under **Settings → Appearance and search → “Check for updates at startup”**; the link keeps working.

---

## Is the bitrate correct?

Every file gets a **verdict**:

| Verdict | Meaning |
|---|---|
| **OK** | Unremarkable — the quality matches the declared bitrate. |
| **SUSPICIOUS** | Something is not quite right — could be a transcode, but could also be a band-limited master or an old rip. Worth listening to. |
| **FAKE** | Very likely upscaled — the file claims a higher quality than it actually has. |
| **UNCLEAR** | Too short, too quiet or, for another reason, not reliably assessable. |

Behind this is a spectral analysis: with compressed formats (MP3, AAC), a lower bitrate leaves a recognisable limit in the high frequencies. If a file was upscaled from a lower bitrate, this limit stays visible even after re-encoding — even if the file is now declared as 320 kbps.

With lossless formats (ALAC, FLAC, WAV, AIFF) there is no declared bitrate to compare against; here all that counts is whether such a limit exists at all — because a truly lossless file should have none.

TrackTab also checks the limit piece by piece over the running time. This yields two hints in the explanation that do not change the verdict itself:

- **“Probably assembled from several sources”** — the limit jumps between passages that match different bitrates. Typical of edits, mashups and bootlegs that contain material of differing quality.
- **“Probably exported from a ~320 kbps source”** — a lossless file (e.g. AIFF) consistently shows the limit of a 320 MP3. Usually unproblematic sound-wise, but the file did not originate as truly lossless.

You can see the course of the limit in the **spectrogram**: the icon in front of the cutoff value opens a window with the track’s spectrogram (0–22 kHz). A dashed cutoff line with bitrate can be shown or hidden with a checkbox. It is calculated fresh on every click and not stored. This applies to the main table and to the single checks.

![Spectrogram of a track](docs/042-pruefliste-spectrum.png)

*Spectrogram: a band ending abruptly in the highs is the cutoff.*



## Correcting the bitrate

For tracks with the verdict **SUSPICIOUS** or **FAKE**, TrackTab offers to re-encode the file directly to a lower, honest bitrate — available for lossy formats (MP3, AAC), not for lossless formats.

The “Correct bitrate” button appears in three places:

- **As an icon in the row** of an affected track (main table as well as single check).
- **As a bulk action** above a selection of several rows in the main table — each track is corrected to its own measured bitrate.
- **In the single checks as a bulk action**, but only active there when exactly one affected track is selected.

![Correct bitrate](docs/018-bitrate-korrigieren.png)

*The “Correct bitrate” dialog.*

In the dialog that opens, the measured bitrate is already entered as a suggestion in the field, but can be freely changed to any value between 32 and 320 kbps. A click on “Re-encode” re-encodes the file at this bitrate and replaces the existing file under the same name; the original goes to the Trash beforehand and can be restored from there. Tags, cover art and cue points (e.g. from Serato or Rekordbox) are kept. The [origin](#origin) is cleared, because the file is no longer an original.

## Loudness of tracks

TrackTab also measures the **loudness** of every file (according to the LUFS standard common in the music industry). There is no good/bad judgement for it, since the “right” loudness depends on the music genre and release year — only a warning if a file is technically overdriven (risk of clipping).

The thresholds can be adjusted individually in the settings. New values apply as soon as you save, there is no need to scan again.

The exact thresholds, formulas and the calibration behind them are in the [Technical functions](technical_functions.de.md) *(German)*.

---

## Supported file formats

TrackTab reads, analyses and tags: **MP3, M4A/MP4 (AAC & ALAC), AAC, FLAC, WAV, AIFF/AIFC, ALAC, OGG/OGA, Opus, WMA**.

For bitrate analysis, tags, renaming, converter and Music.app/Rekordbox sync, the file format does not matter — these functions run server-side via `ffmpeg`/`ffprobe`/`mutagen` and are independent of the browser.

**The exception is listening in the built-in player** (waveform, queue): the audio file is streamed unchanged to the browser and played there via the `<audio>` element — which formats can actually be heard is decided solely by the decoder support of the browser you use, not by TrackTab:

| Format | Safari | Chrome / Edge | Firefox |
| :--- | :---: | :---: | :---: |
| MP3 | ✅ | ✅ | ✅ |
| AAC / M4A | ✅ | ✅ | ✅ |
| ALAC (`.m4a`) | ✅ | ❌ | ❌ |
| WAV | ✅ | ✅ | ✅ |
| FLAC | ✅ | ✅ | ✅ |
| AIFF/AIFC | ✅ | ❌ | ❌ |
| OGG/Opus | partly¹ | ✅ | ✅ |
| WMA | ❌ | ❌ | ❌ |

¹ Ogg Vorbis is not supported by Safari, Opus only in newer versions.

For the most reliable playback of all supported formats, **Safari** is therefore recommended — especially for libraries heavy on AIFF or ALAC. In Chrome/Firefox such tracks can be analysed and edited, but not listened to in the player (silent or failed playback attempt).

---

## Scanning the library

**Where is the button?** At the top right next to “Settings” sits a compact icon bar with three icons: **Statistics**, **Scan library** (database icon) and **Open file**. It is reachable in all three views; “Open file” and a scan switch from Player or DJ to Edit, because the single check and a running scan are only visible there. Clicking the database icon opens the “Scan library” dialog directly. A red dot on the icon shows new files in your music folders; the dialog then opens on the **New files** tab. While a scan or sync is running, the progress appears under the “TrackTab” title.

**Scanning.** The “Scan library” dialog has three tabs: **New files**, **Update** and **Full**. Only the tab that is currently open runs; the button at the bottom right names what it starts. New files always reach the library the same way (tab 1); an update or a full scan only lists them. Syncing with Music.app and Rekordbox is not here but in the menu of the respective program in the sidebar tree, see [Syncing Rekordbox](#syncing-rekordbox) and [Syncing Music.app](#syncing-musicapp).

   ![“Scan library” dialog](docs/008-scan-bibliothek.png)

   *The “Scan library” dialog.*

   - **New files** — adds all newly found files (the number is shown on the tab). Measurements as switches, all preselected: **Cutoff & quality**, **Loudness**, **BPM & key**, **Genre, mood & energy** (the last two only if the measurement is switched on in the settings; written to the file as set there). Below, greyed out and fixed, what follows from the settings:
     - **Check Music.app and add missing tracks** — with Music.app set up. Purchased tracks already in Music.app are only recognised, the others are added there. If Music.app copies a file into its media folder (“Copy files to Music Media folder when adding to Library”), TrackTab tracks the copy and moves the original to the Trash — only if the copy demonstrably contains the same audio and lies in one of your library folders. If a newly added track has no cover, TrackTab then takes the one from Music.app (setting “Take covers from Music.app”). If files are outside the Music media folder, the dialog points this out.
     - **Look up in Rekordbox** — with Rekordbox, read-only: if Rekordbox already knows a track, TrackTab takes over its beat grid and phrases as after the Rekordbox sync. Nothing is written to Rekordbox.
     - Rules and renaming never run here.
     - If a new file is really a moved or renamed one (the old row is listed as “File missing”), the row moves to the new location together with its playlists, cues and lists instead of creating a second track.
     - With very many files (e.g. on first setup) the dialog suggests switching measurements off and catching up later with “Update”.
   - **Update** — the normal scan: measures changed files (if only the tags changed, cutoff and loudness are kept), catches up on missing measurements (the number shows how many known tracks lack the data; snippets too short to analyse are not counted), finds moved or renamed files again and removes missing ones from the database. BPM & key only fills empty fields. Newly found files are not added but listed under “New files”. Existing measurements are never lost, even if a switch is off. If an analysis fails, a notice shows how many; “Details” gives the reason per track. While new files are being added, no scan can be started and vice versa; the dialog says why.
   - **Full** — like the update, but measures every known file again (only cutoff preselected). Only needed after changes to the analysis and slow for large libraries. BPM and key are then written as set in the settings: with “Yes”, differing values are overwritten, with “Yes, only if empty” they are only filled in. If the beat grid is locked in the DJ view, only the BPM stays unchanged; the key still follows the settings. Moods edited by hand are kept.
   - TrackTab re-checks the **issues** by itself when detection changes through an update or your settings (title clean-up) — in the background, tags only.

**New files without a scan.** If you put a file into one of your music folders (an iTunes purchase, a track or folder you moved there by hand), TrackTab notices it by itself within a few seconds. This also covers files that arrived while TrackTab was closed, and a folder you newly add in the settings. Under the title it then shows “3 new files found in your music folders” with two buttons, plus a red dot on the database icon and the number on the **New files** tab (the tooltip over “Measurements” lists the file names). If automatic detection is switched off in the settings, the update finds the files. If you only renamed a known file or moved it to another folder, it does not count as new: TrackTab first matches it to its track (playlists, saved lists and measurements are kept) and says so in a green notice “… renamed or moved files matched to their tracks again.”

- **Add** opens “Scan library” on the **New files** tab (see above). While it runs, the line under the title shows the progress with **Cancel**; the tracks appear in the list immediately, without reloading the page, and Player and DJ stay usable. When everything is added, a green notice says “… tracks added – done.” If Rekordbox was running, a yellow notice adds that the tracks were not looked up in Rekordbox; “Sync with Rekordbox” catches up on that later.
- **Later** hides the notice until more files arrive; the dot and the number on the tab stay.
- A file that is still being written (download, copy) only appears once it is complete.
- You can switch this off under **Settings → Library → “Watch folders automatically”**. On network drives (NAS) macOS does not report changes made by other computers; the scan still covers those.

## Syncing Rekordbox

Syncing runs from the **“…” menu on the “Rekordbox” branch** of the sidebar tree (or a right-click on the branch), section **Source**:

![Menu on the Rekordbox branch](docs/051-rekordbox-menue.png)

- **Reload playlists** — rereads only the playlist tree (after changes made directly in Rekordbox). Nothing changes in the library.
- **Sync with Rekordbox** — reads the collection without any choices: first refreshes the Music.app paths (see below), then updates which tracks are in Rekordbox (mark in the review list) and loads beat grid, phrases and cues for everything TrackTab doesn’t have yet. Existing data is never overwritten. If “Show vocals” under Settings → DJ view is set to Rekordbox, Rekordbox's vocal data for the [vocal bar](#dj-view) comes along. Afterwards the playlist tree reloads. Rekordbox may stay open; nothing is written to Rekordbox. The first run reads every track and takes a while, later runs only what is new or changed. If a conspicuous number of known tracks is suddenly missing from Rekordbox, TrackTab asks: if you removed them there, choose **Remove links**. If Rekordbox was reinstalled or your collection has not been restored yet, cancel.
- **Write to Rekordbox …** — opens a window of its own with four switches (off when it opens, only waiting playlist changes are already selected):
  - **Transfer playlist changes** — what you changed in the playlists while Rekordbox was open (see [Rekordbox is open](#rekordbox-open)). Every change is listed below it, the × discards it, **Discard all** empties the list. If new paths or tags are waiting too, they go first.
  - **Transfer queued tags and paths** — genre, artist and album changes from **merging** (TrackTab always collects these) and everything it couldn’t write to Rekordbox right away because Rekordbox was running: new paths (moved, renamed, converted), tracks moved to the Trash and approved stems. They all go over in one run (only one backup of the Rekordbox database). Locked if nothing is queued.
  - **Transfer metadata to Rekordbox** — writes title, artist, album, genre, year, composer, remixer, label, comment, BPM, key and [rating](#rating-and-plays) from TrackTab for all tracks where they differ from Rekordbox (the red Rekordbox column with “Metadata”; the number in brackets counts them, at 0 the switch is locked). Beat grid, phrases and hot and memory cues are never touched; you transfer those by hand with **Rekordbox update** in the DJ view. Half or double tempo (e.g. 80 instead of 160) stays marked orange and is not written.
  - **Fix deleted/moved files** — searches your own library paths for Rekordbox entries whose file is missing (with a preview before writing).

  Rekordbox must be closed for writing; if it is running, the window says so at the top and “Write” stays locked. Before the first write, TrackTab backs up the Rekordbox database.
- **Review changed My Tags** — only shown if My Tags were changed in Rekordbox (with a count); opens the dialog to decide. TrackTab never takes over such changes silently.

![Write to Rekordbox window with queued changes](docs/054-rekordbox-vormerkungen.png)

![Preview when fixing moved files](docs/052-rekordbox-pfade-korrigieren.png)

A red dot on the “Rekordbox” branch shows that something needs doing: queued changes (the count then appears after “Write to Rekordbox …”) or My Tags changed in Rekordbox. While a sync runs, the line below the title shows which step is in progress (e.g. “Step 2 of 3: Matching the collection”); when writing metadata and when loading, the bar shows how many tracks are already done.

   > [!tip]
>The “Rekordbox” branch only exists once “Rekordbox” is selected as a program in the settings. Until then the other Rekordbox settings (quality check, My Tag, stems) are greyed out as well; they become available as soon as you select a Rekordbox above.

## Syncing Music.app

Music.app is synced from the **“…” menu on the “Music” branch** of the sidebar tree as well, section **Source**. The branch only exists if Music.app is selected in the settings.

- **Reload playlists** — rereads only the playlist tree, quickly, without reading the media library.
- **Sync with Music.app** — reads the whole media library (about half a minute, depending on its size), cleans up (see below), updates which tracks are in Music.app, follows moved paths and then reloads the playlists too.

**Renamed files:** when you change a title or artist in TrackTab, Music.app renames the file in its media folder, sometimes only the next time the file is accessed. During the Music.app sync and at the start of the Rekordbox sync (“Refreshing Music.app paths”), TrackTab reads the Music library, finds files renamed this way and corrects their paths in TrackTab and Rekordbox. If Rekordbox is running, the corrections are queued and transferred with “Write to Rekordbox …”.

There is nothing to choose: every sync first looks for two kinds of entries to clean up. Only what you leave ticked in the preview is removed:

- **Remove entries without a file** — entries whose file no longer exists (shown with an exclamation mark in Music.app). Only the entry is removed.
- **Remove duplicate entries** — several entries pointing to the same file. The entry in the most playlists is kept, then the one with the most plays, then the oldest. The file stays. If a duplicate entry is in a playlist the kept one is missing from, it is locked, because it would otherwise disappear from that playlist.

Checking the library takes about half a minute. A preview then lists everything found so you can untick entries; nothing changes until “Remove from Music.app”.

![Preview for cleaning up Music.app](docs/053-music-aufraeumen.png)

When you move a track to the Trash in TrackTab, TrackTab also removes it from Music.app. If it cannot find it there, for example because Music.app never picked up a title changed in TrackTab, a notice appears. “Remove entries without a file” cleans up such an entry later. If Music.app does not respond, it may be waiting for you to answer a question. An album folder that becomes empty is left in place; “Orphaned folders” in the settings cleans it up.

 > [!tip]
> If the “Music” branch is missing, first select the Music App under **Settings → Music.app**.

## The media player

A fixed player is docked at the bottom of the screen — it is always visible in every view, even without playback running. It shows cover, title, artist and rating of the current track (click a star to rate it) as well as:

- **Play/Pause, Previous/Next track** — also controllable via the space bar or the arrow keys ←/→. A long title that is cut off scrolls through calmly on hover.
- **Shuffle** — plays the whole list you started playback from in random order; every title comes up exactly once. If nothing is playing yet, a click on it immediately starts a random track from the currently filtered view. When shuffling, TrackTab makes sure that two versions of the same song (same artist, same title core, e.g. “Replay” and “Replay (Remix)”) don’t come shortly after each other, and avoids the same artist twice in a row where possible. Turning it on during playback shuffles everything not yet played; turning it off continues in list order after the current title. Titles queued by hand stay untouched.
- **Repeat track** — the current track starts again after it ends instead of jumping to the next.
- **Repeat list** — after the last track of the list it starts again from the beginning (reshuffled when Shuffle is on). Without it, playback stops at the end of the list.

In the **Player view**, a click on a row or its Play button immediately plays this track and then the **whole** currently shown list — in order from this row or, with Shuffle, mixed. Later changes to search/filter no longer affect a running playback; if you add titles to or remove titles from the playing playlist, the queue follows. If you play a track in another list, that list replaces the previous one — titles queued by hand are kept and still come first.

In the **Edit view**, a row click only expands the waveform (see “Listening with the waveform” further below) without starting playback — that only happens there with a click on the Play button to the left of the waveform or on the ▶ icon in the Open column. From then on the same media player runs as in the Player view, including the automatic queue.

Every row in Edit and Player has three buttons in a row:

- **Play** (▶) — plays the whole list from this row as described above (in the Edit view the waveform expands as well).
- **Play next** — queues the track directly behind the one currently playing, so it is guaranteed to be next, without interrupting the running playback.
- **Add to queue** (lines-plus icon, the same as on the Queue button) — appends the track to the end of the queue.

You can also drag tracks from the table onto the **Queue** button at the bottom right; they then land at the end of the queue (with a multi-selection, the whole selection). Both add buttons can be clicked on the same track as often as you like — every click queues it again, even if it is already playing or has just been played. Titles queued by hand always come before the rest of the list and are never shuffled. If several rows are selected via checkbox, the same “Add” button appears in the bulk bar for all selected tracks at once, next to your favorite lists.

The “Queue” button opens a popup with two tabs:

- **Queue** — the current track (highlighted), below it **Queued next** (added by hand) and **Next from “list”** (the rest of the playing list). At first 25 titles are shown, more appear as you scroll or via “+ … more”. Tracks can be rearranged within their section by drag & drop, removed with the ✕ or played directly with a click.

  ![Queue popup](docs/012-warteschlange.png)

  *The queue popup.*
- **Recently played** — your listening history, newest entry first; the last 200 titles are kept, older ones drop off at the end. A click on an entry plays it again; the track that was playing moves back to the start of the queue instead of being lost. Individual entries cannot be removed here, only everything via “Clear”.

“Clear” at the top of the popup empties queue and history completely. Both survive a page reload (at the paused position, without starting to play on their own) — the **Previous track** key (also via the ← arrow key) draws on exactly this history.

To the right of the progress bar sits a volume slider with its own mute button — both are coupled (muting pulls the slider to 0 and back, the slider all the way left also mutes) and are remembered across a reload.

## The sidebar

On the left is the list tree. Its width is adjustable — grab the edge between the bar and the table and drag it. The width is saved. The tree is the same in all three views, and the chosen list stays selected when you switch.

![The three root branches of the list tree](docs/021-playlisten-baum.png)

*The three root branches of the list tree: TrackTab, Music App, Rekordbox.*

There are three areas:

**📁 TrackTab** — your own database. At the very top the fixed lists:
**All**, **Recently added** (all tracks, sorted by “Added” when opened, newest first), **Hidden**, **File missing**, **Genre**, **Album**, **Artist**, **Tags** and your **favorite lists**. Below that the fixed folder **Review lists** with one list per status, each with a dot in its status colour: ● OK (green), ● Suspicious (orange), ● Fake (red), ● Unclear (grey), ● Manually corrected (blue) — the same colours as the status badges in the table. Also in the “Review lists” folder: **Duplicates** and **Issues** (metadata problems instead of audio quality, see [Issues (metadata problems)](#issues-metadata-problems) further below).

 TrackTab brings these lists itself. They behave as far as possible like your own: you can move them, also into a folder and back out. Name and icon stay fixed, and they cannot be deleted. For All, Genre, Album, Duplicates etc. you change the colour via “…” → **Edit**; the status lists (OK, Fake …) keep their status colour. You can rename and recolour the **Review lists** folder and put your own playlists into it. Below are the playlists, folders and smart playlists that you create yourself.

**🎵 Music App** and **🎛 Rekordbox** — the playlists of these two programs. An expanded branch loads its lists by itself (also at start), a collapsed one stays closed until you open it. You edit normal playlists and folders right here, via “…” on the entry:
- On the branch itself and on a folder: **New playlist**, **New folder**, in Rekordbox also **New smart playlist**.
- On a smart playlist in Rekordbox: **Edit rules …**, see [Smart playlists in Rekordbox](#rekordbox-smart).
- On every playlist and every folder: **Edit** (the same dialog as for your own lists: name, icon and colour; folders only name and colour. The name is changed in the app, icon and colour are stored in TrackTab only), **Delete** (with confirmation; a folder goes together with all playlists in it, the tracks stay in the collection or library).
- **Duplicate** on a playlist: the copy, marked “(copy)”, sits right behind the original and contains the same tracks in the same order. In Rekordbox this also works with smart playlists, the copy then gets the same rules. Afterwards you drag it to the place you want in the tree. The smart playlists of Music.app cannot be duplicated.
- **Duplicate with contents** on a folder in Rekordbox: copies the folder including all subfolders, playlists and smart playlists, in the same order and with the same tracks. You always get the whole copy or none at all. If Rekordbox is open, the copy is queued: you can already look at it in the tree, but you can only change what is inside once it has been transferred. Folders in Music.app cannot be duplicated.
- On a Rekordbox playlist additionally **Sync with TrackTab …** (see below).
- Add tracks by drag & drop onto the playlist, remove via the bar for selected tracks.
- Move playlists and folders by drag & drop in the tree: into a folder (middle of the folder) or before/after (top/bottom edge of an entry), onto the branch itself = top level. Only within the same program. Music.app sorts playlists alphabetically itself, so only the folder counts there; Music.app cannot be remote-controlled to move something back to the top level, that is only possible in Music itself.
- **Rekordbox works in the background:** you can carry on right away, so drag more tracks, or create, duplicate and move playlists. Every change shows in the tree at once and is written one after the other. A playlist you have just created takes tracks immediately. The number next to “Rekordbox” shows how many changes are still open, the affected playlists pulse slightly. Only close TrackTab once the number has disappeared; otherwise it asks first, because open changes are lost. If you start Rekordbox in between, TrackTab queues the rest.
- With Music.app the branch is greyed out and locked while a change is running.

<a id="rekordbox-open"></a>
**Rekordbox is open:** the Rekordbox icon in the tree then carries a yellow dot, **open** is shown next to it, and TrackTab writes nothing to Rekordbox. The same applies while only the background service “rekordboxAgent” is running (menu bar icon → Quit).

| | Rekordbox closed | Rekordbox open |
|---|---|---|
| Drag tracks into playlists | at once | queued |
| Create, duplicate, move, rename playlists | at once | queued |
| Delete, remove tracks, reorder | at once | locked |
| Add to Rekordbox, Rekordbox update, Sync with TrackTab | at once | locked |
| View playlists, load data from Rekordbox | yes | yes |

- Locked buttons and menu entries carry a small lock. Hover over them or click them and TrackTab tells you what they are waiting for. Once Rekordbox is closed, the locks disappear by themselves after a few seconds.
- Queued changes show in the tree at once and carry a small clock. The number next to “Rekordbox” says how many are waiting. They are kept even if you quit TrackTab.
- **They are only transferred when you start it:** quit Rekordbox, click the number (or “…” → **Write to Rekordbox …**) and choose **Write**. TrackTab reminds you after Rekordbox closes, but never starts by itself.
- Before each change TrackTab checks whether it still fits: tracks that are in the playlist by now are skipped. If a playlist no longer exists, the change is dropped along with everything that depends on it, and TrackTab tells you. Tracks that Rekordbox rejects stay queued. If a change cannot be transferred right now, for example because a drive is missing, the others still go through; only what builds on it waits.
- If you start Rekordbox during the transfer, TrackTab stops. What is finished is in Rekordbox, the rest stays queued.
- While something is waiting, new changes join the end of the list even if Rekordbox is closed, so that the order stays right. Deleting works again once you have transferred or discarded the changes.

Smart playlists carry a lock: their content is calculated in the respective program. For Rekordbox you can also change the rules in TrackTab, for Music.app only there. TrackTab only writes to Rekordbox when it is closed (a backup is created automatically beforehand). If it is open, playlist changes are queued. Music.app cannot be remote-controlled to reorder, so you only change the order in Rekordbox playlists. If a track appears several times in a Music playlist, “Remove” takes out all of its entries.

A click on the header of an area (TrackTab, Music App, Rekordbox) shows or hides it. On hover, “Hide” or “Show” appears at the right; a hidden area is slightly dimmed.

Each branch only appears if the respective program is chosen in the settings — without it the branch is left out entirely. The two branches themselves can be moved in the tree like your own lists, but TrackTab always stays in first place.

> [!tip]
> Should an error message occur or data in the connected tools have changed, the data can be reloaded at any time. To do so, click “…” on the program’s branch and choose **Reload playlists**.


The **Duplicates** list shows tracks that exist twice — either as an exact copy (even with different tags: the same audio counts, the group header then says “Same audio, different tags”) or as the same song in different quality (e.g. once as MP3, once as FLAC). The same song means the same artist and title with at most 3 seconds difference in length, so the same song on a single and on a compilation is found too. Small differences in spelling do not count: “Rather Be (feat. Jess Glynne)” and “Rather Be feat. Jess Glynne”, “Jubel [Radio Edit]” and “Jubel (Radio Edit)”, “How Long - Throttle Remix” and “How Long (Throttle Remix)”, “Bengang” and “Bengang (Original Mix)” or “LMFAO feat. Lil Jon” and “LMFAO” count as equal. The same applies when a guest is named once in the title and once in the artist (“Disclosure” – “Latch [feat. Sam Smith]” and “Disclosure & Sam Smith” – “Latch”) or only on one of the copies. Different remixes stay different, and so does a radio edit next to an extended version (usually clearly different length). Every group is a card: at the top artist and title, below it what the copies differ in (“Differences: album, genre …” or “Exactly the same file, just in a different place”). In the rows, cells with differing values are highlighted yellow; which columns are visible is determined by the column view as everywhere.

**Keep:** The “Keep” column right after the selection checkbox (the same in all three views) marks the copies that should stay (green tick, row tinted green). The best copy is preselected: an existing file before a missing one, then the actually higher quality (lossless before lossy; a file recognised as fake or suspicious counts with its measured instead of its declared bitrate), then more metadata (cover, genre, BPM, key, year, album, album artist, composer, track number, comment), already in Rekordbox or Music.app and lastly the larger file. It is always at the top of the group. You can keep any number of copies, at least one must remain. **Rest to Trash** and **Not a duplicate** are always on the right in the group header. “Rest to Trash” moves all copies without a tick to the Trash after a confirmation. When you move a file to the Trash (here or via the trash icon of a row), the track also disappears from the Music.app library and, if Rekordbox is set up, from the Rekordbox collection. If Rekordbox is open at that moment, TrackTab queues the removal; “Write to Rekordbox” (menu on the “Rekordbox” branch) carries it out.

**Open / Not a duplicate tabs:** At the top of the list, two tabs separate the open groups from those you confirmed with **Not a duplicate**. Confirmed groups are collapsed, a click on the header expands them, **Check again** brings them back to the open ones. If a new copy is added to a confirmed group, it automatically appears among the open ones again.

![List of found duplicates](docs/014-duplikate.png)

*The Duplicates list.*

## Playlists and folders

Via “…” on the **TrackTab** header you create: **New playlist**, **New smart playlist** (see below), **New playlist generator** and **New folder**; **Import M3U** is there too. This is the same structure as for Music App and Rekordbox.

When creating, you choose name, icon and colour. Without a colour, the list gets a light grey square. Folders have no icon of their own, for them you only choose the background colour.

**Right-click:** On a track in the table or a list in the tree, the same menu as via “…” opens right at the mouse. Folders may contain folders. A click on a folder expands or collapses it, the folder icon showing open or closed. Fine lines on the left show how deeply a list is nested.

![Dialog for creating a new playlist](docs/015-neue-plalist.png)

*Creating a new playlist.*

**Putting tracks in** works in three ways: drag rows from the table into the playlist (if the dragged row is part of your selection, the whole selection comes along), via “Add to playlist …” in the row menu, or via the same button in the bulk bar when several rows are selected.

**Order of tracks:** Within a playlist you drag rows into place. This also works while a column sort is active — when you drop, the view switches back to your order so you can see the result. If you then click a column header again, the view sorts like everywhere else; the order you laid down stays saved and returns as soon as you open the list again.

**Order in the tree:** Everything under TrackTab can be dragged and rearranged — the fixed views at the top, the “Review lists” folder and the lists in it just like your own. If you drop on the upper or lower half of an entry, the dragged one lands before or after it; on the middle of a folder, it lands inside.

**Undo:** Above the table is the header of the open playlist with ↩ and ↪. They undo and redo adding, removing and reordering — also via Cmd+Z and Cmd+Shift+Z. The history applies to the running session; after a scan or a reload it starts anew.

Via the **⋯** menu on every list, in three groups separated by lines: what concerns the list itself (Edit with name, icon and colour; for smart playlists Edit rules; Duplicate) — what happens with its content (To queue, Export playlist) — and Delete. Delete only removes the list — the tracks themselves stay untouched. With a folder its content disappears too, the confirmation says so.

**Copying folders:** **Duplicate with contents** in the ⋯ menu of a folder creates a copy including all subfolders, playlists, smart playlists, generators and their tracks. If a smart playlist or a generator refers to a playlist in the same folder, the copy uses the copied playlist. Links to Music.app and Rekordbox, favorite-playlist marks, locks and column views are not carried over. Music files are not copied.

## Favorite playlists

Up to four of your own playlists can be marked as a favorite list — for example “Buy new”, “In cart” or “To show”. This is done in the playlist’s edit dialog (right-click → “Edit”): there is a checkbox “Use as a favorite list”, in addition to the playlist’s name, icon and colour. Each row then carries a coloured icon square per marked playlist; a click adds the track, another click removes it again. A track can be in several favorite lists at the same time. Unlike hiding, favorited tracks stay visible everywhere, also in the export — favoriting is a pure label, not a filter.

![Favorite playlists](docs/024-merklisten-playlisten.png)
*Up to four of your own playlists can be marked as a favorite list.*

![Favorite playlists](docs/023-merklisten-feature.png)
*The favorite lists are shown per track and in the multi-selection.*

## Smart playlists

A smart playlist has no fixed content but rules. In the rule editor you decide whether **all** or **any** rules must be met, and build the rows with **+** and **−**. Comparisons show their symbol in brackets, e.g. “does not equal (≠)” or “less than (<)”. The value field depends on the chosen field: for “Status” you get the verdicts to choose from, for “BPM” a number field, for “Key” the 24 keys in your chosen notation (the rule stays valid even after switching the notation), for “Energy” the levels 1–10 (is, is not, at least, at most — the rounded level from the Energy column is compared), for “Tags” all moods and own tags that occur in your library (has / has not), for “In Music.app”, “In Rekordbox”, “Cover” and “Tempo change” yes/no (the same rules as the `/Cover`, `/HotCues` and `/TempoChange` switches of the search), for “Hot cues” and “Memory cues” is yes/no or more than / fewer than / exactly a number (memory cues include memory loops; your cues from the DJ view take precedence over those from Rekordbox), for “Playlist” all your lists in the tree (is in / is not in). With that you build e.g. “Genre is House and Playlist is not in Friday set”. Favorite lists, other smart playlists and folders (= everything in the lists below) can also be chosen. The field list is sorted alphabetically.

![Rule editor of a smart playlist](docs/007-playlist-smart-regeln.png)

*Editing the rules of a smart playlist.*

In the footer you switch on “Limit to” and limit the list to a number of items, a playing time or a storage size — selected by most recently added or random. Below the dialog it shows continuously how many tracks the rules currently match.

It is calculated when the program starts and every time you click the list in the tree — not continuously in the background.

## Playlist generator

The playlist generator builds you a set along an **energy curve**. You create it via “…” on the **TrackTab** header → **New playlist generator**. It then appears like a playlist in the tree. Each generator remembers its settings and tracks, so you can create several, for example “Warm-up Friday” and “Peak”.

The generator itself is only available in the **Edit** view. In **DJ** and **Player** it shows its tracks like a regular playlist in slot order, with “Generator playlist” next to its name.

If you select a generator in “Edit”, you see instead of the table:

- **Settings** (collapsible):
  - **Track pool:** which tracks the generator chooses from. You write it like a search in the search bar, e.g. `/Genre House /BPM 120-128 /Add 30d` (see [Searching and filtering](#searching-and-filtering)). Via **Advanced** you unfold the same parameters as input fields. Hidden tracks stay out by default (`/No /Hidden`, under **Hidden** it says “no”) — with “any” they count too, with “yes” the generator only picks from them. Below it shows how many tracks are currently in the pool and how many have been analysed.
  - **Source:** the whole library or one of your own playlists. The fixed review lists (OK, Fake …) are deliberately not offered here; for that there is `/Status` in the track pool.
  - **Transitions** and **Mood** (see below).
- **Transitions:** rules relative to the previous track.
  - **BPM** (select field): ±0, ±3, ±5, ±7 or any. With **Tempo**, “½ · 2×” counts half or double tempo as matching (e.g. 87 ↔ 174 BPM), “Off” switches that off. For tracks with a tempo change, the tempo at the respective end counts: a transition track 100 → 128 fits behind a 100 and before a 128. The change is recognised from the beat grid or from the title or file name (as with `/TempoChange` in the search); the BPM column of the slot then shows “100→128”.
  - **Key relative to previous track** (on the Camelot wheel). Below the field you see which keys are allowed after 8A:
    - **Any:** all keys.
    - **Similar keys:** up to two steps, plus the A↔B switch with at most one step (after 8A: 6A to 10A and 7B to 9B).
    - **Safe matches only:** same key, one step further or the A↔B switch (after 8A: 7A, 8A, 9A and 8B).
    - **Harmonic Mixing (with jumps):** the safe matches, plus occasional jumps: **Energy Boost +2** (8A → 10A) and **Dramatic change −5**, the same as +7 on the wheel (8A → 3A), mainly when the energy curve rises; rarely **Surprise −3** (8A → 5A). There are at least four safe transitions between two jumps. They only move closer together when no other track fits. Each jump is marked with a blue note in the slot list.
- **Mood:** dials for moods such as Dark, Deep, Groovy, Melodic, Euphoric and Aggressive. You add more via **+ Dial** below the dials; a dial disappears via the × below it.
  - Dragging vertically adjusts: up “more”, down “less” or “avoid”. Double-click resets.
  - **Tendency** only weights the dials.
  - **Must match** only takes tracks in which every turned-up mood was detected (and none that was turned down).
  - **Cohesion** keeps consecutive tracks stylistically together: the further it is turned up, the more similar the style (the detected Discogs styles) must be to that of the previous track. Turned down, style plays no role.

  ![Playlist generator: settings](docs/036-playlist-builder.png)

  *Generator settings: track pool, transitions and mood dials.*
- **Progression** (own panel together with the energy curve): a template (Balanced, Warm-up, Energy build, Peak time, Wave, Cool-down) or one of your **own curves**, plus the number of **slots**. You set the slot count with **−** and **+** or by typing. Or you enter under **Target time (min)** how long the set should last: **Fill** and **Reroll** then work out the slot count themselves and give you about 10% more play time, so you have a choice while playing (so about 1 h 06 for 60 minutes). Locked tracks stay, and with Fill so does everything already filled. If there are not enough matching tracks, a notice tells you. If you change the slot count by hand, the target time no longer applies. On the right there are small boxes: **Filled** (slots with a track), **Target** (only with a target time: the target time plus 10%) and the estimated play time of the set. **Full time** counts each track from the end of the intro to the start of the outro (intro and outro overlap the neighbouring track when mixing anyway), **Half time** assumes half a track per slot – the average of “intro end to the breakdown after the first drop” and “that breakdown to the outro start”. It is based on the tracks' phrases (see DJ view). Tracks without phrases count with their full length; the tooltip tells you how many there are. With the save icon you store the current curve under a name. It is then available in every generator under “Own curves” and adapts to the slot count there. The same name overwrites, the trash can next to it deletes a chosen own curve.
- **Energy curve:** each point is a slot, on the left is the E1–E10 scale, at the bottom the slot number. A click in the column of a slot sets its target energy exactly to the clicked level — so you can e.g. put slot 1 at E2, slot 2 at E4 and slot 3 at E6 and then let **Fill** run. If you hold the mouse button and drag across several slots, you draw the curve in one stroke. The template is then called “Own curve”. The light-blue dots show the actual energy of the inserted tracks.
- **Slots:** the tracks in their order.
  - Every filled slot shows the track’s waveform, coloured as set under ⚙ Settings → Appearance and search → “Waveform colour in Edit and Player”, with the hot cues and memory cues as in Edit and Player (your edits from the DJ view before Rekordbox) and below it a thin bar with TrackTab’s phrases in their fixed colours. A click in it jumps to that spot; if the slot is playing, you see the progress there.
  - A click plays, the following slots go into the queue. You reorder by dragging. A slot can also be dragged onto another playlist in the tree.
  - The **lock** locks a track: it stays in place on re-roll.
  - For each slot you can **refill**, choose from **alternatives**, take the track out or delete the slot.
  - If a transition violates your rules (e.g. after reordering), a red note such as “−34 BPM · key clash” appears in between.

  ![Playlist generator: energy curve and slots](docs/037-playlist-builder-output.png)

  *Generator with energy curve and filled slots, warning notes at transitions and a lock icon per slot.*

The bar with the buttons sits between the energy curve and the slots. It always stays visible while scrolling: at the bottom while you work on the settings, at the top while you go through the slots. **Fill** only fills the empty slots (with a target time it also adjusts their number), **Re-roll** refills all unlocked slots, and **Clear** empties them. Via **Export playlist** you export the set (M3U8). **Save as playlist** creates a normal playlist with the current assignment; it no longer changes with the generator afterwards. The “…” menu on the tree entry also holds Queue and Duplicate.

The generator only uses tracks with a genre/mood analysis, because it needs their energy and mood. Below the track pool it shows how many tracks have been analysed. If many are still missing, you start a scan with the “Genre, mood & energy” option via “Scan library” (see [Genre, mood and energy](#genre-mood-and-energy)). If a slot cannot be filled with your rules, the generator relaxes first the key rule, then the BPM rule for that one slot and marks the transition.

## Playlists from other apps

If you expand **Music App** or **Rekordbox**, TrackTab reads their playlist tree. A click on a list shows its tracks in exactly the order that applies there.

Tracks for which TrackTab has no file still appear at their place in the list — dimmed and with a note: **no local file** (an Apple Music track from the cloud) or **not in TrackTab** (a file outside the scanned folders). That way the order stays traceable instead of gaps appearing. These rows do not count anywhere and cannot be played or edited. If Music only keeps one of your own tracks as a cloud entry (this happens e.g. when you add it to a playlist on the iPhone), TrackTab still recognises it by title, artist and file size and shows it as a normal track.

**Dragging tracks into a Rekordbox playlist via drag & drop:** Drag one or more tracks from the table onto a normal Rekordbox playlist in the tree. If **Rekordbox is closed**, TrackTab writes them directly into Rekordbox’s database (a backup is created automatically beforehand). If it is open, TrackTab queues the tracks, see [Rekordbox is open](#rekordbox-open). Folders and smart playlists are no target. Tracks already in this playlist are skipped, and TrackTab tells you how many there were. Whether a track is already in the Rekordbox collection or in other playlists does not matter.

What comes along: tracks Rekordbox does not know yet bring TrackTab’s beat grid, phrases and cues with them, as with the **Add to Rekordbox** button in the DJ view. They are always added to the Rekordbox collection as well. Tracks Rekordbox already knows are only entered into the playlist. Nothing else about them changes except their My Tags, if you have switched on transferring them (see [Genre, mood and energy](#genre-mood-and-energy)).

If you also want to transfer beat grid, phrases and cues of existing tracks, choose **Sync with TrackTab …** in the “…” menu of the Rekordbox playlist. A list of its tracks opens: ticked ones get TrackTab’s version (like **Rekordbox update**), the others stay as they are. Preticked are the tracks where TrackTab has something different from Rekordbox (red Rekordbox column). **All**, **None** and **Only differing** set the ticks at once, **Cancel** writes nothing.

Afterwards TrackTab reports what happened. **Red** always means: the track is not in the playlist, “Details” gives the reason. **Yellow** means: the track is in the playlist, but beat grid, phrases or My Tags did not come along completely.

**Linking playlists:** Via “…” → **Link …** on one of your own playlists or smart playlists you choose one playlist each in Music.app and Rekordbox: a click on the field opens the program’s playlist tree, where you choose the playlist, “not linked” or “Create new playlist” (same name as in TrackTab). Playlists that are already linked to another list are greyed out there. After that all hold the same content: what you add or remove in one of them applies everywhere at the next sync. TrackTab determines the order (adopted in Rekordbox, Music.app does not reorder). It syncs when the list is opened, shortly after every change to it, at start and via **Sync now** in the list header; that is also where it shows when it was last synced. A chain icon in the tree shows linked lists, a dot on it means “pending” (Rekordbox was running, it is caught up at the next sync) or “problem”.
- TrackTab’s smart playlists fill the linked playlists in one direction only. Changes there are overwritten. That way you get a “smart” list with TrackTab rules in Music.app.
- If tracks are missing in the Music library, TrackTab asks whether they should be imported.
- If many tracks would be removed at once or a program suddenly returns an empty list, TrackTab asks beforehand.
- Titles TrackTab does not know (e.g. Apple Music titles without a file) stay untouched in Music and Rekordbox.

**Dragging tracks into a Music playlist:** as with Rekordbox. Tracks that are not yet in the Music library are imported by TrackTab first after a confirmation.

**Editing Rekordbox playlists:** In an open Rekordbox playlist (not a smart playlist) there are two commands in the “…” menu of a row and in the bar for selected tracks:

- **Remove from Rekordbox playlist** — only takes the entry out of this playlist. The track stays in the Rekordbox collection and in all other playlists.
- **Remove from Rekordbox** — works like Rekordbox’s own “Remove from Collection”: the track disappears from all Rekordbox playlists, cues and history are dropped. The audio file stays. TrackTab asks beforehand and shows how many playlist entries are affected. This command is also available in all other lists for tracks with a Rekordbox tick. TrackTab also clears its own state for this track: the beat grid, phrases and cues taken over from Rekordbox as well as the cover folder (ends up in the backup with the analysis). Your edits from the DJ view and TrackTab’s own analysis remain.

**Changing the order:** Drag rows within a Rekordbox playlist to a new position — the new order is adopted in Rekordbox. The **“#”** column shows the position in the playlist (also in own and Music App playlists). If you sort the table by another column, e.g. by title, that only changes the view; the numbers in “#” stay the real order. A click on “#” (or the third click on another column) restores the playlist order.

For all three actions: **Rekordbox must be closed**, as must the background service “rekordboxAgent” (menu bar icon). Before every action TrackTab creates a full backup of the Rekordbox library, for a bulk action across many tracks once for the whole action (`backup/rekordbox/`, openable via ⚙ Settings → Rekordbox → “Open Rekordbox backup folder”); when removing from the collection, the track’s Rekordbox analysis (beat grid, waveform) also moves there, so everything can be restored completely.

<a id="rekordbox-smart"></a>
**Smart playlists in Rekordbox:** via “…” on the Rekordbox branch or on a folder, **New smart playlist** creates a playlist whose content Rekordbox itself works out from rules. **Edit rules …** changes the rules of an existing one. The dialog is the same as for your own smart playlists, but it shows all rules in one alphabetical list. Locked ones are greyed out, with the reason in brackets:
- **Available:** title, artist, album, album artist, composer, genre, comment, year, duration, key, added, released, date created, original artist, mix name, remixer, label, file name, BPM (with up to two decimals), rating, color, plays Rekordbox and My Tag. “Added” means the date in Rekordbox. Keys are shown the way Rekordbox writes them. Rekordbox compares rating and color with its own data: stars from TrackTab only count once they have been [written to Rekordbox](#rating-and-plays).
- **Locked, “unknown to Rekordbox”:** status, cutoff, energy, loudness, hot cues, playlist, plays TrackTab and the other rules only TrackTab knows. Rekordbox has no limit either. If you need them anyway, create the smart playlist in TrackTab and link it to a Rekordbox playlist (see “Linking playlists”).

![Rules of a Rekordbox smart playlist](docs/059-rekordbox-smart-regeln.png)

*Editing the rules of a Rekordbox smart playlist in TrackTab.*

Rules from Rekordbox that TrackTab cannot edit are listed with a lock and stay unchanged when you save. TrackTab calculates the number of matches in the dialog itself, what counts is what Rekordbox shows. It cannot do so for mix name and date created: such playlists appear without a count and without content, in Rekordbox they work normally. If Rekordbox is open, the change is queued. If the rules have been changed there in the meantime, TrackTab does not overwrite them but tells you.

Some Rekordbox smart playlists use time rules that only Rekordbox itself can evaluate. They appear in the tree, but their content stays empty — TrackTab says so when opening.

![Playlists from other apps](docs/025-fremde-playlisten.png)

*E.g. Apple Music cloud files are shown in the playlist and marked with “no local file”.*


## Searching and filtering

By default the search field above the table searches artist, title, album and path — and does so tolerating typos (how much, you set under “⚙ Settings → Appearance and search”). But it can do a lot more. The **ⓘ Search help** button lists all parameters with examples at any time.

![Search with parameters](docs/016-suchparameter.png)

*Search with parameters.*

![Advanced search](docs/016-2-erweiterte-suche.png)

*“Advanced”: all parameters as input fields, grouped into Track, Mix, File and review, and State.*

**Everything standing side by side must match (AND).**

| You type | Result |
|---|---|
| `guetta memories` | both words must occur |
| `"radio edit"` | exactly this phrase (quotation marks = literal, no typo tolerance) |
| `/Genre House` | search in the genre only |
| `/Genre "Deep House"` | multi-word values go in quotation marks |
| `/Genre (House OR Dance)` | either one is enough |
| `/Genre House /BPM 124-128` | both together |
| `/Album =Pop` | **exact**: only the album “Pop”, not “King of Pop” (case-insensitive) |
| `/Album ="Pop Hits"` | exact, multi-word |
| `/Album (=Pop OR =Rock)` | one of the two exactly |
| `/Album =` or `/Album =""` | field is **empty** — works equally for `/Genre`, `/Year`, `/BPM`, `/Composer` … |
| `/Label Spinnin` · `/Remixer SGT` | label or remixer |
| `/Origin Beatport` · `/Origin =""` | where the track comes from; `=""` finds tracks without an entry |
| `/Rating 5` · `/Rating >=4` · `/Rating 0` | stars; `0` finds tracks without a rating |
| `/Plays 0` · `/PlaysTrackTab >5` | how often played in Rekordbox or in TrackTab |
| `/Played <2025` · `/Played >2026` | last played in Rekordbox, with a date as for `/Add` |
| `/Key 8A` · `/Key Am` · `/Key 8` | key in **any** notation (Camelot, Open Key, note names); a plain number matches minor and major of that position (`8` → 8A and 8B) |
| `/Cover` · `/No /Cover` | only tracks with or without embedded cover |
| `/Music` · `/No /Music` | only tracks that are in the Music.app library or not |
| `/Rekordbox` · `/No /Rekordbox` | only tracks that are in Rekordbox or not |
| `/HotCues` · `/No /HotCues` | only tracks with at least one hot cue or without. What counts is what TrackTab shows in the DJ view: own cues (DJ editor, Auto Cue) before those from Rekordbox; if “Show beat grid & phrases from” is set to “TrackTab only”, only the own ones count. `/Rekordbox /No /HotCues` finds tracks that still need cues |
| `/TempoChange` · `/No /TempoChange` | only tracks with a tempo change or all others. This includes a track with a tempo change in the beat grid (once it has been open in the DJ editor) and every one whose title or file name contains “Transition” (also “Trans”, “Transistion”) or a tempo sequence such as “100-128”, “(128 - 80 BPM)” or “126 To 70 BPM”. Also available as a switch in the advanced search under “Mix” and in the track pool of the playlist generator |
| `/No Acapella` | excludes “Acapella” |
| `/No /Genre (Acapella OR Instrumental)` | excludes both genres |

**Important with several words:** a parameter only ever takes the *next* element. So `/Genre Deep House` searches the genre for “Deep” and additionally everywhere for “House” — usually `/Genre "Deep House"` is what is meant. When you pick a suggestion from the list, TrackTab adds the quotation marks by itself.

The same goes for **`/No`**: it only negates what directly follows. `/No Acapella "David Guetta"` searches for “David Guetta” and excludes “Acapella” in the process.

**Numbers and dates** understand comparisons and ranges: `/BPM >128`, `/BPM >=128`, `/Year 2020-2024`, `/Duration >10:00`, `/Declared >256`, `/Confidence 0.6-0.9`, `/Add >2026`. Spaces around `>` or `-` don’t matter (`/Duration > 10:00`, `/BPM 120 - 128`), decimals work with a point or a comma. A whole BPM number covers up to the next one: `/BPM 124` also finds 124.5. Write durations as `mm:ss` – a number without a colon is seconds (`/Duration >600` = over 10 minutes). Dates work as `20.06.2026`, `20-06-2026` or `2026-06-20`, as a year (`/Add 2026`) or as a range (`/Add 2025-2026`). For “recently added” there is `/Add 30d` (within the last 30 days), `/Add >30d` shows everything older.

**Hidden tracks** you reach with `/Hidden` — the parameter needs no value. Conversely `/No /Hidden` hides them in every list. And `/Status` narrows to a review result (`/Status Fake`, `/Status susp`, `/No /Status OK`); as soon as you have typed `/Status`, all possible values appear for selection.

**Search bar:** recognised parameters and default filters appear as badges right in the search field, with the number of hits next to them on the right. Filtering happens while typing. As soon as you type `/` at the start of the field, a badge with a dashed border opens and you keep typing right inside it: first the parameter (`/Dur` – the suggestions help); after a space or picking a suggestion the badge shows the recognised name (`Duration:`) and you type the value in the badge, the field shows examples. A value of several words counts as a whole (`/Artist David Guetta` searches for “David Guetta”, no quotes needed); only another `/parameter` starts a new badge. Enter applies the value, the badge is finished and you can type the next term. An unknown parameter turns the badge red. A badge with a path shows only the file name (“…/File.mp3”); the full path is in the tooltip. `/No` stays in the badge (“Not”) until the actual parameter follows; switches without a value like `/Cover` become a finished badge right away. **Free text** opens a badge too (“Contains:”) as soon as you type a word. Everything in it is one search term in exactly this word order: “Contains: david guetta” finds “David Guetta” but not “Guetta … David”. To search for two words independently, make two badges (`david`, Enter, `guetta`); then both must occur, in any order. Typing a space and `/` in a text badge finishes the text and starts a parameter badge (`levels /Duration >3:00`). Pasted text is split up the same way. Enter, Esc or a click outside the field applies the open badge, × discards it, Backspace in an empty badge goes back one step (from the value to the parameter name); only a parameter badge with an unfinished name turns back into plain text with Esc (e.g. a pasted path). **Clicking a finished badge** opens it in place for editing, with the cursor where you clicked; clicking the parameter name (e.g. “Duration”) brings the name into the field to change it. Backspace in the empty field opens the badge before it, badge by badge. **With the arrow keys** you move character by character through all badges: left arrow at the start of the field jumps to the end of the badge before it, into the name first for a parameter badge; right arrow at the end jumps into the badge after it. Cmd+arrow jumps one whole badge per press. **Save icon** on a badge: the filter becomes a default search filter (like “Default search filters” in settings) and stays active, also after reloading; the badge switches to the colour of the default filters. The crossed-out save icon on a default filter removes it from the settings again, it stays in the current search as a normal badge. The × on a default filter still only hides it for this session. Saved badges can be edited too, by clicking or with the arrow keys; Enter, Esc or a click outside saves the change to the settings right away, in the same place. If you empty a saved badge or discard it with ×, it stays unchanged; only the crossed-out save icon removes it. If another window has changed the same filter in the meantime, your change is not saved; a yellow notice appears and the current state is loaded. A short summary of how badges work is also in the search help. Shift+left arrow selects badges from right to left, Cmd+A selects all, Delete removes the selected ones; the × on a badge takes the filter out. Next to the field are **Advanced**, the search help (i), **group by album** (record icon, coloured = on) and **Export** with CSV and playlist export. When grouping by album, compilations with all their artists and multi-disc albums with all their discs appear under one shared header. If you sort by a column at the same time, it orders the albums: each album appears where its first track would be. Sorted by “Added” (e.g. in “Recently added”), the album with the newest track comes first, complete. Within an album, tracks are ordered by disc and track number. If the track number is missing on all or only some tracks of a disc, TrackTab orders that disc by year (tracks without a year last) and, for the same year, alphabetically by title. The same order applies when sorting by the “Album” column and in the “Album” and “Artist” lists.

**Advanced search:** the **Advanced** button unfolds all parameters as input fields, arranged by groups: Track, Mix, File and review, State. Filled fields have a coloured outline. The fields write the same parameters into the search bar, and conversely typed parameters fill the fields. So you can mix both. The number on the button shows how many fields are currently filled; **Clear fields** takes all field parameters out again, your free search text stays. Exclusions with `/No` (except for the yes/no fields such as Cover) you keep writing directly into the search bar.

Every recognised parameter appears after Enter as a **chip** in the search field — a click on the × there takes exactly this part out of the search again. Chips in a different colour are default search filters from the settings: they always apply, but can be switched off here for the running session.

## Customising columns

Each column can be resized by dragging and moved in order (grab the heading and drag). A double-click on the edge at the right of the heading makes the column as wide as its widest currently shown entry, as in Excel. Via the column icon at the far right of the search bar you show or hide further information (in the DJ view it is locked, the column list is fixed there) — e.g. title, artist, cover, album, genre, year, BPM, key, “Format” (MP3, AAC, ALAC, FLAC, WAV, AIFF; ALAC and AAC are told apart even in `.m4a`), “Sample rate”, “File size” or “Last modified” (modification time of the file, also current after own tag and cover changes). These four columns are hidden at first in existing views. In the review lists (OK, Suspicious, Fake, Unclear, Manually corrected) “Status” cannot be deselected. In the menu the tick is locked there and marked with a lock. You can still move the column. A click on an image in the “Cover” column shows it large; with Cmd+← and Cmd+→ you page through the covers of the currently shown list there (the position is shown below, e.g. “3 of 120”).

![Column menu](docs/022-spalten-anbpassen.png)

*The column menu.*

**Saving a view.** `Save view` in the column menu stores the current arrangement — which columns are visible, in which order and how wide — under a name. If you enter a name that already exists, that view is overwritten; a new name creates a new one. The saved view is immediately applied to the currently open list. Up to 20 views are possible.

**The five standard views.** “Edit” and “Player” apply in their view to every list that gets nothing else. Out of the box, status, cover, artist and title come first there, followed by the measured values. “Review list” is assigned to the Review lists folder and thus applies to the status lists and duplicates. “Issues” (Issues, Cover, Title – Artist) applies to the Issues list, “Single check” to the single check. All five can be edited, but not deleted.

**Path.** The column “Title – Artist (Path)” shows the path starting at the library folder from the settings, preceded by “…” (e.g. “…/Music/Artist/Album/Title.mp3”). A click still copies the full path, and on hover it is in the tooltip. The column “Title – Artist (Format, Bitrate, Path, Folder)” shows title and artist in one cell, below it format and bitrate with buttons to copy the path and for the folder in Finder. The DJ view has a fixed column list and is exempt from this.

**Loading a view.** The select field at the top of the column menu determines which saved view the currently open list uses. The first entry (“None – …”) means: none of its own, the list takes what applies above it, i.e. the view of its folder or else the default of Edit or Player. Next to it it says which view that currently is and where it comes from. If a list has its own view, you reset it with this entry. A view of its own applies to this list in Edit **and** Player.

**Inheritance.** A view can also be assigned to a folder, or to the entries TrackTab, Music and Rekordbox at the very top of the tree (each via “…” → “Column view …”). It then applies to everything below it, until a list or a subfolder has a choice of its own. If nothing is assigned anywhere, the default of the view (Edit or Player) applies.

**Defaults.** At the top of the page *Settings → Column views* you choose which view applies in Edit and in the Player for lists without a choice of their own, which one the Review lists folder passes on and which one the single check uses.

**Editing in the settings.** Below that, under “Views”, you unfold a view with the arrow. The visible columns appear as small cards: dragging changes the order, the × on hover hides a column. Below are the hidden ones, a click shows them. You can also drag cards back and forth between the two areas. In views that apply in the review lists, “Status” carries a lock: moving yes, hiding no. On the right it shows how often the view is assigned (with names on hover). “New view” creates one, which starts with the columns of the Edit default. After “Save column views” or “Save” at the bottom of the dialog (both also take the defaults along), all lists that use the view adopt the change, also those that merely inherit it. Own views can also be renamed and deleted there. The trash can deletes immediately after a confirmation, without you having to save. A deleted view is gone for good. All lists and folders that used it are then set to “None” and take over again what applies above them.

**Column “Title – Artist (Format, Bitrate, Path, Folder)”.** Title and artist in one cell, below it format and bitrate with the buttons “Copy path” and “Show in Finder” — the same display as in the DJ view. It can be chosen in every view via the column icon; in the Player it is the default.

**Column view of the single check.** Under “Defaults” you choose which view the single check uses; the default is the view “Single check”. Its order, visibility and widths apply. Changes in the column menu of the single check change the chosen view itself, and thereby every list that uses it.

**Caution:** As long as a saved view is loaded, every tick, every drag on a column width and every move of a heading changes **this view** — and thereby every other list that also uses it.

**Setting per list or folder.** Every list and every folder in the tree on the left has the entry “Column view …” in its “…” menu (or via right-click). This also applies to the fixed lists, the playlists from Music and Rekordbox and the three entries at the very top. The dialog has exactly this one field. For the currently open list it also works via the column icon. Both ways change the same assignment.

## The button bar

Every row carries the same icons, always visible in the button bar:

| Icon | Action |
|---|---|
| ![Play](docs/icons/icon-play.png) | Play (also expands the waveform, see below) |
| ![Play next](docs/icons/icon-next.png) | Play next |
| ![Queue](docs/icons/icon-queue.png) | Add to queue |
| ![To playlist](docs/icons/icon-playlistadd.png) | Add to a playlist |
| ![Edit](docs/icons/icon-edit.png) | Edit metadata |
| ![More options](docs/icons/icon-more.png) | “More options”, arranged by groups: **Playlists** (remove from the open own, Rekordbox or Music playlist), **Rekordbox** (add to Rekordbox, load Rekordbox, Rekordbox update, remove from Rekordbox), **Analysis** (BPM & key, genre & mood, beat grid, phrases, beat grid & phrases, stems, re-analyse track), **Edit** (convert format, correct bitrate, rename file, align key notation), **Review** (correct, hide), **Info** ([history](#dj-view) of the track) and **Delete** (Trash) |



**Open**

| Icon | Action |
|---|---|
| ![Finder](docs/icons/icon-finder.png) | Show file in Finder |
| ![Music.app](docs/icons/icon-music.png) | Open in Music.app (only visible if the Music app is chosen in the settings) |
| ![Audio editor](docs/icons/icon-editor.png) | Open in the external audio editor (e.g. iZotope RX, for cross-checking in the spectrogram). Only shown if an editor is chosen in the settings. The editor’s own icon is shown. |
| ![DAW](docs/icons/icon-daw.png) | Open in the configured DAW (only visible if one is set). |
| ![Mixed In Key](docs/icons/icon-mik.png) | Open in Mixed In Key (only visible if one is set). |

**Search** (one icon per platform activated in the settings)

| Icon | Action |
|---|---|
| ![Beatport](docs/icons/icon-shop-beatport.png) | Search on Beatport |
| ![SoundCloud](docs/icons/icon-shop-soundcloud.png) | Search on SoundCloud |
| ![More platforms](docs/icons/icon-shop-generic.png) | More platforms (e.g. YouTube, DJ City, Zip DJ, ones you configured yourself) — the site’s favicon serves as the icon; if it cannot be loaded, the initial letter in the chosen colour |

**Favorites**

| Icon | Action |
|---|---|
| ![Favorite list](docs/icons/icon-favorite.png) | Add to / remove from a favorite list (icon + colour of each playlist marked as a favorite list) |

All actions can also be applied to a multi-selection (checkboxes on the left in every row) — the bulk bar shows the same icons for the whole selection at once. They are arranged in labelled groups: Queue, Playlists, Favorites, Rekordbox, Analysis, Edit, Review, Open, Export and Delete. If you hover over an icon, a hint names the action, for some with a short explanation below it. Load Rekordbox and Rekordbox update are available here just as in the DJ view, beat grid, phrases and both together as three icons of their own. In the Player the bar only has Queue, Playlists and Favorites, in the DJ view everything except the queue (but with Auto Cue), in the single checks only Analysis, Edit, Open and Remove. The selection is kept when you switch views.

![Bulk bar with multi-selection](docs/004-mehrfach-bearbeiten.png)

*Bulk bar with multi-selection.*

A dedicated icon in the bulk bar (file with a down arrow) exports the selection as a ZIP archive. The same is available as “ZIP export” in the **Export** menu of the header: without a selection it takes, like CSV and playlist, all tracks of the currently filtered view (the dialog shows the number and total size). The download starts right away; a notice at the bottom shows how many files have been packed and tells you when the export is finished. A dialog asks whether the files inside the archive should be renamed according to the name pattern from the settings (suggestion prefilled, freely editable) — this only affects the names in the ZIP, the original files in your library stay unchanged.

## Listening with the waveform

![Expanded row with waveform](docs/005-waveform.png)

*Expanded track with waveform.*

A click on a row in the Edit view expands it and shows the track’s waveform across the full width — still without playing. Only a click on the Play button to the left of the waveform, below the checkbox, (or on ▶ in the Open column) starts playback via the media player; the waveform then shows its progress live (as a coloured line), in sync with the display at the bottom of the screen. The top right corner of the waveform shows the track’s length, and during playback the current position as well.

Below the waveform are the track’s measurements, each with a short assessment: **Cutoff**, **Loudness**, **True peak** and **Dynamics** (loudness range, LRA). Next to them are **Format** with the bitrate, **Sample rate** and **File size**; the encoder, if known, appears when you hover over **Format**. Only what stands out is coloured; for suspicious tracks the reasons are listed underneath. The loudness assessment is a hint, not a verdict (see [Loudness of tracks](#loudness-of-tracks)).

The space bar pauses/starts playback, the arrow keys ←/→ switch to the previous/next track in the queue. In this expanded view there is also a copy icon next to the full file path to copy it to the clipboard.

If the track has already been analysed in Rekordbox, its hot cues and memory cues are additionally shown above the waveform; a click on a hot-cue marker jumps there directly in the media player, the number keys 1–8 do the same while the waveform is expanded.

TrackTab always renders the waveform itself here, also for tracks in Rekordbox. Under ⚙ Settings → Appearance and search → “Waveform colour in Edit and Player” you choose **Standard** (grey), **RGB** or **3-band**. The shape stays the same as with Standard. When a track is opened for the first time, the grey waveform is briefly shown until the colour has been calculated, then it fades in smoothly.

Independently of that, the arrow keys ↑/↓ move a highlight row by row through the table — handy for paging through by keyboard without changing your checkbox selection for bulk actions. If a track is playing, the highlight starts at its row. The Enter key starts playback of the highlighted row. Selected and last-clicked tracks have a frame in the accent colour (⚙ Settings → Appearance and search), around the whole card when expanded; the track currently playing is marked by its playback icon.

Which formats can actually be played audibly depends on the browser used (AIFF and ALAC e.g. only in Safari) — the full table is in [Supported file formats](#supported-file-formats). Analysis, tags and renaming are not affected.

## Key

The **Key** column shows each key as a coloured bubble. The colours follow the Camelot wheel of Mixed In Key: same key, same colour — outside (major, vivid) and inside (minor, lighter) twelve tones each. Matching keys sit next to each other on the wheel and thus also have similar colours.

- **Where it comes from:** TrackTab reads the key when scanning from the file tag “Initial Key”. Only what is in the file is shown — Rekordbox plays no role for this, not even as a fallback.
- **Notation:** Under ⚙ Settings → BPM, key and genre → Key you choose Camelot (`8A`), Open Key (`1m`) or note names (`Am`). This applies to the table, the tags dialog, newly analysed keys, the value written to the file and the transfer to Rekordbox. All three notations are always read; changing the setting only changes the display, the files themselves initially stay unchanged (see “Align key notation”).
- **Dashed outline:** If the value in the file differs from the display in TrackTab (e.g. the file says `8A`, Open Key is set), the bubble is shown with a dashed outline. The hint text on top names the value from the file (“In the file: 8A”). If you save the key again in the tags dialog, it is written in the chosen notation and the outline disappears.
- **Align key notation:** After switching the notation, the files still carry the key in the old one; the key bubble then gets a dashed outline. Select the affected tracks and click the clef icon “Align key notation” in the bulk bar (or choose the entry in the ⋮ menu of a row): the existing key is written to the file tag in the chosen notation, the value itself stays. The icon only appears if at least one selected track differs, and also applies in the single checks. Under ⚙ Settings → BPM, key and genre → Key it says how many files of the library differ; **Show** opens them in the [Issues](#issues-metadata-problems) list, where you can align them all at once with Quick Fix. A button for the whole library is deliberately not provided (with many thousands of files it takes very long and is rarely needed).
- **Changing:** in the tags dialog (pencil icon), individually or for several tracks at once. You can type in any notation. The change is then in the file and in TrackTab.
- **Sorting and searching:** the column sorts by the position on the wheel (1A, 1B, 2A …), tracks without a key always come last. Search: `/Key 8A`, `/Key Am` or `/Key 8`.
- **Analysing BPM and key:** TrackTab can measure tempo and key itself from the audio — without Mixed In Key and without the internet. Via the ⋮ menu of a row, or in the bulk bar via the waveform icon “Analyse BPM/key” (always visible as soon as the analysis is available), the analysis is started for the chosen tracks, likewise in the single checks; it takes about 2–4 seconds per track. Newly added files of the single checks are analysed automatically on request (⚙ Settings → BPM, key and genre → “Measure key automatically” and “Measure BPM automatically”, switched separately). Files longer than the set limit (default 10 minutes, e.g. DJ mixes) are skipped. You set which fields are written on the same page:
  - **Key field** and **BPM field:** “Write to …” with **Yes** (overwrites an existing value), **Yes, only if empty** (the default, an existing value stays) or **No**. BPM is stored as a whole number.
  - **Comment field:** what goes into the comment is set in one place for all analyses, see [Comment field](#comment-field).
  - The key appears everywhere in the notation you chose in the Key section (Camelot, Open Key or note names).
  - The measurement is an estimate, not a verdict: with tempo, half or double BPM occasionally comes out, with the key sometimes the parallel major/minor key. The function is only available on Macs with Apple Silicon; on other Macs the buttons do not appear and the related settings are greyed out (with a note on the reason).
- **Rekordbox:** When transferring **new** tracks to Rekordbox, the key is set along. Tracks that are already in Rekordbox stay untouched — Rekordbox can re-read their data from the file at any time itself via “Get Track ID”.

![Settings → BPM, key and genre](docs/041-genre-tonart-bpm-settings.png)

*Settings → BPM, key and genre: what is measured and where it is written.*

## Beat grid and phrases

TrackTab can detect the tempo, the bar and the sections of a track (Intro, Up or Verse, Down or Bridge, Chorus, Outro) itself, even without Rekordbox. Nothing is written to the file or to Rekordbox in the process.

- **Starting:** in the [DJ view](#dj-view), choose **Analyse beat grid & phrases** in the row menu, or select several tracks and use the icon in the bulk bar. Edit and Player don't offer these entries. It takes about 2 to 3 seconds per track.
- **Viewing:** you edit beat grid and sections in the [DJ view](#dj-view). In Edit, the waveform of an expanded track shows a narrow strip below it with TrackTab’s phrases in their fixed colours, if there are any (own analysis, your edits or taken over from Rekordbox). The Player has no such strip, and only the DJ view shows the beat grid.
- **Source:** Under **Settings → DJ view → Beat grid & phrases** you choose whether the display uses **Rekordbox, otherwise TrackTab** (default), **Rekordbox only** or **TrackTab only**. With the default, the own analysis steps in as long as Rekordbox has nothing yet, e.g. for a track just added there. TrackTab values only exist after an analysis.
- **Phrases from Rekordbox after a beat grid change:** Rekordbox stores phrases as beat numbers. If the beat grid was changed there after the phrase analysis, for example on a “100 → 128 BPM” track, they would end too early or run past the end of the track. TrackTab usually detects this and converts the phrases. After updating, run **Sync with Rekordbox** once; single tracks are also corrected when you open them in the DJ view. Phrases you moved by hand stay unchanged.
- **Mode:** In the same settings you choose the beat grid mode. **Auto** is the default and only uses Flex if a tempo change is found. **Normal** takes a fixed tempo, **Flex** follows tempo changes and is meant for DJ edits. A new mode only applies once you re-analyse the track.
- **Tempo changes and ramps:** In Flex and Auto, TrackTab also looks for several tempos when the name states none, sets a ramp or a hard change in between and also detects small changes such as 128 to 126 BPM. For trap transitions such as 70 → 128 the ramp counts at double tempo (140 → 128) if the onsets support it. Nothing changes for tracks with a fixed tempo.
- **Transition tracks:** If two tempos are in the file name, such as “Tall Boys 100-128 Transition” or “(126 To 70 BPM)” (with “Transition” or “BPM” in the name), TrackTab in Flex and Auto measures the start and the end tempo separately and a ramp or a hard change in between. In the DJ editor the transition appears as a ramp, every beat pinned; you edit it like one you set yourself. If the normal Flex measurement clearly fits better, it stays with that. Names with three tempos (“150-170-150 BPM”) TrackTab measures as before. Tracks already measured only change once you re-analyse them. Where bar 1 lies, the analysis only estimates here too; if the 1 after the transition is off, you set it with 1.1.

The detection is an estimate. With club music at a fixed tempo it hits most of Rekordbox’s phrase boundaries. With tracks that have tempo changes, with acapellas and probably also with pop or band music it is much weaker and also misses tempo changes. A pale band in the DJ editor marks such results.

## DJ view

Switch to **DJ** at the top right and expand a track. The list is fixed: in an own playlist and in lists from Music.app or Rekordbox “#” (order of the playlist), cover, track and artist, duration, key, BPM, energy, tags, added and, if Rekordbox is chosen in the settings, Rekordbox. Under title and artist, the file format is shown in small type with the bitrate stated in the file (e.g. “MP3 · 320 kbps”, for AIFF/WAV/FLAC “lossless”). Next to it, the copy icon copies the file’s path, the folder icon shows it in Finder.

The logo in the Rekordbox column is coloured if the track is in the Rekordbox collection, otherwise grey.

A green outline means: metadata, beat grid, phrases and cues match TrackTab. A click on the column header sorts in steps: in Rekordbox first, green first, red first, then one step of its own per kind of deviation (e.g. “red on metadata”, “red on cues”, “red on phrases, cues” – only the kinds that occur in your library), finally not in Rekordbox first; the click after that removes the sorting. Within each step, equal deviations are grouped together.

Red means: TrackTab deviates, below it says in what (metadata, beat grid, phrases, cues), for example because an edit has not yet been written via **Rekordbox update** or the track has changed in Rekordbox. On hover, the hint names the fields individually for metadata, e.g. “Metadata (comment, BPM)”.

**Rekordbox update** writes all these fields, including BPM and key from the file. If under “Show beat grid & phrases from” TrackTab shows only the own analysis, the outline is omitted for unedited tracks. Once the open track has started, the duration shows the elapsed time and next to it the remaining time counting down.

The BPM column only changes if you have edited the tempo in the beat grid and it differs from the file’s tag, e.g. 125.50 instead of 125. The value stays in the list, the file does not change. The number turns red if the tempo in the file does not match the beat grid, e.g. after an edit; on hover both values are shown. For tracks with a tempo change or beat ramp, the file should hold the tempo that lasts longest in the track – the number is then only red if the file differs from it. The BPM/key analysis writes exactly this value for such tracks, even when the beat grid is locked. A click on the head of the BPM column in the DJ view sorts ascending, then descending, then brings forward in turn: BPM differs from Rekordbox, BPM half/double relative to Rekordbox, BPM does not match the beat grid (red number); the click after that removes the sorting. In Edit and Player the column only sorts ascending and descending.

A track is checked as soon as you have opened it once in the DJ editor, the result then stays in the list. Play and Cue sit to the left of the waveforms, the Play button toggles between playing and stopping. Only one track is open at a time, the editor has its own playback independent of the player bar. If a track is playing in the player bar, switching to DJ expands it automatically (provided it is in the list). Playback stops in the process, and the editor is ready at exactly this position – continue with Play or the space bar. The same happens when you expand it in DJ itself. If you switch back to Edit or Player, the player bar stands at the position where the editor was, also paused.

![DJ view with phrase editor](docs/031-dj-ansicht.png)

*DJ view: waveforms, hot cues A–H, phrase list on the right and tools for beat grid, phrases and beat jump/loop.*

At the end of each row, **⋮** opens the same commands as in Edit, plus “Add to playlist …” and “Edit tags”. The bulk bar has the same groups and actions as in Edit, without the queue and additionally with Auto Cue. Selected tracks stay selected when switching between Edit, Player and DJ.

Removing tracks from a playlist: in an own, a Rekordbox or a Music playlist, remove one track via **⋮** or several via the checkbox and the bulk bar (**Remove from “…”**). Only the entry in the playlist disappears, the file stays; in own playlists it can be undone with ↩ in the playlist header or Cmd+Z. In the Player there is also **⋮** for this, as long as a playlist is open.

Both waveforms extend one bar beyond the start and end. The beat grid ends with the track. If the first beat lies just before the sound, it sits at the start of the track, so a hot cue or memory cue can be set there too. In Rekordbox a cue before the sound lands at the start of the audio, because there is nothing before it. Play starts from this area at the start of the track. The phrase colours are fixed, one of its own per kind and number. They only apply in TrackTab, Rekordbox shows its own. After the name comes the length of the phrase in beats, e.g. “INTRO [32]”, as long as the phrase is wide enough. This too exists only in TrackTab; Rekordbox has no custom text for phrases.

If the track already has data from Rekordbox or the own analysis, you start with it, including Rekordbox’s hot cues, memory cues, loops and phrases. TrackTab saves your changes immediately in its own database, the file always stays untouched. Edited cues also appear in the waveforms of Edit and Player.

**Info:** The first tab on the right shows the tempo of the track at the top, as a sequence if it changes (103 → 128), and warns if the BPM tag of the file doesn’t match. Below it there is one row each for beat grid, phrases, vocals and cues: where the data comes from (**Own analysis**, **From Rekordbox**, **Edited**) and how much there is. The symbols next to it analyse the area again (circle of arrows) or lock it against analysis (padlock); for the cues, the symbol with the sparkles starts **Auto Cue**. If you have edited an area, the curved arrow discards your edits, and the version from Rekordbox or the own analysis applies again. If there is no such version, a trash symbol is shown instead: it deletes the area. Both ask first. A pale symbol means there is nothing to discard or delete right now, the tooltip gives the reason. The trash symbol for the vocals deletes your own vocal analysis without asking, afterwards the data from Rekordbox applies, if there is any. The **Beat grid** tab above the tools opens Info, **Phrases** opens the phrases, **Beatjump/Loop** leaves the side panel as it is. A warning triangle next to the phrases means that the measurement is uncertain. **Analyse** does everything one after the other: beat grid, phrases, vocals and Auto Cue. The symbols on the button show which steps are included: vocals only with the stem model loaded, Auto Cue only with a model. TrackTab leaves out what is locked, and the vocals too if your analysis is still up to date. If the track already has cues, Auto Cue shows a preview first.

**Waveforms:** At the top the whole track as a half waveform, below it the zoom with the playback position in the middle. The colour shows the frequencies: with RGB as in Rekordbox red for bass and blue for highs, with 3-band blue for lows, orange for mids and white for highs (dark on a light background).

- Clicking jumps to the spot, dragging in the zoom scrubs.
- Zooming works with the magnifiers, by pinch or with the keys **+** and **−**, until half a second fills the whole window.
- Next to the playback position it shows how many bars it is until the next cue.
- A tempo change in the track is marked in both waveforms with a line and a small marker with the new tempo.

**Cue button (key C):** As on the player. If the track is stopped, the spot becomes the cue point, and it plays as long as you hold it. When you release, it goes back. If you press the space bar in the meantime, it keeps playing. If the track is playing, C jumps back to the cue point and stops.

**Level and loudness meter:** Below Play and Cue, two meters stacked on top of each other show how the track is playing right now – independent of the volume control. **At the top** is the classic level (peak) per channel in dBFS: **0** at the very top is full scale, nothing goes above it. Green down to −6 dB, yellow up to −1 dB, red above; a line holds the highest value for two seconds, as in Logic. The lamps at the very top light up red if the track reached 0 dBFS in the last 1.5 seconds – that is clipping. **At the bottom** is the loudness in LUFS, i.e. how loud the track sounds (EBU R128, average of the last 400 ms). The green strip at the edge marks your club range (⚙ Settings → Quality check → Loudness, default −9 to −6 LUFS), the light line the overall loudness of the whole track. Both meters share the same dB scale: the smaller the gap between the level at the top and the loudness at the bottom, the more compressed the track is. Below each meter is its key figure: below the level the track's highest peak (dB), below the loudness its overall loudness (LUFS). After stopping, the bars fall back slowly. Measuring starts as soon as the track is loaded and takes only a moment. Very long files (over 30 minutes) have no meter.

**Waveform:** Under ⚙ Settings → DJ view you choose the source (**Rekordbox, otherwise TrackTab** or **TrackTab only**) and the colour (**Standard**, **RGB** or **3-band**). The colour only applies here, Edit and Player have their own setting under “Appearance and search”. The app icon at the top right of the zoom shows where the waveform currently comes from: Rekordbox or TrackTab. On hover it is shown as text, along with where TrackTab saves your changes. If you zoom in deeply, you see the individual oscillations of the sound. The **waveform background** is also set there: **Dark** (default), **Light** or **UI colour**, which follows the light or dark theme. On a light background the waveform takes darker colours, with 3-band the highs become dark instead of white.

**Vocal bar:** Above both waveforms a narrow blue bar shows where in the track there are vocals, as in Rekordbox. The stronger the blue, the clearer the voice. Under ⚙ Settings → DJ view → **Show vocals** you choose the source:

- **Rekordbox (own analysis takes priority)**: Rekordbox's own vocal detection. Only selectable if Rekordbox is set up under Programs. TrackTab takes the data over with **Sync with Rekordbox** (the first time all tracks within a few seconds, after that only new ones and those re-analysed in Rekordbox) and when you open a track, if it is still missing. If you have analysed a track yourself, that analysis applies.
- **TrackTab acapella analysis only**: only the own analysis. Only selectable if the stem model is loaded (Settings → Stems), works without Rekordbox as well.
- **Off**: no bar.

The own analysis separates the vocal track like the stem separation does and measures its level, about 10–25 seconds per track. You start it for one track under **Info** in the DJ editor (circle of arrows in the **Vocals** row) or in the row menu **⋮**, for several tracks via the bar of the DJ view (Analysis group). Beforehand a dialog shows the number and the estimated duration; tracks already analysed are skipped unless you tick **Re-measure tracks already analysed**. The run continues even if the page is reloaded. When you create the stem preview of a track, TrackTab measures its vocals at the same time. The trash icon in the same row deletes the own analysis, after that Rekordbox's data applies again. **Load rekordbox** leaves the own analysis alone.

An own analysis that Rekordbox does not have yet counts as a difference (“Vocals” in the Rekordbox column). **Update rekordbox** writes it into Rekordbox's analysis files, **Add to rekordbox** takes it along right away. For stems in Rekordbox the acapella gets the vocals of the main track, the instrumental an empty bar. If a different separation model is set up later, the analysis uses it automatically; older analyses stay visible (note “measured with an older model or rule”) and are measured again in the next bulk analysis.

![Settings → DJ view](docs/040-dj-ansicht-settings.png)

*Settings → DJ view: waveform source, colour and background, metronome sound, beat grid mode and source of the display.*

**Beat jumps:** In the first row of the Beatjump/Loop tab are jumps of 64, 32, 16, 8 and 4 beats in both directions as well as the jump to the previous and next cue. By keyboard you hold a letter and press ← or →: **A** 64, **S** 32, **D** 16, **F** 8, **G** 4 and **H** 2 beats. The arrow keys alone jump 1 beat, with Shift one bar. If you hold the letter for a moment, a display with the jump width and all keys appears on the left above the lists.

**Cues and loops**

Setting a memory cue (with the arrows to the previous and next memory cue) and Auto Cue are in the row of tabs and are reachable in every tab. The loops are in the **Beatjump/Loop** tab below the beat jumps.

- **Hot cues A to H:** click on a free field or key **1** to **8** sets the cue. An occupied field works like the Cue button: if the track is stopped, it plays from the hot cue as long as you hold it and goes back there when you release. If you press the space bar in the meantime, it keeps playing. If the track is already playing, it jumps there and keeps playing. **Shift** and the number (or Shift-click on the field) deletes the hot cue. To set it again, you delete it and set it anew, or you move it in the zoom by its flag.
- **Memory cues:** button or key **M**, at most 10 per track. The arrows left and right of the button jump to the previous or next memory cue. What was loaded from Rekordbox stays visible above that as well, only new ones are not added then.
- **Loops:** **In** and **Out** by hand or ready-made lengths from 1/8 to 64 beats. On a QWERTZ keyboard the key row **Q W E R T Z U** starts 64, 32, 16, 8, 4, 2 and 1 beats, **I O P** additionally 1/2, 1/4 and 1/8 beat. The same key again ends the loop. The loop runs without a jump and without a gap. If you set a cue while a loop is running, it becomes a loop cue.
- **Colour:** click on the colour dot in the list on the right or right-click on an occupied field. New hot cues are green, new memory cues red, as in Rekordbox without a colour of their own. The colours of Rekordbox are available: for hot cues all 62 colours a CDJ offers (Rekordbox shows them as well, its own picker offers 16 of them); for memory cues eight and “no colour”: pink, red, orange, yellow, green, aqua, blue and purple. The colours on screen may differ slightly from those in Rekordbox.
- In the list you can also give cues a name or delete them. In the zoom, cues can be moved by their flag.

**Beat grid**

The buttons are laid out like the GRID field in Rekordbox: you readjust the grid, the tempo follows from it. They sit next to each other in groups: tempo with TAP, ×½, ×2 and metronome, whole grid / from here, 1.1 and crosshair, shift, beat intervals and finally the tempo changes with the section display. Below them is a separate box for the ramps.

- Type in the tempo, tap it with **TAP** (key **B**, only while the track is running), halve or double it.
- **Whole grid** or **from here:** determines what the buttons apply to. “From here” starts a section of its own at the next beat, before it everything stays as it is.
- **Shift:** single arrows by 1 ms, double ones by 10 ms. You can also drag a beat line in the zoom directly.
- **Beat intervals** narrow or widen: fine by 0.01 BPM, coarse by 0.1 BPM, the first beat stays put. With the **Shift** key held, dragging a beat line also stretches the grid.
- **Crosshair** puts the next beat on the playback position. **1.1** does the same and additionally makes the beat there the start of the bar, so the beat grid begins exactly at the playback position.
- **Tempo change** starts a section of its own with its own tempo from this beat. The bar count runs through in the process, as in Rekordbox’s own grids: a bar jump (a new 1 in the middle of a bar) could make the other deck jump during sync, which also aligns the position in the bar, and Auto Cue rejects such grids. If the 1 after the change is off, the 1 before it is usually already wrong – **1.1** on a correct 1 recounts the whole grid in both directions, also across tempo changes. If the playback position is already on a tempo-change marker (the button is then highlighted), a click removes it again. The arrows to the left and right of it (or **⌥←** / **⌥→**) jump to the previous or next tempo-change marker, hard changes as well as ramp start and end; if there is no marker left in one direction, the arrow is locked.
- If a track has a tempo change, both waveforms show the initial tempo at the first beat and at each marker the tempo from there on. At the ramp start the tempo before it is shown with an arrow (↗ faster, ↘ slower), at the ramp end the new one.
- **Ramp start** and **Ramp end** are for transitions in which the tempo gradually rises or falls, such as in transition edits from 100 to 128 BPM:
  1. Set the playback position to the last beat that is still right at the old tempo and click **Ramp start**. This sets a tempo change there, the ramp is now open (marker “Ramp …”, **Ramp end** lights up).
  2. Set the playback position to the first beat at the new tempo and click **Ramp end**. This sets a tempo change exactly at the playback position. If there is already a marker there, e.g. from Rekordbox, you jump exactly to it with **⌥→**, then it becomes the end. Tempo changes between start and end are dropped. The end determines the new tempo: following markers with (almost) the same tempo, e.g. from an earlier measurement, that only begin later, are dropped too.
  After that, TrackTab measures the ramp by itself: the new tempo, the number of beats and their position on the onsets in the audio. If the tempo only starts to change later than where you set **Ramp start**, the beats before it stay at the old tempo, and likewise at the new tempo at the end. Each beat found becomes an anchor (outlined diamond), in quiet passages also single beats in between; an undo takes back end and fitting together. Your own anchors (filled diamond) stay fixed during fitting, only what lies between is fitted.
  If one tempo is counted in half time, such as trap at 70 going into 128, the ramp really runs from 140 to 128. TrackTab checks this against the audio and then counts the beats at double tempo; the section before the ramp stays at 70. To correct an older ramp with the wrong number of beats, jump to its end with **⌥→** and click **Ramp end** again (only without own anchors).
  3. Check the tempo after the ramp in the tempo field. If TrackTab counts double there, such as 140 instead of 70, click **×½** and then **Analyse ramps**. Your halved tempo is kept.

  The beats in between go smoothly from the old to the new tempo, the area gets an orange stripe at the top and the marker “Ramp · 16” (number of beats). The tools of the ramp appear in the ramp box as long as the playback position is in a ramp. There the tempo field shows the tempo of the beat at the playback position; tempo field, TAP, ×½/×2 and beat intervals are locked, because the tempo results from the beats:
  - **− / +** changes the number of beats in the ramp by one. Your own anchors stay in the process, the other beats are fitted anew. If the beat that would drop out with **−** carries an own anchor, you must release it first. Next to it it says on which beat in the bar the end lies: “End on 1 ✓” (green) or e.g. “End on 3”. A transition is practically always whole bars long, so the number suggested is the one that puts the end on the 1. If it does not lie on the 1 despite fitting beats, the 1 before the ramp is usually already wrong.
  - You can drag a beat in the ramp in the zoom directly onto the audible beat. It becomes your own anchor (filled diamond at the top of the line), the others redistribute. **Beat here** pins the next beat exactly to the playback position, handy when listening with a pause on the beat. Own anchors only disappear when you release them yourself.
  - **Insert beat** (diamond with +) sets an additional beat exactly at the playback position, between the two beats around it, as an own anchor. **Remove beat** (diamond with −) takes out the beat nearest the playback position. In both cases all other beats stay where they are; only the bar count after the ramp moves on or back by one beat (see “End on …”).
  - **Release anchor** releases the anchor nearest the playback position, the trash can at the end of the row dissolves the ramp and makes a fixed-tempo section of it again. The tempos before and after are named by the hint on the beat count, in the waveform they appear as markers.
  - **Ramp end** within a ramp makes it end earlier at this spot.

  A track can have several ramps, e.g. up and later back down: each begins with **Ramp start** and ends with **Ramp end**. They may also follow each other directly, such as 100 → 120 → 140; TrackTab then determines the tempo at the shared marker from the audio.

  **Analyse ramps** re-measures all ramps in the track at once, for example after you moved markers or halved a tempo. Start, end and your own anchors stay where they are. The beats in between are determined anew, as are their number (it stays for a ramp with own anchors) and the tempo before and after if it does not match the audio. If the tempo before the first ramp changes, the bar count stays put at its start and the beginning of the grid is recounted to match. One undo takes everything back together. The button is in the ramp row as long as the playback position is not inside a ramp; there, **Fit to audio** fits only this one ramp and keeps the number of beats. If a marker is off, the number of beats will be wrong too, so set it correctly first.

  With **Rekordbox update**, Rekordbox gets every beat of the ramp with its own tempo. If you play the transition with Sync, the transition track must be master, then the other deck follows the ramp. If it is synced itself, Rekordbox holds its tempo fixed and evens out the ramp. This has not yet been tried in Rekordbox itself.

  ![DJ view with ramp](docs/030-dj-ansicht-ramp.png)

  *Transition track with a ramp from 100 to 127 BPM: anchors, “Fit to audio” and bar counter.*
- The **metronome** ticks on the grid, the track gets somewhat quieter in the process. You choose the sound (Beep, Click, Woodblock, Rimshot, Cowbell, Hi-hat) under ⚙ Settings → DJ view → **Metronome sound**; when you switch, TrackTab plays one bar as a preview. The 1 in the bar always sounds higher. Against a new measurement, the analysis lock protects, the padlock in the **Beat grid** tab (every edit sets it by itself); it does not lock against editing.

If a track does not have a grid yet, you measure it or start it at the playback position.

**Memory cues**

The tab always shows ten places, a click on a free one sets the cue at the playback position. After deleting, the next one moves up, with another click on the same cross it is gone too. If a hot cue lies at the same spot, its letter is in the row. With an active loop a memory loop is created: the default is the Active Memory Loop (red), a click on the loop icon switches to the normal one (orange) and back. If the track runs over the start of an Active Memory Loop, it engages by itself. If the playback position is at a cue (from one beat before to one bar after), its colour dot gets a darker ring and the time turns bold, in the Hot Cue tab as well.

**Phrases**

The phrases hang on the beat grid: if you shift or stretch it, they move along and stay on their beats. Cues stay at their place in the track.

If you set a ramp or change the tempo noticeably, the existing phrases no longer fit. Shortly afterwards TrackTab measures them again on the new beat grid by itself and tells you so; **Cmd+Z** undoes this together with the ramp. A ramp of 16 beats or more always begins and ends with a phrase. TrackTab does not replace phrases you have edited by hand or locked: they stay at their place in the track and only snap to the new beat grid. A notice then appears below the waveform: **Measure phrases again** replaces them on the new beat grid and unlocks them, so further steps on the ramp measure them again by themselves. **Cmd+Z** brings your phrases back, including the lock. **Keep as is** keeps them and does not ask again while the track is open. Phrases are also locked after **Rekordbox update**.

In the coloured band under the zoom, the edges also in the band of the overall view:

- **Dragging at the edge** works like with a table column: on hover the handle appears, the edge follows the mouse and snaps to the grid lines. While dragging, the new length in bars is shown. The neighbouring phrase gets smaller or larger accordingly, everything after stays at its place in the track. If you drag beyond it, it disappears and the next one gets smaller. As long as you do not let go, you bring it back by dragging back, afterwards with **Cmd+Z**.
- **Dragging in the middle** moves it, its neighbours give way.
- Both always snap to every beat, also without quantise, with **Shift** only to bar 1, with the **Option key** not at all.
- **Split** (key **X**) divides the phrase at the beat-grid marker nearest the playback position. With Shift it takes the next bar 1. If you click the button with the Option key held, it splits exactly at the playback position. If the track has no phrases yet, it counts as one continuous one: splitting then creates both halves. In the empty phrase list there are also **Create phrase** (one phrase from the first beat to the end, then split with X) and **Phrase analysis**. Click a phrase, then choose the kind or remove it. To remove, the **Delete** or **⌫** key is also enough after you have clicked the phrase with the mouse – this also works in the beat grid view. Without a click nothing happens, even if the phrase under the playback position is highlighted. TrackTab assigns the number itself: each phrase is counted through within its kind in track order. It goes to Rekordbox as far as it exists there: with medium mood Verse 1 to 6, with low Verse 1 and 2, with high Intro, Chorus and Outro 1 and 2 as well as Up 1 to 3. All other phrases have no number in Rekordbox, a higher number becomes the highest possible one there.

**Quantise (button Q):** cues and loops snap to the beat. With the **Option key** held, nothing snaps.

**Analysis lock (padlock in the Beat grid and Phrases tabs, also under Info):** beat grid and phrases can be locked individually. If you edit one of them, TrackTab locks it by itself. Phrases that merely move along with the beat grid stay unlocked. The analysis leaves out what is locked and names the number of skipped tracks. The beat grid lock also applies to “Analyse BPM & key”, genre and mood continue to run. A click on the padlock unlocks or locks by hand, the next edit locks again. If you reset an edit, its lock falls away by itself. **Rekordbox update** additionally locks the track: in TrackTab both fields and in Rekordbox its analysis lock, which always applies to everything together there. For tracks not yet analysed this does not happen. **Load Rekordbox** does not lift the lock in Rekordbox, that is done there itself. Under **Info** you start beat grid analysis, phrase analysis or both separately. The phrase analysis measures on the beat grid that currently applies. If the analysis finds no unambiguous tempo (e.g. for transitions from 100 to 128 BPM), you set the beat grid by hand and then measure the phrases; that also works with “Beat grid + phrases”, the grid staying as it is. A track locked in Rekordbox can also still be overwritten via **Rekordbox update**.

Phrases and beat grid stay aligned with each other: newly measured phrases snap to the existing beat grid, a new beat grid analysis or a change by hand takes the phrases along, locked ones too. If the newly measured beat grid has tempo changes, unlocked phrases come straight from the same measurement. In the DJ view the result of an analysis applies immediately, the Rekordbox column shows it as a deviation until you transfer it.

**Sync with Rekordbox** (menu on the “Rekordbox” branch) loads beat grid, phrases and cues into TrackTab, as far as nothing is there yet for the track. The first run reads every track and takes a while. After that nothing overwrites by itself any more: if a track changes in Rekordbox, the Rekordbox column turns red and the editor asks. Only **Load Rekordbox** takes over, in the other direction only **Rekordbox update**. If Rekordbox has never analysed a track (for example because it went over via a playlist without a beat grid), **Rekordbox update** creates the analysis data itself, like **Add to Rekordbox**. Rekordbox doesn't have to analyse it first.

**Several tracks:** If you select tracks in the DJ list, the bar offers **Add to Rekordbox**, **Load Rekordbox**, **Rekordbox update**, **BPM & key**, **Genre & mood** (the same analyses as in Edit), **Beat grid analysis**, **Phrase analysis**, **Beat grid + phrases** (both in one pass) and [**Auto Cue**](#auto-cue). The analyses skip what is locked (BPM & key hangs on the beat grid lock). Loading discards the edits of the selected tracks. Adding skips tracks already in Rekordbox and leaves them unchanged there. Load and update skip tracks that are missing there or where there is nothing to transfer.

**Undo:** **Cmd+Z** and **Cmd+Shift+Z** apply to all changes on the open track. The button with the keyboard at the top right of the tools, next to **Q**, shows all keyboard shortcuts.

**History:** In the “…” menu of a row, in the DJ view and in Edit, **History** shows what happened to the track and when: measurements of the beat grid and phrases, your edits (for cues, each one with its old and new position), Auto Cue runs with the reasons for missing cues, applied suggestions, analysis locks, syncing with Rekordbox and changes to the file. Edits no more than five minutes apart appear as one entry. The history stays with the track when the file is renamed or moved. Edits and measurements from before version 2.5.0 are missing, but the current state with its date is always shown at the top.

![History of a track](docs/046-track-historie.png)

**Notices in the DJ editor** disappear by themselves after a few seconds, only errors stay. You can look up what Auto Cue reported in the history afterwards.

### Auto Cue

Auto Cue sets a track’s cues by itself: hot cues on Break 1, 32 beats before the last drop and the last drop, plus memory cues on Intro, Drop 1, Break 2 and Outro and in between on the 32-beat grid. Which cue goes where you set under ⚙ Settings → **Cue layout**.

The first time, go like this: [set the slot assignment](#slot-assignment), [train a model](#training-a-model) (or import one), then [set cues](#setting-cues).

#### Slot assignment

- **Slot assignment (hot cues and memory cues):** two blocks, one row per hot cue (A to H) or memory cue. **Role** puts a detected spot directly on the cue, **Rule** calculates from a spot (for example 32 beats before the last drop), **Automatic** distributes free memory cues over the section after or before a spot, up to the next spot detected with confidence. So if Auto Cue is unsure about Break 1 and Drop 1, the section after the intro reaches as far as Break 2. Plus name and colour, the colours are those of Rekordbox (for hot cues all 62 colours of a CDJ). Each block has its own button for saving and **Reset** (restores the default); the **Save** at the bottom of the dialog takes unsaved changes of both blocks along. The slot assignment also describes how you cue yourself – training is guided by it as well.
- **Spots for rules:** **Intro** is the first bar start in the beat grid, **Beat in** the first bar with kick and drums. **Last drop** is the last drop of the track, the way the model learned it from your own hot cues – even if the track has only one drop or three. **Break 2** is the first break after Drop 1. Set the build-up before a drop with a distance, for example 32 beats **before (-)** Last drop.
- **Loop per slot:** With the **Loop** switch, Auto Cue sets the cue as a loop of 4, 8, 16, 32 or 64 beats. If there isn’t enough room before the end of the track or the fade-out, Auto Cue halves the length until it fits; if even 4 beats don’t fit, it stays a normal cue. Other cues don’t matter here: a loop may run across them and may also sit at the same spot as a memory cue.
- **Active automatically** is only available for memory cues: the loop starts by itself as soon as playback reaches it (“Active Loop” in Rekordbox). The switch is shown in every memory row in use and turns on the loop as well. This works only once per track: while it is on in one row, it is locked in all others, and the tooltip names the row where you have to turn it off first. Rows with an automatic distance can set several cues; each of them gets the loop, but it can’t be active automatically. A hot cue loop always starts only when you press the pad.

![Settings → Cue layout: slot assignment of the hot cues](docs/033-dj-autocue-setting.png)

*Slot assignment of the hot cues: role or rule, name and colour per slot.*

#### Training a model

**Training:** In the **Training** block, TrackTab learns a new model from your own cues set by hand – matching how you cue yourself.

1. Create two playlists, normal or smart: one for learning (the more tracks the better, thousands make sense) and a **review list** with other tracks against which it is measured (20 to 50 are good). A track must not be in both. The tracks need your hand-set cues, either set in the DJ view or loaded from Rekordbox (**Sync with Rekordbox**).
2. Choose both playlists and give the model a name. The selection is rebuilt every time you open the settings, so playlists just created are in it right away. For a smart playlist its content at the moment of the start counts.
3. What is learned comes from your saved **slot assignment** – the same one by which Auto Cue sets the cues. Under **What is learned** it says so for every spot: if a spot lies as a **role** on a hot cue, training learns from your hot cues at this spot. If Drop 1, Break 2 or Outro lie on a memory row, it learns from your memory cues. **Rules** (for example 32 beats before the last drop) are not learned but calculated, the intro always lies on the first 1 in the beat grid. No spot is required, but at least one must lie as a role on a hot cue. What you do not cue, the model does not learn; Auto Cue then estimates it from the structure of the track (see [Which spots are worth it?](#which-spots-are-worth-it)).
4. Below it says immediately how many tracks are suitable for learning and checking. Then **Start training**.

The progress is shown in the block and, when the settings are closed, under the title. On the first run over several thousand tracks TrackTab calculates about an hour; later runs only recalculate what changed. As long as training runs, the Mac does not go to sleep by itself, the screen may still switch off. **Cancel** stops the run, what has already been calculated stays for the next run. At the end the new model is at the top of the list, next to it the comparison with the previous one on your review list. It only applies once you select it – unless it is your first one, which applies immediately.

Training needs a current macOS. If it cannot be started on your Mac, the block says so. Auto Cue itself then works with an imported model that was trained on another Mac.

##### Which spots are worth it?

You can cue by your own logic, for example hot cue A on the intro, B on Break 1 and C on Drop 1. How well Auto Cue hits depends on what you assign:

| Assigned to hot cues | What Auto Cue makes of it |
|---|---|
| **Last drop and Break 1** | Best choice. All other spots are searched relative to the last drop. It also learns Drop 1, Break 2 and Outro from your memory cues. Only tracks with both hot cues count. |
| **Last drop without Break 1** | The last drop is hit just as well, Break 1 is only estimated (in a test correct on 55 instead of 77 of 112 tracks). It still learns the outro from memory cues, Drop 1 and Break 2 need their own hot cue. |
| **Without the last drop** | The reference point is missing: Auto Cue learns every spot separately and only respects their order. It then learns nothing from memory cues, and the last drop as well as rules such as “32 beats before the last drop” are only estimated. In a test it hit Break 1 (73 instead of 77%) and the outro (79 instead of 87%) slightly less often, Drop 1 and Break 2 about equally well. |

A spot needs at least 10 tracks with your hot cue, otherwise it is not learned. Spots of your own such as “vocals come in” cannot be trained.

#### Managing models

**Models:** Auto Cue learns from your own cues set by hand where Break 1, the last drop and the other spots lie. No ready-made model is included: before Auto Cue can set cues, you train a model (see [Training a model](#training-a-model)) or import one as a ZIP file. Until then Auto Cue and its settings are locked; the slot assignment can still be edited, because training is guided by it. The **Models** block on the **Auto Cue** page lists all your models, each with date, number of tracks and how often it was right on its review list. The selected one (dot on the left) always applies, the first one is selected automatically. That way you can, for example, create one model each for electro, rock and pop and switch between them.

- **Rename:** click on the name of an own model, type, Enter.
- **Export:** the icon on the right saves the model as a ZIP file, e.g. for another computer.
- **Import:** **Import model …** loads such a ZIP file. If it is your first model, it applies immediately, otherwise TrackTab asks whether it should apply right away.
- **Delete:** the trash can on the right. If the model was selected, the newest remaining one applies afterwards; if it was the last one, Auto Cue is locked again.
- **Adopt the model’s slot assignment:** Each model remembers the slot assignment with which it learned. If yours differs from it, this button sets it to match the model. You can keep changing it freely afterwards, you need no new training for that.

![Settings → Auto Cue: models and training](docs/032-dj-autocue-model.png)

*Settings → Auto Cue: models, import and training.*

#### Setting cues

- **One track:** In the DJ editor click **Auto Cue** in the row of tabs or under **Info**. If the track has no cues yet, they appear right away. If it already has some, you see a preview first (see below). **Cmd+Z** undoes applying them.
- **Several tracks:** Select in the DJ list and choose **Auto Cue** in the bar. After a confirmation, one track after the other runs, a few seconds per track. Tracks without cues get them right away. For tracks with cues (including those from Rekordbox) Auto Cue stores a **suggestion**, their cues stay as they are.
- **Preview:** **Preview Auto Cue** and **Preview existing cues** show that version in the waveform, the pads and the lists. Hot cues can be played, nothing can be edited. A second click applies it: **Apply Auto Cue** replaces the cues, **Keep existing cues** discards the suggestion. **End preview** or Esc leaves both open. A track with an open suggestion opens with the preview right away.
- **Open suggestions:** In the DJ list these tracks carry the label **Auto Cue suggestion**. Clicking it opens the track with the preview, where you apply or discard the suggestion. If a track’s beat grid changes, its suggestion expires.
- **Basis:** Auto Cue takes TrackTab’s beat grid and phrases. If TrackTab has none yet for a track, it takes over those from Rekordbox into TrackTab (see below) so that you can keep working with them in the editor. If there is nothing there either, TrackTab first measures beat grid and phrases.
- **To Rekordbox:** The cues are initially only in TrackTab. They only go to Rekordbox with **Rekordbox update**, also for several tracks via the bar.

![Auto Cue preview](docs/056-auto-cue-vorschau.png)

**Taking over the beat grid from Rekordbox:** If TrackTab does not have a beat grid of its own for a track yet, it takes the one from Rekordbox including phrases as its own: when opened in the DJ editor, before Auto Cue and after **Sync with Rekordbox** for all tracks at once in the background (progress at the bottom right). This changes nothing in Rekordbox and locks nothing; if you later measure the track yourself, your measurement applies. If under “Show beat grid & phrases from” you show only TrackTab, such tracks say “taken over from Rekordbox”.

#### How Auto Cue decides

- **Better no cue than a wrong one:** If Auto Cue is not sure enough about a spot, it leaves the cue out. If it finds nothing certain apart from the intro or the beat grid does not fit (too short, bar jumps, too many tempo changes), the previous cues stay in place.
- **Fade-out at the end of the track:** If only the reverb or delay is fading out at the end, Auto Cue sets no cue there. This is recognised by the volume. If you have edited the phrases by hand, the fade-out begins exactly at the boundary of the first quiet phrase at the end. A loud outro stays an outro and can get a memory cue.
- **Outro:** Auto Cue looks for the outro after the last drop up to shortly before the fade-out. If another drop follows the detected spot, the outro comes after it, at the end of the track. If the rest after the drop is short, the outro becomes short or is dropped. Auto Cue preferably sets it at the distance from the last drop that your own outro cues typically had in training (16 bars without enough examples).
- **Memory cues:** at most 10, as in Rekordbox. The automatic cues in between lie on the 32-beat grid. If there is not enough room for every grid point, Auto Cue picks the spots where the music changes: bass, drums or melody come in or drop out, or a phrase starts. If nothing changes, it spreads the cues evenly. The last 32 beats before the end of the music stay free; only the room before them is used.
- **Use automatic phrases as a hint:** Measured phrases count as a weight, never as a fixed position. On 50 tracks cued by hand, Auto Cue with phrases was right more often at Break 1, without phrases somewhat more often at the last drop. Overall the two are even.
- **Phrases edited by hand** always apply, even if the switch is off: drops, breaks and the outro snap to the nearest phrase boundary (at most 4 bars away). This only applies to boundaries that lie exactly on a bar 1. A boundary set in the middle of a bar counts as not cleanly set, there the cue stays where Auto Cue found it.
- **Confidence per spot:** Very safe, Safe, Normal, Risky or Very risky. Safe only sets a spot if Auto Cue is very sure, and otherwise rather leaves it out. Risky sets more often, also on suspicion. Normal is tuned to the models; only change it if too many or too few cues are missing. A rule with a fixed distance follows its spot: if the cue on the last drop is set, so is the one 32 beats before it. **Other cues** applies to the automatically distributed memory cues.
- **Log:** On every run TrackTab writes how sure Auto Cue was about each spot, which cues are missing and why to the file `autocue.log` in the log folder (⚙ Settings → Backup and log → “Open log folder”). For a single track you also find it in the **History** (“…” menu of the row).

Auto Cue is an estimate. It hits the last drop best, Break 1 least often. For tracks without a clear structure it deliberately sets fewer or no hot cues.

### Syncing with Rekordbox

The buttons are at the bottom right. The text above them says what is not yet in Rekordbox. To write, **Rekordbox must be closed**, also the background service “rekordboxAgent”. TrackTab first backs up the database and the affected analysis files under `backup/rekordbox/`.

- **Load Rekordbox:** takes over the state from Rekordbox and discards your edits, after a confirmation.
- **Rekordbox update:** writes your edits to Rekordbox: hot cues, memory cues and loops including name and colour, the beat grid and the phrases. If title, artist, album, genre, composer, remixer, label, year, comment, key or rating differ in Rekordbox from TrackTab (status “Metadata” in the Rekordbox column), they go along as well; also the BPM from the file’s tag (deviations below 0.05 do not count). If you have edited the beat grid in TrackTab, its tempo applies instead of the tag. If the tempo in Rekordbox is only half or double (80 instead of 160), the column turns orange (“BPM half/double”) and nothing is written. The key is compared regardless of notation (8A and Am are equal) and only written if it is really different in Rekordbox. Rekordbox’s own key measurement is overwritten in the process, until it re-analyses the track. Empty fields in TrackTab delete nothing in Rekordbox.
- **Add to Rekordbox:** appears for tracks that are missing there. Tags, beat grid, phrases, cues and cover are taken over directly, Rekordbox does not have to analyse the track first. The coloured waveforms Rekordbox recalculates itself on first load. Only for a few MP3s with an unusual file header are beat grid and phrases initially missing, TrackTab then says so: have it analysed in Rekordbox and then press **Rekordbox update**.

![Writing to Rekordbox: confirmation](docs/034-rekordbox-schreiben.png)

*Confirmation before “Rekordbox update”: Rekordbox must be closed, TrackTab backs up the database first.*

**Changes in Rekordbox:** If you edited a part in TrackTab and it was afterwards also changed in Rekordbox, a notice appears when opening. **Preview rekordbox** or **Preview TrackTab** shows that version in the waveform, the pads and the lists (frame around the waveform). Hot cues can be played there, nothing can be edited. The button then reads **Apply rekordbox** or **Apply TrackTab**; **End preview** or Esc returns without changes. What is unedited always shows the current state from Rekordbox anyway.

> [!warning]
> Rekordbox has no official interface for this. The data is written directly into its library. Therefore check the result first on a track in Rekordbox itself.

## Genre, mood and energy

TrackTab listens to a track and estimates which style it is, what mood it has and how much energy it brings — entirely on your Mac, without internet and without uploading anything. The basis is the freely available music models from Essentia (Music Technology Group, Universitat Pompeu Fabra Barcelona).

- **Starting:** Via the ⋮ menu of a row or, in the bulk bar, via the icon “Analyse genre & mood”, likewise in the single checks. It takes about one second per track.
- **Whole library:** In the “Scan library” dialog there is the switch “Genre, mood & energy”. After the normal scan, all tracks that do not have a result yet are then analysed. For a large library, the first time takes several hours; you can cancel at any time, the next scan continues with the rest. BPM and key have their own switch there. TrackTab always stores the result of the genre/mood analysis; only what the write options (BPM & key, comment, mood) allow is written to the files — if they are off, the files stay untouched. Newly added single checks can be analysed automatically (⚙ Settings → BPM, key and genre → “Single checks: genre & mood automatically”; runs after the BPM/key analysis). Files above the shared length limit (default 10 minutes, e.g. DJ mixes) are skipped.
- **Genre suggestions:** If you click into the genre field in the tags dialog, the selection list shows at the top under “Suggestions” up to five hits with probability, e.g. “Electro House 69 %”. Below follow all genres of your library (marked “✓ in your library”) and then the remaining roughly 380 styles that the detection knows; typing filters the list. A click puts the style into the field, saving is as always with “Save”. If the track has not been analysed yet, the button “Determine genre suggestions” in the list starts the analysis directly. Weak hits are hidden by the setting “Genre suggestions from … %”.
- **Energy:** column with ten segments and a number from 1 (calm) to 10 (driving). It takes loudness and the character of the track into account, so it is an estimate for sorting and pre-sorting, not a measured quantity. Sortable and usable in the search as `/Energy 7`.
- **Mood:** column with coloured labels. Filled: the five basic moods Aggressive, Happy, Party, Relaxed, Sad — each that applies. Outlined: the two strongest DJ moods out of Energetic, Groovy, Dark, Deep, Euphoric, Melancholic, Bouncy, Epic, Melodic, Summery, Romantic. A track can have several or none. Tracks analysed before the DJ moods get them at the next library scan with the switch “Genre, mood & energy” switched on or by re-analysing.
- **“Tags” field in the tags dialog:** Moods and own tags share one field, moods first (coloured), then your own tags (dashed). “+ Add mood” adds a mood from the fixed list. In the input after it you type a name and confirm with Enter or comma: if it is the name of a mood (e.g. “Dark”), it becomes that mood, anything else becomes an own tag (e.g. “Warm-up”, “Peak time”); tags already assigned are suggested. × removes an entry, Backspace in the empty input removes the last one. After “Save” your choice applies everywhere (Tags column, filter, search, generator, Rekordbox My Tags); edited moods also stay after a new analysis or a full scan, “Use measured” brings back the detected ones. With several selected tracks the field shows what they all have in common; adding and removing applies to all.
- **Own tags and the file:** Own tags only exist in TrackTab unless “Write mood & own tags to the file” is switched on (see below). Then they follow the moods in the file’s mood field, e.g. “Party, Happy, Warm-up”. The tooltip of an entry tells where it is stored. When a file is newly added to the library, TrackTab reads its mood field: known moods become moods (in English or German, e.g. “Happy” or “Fröhlich”), everything else own tags. An analysis only replaces the moods in the mood field, own tags always stay; a word TrackTab does not know yet (e.g. from another program) is first taken over as an own tag.
- **“Tags” list:** In the sidebar next to Genre, Album and Artist. At the top of the list header all tags of the library appear as bubbles with track count — detected moods fully in their colour, own tags neutral with a dashed edge. A click filters, several chosen tags must all apply (e.g. “Party” and “Deep”). Own tags have an Edit button like the genre bubbles: with it you rename the tag in all tracks; if the new name already exists, both are merged.
- **Searching:** `/Energy 8`, `/Energy >7` or `/Energy 3-5` (energy as shown in the column, i.e. rounded); `/Mood Party` or `/Tag Warm-up` for detected moods and own tags — after the parameter, all assigned tags appear for selection. Exclude with `/No` in front.
- **Writing to the file (optional):** By default the file stays untouched, the results are only in TrackTab. Energy can become part of the shared comment entry ([Comment field](#comment-field), e.g. `8A - 128 - E7`, thus also visible in Rekordbox). Moods and own tags go into the mood field (Mood & energy section, “Write mood & own tags to the file”): **Yes** always writes, **Yes, only if empty** leaves a field with content alone during the analysis (e.g. from another program), **No** never writes. Changes made by hand in the tags dialog are always written with “Yes” and “Yes, only if empty”. TrackTab never writes the genre itself unasked — the click on a suggestion is there for that.
- **As “My Tag” to Rekordbox (optional):** Rekordbox does not read the mood tag from the file, but has “My Tag” for this. If ⚙ Settings → Rekordbox → “Transfer tags as ‘My Tag’” is switched on, TrackTab sets the same entries as in the file’s mood field (moods in English, then your own tags) as My Tags when adding to a Rekordbox playlist (button or drag & drop), when syncing linked playlists and on “Rekordbox Update” — also for tracks that are already in the playlist. Adding again creates nothing twice. Beforehand, rename one of the four My Tag columns in Rekordbox once (right-click the column header in the My Tag window), e.g. to “TrackTab”, and enter the same name in the field “My Tag column”; Rekordbox does not allow new columns. If a track’s My Tags in Rekordbox differ (e.g. because you only changed a mood), TrackTab shows this like changed metadata and “Rekordbox Update” includes the track. TrackTab is the source here. If you change something in this column in Rekordbox itself (tag added, removed or renamed), TrackTab does not take it over on its own: after “Sync with Rekordbox” the dialog “My Tags changed in Rekordbox” appears, later via “…” on the “Rekordbox” branch → “Review changed My Tags” (a red dot on the branch shows open changes). Changes are grouped per tag there, a rename as “old → new”. For each row you choose **Take over** (TrackTab changes its tags; a mood name, also in German, becomes a mood), **Discard** (TrackTab’s state is written back at the next update) or **Later**. While something is open, TrackTab writes no My Tags for these tracks. If you switch the My Tag column in the settings, its existing tags appear there as new; nothing is taken over or overwritten without asking. Tags no longer assigned to any track after writing are removed from the column. Other tags in this column that no longer apply to a track are removed there. The other My Tag columns stay untouched.
- **Good to know:** The models were trained on Discogs data and know 400 styles; with niche genres or edits they are sometimes off. The function is only available on Macs with Apple Silicon from macOS 14; otherwise the buttons do not appear and the related settings are greyed out. The models are under the CC BY-NC-SA 4.0 licence and may only be used non-commercially.

![Genre suggestions in the tags dialog](docs/027-genre-vorschlag.png)

*Genre suggestions with probability at the top of the genre field of the tags dialog, below them all genres of your library.*

## Creating stems (acapella & instrumental)

TrackTab can separate a track into **vocals (acapella)** and **accompaniment (instrumental)** — entirely on your Mac, without internet. The basis is the Demucs model. For licensing reasons it is not part of the app: load it once under **Settings → Stems → Load model** (after confirming the licence notice, about 170 MB). Until then the stem functions are hidden and the other stem settings greyed out.

![Settings: Stems](docs/035-settings-stems.png)

*Settings → Stems: load or remove the model, title suffix, genre and length limit.*

- **Starting:** ⋮ menu of a row → “Generate stems …”. You choose whether you want acapella, instrumental or both, plus the quality (Fast: about 15 % shorter processing time, rarely slight artefacts at the section transitions; Precise: full overlap), and start with “Generate stems”. The progress is shown in percent in the dialog, a running separation can be cancelled; with “Minimise” it no longer blocks the interface, a progress notice runs along at the bottom, and on completion a click on the notice reopens the listening preview.
- **Listening preview first:** After separating (on the graphics chip and Neural Engine of the Mac; a 4-minute track takes about 15–25 seconds. The very first time, TrackTab additionally prepares the model for up to a minute, after that once for about 10 seconds after every app start) a waveform with Play/Pause, Stop and time display appears for each stem. A click (or drag) in the waveform jumps to the spot and plays from there; only one stem plays at a time. **Nothing is saved yet.** Only “Save” creates the file; “Download” only downloads the stem as a file (with the same tags, cover and name as when saving, but without putting it next to the original or entering it anywhere; afterwards you can still save it); “Delete” or closing discards the preview.
- **What happens on “Save”:** The file lands in the original’s folder. The name follows the name pattern from ⚙ Settings → Files and comment. All tags and the cover come from the main track; only the **title** gets “(Acapella)” or “(Instrumental)” appended and the **genre** becomes “Acapella” or “Instrumental” (both changeable under ⚙ Settings → Stems). After that the file is added to TrackTab, imported into the Music library (if Music is set) and — if the main track is in Rekordbox — created there.
- **Format:** The stem always has the format of the original: MP3 gives MP3 (320 kbit/s), AAC gives AAC (256 kbit/s), and AIFF, WAV, FLAC and ALAC stay AIFF, WAV, FLAC and ALAC. Lossless stems have 16 or 24 bits like the original. Only Ogg, Opus and WMA yield an MP3. FLAC stems are not added to the Music library because Music.app does not support FLAC.
- **Rekordbox:** The stem is taken over if the main track is in Rekordbox. Ogg, Opus and WMA are the exception: their stem is an MP3 whose beat grid would not fit (the dialog says so). Under ⚙ Settings → Rekordbox → “Transfer stems to Rekordbox” (greyed out as long as the stem model is not loaded; the link below leads to the Stems page) you choose “Yes, with cues” (default), “Yes, without cues” or “No”. The stem gets BPM, key, duration, beat grid and cover of the main track — with cues additionally all hot cues, memory cues and loops — and appears in the same playlists. As a waveform Rekordbox initially shows that of the main track. If you re-analyse the stem in Rekordbox, it gets its own, but Rekordbox also re-sets the beat grid in the process (usually worse for an acapella). If Rekordbox is running, the stem is queued (counter after “Write to Rekordbox …” in the menu on the “Rekordbox” branch). It is taken over when you close Rekordbox and run “Transfer queued tags and paths” there. Taking over beat grid and cues has not yet been checked in Rekordbox itself — have a look at the first stem there.
- **Good to know:** Separation is never perfect — vocal remnants in the instrumental or instrument remnants in the acapella occur. Files above the limit (default 15 minutes) are not separated. According to its source the model is under CC BY-NC 4.0 (non-commercial). Only in the library’s row menu, not yet in the bulk bar and the single checks.

![Generate stems: selection and quality](docs/038-stem-generieren.png)

*“Generate stems” dialog: acapella, instrumental or both, plus the quality.*

![Listening preview of a stem](docs/039-stem-speichern.png)

*Listening preview: only after “Save” does the file land next to the original, “Download” only downloads it as a file, “Delete” discards it.*

## Editing tags

Via the pencil icon you open a dialog for title, artist, album, album artist, composer, remixer, label, genre, year, BPM, key, cover, comment, rating and “Origin”. Changes are written directly into the file, under the same name in the same place. Only the rating and “Origin” stay in TrackTab (see [Rating and plays](#rating-and-plays) and [Origin](#origin)). While typing, the field already suggests values present in the library so that no multiple spellings arise (e.g. “Rock” and “rock”).

![Dialog for editing the metadata](docs/006-metadaten-edit.png)

*Editing metadata with online suggestions.*

At the top are file name and folder, next to them **Copy path**, **Show in Finder** and the arrows to the previous or next track with the position (e.g. “3 of 12”). The three icons under the cover choose an image, paste it from the clipboard or delete the cover; an image can also be dragged directly onto the cover. Changed fields are outlined in colour and slightly tinted, at the bottom it says how many there are. The small arrow next to the name of a changed field resets only this field to its original value (it is in the tooltip). This helps, for instance, if an online suggestion has taken over all fields but you want to keep the old title. The same exists for the cover and the own tags. If the track has a tempo change in the beat grid, a small button with the tempo sequence (e.g. “100 → 128 BPM”) sits at the top right above the title. A click rewrites the title: existing tempo notes such as “100-128 Transition” or “(128 - 80 BPM)” are dropped together with the word “Transition”, and “(100 → 128 BPM)” is appended at the end. The tooltip shows the new title beforehand. Afterwards you can still touch up the title by hand. A second click on the (now highlighted) button brings back the title from before the click. Saving is as always only with “Save”. If the title already reads that way, the button is not there.

With the arrows to the previous or next track, your changes are kept: they are queued and are there again when you page back. The **Save** button counts how many tracks have changes (e.g. “Save (3)”) and writes them all at once. **Cancel** (or Escape) discards all queued changes, nothing is then saved.

If a file is write-protected (marked “Locked” in Finder under “Get Info”) or you lack write permission, the dialog shows a notice with a lock at the top. Fields, cover, online search and renaming are then locked and greyed out. You can still change own tags, the rating and “Origin”, TrackTab does not store them in the file. In multi mode, protected files are skipped when saving; the notice says how many there are.

**Search online** at the bottom left expands the online search to the right of the fields and starts searching at once; in narrow windows (below 980 pixels) it appears below the fields. A second click or the × collapses it again, the hits are kept. In large windows (1,280 pixels and up) it is expanded from the start and only searches when you click **Search** or press Enter. TrackTab remembers whether you expanded or collapsed it, separately for large and smaller windows. Artist and title are already entered in the search field, also after paging; the search uses them to query iTunes, Deezer and MusicBrainz — without any account. You can change the search term beforehand. Hits from Deezer usually include the label. A click on the text of a suggestion applies all details including the cover, a click on the cover or on **Cover only** below it applies only the image. Both only fill the form; it is only saved by clicking “Save”. Long hit lists scroll on their own, the fields and “Save” stay in place.

If several tracks are selected, the same dialog opens in multi mode: only the fields you actually change are overwritten for all selected files. This also applies to the rating and “Origin”.

### Rating and plays

**Rating:** you give 0 to 5 stars in the metadata dialog, in the **Rating** column or in the player bar. Clicking the star that is already set removes the rating. It is stored only in TrackTab’s database, never in the music file.

**Sync with Rekordbox:**

- If you rate in TrackTab, the stars go to Rekordbox with **Transfer metadata to Rekordbox** or **Rekordbox update**, never by themselves.
- If you change the stars in Rekordbox, TrackTab takes them over.
- TrackTab asks if both sides have changed, if a rating was removed in Rekordbox, and if only Rekordbox has one at the first sync. You find these tracks in the “…” menu of the **Rekordbox** branch under **Review ratings**. Until you decide, everything stays as it is.

![Review ratings in Rekordbox](docs/058-bewertungen-pruefen.png)

*Decide on differing ratings one by one or all at once.*

**Plays:** TrackTab keeps two separate counters. **Plays Rekordbox** is the counter from Rekordbox, TrackTab only reads it. **Plays TrackTab** counts what you listen to in TrackTab for at least 30 seconds. In the metadata dialog each side has its own box with the plays and the day the track was last played there. Both counters are also available as columns, along with **Last played**, which shows the date from the history in Rekordbox.

In views you have already saved, the columns remixer, label, rating, origin, plays and last played are hidden at first. You switch them on via the column icon (see [Customising columns](#customising-columns)). All fields are also available in the search and as rules for smart playlists.

### Origin

The very bottom of the metadata dialog shows where a track comes from, for example Beatport, iTunes, Amazon, Volumo or SoundCloud. The field is free text.

TrackTab recognises files from the iTunes Store by itself and enters “iTunes” as soon as they are added to the library, also on a new computer. Which Apple account bought them doesn't matter and is not stored. Tracks that were already in the library are filled in once after the update. Whatever you enter or clear yourself stays that way.

For Beatport, Beatsource, Volumo and Amazon, TrackTab reads the purchase note in the comment, for example “Purchased at Beatport”, “Volumo - purchased at volumo.com” or “Amazon.com Song ID: …”. This applies to MP3, AIFF, WAV and FLAC. The name of a shop alone is not enough. If the comment has already been overwritten, for example by Mixed In Key, TrackTab recognises MP3, AIFF and WAV files from these shops by invisible details that the shop also writes into the file. For FLAC this only works with files from Volumo. For all other shops you enter the origin by hand.

If you clean up the comment with a rule or the quick fix, the origin is kept. TrackTab reads it as soon as the track is added to the library. For single checks this already happens when the file is opened, before any change: the origin is then shown in the metadata dialog right away, you can change it there, and it moves to the library when you add the track. If TrackTab finds no hint of the shop in the file, the field stays empty.

The origin applies only to the original file. If you correct the bitrate or convert the format, TrackTab clears the field and does not carry Apple's purchase data (account, name, purchase date) or Amazon's identifier over to the new file. Editing tags or cover art has no effect on it. It suggests the shops already used in your library, plus a few common ones. The entry is stored only in TrackTab's database, never in the music file, and does not go to Rekordbox or Music.app. For single checks that you do not add, TrackTab forgets it when you quit. The [statistics](#statistics) show how many tracks come from which shop, in the “Library” tab.

## Find & replace

The icon next to the search help (before the album toggle) opens **Find & replace**. It is disabled in the Player view. It works on the tracks currently in the list: the open list including search and filters, or only the selected ones if any are selected. The single checks don't have this button (they have [Rules & issues](#replace-rules)).

- **Find:** one or more terms, separated by commas, e.g. `ft, ft., feat, FEAT.`. The **?** behind the label “Find” shows the short syntax help as a tooltip.
  - Without marks the whole word counts: “ft” matches “Artist ft X”, but not “Loft”.
  - `*nervo*` finds a part anywhere in a word, `nervo*` the start of a word, `*mix` the end of a word.
  - `"Original Mix"` in quotes is an exact phrase and may contain spaces and commas.
- **Fields:** pick any number as chips: title, artist, album, album artist, composer, genre, comment and **Own tags** (stored in TrackTab; in the file only when “Write mood & own tags to the file” is switched on), or **All fields** with one click. This lets you replace in artist and album artist together, for example. TrackTab remembers the choice until you reload. The file name is not included; use [automatic renaming](#renaming-files-automatically) for that.
- **Options:** two switches, both off by default: **Match case** and **Match accents**. Off means “nervo” finds “Nervo”, “NERVO” and “Nérvo”. Further options will be added in the same place.
- **Replace with:** the new text, written exactly like this. If it ends with a punctuation mark that already follows the match, it isn't doubled (“ft” → “feat.” turns “ft. X” into “feat. X”). **Left empty**, the dialog removes the match together with one adjacent space (“Song (Original Mix) X” → “Song X”); the preview marks the spot with ∅. If a field would end up empty, it isn't changed.

The preview groups by track: a track changed in several places appears once with title and artist in the header, and one row per field below with before (match red) and after (green). The header is tinted; its check (as in the duplicates list: circle with a check, empty circle, circle with a dash for a partial selection) selects or deselects all changes of that track, the checks below single fields. Clicking the row is enough. “All” and “None” set all of them. If the search in the dialog matches a saved rule exactly, tracks for which that rule is ignored under Issues are left out (the header line gives the number). Missing and locked files are greyed out and can't be selected, nor can a change that would leave a field empty.

![Search & replace with preview](docs/045-suchen-ersetzen.png)

Before writing, TrackTab asks and names the number of files, the fields and where the change is synced to. Then the new values are in the files and in the library, Music.app is updated and Rekordbox too (TrackTab makes a backup first). If Rekordbox is running, the change is queued and applied with “Write to Rekordbox”. This can't be undone; every change is in the change log with its old and new value. If a value changed between preview and writing (e.g. in a second window), that file is skipped.

### Replace rules

“Save as rule” keeps the current search including fields and options, “Load rule …” brings a saved one back. Under ⚙ Settings → Title clean-up → **Replace rules**, each rule is one row: checkbox (active), search terms → replacement, the fields as abbreviations (T = Title, Ar = Artist, Al = Album, AA = Album artist, Co = Composer, G = Genre, Cm = Comment, Tag = Own tags; the tooltip spells them out), the options that are switched on and the number of **matches** – how many library tracks the rule on its own would change right now (“–” = none). For a saved, active rule, clicking the number jumps to the affected tracks under Issues. Clicking the row opens the editor: an optional title, find → replace with, the same field and option chips as in the dialog and up to three examples from the library with before and after. Above the list are a search field, the sort order (saved order, by matches, A–Z) and filters (Active, Inactive, With matches, No matches, Duplicates and one per field). If several rules have the same terms and replacement and differ only in their fields, a note with **Merge** appears: one rule with all fields remains. If a rule has a **title**, it is shown everywhere instead of the search terms, also under Issues. All changes take effect only after “Save rules”. Active rules work in three places:

![Settings: replacement rules](docs/048-settings-ersetzungsregeln.png)

- **Issues:** every active rule appears as **its own category** (bubble “Rule: ft … → feat.”, on its own line behind the label “Replace rules”; “Ignored issues” comes first) with a quick fix, one track at a time or for all tracks via the bubble. The eye ignores the issue for a track; the quick fix doesn't apply an ignored rule there. If you change a rule's find or replace text in the settings, it counts as a new rule: its ignored issues are dropped and all affected tracks show up again. Deleting a rule deletes its ignored issues as well. Switching a rule on/off, fields and options don't affect this.
- **Tags dialog:** below the affected field, “Apply suggestion” shows the value after all rules, also while you type. The tooltip names the rule.
- **Single checks:** “Rules & issues” (before “Add to library”) shows a preview for the selected files with all rule hits and the [issues](#issues-metadata-problems) checked at import, and can rename the files automatically afterwards.

#### Standard rules

Four rules are included. They behave like your own: change the title or terms, choose fields, switch them off or delete them. “Restore standard rules” resets them and adds deleted ones again; your own rules stay.

| Rule | Effect |
|---|---|
| **Promo words** | removes “[Promo]”, “(Beatport)”, “[Free DL]” and the like, also in the comment |
| **Video and download additions** | removes “(Official Video)”, “[HD]”, “(Free Download)”, “(Out Now)” or “- Official Audio” at the end |
| **Double underscores** | two or more underscores become “ - ” |
| **Underscores** | a single underscore becomes a space; “Daft_Punk__Get_Lucky” thus becomes “Daft Punk - Get Lucky” |

The first two use the option **Whole additions only**, which your own rules can use as well: a bracket is only removed if it consists entirely of search terms. “(Video Mix)” and “(Free)” therefore stay. Without brackets, only an addition at the end after “ - ” or “ | ” made up of several terms counts. “Title - Official Video” is shortened, “Title - Video” stays.

If you had changed the former word lists or switches of the title clean-up, TrackTab carries them over into these rules.

The former check “Featuring not in the chosen notation” no longer exists. Create a rule for it instead, e.g. `ft, ft., feat, featuring` → `feat.` in the artist.

## Issues (metadata problems)

Besides the question “is the bitrate right?”, TrackTab also checks every file for **metadata problems** — damaged or untidily set tags that do not affect the audio quality but can cause trouble, e.g. when exporting as a playlist, when sorting or in other programs. These issues are a category of their own, **independent** of OK/Suspicious/Fake/Unclear: a track with the verdict “OK” can still have tag problems, and vice versa.

The trigger for this function was a real find: a track had an invisible line-break character in the middle of the artist tag — as a result, one playlist line suddenly became two in the M3U8 export, and all following lines shifted.

![Dialog for editing the metadata](docs/026-auffaeligkeiten.png)
*Identified issues can be edited in an extra column, manually or, depending on the problem, automatically.*


**Same cover on different albums:** The same image file is in tracks of at least two different albums, almost always a wrongly embedded cover. Several tracks of the same album with the same cover are normal and are never reported; as in Apple Music, an album is album title plus album artist (if that is missing, the artist); compilations marked as “Compilation” count by album title only. Only the albums that deviate from the rest are reported: the album with the most tracks for this image counts as the right one (with a tie, all are reported). Tracks without an album tag count as an album of their own per file. Two issues of their own check whether all tracks of an album carry the same image: **Cover differs from the rest of the album** (different image) and **Cover missing, other tracks of the album have one** (no image at all). Each of the two filters only shows albums with its own finding, together with the album's other tracks for comparison; under “Cover differs” the tracks without a cover are left out. The image that most tracks have counts as correct; Quick Fix (sparkle icon) copies it into the other tracks. With a tie (e.g. two tracks with different images) there is no Quick Fix: choose the cover by hand in the tags dialog. For compilations, in the tags dialog (also with several tracks at the same time) you set the field “Compilation” to “Yes”, then the record counts as one album, no matter which artists the tracks have. If you click the “Cover” column heading, equal images sit next to each other; in the Issues list with the filter “Duplicate cover” this is already so without sorting of its own. This cannot be fixed automatically: with the bubble you filter the hits, select them and swap or delete the cover in the tags dialog (also for several tracks at once). For albums whose cover is deliberately shared, you hide the tracks. On the first scan after the update, TrackTab re-reads the images of all files once (about 15 seconds for roughly 11,000 files).

### Where to find them

The **Issues** list is in the sidebar in the **Review lists** folder, next to **Duplicates**. In the list header — just as with Genre/Album/Artist — a row of **bubbles** appears, one per kind of error with the number of affected files:

- **A click on a bubble** filters the table to exactly this kind of error.
- **The button next to it** (✨ or ✎, see below) edits **all** files with exactly this error at once.

In addition, via the column icon a column of its own, **Issues**, can be shown, which in every list (not only in “Issues” itself) shows per row the plain text of each problem found, directly with the two action buttons next to it.

### Two kinds of correction

Every problem found belongs to one of two groups:

- **✨ Quick Fix** — safely fixable without ambiguity, TrackTab corrects it at the push of a button. The icon of a single row does this right away and fixes all safely fixable problems of that file. For several tracks (✨ on a bubble or “Fix issues” in the bulk bar) a **preview** opens first, as in [Find & replace](#find--replace): every change per track with before and after. Use the circles to deselect single changes or whole tracks, “All”/“None” toggle everything; nothing is written until you click “Fix …”. The ✨ on a bubble fixes only that one issue, the bulk bar all issues of the selected tracks. Ignored issues are left alone. The ID3 version is raised with every tag change anyway, even if you deselect that entry.
- **✎ Edit manually** — requires a decision only you can make (e.g. which year is correct). The button directly opens the familiar tags dialog — for a single row for exactly this file, for a bubble in bulk mode for all affected files at once.

### The messages in detail

| Issue | What it means | Fix |
|---|---|---|
| **Control character/line break in tag** | A tag value (e.g. the artist) contains an invisible control character or a line break — only becomes visible on export (see above) or in some third-party programs. | ✨ Quick Fix |
| **Leading/trailing whitespace in tag** | A tag value begins or ends with a space — invisible in the table, but causes seemingly duplicate values when sorting or grouping, for example. | ✨ Quick Fix |
| **Only ID3v1 present (no ID3v2)** | The file only carries the very old, heavily limited ID3v1 format (short text fields, no cover possible). Modern programs mostly read only ID3v2. | ✨ Quick Fix |
| **Old ID3v2.2 header** | The file uses the outdated ID3v2.2 variant — still read, but only supported in a limited way by some programs. | ✨ Quick Fix |
| **Genre stored as unresolved numeric code** | The genre field contains only a number like `(17)` instead of plain text — a remnant of the old, fixed ID3v1 genre list. TrackTab resolves the code automatically into the matching name (e.g. `(17)` → “Rock”). | ✨ Quick Fix |
| **Conflicting duplicate tags** | The same field (e.g. title) is stored several times with different content in the file — programs may then show the wrong one. TrackTab merges them into one value. | ✨ Quick Fix |
| **Tag not Unicode-normalized (NFC)** | The tag text is technically correct but stored in a different Unicode normal form than usual (affects umlauts, for example) — can lead to seemingly duplicate, actually identical values when searching/sorting. | ✨ Quick Fix |
| **Encoding artifact (misinterpreted characters)** | The text looks broken (e.g. “BjÃ¶rk” instead of “Björk”) — a character set was misinterpreted when tagging. TrackTab shows a possible corrected value as a preview, but never writes it unasked, since a wrong guess here would be guesswork. | ✎ Manual |
| **Unbalanced bracket in title** | The title contains an opening bracket without a matching closing one (or vice versa) — mostly a truncated title such as “Song (Radio Edi”. | ✎ Manual |
| **Tags match the raw filename (never edited?)** | Artist AND title are identical to the unedited file name — a sign that the tags were never set. | ✎ Manual |
| **Implausible year** | The year field contains a value that cannot be a real release year (e.g. before 1900 or in the future). | ✎ Manual |
| **Track number not recognizable as a number** | The track number field does not contain a valid value in the format “3” or “3/12”. | ✎ Manual |
| **Title missing** / **Artist missing** | One of the two required fields is completely empty. | ✎ Manual |
| **No cover embedded** | The file has no cover image. Tip: in the tags dialog, “Search online suggestions” can often find suitable cover material automatically. | ✎ Manual |
| **Tempo change in the beat grid missing from the title or not in the standard format** | The beat grid has a tempo change (e.g. 100 → 128 BPM), and the title does not end in exactly “(100 → 128 BPM)”: the note is missing, does not match the grid or is written differently, e.g. “(128 - 80 BPM)”, “100-128 Transition”, “(DJ Rukus 100 128 Transition)” or “126 To 70 BPM”. A track is checked as soon as it has been open once in the DJ editor. Quick Fix removes the existing tempo notes together with the word “Transition” (also “Trans” and typos like “Transistion”) and appends “(100 → 128 BPM)”, e.g. “Need You (128-112 Transition)” → “Need You (128 → 112 BPM)” or “Tall Boys 100-128 Transition (Dirty)” → “Tall Boys (Dirty) (100 → 128 BPM)”. The word is dropped everywhere in the title, so “Epic Transition” becomes “Epic”; in the tags dialog this can be touched up before saving. | ✨ Quick Fix |
| **Cover unusually large** | The embedded cover is clearly larger than usual (> 2 MB) — bloats the file unnecessarily. Quick Fix shrinks it to the usual edge length of about 1000 pixels and recompresses it as JPEG; the aspect ratio is kept. | ✨ Quick Fix |
| **Cover image data corrupted** | The embedded image data cannot be opened as an image. | ✎ Manual |
| **File extension doesn't match the actual codec** | The file is called e.g. `.mp3` but actually contains AAC audio data — can cause playback problems in some programs. | ✎ Manual |
| **Key notation differs from the setting** | The file carries the key in a different notation than chosen under ⚙ Settings → BPM, key and genre → Key (e.g. `8A` instead of `1m`); the key bubble has a dashed outline. Quick Fix writes the existing key in the chosen notation to the file, the value itself stays (like “Align key notation”). | ✨ Quick Fix |
| **BPM field or comment differs from the beat grid** | Beat grid, BPM field and the tempo in the comment (e.g. `8A - 128 - E7`) should be the same apart from rounding. Here two of them agree and one differs. Only tracks with a beat grid and a steady tempo are checked, no mixtapes. The tooltip shows all three values | ✨ Quick Fix (the differing field gets the rounded tempo of the beat grid) |
| **BPM does not match the beat grid, please check** | Only the beat grid differs. The grid itself may be wrong, or half or double tempo (87 instead of 174) is intended | ✎ Manual; the pencil on the bubble opens a preview with nothing preselected. In the tags dialog, the tempo of the beat grid appears as a suggestion below the BPM field |
| **Comment doesn't match the pattern** | Its own “Comment field” group, not included in the number of issues. See [Comment field](#comment-field) | ✨ Preview, then written in one go |
| **Web address in tag** | A tag contains a web address (`http://…`, `www.…`, `name.com`) or “Downloaded from …”, typical of downloads, often in the comment. Which domain endings apply is in the list **Domain endings** (com, net, org, info, biz, ru, de, io, …) and can be extended. Quick Fix removes the leftover (a comment that consists only of it becomes empty). Promo words such as “[Promo]” are handled by a [standard rule](#standard-rules). | ✨ Quick Fix |
| **Multiple spaces in tag** | Several spaces in a row become one (not in the comment). Underscores are handled by two [standard rules](#standard-rules). | ✨ Quick Fix |
| **Track number in the title** / **Artist repeated in the title** | “01 - Title” or “Artist - Title” when the artist tag is set. The cleaned title is stored as a suggestion. | ✎ Manual |
| **Remix not in the chosen notation** | “Title (X Remix)”, “Title [X Remix]” and “Title - X Remix” are recognised; what deviates from the chosen notation (round, square or hyphen at the end) is reported. A remix note is an addition that ends with a word from the list **Words that mark a remix note** (remix, mix, edit, bootleg, rework, vip, dub, version; extendable). Only the title is checked. | ✎ Manual |
| **Rule: … → …** | A field changes when an active [replace rule](#replace-rules) is applied, e.g. “ft.” instead of “feat.” in the artist. Each rule has its own category. | ✨ Quick Fix |
| **Title/album: capitalisation differs from the target** | Off by default (can be intentional). Target: every word capitalised (“Get Lucky”), only the first word capitalised, UPPER CASE or lower case. With the first two, only values written entirely in upper or entirely in lower case are reported, with the last two every deviation. | ✎ Manual |
| **Quotes/apostrophes differ from the chosen style** | “Straight” means the plain characters `'` and `"`, “typographic” the curly ones (’ ‘ “ ”). The target form is chosen; the default is straight, the check is off by default. | ✎ Manual |

The title checks (web addresses, spaces, track number, remix, upper/lower case, quotation marks) can be switched off individually under ⚙ Settings → Title clean-up → **More title checks**; the word lists and the target notations are there too. After a change, TrackTab re-checks the issues by itself in the background.

In the tags dialog, an **Apply suggestion** button appears under title, artist and album, which puts the completely cleaned value (all rules together) into the field. Active [replace rules](#replace-rules) provide such suggestions for all text fields. The button shows “Use suggestion” in small print with the new value below it; if the value is too long, hovering shows it in full in the tooltip. The eye on the right of the same box ignores the suggestion for this track (the underlying issue or rule). All other issues of the track, such as “No cover embedded”, are listed at the top of the dialog under **Issues** and can be ignored there with the eye as well.

### Re-checking

As with the quality verdict: an issue is re-checked with every kind of analysis — on the regular scan, on “Re-analyse track”, in the single checks and after a bitrate correction. If only the **detection itself** has been improved (e.g. after a TrackTab update), without anything having changed on the files, TrackTab re-checks all files once in the background on the next start (see [Scanning the library](#scanning-the-library)) — tags only, not the audio data.

## Converter

If at least one track is selected (main table or single check), an additional icon for the converter appears in the button bar. A popup lets you choose the target format:

![Converter popup with target format selection](docs/011-konverter.png)


*The converter with target format selection.*

- **MP3 320 kbit/s** — every frame has 320 kbit/s (like CBR), sample rate of the source (sources with 88.2/96 kHz and more are brought to 44.1 or 48 kHz, MP3 only knows 32/44.1/48 kHz). With the bundled `lame`, the frequency range above 20 kHz is preserved as well, a normal 320 CBR cuts off there. If `lame` is missing, TrackTab encodes via ffmpeg (low-pass at about 20 kHz). In the spectral analysis, such a file has no edge and resembles an MP3 without a low-pass.
- **AAC 256 kbit/s** — as `.m4a`, with Apple’s encoder (the same as in Music.app), 256 kbit/s like the titles from the iTunes Store. Allowed from lossless files and from lossy ones from 256 kbit/s (so an MP3 320 yes, an MP3 192 no); an AAC from 256 kbit/s is already in the target format.
- **AIFF, WAV, FLAC, ALAC** — lossless, sample rate and bit depth of the source are preserved. ALAC is hidden at first. Music.app does not support FLAC: the file is then only in TrackTab, and a replaced original is removed from the Music library.

You choose which formats are offered under ⚙ Settings → Files and comment → **Convert format**. For each format, the dialog shows how many of the selected files it fits.

Every format comes only at its highest quality, and TrackTab prevents “upscaling”: a file that is already lossy cannot be converted to a lossless format, and an MP3 with less than 320 kbit/s cannot be re-encoded up to 320 kbit/s. Such tracks are skipped, as are files that are already exactly in the target format (nothing to gain). At the end a report shows how many files were converted and how many were skipped for which reason.

Tags, key, mood and cover are taken from the original file (the key in the same notation as in the original; if it is missing there, it comes from TrackTab’s database in the set notation). In the main table the converted file is **always automatically added to your Music.app library** (except FLAC) — regardless of whether the original was already listed there or not (Music.app has no “replace” function, so an already existing track is removed when replacing and the converted file imported anew, see below). In the single check this does **not** happen — there TrackTab has no database row anyway and does not touch Music.app.

After converting, TrackTab re-measures BPM, key as well as genre, mood and energy of the new files in the background (if the analyses are set up). What gets written to the file follows ⚙ Settings → BPM, key and genre as usual.

A switch in the popup, “Move original file to Trash”, determines what happens to the original (on by default):

- **Enabled (default):** After a successful conversion the original goes to the Trash (never hard delete) — the new file carries the same name with a new extension, in the same folder, and replaces the track in the list. If the track was already in Music.app, it is removed there first (playlist memberships in Music.app may be lost in the process), then the converted file is imported. If it was known in Rekordbox, TrackTab replaces the entry there: beat grid, phrases and cues are converted to the new format (Rekordbox plays each format with a different offset), playlists, My Tags, rating and colour are kept. If Rekordbox is open, this is queued and caught up on with the next “Write to Rekordbox”. The same applies to “Correct bitrate”.
- **Disabled:** The original stays untouched (file, library entry and Music.app link), the converted file is created next to it additionally and appears as a separate, new entry in the list (or in the single checks) — and is likewise newly imported into Music.app. Rekordbox stays untouched in this case.

## Single check of new files (not in the library)

The “Single checks” area is hidden at first. It appears as soon as you add a file via the “Open file” icon in the header or drag a file onto the page, and disappears again with “Clear list”.

For a file that is not yet in the library there are two different ways — both do **not** end up in the database and influence neither statistics nor export, but differ considerably in scope of functions:

- **Drag & drop** — if you drag an audio file onto the page, it is measured and shown immediately: a pure quick analysis. In the row only limited actions are available (Play, Delete, shop search).
- **“Open files”** — the “Open file” icon in the header (or the button in the Single checks area) opens a selection dialog. There you choose files, whole folders or both together; folders are searched including their subfolders. With more than 100 files TrackTab asks first, more than 2,000 at once are not possible. Each track appears in the list as soon as it has been measured; “Cancel” in the message stops early, and everything measured so far stays. Only this way do you get the full scope of functions: edit metadata, re-measure, convert, rename automatically and afterwards [add the track to the library](#adding-to-the-library).

The **Rules & issues** button sits before “Add to library”. It checks the selected files against the active [replace rules](#replace-rules) and the [issues](#issues-metadata-problems) that make sense before an import: all automatically fixable ones (control characters, spaces, Unicode, duplicate tags, genre code, ID3 version, web addresses, multiple spaces, key notation) and the ones switched on under ⚙ Settings → Title clean-up → More title checks (track number or artist in the title, remix notation, upper/lower case, quotation marks). The preview shows every change with before and after, each one can be unticked; with “Then rename the files automatically” ticked, the files are then renamed with the pattern from the settings. Anything that can only be fixed by hand (e.g. “Artist missing”, garbled umlauts) and all cover checks are left for the library. The “Issues” column of the single checks shows the same issues, and in the tags dialog “Use suggestion” below the affected field offers the cleaned value (the tooltip names the reason).

**Already in the library?** Every opened file is compared with the library right away, using the same rules as the [Duplicates](#the-sidebar) list. If a copy already exists there, the row gets a purple frame with the label **Already in library** (same audio) or **Already in library?** (only artist, title and length match). Hovering over the label lists the matches with format and bitrate. A click shows them in the library. After editing the tags or measuring again, the comparison is repeated.

![Single check via “Open files” with full scope of functions](docs/017-einzelpruefung.png)

*Added via “Open files”: full scope of functions.*

The difference at a glance — the same file once via drag & drop (limited actions), once via “Open files” (full action bar):

![Comparison drag & drop vs. “Open files”](docs/019-einzelpruefung-drag-and-drop-vs-datei-oeffnen.png)

*Drag & drop (bottom) compared with “Open files” (top).*

### Adding to the library

“Add to library” copies the selected files into the **TrackTab** folder inside your library folder (with several, the first one listed in the settings). TrackTab creates it the first time. The originals stay where they are.

- **With Music.app:** TrackTab passes on everything Music.app can play. Music.app stores the file in its media folder and sorts it by artist and album. TrackTab takes over the new location and moves its own intermediate copy to the Trash.
- **FLAC:** Music.app does not support this format. The file stays in the “TrackTab” folder and can be used normally in TrackTab and Rekordbox. It cannot go into a Music.app playlist; with linked playlists TrackTab leaves it out there.
- **Without Music.app:** All files stay in the “TrackTab” folder.

If the same audio is already in the library, TrackTab does not add the file again and tells you which track it is. If Music.app refuses a file, it stays in the “TrackTab” folder; “Details” in the message names the reason.

TrackTab does not move files you put into a library folder yourself. They appear under “New files” as usual.

## Comment field

TrackTab writes key, tempo, energy and other values to the comment following a pattern, for example `8A - 128 - E7 - Purchased at Beatport`. You set the pattern under ⚙ Settings → Files and comment → **Comment field**. If it is empty, TrackTab doesn't write comments.

| Placeholder | Value |
|---|---|
| `{key}` | key in your notation, e.g. `8A` |
| `{bpm}` | tempo, e.g. `128` |
| `{energy}` | TrackTab's energy, e.g. `E7` |
| `{energy_mik}` | Mixed In Key's energy, e.g. `Energy 7`. It uses a different scale than `{energy}` |
| `{mood}` · `{genre}` · `{year}` | mood, genre, release year |
| `{comment}` | your own text already in the comment |

![Settings: pattern for the comment field](docs/047-settings-kommentar.png)

- **It writes what is known.** A missing value is dropped along with its separator. If it turns up later, it is added: `E7` becomes `8A - 128 - E7` once Mixed In Key has supplied key and tempo. TrackTab doesn't have to measure anything itself; the tag fields take precedence.
- **Your own text stays.** It goes where the pattern has `{comment}`. Without `{comment}`, TrackTab leaves tracks with text of their own unchanged. `Energy 7` from Mixed In Key doesn't count as your own text and is removed.
- **Existing values:** “Keep” leaves what is in the comment and only adds missing values. “Update” takes the values from the tag fields.
- **Write automatically:** after an analysis, and during a scan when a value is added to an entry written by TrackTab. When off, TrackTab only writes from the “Issues” list.
- **Markers** such as `---` and `---MIXTAPE` are left alone, as are tracks of the **Genres without an entry** (default: Mixtape). You can change both lists. Recordings without a comment that are longer than ⚙ Settings → BPM, key and genre → “Skip longer files” allows (default: 10 minutes) stay empty.

Below the pattern you immediately see examples from your library and how many tracks differ, even before saving.

**Completing the library:** Under **Issues** there is a “Comment field” group. The sparkles on the bubble open a preview with the old and new comment. You can untick single tracks, and nothing is written until you confirm. A preview shows at most 1,000 tracks; open it again for the next ones. If tracks in the list are selected, it only covers those. Tracks whose BPM still contradicts the beat grid only appear once that is settled.

**Single track:** In the tags dialog the new comment appears as a suggestion below the “Comments” field. A click applies it; it is written when you save.

**Excluding a track:** The ignore icon on the badge or next to the suggestion in the tags dialog excludes a track from the pattern. The analyses then no longer write a comment to it either, and that still applies after you change the pattern. You find excluded tracks via the “Excluded from the pattern” bubble; the settings let you include all of them again at once.

If Mixed In Key also writes to the comment, switch that off there, otherwise the two overwrite each other.

## Renaming files automatically

Freshly bought tracks come, depending on the shop, with very different file names — the metadata in the file, however, is uniform. The “Rename files automatically” button in the single checks builds a uniform name from it, for all currently selected rows at once.

You set the pattern in the settings under **Files and comment → Name pattern**. Default:

```
{artist}_{title}_{bpm}_{key}_{bitrate}_{year}
```

Available placeholders: `{artist}`, `{title}`, `{album}`, `{albumartist}`, `{composer}`, `{genre}`, `{bpm}`, `{key}`, `{bitrate}`, `{year}`, `{samplerate}`, `{track}`.

This is how the names are built:

- **Underscore** separates the categories, **hyphen** the words within a category: `daft-punk_get-lucky_116bpm_8a_320kbps_2013.mp3`
- Everything lower case, umlauts spelled out (ä → ae), special characters become hyphens.
- A placeholder without a value drops its category **entirely** — no gap is left behind. With lossless formats (FLAC, WAV, AIFF, ALAC) there is no meaningful bitrate, so `{bitrate}` automatically drops there: `bicep_glue_130bpm_4a_2017.flac`
- TrackTab reads the key `{key}` from the file — it is there if Mixed In Key has analysed the track.
- If the target name already exists, `-2`, `-3` … is appended; the file extension is kept, the folder as well (nothing is moved).

Skipped are:

- **Files that already lie in one of your library folders.** There they are linked via their path (Music.app, Rekordbox, playlists) — a new name would tear these references apart. There is a path of its own that carries them along: see [Renaming library tracks](#renaming-library-tracks).
- **Files without artist and title.** A name made entirely of technical values (`320kbps.mp3`) says less than the existing file name.
- Files that already have exactly that name.

### Renaming library tracks

Tracks in the library list can also be renamed by the same pattern: in the row menu **Rename file** or as a bulk action for a selection. TrackTab carries along everything that hangs on the path:

![Row menu with the rename entry](docs/055-datei-umbenennen.png)

- **Database, playlists, favorite lists** — go along.
- **Music.app** — the track is re-pointed to the new file (playlists and play counts stay). If Music.app refuses, the renaming is taken back. This re-pointing has not yet been checked on real material — after the first renaming, look whether the track still plays in Music.app. After a later tag change, Music.app may re-sort the file in its media folder by itself if “Keep Music Media folder organized” is on there.
- **Rekordbox** — the path is corrected in the collection. If Rekordbox is running, the new path is only queued and written to the collection at the next “Write to Rekordbox” (quit Rekordbox first).

A progress notice shows how far the renaming is; at the end it says how many files were renamed and how many were skipped for which reason. The assignment in TrackTab is carried along immediately — playing, editing metadata, re-measuring and import keep working right away, without having to reopen the files.

## Statistics

The “Statistics” button in the header shows a year/month evaluation: how many actions (corrections, conversions, tag changes, covers, Trash, renamings, Rekordbox/Music.app sync, …) happened in which month, how much was listened to in total, and which titles, artists and genres had the most playing time. The most-played titles are sorted by number of plays (with a tie by listening time). A year dropdown switches between the years for which there is data; “Recalculate” updates the numbers immediately. For the most-played titles, “Create playlist from Top 50” creates a new playlist with up to 50 of the most-played titles of the chosen year. Correspondingly, “Create playlist from fully listened” creates a playlist from the titles listed there under “Most fully listened”. At the very bottom, “Actions this year” lists everything TrackTab changed, grouped by area and with a ring chart; hovering over an entry explains what it means. Below it, each area has its own card with its actions. The “Library” tab also shows how many tracks are in TrackTab and how many of them are in Music.app or Rekordbox – the latter two only when selected in the settings. Clicking a bar or a ring segment shows the exact values.

![Statistics dashboard](docs/013-statistik.png)

![Statistics: Library tab](docs/013-1-statistik-bib.png)

*Statistics, “Library” tab: formats, tag completeness, vintages and BPM distribution.*

The “Library” tab in the statistics window shows instead a snapshot of the holdings: track count, playing time, storage size and average length, formats, origin (see [Origin](#origin); tracks without an entry appear as “Unknown origin”), tag completeness (how many tracks have cover, genre, BPM, key, year and album artist), vintages, BPM and key distribution as well as additions per month and year according to Music.app. In addition come the coverage (in Rekordbox, in playlists, in favorite lists, hidden, confirmed as correct) and maintenance hints (tag issues, duplicate groups). Tracks without an added date from Music.app are missing from the additions and are explicitly mentioned there. The same numbers are output by `./run.command stats` in the terminal.

Clicking a bar in any chart (on both tabs) shows its exact values: period or range, count and share of the total, and for “Actions per month” also the month’s most frequent actions. Clicking the same bar again or anywhere else closes it.

If Rekordbox is chosen in the settings, the history is loaded from Rekordbox and you also get statistics.


![Statistics dashboard](docs/020-statistik-rekordbox.png)


*The statistics dashboard.*

## Genre, album, artist + correction suggestions

In the sidebar there is one list each for genre, album and artist — each shows the complete library grouped by the respective value, with its own column view, queue and export like any other list. In the list header a letter index appears: at the top an A–Z bar (digits and special characters under “#”, umlauts under their base letter; letters without entries are grey), below it one section per letter with all values as bubbles including count. A click on a letter jumps directly to the section; an “expand” link below enlarges the area when there are many values. The pencil icon on a bubble or on a group heading in the table opens the same rename dialog and renames the value for ALL affected tracks at once — written into the file tags themselves as well as, where applicable, into the Music.app import and into Rekordbox, so that all three places stay in step. For Rekordbox TrackTab queues the change; it is transferred with “Write to Rekordbox …” in the menu on the “Rekordbox” branch. For album the artist is also fixed, so that two albums of the same name by different artists are never mixed up by accident.

![Dialog for editing the metadata](docs/027-genre.png)
*All genres are shown as bubbles, with the number of affected tracks. With a click on a bubble it is applied as a filter for the list.*

At the top right of the list header, a toggle like Player/DJ/Edit switches between **A–Z** (all values as bubbles), **Suggestions** (with the number of open suggestions) and **Hidden**. The suggestions appear in the same place as the A–Z list: automatically detected, presumably related values (unnecessary space, upper/lower case, possible typo, possible variant like single/remix), each as a card with the reason. A click on a card first shows the affected tracks in the table below (preview, the card is highlighted, “End preview” cancels it). Below each suggestion are the two possible results as buttons (“Merge into …” with track count, invisible white space highlighted in colour): on a card without preview, the first click switches the preview on, only the next one writes the chosen value into all affected files. “Hide” moves a suggestion to “Hidden” (nothing is changed); there “Show again” brings it back.

![Dialog for editing the metadata](docs/028-album-clean-up-vorschlaege.png)
**Suggestions are shown and can be resolved individually.**

## Hiding tracks

The eye icon marks a track as a false alarm — it disappears from the key figures and the export. You find it in the **Hidden** list in the sidebar and show it again there with the same icon; nothing is lost in the process, the file itself is never touched.

## Deleted and moved files

If you delete a file outside TrackTab, its entry first stays as “File missing”; a button cleans up such entries. If an unusual number is missing or a whole music folder cannot be reached, it asks first. If Music.app moves or renames a file by itself after a tag change, TrackTab recognises this automatically and re-links the entry.

**Files missing in Rekordbox:** if a track is in Rekordbox, TrackTab updates its path there as well. If that fails (e.g. because Rekordbox was running and the entry could not be found later), a notice appears. Fix it via the menu on the “Rekordbox” branch → “Write to Rekordbox” → “Fix deleted/moved files”. The dialog walks you through up to four pages, with “Next”/“Back” or by clicking the step bar at the top (its number shows the selected out of all entries): **Moved** (new location found; “certain” via the Rekordbox ID or TrackTab's log, “estimated” via attributes – estimated ones are not pre-ticked), **Duplicate in Rekordbox** (Rekordbox already lists the file under a second entry; merging moves the playlist entries and removes the missing entry. Per track, two small waveforms show the hot cues and memory cues of both entries and you choose which to keep – with a different file format only those of the existing entry), **Ambiguous** (several files match: each file is shown with waveform, length, bitrate and the cues of the Rekordbox entry on it; if the cues sit on drops and breaks and none lies past the end of the file, it is usually the right one) and **Without file** (nothing found; ticked entries are removed from the Rekordbox collection, their analysis is backed up first). The last page, **Summary**, lists what “Apply” will write. If an entry says “Also missing in TrackTab”, run “Auto-Relocate” in TrackTab first.

## Orphaned folders

**⚙ Settings → Library → Orphaned folders** finds empty folders in your music folders (e.g. leftovers after deleting tracks in Music.app) and, after a confirmation, moves them to the Trash.

![Dialog for editing the metadata](docs/029-verweiste-ordner.png)
*Deleting orphaned folders.*

## Backup

When TrackTab is quit, a backup of your analysis data is created automatically. The last 3 backups and in addition one per day for 3 days are kept, and the same goes for the Rekordbox database, which TrackTab backs up before every change — so even after many sessions on the same day an older state remains. Anything beyond that is removed automatically. Backups are stored compressed and take up only about a fifth of the database’s size. If several backups are created within the same hour, only the last one counts. Via the settings, a backup can be created manually at any time or an earlier state restored; the current one is backed up separately beforehand. Only TrackTab’s own analysis data is affected — the backup does not touch your music files.

**If a library folder is not reachable** (external drive not connected), a scan does not clean up the tracks in it. The same applies if an unusually large number of files is missing at once. The tracks stay with the note “File missing”, the scan message names their number. If they really are deleted, you remove them via the button in the yellow notice bar.

**If you replace a file with another version** (same name, e.g. a better quality laid over it in Finder), TrackTab recognises this on the next scan from the audio content. Genre, mood, beat grid and phrases of the old file are then discarded and measured anew on the next analysis run. A pure tag change does not trigger this. Your own edits in the DJ view (cues, grid) stay — check them after a replacement.

**If writing tags is interrupted** (disk full, crash, drive disconnected), TrackTab restores the music file’s previous state, if necessary at the next start.

**Error log:** TrackTab writes unexpected errors into the file `errors.log` in the log folder (⚙ Settings → Backup and log → “Open log folder”). The file helps if something does not work and you want to report the error.

> **Still, remember:** TrackTab can edit, rename, re-encode or move your music files to the Trash. Back up your music library regularly and independently of TrackTab, so that an earlier state is always available if in doubt.

### Full backup

In addition to the daily database backup, **⚙ Settings → Backup and log → Full backup** saves everything to a folder of your choice, ideally on an external disk. Backup plans do this regularly; a one-time backup is there for everything in between. The local backups of TrackTab and Rekordbox continue unchanged.

![Settings: backup and log](docs/049-settings-backup.png)

| Part | Contents |
|---|---|
| `TrackTab.zip` | Database with playlists, watch lists, measurements and DJ data, settings, logs, your own models. Always included |
| `Rekordbox.zip` | Collection, playlists, cues, analysis files and artwork (if switched on) |
| `Musik/` | your music folders as normal files (if switched on). Later backups copy only what is new or changed |

**Backup plans**

**Add plan …** sets where to back up, what to include, how often, and how many backups to keep. You can create several plans, for example everything to one disk every week and only TrackTab and Rekordbox to another disk every month.

![Dialog for adding a backup plan](docs/043-backup-plan.png)

- **Schedule:** daily, weekly, every two weeks, monthly or manual only, while TrackTab is running. For weekly and every two weeks you can choose a day of the week, and for every schedule a time from which to back up. If TrackTab was not open on that date, it catches up the next time, even at a different time. After that your day of the week applies again.
- **Question before the start:** when a backup is due, TrackTab asks. You can back up right away, postpone it by 1 hour, 3 hours or until tomorrow, or skip it this time, in which case the next regular date applies. Your answer also counts if you quit TrackTab in between. If you do not answer, the backup starts on its own after 5 minutes. You can cancel it at any time.
- **First backup:** with a new plan it is due immediately, and TrackTab asks shortly after you save the plan, except with “Manual only”. **Back up now** starts immediately, using the saved settings of the plan.
- **Last backup:** each plan shows when the last complete backup was made, even if its disk is not connected at the moment.
- **Disk not connected:** TrackTab tells you at startup if a backup is due and asks once the disk is back. Other plans keep running.
- **One folder per plan:** two plans cannot back up to the same folder.
- **Backups to keep:** by default, 3 complete backups are kept; the oldest gives way to the new one.
- **Delete plan:** the backups of the plan stay on the disk.

![Prompt before a due backup](docs/060-backup-nachfrage.png)

*TrackTab asks before a due backup starts.*

**One-time backup**

**One-time backup …** creates a separate folder in the folder you choose, named “TrackTab-Backup one-time” plus date and time, for example before a move or to put away. It is an entirely new backup each time, so with music it takes as long as the first time. At the end, TrackTab only reports that it has finished. The backup does not appear in the list, and your plans do not change. If something could not be backed up, TrackTab gives the reason and adds “(incomplete)” to the folder name. If you cancel, nothing is left behind.

**What the backup folder looks like**

```text
TrackTab-Backup/<name of your Mac>/
  2026-12-31-1900/    one folder per backup: TrackTab.zip, Rekordbox.zip, manifest.json
  Files/              your audio files, stored once for all backups
    Music/            one subfolder per music folder, with its name
    _Rekordbox/       only tracks in Rekordbox that are outside your music folders
  Files-Archive/      files deleted from your library, for 30 days
  music.json          which music folder is stored where
  copied.json         what has already been copied
  mac.json            which Mac the folder belongs to
  README.txt          explains this layout
```

TrackTab, Music.app and Rekordbox use the same files, so each track is in the backup only once. Without Rekordbox, `Rekordbox.zip` and `_Rekordbox` are missing; without music, `Files` and `Files-Archive`. Backups with the earlier German names (`Musik`, `Musik-Archiv`) can still be read, and the next backup with music renames them.

![Backup plan with three existing backups](docs/062-backup-plaene.png)

*A plan with its existing backups.*

**For all backups**

- **Only new files are copied:** new files are added, changed ones overwrite the previous copy, everything else is left alone. While copying, TrackTab shows how many files are unchanged next to the new and changed ones.
- **History:** under “History”, each plan lists its last 30 runs with result and reason, including cancelled ones. The entry stays even after the backup itself has been replaced by a newer one.
- **Confirm the result:** how a run ended is shown below the plan until you click **OK**.
- **Verify** reads a backup back completely and compares checksums, for music the number and size of the files. This tells you whether the backup is readable and complete. This also happens automatically after every backup.
- **Delete:** the trash icon next to an existing backup deletes it permanently after a prompt. The music copy stays, all backups share it.
- **Compare** (with Rekordbox) shows what has changed in Rekordbox since the backup: tracks, playlists, cues, beatgrids and My Tags. It only reads.
- **Deleted music:** anything deleted from the library moves to `Files-Archive` in the backup for 30 days. If an unusual number of files is missing at once, the music copy is left alone and TrackTab asks.
- **Files that cannot be read** are reported and the rest is backed up. Their last copy in the backup stays. The backup then counts as incomplete and is tried again the next day.
- **Time left:** while copying music you see how many files are done and roughly how long it will still take. The estimate appears after about 10 seconds. During the other steps you see how long the last backup took.
- **Progress under the title:** when the settings are closed, the progress is shown under the TrackTab logo, even alongside a running scan. Click it to go to the backup, where you can cancel it.
- **Browser closed:** the backup runs in TrackTab, not in the browser, so it continues. When you open the page again, you see the current progress.
- **Sleep:** TrackTab keeps the Mac awake during a backup. If you close the lid of a MacBook, the backup pauses and continues afterwards. If the disk was disconnected in the meantime, it stops, and TrackTab asks again later.
- **Crash or power failure:** your music and earlier complete backups are not affected. TrackTab reports the interruption at the next start. If the backup was due, it asks shortly afterwards and copies only the music that is still missing. A one-time backup starts over; the next one-time backup in the same place removes the folder marked “(unfinished)”.
- **Quitting:** while a backup or a restore is running, TrackTab cannot be quit. Wait until it has finished, or cancel it. If you click **Quit**, TrackTab takes you to the running task with its **Cancel** button. Logging out or shutting down the Mac is held up for that time as well.
- The backup is **not encrypted**. Anyone who has the disk can read everything.

---

## Moving to a new Mac

This also covers a different user account, a different music folder or a new disk. Playlists, measurements, watch lists and DJ data are kept; nothing has to be measured again.

![Dialog for reading a backup and moving](docs/044-umzug.png)

**On the old Mac**

1. In TrackTab, go to **⚙ Settings → Backup and log → Full backup**, open **One-time backup …**, choose a folder on an external disk, switch on Rekordbox and music, and click **Back up now**. If a plan with Rekordbox and music already backs up to that disk, **Back up now** on that plan is enough.
2. Quit Rekordbox once and open it again so that the latest changes are saved. Then, in Rekordbox, run **File → Library → Backup Library**. You need this backup to fill Rekordbox on the new Mac. Quit Rekordbox afterwards.
3. Do not erase the old Mac until you have checked everything on the new one.

**On the new Mac**

1. Install Rekordbox and TrackTab. Rekordbox should be at least as new as on the old Mac.
2. In Rekordbox, run **File → Library → Restore Library**, then quit Rekordbox. It is normal for tracks to show as missing at this point.
3. In TrackTab, open **⚙ Settings → Backup and log → Read backup / move …** and choose the backup folder. If it holds backups from several Macs, choose the folder with the old Mac’s name. A single `TrackTab.zip` or a database backup (`.db`, `.db.zst`) works too.
4. **Music folders:** if you have already copied the music, choose the new folder. Otherwise TrackTab copies it from the backup; it never overwrites existing files.
5. **Match:** TrackTab finds the file for every track, even if it was renamed or moved. You decide the uncertain cases yourself. Tracks without a file are kept with all their data.
6. **Apply** replaces the database on this Mac. The current state is backed up first. Up to this point you can cancel the move at any time without consequences.
7. **Check Rekordbox**, then **Correct paths**. Only the file paths change, and a backup is made first. **Compare with the backup** shows whether playlists, cues and beatgrids are complete.
8. **Finish move.**

While the move is open, scanning, tag changes and syncing with Music.app and Rekordbox are locked. You can quit TrackTab in between and continue later.

**What TrackTab may find in Rekordbox**

| Rekordbox is … | What happens |
|---|---|
| restored from the backup | paths are corrected |
| still empty | TrackTab changes nothing and asks you to restore the Rekordbox backup first |
| filled again with the same music | the paths are already right, there is nothing to correct. Playlists and cues from the old Rekordbox are then missing |
| a different collection | TrackTab changes nothing |

This has been tested with Rekordbox 7.3.0 (7.3.0.0379). With another version TrackTab points this out and asks; if it is older than the one in the backup, it does not write. If the installed Rekordbox is older than the one in the backup, or is not found, TrackTab already says so when you choose the backup.

**TrackTab version:** A backup from an older version can always be read. TrackTab refuses one from a newer version until you have updated TrackTab, also when you restore a single database backup. Database backups from before version 2.6.0 do not contain a version yet and are read without this check.

---

## Limits

- A low cutoff value can also come from a band-limited master, a vinyl rip or an old recording — TrackTab delivers a review list, not a verdict.
- AAC files: the limits are measured on Apple’s encoder (Music.app/iTunes). A 128 source cannot be reliably told apart from a 160 there, because Apple shifts the low-pass by a good 1 kHz depending on the music. A genuine 256 file from Apple often has no hard edge at all. If a loud file was re-encoded with a tool that converts to 16 bit along the way (e.g. ffmpeg with Apple’s encoder, often libfdk_aac too), overdrive can mask the earlier edge. TrackTab usually does not recognise such cases.
- 224 kbps and 256 kbps cannot be told apart.
- The Trash cannot be emptied from within TrackTab — that is deliberately left to the Finder.
- Playback in the player depends on the browser: AIFF and ALAC only play reliably in Safari (see [Supported file formats](#supported-file-formats)).
- TrackTab passes tag changes on to Music.app when saving (title, artist, album, album artist, composer, genre, year, BPM as a whole number, comment, track number, compilation). Music.app has no field for key and mood. If Music.app moves the file into a new folder while doing so, TrackTab follows the new path. If TrackTab cannot find a track in Music.app, a notice appears and the old tags remain there.
- Online metadata suggestions rarely deliver a BPM.
