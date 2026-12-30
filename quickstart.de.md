# Schnellstart

*English version: [quickstart.md](quickstart.md)*

Der Einstieg hat zwei Teile. Du kannst nach dem ersten aufhören und den zweiten später nachholen, es geht dabei nichts verloren.

| | Was du danach hast | Aufwand |
|---|---|---|
| **[Teil 1: Einfacher Start](#teil-1-einfacher-start)** | Du siehst deine Musik in TrackTab, spielst sie ab und stellst Playlisten zusammen. | wenige Minuten |
| **[Teil 2: Mit Messungen arbeiten](#teil-2-mit-messungen-arbeiten)** | Zusätzlich Qualitätsprüfung mit Prüflisten, Lautheit, BPM, Tonart, Genre und Stimmung. | je nach Größe der Bibliothek Minuten bis Stunden Rechenzeit |

Ausführlich steht alles im [Handbuch](manual.de.md).

---

## Teil 1: Einfacher Start

### 1. Installieren

Lade die fertige App (`.dmg`), ziehe sie in „Programme“ und gib sie beim ersten Start einmal frei. Die genauen Schritte stehen unter [Installation via .dmg-Datei](installation.de.md#1-installation-via-dmg-datei-macos). Dort findest du auch die Wege für ältere Macs und für das Terminal.

### 2. Musikordner wählen

Öffne über das Zahnrad oben rechts die [Einstellungen](manual.de.md#einstellungen). Trage auf der Seite **Bibliothek** die Ordner ein, in denen deine Musik liegt. Voreingestellt ist `~/Music/Music`, der übliche Ordner von Music.app. Liegt deine Musik dort, musst du hier nichts ändern. Lass **Ordner automatisch überwachen** eingeschaltet, damit TrackTab deine Dateien von selbst findet.

![Einstellungen: Musikordner](docs/quickstart/02-1-quick-start-bibliothek-ordner.png)

Hast du etwas geändert, klicke auf **Speichern**.

### 3. Dateien aufnehmen

Nach kurzer Zeit steht unter dem Titel, wie viele neue Dateien TrackTab gefunden hat. Die Liste bleibt leer, bis du auf **Aufnehmen** klickst.

![Hinweis auf neue Dateien mit dem Knopf „Aufnehmen“](docs/quickstart/03-1-quick-start-neue-dateien.png)

Im Fenster „Bibliothek scannen“ sind alle Messungen eingeschaltet. Für den einfachen Start brauchst du keine davon: **Schalte alle vier aus** und klicke auf **Aufnehmen**. TrackTab liest dann nur Titel, Künstler, Cover und die übrigen Angaben aus den Dateien.

![Aufnehmen ohne Messungen: alle vier Schalter sind aus](docs/quickstart/03-2-quick-start-aufnehmen.png)

Danach stehen deine Tracks in der Liste. Der Status **Unklar** und die Nullen in den Messspalten sind normal: Es wurde noch nichts gemessen.

![Die Bibliothek nach dem Aufnehmen](docs/quickstart/04-quick-start-dateien.png)

### 4. Playlist erstellen

1. Fahre links im Seitenbaum über **TrackTab**, klicke auf **„…“** und wähle **Neue Playlist**.
2. Gib einen Namen ein und klicke auf **Speichern**.

   ![Dialog „Neue Playlist“](docs/015-neue-plalist.png)

3. Lege Tracks hinein: Ziehe sie aus der Liste auf die Playlist. Oder hake mehrere Tracks an und klicke in der Leiste darüber unter „Playlisten“ auf **Zur Playlist hinzufügen**.

   ![Mehrere Tracks ausgewählt, darüber die Leiste mit „Playlisten“](docs/quickstart/05-1-quick-start-playlist-auswahl.png)

Ein Klick auf die Playlist im Seitenbaum zeigt ihre Tracks. Die Reihenfolge änderst du durch Ziehen.

![Eine Playlist mit ihren Tracks](docs/quickstart/05-2-quick-start-playlist.png)

**Fertig.** Mehr dazu: [Playlisten und Ordner](manual.de.md#playlisten-und-ordner), [Suchen und filtern](manual.de.md#suchen-und-filtern), [Der Mediaplayer](manual.de.md#der-mediaplayer).

### 5. Music.app und Rekordbox verbinden (optional)

Nutzt du eines der beiden Programme, verbinde es am besten erst jetzt, nachdem deine Dateien aufgenommen sind:

1. Wähle in den Einstellungen links unter „Verbindungen“ die Seite **Music.app** oder **Rekordbox**, wähle dort das Programm aus und klicke auf **Speichern**.
2. Im Seitenbaum erscheint ein eigener Ast mit den Playlisten des Programms. Klicke dort auf **„…“** und wähle **Mit Music.app abgleichen** oder **Mit Rekordbox abgleichen**.

![Einstellungen: Music.app auswählen](docs/quickstart/02-2-quick-start-externe-programme.png)

> [!important]
> Ist Music.app verbunden, fügt TrackTab neue Dateien beim Aufnehmen auch dort hinzu. Kopiert Music.app sie dabei in den eigenen Medienordner und liegt dieser in deinen Musikordnern, führt TrackTab den Track unter der Kopie weiter und **legt das Original in den Papierkorb**. Ob kopiert wird, bestimmst du in Music.app unter Einstellungen → Dateien. Details: [Bibliothek scannen](manual.de.md#bibliothek-scannen).

---

## Teil 2: Mit Messungen arbeiten

TrackTab misst deine Dateien, sortiert sie in Prüflisten und füllt Angaben wie BPM und Tonart. Du brauchst dafür Teil 1 und etwas Rechenzeit.

### 1. Ziel wählen

Du musst nicht alles messen. Welche Schalter du brauchst, hängt davon ab, was du vorhast:

| Ich möchte … | Dafür nötig |
|---|---|
| wissen, ob die Qualität meiner Dateien stimmt | **Cutoff & Qualität** |
| sehen, wie laut meine Tracks im Vergleich sind | **Lautheit** |
| auflegen | **BPM & Tonart**, danach in der DJ-Ansicht [Beatgrid und Phrasen](manual.de.md#beatgrid-und-phrasen) analysieren oder aus Rekordbox übernehmen |
| Sets mit dem [Playlist-Generator](manual.de.md#playlist-generator) bauen | **BPM & Tonart** und **Genre, Stimmung & Energie** |

Ein guter Anfang ist nur **Cutoff & Qualität**. Bei 5.000 Tracks dauert das grob eine Stunde, alle vier Messungen zusammen eher sieben bis acht. Wie schnell es wirklich geht, hängt von deinem Mac ab.

### 2. BPM und Tonart: vorhandene Werte

Stehen in deinen Dateien schon BPM und Tonart, zum Beispiel aus Mixed In Key? Sie bleiben erhalten: TrackTab füllt nur leere Felder. Sollen die Messwerte von TrackTab vorhandene ersetzen, stelle in den Einstellungen auf der Seite **BPM, Tonart und Genre** „In Tonart-Feld schreiben“ und „In BPM-Feld schreiben“ auf **Ja**.

![Einstellungen: BPM, Tonart und Genre](docs/041-genre-tonart-bpm-settings.png)

### 3. Messen

Klicke oben rechts auf das Datenbank-Symbol und wähle den Tab **Update**. Schalte ein, was du brauchst, und klicke auf **Aktualisieren**.

![Bibliothek scannen, Tab „Update“](docs/008-scan-bibliothek.png)

**Update** holt nach, was noch fehlt. Du kannst weitere Messungen also jederzeit später dazunehmen. Den Tab **Vollständig** brauchst du nur, wenn alles neu gemessen werden soll. Kommen später neue Dateien dazu, sind beim Aufnehmen wieder alle Messungen eingeschaltet, und du wählst ab, was du nicht willst.

Die Grenzwerte für die Bewertung kannst du für den Anfang lassen, wie sie sind. Ändern lassen sie sich in den Einstellungen auf der Seite **Qualitätsprüfung**.

### 4. Prüflisten ansehen

Im Seitenbaum liegt der Ordner **Prüflisten**. Dort sind deine Tracks nach Ergebnis sortiert:

| Liste | Bedeutung | Was du tun kannst |
|---|---|---|
| **Korrekt** | Die Datei klingt so gut, wie ihre Bitrate verspricht. | nichts |
| **Verdächtig** | Es gibt Anzeichen für eine schlechtere Quelle. | [anhören](manual.de.md#anhören-mit-wellenform) und selbst entscheiden |
| **Fake** | Die Datei wurde sehr wahrscheinlich aus einer schlechteren Quelle hochgerechnet. | anhören, besser neu besorgen oder [auf eine ehrliche Bitrate umkodieren](manual.de.md#bitrate-korrigieren) |
| **Unklar** | Nicht gemessen oder nicht eindeutig. | Messung nachholen oder anhören |
| **Duplikate** | Tracks, die mehrfach vorhanden sind. | vergleichen und aufräumen |
| **Auffälligkeiten** | Fehlende oder ungewöhnliche Angaben in den Tags. | [korrigieren](manual.de.md#auffälligkeiten-metadaten-probleme) |

**Duplikate** und **Auffälligkeiten** füllen sich auch ohne Messung, du findest sie also schon nach Teil 1.

Das Ergebnis ist ein Hinweis, kein Urteil. Auch eine alte Aufnahme oder ein Vinyl-Rip kann auffallen, obwohl die Datei in Ordnung ist. Solche Tracks [blendest du aus](manual.de.md#tracks-ausblenden) oder [korrigierst sie von Hand](manual.de.md#die-buttonleiste). Mehr dazu: [Ist die Bitrate korrekt?](manual.de.md#ist-die-bitrate-korrekt)

### 5. Wenn du mehr willst

- **Backup einrichten:** Sobald du Arbeit in Playlisten und Tags gesteckt hast, lohnt sich ein [komplettes Backup](manual.de.md#komplettes-backup) auf eine externe Festplatte.
- **Cues automatisch setzen:** [Auto Cue](manual.de.md#auto-cue) lernt aus deinen eigenen Cues und braucht dafür ein trainiertes oder importiertes Modell.
- **Gesang und Begleitung trennen:** Für [Stems](manual.de.md#stems-erzeugen-acapella--instrumental) lädst du in den Einstellungen einmalig ein Modell (rund 170 MB).

Alles Weitere steht im [Handbuch](manual.de.md).
