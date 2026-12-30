# Quick start

*Deutsche Fassung: [quickstart.de.md](quickstart.de.md)*

Getting started has two parts. You can stop after the first one and do the second later; nothing gets lost.

| | What you have afterwards | Effort |
|---|---|---|
| **[Part 1: Simple start](#part-1-simple-start)** | You see your music in TrackTab, play it and put together playlists. | a few minutes |
| **[Part 2: Working with measurements](#part-2-working-with-measurements)** | In addition, a quality check with review lists, loudness, BPM, key, genre and mood. | minutes to hours of computing time, depending on the size of your library |

Everything is described in detail in the [manual](manual.md). The screenshots show the German interface; TrackTab itself is also available in English.

---

## Part 1: Simple start

### 1. Install

Download the ready-made app (`.dmg`), drag it into “Applications” and allow it once at the first start. The exact steps are under [Installation via .dmg file](installation.md#1-installation-via-dmg-file-macos). You will also find the ways for older Macs and for the terminal there.

### 2. Choose your music folders

Open the [settings](manual.md#settings) via the gear icon at the top right. On the **Library** page, enter the folders that contain your music. The default is `~/Music/Music`, the usual folder of Music.app. If your music is there, you do not have to change anything here. Leave **Watch folders automatically** switched on so that TrackTab finds your files by itself.

![Settings: music folders](docs/quickstart/02-1-quick-start-bibliothek-ordner.png)

If you changed something, click **Save**.

### 3. Add your files

After a short while, the line below the title shows how many new files TrackTab has found. The list stays empty until you click **Add**.

![Notice about new files with the “Add” button](docs/quickstart/03-1-quick-start-neue-dateien.png)

In the “Scan library” window all measurements are switched on. You need none of them for the simple start: **switch off all four** and click **Add**. TrackTab then only reads title, artist, cover and the other details from the files.

![Adding files without measurements: all four switches are off](docs/quickstart/03-2-quick-start-aufnehmen.png)

Your tracks are now in the list. The status **Unclear** and the zeros in the measurement columns are normal: nothing has been measured yet.

![The library after adding the files](docs/quickstart/04-quick-start-dateien.png)

### 4. Create a playlist

1. In the sidebar on the left, move the pointer over **TrackTab**, click **“…”** and choose **New playlist**.
2. Enter a name and click **Save**.

   ![Dialog “New playlist”](docs/015-neue-plalist.png)

3. Put tracks into it: drag them from the list onto the playlist. Or tick several tracks and click **Add to playlist** under “Playlists” in the bar above.

   ![Several tracks selected, with the bar and “Playlists” above](docs/quickstart/05-1-quick-start-playlist-auswahl.png)

Clicking the playlist in the sidebar shows its tracks. You change their order by dragging.

![A playlist with its tracks](docs/quickstart/05-2-quick-start-playlist.png)

**Done.** More on this: [Playlists and folders](manual.md#playlists-and-folders), [Searching and filtering](manual.md#searching-and-filtering), [The media player](manual.md#the-media-player).

### 5. Connect Music.app and Rekordbox (optional)

If you use one of the two programs, it is best to connect it only now, after your files have been added:

1. In the settings, open the **Music.app** or **Rekordbox** page on the left under “Connections”, select the program there and click **Save**.
2. A separate branch with the program’s playlists appears in the sidebar. Click **“…”** there and choose **Sync with Music.app** or **Sync with Rekordbox**.

![Settings: selecting Music.app](docs/quickstart/02-2-quick-start-externe-programme.png)

> [!important]
> Once Music.app is connected, TrackTab also adds new files there when you add them to the library. If Music.app copies them into its own media folder and that folder is inside your music folders, TrackTab keeps the track under the copy and **moves the original to the Trash**. Whether files are copied is set in Music.app under Settings → Files. Details: [Scanning the library](manual.md#scanning-the-library).

---

## Part 2: Working with measurements

TrackTab measures your files, sorts them into review lists and fills in details such as BPM and key. You need part 1 and some computing time.

### 1. Choose your goal

You do not have to measure everything. Which switches you need depends on what you want to do:

| I want to … | What you need |
|---|---|
| know whether the quality of my files is right | **Cutoff & quality** |
| see how loud my tracks are in comparison | **Loudness** |
| DJ | **BPM & key**, then analyse [beat grid and phrases](manual.md#beat-grid-and-phrases) in the DJ view or take them from Rekordbox |
| build sets with the [playlist generator](manual.md#playlist-generator) | **BPM & key** and **Genre, mood & energy** |

Starting with just **Cutoff & quality** is a good choice. For 5,000 tracks this takes roughly an hour, all four measurements together more like seven to eight. How fast it really is depends on your Mac.

### 2. BPM and key: existing values

Do your files already contain BPM and key, for example from Mixed In Key? They are kept: TrackTab only fills empty fields. If TrackTab’s measured values are to replace existing ones, open the **BPM, key and genre** page in the settings and set “Write to key field” and “Write to BPM field” to **Yes**.

![Settings: BPM, key and genre](docs/041-genre-tonart-bpm-settings.png)

### 3. Measure

Click the database icon at the top right and choose the **Update** tab. Switch on what you need and click **Update**.

![Scan library, “Update” tab](docs/008-scan-bibliothek.png)

**Update** fills in what is still missing, so you can add further measurements at any time. You only need the **Full** tab if everything is to be measured again. When new files arrive later, all measurements are switched on again in the window for adding them, and you switch off what you do not want.

You can leave the limits used for the rating as they are to begin with. They can be changed in the settings on the **Quality check** page.

### 4. Look at the review lists

The sidebar contains the folder **Review lists**. Your tracks are sorted there by result:

| List | Meaning | What you can do |
|---|---|---|
| **OK** | The file sounds as good as its bitrate promises. | nothing |
| **Suspicious** | There are signs of a poorer source. | [listen](manual.md#listening-with-the-waveform) and decide for yourself |
| **Fake** | The file was very probably upscaled from a poorer source. | listen, ideally get a new copy or [re-encode to an honest bitrate](manual.md#correcting-the-bitrate) |
| **Unclear** | Not measured or not conclusive. | measure it or listen |
| **Duplicates** | Tracks that exist more than once. | compare and tidy up |
| **Issues** | Missing or unusual details in the tags. | [correct them](manual.md#issues-metadata-problems) |

**Duplicates** and **Issues** fill up even without measurements, so you will find them right after part 1.

The result is a hint, not a judgement. An old recording or a vinyl rip can stand out even though the file is fine. You can [hide](manual.md#hiding-tracks) such tracks or [correct them manually](manual.md#the-button-bar). More on this: [Is the bitrate correct?](manual.md#is-the-bitrate-correct)

### 5. If you want more

- **Set up a backup:** Once you have put work into playlists and tags, a [full backup](manual.md#full-backup) to an external drive is worth it.
- **Set cues automatically:** [Auto Cue](manual.md#auto-cue) learns from your own cues and needs a trained or imported model for that.
- **Separate vocals and accompaniment:** For [stems](manual.md#creating-stems-acapella--instrumental) you load a model once in the settings (around 170 MB).

Everything else is in the [manual](manual.md).
