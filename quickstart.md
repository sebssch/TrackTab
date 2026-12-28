# Quick start

*Deutsche Fassung: [quickstart.de.md](quickstart.de.md)*

The five steps from download to your first checked library. Details on each step are in the [manual](manual.md) and in [installation.md](installation.md).

---

## 1. Install

Choose one of the three ways — the ready-made app is the easiest start, entirely without the terminal:

- **Ready-made app (.dmg)** — [installation.md](installation.md#1-installation-via-dmg-file-macos)
- **Own app build** — [installation.md](installation.md#2-your-own-app-build-compiling-from-source)
- **Terminal** — [installation.md](installation.md#3-running--operating-from-the-terminal)

## 2. Start & settings

On first start the library is still empty. Under the gear icon, open the [settings](manual.md#settings) and set at least:

- **Library** — your music folders (page “Library”).
![Library folders](docs/quickstart/02-1-quick-start-bibliothek-ordner.png)


- **Music.app and Rekordbox** — if you use them: select the program on the **Music.app** or **Rekordbox** page, on the left under “Connections”, so that TrackTab can sync with it and show the matching lists and buttons. If you use Music.app, also enable in Music.app itself (Settings → Files) “Keep Music Media folder organized” and “Copy files to Music Media folder when adding to library”. If Music.app copies a new file there, TrackTab keeps the track under the copy and moves the original to the Trash (details in the [manual](manual.md#settings)).
![Music.app and Rekordbox](docs/quickstart/02-2-quick-start-externe-programme.png)

## 3. Adjust verdict, loudness etc. or keep the defaults

The analysis thresholds (cutoff/class limits, LUFS reference range) are sensibly calibrated out of the box — to get started it is enough to leave them untouched. If you like, adjust them in the settings on the **Quality check** page; see [Is the bitrate correct?](manual.md#is-the-bitrate-correct) and [Loudness of tracks](manual.md#loudness-of-tracks). New class limits and loudness values apply as soon as you save. Only the measuring values in the **Analysis** group need a full scan (tab “Full”) before they affect tracks that have already been checked.

![Quality check settings](docs/quickstart/03-quick-start-analyse.png)

## 4. Scan the library

As soon as the music folders are set, TrackTab finds the files in them by itself: below the title it shows “… new files found”, and a red dot appears on the database icon at the top right. **Add** (or a click on the database icon) opens “Scan library” on the **New files** tab, which measures them and adds them to the library. With a large library it pays to measure only “Cutoff & quality” the first time and catch up on the rest later with the **Update** tab — from then on it measures changed files and fills in missing measurements. Details: [Scanning the library](manual.md#scanning-the-library).

![Notice about new files](docs/057-neue-dateien.png)

![Scan](docs/008-scan-bibliothek.png)


## 5. Get going

The result is a review list, not a verdict — after the scan you see the tracks per verdict (OK/Suspicious/Fake/Unclear) in the fixed **Review lists**. From here:

- Listen to conspicuous tracks and judge them — see [Is the bitrate correct?](manual.md#is-the-bitrate-correct) and [Listening with the waveform](manual.md#listening-with-the-waveform).
- [Hide](manual.md#hiding-tracks) false hits or [correct them manually](manual.md#the-button-bar).
- [Re-encode lossy tracks directly to an honest bitrate](manual.md#correcting-the-bitrate).

For everything else (playlists, editing tags, converter, statistics, …) the [manual](manual.md) is the complete reference.
