# Installation

*English version: [installation.md](installation.md)*

Für die meisten reicht **Abschnitt 1**: App laden, in „Programme“ ziehen, einmal freigeben. Danach geht es mit dem [Schnellstart](quickstart.de.md) weiter.

| Variante | Für wen |
|---|---|
| **[1. Fertige App (.dmg)](#1-installation-via-dmg-datei-macos)** | Alle mit einem Apple-Silicon-Mac (M1 oder neuer) und aktuellem macOS. Kein Terminal nötig. |
| **[2. Eigener App-Build](#2-eigener-app-build-kompilierung-aus-dem-quellcode)** | Fortgeschrittene, die die App selbst aus dem Quellcode bauen möchten. |
| **[3. Terminal](#3-ausführung--betrieb-über-das-terminal)** | Fortgeschrittene, außerdem Intel-Macs und ältere macOS-Versionen. |

Du brauchst nur eine der drei Varianten. Wie du TrackTab danach bedienst, steht im [Handbuch](manual.de.md).

---

## 1. Installation via .dmg-Datei (macOS)

Die einfachste Variante: eine fertig gepackte App, kein Terminal nötig. Voraussetzung ist ein Mac mit Apple-Silicon-Prozessor (M1 oder neuer) — auf einem Intel-Mac läuft diese Variante nicht, dort Abschnitt 2 oder 3 verwenden.

Die App läuft ab der macOS-Version, auf der sie gebaut wurde; Version 2.6.0 braucht **macOS 27**. Auf einem älteren System Abschnitt 3 verwenden.

1. Die `.dmg`-Datei vom [aktuellen Release](https://github.com/sebssch/TrackTab/releases/latest) laden und doppelklicken — öffnet automatisch ein Fenster mit der App und einer Verknüpfung „Programme".
2. `TrackTab.app` auf die Verknüpfung „Programme" ziehen.
3. `TrackTab.app` im Programme-Ordner doppelklicken. macOS meldet beim **ersten** Start, dass es die App nicht überprüfen konnte (sie ist nicht signiert) — *Fertig* klicken, nicht *In den Papierkorb legen*.
4. **Systemeinstellungen → Datenschutz & Sicherheit** öffnen, nach unten scrollen und neben dem Hinweis zu TrackTab *Dennoch öffnen* wählen, dann bestätigen. Das ist nur einmal nötig. Der frühere Weg über Rechtsklick → *Öffnen* funktioniert seit macOS 15 nicht mehr.

ffmpeg/ffprobe sind in dieser Variante bereits enthalten — im Gegensatz zu Abschnitt 2 muss nichts zusätzlich installiert werden.

Die BPM-/Tonart-Analyse ist in der App enthalten (libsonare), ebenso die Genre-/Stimmungs-Analyse samt Modellen (onnxruntime, Essentia-Modelle; benötigt macOS 14) ebenso das Phrasenmodell für Beatgrid & Phrasen und das Auto-Cue-Training. Das Stem-Trennmodell (Demucs, ~170 MB) ist aus Lizenzgründen nicht enthalten: Es wird in den Einstellungen unter „Stems“ einmalig geladen, bis dahin sind die Stem-Funktionen ausgeblendet.

Deine Daten (Datenbank, Einstellungen, Backups) liegen in `~/Library/Application Support/TrackTab/`, nicht in der App.

**Wie es weitergeht:** Der [Schnellstart](quickstart.de.md) führt dich in wenigen Minuten bis zur ersten Playlist. Messungen und Prüflisten kannst du danach in Ruhe dazunehmen.

**Aktualisieren:** TrackTab meldet beim Start eine neue Version auf GitHub (abschaltbar unter Einstellungen → Darstellung und Suche → „Beim Start nach Updates suchen“). Zum Aktualisieren TrackTab beenden, die neue `.dmg` öffnen und `TrackTab.app` wie oben in „Programme“ ziehen; die vorhandene App ersetzen. Deine Daten bleiben dabei erhalten. macOS kann die Freigabe aus Schritt 4 danach erneut verlangen.

---

## 2. Eigener App-Build (Kompilierung aus dem Quellcode)

Diese Variante erzeugt eine doppelklickbare App, mit der du TrackTab danach komplett ohne Terminal benutzen kannst.

### Voraussetzungen für den Build

- macOS 13 oder neuer
- Python 3.12 oder neuer
- `ffmpeg`/`ffprobe` im PATH (per Homebrew: `brew install ffmpeg`)

### Vorgehen

1. Repository herunterladen bzw. klonen.
2. Im Terminal in den Projektordner wechseln und den Build-Befehl ausführen:

   ```bash
   ./build_app.sh
   ```

3. Das erzeugt `dist/TrackTab.app` — eigenständig, ohne dass Python, eine virtuelle Umgebung oder Homebrew auf dem Zielrechner installiert sein müssen. Zusätzlich legt der Build eine Verknüpfung `TrackTab` in `/Applications` an.
4. Die App per Doppelklick starten. Sie sucht sich automatisch einen freien Port, startet ihren eigenen Server im Hintergrund und öffnet den Report im Standardbrowser.

Das Bundle ist nicht signiert. Auf einem fremden Mac muss es beim ersten Start wie in Abschnitt 1, Schritt 4 freigegeben werden.

**Ab welchem macOS die App läuft,** gibt der Build am Ende aus und trägt es in die App ein. Es hängt an Python und ffmpeg des bauenden Macs: Homebrew baut beides nur für die eigene macOS-Version. Woran es liegt, zeigt

```bash
.venv/bin/python min_macos.py dist/TrackTab.app
```

Für ältere Systeme eine zweite Umgebung mit dem Python von python.org anlegen, ein statisches `ffmpeg`/`ffprobe` nach `vendor/` legen und mit `TRACKTAB_VENV=.venv-build ./build_app.sh` bauen. Für eine Weitergabe `./package_dmg.sh` und `./package_sources.sh` mit derselben Angabe aufrufen, sonst passt das Quellarchiv nicht zur App.

**Feste Paketversionen:** `requirements.lock` nennt jede Version samt Prüfsumme, `requirements-build.lock` dasselbe für die Werkzeuge zum Bauen. Weicht eine geladene Datei ab, bricht die Installation ab. Der Build prüft, ob die Umgebung diesem Stand entspricht. Neue Versionen erst prüfen, dann mit `.venv/bin/python lock_requirements.py` festhalten. Die Analyse-Modelle prüft `fetch_models.sh` gegen `model_checksums.txt`.

Ein eigener Build nutzt einen eigenen Datenordner (`TrackTab-Build` statt `TrackTab` unter `~/Library/Application Support/`) und einen eigenen Port-Bereich — auch wenn er über die Verknüpfung in `/Applications` gestartet wird. Er läuft also unabhängig von und gleichzeitig zu einer per .dmg installierten Version (siehe oben), mit eigener, zunächst leerer Bibliothek.

**Beenden:** über den Button **Beenden** in der Oberfläche, per `Cmd+Q` oder per Rechtsklick auf das Dock-Symbol → *Beenden*. Nur das Browser-Fenster zu schließen beendet die App **nicht** — sie läuft dann im Hintergrund weiter (erkennbar am Dock-Symbol) und ein Scan wird dadurch nicht unterbrochen.

Nach einer neuen Version des Quellcodes einfach `./build_app.sh` erneut ausführen — die App erkennt eine geänderte Oberfläche automatisch und aktualisiert sich beim nächsten Start selbst.

---

## 3. Ausführung & Betrieb über das Terminal

### Voraussetzungen

- macOS 13 oder neuer
- Python 3.12 oder neuer
- `ffmpeg`/`ffprobe` im PATH
- Optional: `libsonare` für die BPM-/Tonart-Analyse (kommt über `requirements.txt` automatisch mit; das PyPI-Wheel gibt es nur für Apple Silicon — auf einem Intel-Mac läuft TrackTab ohne diese Funktion)
- Optional: `onnxruntime` und die Essentia-Modelle für Genre, Stimmung und Energie. `onnxruntime` kommt über `requirements.txt` mit (nur Apple Silicon, macOS 14+), die Modelle (~21 MB) lädt einmalig `./fetch_models.sh` nach `vendor/models/essentia/`; `./build_app.sh` erledigt das selbst. Ohne beides läuft TrackTab ohne diese Funktion.
- Optional: das Demucs-Modell für die Stem-Trennung (Acapella/Instrumental, ~170 MB, nutzt dasselbe `onnxruntime`). Es wird in den Einstellungen unter „Stems“ geladen (Ablage in `models/demucs/` im Datenordner, nicht im Bundle); ein vorhandenes `vendor/models/demucs/` wird im Entwicklungsbetrieb weiter genutzt. Ohne das Modell sind die Stem-Funktionen ausgeblendet.
- Auto Cue bringt kein Modell mit: Jede Installation trainiert ihr eigenes aus den eigenen Hand-Cues (in der App oder mit `./run.command autocue-train`, siehe „Auto Cue neu trainieren“) oder importiert eines als ZIP. Ein früher genutztes `vendor/models/autocue/` liest TrackTab nicht mehr; liegt es noch dort, gehört es weg, sonst packt `build_app.sh` es unnötig mit in die App.
- Optional: das Phrasenmodell `vendor/models/phrases/phrases.onnx` für „Beatgrid & Phrasen“ (nutzt dasselbe `onnxruntime`). Es stammt aus GlideMix (GPL) und liegt nicht im Repository (`vendor/` ist ausgeschlossen); `./fetch_models.sh` zieht es einmalig aus dem GlideMix-1.3.0-Quellarchiv, das dem Quellarchiv jedes TrackTab-Releases beiliegt (Download rund 180 MB, das Modell selbst 1,2 MB; liegt `vendor/sources/GlideMix-1.3.0-source.tar.xz` schon da, ohne Download), `./build_app.sh` erledigt das selbst. Liegt die Datei dort, wird sie beim Bauen mit in die App gepackt. Ohne das Modell ist die Funktion ausgeblendet.
- Optional: `libomp` (OpenMP) für das Auto-Cue-Training über LightGBM: `brew install libomp`. Ohne gibt es kein Training, Auto Cue selbst läuft trotzdem.
- `osascript` (in macOS bereits enthalten; wird für Papierkorb, Finder-Integration, externe Programme und Dialoge genutzt)

### Einrichtung

1. Repository herunterladen bzw. klonen.
2. Im Terminal in den Projektordner wechseln und starten:

   ```bash
   ./run.command
   ```

   Beim ersten Start wird automatisch eine eigene, isolierte Python-Umgebung (`.venv`) angelegt und alle benötigten Python-Pakete werden installiert. Jedes Paket wird dabei mit einer festgehaltenen Prüfsumme verglichen. Das klappt mit Python 3.12 bis 3.14; für neuere Fassungen gibt es noch nicht alle Pakete (`brew install python@3.14`). Bewusst ohne Prüfung geht es mit `TRACKTAB_UNPINNED=1 ./run.command`.
3. Fehlt `ffmpeg`, bricht `run.command` mit einem Hinweis ab. Nachinstallieren per Homebrew:

   ```bash
   brew install ffmpeg
   ```

   Danach `./run.command` erneut starten.
4. Ohne weitere Angaben läuft jetzt der komplette Durchlauf: die Bibliothek wird analysiert, der Report erzeugt und im Browser geöffnet.

### Befehle

Alle Befehle laufen über `./run.command <Befehl>`:

| Befehl | Zweck |
|---|---|
| *(ohne Angabe)* | Kompletter Durchlauf: Analyse, Report, Browser |
| `scan` | Bibliothek analysieren (inkrementell — nur Neues/Geändertes wird gemessen; neue Dateien nimmt der Befehl direkt auf, anders als der Tab „Update“ in der App) |
| `scan --limit 200` | Testlauf über nur 200 Dateien |
| `scan --force` | Cache ignorieren, alle Dateien neu messen |
| `scan --prune` | Einträge zu inzwischen gelöschten Dateien aus der Datenbank entfernen |
| `scan --genremood` | Danach Genre, Stimmung und Energie für alle Dateien ohne Ergebnis analysieren und fehlende BPM/Tonart ergänzen |
| `scan --covers` | Nur Cover-Abgleich mit Music.app für alle bekannten Dateien ohne Cover, kein Neu-Scan der Audiodateien |
| `scan "/Pfad/zum/Ordner"` | Nur einen bestimmten Ordner prüfen |
| `check "/Pfad/Datei.mp3"` | Eine einzelne Datei im Detail direkt im Terminal prüfen |
| `report` | Report-Dateien (HTML, CSV, M3U) aus dem aktuellen Datenbankstand neu erzeugen |
| `serve` | Weboberfläche öffnen |
| `serve --port 9000` | Weboberfläche auf einem anderen Port öffnen, falls 8756 belegt ist |
| `serve --no-open` | Weboberfläche starten, ohne automatisch den Browser zu öffnen |
| `reclassify` | Bewertungen anhand geänderter Einstellungen neu bilden, ohne die Dateien erneut zu messen |
| `recheck-tags` | Tags neu lesen und Auffälligkeiten neu bewerten, ohne die Dateien erneut zu messen |
| `stats` | Zusammenfassung der Bewertungen anzeigen |
| `calibrate` | Regressionsprüfung: erzeugt Testdateien aus der eigenen Bibliothek und prüft, ob die Erkennung sie korrekt wiedererkennt |
| `backup create` | Backup der Analysedaten jetzt erstellen |
| `backup list` | Vorhandene automatische Backups anzeigen |
| `backup restore <Datei>` | Analysedaten aus einem Backup wiederherstellen (der bisherige Stand wird davor selbst gesichert) |
| `backup full [--plan NAME] [--music]` | Komplettes Backup nach einem Backup-Plan aus den Einstellungen, auf Wunsch mit Musikdateien. `--plan` ist nur bei mehreren Plänen nötig |
| `backup check <Ordner>` | Ein komplettes Backup prüfen |
| `autocue-train` | Auto Cue neu trainieren (siehe unten) |
| `autocue-eval` | Auto-Cue-Modelle auf der Prüfliste bewerten, ohne zu trainieren |

Beenden der Weboberfläche: `Strg+C` im Terminal, oder der Button **Beenden** rechts oben in der Oberfläche.

### Auto Cue neu trainieren

In der App geht das unter Einstellungen → Auto Cue → **Training** (siehe [Handbuch](manual.de.md#auto-cue)). Im Entwicklungsordner gibt es denselben Ablauf als Befehl, der mit den Daten jeder TrackTab-Instanz arbeiten kann, auch mit denen der installierten App. LightGBM steht in `requirements.txt` und braucht die OpenMP-Bibliothek aus Homebrew:

```bash
brew install libomp
```

Dann die Vorlage kopieren und anpassen (die eigene Datei wird nicht eingecheckt):

```bash
cp autocue-train.example.yaml autocue-train.yaml
```

Darin stehen der Datenordner der TrackTab-Instanz, deren Tracks und Hand-Cues gelernt werden (`installed` für die installierte App, `dev` für den Entwicklungsordner oder ein Pfad), die Playlist **Training** (daraus wird gelernt, je mehr Tracks, desto besser) und die Playlist **Prüfliste** (daran wird gemessen, nie gelernt). Beides sind normale TrackTab-Playlisten dieser Instanz und dürfen keinen Track gemeinsam haben. Was gelernt wird, kommt wie in der App aus der Slot-Belegung der Instanz; `label_slots` setzt zum Ausprobieren eine feste Hot-Cue-Zuordnung, `name` den Namen des Modells. Mindestens eine Stelle muss als Rolle auf einem Hot Cue liegen, am besten der letzte Drop und Break 1. Das neue Modell kommt nach Rückfrage in die Modellliste dieser Instanz und wird dort ausgewählt (der frühere Eintrag `targets` mit dem Ziel `vendor` entfällt, ein mitgeliefertes Modell gibt es nicht mehr). Dann:

```bash
./run.command autocue-train
```

Gelernt wird aus den von Hand gesetzten Hot Cues (nach der Slot-Belegung) und den Memory Cues (aus der DJ-Ansicht bzw. aus Rekordbox nach „Mit Rekordbox abgleichen“), auf TrackTabs Beatgrid und Phrasen. Fehlt ein eigenes Beatgrid, übernimmt der Lauf das aus Rekordbox in die Datenbank der Instanz. Cues im Ausklang am Trackende zählen nicht.

Der erste Lauf über rund 4.000 Tracks dauert etwa eine Stunde; Protokoll, Modell und ZIP jedes Laufs liegen im Entwicklungsordner unter `autocue-training/runs/<zeit>/`, Datensatz und Zwischenstände in `autocue-training/` im Datenordner der Instanz; beides ist von git ausgeschlossen. Danach rechnet der Export nur Geändertes neu. Am Ende stehen neues und aktives Modell auf der Prüfliste nebeneinander (beim ersten Modell der Instanz nur das neue); zusätzlich entsteht `autocue-modell-<zeit>.zip`, die sich in jeder TrackTab-App unter Einstellungen → Auto Cue → **Modell importieren …** einspielen lässt. Übernommen wird nach Rückfrage. `./run.command autocue-train --probe` prüft schon mit wenigen Tracks (ab 3), ob alles durchläuft, und installiert nie. `./run.command autocue-eval` bewertet nur, ohne zu trainieren. Weitere Schalter zeigt `./run.command autocue-train --help`.

Für die Bedeutung der Analyseergebnisse und eine Erklärung der Weboberfläche siehe das [Handbuch](manual.de.md).
