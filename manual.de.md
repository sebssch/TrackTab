# Handbuch

*English version: [manual.md](manual.md)*

Dieses Handbuch erklärt, wie du TrackTab benutzt — ohne technische Details. Es richtet sich an alle, die ihre Musikbibliothek prüfen, aufräumen und pflegen wollen.

Andere Dokumente:

- **[readme.de.md](readme.de.md)** — kurzer Einstieg mit Screenshots.
- **[quickstart.de.md](quickstart.de.md)** — einfacher Start bis zur ersten Playlist, danach die Messungen.
- **[installation.de.md](installation.de.md)** — Einrichtung: fertige App, eigener Build oder Terminal.
- **[Technische Funktionen](technical_functions.de.md)** — Detailwissen für Weiterentwicklung: Analyse-Algorithmen, Formeln, Systemarchitektur.
- **[changelog.de.md](changelog.de.md)** — was sich von Version zu Version geändert hat.

---

## Inhaltsverzeichnis

- [Betriebsarten](#betriebsarten)
  - [1. Fertige App (Installation über eine .dmg-Datei)](#1-fertige-app-installation-über-eine-dmg-datei)
  - [2. Eigener App-Build](#2-eigener-app-build)
  - [3. Nutzung über das Terminal](#3-nutzung-über-das-terminal)
- [Als eigene App installieren](#als-eigene-app-installieren)
- [Zugriff auf TrackTab](#zugriff-auf-tracktab)
- [Die Web-Oberfläche](#die-web-oberfläche)
  - [Ansichten: Bearbeiten, Player und DJ](#ansichten-bearbeiten-player-und-dj)
- [Einstellungen](#einstellungen)
- [Ist die Bitrate korrekt?](#ist-die-bitrate-korrekt)
- [Bitrate korrigieren](#bitrate-korrigieren)
- [Lautheit der Tracks](#lautheit-der-tracks)
- [Unterstützte Dateiformate](#unterstützte-dateiformate)
- [Bibliothek scannen](#bibliothek-scannen)
- [Rekordbox abgleichen](#rekordbox-abgleichen)
- [Music.app abgleichen](#musicapp-abgleichen)
- [Der Mediaplayer](#der-mediaplayer)
- [Die Seitenleiste](#die-seitenleiste)
- [Playlisten und Ordner](#playlisten-und-ordner)
- [Playlisten "Merken"](#playlisten-merken)
- [Smart Playlists](#smart-playlists)
- [Playlist-Generator](#playlist-generator)
- [Fremde Playlisten](#fremde-playlisten)
- [Suchen und filtern](#suchen-und-filtern)
- [Spalten anpassen](#spalten-anpassen)
- [Die Buttonleiste](#die-buttonleiste)
- [Anhören mit Wellenform](#anhören-mit-wellenform)
- [Tonart](#tonart)
- [Beatgrid und Phrasen](#beatgrid-und-phrasen)
- [DJ-Ansicht](#dj-ansicht)
  - [Auto Cue](#auto-cue)
  - [Abgleich mit Rekordbox](#abgleich-mit-rekordbox)
- [Genre, Stimmung und Energie](#genre-stimmung-und-energie)
- [Stems erzeugen (Acapella & Instrumental)](#stems-erzeugen-acapella--instrumental)
- [Tags bearbeiten](#tags-bearbeiten)
- [Suchen & Ersetzen](#suchen--ersetzen)
- [Auffälligkeiten (Metadaten-Probleme)](#auffälligkeiten-metadaten-probleme)
- [Konverter](#konverter)
- [Einzelprüfung von neuen Dateien (nicht in der Mediathek)](#einzelprüfung-von-neuen-dateien-nicht-in-der-mediathek)
- [Kommentar-Feld](#kommentar-feld)
- [Dateien automatisch umbenennen](#dateien-automatisch-umbenennen)
- [Statistik](#statistik)
- [Genre, Album, Künstler + Korrekturvorschläge](#genre-album-künstler--korrekturvorschläge)
- [Tracks ausblenden](#tracks-ausblenden)
- [Gelöschte und verschobene Dateien](#gelöschte-und-verschobene-dateien)
- [Verwaiste Ordner](#verwaiste-ordner)
- [Backup](#backup)
- [Umzug auf einen neuen Mac](#umzug-auf-einen-neuen-mac)
- [Grenzen](#grenzen)

---

## Betriebsarten

Es gibt drei Wege, TrackTab zu benutzen. Die fertige App (Installation über eine .dmg-Datei) nutzt den Datenordner `~/Library/Application Support/TrackTab/`. Ein eigener App-Build legt automatisch einen eigenen, getrennten Datenordner (`TrackTab-Build`) an und läuft auch auf einem anderen Port — egal ob du ihn direkt aus `dist/` öffnest oder über die von `build_app.sh` angelegte Verknüpfung in Programme startest. So kannst du beide Versionen gleichzeitig offen haben (z. B. eine feste Version für deine echte Bibliothek und eine zum Testen neuer Änderungen), ohne dass sie sich Daten oder Port teilen. Der Terminal-Betrieb direkt aus dem Quellcode legt seine Datenbank und Einstellungen dagegen im Projektordner selbst ab — er läuft also ebenfalls mit einem eigenen, getrennten Stand.

### 1. Fertige App (Installation über eine .dmg-Datei)

Der einfachste Weg, ganz ohne Terminal — .dmg öffnen, App in den Programme-Ordner ziehen, beim ersten Start einmalig in den Systemeinstellungen freigeben. Voraussetzung: Mac mit Apple-Silicon-Prozessor. Schritt-für-Schritt-Anleitung: [installation.de.md](installation.de.md#1-installation-via-dmg-datei-macos).

### 2. Eigener App-Build

Du baust dir aus dem Quellcode eine eigene, doppelklickbare App — danach brauchst du kein Terminal mehr, auch nicht zum Starten oder Beenden. Schritt-für-Schritt-Anleitung: [installation.de.md](installation.de.md#2-eigener-app-build-kompilierung-aus-dem-quellcode).

### 3. Nutzung über das Terminal

Du startest TrackTab direkt per Befehl im Terminal. Das ist der schnellste Weg für den Einstieg und eignet sich auch, wenn du einzelne Schritte (nur scannen, nur den Report neu erzeugen, …) gezielt einzeln ausführen willst. Voraussetzungen und alle Befehle: [installation.de.md](installation.de.md#3-ausführung--betrieb-über-das-terminal).

---

## Als eigene App installieren

Egal auf welchem der drei Wege du TrackTab startest: Die Oberfläche öffnet sich zunächst als normaler Tab in deinem Browser. Du kannst sie zusätzlich als eigenständige App installieren — sie läuft dann in einem eigenen Fenster ohne Adressleiste und Tabs, mit eigenem Symbol im Dock, genau wie eine normal installierte App.

- **Chrome / Edge:** Klicke auf das Installieren-Symbol in der Adressleiste (rechts neben der URL) und bestätige.
- **Safari (macOS Sonoma oder neuer):** Menü *Ablage → Zum Dock hinzufügen…*.

Die Installation ist ein einmaliger Schritt. Danach öffnest du TrackTab künftig über das neue Dock-Symbol statt über den Browser.

> [!important]
> Auch die installierte App braucht weiterhin den laufenden lokalen Server im Hintergrund (siehe [Betriebsarten](#betriebsarten)) — läuft er nicht, zeigt die PWA das TrackTab-Symbol mit einem Knopf **Starten**. Der startet die App direkt aus diesem Fenster heraus (nur wenn TrackTab als gebaute App installiert ist, nicht im Terminal-Betrieb); die Seite lädt sich danach automatisch neu, sobald der Server bereit ist. Auch nach einem bewussten **Beenden** über den gleichnamigen Knopf in der Oberfläche landest du auf genau diesem Bildschirm, sobald der Server tatsächlich gestoppt hat.

---

## Zugriff auf TrackTab

TrackTab öffnet seine Oberfläche in deinem Browser und gibt ihn dabei automatisch frei. Andere Browser, Programme und Benutzerkonten auf demselben Mac kommen nicht an deine Bibliothek, sie sehen eine Sperrseite.

![Sperrseite mit „Zugriff anfragen“](docs/050-zugriff-sperrseite.png)

Möchtest du TrackTab in einem weiteren Browser oder als Dock-App nutzen, öffne dort die Adresse und klicke auf **Zugriff anfragen**. macOS zeigt ein Fenster mit einer Zahl. Stimmt sie mit der Zahl auf der Seite überein, klicke auf **Erlauben**. Die Freigabe gilt für diesen Browser gut ein Jahr. Erscheint das Fenster, ohne dass du etwas angefragt hast, lehne ab.

**Mehrere Benutzerkonten auf einem Mac:** Jedes Konto hat sein eigenes TrackTab mit eigener Bibliothek und eigenen Einstellungen, beide können gleichzeitig laufen. Die Dock-App ist an eine feste Adresse gebunden: Zeigt sie die Sperrseite, weil dort gerade das TrackTab des anderen Kontos läuft, öffne TrackTab über das App-Symbol. Ruft jemand die Adresse deines TrackTab auf, sieht er auf der Sperrseite nur die Zahl. Das Fenster zum Erlauben erscheint in deinem Konto. Ohne Klick schließt es sich nach 80 Sekunden, die Anfrage gilt dann als abgelehnt.

**Freigaben zurücknehmen:** Beende TrackTab, lösche die Datei `access.key` im Ordner `data` deines [Datenordners](#betriebsarten) und starte TrackTab neu. Damit verlieren alle Browser ihre Freigabe. Den Browser, den TrackTab selbst öffnet, gibt es gleich wieder frei, alle anderen müssen neu anfragen. Einzelne Browser lassen sich nicht sperren.

---

## Die Web-Oberfläche

Egal ob per Terminal (`serve`) oder über die gebaute App gestartet: Im Hintergrund läuft ein kleiner Server, ausschließlich auf deinem eigenen Rechner (`127.0.0.1`) — nichts davon ist über das Internet erreichbar. Das ist nötig, damit Ausblendungen gespeichert und Musikdateien zum Anhören ausgeliefert werden können; eine reine HTML-Datei kann das nicht.

### Ansichten: Bearbeiten, Player und DJ

Es gibt drei Ansichten: Player, DJ und Bearbeiten. Spalten-Reihenfolge, ausgeblendete Spalten und Spaltenbreite werden für jede Ansicht getrennt gespeichert — Änderungen in der Player-Ansicht wirken sich nicht auf die Bearbeiten-Ansicht aus und umgekehrt. Die Wiedergabe selbst läuft dagegen ansichtsübergreifend: ein Wechsel zwischen Bearbeiten und Player unterbricht weder laufende Musik noch die Warteschlange.

Oben rechts wechselst du zwischen den Ansichten:

- **Bearbeiten** — die volle Oberfläche mit allen Listen, Filtern und Zeilen-Aktionen (Standard).

  ![Bearbeiten-Ansicht](docs/002-bearbeiten-view.png)

  *Die Bearbeiten-Ansicht.*

- **Player** — eine stark reduzierte Ansicht zum reinen Anhören: Bibliotheksverwaltung, Einzelprüfung und Export-Buttons sind ausgeblendet. Die Seitenleiste mit dem Listen-Baum bleibt vollständig sichtbar und bedienbar, und die gewählte Liste bleibt beim Umschalten stehen. In jeder Zeile bleiben nur Abspielen, Zur Warteschlange hinzufügen, „Musik öffnen" und Merken sichtbar. 


> [!tip] 
> Während ein Scan läuft, lässt sich nicht zur Player-Ansicht wechseln.

  ![Player-Ansicht](docs/001-player-view.png)

  *Die reduzierte Player-Ansicht.*

- **DJ** — zeigt TrackTabs eigene Listen und die Listen aus Music.app und Rekordbox, inklusive Ziehen auf deren Playlisten und Entfernen über die Leiste. Titel dort, die TrackTab nicht kennt, sind wie in Bearbeiten mit „nicht in TrackTab“ bzw. „keine lokale Datei“ markiert und lassen sich nicht aufklappen oder bearbeiten. Ein aufgeklappter Track öffnet den Editor für Cues, Loops, Beatgrid und Phrasen, siehe [DJ-Ansicht](#dj-ansicht). Auch hierhin lässt sich während eines Scans nicht wechseln. **Bibliothek scannen** (Datenbank-Symbol oben rechts) erreichst du auch von hier. Dateien öffnest du wie in Bearbeiten über das Ordner-Symbol oder per Drag & Drop, die [Einzelprüfung](#einzelprüfung-von-neuen-dateien-nicht-in-der-mediathek) steht dann mit allen Funktionen über der Liste.

## Einstellungen

Unter dem Zahnrad-Symbol passt du Bibliothekspfade, Analyse-Empfindlichkeit, Klassengrenzen, externe Programme (Audio-Editor, DAW, Mixed In Key, Music App, Rekordbox) und weitere Optionen an. Links wählst du die Seite, das Suchfeld darüber findet jede Einstellung nach Name oder Hilfetext. Ein Punkt in der Navigation markiert Seiten mit noch nicht gespeicherten Änderungen. Was von der Vorgabe abweicht, steht als „geändert“ direkt am Feld. Kurze Erklärungen zu einem Feld zeigt das **?** hinter seinem Namen (mit der Maus darüberfahren oder anklicken), längere stehen direkt unter dem Feld. Die meisten Gruppen lassen sich über **Zurücksetzen** oben rechts einzeln auf die Vorgabe zurücksetzen.

![Einstellungen-Dialog](docs/003-einstellungen.png)

*Der Einstellungen-Dialog.*

Die Seiten im Überblick:

| Seite | Was sich dort einstellen lässt |
|---|---|
| **Bibliothek** | Musikordner, Dateiendungen, ausgeschlossene Ordner, Erkennung neuer Dateien, Mindestdauer, wie viele Dateien der Scan gleichzeitig misst (kleiner = Mac bleibt beim Scan flüssiger, Scan dauert länger) |
| **Darstellung und Suche** | **Sprache & Schrift:** Sprache, Tastaturlayout, Schriftgröße. **Design:** Designfarbe, Farbschema, Waveform-Farbe. **Verhalten:** Filterleiste, Endlos-Scrollen, Browser, Update-Hinweis beim Start. **Suche:** Tippfehler-Toleranz, Mindestzeichen für Autovervollständigung, Standard-Suchfilter (siehe [Suchen und filtern](#suchen-und-filtern)) |
| **Spaltenansichten** | Standards für Bearbeiten, Player, Prüflisten und Einzelprüfung; Spalten jeder Ansicht bearbeiten, neue Ansichten anlegen, eigene umbenennen und löschen (siehe [Spalten anpassen](#spalten-anpassen)) |
| **Backup und Protokoll** | Komplettes Backup und Umzug, Datenbank-Backup erstellen und wiederherstellen, Backup-Ordner und Ordner des Änderungsprotokolls öffnen |
| **Dateien und Kommentar** | Namensmuster fürs automatische Umbenennen (siehe [Dateien automatisch umbenennen](#dateien-automatisch-umbenennen)), Muster für das [Kommentar-Feld](#kommentar-feld), Zielformate zum Konvertieren |
| **Titel bereinigen** | [Ersetzungsregeln](#ersetzungsregeln) und weitere Titel-Prüfungen |
| **DJ-Ansicht** | Quelle, Farbe und Fläche der Waveform, Metronom-Klang, Vocals, Beatgrid und Phrasen (siehe [DJ-Ansicht](#dj-ansicht)) |
| **Auto Cue** | Wie sicher sich Auto Cue je Stelle sein muss, Modelle verwalten, eigenes Modell trainieren (siehe [Auto Cue](#auto-cue)) |
| **Cue-Belegung** | Welche Stelle Auto Cue auf welchen Hot Cue und Memory Cue legt, mit Name, Farbe und Loop (siehe [Slot-Belegung](#slot-belegung)) |
| **BPM, Tonart und Genre** | Oben das Längenlimit für alle Analysen, darunter je ein Abschnitt für Tonart, BPM, Genre sowie Stimmung & Energie: ob gemessen wird, ob neue Einzelprüfungen automatisch gemessen werden und was in die Datei geschrieben wird. Im Abschnitt Tonart steht auch die Schreibweise der Tonart (Camelot, Open Key, Notennamen), siehe [Tonart](#tonart) und [Genre, Stimmung und Energie](#genre-stimmung-und-energie) |
| **Stems** | Trennmodell laden oder entfernen, Titel-Zusatz und Genre der neuen Dateien, Längenlimit (siehe [Stems erzeugen](#stems-erzeugen-acapella--instrumental)) |
| **Qualitätsprüfung** | **Analyse:** Cutoff- und Klassengrenzen je Format. **Lautheit:** LUFS-Referenzbereich, True-Peak-Warnschwelle (siehe [Ist die Bitrate korrekt?](#ist-die-bitrate-korrekt)). Die Vorgaben sind gemessen und passen in der Regel |
| **Music.app** | Music App auswählen, Cover aus Music.app übernehmen |
| **Rekordbox** | Rekordbox-App, Qualitätsprüfung beim Import mit Mindest-Cutoff, Stimmungen und eigene Tags als „My Tag“ übertragen (siehe [Genre, Stimmung und Energie](#genre-stimmung-und-energie)), Stems in Rekordbox übernehmen, Rekordbox-Backup-Ordner öffnen. Ohne ausgewählte Rekordbox-Installation sind alle außer der Programmwahl ausgegraut |
| **Programme und Shops** | **Externe Programme:** Audio-Editor, DAW, Mixed In Key. **Shops:** welche Plattformen als Such-Icons in der Buttonleiste erscheinen und in welcher Reihenfolge (am Griff ziehen, dann speichern; siehe [Die Buttonleiste](#die-buttonleiste)) |

![Einstellungen Programme und Shops](docs/061-settings-shops.png)

*Externe Programme und die Reihenfolge der Shop-Icons.*

> [!tip]
> Ist auf der Seite „Music.app" die Music App ausgewählt, sollten in Music.app selbst (Einstellungen → Dateien) diese beiden Optionen aktiviert sein: „Medienordner automatisch verwalten" und „Beim Hinzufügen zur Mediathek Dateien in den Medienordner kopieren". Nur so legt Music.app importierte Dateien zuverlässig in seinem eigenen Medienordner ab, und TrackTab kann Pfadänderungen durch Music.app (Umbenennen, Umsortieren) automatisch nachvollziehen.
>
> ![Empfohlene Music.app-Einstellungen](docs/apple-music-config.png)

Unten in der Seitenleiste des Dialogs steht klein die laufende Versionsnummer sowie ein Link „Auf Updates prüfen“ — ein Klick vergleicht sie mit der neuesten auf GitHub veröffentlichten Version und meldet per Popup, ob eine neue Version verfügbar ist oder die Anwendung bereits aktuell ist. Zusätzlich fragt TrackTab beim Start der App einmal selbst nach und zeigt nur dann einen Hinweis samt Änderungen, wenn es eine neuere Version gibt („Diese Version ignorieren“ blendet ihn aus, bis eine noch neuere erscheint). Abschalten lässt sich das unter **Einstellungen → Darstellung und Suche → „Beim Start nach Updates suchen“**; der Link funktioniert weiterhin.

---

## Ist die Bitrate korrekt?

Jede Datei bekommt ein **Verdikt**:

| Verdikt | Bedeutung |
|---|---|
| **Korrekt** | Unauffällig — die Qualität passt zur angegebenen Bitrate. |
| **VERDÄCHTIG** | Etwas stimmt nicht ganz — könnte ein Transcode sein, könnte aber auch ein bandbegrenztes Master oder ein alter Rip sein. Anhören lohnt sich. |
| **FAKE** | Sehr wahrscheinlich hochgerechnet — die Datei behauptet eine höhere Qualität, als sie tatsächlich hat. |
| **UNKLAR** | Zu kurz, zu leise oder aus einem anderen Grund nicht sicher beurteilbar. |

Dahinter steckt eine spektrale Analyse: Bei komprimierten Formaten (MP3, AAC) hinterlässt eine geringere Bitrate eine erkennbare Grenze in den hohen Frequenzen. Wurde eine Datei aus einer niedrigeren Bitrate hochgerechnet, bleibt diese Grenze auch nach dem Neukodieren sichtbar — auch wenn die Datei jetzt als 320 kbps deklariert ist. 

Bei verlustfreien Formaten (ALAC, FLAC, WAV, AIFF) gibt es keine deklarierte Bitrate zum Vergleich; hier zählt allein, ob überhaupt eine solche Grenze vorhanden ist — denn in einer wirklich verlustfreien Datei sollte keine sein.

TrackTab prüft die Grenze außerdem Stück für Stück über die Laufzeit. Daraus entstehen zwei Hinweise in der Begründung, die das Verdikt selbst nicht ändern:

- **„Vermutlich aus mehreren Quellen zusammengesetzt"** — die Grenze springt zwischen Stellen, die zu verschiedenen Bitraten passen. Typisch für Edits, Mashups und Bootlegs, in denen Material unterschiedlicher Qualität steckt.
- **„Vermutlich aus einer ~320 kbps Quelle exportiert"** — eine verlustfreie Datei (z. B. AIFF) zeigt durchgehend die Grenze einer 320er-MP3. Klanglich meist unproblematisch, die Datei ist aber nicht wirklich verlustfrei entstanden.

Den Verlauf der Grenze siehst du im **Spektrogramm**: Das Symbol vor dem Cutoff-Wert öffnet ein Fenster mit dem Spektrogramm des Tracks (0–22 kHz). Eine gestrichelte Cutoff-Linie mit Bitrate lässt sich per Haken ein- und ausblenden. Es wird bei jedem Klick frisch berechnet und nicht gespeichert. Das gilt in der Haupttabelle und in den Einzelprüfungen.

![Spektrogramm eines Tracks](docs/042-pruefliste-spectrum.png)

*Spektrogramm: Ein abrupt endendes Band in den Höhen ist der Cutoff.*



## Bitrate korrigieren

Für Tracks mit dem Verdikt **VERDÄCHTIG** oder **FAKE** bietet TrackTab an, die Datei direkt auf eine niedrigere, ehrliche Bitrate neu zu kodieren — verfügbar bei verlustbehafteten Formaten (MP3, AAC), nicht bei verlustfreien Formaten.

Der Button „Bitrate korrigieren" erscheint an drei Stellen:

- **Als Symbol in der Zeile** eines betroffenen Tracks (Haupttabelle wie Einzelprüfung).
- **Als Sammelaktion** über der Auswahl mehrerer Zeilen in der Haupttabelle — jeder Track wird dabei auf seine eigene gemessene Bitrate korrigiert.
- **In den Einzelprüfungen als Sammelaktion**, dort aber nur aktiv, wenn genau ein betroffener Track ausgewählt ist.

![Bitrate korrigieren](docs/018-bitrate-korrigieren.png)

*Der Dialog „Bitrate korrigieren".*

Im sich öffnenden Dialog steht die gemessene Bitrate bereits als Vorschlag im Feld, lässt sich aber frei auf einen Wert zwischen 32 und 320 kbps ändern. Ein Klick auf „Neu kodieren" kodiert die Datei mit dieser Bitrate neu und ersetzt die bestehende Datei unter demselben Namen; das Original wandert vorher in den Papierkorb und lässt sich von dort wiederherstellen. Tags, Cover und Cue-Punkte (z. B. von Serato oder Rekordbox) bleiben dabei erhalten. Die [Herkunft](#herkunft) wird geleert, denn die Datei ist danach kein Original mehr.

## Lautheit der Tracks

Zusätzlich misst TrackTab die **Lautheit** jeder Datei (nach dem in der Musikindustrie üblichen LUFS-Standard). Dafür gibt es kein Gut/Schlecht-Urteil, da die "richtige" Lautheit vom Musikgenre und Erscheinungsjahr abhängt — nur eine Warnung, wenn eine Datei technisch übersteuert ist (Clipping-Gefahr).

Die Schwellwerte können in den Einstellungen individuell angepasst werden. Neue Werte gelten gleich nach dem Speichern, neu gescannt werden muss dafür nichts.

Die genauen Schwellwerte, Formeln und die Kalibrierung dahinter stehen in den [Technischen Funktionen](technical_functions.de.md).

---

## Unterstützte Dateiformate

TrackTab liest, analysiert und taggt: **MP3, M4A/MP4 (AAC & ALAC), AAC, FLAC, WAV, AIFF/AIFC, ALAC, OGG/OGA, Opus, WMA**.

Für Bitraten-Analyse, Tags, Umbenennen, Konverter und Music.app-/Rekordbox-Abgleich spielt das Dateiformat keine Rolle — diese Funktionen laufen serverseitig über `ffmpeg`/`ffprobe`/`mutagen` und sind vom Browser unabhängig.

**Ausnahme ist das Anhören im eingebauten Player** (Wellenform, Warteschlange): Die Audiodatei wird dafür unverändert an den Browser gestreamt und dort per `<audio>`-Element abgespielt — welche Formate dabei tatsächlich zu hören sind, entscheidet ausschließlich die Decoder-Unterstützung des verwendeten Browsers, nicht TrackTab:

| Format | Safari | Chrome / Edge | Firefox |
| :--- | :---: | :---: | :---: |
| MP3 | ✅ | ✅ | ✅ |
| AAC / M4A | ✅ | ✅ | ✅ |
| ALAC (`.m4a`) | ✅ | ❌ | ❌ |
| WAV | ✅ | ✅ | ✅ |
| FLAC | ✅ | ✅ | ✅ |
| AIFF/AIFC | ✅ | ❌ | ❌ |
| OGG/Opus | teils¹ | ✅ | ✅ |
| WMA | ❌ | ❌ | ❌ |

¹ Ogg Vorbis wird von Safari nicht unterstützt, Opus erst in neueren Versionen.

Für die verlässlichste Wiedergabe aller unterstützten Formate empfiehlt sich daher **Safari** — insbesondere bei AIFF- oder ALAC-lastigen Bibliotheken. In Chrome/Firefox lassen sich solche Tracks zwar analysieren und bearbeiten, aber nicht im Player anhören (stummer/fehlerhafter Abspielversuch).

---

## Bibliothek scannen

**Wo ist der Button?** Oben rechts neben „Einstellungen" sitzt eine kompakte Icon-Leiste mit drei Symbolen: **Statistik**, **Bibliothek scannen** (Datenbank-Symbol) und **Datei öffnen**. Sie ist in allen drei Ansichten erreichbar; „Datei öffnen“ und ein Scan wechseln aus Player bzw. DJ nach Bearbeiten, weil die Einzelprüfung und ein laufender Scan nur dort zu sehen sind. Ein Klick auf das Datenbank-Symbol öffnet direkt den Dialog „Bibliothek scannen“. Ein roter Punkt am Symbol zeigt neue Dateien in den Musikordnern an; der Dialog öffnet dann gleich auf dem Tab **Neue Dateien**. Läuft ein Scan oder Abgleich, erscheint der Fortschritt unter dem Titel „TrackTab".

**Scannen.** Der Dialog „Bibliothek scannen“ hat drei Tabs: **Neue Dateien**, **Update** und **Vollständig**. Ausgeführt wird immer nur der Tab, der gerade offen ist; der Knopf unten rechts nennt, was er startet. Neue Dateien kommen immer über denselben Weg in die Bibliothek (Tab 1); ein Update oder ein vollständiger Scan merkt sie nur vor. Der Abgleich mit Music.app und Rekordbox steht nicht hier, sondern im Menü des jeweiligen Programms im Seitenbaum, siehe [Rekordbox abgleichen](#rekordbox-abgleichen) und [Music.app abgleichen](#musicapp-abgleichen).

   ![Dialog „Bibliothek scannen“](docs/008-scan-bibliothek.png)

   *Der Dialog „Bibliothek scannen“.*

   - **Neue Dateien** — nimmt alle neu gefundenen Dateien auf (die Zahl steht im Tab). Messungen als Schalter, alle vorausgewählt: **Cutoff & Qualität**, **Lautheit**, **BPM & Tonart**, **Genre, Stimmung & Energie** (die beiden letzten nur, wenn die Messung in den Einstellungen an ist; in die Datei geschrieben wird so, wie dort festgelegt). Darunter, ausgegraut und nicht abwählbar, was aus den Einstellungen folgt:
     - **Music.app prüfen und fehlende hinzufügen** — mit eingerichteter Music.app. Gekaufte Tracks, die schon in Music.app stehen, werden nur erkannt, die übrigen dort hinzugefügt. Kopiert Music.app eine Datei dabei in den Medienordner („Dateien beim Hinzufügen zur Mediathek in den Ordner „Music Media“ kopieren“), führt TrackTab den Track unter der Kopie und legt das Original in den Papierkorb — nur, wenn die Kopie nachweislich denselben Ton enthält und in einem deiner Bibliotheksordner liegt. Fehlt einem neu hinzugefügten Track das Cover, übernimmt TrackTab danach das aus Music.app (Einstellung „Cover aus Music.app übernehmen“). Liegen Dateien außerhalb des Music-Medienordners, weist der Dialog darauf hin.
     - **In Rekordbox nachsehen** — mit Rekordbox, nur lesend: Kennt Rekordbox einen Track bereits, übernimmt TrackTab dessen Beatgrid und Phrasen wie nach dem Rekordbox-Abgleich. In Rekordbox wird nichts geschrieben.
     - Regeln und Umbenennen laufen hier nie mit.
     - Ist eine neue Datei in Wahrheit eine verschobene oder umbenannte (die alte Zeile steht als „Datei fehlt“ in der Liste), zieht die Zeile samt Playlisten, Cues und Merklisten auf den neuen Ort um, statt einen zweiten Track anzulegen.
     - Bei sehr vielen Dateien (etwa bei der ersten Einrichtung) schlägt der Dialog vor, Messungen abzuwählen und später mit „Update“ nachzuholen.
   - **Update** — der normale Scan: misst geänderte Dateien (haben sich nur die Tags geändert, bleiben Cutoff und Lautheit stehen), holt fehlende Messungen nach (die Zahl nennt, wie vielen bekannten Tracks die Daten fehlen; Schnipsel, die für eine Analyse zu kurz sind, zählen nicht mit), findet verschobene oder umbenannte Dateien wieder und entfernt Fehlende aus der Datenbank. BPM & Tonart füllt nur leere Felder. Neu gefundene Dateien werden nicht aufgenommen, sondern unter „Neue Dateien“ vorgemerkt. Vorhandene Messwerte gehen nie verloren, auch wenn ein Schalter aus ist. Schlägt eine Analyse fehl, erscheint ein Hinweis mit der Zahl; „Details“ nennt je Track den Grund. Während neue Dateien aufgenommen werden, lässt sich kein Scan starten und umgekehrt; der Dialog nennt den Grund.
   - **Vollständig** — wie das Update, misst aber alle bekannten Dateien neu (vorausgewählt nur Cutoff). Nur nach Änderungen an der Analyse nötig und bei großen Bibliotheken langwierig. BPM & Tonart werden dann so geschrieben, wie es die Einstellungen vorsehen: bei „Ja“ werden abweichende Werte überschrieben, bei „Ja, nur wenn leer“ nur ergänzt. Ist das Beatgrid in der DJ-Ansicht gesperrt, bleibt nur das BPM unverändert; die Tonart folgt trotzdem den Einstellungen. Von Hand bearbeitete Stimmungen bleiben erhalten.
   - Die **Auffälligkeiten** prüft TrackTab von selbst neu, wenn sich die Erkennung durch ein Update oder deine Einstellungen (Titel-Prüfung) geändert hat — im Hintergrund, nur über die Tags.

**Neue Dateien ohne Scan.** Legst du eine Datei in einen deiner Musikordner (ein Kauf aus iTunes, ein von Hand hineingeschobener Track oder Ordner), bemerkt TrackTab das nach wenigen Sekunden von selbst. Das gilt auch für Dateien, die dazukamen, während TrackTab geschlossen war, und für einen Ordner, den du neu in den Einstellungen einträgst. Unter dem Titel erscheint dann „3 neue Dateien in deinen Musikordnern gefunden“ mit zwei Knöpfen, dazu ein roter Punkt am Datenbank-Symbol und die Zahl am Tab **Neue Dateien** (der Tooltip über „Messungen“ nennt die Dateinamen). Ist die automatische Erkennung in den Einstellungen aus, findet das Update die Dateien. Hast du eine bekannte Datei nur umbenannt oder in einen anderen Ordner verschoben, zählt sie nicht als neu: TrackTab ordnet sie vorher ihrem Track zu (Playlisten, Merklisten und Messungen bleiben erhalten) und meldet das mit einem grünen Hinweis „… umbenannte oder verschobene Dateien wieder zugeordnet.“

- **Aufnehmen** öffnet „Bibliothek scannen“ auf dem Tab **Neue Dateien** (siehe oben). Während des Laufs zeigt die Zeile unter dem Titel den Fortschritt mit **Abbrechen**; die Tracks erscheinen sofort in der Liste, ohne die Seite neu zu laden, Player und DJ bleiben bedienbar. Ist alles aufgenommen, meldet ein grüner Hinweis „… Tracks hinzugefügt – fertig.“ Lief Rekordbox dabei, sagt ein gelber Hinweis zusätzlich, dass die Tracks nicht in Rekordbox nachgesehen wurden; das holt „Mit Rekordbox abgleichen“ später nach.
- **Später** blendet den Hinweis aus, bis weitere Dateien dazukommen; Punkt und Zahl am Tab bleiben.
- Eine Datei, die gerade noch geschrieben wird (Download, Kopieren), erscheint erst, wenn sie fertig ist.
- Abschalten lässt sich das unter **Einstellungen → Bibliothek → „Ordner automatisch überwachen“**. Auf Netzlaufwerken (NAS) meldet macOS Änderungen anderer Rechner nicht; dort hilft weiterhin der Scan.

## Rekordbox abgleichen

Abgeglichen wird über das **„…“-Menü am Ast „Rekordbox“** im Seitenbaum (oder per Rechtsklick auf den Ast), Abschnitt **Quelle**:

![Menü am Ast „Rekordbox“](docs/051-rekordbox-menue.png)

- **Playlisten neu laden** — liest nur den Playlisten-Baum neu (nach Änderungen direkt in Rekordbox). An der Bibliothek ändert sich nichts.
- **Mit Rekordbox abgleichen** — liest die Sammlung, ohne etwas zu wählen: frischt zuerst die Music.app-Pfade auf (siehe unten), aktualisiert dann, welche Tracks in Rekordbox liegen (Zeichen in der Prüfliste), und lädt Beatgrid, Phrasen und Cues für alles, was in TrackTab noch fehlt. Vorhandenes wird nie überschrieben. Ist unter Einstellungen → DJ-Ansicht „Vocals anzeigen“ auf Rekordbox gestellt, kommen Rekordbox' Vocal-Daten für die [Vocal-Leiste](#dj-ansicht) mit. Danach lädt der Playlisten-Baum neu. Rekordbox darf dabei geöffnet sein, in Rekordbox wird nichts geschrieben. Der erste Lauf liest jeden Track und dauert etwas, danach nur noch Neues und Geändertes. Fehlen auf einmal auffällig viele bekannte Tracks in Rekordbox, fragt TrackTab nach: Hast du sie dort entfernt, wähle **Zuordnung entfernen**. Ist Rekordbox neu installiert oder deine Sammlung noch nicht zurückgespielt, brich ab.
- **Nach Rekordbox schreiben …** — öffnet ein eigenes Fenster mit vier Schaltern (beim Öffnen aus, nur wartende Änderungen an Playlisten sind schon gewählt):
  - **Änderungen an Playlisten übertragen** — was du bei geöffnetem Rekordbox an den Playlisten geändert hast (siehe [Rekordbox ist geöffnet](#rekordbox-geoeffnet)). Darunter steht jede Änderung einzeln, das × verwirft sie, **Alle verwerfen** leert die Liste. Warten auch neue Pfade oder Tags, gehen sie zuerst mit.
  - **Vorgemerkte Tags und Pfade übertragen** — Genre-, Interpret- und Album-Änderungen aus dem **Zusammenführen** (die sammelt TrackTab immer) und alles, was es nicht sofort nach Rekordbox schreiben konnte, weil Rekordbox lief: neue Pfade (verschoben, umbenannt, konvertiert), in den Papierkorb gelegte Tracks und freigegebene Stems. Alles geht gesammelt in einem Durchlauf hinüber (nur ein Backup der Rekordbox-Datenbank). Gesperrt, wenn nichts vorgemerkt ist.
  - **Metadaten nach Rekordbox übertragen** — schreibt Titel, Interpret, Album, Genre, Jahr, Komponist, Remixer, Label, Kommentar, BPM, Tonart und [Bewertung](#bewertung-und-plays) aus TrackTab für alle Tracks, bei denen sie von Rekordbox abweichen (die rote Rekordbox-Spalte mit „Metadaten“; die Zahl in Klammern nennt sie, bei 0 ist der Schalter gesperrt). Beatgrid, Phrasen sowie Hot und Memory Cues fasst das nie an, die überträgst du von Hand mit **Rekordbox Update** in der DJ-Ansicht. Halbes oder doppeltes Tempo (z. B. 80 statt 160) bleibt orange markiert und wird nicht geschrieben.
  - **Gelöschte/verschobene Dateien korrigieren** — sucht Rekordbox-Einträge, deren Datei fehlt, unter den eigenen Bibliothekspfaden wieder (mit Vorschau vor dem Schreiben).

  Rekordbox muss zum Schreiben geschlossen sein; läuft es, weist das Fenster oben darauf hin und „Schreiben“ bleibt gesperrt. Vor dem ersten Schreiben sichert TrackTab die Rekordbox-Datenbank.
- **Geänderte My Tags prüfen** — steht nur da, wenn in Rekordbox My Tags geändert wurden (mit Zahl), und öffnet den Dialog zum Entscheiden. TrackTab übernimmt solche Änderungen nie still.

![Fenster „Nach Rekordbox schreiben“ mit vorgemerkten Änderungen](docs/054-rekordbox-vormerkungen.png)

![Vorschau beim Korrigieren verschobener Dateien](docs/052-rekordbox-pfade-korrigieren.png)

Ein roter Punkt am Ast „Rekordbox“ zeigt, dass etwas zu tun ist: vorgemerkte Änderungen (die Zahl steht dann hinter „Nach Rekordbox schreiben …“) oder in Rekordbox geänderte My Tags. Während eines Abgleichs steht unter dem Titel, welcher Schritt gerade läuft (z. B. „Schritt 2 von 3: Abgleich mit der Sammlung“); beim Übertragen der Metadaten und beim Laden zeigt der Balken, wie viele Tracks schon erledigt sind.

   > [!tip] 
>Den Ast „Rekordbox“ gibt es erst, wenn in den Einstellungen "Rekordbox" als Programm ausgewählt ist. Bis dahin sind auch die übrigen Rekordbox-Einstellungen (Qualitätsprüfung, My Tag, Stems) ausgegraut; sie werden frei, sobald du oben ein Rekordbox auswählst.

## Music.app abgleichen
  
Auch Music.app gleichst du über das **„…“-Menü am Ast „Music“** im Seitenbaum ab, Abschnitt **Quelle**. Den Ast gibt es nur, wenn Music.app in den Einstellungen ausgewählt ist.

- **Playlisten neu laden** — liest nur den Playlisten-Baum neu, schnell, ohne die Mediathek zu lesen.
- **Mit Music.app abgleichen** — liest die ganze Mediathek (je nach Größe etwa eine halbe Minute), räumt auf (siehe unten), aktualisiert, welche Tracks in Music.app liegen, zieht verschobene Pfade nach und lädt danach auch die Playlisten neu.

**Umbenannte Dateien:** Änderst du in TrackTab Titel oder Interpret, benennt Music.app die Datei in seinem Medienordner um, manchmal erst beim nächsten Aufruf. Beim Music.app-Abgleich und zu Beginn des Rekordbox-Abgleichs („Music.app-Pfade auffrischen“) liest TrackTab die Music-Bibliothek, findet so umbenannte Dateien wieder und korrigiert ihre Pfade in TrackTab und Rekordbox. Läuft Rekordbox gerade, werden die Korrekturen vorgemerkt und mit „Nach Rekordbox schreiben …“ übertragen.

Zu wählen gibt es dabei nichts: Jeder Abgleich sucht zuerst nach zwei Arten von Einträgen zum Aufräumen. Entfernt wird nur, was du in der Vorschau angehakt lässt:

- **Einträge ohne Datei entfernen** — Einträge, deren Datei es nicht mehr gibt (in Music.app mit Ausrufezeichen). Entfernt wird nur der Eintrag.
- **Doppelte Einträge entfernen** — mehrere Einträge, die auf dieselbe Datei zeigen. Behalten wird der Eintrag, der in den meisten Playlisten steht, dann der mit den meisten Wiedergaben, dann der älteste. Die Datei bleibt erhalten. Steht ein doppelter Eintrag in einer Playlist, in der der behaltene fehlt, ist er gesperrt, weil er sonst aus dieser Playlist verschwände.

Das Prüfen der Bibliothek dauert rund eine halbe Minute. Danach zeigt eine Vorschau alle Funde zum Ab- und Anwählen; erst „Aus Music.app entfernen“ ändert etwas.

![Vorschau „Music.app aufräumen“](docs/053-music-aufraeumen.png)

Legst du einen Track in TrackTab in den Papierkorb, entfernt TrackTab ihn auch aus Music.app. Findet es ihn dort nicht, etwa weil Music.app einen in TrackTab geänderten Titel nie übernommen hat, erscheint ein Hinweis. Mit „Einträge ohne Datei entfernen“ lässt sich ein solcher Eintrag später wegräumen. Antwortet Music.app nicht, wartet dort vielleicht eine Rückfrage. Wird dabei ein Albumordner leer, bleibt er liegen; „Verwaiste Ordner“ in den Einstellungen räumt ihn weg.

 > [!tip] 
> Fehlt der Ast „Music“, wähle zuerst unter **Einstellungen → Music.app** die Music App aus.

## Der Mediaplayer

Am unteren Bildschirmrand sitzt ein fest angedockter Player — er ist in allen Ansichten immer sichtbar, auch ohne laufende Wiedergabe. Er zeigt Cover, Titel, Interpret und Bewertung des aktuellen Tracks (ein Klick auf einen Stern bewertet ihn) sowie:

- **Wiedergabe/Pause, Vorheriger/Nächster Titel** — auch über die Leertaste bzw. die Pfeiltasten ←/→ steuerbar. Ein langer Titel läuft beim Hovern in Ruhe durch, wenn er abgeschnitten ist.
- **Zufallswiedergabe** — spielt die ganze Liste, aus der du abgespielt hast, in zufälliger Reihenfolge; jeder Titel kommt genau einmal dran. Läuft gerade noch nichts, startet ein Klick darauf sofort einen zufälligen Track aus der aktuell gefilterten Ansicht. Beim Mischen achtet TrackTab darauf, dass nicht zwei Fassungen desselben Liedes (gleicher Interpret, gleicher Titelkern, z. B. „Replay“ und „Replay (Remix)“) kurz nacheinander kommen und möglichst nicht zweimal derselbe Interpret direkt hintereinander. Schaltest du sie während der Wiedergabe ein, wird alles noch nicht Gespielte gemischt; schaltest du sie aus, geht es in Listenreihenfolge nach dem laufenden Titel weiter. Von Hand eingereihte Titel bleiben unberührt.
- **Titel wiederholen** — der aktuelle Track startet nach seinem Ende erneut, statt zum nächsten zu springen.
- **Liste wiederholen** — nach dem letzten Track der Liste geht es wieder von vorn los (mit Zufallswiedergabe neu gemischt). Ohne diesen Schalter hält die Wiedergabe am Ende der Liste an.

In der **Player-Ansicht** spielt ein Klick auf eine Zeile oder deren Abspielen-Button sofort diesen Track und danach die **ganze** aktuell angezeigte Liste — der Reihe nach ab dieser Zeile oder, mit Zufallswiedergabe, gemischt. Spätere Änderungen an Suche/Filter wirken sich nicht mehr auf eine schon laufende Wiedergabe aus; fügst du der laufenden Playlist Titel hinzu oder entfernst welche, zieht die Warteschlange das nach. Spielst du in einer anderen Liste einen Track ab, ersetzt diese Liste die bisherige — von Hand eingereihte Titel bleiben dabei erhalten und kommen weiterhin zuerst.

In der **Bearbeiten-Ansicht** klappt ein Zeilenklick dagegen nur die Wellenform auf (siehe „Anhören mit Wellenform" weiter unten), ohne die Wiedergabe zu starten — das erledigt dort erst ein Klick auf den Abspielen-Button links neben der Wellenform oder auf das ▶-Symbol in der Öffnen-Spalte. Ab dann läuft derselbe Mediaplayer wie in der Player-Ansicht, inklusive automatischer Warteschlange.

Jede Zeile hat in Bearbeiten und Player drei Buttons hintereinander:

- **Abspielen** (▶) — spielt wie oben beschrieben ab dieser Zeile die ganze Liste (in der Bearbeiten-Ansicht klappt dabei zusätzlich die Wellenform auf).
- **Als nächstes abspielen** — reiht den Track direkt hinter dem gerade laufenden ein, er ist damit garantiert der nächste, ohne die laufende Wiedergabe zu unterbrechen.
- **Zur Warteschlange hinzufügen** (Linien-Plus-Symbol, dasselbe wie am Warteschlange-Button) — hängt den Track ans Ende der Warteschlange an.

Du kannst Tracks auch aus der Tabelle auf den Knopf **Warteschlange** unten rechts ziehen, sie landen dann hinten in der Warteschlange (bei einer Mehrfachauswahl die ganze Auswahl). Beide Hinzufügen-Buttons lassen sich beliebig oft auf denselben Track klicken — jeder Klick reiht ihn erneut ein, auch wenn er schon läuft oder gerade erst gespielt wurde. Von Hand eingereihte Titel kommen immer vor dem Rest der Liste dran und werden nie gemischt. Sind mehrere Zeilen per Checkbox ausgewählt, erscheint in der Sammelleiste derselbe „Hinzufügen"-Button für alle Ausgewählten auf einmal, daneben deine Merklisten.

Der Button „Warteschlange" öffnet ein Popup mit zwei Reitern:

- **Warteschlange** — der aktuelle Track (hervorgehoben), darunter **Als Nächstes eingereiht** (von Hand) und **Weiter aus „Liste“** (der Rest der laufenden Liste). Angezeigt werden zunächst 25 Titel, weitere erscheinen beim Scrollen oder über „+ … weitere“. Tracks lassen sich innerhalb ihres Abschnitts per Drag & Drop neu anordnen, über das ✕ entfernen oder per Klick direkt anspielen.

  ![Warteschlange-Popup](docs/012-warteschlange.png)

  *Das Warteschlange-Popup.*
- **Zuletzt gehört** — dein Hörverlauf, neuester Eintrag zuerst; die letzten 200 Titel werden behalten, ältere fallen hinten heraus. Ein Klick auf einen Eintrag spielt ihn erneut; der bisher laufende Track wandert dafür zurück an den Anfang der Warteschlange, statt verloren zu gehen. Einzelne Einträge lassen sich hier nicht entfernen, nur komplett über „Leeren".

„Leeren" oben im Popup leert Warteschlange und Verlauf komplett. Beides übersteht ein Neuladen der Seite (an der pausierten Stelle, ohne von selbst loszuspielen) — die **Vorheriger-Titel**-Taste (auch über die Pfeiltaste ←) greift dabei genau auf diesen Verlauf zurück.

Rechts neben dem Fortschrittsbalken sitzt ein Lautstärkeregler mit eigenem Stummschalten-Button — beide sind gekoppelt (Stummschalten zieht den Regler auf 0 und zurück, der Regler ganz nach links schaltet ebenfalls stumm) und werden über einen Neuladen hinweg gemerkt.

## Die Seitenleiste

Links steht der Listen-Baum. Er ist in der Breite verstellbar — fasse die Kante zwischen Leiste und Tabelle und zieh sie. Die Breite bleibt gespeichert. Der Baum ist in allen drei Ansichten gleich, und die gewählte Liste bleibt beim Umschalten stehen.

![Die drei Wurzeläste des Listen-Baums](docs/021-playlisten-baum.png)

*Die drei Wurzeläste des Listen-Baums: TrackTab, Music App, Rekordbox.*

Es gibt drei Bereiche:

**📁 TrackTab** — deine eigene Datenbank. Ganz oben die festen Listen: 
**Alle**, **Zuletzt hinzugefügt** (alle Tracks, beim Öffnen nach „Hinzugefügt“ sortiert, die neuesten zuerst), **Ausgeblendet**, **Datei fehlt**, **Genre**, **Album**, **Künstler**, **Tags** und deine **Merklisten**. Darunter der feste Ordner **Prüflisten** mit je einer Liste pro Status, jede mit einem Punkt in ihrer Statusfarbe: ● Korrekt (grün), ● Verdächtig (orange), ● Fake (rot), ● Unklar (grau), ● Manuell korrigiert (blau) — dieselben Farben wie die Status-Abzeichen in der Tabelle. Ebenfalls im Ordner „Prüflisten": **Duplikate** und **Auffälligkeiten** (Metadaten-Probleme statt Audioqualität, siehe [Auffälligkeiten (Metadaten-Probleme)](#auffälligkeiten-metadaten-probleme) weiter unten).

 Diese Listen bringt TrackTab selbst mit. Sie verhalten sich so weit wie möglich wie deine eigenen: Du kannst sie verschieben, auch in einen Ordner und wieder heraus. Name und Symbol bleiben fest, löschen lassen sie sich nicht. Bei Alle, Genre, Album, Duplikaten usw. änderst du über „…“ → **Bearbeiten** die Farbe; die Status-Listen (Korrekt, Fake …) behalten ihre Statusfarbe. Den Ordner **Prüflisten** kannst du umbenennen, einfärben und eigene Playlisten hineinlegen. Darunter stehen die Playlisten, Ordner und Smart Playlists, die du selbst anlegst.

**🎵 Music App** und **🎛 Rekordbox** — die Playlisten dieser beiden Programme. Ein aufgeklappter Ast lädt seine Listen von selbst (auch beim Start), ein zugeklappter bleibt zu, bis du ihn öffnest. Normale Playlisten und Ordner bearbeitest du direkt hier, über „…“ am Eintrag:
- Am Ast selbst und an einem Ordner: **Neue Playlist**, **Neuer Ordner**, in Rekordbox auch **Neue Smart Playlist**.
- An einer Smart Playlist in Rekordbox: **Regeln bearbeiten …**, siehe [Smart Playlists in Rekordbox](#rekordbox-smart).
- An jeder Playlist und jedem Ordner: **Bearbeiten** (derselbe Dialog wie bei eigenen Listen: Name, Symbol und Farbe; Ordner nur Name und Farbe. Der Name wird im Programm geändert, Symbol und Farbe speichert nur TrackTab), **Löschen** (mit Rückfrage; ein Ordner geht samt allen Playlisten darin, die Tracks bleiben in der Sammlung bzw. Mediathek).
- **Duplizieren** an einer Playlist: Die Kopie mit dem Zusatz „(Kopie)“ steht direkt hinter dem Original und enthält dieselben Tracks in derselben Reihenfolge. In Rekordbox geht das auch mit Smart Playlists, die Kopie bekommt dann dieselben Regeln. Danach ziehst du sie im Baum an den gewünschten Ort. Die Smart Playlists von Music.app lassen sich nicht duplizieren.
- **Mit Inhalt duplizieren** an einem Ordner in Rekordbox: kopiert den Ordner samt allen Unterordnern, Playlisten und Smart Playlists, in derselben Reihenfolge und mit denselben Tracks. Es entsteht immer die ganze Kopie oder keine. Ist Rekordbox geöffnet, wird die Kopie vorgemerkt: Du kannst sie im Baum schon ansehen, ihren Inhalt aber erst ändern, wenn sie übertragen ist. Ordner in Music.app lassen sich nicht duplizieren.
- An einer Rekordbox-Playlist zusätzlich **Mit TrackTab abgleichen …** (siehe unten).
- Tracks hinzufügen per Drag & Drop auf die Playlist, entfernen über die Leiste für ausgewählte Tracks.
- Playlisten und Ordner verschieben per Drag & Drop im Baum: in einen Ordner hinein (Mitte des Ordners) oder davor/dahinter (oberer/unterer Rand eines Eintrags), auf den Ast selbst = oberste Ebene. Nur innerhalb desselben Programms. Music.app sortiert Playlisten selbst alphabetisch, dort zählt nur der Ordner; zurück auf die oberste Ebene lässt Music.app sich nicht fernsteuern, das geht nur in Music selbst.
- **Rekordbox arbeitet im Hintergrund:** Du kannst sofort weitermachen, also weitere Tracks ziehen, Playlisten anlegen, duplizieren oder verschieben. Jede Änderung steht gleich im Baum, geschrieben wird der Reihe nach. Eine eben angelegte Playlist nimmt sofort Tracks auf. Die Zahl neben „Rekordbox“ zeigt, wie viele Änderungen noch offen sind, die betroffenen Playlisten pulsieren leicht. Schließe TrackTab erst, wenn die Zahl verschwunden ist; sonst fragt es nach, denn offene Änderungen gehen verloren. Startest du Rekordbox zwischendurch, merkt TrackTab den Rest vor.
- Bei Music.app ist der Ast ausgegraut und gesperrt, solange eine Änderung läuft.

<a id="rekordbox-geoeffnet"></a>
**Rekordbox ist geöffnet:** Dann trägt das Rekordbox-Symbol im Baum einen gelben Punkt, daneben steht **geöffnet**, und TrackTab schreibt nichts in Rekordbox. Das gilt auch, solange nur der Hintergrunddienst „rekordboxAgent“ läuft (Menüleisten-Symbol → Beenden).

| | Rekordbox geschlossen | Rekordbox geöffnet |
|---|---|---|
| Tracks in Playlisten ziehen | sofort | vorgemerkt |
| Playlisten anlegen, duplizieren, verschieben, umbenennen | sofort | vorgemerkt |
| Löschen, Tracks entfernen, umsortieren | sofort | gesperrt |
| Zu Rekordbox hinzufügen, Rekordbox Update, Mit TrackTab abgleichen | sofort | gesperrt |
| Playlisten ansehen, Daten aus Rekordbox laden | ja | ja |

- Gesperrte Knöpfe und Menüeinträge tragen ein kleines Schloss. Beim Überfahren oder Anklicken sagt TrackTab, worauf sie warten. Ist Rekordbox geschlossen, verschwinden die Schlösser nach wenigen Sekunden von selbst.
- Vorgemerktes steht gleich im Baum und trägt eine kleine Uhr. Die Zahl neben „Rekordbox“ sagt, wie viel wartet. Es bleibt gespeichert, auch wenn du TrackTab beendest.
- **Übertragen wird nur, wenn du es auslöst:** Rekordbox beenden, auf die Zahl klicken (oder „…“ → **Nach Rekordbox schreiben …**) und **Schreiben** wählen. TrackTab weist dich nach dem Schließen darauf hin, fängt aber nie von selbst an.
- Vor jeder Änderung prüft TrackTab, ob sie noch passt: Tracks, die inzwischen in der Playlist stehen, werden übersprungen. Gibt es eine Playlist nicht mehr, entfällt die Änderung samt allem, was darauf aufbaut, und TrackTab nennt sie dir. Lehnt Rekordbox einzelne Tracks ab, bleiben sie vorgemerkt. Lässt sich eine Änderung gerade nicht übertragen, etwa weil eine Platte fehlt, laufen die übrigen trotzdem; nur was darauf aufbaut, wartet mit.
- Startest du Rekordbox während der Übertragung, hört TrackTab auf. Was fertig ist, steht in Rekordbox, der Rest bleibt vorgemerkt.
- Solange etwas wartet, kommen auch bei geschlossenem Rekordbox neue Änderungen hinten an die Liste, damit die Reihenfolge stimmt. Löschen geht erst wieder, wenn du übertragen oder verworfen hast.

Smart Playlists tragen ein Schloss: Ihr Inhalt wird im jeweiligen Programm berechnet. Die Regeln änderst du bei Rekordbox auch in TrackTab, bei Music.app nur dort. TrackTab schreibt nur in Rekordbox, wenn es geschlossen ist (vorher entsteht automatisch ein Backup). Ist es geöffnet, werden Änderungen an Playlisten vorgemerkt. Music.app kann per Fernsteuerung nicht umsortieren, die Reihenfolge änderst du dort nur in Rekordbox-Playlisten. Steht ein Track mehrfach in einer Music-Playlist, nimmt „Entfernen“ alle seine Einträge heraus.

Ein Klick auf den Kopf eines Bereichs (TrackTab, Music App, Rekordbox) blendet ihn ein oder aus. Beim Überfahren steht rechts „Ausblenden“ bzw. „Einblenden“, ein ausgeblendeter Bereich ist leicht gedimmt.

Jeder Ast erscheint nur, wenn das jeweilige Programm in den Einstellungen ausgewählt ist — ohne das bleibt der Ast ganz weg. Die beiden Äste selbst lassen sich wie deine eigenen Listen im Baum verschieben, TrackTab steht dabei aber immer an erster Stelle. 

> [!tip] 
> Sollte eine Fehlermeldung auftreten oder sich Daten in den verbundenen Tools geändert haben, können die Daten jederzeit neu geladen werden. Klicke dazu am Ast des Programms auf „…“ und wähle **Playlisten neu laden**.


Die Liste **Duplikate** zeigt Tracks, die es doppelt gibt — entweder als exakte Kopie (auch mit anderen Tags: gleicher Ton zählt, der Gruppenkopf sagt dann „Gleiches Audio, andere Tags“) oder als derselbe Song in unterschiedlicher Qualität (z. B. einmal als MP3, einmal als FLAC). Als gleicher Song gilt gleicher Interpret und Titel bei höchstens 3 Sekunden Längenunterschied, so wird auch dasselbe Lied auf Single und Sampler gefunden. Kleine Unterschiede in der Schreibweise zählen dabei nicht: „Rather Be (feat. Jess Glynne)“ und „Rather Be feat. Jess Glynne“, „Jubel [Radio Edit]“ und „Jubel (Radio Edit)“, „How Long - Throttle Remix“ und „How Long (Throttle Remix)“, „Bengang“ und „Bengang (Original Mix)“ oder „LMFAO feat. Lil Jon“ und „LMFAO“ gelten als gleich. Ebenso, wenn ein Gast einmal im Titel und einmal beim Interpreten steht („Disclosure“ – „Latch [feat. Sam Smith]“ und „Disclosure & Sam Smith“ – „Latch“) oder nur bei einer Kopie genannt ist. Verschiedene Remixe bleiben verschieden, und eine Radio- neben einer Extended-Fassung (meist deutlich andere Länge) ebenfalls. Jede Gruppe ist eine Karte: oben Interpret und Titel, darunter, worin sich die Kopien unterscheiden („Unterschiede: Album, Genre …“ oder „Exakt gleiche Datei, nur an anderem Ort“). In den Zeilen sind die Zellen mit abweichenden Werten gelb hinterlegt; welche Spalten zu sehen sind, bestimmt wie überall die Spaltenansicht.

**Behalten:** Die Spalte „Behalten“ direkt nach dem Auswahlkästchen (in allen drei Ansichten gleich) markiert die Kopien, die bleiben sollen (grüner Haken, Zeile grün getönt). Vorgewählt ist die beste Kopie: vorhandene Datei vor fehlender, dann die tatsächlich höhere Qualität (verlustfrei vor verlustbehaftet; eine als Fake oder verdächtig erkannte Datei zählt mit ihrer gemessenen statt der angegebenen Bitrate), dann mehr Metadaten (Cover, Genre, BPM, Tonart, Jahr, Album, Albuminterpret, Komponist, Tracknummer, Kommentar), schon in Rekordbox oder Music.app und zuletzt die größere Datei. Sie steht in der Gruppe immer oben. Du kannst beliebig viele Kopien behalten, mindestens eine muss es sein. **Übrige in Papierkorb** und **Kein Duplikat** stehen im Gruppenkopf immer rechts. „Übrige in Papierkorb“ legt nach einer Rückfrage alle Kopien ohne Haken in den Papierkorb. Legst du eine Datei in den Papierkorb (hier oder über das Papierkorb-Symbol einer Zeile), verschwindet der Track auch aus der Music.app-Bibliothek und, wenn Rekordbox eingerichtet ist, aus der Rekordbox-Sammlung. Ist Rekordbox gerade geöffnet, merkt TrackTab das Entfernen vor; „Nach Rekordbox schreiben“ (Menü am Ast „Rekordbox“) holt es nach.

**Reiter Offen / Kein Duplikat:** Oben in der Liste trennen zwei Reiter die offenen Gruppen von denen, die du mit **Kein Duplikat** bestätigt hast. Bestätigte Gruppen sind eingeklappt, ein Klick auf den Kopf klappt sie auf, **Wieder prüfen** holt sie zurück zu den offenen. Kommt zu einer bestätigten Gruppe eine neue Kopie dazu, steht sie automatisch wieder bei den offenen.

![Liste der gefundenen Duplikate](docs/014-duplikate.png)

*Die Duplikate-Liste.*

## Playlisten und Ordner

Über „…“ am Kopf **TrackTab** legst du an: **Neue Playlist**, **Neue Smart Playlist** (siehe unten), **Neuer Playlist-Generator** und **Neuer Ordner**; dort steht auch **M3U importieren**. Das ist derselbe Aufbau wie bei Music App und Rekordbox.

Beim Anlegen wählst du Name, Symbol und Farbe. Ohne Farbe bekommt die Liste ein hellgraues Quadrat. Ordner haben kein eigenes Symbol, bei ihnen wählst du nur die Hintergrundfarbe.

**Rechtsklick:** Auf einen Track in der Tabelle oder eine Liste im Baum öffnet sich dasselbe Menü wie über „…“, direkt an der Maus. Ordner dürfen Ordner enthalten. Ein Klick auf einen Ordner klappt ihn auf oder zu, das Ordnersymbol zeigt dabei offen oder geschlossen. Feine Linien links zeigen, wie tief eine Liste verschachtelt ist.

![Dialog zum Anlegen einer neuen Playlist](docs/015-neue-plalist.png)

*Eine neue Playlist anlegen.*

**Tracks hineinlegen** geht auf drei Wegen: Zeilen aus der Tabelle in die Playlist ziehen (ist die gezogene Zeile Teil deiner Auswahl, wandert die ganze Auswahl mit), über „Zur Playlist hinzufügen …" im Zeilenmenü, oder über denselben Button in der Sammelleiste, wenn mehrere Zeilen ausgewählt sind.

**Reihenfolge der Tracks:** Innerhalb einer Playlist ziehst du Zeilen an ihren Platz. Das geht auch, während eine Spaltensortierung aktiv ist — beim Ablegen schaltet die Ansicht auf deine Reihenfolge zurück, damit du das Ergebnis siehst. Klickst du danach wieder auf einen Spaltenkopf, sortiert die Ansicht wie überall sonst; die selbst gelegte Reihenfolge bleibt gespeichert und kommt zurück, sobald du die Liste erneut öffnest.

**Reihenfolge im Baum:** Alles unter TrackTab lässt sich ziehen und neu anordnen — die festen Ansichten oben, der Ordner „Prüflisten" und die Listen darin ebenso wie deine eigenen. Ziehst du auf die obere oder untere Hälfte eines Eintrags, landet der gezogene davor bzw. dahinter; auf die Mitte eines Ordners, landet er darin.

**Rückgängig:** Über der Tabelle steht der Kopf der geöffneten Playlist mit ↩ und ↪. Sie nehmen Hinzufügen, Entfernen und Umsortieren zurück und wieder vor — auch per Cmd+Z und Cmd+Shift+Z. Der Verlauf gilt für die laufende Sitzung; nach einem Scan oder einem Neuladen beginnt er von vorn.

Über das **⋯**-Menü an jeder Liste, in drei durch Linien getrennte Gruppen: was die Liste selbst betrifft (Bearbeiten mit Name, Symbol und Farbe; bei Smart Playlists Regeln bearbeiten; Duplizieren) — was mit ihrem Inhalt geschieht (Zur Warteschlange, Playlist exportieren) — und Löschen. Löschen entfernt nur die Liste — die Tracks selbst bleiben unangetastet. Bei einem Ordner verschwindet auch sein Inhalt, die Rückfrage sagt es dazu.

**Ordner kopieren:** **Mit Inhalt duplizieren** im ⋯-Menü eines Ordners legt eine Kopie mit dem Zusatz „(Kopie)“ an, samt allen Unterordnern, Playlisten, Smart Playlists, Generatoren und deren Tracks. Bezieht sich eine Smart Playlist oder ein Generator auf eine Playlist im selben Ordner, gilt in der Kopie die kopierte Playlist. Verknüpfungen mit Music.app und Rekordbox, Merklisten-Markierungen, Sperren und Spaltenansichten übernimmt die Kopie nicht. Musikdateien werden nicht kopiert.

## Playlisten "Merken"

Bis zu vier eigene Playlisten lassen sich als Merkliste markieren — zum Beispiel „Neu kaufen", „Im Warenkorb" oder „Zeigen". Das geschieht im Bearbeiten-Dialog der Playlist (Rechtsklick → „Bearbeiten"): dort steht eine Checkbox „Als Merkliste verwenden", zusätzlich zum ohnehin vorhandenen Namen, Icon und Farbe der Playlist. Jede Zeile trägt dann ein farbiges Icon-Quadrat je markierter Playlist; ein Klick fügt den Track hinzu, ein erneuter Klick entfernt ihn wieder. Ein Track kann gleichzeitig in mehreren Merklisten stehen. Anders als beim Ausblenden bleiben gemerkte Tracks überall sichtbar, auch im Export — Merken ist eine reine Kennzeichnung, kein Filter. 

![Merklisten-Playlisten](docs/024-merklisten-playlisten.png)
*Bis zu vier eigene Playlisten lassen sich als Merkliste markieren.*

![Merklisten-Playlisten](docs/023-merklisten-feature.png)
*Die Merklisten werden pro Track angezeigt und in der Mehrfachauswahl*

## Smart Playlists

Eine Smart Playlist hat keinen festen Inhalt, sondern Regeln. Im Regel-Editor legst du fest, ob **allen** oder **beliebigen** Regeln entsprochen werden muss, und baust die Zeilen mit **+** und **−** auf. Bei Vergleichen steht das Zeichen in Klammern dahinter, z. B. „ist ungleich (≠)“ oder „kleiner als (<)“. Das Wertfeld richtet sich nach dem gewählten Feld: bei „Status" bekommst du die Verdikte zur Auswahl, bei „BPM" ein Zahlenfeld, bei „Tonart" die 24 Tonarten in deiner gewählten Schreibweise (die Regel bleibt auch nach einem Wechsel der Schreibweise gültig), bei „Energie" die Stufen 1–10 (ist, ist nicht, mindestens, höchstens — verglichen wird die gerundete Stufe aus der Energie-Spalte), bei „Tags" alle Stimmungen und eigenen Tags, die in deiner Bibliothek vorkommen (hat / hat nicht), bei „In Music.app", „In Rekordbox", „Cover" und „Tempowechsel" ja/nein (dieselben Regeln wie die Schalter `/Cover`, `/HotCues` und `/Tempowechsel` der Suche), bei „Hot Cues" und „Memory Cues" ist ja/nein oder mehr als / weniger als / genau eine Anzahl (Memory Cues zählen Memory-Loops mit; es gelten deine Cues aus der DJ-Ansicht vor denen aus Rekordbox), bei „Playlist" alle deiner Listen im Baum (ist in / ist nicht in). Damit baust du z. B. „Genre ist House und Playlist ist nicht in Set Freitag". Auch Merklisten, andere Smart Playlists und Ordner (= alles in den Listen darunter) lassen sich wählen. Die Feldliste ist alphabetisch sortiert.

![Regel-Editor einer Smart Playlist](docs/007-playlist-smart-regeln.png)

*Regeln einer Smart Playlist bearbeiten.*

In der Fußzeile schaltest du „Begrenzen auf“ ein und begrenzt die Liste auf eine Anzahl Objekte, eine Spielzeit oder eine Speichergröße — ausgewählt nach zuletzt hinzugefügt oder Zufall. Unter dem Dialog steht laufend, wie viele Tracks die Regeln gerade treffen.

Berechnet wird beim Start des Programms und jedes Mal, wenn du die Liste im Baum anklickst — nicht dauernd im Hintergrund.

## Playlist-Generator

Der Playlist-Generator baut dir ein Set entlang einer **Energiekurve**. Du legst ihn über „…“ am Kopf **TrackTab** → **Neuer Playlist-Generator** an. Er erscheint dann wie eine Playlist im Baum. Jeder Generator merkt sich seine Einstellungen und Tracks, du kannst also mehrere anlegen, zum Beispiel „Warm-up Freitag“ und „Peak“.

Den Generator selbst gibt es nur in der Ansicht **Bearbeiten**. In **DJ** und **Player** zeigt er seine Tracks wie eine normale Playlist in Slot-Reihenfolge, neben dem Namen steht „Generator-Playlist“.

Wählst du in „Bearbeiten“ einen Generator aus, siehst du statt der Tabelle:

- **Einstellungen** (einklappbar):
  - **Liederpool:** aus welchen Tracks der Generator wählt. Du schreibst ihn wie eine Suche in der Suchleiste, z. B. `/Genre House /BPM 120-128 /Add 30d` (siehe [Suchen und filtern](#suchen-und-filtern)). Über **Erweitert** klappst du dieselben Parameter als Eingabefelder auf. Ausgeblendete Tracks bleiben standardmäßig draußen (`/No /Ausgeblendet`, unter **Ausgeblendet** steht „nein“) — mit „egal“ zählen sie mit, mit „ja“ wählt der Generator nur aus ihnen. Darunter steht, wie viele Tracks gerade im Pool und wie viele schon analysiert sind.
  - **Quelle:** ganze Bibliothek oder eine deiner eigenen Playlisten. Die festen Prüflisten (Korrekt, Fake …) stehen hier bewusst nicht, dafür gibt es `/Status` im Liederpool.
  - **Übergänge** und **Stimmung** (siehe unten).
- **Übergänge:** Regeln zum jeweils vorigen Track.
  - **BPM** (Auswahlfeld): ±0, ±3, ±5, ±7 oder egal. Bei **Tempo** zählt mit „½ · 2×“ halbes oder doppeltes Tempo als passend (z. B. 87 ↔ 174 BPM), „Aus“ schaltet das ab. Bei Tracks mit Tempowechsel zählt das Tempo am jeweiligen Ende: Ein Transition-Track 100 → 128 passt hinter einen 100er und vor einen 128er. Erkannt wird der Wechsel aus dem Beatgrid oder aus Titel bzw. Dateiname (wie bei `/Tempowechsel` in der Suche); die BPM-Spalte des Slots zeigt dann „100→128“.
  - **Tonart zum vorigen Track** (auf dem Camelot-Rad). Unter dem Feld steht, welche Tonarten nach 8A erlaubt sind:
    - **Egal:** alle Tonarten.
    - **Ähnliche Tonarten:** bis zu zwei Schritte, dazu der Wechsel A↔B mit höchstens einem Schritt (nach 8A: 6A bis 10A und 7B bis 9B).
    - **Nur sicher passende:** gleiche Tonart, ein Schritt weiter oder der Wechsel A↔B (nach 8A: 7A, 8A, 9A und 8B).
    - **Harmonic Mixing (mit Sprüngen):** die sicher passenden Tonarten, dazu vereinzelt Sprünge: **Energy Boost +2** (8A → 10A) und **Dramatischer Wechsel −5**, auf dem Rad gleich +7 (8A → 3A), vor allem wenn die Energiekurve steigt; selten **Überraschung −3** (8A → 5A). Zwischen zwei Sprüngen liegen mindestens vier sichere Übergänge. Nur wenn sonst kein Track passt, rücken sie enger zusammen. In der Slot-Liste steht an jedem Sprung ein blauer Hinweis.
- **Stimmung:** Drehregler für Stimmungen wie Düster, Deep, Groovy, Melodisch, Euphorisch und Aggressiv. Weitere fügst du über **+ Regler** unter den Reglern hinzu; ein Regler verschwindet über das × darunter.
  - Senkrecht ziehen stellt ein: nach oben „mehr“, nach unten „weniger“ bzw. „meiden“. Doppelklick setzt zurück.
  - **Tendenz** gewichtet die Regler nur.
  - **Muss passen** nimmt ausschließlich Tracks, bei denen jede aufgedrehte Stimmung erkannt wurde (und keine zugedrehte).
  - **Kohäsion** hält aufeinanderfolgende Tracks stilistisch beieinander: Je weiter aufgedreht, desto ähnlicher muss der Stil (die erkannten Discogs-Stile) dem des vorigen Tracks sein. Zugedreht spielt der Stil keine Rolle.

  ![Playlist-Generator: Einstellungen](docs/036-playlist-builder.png)

  *Einstellungen des Generators: Liederpool, Übergänge und Stimmungsregler.*
- **Verlauf** (eigenes Panel zusammen mit der Energiekurve): eine Vorlage (Ausgewogen, Warm-up, Energy Build, Peak Time, Welle, Cool-down) oder eine deiner **eigenen Kurven**, dazu die Zahl der **Slots**. Die Slotzahl stellst du mit **−** und **+** oder per Eingabe ein. Oder du trägst unter **Wunschzeit (Min.)** ein, wie lange das Set dauern soll: **Füllen** und **Neu würfeln** bestimmen die Slotzahl dann selbst und geben dir rund 10 % mehr Spielzeit, damit du beim Auflegen Auswahl hast (bei 60 Minuten also etwa 1 h 06). Gesperrte Tracks und beim Füllen auch alle schon belegten bleiben stehen. Reichen die passenden Tracks nicht, sagt dir das ein Hinweis. Änderst du die Slotzahl von Hand, gilt die Wunschzeit nicht mehr. Rechts stehen kleine Boxen: **Belegt** (Slots mit Track), **Ziel** (nur mit Wunschzeit: die Wunschzeit plus 10 %) und die geschätzte Spielzeit des Sets. **Volle Zeit** zählt jeden Track von Ende Intro bis Anfang Outro (Intro und Outro liegen beim Mixen ohnehin über dem Nachbartrack), **Halbe Zeit** rechnet mit einem halben Track je Slot – dem Mittel aus „Ende Intro bis Breakdown nach dem ersten Drop“ und „Breakdown bis Anfang Outro“. Grundlage sind die Phrasen der Tracks (siehe DJ-Ansicht). Tracks ohne Phrasen zählen mit ihrer vollen Länge; wie viele das sind, steht im Tooltip. Mit dem Speichern-Symbol legst du die aktuelle Kurve unter einem Namen ab. Sie steht dann in jedem Generator unter „Eigene Kurven“ zur Wahl und passt sich dort an die Slotzahl an. Gleicher Name überschreibt, der Papierkorb daneben löscht eine gewählte eigene Kurve.
- **Energiekurve:** Jeder Punkt ist ein Slot, links steht die Skala E1–E10, unten die Slotnummer. Ein Klick in die Spalte eines Slots setzt seine Soll-Energie genau auf die angeklickte Stufe — so legst du z. B. Slot 1 auf E2, Slot 2 auf E4 und Slot 3 auf E6 und lässt danach **Füllen** laufen. Hältst du die Maustaste gedrückt und ziehst über mehrere Slots, zeichnest du die Kurve in einem Zug. Die Vorlage heißt dann „Eigene Kurve“. Die hellblauen Punkte zeigen die tatsächliche Energie der eingesetzten Tracks.
- **Slots:** die Tracks in ihrer Reihenfolge.
  - Jeder belegte Slot zeigt die Waveform des Tracks, farbig wie unter ⚙ Einstellungen → Darstellung und Suche → „Waveform-Farbe in Bearbeiten und Player“ eingestellt, mit den Hot Cues und Memory Cues wie in Bearbeiten und Player (deine Bearbeitungen aus der DJ-Ansicht vor Rekordbox) und darunter einer schmalen Leiste mit den Phrasen von TrackTab in ihren festen Farben. Ein Klick hinein springt an diese Stelle; läuft der Slot gerade, siehst du dort den Fortschritt.
  - Ein Klick spielt ab, die folgenden Slots kommen in die Warteschlange. Durch Ziehen sortierst du um. Ein Slot lässt sich auch auf eine andere Playlist im Baum ziehen.
  - Das **Schloss** sperrt einen Track: Er bleibt beim Neu-Würfeln stehen.
  - Je Slot kannst du **neu belegen**, aus **Alternativen** wählen, den Track herausnehmen oder den Slot löschen.
  - Verletzt ein Übergang deine Regeln (etwa nach Umsortieren), steht dazwischen ein roter Hinweis wie „−34 BPM · Tonart-Clash“.

  ![Playlist-Generator: Energiekurve und Slots](docs/037-playlist-builder-output.png)

  *Generator mit Energiekurve und belegten Slots, Warnhinweisen an Übergängen und Schloss-Symbol je Slot.*

Die Leiste mit den Knöpfen steht zwischen Energiekurve und Slots. Beim Scrollen bleibt sie immer sichtbar: unten, solange du an den Einstellungen arbeitest, oben, während du die Slots durchgehst. **Füllen** füllt nur die leeren Slots (mit Wunschzeit passt es auch deren Zahl an), **Neu würfeln** belegt alle nicht gesperrten Slots neu, und **Leeren** räumt sie. Über **Playlist Export** exportierst du das Set (M3U8). **Als Playlist speichern** legt eine normale Playlist mit der aktuellen Belegung an; sie ändert sich danach nicht mehr mit dem Generator. Im Menü „…“ am Baumeintrag stehen außerdem Warteschlange und Duplizieren.

Der Generator nutzt nur Tracks mit einer Genre-/Stimmungsanalyse, denn er braucht ihre Energie und Stimmung. Unter dem Liederpool steht, wie viele Tracks schon analysiert sind. Fehlen noch viele, startest du über „Bibliothek scannen“ einen Scan mit der Option „Genre, Stimmung & Energie“ (siehe [Genre, Stimmung und Energie](#genre-stimmung-und-energie)). Lässt sich ein Slot mit deinen Regeln nicht füllen, lockert der Generator für diesen einen Slot erst die Tonart-, dann die BPM-Regel und markiert den Übergang.

## Fremde Playlisten

Klappst du **Music App** oder **Rekordbox** auf, liest TrackTab deren Playlisten-Baum. Ein Klick auf eine Liste zeigt ihre Tracks in genau der Reihenfolge, die dort gilt.

Tracks, zu denen TrackTab keine Datei hat, stehen trotzdem an ihrer Stelle in der Liste — gedämpft und mit einem Hinweis: **keine lokale Datei** (ein Apple-Music-Track aus der Cloud) oder **nicht in TrackTab** (eine Datei außerhalb der gescannten Ordner). So bleibt die Reihenfolge nachvollziehbar, statt dass Lücken entstehen. Diese Zeilen zählen nirgends mit und lassen sich nicht abspielen oder bearbeiten. Führt Music einen eigenen Track nur noch als Cloud-Eintrag (das passiert etwa, wenn du ihn am iPhone zu einer Playlist hinzufügst), erkennt TrackTab ihn trotzdem an Titel, Interpret und Dateigröße wieder und zeigt ihn als normalen Track.

**Tracks per Drag & Drop in eine Rekordbox-Playlist ziehen:** Zieh einen oder mehrere Tracks aus der Tabelle auf eine normale Rekordbox-Playlist im Baum. Ist **Rekordbox geschlossen**, schreibt TrackTab sie direkt in Rekordbox' Datenbank (vorher entsteht automatisch ein Backup). Ist es geöffnet, merkt TrackTab die Tracks vor, siehe [Rekordbox ist geöffnet](#rekordbox-geoeffnet). Ordner und Smart Playlists sind kein Ziel. Tracks, die schon in dieser Playlist liegen, werden übersprungen, und TrackTab sagt dir, wie viele das waren. Ob ein Track schon in der Rekordbox-Sammlung oder in anderen Playlisten steht, spielt keine Rolle.

Was mitkommt: Tracks, die Rekordbox noch nicht kennt, bringen TrackTabs Beatgrid, Phrasen und Cues gleich mit, wie beim Knopf **Zu Rekordbox hinzufügen** in der DJ-Ansicht. Sie kommen dabei immer auch in die Rekordbox-Sammlung. Tracks, die Rekordbox schon kennt, werden nur in die Playlist eingetragen. Sonst ändert sich an ihnen nichts, außer ihren My Tags, wenn du deren Übertragung eingeschaltet hast (siehe [Genre, Stimmung und Energie](#genre-stimmung-und-energie)).

Willst du auch Beatgrid, Phrasen und Cues vorhandener Tracks übertragen, wähle **Mit TrackTab abgleichen …** im „…“-Menü der Rekordbox-Playlist. Es öffnet sich eine Liste ihrer Tracks: Angehakte bekommen TrackTabs Stand (wie **Rekordbox Update**), die übrigen bleiben, wie sie sind. Vorab angehakt sind die Tracks, bei denen TrackTab etwas anderes hat als Rekordbox (rote Spalte Rekordbox). **Alle**, **Keine** und **Nur abweichende** setzen die Haken auf einmal, **Abbrechen** schreibt nichts.

Danach meldet TrackTab, was passiert ist. **Rot** heißt immer: Der Track ist nicht in der Playlist, „Details“ nennt den Grund. **Gelb** heißt: Der Track ist in der Playlist, aber Beatgrid, Phrasen oder My Tags kamen nicht vollständig mit.

**Playlisten verknüpfen:** Über „…“ → **Verknüpfen …** an einer eigenen Playlist oder Smart Playlist wählst du je eine Playlist in Music.app und Rekordbox: Ein Klick auf das Feld öffnet den Playlist-Baum des Programms, dort wählst du die Playlist, „nicht verknüpft“ oder „Neue Playlist anlegen“ (gleicher Name wie in TrackTab). Playlisten, die schon mit einer anderen Liste verknüpft sind, sind dort ausgegraut. Danach halten alle denselben Inhalt: Was du in einer davon hinzufügst oder entfernst, gilt beim nächsten Abgleich überall. Die Reihenfolge bestimmt TrackTab (in Rekordbox übernommen, Music.app sortiert nicht um). Abgeglichen wird beim Öffnen der Liste, kurz nach jeder Änderung an ihr, beim Start und über **Jetzt abgleichen** im Listenkopf; dort steht auch, wann zuletzt abgeglichen wurde. Ein Ketten-Symbol im Baum zeigt verknüpfte Listen, ein Punkt daran heißt „ausstehend“ (Rekordbox lief, es wird beim nächsten Abgleich nachgeholt) oder „Problem“.
- Smart Playlists von TrackTab füllen die verknüpften Playlisten nur in eine Richtung. Änderungen dort werden überschrieben. So bekommst du in Music.app eine „smarte“ Liste mit TrackTab-Regeln.
- Fehlen Tracks in der Music-Mediathek, fragt TrackTab, ob sie importiert werden sollen.
- Würden auf einmal viele Tracks entfernt oder liefert ein Programm plötzlich eine leere Liste, fragt TrackTab vorher nach.
- Titel, die TrackTab nicht kennt (z. B. Apple-Music-Titel ohne Datei), bleiben in Music und Rekordbox unangetastet.

**Tracks in eine Music-Playlist ziehen:** wie bei Rekordbox. Tracks, die noch nicht in der Music-Mediathek sind, importiert TrackTab nach einer Rückfrage zuerst.

**Rekordbox-Playlisten bearbeiten:** In einer geöffneten Rekordbox-Playlist (keine Smart Playlist) gibt es im „…"-Menü einer Zeile und in der Leiste für ausgewählte Tracks zwei Befehle:

- **Aus Rekordbox-Playlist entfernen** — nimmt nur den Eintrag aus dieser Playlist. Der Track bleibt in der Rekordbox-Sammlung und in allen anderen Playlisten.
- **Aus Rekordbox entfernen** — wirkt wie Rekordbox' eigenes „Von der Sammlung entfernen": Der Track verschwindet aus allen Rekordbox-Playlisten, Cues und Verlauf entfallen. Die Audiodatei bleibt liegen. Vorher fragt TrackTab nach und zeigt, wie viele Playlist-Einträge betroffen sind. Diesen Befehl gibt es auch in allen anderen Listen für Tracks mit Rekordbox-Haken. TrackTab räumt dabei auch seinen eigenen Stand zu diesem Track ab: das aus Rekordbox übernommene Beatgrid, die Phrasen und Cues sowie den Cover-Ordner (landet mit der Analyse in der Sicherung). Deine Bearbeitungen aus der DJ-Ansicht und TrackTabs eigene Analyse bleiben.

**Reihenfolge ändern:** Zieh Zeilen innerhalb einer Rekordbox-Playlist an eine neue Stelle — die neue Reihenfolge wird in Rekordbox übernommen. Die Spalte **„#"** zeigt die Position in der Playlist (auch in eigenen und Music-App-Playlisten). Sortierst du die Tabelle nach einer anderen Spalte, z. B. nach Titel, ändert das nur die Ansicht; die Zahlen in „#" bleiben die echte Reihenfolge. Ein Klick auf „#" (oder der dritte Klick auf eine andere Spalte) stellt die Playlist-Reihenfolge wieder her.

Für alle drei Aktionen gilt: **Rekordbox muss geschlossen sein**, ebenso der Hintergrunddienst „rekordboxAgent" (Menüleisten-Symbol). Vor jeder Aktion legt TrackTab ein vollständiges Backup der Rekordbox-Bibliothek an, bei einer Sammelaktion über viele Tracks einmal für die ganze Aktion (`backup/rekordbox/`, zu öffnen über ⚙ Einstellungen → Rekordbox → „Rekordbox-Backup-Ordner öffnen“); beim Entfernen aus der Sammlung wandert auch die Rekordbox-Analyse des Tracks (Beatgrid, Wellenform) dorthin, sodass sich alles vollständig zurückspielen lässt.

<a id="rekordbox-smart"></a>
**Smart Playlists in Rekordbox:** Über „…“ am Rekordbox-Ast oder an einem Ordner legst du mit **Neue Smart Playlist** eine Playlist an, deren Inhalt Rekordbox selbst aus Regeln berechnet. **Regeln bearbeiten …** ändert die Regeln einer vorhandenen. Der Dialog ist derselbe wie bei eigenen Smart Playlists, die Auswahl zeigt aber alle Regeln in einer alphabetischen Liste. Gesperrte sind grau, der Grund steht in Klammern dahinter:
- **Wählbar:** Titel, Künstler, Album, Albumkünstler, Komponist, Genre, Kommentar, Jahr, Dauer, Tonart, Hinzugefügt, Veröffentlicht, Erstelldatum, Original-Interpret, Mix-Name, Remixer, Label, Dateiname, BPM (mit bis zu zwei Nachkommastellen), Bewertung, Farbe, Plays Rekordbox und My Tag. „Hinzugefügt“ meint das Datum in Rekordbox. Tonarten stehen so da, wie Rekordbox sie schreibt. Bewertung und Farbe vergleicht Rekordbox mit seinem eigenen Stand: Sterne aus TrackTab zählen erst, wenn sie [nach Rekordbox geschrieben](#bewertung-und-plays) sind.
- **Gesperrt, „kennt Rekordbox nicht“:** Status, Cutoff, Energie, Lautheit, Hot Cues, Playlist, Plays TrackTab und die übrigen Regeln, die nur TrackTab kennt. Auch eine Begrenzung gibt es in Rekordbox nicht. Brauchst du sie trotzdem, leg die Smart Playlist in TrackTab an und verknüpfe sie mit einer Rekordbox-Playlist (siehe „Playlisten verknüpfen“).

![Regeln einer Smart Playlist in Rekordbox](docs/059-rekordbox-smart-regeln.png)

*Regeln einer Rekordbox-Smart-Playlist in TrackTab bearbeiten.*

Regeln aus Rekordbox, die TrackTab nicht bearbeiten kann, stehen mit Schloss in der Liste und bleiben beim Speichern unverändert. Die Trefferzahl im Dialog rechnet TrackTab nach, maßgeblich ist, was Rekordbox zeigt. Bei Mix-Name und Erstelldatum kann TrackTab nicht nachrechnen: Solche Playlisten stehen ohne Trefferzahl und ohne Inhalt da, in Rekordbox funktionieren sie normal. Ist Rekordbox geöffnet, wird die Änderung vorgemerkt. Wurden die Regeln dort inzwischen geändert, überschreibt TrackTab sie nicht, sondern meldet es.

Einzelne Rekordbox-Smart-Playlists verwenden Zeitregeln, die nur Rekordbox selbst auswerten kann. Sie erscheinen im Baum, ihr Inhalt bleibt aber leer — TrackTab sagt das beim Öffnen.

![Playlisten aus anderen Programmen](docs/025-fremde-playlisten.png)

*Cloud-Titel aus Apple Music stehen in der Playlist und sind mit „keine lokale Datei“ markiert.*


## Suchen und filtern

Das Suchfeld über der Tabelle durchsucht standardmäßig Künstler, Titel, Album und Pfad — und zwar tippfehlertolerant (wie stark, stellst du unter „⚙ Einstellungen → Darstellung und Suche" ein). Es kann aber deutlich mehr. Der Button **ⓘ Suchhilfe** listet jederzeit alle Parameter mit Beispielen auf.

![Suche mit Parametern](docs/016-suchparameter.png)

*Suche mit Parametern.*

![Erweiterte Suche](docs/016-2-erweiterte-suche.png)

*„Erweitert“: alle Parameter als Eingabefelder, gruppiert nach Track, Mix, Datei und Prüfung sowie Zustand.*

**Alles, was nebeneinander steht, muss zutreffen (UND).**

| Du schreibst | Ergebnis |
|---|---|
| `guetta memories` | beide Wörter müssen vorkommen |
| `"radio edit"` | genau diese Wortfolge (Anführungszeichen = wortgetreu, keine Tippfehler-Toleranz) |
| `/Genre House` | nur im Genre suchen |
| `/Genre "Deep House"` | mehrwortige Werte gehören in Anführungszeichen |
| `/Genre (House OR Dance)` | eins von beidem genügt |
| `/Genre House /BPM 124-128` | beides zusammen |
| `/Album =Pop` | **exakt**: nur das Album „Pop", nicht „King of Pop" (Groß-/Kleinschreibung egal) |
| `/Album ="Pop Hits"` | exakt, mehrwortig |
| `/Album (=Pop OR =Rock)` | eines von beiden exakt |
| `/Album =` oder `/Album =""` | Feld ist **leer** — geht ebenso bei `/Genre`, `/Jahr`, `/BPM`, `/Komponist` … |
| `/Label Spinnin` · `/Remixer SGT` | Label bzw. Remixer |
| `/Herkunft Beatport` · `/Herkunft =""` | woher der Track stammt; `=""` findet Tracks ohne Angabe |
| `/Bewertung 5` · `/Bewertung >=4` · `/Bewertung 0` | Sterne; `0` findet Tracks ohne Bewertung |
| `/Plays 0` · `/PlaysTrackTab >5` | wie oft in Rekordbox bzw. in TrackTab gespielt |
| `/Gespielt <2025` · `/Gespielt >2026` | zuletzt in Rekordbox gespielt, mit Datum wie bei `/Add` |
| `/Key 8A` · `/Key Am` · `/Key 8` | Tonart in **jeder** Schreibweise (Camelot, Open Key, Notennamen); eine reine Zahl trifft Moll und Dur dieser Position (`8` → 8A und 8B) |
| `/Cover` · `/No /Cover` | nur Tracks mit bzw. ohne eingebettetes Cover |
| `/Music` · `/No /Music` | nur Tracks, die in der Music.app-Bibliothek sind bzw. nicht |
| `/Rekordbox` · `/No /Rekordbox` | nur Tracks, die in Rekordbox sind bzw. nicht |
| `/HotCues` · `/No /HotCues` | nur Tracks mit mindestens einem Hot Cue bzw. ohne. Es zählt, was TrackTab in der DJ-Ansicht zeigt: eigene Cues (DJ-Editor, Auto Cue) vor denen aus Rekordbox; steht „Beatgrid & Phrasen anzeigen aus“ auf „Nur TrackTab“, zählen nur die eigenen. `/Rekordbox /No /HotCues` findet Tracks, die noch Cues brauchen |
| `/Tempowechsel` · `/No /Tempowechsel` | nur Tracks mit Tempowechsel bzw. alle anderen. Dazu zählt ein Track mit Tempowechsel im Beatgrid (sobald er einmal im DJ-Editor offen war) und jeder, in dessen Titel oder Dateiname „Transition“ (auch „Trans“, „Transistion“) oder eine Tempo-Folge wie „100-128“, „(128 - 80 BPM)“ oder „126 To 70 BPM“ steht. Auch als Schalter in der erweiterten Suche unter „Mix“ und im Liederpool des Playlist-Generators |
| `/No Acapella` | schließt „Acapella" aus |
| `/No /Genre (Acapella OR Instrumental)` | schließt beide Genres aus |

**Wichtig bei mehreren Wörtern:** Ein Parameter nimmt immer nur das *nächste* Element. `/Genre Deep House` sucht also im Genre nach „Deep" und zusätzlich überall nach „House" — gemeint ist meist `/Genre "Deep House"`. Beim Auswählen eines Vorschlags aus der Liste setzt TrackTab die Anführungszeichen von selbst.

Genauso bei **`/No`**: Es verneint immer nur das direkt Folgende. `/No Acapella "David Guetta"` sucht nach „David Guetta" und schließt dabei „Acapella" aus.

**Zahlen und Datumsangaben** verstehen Vergleiche und Bereiche: `/BPM >128`, `/BPM >=128`, `/Jahr 2020-2024`, `/Länge >10:00`, `/Deklariert >256`, `/Konfidenz 0,6-0,9`, `/Add >2026`. Leerzeichen um `>` oder `-` stören nicht (`/Länge > 10:00`, `/BPM 120 - 128`), Kommazahlen gehen mit Komma oder Punkt. Eine ganze BPM-Zahl gilt bis zur nächsten: `/BPM 124` findet auch 124,5. Die Dauer schreibst du als `mm:ss` – eine Zahl ohne Doppelpunkt sind Sekunden (`/Dauer >600` = über 10 Minuten). Datumsangaben gehen als `20.06.2026`, `20-06-2026` oder `2026-06-20`, als Jahr (`/Add 2026`) oder als Bereich (`/Add 2025-2026`). Für „kürzlich hinzugefügt“ gibt es `/Add 30d` (in den letzten 30 Tagen), `/Add >30d` zeigt alles, was länger her ist.

**Ausgeblendete Tracks** erreichst du mit `/Ausgeblendet` — der Parameter braucht keinen Wert. Umgekehrt blendet `/No /Ausgeblendet` sie in jeder Liste aus. Und `/Status` grenzt auf ein Prüfergebnis ein (`/Status Fake`, `/Status verd`, `/No /Status Korrekt`); sobald du `/Status` getippt hast, erscheinen alle möglichen Werte zur Auswahl.

**Suchleiste:** Erkannte Parameter und Standardfilter stehen als Badges direkt im Suchfeld, rechts daneben die Trefferzahl. Gefiltert wird schon beim Tippen. Sobald du am Feldanfang `/` tippst, öffnet sich ein Badge mit gestricheltem Rand, und du schreibst direkt darin weiter: erst den Parameter (`/Län` – die Vorschläge helfen), nach Leertaste oder Auswahl zeigt der Badge den erkannten Namen (`Dauer:`) und du tippst den Wert im Badge, das Feld zeigt dazu Beispiele. Ein Wert aus mehreren Wörtern gilt als Ganzes (`/Künstler David Guetta` sucht nach „David Guetta“, Anführungszeichen sind nicht nötig); erst ein weiterer `/Parameter` beginnt einen neuen Badge. Enter übernimmt den Wert, der Badge wird fertig, und du kannst den nächsten Begriff tippen. Ein unbekannter Parameter färbt den Badge rot. Ein Badge mit Pfad zeigt nur den Dateinamen („…/Datei.mp3“), der volle Pfad steht im Tooltip. `/No` bleibt im Badge stehen („Nicht“), bis der eigentliche Parameter folgt; Schalter ohne Wert wie `/Cover` werden gleich zum fertigen Badge. **Freier Text** öffnet ebenfalls einen Badge („Enthält:“), sobald du ein Wort tippst. Alles darin ist ein Suchbegriff in genau dieser Wortfolge: „Enthält: david guetta“ findet „David Guetta“, aber nicht „Guetta … David“. Willst du zwei Wörter unabhängig voneinander suchen, mach zwei Badges (`david`, Enter, `guetta`); dann muss beides vorkommen, egal in welcher Reihenfolge. Tippst du im Text-Badge ein Leerzeichen und `/`, wird der Text fertig und ein Parameter-Badge beginnt (`levels /Dauer >3:00`). Eingefügter Text wird genauso zerlegt. Enter, Esc oder ein Klick neben das Feld übernehmen den offenen Badge, × verwirft ihn, Rücktaste im leeren Badge geht einen Schritt zurück (vom Wert zum Parameternamen); nur ein Parameter-Badge mit unfertigem Namen wird mit Esc wieder normaler Text (z. B. ein eingefügter Pfad). **Klick auf einen fertigen Badge** öffnet ihn an seinem Platz zum Bearbeiten, die Schreibmarke steht dort, wo du geklickt hast; ein Klick auf den Parameternamen (z. B. „Dauer“) holt den Namen zum Ändern ins Feld. Rücktaste im leeren Feld öffnet den Badge davor, Badge für Badge. **Mit den Pfeiltasten** bewegst du dich Zeichen für Zeichen durch alle Badges: Pfeil links am Anfang des Feldes springt ans Ende des Badges davor, bei einem Parameter-Badge erst in den Namen; Pfeil rechts am Ende springt in den Badge dahinter. Cmd+Pfeil springt je Druck einen ganzen Badge weiter. **Speichern-Symbol** am Badge: Der Filter wird ein Standard-Suchfilter (wie in den Einstellungen unter „Standard-Suchfilter“) und gilt dauerhaft, auch nach dem Neuladen; der Badge wechselt dafür in die Farbe der Standardfilter. Das durchgestrichene Speichern-Symbol an einem Standardfilter entfernt ihn wieder aus den Einstellungen, in der laufenden Suche bleibt er als normaler Badge stehen. Das × an einem Standardfilter blendet ihn wie bisher nur für diese Sitzung aus. Auch gespeicherte Badges lassen sich per Klick oder mit den Pfeiltasten bearbeiten; mit Enter, Esc oder einem Klick daneben wird die Änderung gleich in den Einstellungen gespeichert, an derselben Stelle. Leerst du einen gespeicherten Badge oder verwirfst ihn mit ×, bleibt er unverändert; entfernen geht nur über das durchgestrichene Speichern-Symbol. Hat ein anderes Fenster denselben Filter inzwischen geändert, wird deine Änderung nicht gespeichert; ein gelber Hinweis erscheint und der aktuelle Stand wird geladen. Eine Kurzfassung der Bedienung steht auch in der Suchhilfe. Shift+Pfeil links markiert Badges von rechts nach links, Cmd+A markiert alle, Löschen entfernt die markierten; das × an einem Badge nimmt den Filter heraus. Neben dem Feld liegen **Erweitert**, die Suchhilfe (i), **nach Album gruppieren** (Platten-Symbol, farbig = an) und **Export** mit CSV- und Playlist-Export. Beim Gruppieren nach Album stehen Sampler mit allen Interpreten und Mehrfach-Alben mit allen Discs unter einem gemeinsamen Kopf. Sortierst du dabei nach einer Spalte, ordnet sie die Alben: Jedes Album steht dort, wo sein erster Track stünde. Nach „Hinzugefügt“ (z. B. in „Zuletzt hinzugefügt“) steht so das Album mit dem neuesten Track oben, vollständig. Innerhalb eines Albums gilt die Reihenfolge nach Disc und Tracknummer. Fehlt die Tracknummer bei allen oder nur bei einigen Tracks einer Disc, sortiert TrackTab diese Disc nach Jahr (ohne Jahr ans Ende) und bei gleichem Jahr alphabetisch nach Titel. Dieselbe Reihenfolge gilt beim Sortieren nach der Spalte „Album“ und in den Listen „Album“ und „Künstler“.

**Erweiterte Suche:** Der Button **Erweitert** klappt alle Parameter als Eingabefelder auf, nach Gruppen geordnet: Track, Mix, Datei und Prüfung, Zustand. Belegte Felder sind farbig umrandet. Die Felder schreiben dieselben Parameter in die Suchleiste, und umgekehrt füllen getippte Parameter die Felder. Du kannst also beides mischen. Die Zahl am Button zeigt, wie viele Felder gerade belegt sind; **Felder leeren** nimmt alle Feld-Parameter wieder heraus, dein freier Suchtext bleibt stehen. Ausschlüsse mit `/No` (außer bei den Ja/Nein-Feldern wie Cover) schreibst du weiter direkt in die Suchleiste.

Jeder erkannte Parameter erscheint nach Enter als **Chip** im Suchfeld — ein Klick auf das × dort nimmt genau diesen Teil wieder aus der Suche heraus. Chips in anderer Farbe sind Standard-Suchfilter aus den Einstellungen: die gelten immer, lassen sich hier aber für die laufende Sitzung abschalten.

## Spalten anpassen

Jede Spalte lässt sich in der Breite ziehen und in der Reihenfolge verschieben (Überschrift greifen und ziehen). Ein Doppelklick auf den Rand rechts an der Überschrift macht die Spalte so breit wie ihr breitester gerade angezeigter Eintrag, wie in Excel. Über das Spalten-Symbol ganz rechts in der Suchleiste blendest du weitere Informationen ein oder aus (in der DJ-Ansicht ist es gesperrt, dort ist die Spaltenliste fest) — z. B. Titel, Künstler, Cover, Album, Genre, Jahr, BPM, Tonart, „Format“ (MP3, AAC, ALAC, FLAC, WAV, AIFF; ALAC und AAC werden auch in `.m4a` getrennt erkannt), „Samplerate“, „Dateigröße“ oder „Zuletzt geändert“ (Änderungszeit der Datei, auch nach eigenen Tag- und Cover-Änderungen aktuell). Diese vier Spalten sind in bestehenden Ansichten zunächst ausgeblendet. In den Prüflisten (Korrekt, Verdächtig, Fake, Unklar, Manuell korrigiert) lässt sich „Status“ nicht abwählen. Im Menü ist der Haken dort gesperrt und mit einem Schloss markiert. Verschieben kannst du die Spalte trotzdem. Ein Klick auf ein Bild in der Spalte „Cover“ zeigt es groß; mit Cmd+← und Cmd+→ blätterst du dort durch die Cover der aktuell angezeigten Liste (unten steht die Position, z. B. „3 von 120“).

![Spalten-Menü](docs/022-spalten-anbpassen.png)

*Das Spalten-Menü.*

**Eine Ansicht speichern.** `Ansicht speichern` im Spalten-Menü legt die aktuelle Zusammenstellung — welche Spalten sichtbar sind, in welcher Reihenfolge und wie breit — unter einem Namen ab. Vergibst du einen Namen, den es schon gibt, wird diese Ansicht überschrieben; ein neuer Name legt eine neue an. Die gespeicherte Ansicht übernimmt sofort die gerade geöffnete Liste. Bis zu 20 Ansichten sind möglich.

**Die fünf Standard-Ansichten.** „Bearbeiten“ und „Player“ gelten in ihrer Ansicht für jede Liste, die nichts anderes bekommt. Ab Werk stehen dort Status, Cover, Künstler und Titel vorn, dahinter die Messwerte. „Prüfliste“ ist dem Ordner Prüflisten zugewiesen und gilt damit für die Status-Listen und Duplikate. „Auffälligkeiten“ (Auffälligkeiten, Cover, Titel – Interpret) gilt für die Liste Auffälligkeiten, „Einzelprüfung“ für die Einzelprüfung. Alle fünf lassen sich bearbeiten, aber nicht löschen.

**Pfad.** Die Spalte „Titel – Interpret (Pfad)“ zeigt den Pfad ab dem Bibliotheksordner aus den Einstellungen, davor steht „…“ (etwa „…/Music/Künstler/Album/Titel.mp3“). Ein Klick kopiert trotzdem den vollständigen Pfad, beim Überfahren steht er im Tooltip. Die Spalte „Titel – Interpret (Format, Bitrate, Pfad, Ordner)“ zeigt Titel und Interpret in einer Zelle, darunter Format und Bitrate mit Knöpfen zum Pfad kopieren und für den Ordner im Finder. Die DJ-Ansicht hat eine feste Spaltenliste und ist davon ausgenommen.

**Eine Ansicht laden.** Das Auswahlfeld oben im Spalten-Menü bestimmt, welche gespeicherte Ansicht die gerade geöffnete Liste verwendet. Der erste Eintrag („Keine – …“) heißt: keine eigene, die Liste nimmt, was darüber gilt, also die Ansicht ihres Ordners oder sonst den Standard von Bearbeiten bzw. Player. Daneben steht, welche Ansicht das gerade ist und woher sie kommt. Hat eine Liste eine eigene Ansicht, stellst du sie mit diesem Eintrag wieder zurück. Eine eigene Ansicht gilt für diese Liste in Bearbeiten **und** Player.

**Vererbung.** Eine Ansicht lässt sich auch einem Ordner zuweisen, oder den Einträgen TrackTab, Music und Rekordbox ganz oben im Baum (jeweils „…“ → „Spaltenansicht …“). Sie gilt dann für alles darunter, bis eine Liste oder ein Unterordner eine eigene Wahl hat. Ist nirgends etwas zugewiesen, gilt der Standard der Ansicht (Bearbeiten bzw. Player).

**Standards.** Oben auf der Seite *Einstellungen → Spaltenansichten* wählst du, welche Ansicht in Bearbeiten und im Player für Listen ohne eigene Wahl gilt, welche der Ordner Prüflisten weitergibt und welche die Einzelprüfung nutzt.

**In den Einstellungen bearbeiten.** Darunter, unter „Ansichten“, klappst du eine Ansicht mit dem Pfeil auf. Die sichtbaren Spalten stehen als Kärtchen: ziehen ändert die Reihenfolge, das × beim Überfahren blendet eine Spalte aus. Darunter stehen die ausgeblendeten, ein Klick blendet sie ein. Du kannst Kärtchen auch zwischen beiden Bereichen hin- und herziehen. In Ansichten, die in den Prüflisten gelten, trägt „Status“ ein Schloss: verschieben ja, ausblenden nein. Rechts steht, wie oft die Ansicht zugewiesen ist (beim Überfahren mit Namen). „Neue Ansicht“ legt eine an, sie startet mit den Spalten des Bearbeiten-Standards. Nach „Spaltenansichten speichern“ oder „Speichern“ unten im Dialog (beide nehmen auch die Standards mit) übernehmen alle Listen, die die Ansicht nutzen, die Änderung, auch die, die sie nur erben. Eigene Ansichten lassen sich dort auch umbenennen und löschen. Der Papierkorb löscht nach einer Rückfrage sofort, ohne dass du noch speichern musst. Eine gelöschte Ansicht ist endgültig weg. Alle Listen und Ordner, die sie verwendet haben, stehen danach auf „Keine“ und übernehmen wieder, was darüber gilt.

**Spalte „Titel – Interpret (Format, Bitrate, Pfad, Ordner)“.** Titel und Interpret in einer Zelle, darunter Format und Bitrate mit den Knöpfen „Pfad kopieren" und „Im Finder zeigen" — dieselbe Darstellung wie in der DJ-Ansicht. Sie ist in jeder Ansicht über das Spalten-Symbol wählbar; im Player ist sie die Vorgabe.

**Spaltenansicht der Einzelprüfung.** Unter „Standards“ wählst du, welche Ansicht die Einzelprüfung verwendet, vorgegeben ist die Ansicht „Einzelprüfung“. Es gelten deren Reihenfolge, Sichtbarkeit und Breiten. Änderungen im Spalten-Menü der Einzelprüfung ändern die gewählte Ansicht selbst, und damit auch jede Liste, die sie nutzt.

**Achtung:** Solange eine gespeicherte Ansicht geladen ist, ändert jedes Häkchen, jeder Zug an einer Spaltenbreite und jedes Verschieben einer Überschrift **diese Ansicht** — und damit jede andere Liste, die sie ebenfalls verwendet.

**Je Liste oder Ordner einstellen.** Jede Liste und jeder Ordner im Baum links hat im „…“-Menü (oder per Rechtsklick) den Eintrag „Spaltenansicht …“. Das gilt auch für die festen Listen, die Playlisten aus Music und Rekordbox und die drei Einträge ganz oben. Der Dialog hat genau dieses eine Feld. Für die gerade geöffnete Liste geht es auch über das Spalten-Symbol. Beide Wege ändern dieselbe Zuordnung.

## Die Buttonleiste

Jede Zeile trägt dieselben Symbole, in der Buttonleiste immer sichtbar:

| Icon | Aktion |
|---|---|
| ![Play](docs/icons/icon-play.png) | Abspielen (klappt zusätzlich die Wellenform auf, siehe unten) |
| ![Als nächstes](docs/icons/icon-next.png) | Als nächstes abspielen |
| ![Warteschlange](docs/icons/icon-queue.png) | Zur Warteschlange hinzufügen |
| ![Zur Playlist](docs/icons/icon-playlistadd.png) | Zu einer Playlist hinzufügen |
| ![Bearbeiten](docs/icons/icon-edit.png) | Metadaten bearbeiten |
| ![Weitere Optionen](docs/icons/icon-more.png) | „Weitere Optionen", nach Gruppen geordnet: **Playlisten** (aus der geöffneten eigenen, Rekordbox- oder Music-Playlist entfernen), **Rekordbox** (zu Rekordbox hinzufügen, Rekordbox laden, Rekordbox Update, Aus Rekordbox entfernen), **Analyse** (BPM & Tonart, Genre & Stimmung, Beatgrid, Phrasen, Beatgrid & Phrasen, Stems, Track neu analysieren), **Bearbeiten** (Format konvertieren, Bitrate korrigieren, Datei umbenennen, Tonart-Schreibweise angleichen), **Prüfung** (Korrigieren, Ausblenden), **Info** ([Historie](#dj-ansicht) des Tracks) und **Löschen** (Papierkorb) |



**Öffnen**

| Icon | Aktion |
|---|---|
| ![Finder](docs/icons/icon-finder.png) | Datei im Finder zeigen |
| ![Music.app](docs/icons/icon-music.png) | In Music.app öffnen (nur sichtbar, wenn die Music App in den Einstellungen ausgewählt ist) |
| ![Audio-Editor](docs/icons/icon-editor.png) | Im externen Audio-Editor öffnen (z. B. iZotope RX, zum Gegenprüfen im Spektrogramm) Wird nur angezeigt wenn in den Einstellungen ein Editor ausgewählt ist. Das jeweilige Icon des Editors wird angezeigt. |
| ![DAW](docs/icons/icon-daw.png) | In der eingestellten DAW öffnen (nur sichtbar, wenn eine hinterlegt ist). |
| ![Mixed In Key](docs/icons/icon-mik.png) | In Mixed In Key öffnen (nur sichtbar, wenn eine hinterlegt ist). |

**Suche** (ein Icon je in den Einstellungen aktivierter Plattform)

| Icon | Aktion |
|---|---|
| ![Beatport](docs/icons/icon-shop-beatport.png) | Bei Beatport suchen |
| ![SoundCloud](docs/icons/icon-shop-soundcloud.png) | Bei SoundCloud suchen |
| ![Weitere Plattform](docs/icons/icon-shop-generic.png) | Weitere Plattformen (z. B. YouTube, DJ City, Zip DJ, selbst konfigurierte) — als Icon dient das Favicon der Seite; lässt es sich nicht laden, der Anfangsbuchstabe in der gewählten Farbe |

**Merken**

| Icon | Aktion |
|---|---|
| ![Merkliste](docs/icons/icon-favorite.png) | Zu einer Merkliste hinzufügen/entfernen (Icon+Farbe je als Merkliste markierter Playlist) |

Alle Aktionen lassen sich auch auf eine Mehrfachauswahl anwenden (Checkboxen links in jeder Zeile) — die Sammelleiste zeigt dieselben Symbole für die ganze Auswahl auf einmal. Sie sind in beschriftete Gruppen geordnet: Warteschlange, Playlisten, Merken, Rekordbox, Analyse, Bearbeiten, Prüfung, Öffnen, Export und Löschen. Fährst du mit der Maus über ein Symbol, nennt ein Hinweis die Aktion, bei manchen mit einer kurzen Erklärung darunter. Rekordbox laden und Rekordbox Update gibt es hier genauso wie in der DJ-Ansicht, Beatgrid, Phrasen und beides zusammen als drei eigene Symbole. Im Player hat die Leiste nur Warteschlange, Playlisten und Merken, in der DJ-Ansicht alles außer der Warteschlange (dafür mit Auto Cue), in den Einzelprüfungen nur Analyse, Bearbeiten, Öffnen und Entfernen. Die Auswahl bleibt beim Wechsel der Ansicht bestehen.

![Sammelleiste bei Mehrfachauswahl](docs/004-mehrfach-bearbeiten.png)

*Sammelleiste bei Mehrfachauswahl.*

Ein eigenes Symbol in der Sammelleiste (Datei mit Pfeil nach unten) exportiert die Auswahl als ZIP-Archiv. Dasselbe steht als „ZIP-Export“ im Menü **Export** der Kopfzeile: ohne Auswahl nimmt es wie CSV und Playlist alle Tracks der aktuell gefilterten Ansicht (der Dialog nennt Anzahl und Gesamtgröße). Der Download startet sofort; ein Hinweis unten zeigt, wie viele Dateien schon gepackt sind, und meldet, wenn der Export fertig ist. Ein Dialog fragt dabei, ob die Dateien innerhalb des Archivs nach dem Namensmuster aus den Einstellungen umbenannt werden sollen (Vorschlag vorausgefüllt, frei editierbar) — betrifft nur die Namen im ZIP, die Originaldateien in deiner Bibliothek bleiben unverändert.

## Anhören mit Wellenform

![Aufgeklappte Zeile mit Wellenform](docs/005-waveform.png)

*Ausgeklappter Track mit Wellenform.*

Ein Klick auf eine Zeile in der Bearbeiten-Ansicht klappt sie auf und zeigt die Wellenform des Tracks über die ganze Breite — noch ohne zu spielen. Erst ein Klick auf den Abspielen-Button links neben der Wellenform, unter dem Auswahlkästchen, (oder auf ▶ in der Öffnen-Spalte) startet die Wiedergabe über den Mediaplayer; die Wellenform zeigt danach live dessen Fortschritt (als farbige Linie), synchron zur Anzeige am unteren Bildschirmrand. Oben rechts in der Wellenform steht die Dauer des Tracks, während der Wiedergabe zusätzlich die aktuelle Position.

Unter der Wellenform stehen die Messwerte des Tracks mit einer kurzen Einordnung: **Cutoff**, **Lautheit**, **True Peak** und **Dynamik** (Lautheitsumfang, LRA). Daneben stehen **Format** mit Bitrate, **Samplerate** und **Dateigröße**; der Encoder erscheint, sofern bekannt, beim Überfahren von **Format**. Farbig wird nur, was auffällt; bei verdächtigen Tracks folgt darunter die Begründung. Die Einordnung der Lautheit ist ein Hinweis, kein Urteil (siehe [Lautheit der Tracks](#lautheit-der-tracks)).

Die Leertaste pausiert/startet die Wiedergabe, die Pfeiltasten ←/→ wechseln zum vorherigen/nächsten Track in der Warteschlange. In dieser aufgeklappten Ansicht steht außerdem ein Kopie-Symbol neben dem vollständigen Dateipfad, um ihn in die Zwischenablage zu kopieren.

Ist der Track bereits in Rekordbox analysiert, werden dessen Hot Cues und Memory Cues zusätzlich über der Wellenform eingeblendet; ein Klick auf einen Hot-Cue-Marker springt im Mediaplayer direkt dorthin, die Zifferntasten 1–8 tun bei aufgeklappter Wellenform dasselbe.

Die Wellenform erzeugt TrackTab hier immer selbst, auch für Tracks in Rekordbox. Unter ⚙ Einstellungen → Darstellung und Suche → „Waveform-Farbe in Bearbeiten und Player“ wählst du **Standard** (grau), **RGB** oder **3-Band**. Die Form bleibt dabei dieselbe wie bei Standard. Beim ersten Öffnen eines Tracks steht kurz die graue Wellenform da, bis die Farbe berechnet ist, dann wird sie weich eingeblendet.

Die Pfeiltasten ↑/↓ bewegen unabhängig davon eine Markierung zeilenweise durch die Tabelle — praktisch zum Durchblättern per Tastatur, ohne deine Checkbox-Auswahl für Sammelaktionen zu verändern. Läuft gerade ein Track, startet die Markierung bei dessen Zeile. Die Eingabetaste startet die Wiedergabe der markierten Zeile. Ausgewählte und zuletzt angeklickte Tracks tragen einen Rahmen in der Designfarbe (⚙ Einstellungen → Darstellung und Suche), aufgeklappt um die ganze Karte; den gerade laufenden Track erkennst du am Wiedergabe-Symbol.

Welche Formate sich dabei tatsächlich hörbar abspielen lassen, hängt vom verwendeten Browser ab (AIFF und ALAC z. B. nur in Safari) — die vollständige Tabelle steht in der [Unterstützte Dateiformate](#unterstützte-dateiformate). Analyse, Tags und Umbenennen sind davon nicht betroffen.

## Tonart

Die Spalte **Tonart** zeigt jede Tonart als farbige Bubble. Die Farben folgen dem Camelot-Rad von Mixed In Key: gleiche Tonart, gleiche Farbe — außen (Dur, kräftig) und innen (Moll, heller) je zwölf Töne. Passende Tonarten stehen auf dem Rad nebeneinander und haben damit auch ähnliche Farben.

- **Woher sie kommt:** TrackTab liest die Tonart beim Scannen aus dem Datei-Tag „Initial Key“. Angezeigt wird ausschließlich, was in der Datei steht — Rekordbox spielt dafür keine Rolle, auch nicht als Ersatz.
- **Schreibweise:** Unter ⚙ Einstellungen → BPM, Tonart und Genre → Tonart wählst du Camelot (`8A`), Open Key (`1m`) oder Notennamen (`Am`). Das gilt für die Tabelle, den Tags-Dialog, neu analysierte Tonarten, den in die Datei geschriebenen Wert und den Übertrag nach Rekordbox. Gelesen werden immer alle drei Schreibweisen; ein Wechsel der Einstellung ändert nur die Anzeige, die Dateien selbst bleiben zunächst unverändert (siehe „Tonart-Schreibweise angleichen“).
- **Gestrichelter Rahmen:** Unterscheidet sich der Wert in der Datei von der Darstellung in TrackTab (z. B. steht in der Datei `8A`, eingestellt ist Open Key), wird die Bubble mit einem gestrichelten Rahmen angezeigt. Der Hinweistext darüber nennt den Wert aus der Datei („In der Datei: 8A“). Speicherst du die Tonart im Tags-Dialog neu, wird sie in der gewählten Schreibweise geschrieben und der Rahmen verschwindet.
- **Tonart-Schreibweise angleichen:** Nach einem Wechsel der Schreibweise tragen die Dateien die Tonart noch in der alten; die Tonart-Bubble bekommt dann einen gestrichelten Rahmen. Markiere die betroffenen Tracks und klicke in der Sammelleiste auf das Notenschlüssel-Symbol „Tonart-Schreibweise angleichen“ (bzw. wähle den Eintrag im Menü ⋮ einer Zeile): Die vorhandene Tonart wird in der gewählten Schreibweise in den Datei-Tag geschrieben, der Wert selbst bleibt. Das Symbol erscheint nur, wenn mindestens ein markierter Track abweicht, und gilt auch in den Einzelprüfungen. Unter ⚙ Einstellungen → BPM, Tonart und Genre → Tonart steht, wie viele Dateien der Bibliothek abweichen; **Anzeigen** öffnet sie in der Liste [Auffälligkeiten](#auffälligkeiten-metadaten-probleme), wo du sie per Quick Fix alle auf einmal angleichen kannst. Ein Knopf für die ganze Bibliothek ist bewusst nicht vorgesehen (bei vielen tausend Dateien dauert das sehr lange und wird selten gebraucht).
- **Ändern:** im Tags-Dialog (Stift-Symbol), einzeln oder für mehrere Tracks zugleich. Tippen kannst du in jeder Schreibweise. Die Änderung steht danach in der Datei und in TrackTab.
- **Sortieren und Suchen:** Die Spalte sortiert nach der Position auf dem Rad (1A, 1B, 2A …), Tracks ohne Tonart stehen immer am Ende. Suche: `/Key 8A`, `/Key Am` oder `/Key 8`.
- **BPM und Tonart analysieren:** TrackTab kann Tempo und Tonart selbst aus dem Audio messen — ohne Mixed In Key und ohne Internet. Über das Menü ⋮ einer Zeile oder in der Sammelleiste über das Wellenform-Symbol „BPM/Tonart analysieren“ (immer sichtbar, sobald die Analyse verfügbar ist) wird die Analyse für die gewählten Tracks gestartet, in den Einzelprüfungen genauso; je Track dauert sie etwa 2–4 Sekunden. Neu hinzugefügte Dateien der Einzelprüfungen werden auf Wunsch automatisch analysiert (⚙ Einstellungen → BPM, Tonart und Genre → „Tonart automatisch messen“ und „BPM automatisch messen“, einzeln schaltbar). Dateien, die länger als die eingestellte Grenze sind (Standard 10 Minuten, z. B. DJ-Mixe), werden übersprungen. Welche Felder beschrieben werden, legst du auf derselben Seite fest:
  - **Tonart-Feld** und **BPM-Feld:** „In … schreiben“ mit **Ja** (überschreibt einen vorhandenen Wert), **Ja, nur wenn leer** (Vorgabe, ein vorhandener Wert bleibt stehen) oder **Nein**. Die BPM werden als ganze Zahl gespeichert.
  - **Kommentar-Feld:** Was in den Kommentar kommt, legst du an einer Stelle für alle Analysen fest, siehe [Kommentar-Feld](#kommentar-feld).
  - Die Tonart steht überall in der Schreibweise, die du im Abschnitt Tonart gewählt hast (Camelot, Open Key oder Notennamen).
  - Die Messung ist eine Einschätzung, kein Urteil: Beim Tempo kommt gelegentlich die halbe oder doppelte BPM heraus, bei der Tonart manchmal die parallele Dur-/Moll-Tonart. Die Funktion ist nur auf Macs mit Apple Silicon verfügbar; auf anderen Macs erscheinen die Knöpfe nicht, und die zugehörigen Einstellungen sind ausgegraut (mit Hinweis auf den Grund).
- **Rekordbox:** Beim Übertragen **neuer** Tracks nach Rekordbox wird die Tonart mit gesetzt. Tracks, die schon in Rekordbox stehen, bleiben unberührt — Rekordbox kann ihre Daten über „Track-ID abrufen“ jederzeit selbst aus der Datei neu einlesen.

![Einstellungen → BPM, Tonart und Genre](docs/041-genre-tonart-bpm-settings.png)

*Einstellungen → BPM, Tonart und Genre: Was gemessen wird und wohin es geschrieben wird.*

## Beatgrid und Phrasen

TrackTab kann das Tempo, den Takt und die Abschnitte eines Tracks (Intro, Up oder Verse, Down oder Bridge, Chorus, Outro) selbst erkennen, auch ohne Rekordbox. In die Datei und nach Rekordbox wird dabei nichts geschrieben.

- **Starten:** In der [DJ-Ansicht](#dj-ansicht) im Zeilenmenü **Beatgrid & Phrasen analysieren** wählen oder mehrere Tracks markieren und das Symbol in der Sammelleiste nutzen. In Bearbeiten und Player gibt es diese Einträge nicht. Je Track dauert das rund 2 bis 3 Sekunden.
- **Ansehen:** Beatgrid und Abschnitte bearbeitest du in der [DJ-Ansicht](#dj-ansicht). In Bearbeiten zeigt die Wellenform eines aufgeklappten Tracks darunter eine schmale Leiste mit TrackTabs Phrasen in ihren festen Farben, sofern es welche gibt (eigene Analyse, Bearbeitung oder aus Rekordbox übernommen). Im Player gibt es diese Leiste nicht, das Beatgrid zeigt nur die DJ-Ansicht.
- **Quelle:** Unter **Einstellungen → DJ-Ansicht → Beatgrid & Phrasen** wählst du, ob die Anzeige **Rekordbox, sonst TrackTab** (Vorgabe), **nur Rekordbox** oder **nur TrackTab** nutzt. Bei der Vorgabe springt die eigene Analyse ein, solange Rekordbox noch nichts hat, etwa bei einem dort gerade hinzugefügten Track. TrackTab-Werte gibt es erst nach einer Analyse.
- **Phrasen aus Rekordbox nach einer Grid-Änderung:** Rekordbox merkt sich Phrasen als Schlagnummern. Wurde das Beatgrid dort nach der Phrasenanalyse geändert, etwa bei „100 → 128 BPM“, enden sie sonst zu früh oder laufen über den Track hinaus. TrackTab erkennt das meist und rechnet die Phrasen um. Nach dem Update einmal **Mit Rekordbox abgleichen** starten; einzelne Tracks korrigieren sich auch beim Öffnen in der DJ-Ansicht. Von Hand verschobene Phrasen bleiben unverändert.
- **Modus:** In denselben Einstellungen wählst du den Beatgrid-Modus. **Auto** ist die Vorgabe und nutzt Flex nur, wenn ein Tempowechsel gefunden wird. **Normal** nimmt ein festes Tempo, **Flex** folgt Tempowechseln und ist für DJ-Edits gedacht. Ein neuer Modus gilt erst, wenn du den Track neu analysierst.
- **Tempowechsel und Rampen:** In Flex und Auto sucht TrackTab auch ohne Tempoangabe im Namen nach mehreren Tempi, setzt dazwischen eine Rampe oder einen harten Wechsel und erkennt auch kleine Wechsel wie 128 auf 126 BPM. Bei Trap-Übergängen wie 70 → 128 zählt die Rampe im doppelten Tempo (140 → 128), wenn die Anschläge das hergeben. Bei Tracks mit festem Tempo ändert sich nichts.
- **Transition-Tracks:** Stehen im Dateinamen zwei Tempi, etwa „Tall Boys 100-128 Transition“ oder „(126 To 70 BPM)“ (mit „Transition“ oder „BPM“ im Namen), misst TrackTab in Flex und Auto das Anfangs- und das Endtempo getrennt und dazwischen eine Rampe oder einen harten Wechsel. Im DJ-Editor erscheint der Übergang als Rampe, jeder Schlag angeheftet; du bearbeitest sie wie eine selbst gesetzte. Trifft die normale Flex-Messung klar besser, bleibt es bei ihr. Namen mit drei Tempi („150-170-150 BPM“) misst TrackTab wie bisher. Schon gemessene Tracks ändern sich erst, wenn du sie neu analysierst. Wo Takt 1 liegt, schätzt die Analyse auch hier nur; liegt die 1 nach dem Übergang daneben, setzt du sie mit 1.1.

Die Erkennung ist eine Einschätzung. Bei Clubmusik mit festem Tempo trifft sie die meisten Phrasengrenzen von Rekordbox. Bei Tracks mit Tempowechseln, bei Acapellas und vermutlich auch bei Pop oder Bandmusik ist sie deutlich schwächer und übersieht auch Tempowechsel. Ein blasses Band im DJ-Editor kennzeichnet solche Ergebnisse.

## DJ-Ansicht

Oben rechts auf **DJ** wechseln und einen Track aufklappen. Die Liste ist fest: in einer eigenen Playlist und in Listen aus Music.app oder Rekordbox „#“ (Reihenfolge der Playlist), Cover, Track und Interpret, Dauer, Tonart, BPM, Energie, Tags, Hinzugefügt und, wenn Rekordbox in den Einstellungen ausgewählt ist, Rekordbox. Unter Titel und Interpret steht klein das Dateiformat mit der Bitrate, die in der Datei angegeben ist (etwa „MP3 · 320 kbps“, bei AIFF/WAV/FLAC „verlustfrei“). Daneben kopiert das Kopier-Symbol den Pfad der Datei, das Ordner-Symbol zeigt sie im Finder. 

Das Logo in der Spalte Rekordbox ist farbig, wenn der Track in der Rekordbox-Sammlung liegt, sonst grau. 

Eine grüne Umrandung heißt: Metadaten, Beatgrid, Phrasen und Cues stimmen mit TrackTab überein. Ein Klick auf den Spaltenkopf sortiert in Stufen: in Rekordbox zuerst, grün zuerst, rot zuerst, dann je Art der Abweichung eine eigene Stufe (etwa „rot bei Metadaten“, „rot bei Cues“, „rot bei Phrasen, Cues“ – nur die Arten, die in deiner Bibliothek vorkommen), zuletzt nicht in Rekordbox zuerst; der Klick danach hebt die Sortierung auf. In jeder Stufe stehen gleiche Abweichungen zusammen. 

Rot heißt: TrackTab weicht ab, darunter steht worin (Metadaten, Beatgrid, Phrasen, Cues), zum Beispiel weil eine Bearbeitung noch nicht per **Rekordbox Update** geschrieben ist oder sich der Track in Rekordbox geändert hat. Beim Überfahren nennt der Hinweis bei Metadaten die Felder einzeln, etwa „Metadaten (Kommentar, BPM)“. 

**Rekordbox Update** schreibt alle diese Felder, auch BPM und Tonart aus der Datei. Zeigt TrackTab unter „Beatgrid & Phrasen anzeigen aus“ nur die eigene Analyse, entfällt die Umrandung bei unbearbeiteten Tracks. Hat der offene Track begonnen, zeigt die Dauer die gespielte Zeit und daneben die Restzeit, die herunterzählt.

Die Spalte BPM ändert sich nur, wenn du das Tempo im Beatgrid bearbeitet hast und es vom Tag der Datei abweicht, etwa 125,50 statt 125. Der Wert bleibt in der Liste stehen, die Datei ändert sich nicht. Rot wird die Zahl, wenn das Tempo in der Datei nicht zum Beatgrid passt, etwa nach einer Bearbeitung; beim Überfahren stehen beide Werte da. Bei Tracks mit Tempowechsel oder Beat-Rampe gehört das Tempo in die Datei, das am längsten im Track vorkommt – rot ist die Zahl dann nur, wenn die Datei davon abweicht. Die BPM-/Tonart-Analyse schreibt bei solchen Tracks genau diesen Wert, auch bei gesperrtem Beatgrid. Ein Klick auf den Kopf der Spalte BPM sortiert in der DJ-Ansicht aufsteigend, dann absteigend, dann holt er nacheinander nach vorn: BPM weicht von Rekordbox ab, BPM halb/doppelt zu Rekordbox, BPM passt nicht zum Beatgrid (rote Zahl); der Klick danach hebt die Sortierung auf. In Bearbeiten und Player sortiert die Spalte nur auf- und absteigend. 

Geprüft wird ein Track, sobald du ihn einmal im DJ-Editor geöffnet hast, das Ergebnis bleibt danach in der Liste. Play und Cue liegen links neben den Wellenformen, der Play-Knopf schaltet zwischen Abspielen und Anhalten um. Es ist immer nur ein Track offen, der Editor hat seine eigene Wiedergabe unabhängig vom Player-Balken. Läuft gerade ein Track im Player-Balken, klappt der Wechsel zu DJ ihn automatisch auf (sofern er in der Liste steht). Die Wiedergabe hält dabei an, und der Editor steht an genau dieser Stelle bereit – weiter mit Play oder der Leertaste. Dasselbe passiert, wenn du ihn in DJ selbst aufklappst. Wechselst du zurück zu Bearbeiten oder Player, steht der Player-Balken an der Stelle, an der der Editor war, ebenfalls angehalten.

![DJ-Ansicht mit Phrasen-Editor](docs/031-dj-ansicht.png)

*DJ-Ansicht: Wellenformen, Hot Cues A–H, Phrasen-Liste rechts und Werkzeuge für Beatgrid, Phrasen und Beatjump/Loop.*

Am Ende jeder Zeile öffnet **⋮** dieselben Befehle wie in Bearbeiten, dazu „Zur Playlist hinzufügen …“ und „Tags bearbeiten“. Die Sammelleiste hat dieselben Gruppen und Aktionen wie in Bearbeiten, ohne Warteschlange und zusätzlich mit Auto Cue. Markierte Tracks bleiben beim Wechsel zwischen Bearbeiten, Player und DJ markiert.

Tracks aus einer Playlist entfernen: in einer eigenen, einer Rekordbox- oder einer Music-Playlist einen Track über **⋮** oder mehrere über die Checkbox und die Sammelleiste entfernen (**Aus „…“ entfernen**). Nur der Eintrag in der Playlist verschwindet, die Datei bleibt; in eigenen Playlisten lässt es sich mit ↩ im Kopf der Playlist oder Cmd+Z zurücknehmen. Im Player gibt es dafür ebenfalls **⋮**, solange eine Playlist offen ist.

Beide Wellenformen reichen einen Takt über Anfang und Ende hinaus. Das Beatgrid endet mit dem Track. Liegt der erste Schlag knapp vor dem Ton, steht er am Trackanfang, ein Hot Cue oder Memory Cue lässt sich also auch dorthin setzen. In Rekordbox landet ein Cue vor dem Ton am Audiobeginn, weil es dort nichts davor gibt. Play startet aus diesem Bereich am Trackanfang. Die Phrasenfarben sind fest vorgegeben, je Art und Nummer eine eigene. Sie gelten nur in TrackTab, Rekordbox zeigt seine eigenen. Hinter dem Namen steht die Länge der Phrase in Schlägen, etwa „INTRO [32]“, sofern die Phrase breit genug dafür ist. Auch das gibt es nur in TrackTab, Rekordbox kennt für Phrasen keine eigenen Texte.

Hat der Track schon Daten aus Rekordbox oder der eigenen Analyse, startest du damit, auch mit Rekordbox' Hot Cues, Memory Cues, Loops und Phrasen. Deine Änderungen speichert TrackTab sofort in der eigenen Datenbank, die Datei bleibt immer unberührt. Bearbeitete Cues erscheinen auch in den Wellenformen von Bearbeiten und Player.

**Info:** Der erste Reiter rechts zeigt oben das Tempo des Tracks, bei Tempowechseln als Folge (103 → 128), und warnt, wenn der BPM-Tag der Datei nicht dazu passt. Darunter steht je eine Zeile für Beatgrid, Phrasen, Vocals und Cues: woher die Daten kommen (**Eigene Analyse**, **Aus Rekordbox**, **Bearbeitet**) und wie viele es sind. Die Symbole rechts daneben analysieren den Bereich neu (Kreis aus Pfeilen) oder sperren ihn für die Analyse (Schloss), bei den Cues startet das Symbol mit den Funken **Auto Cue**. Hast du einen Bereich bearbeitet, verwirft der gebogene Pfeil deine Bearbeitung, danach gilt wieder der Stand aus Rekordbox oder der eigenen Analyse. Gibt es keinen solchen Stand, steht dort ein Papierkorb: Er löscht den Bereich. Beides fragt vorher nach. Blass heißt: Es gibt gerade nichts zu verwerfen oder zu löschen, der Tooltip nennt den Grund. Der Papierkorb bei den Vocals löscht deine eigene Vocal-Analyse ohne Rückfrage, danach gelten die Daten aus Rekordbox, falls vorhanden. Der Reiter **Beatgrid** über den Werkzeugen öffnet Info, **Phrasen** die Phrasen, **Beatjump/Loop** lässt die Seitenleiste, wie sie ist. Ein Warndreieck bei den Phrasen heißt, dass die Messung unsicher ist. **Analysieren** erledigt alles nacheinander: Beatgrid, Phrasen, Vocals und Auto Cue. Die Symbole auf dem Knopf zeigen, welche Schritte dabei sind: Vocals nur mit geladenem Stem-Modell, Auto Cue nur mit einem Modell. Gesperrtes lässt TrackTab aus, Vocals auch, wenn deine Analyse noch aktuell ist. Hat der Track schon Cues, zeigt Auto Cue zuerst eine Vorschau.

**Wellenformen:** Oben der ganze Track als halbe Wellenform, darunter der Zoom mit der Abspielposition in der Mitte. Die Farbe zeigt die Frequenzen: bei RGB wie in Rekordbox Rot für Bass und Blau für Höhen, bei 3-Band Blau für Tiefen, Orange für Mitten und Weiß für Höhen (auf heller Fläche dunkel).

- Klicken springt an die Stelle, Ziehen im Zoom spult.
- Zoomen geht mit den Lupen, per Pinch oder mit den Tasten **+** und **−**, bis eine halbe Sekunde das ganze Fenster füllt.
- Neben der Abspielposition steht, wie viele Takte es noch bis zum nächsten Cue sind.
- Ein Tempowechsel im Track ist in beiden Wellenformen mit einer Linie und einer kleinen Marke mit dem neuen Tempo gekennzeichnet.

**Cue-Knopf (Taste C):** Wie am Player. Steht der Track, wird die Stelle zum Cue-Punkt, und er spielt, solange du gedrückt hältst. Beim Loslassen geht er zurück. Drückst du währenddessen die Leertaste, läuft er weiter. Spielt der Track, springt C zurück zum Cue-Punkt und hält an.

**Pegel- und Lautheits-Meter:** Unter Play und Cue zeigen zwei Leisten übereinander, wie der Track gerade spielt – unabhängig vom Lautstärkeregler. **Oben** steht der klassische Pegel (Peak) je Kanal in dBFS: **0** ganz oben ist die Vollaussteuerung, darüber geht nichts. Grün bis −6 dB, gelb bis −1 dB, rot darüber; ein Strich hält wie in Logic zwei Sekunden lang den höchsten Wert fest. Die Lampen ganz oben leuchten rot, wenn der Track in den letzten 1,5 Sekunden 0 dBFS erreicht hat – das ist Übersteuerung. **Unten** steht die Lautheit in LUFS, also wie laut der Track wirkt (EBU R128, Mittel der letzten 400 ms). Der grüne Streifen am Rand markiert deinen Club-Bereich (⚙ Einstellungen → Qualitätsprüfung → Lautheit, Vorgabe −9 bis −6 LUFS), die helle Linie die Gesamtlautheit des ganzen Tracks. Beide Leisten haben denselben Maßstab in dB: Je kleiner der Abstand zwischen Pegel oben und Lautheit unten, desto stärker ist der Track komprimiert. Unter jeder Leiste steht ihre Kennzahl: unter dem Pegel der höchste Peak des Tracks (dB), unter der Lautheit seine Gesamtlautheit (LUFS). Nach dem Anhalten fallen die Balken langsam ab. Die Messung beginnt, sobald der Track geladen ist, und dauert nur einen Moment. Bei sehr langen Dateien (über 30 Minuten) fehlt der Meter.

**Waveform:** Unter ⚙ Einstellungen → DJ-Ansicht wählst du die Quelle (**Rekordbox, sonst TrackTab** oder **Nur TrackTab**) und die Farbe (**Standard**, **RGB** oder **3-Band**). Die Farbe gilt nur hier, für Bearbeiten und Player gibt es eine eigene Einstellung unter „Darstellung und Suche“. Das App-Symbol oben rechts im Zoom zeigt, woher die Waveform gerade stammt: Rekordbox oder TrackTab. Beim Überfahren steht es als Text da, dazu, wo TrackTab deine Änderungen speichert. Zoomst du tief hinein, siehst du die einzelnen Schwingungen des Tons. Die **Waveform-Fläche** stellst du dort ebenfalls ein: **Dunkel** (Vorgabe), **Hell** oder **UI-Farbe**, die dem hellen oder dunklen Design folgt. Auf heller Fläche nimmt die Waveform dunklere Farben, bei 3-Band werden die Höhen dunkel statt weiß.

**Vocal-Leiste:** Über beiden Wellenformen zeigt eine schmale blaue Leiste, wo im Track gesungen wird, wie in Rekordbox. Je kräftiger das Blau, desto deutlicher die Stimme. Unter ⚙ Einstellungen → DJ-Ansicht → **Vocals anzeigen** wählst du die Quelle:

- **Rekordbox (eigene Analyse hat Vorrang)**: Rekordbox' eigene Vocal-Erkennung. Nur wählbar, wenn Rekordbox unter Programme hinterlegt ist. TrackTab übernimmt die Daten bei **Mit Rekordbox abgleichen** (beim ersten Mal alle Tracks in wenigen Sekunden, danach nur neue und in Rekordbox neu analysierte) und beim Öffnen eines Tracks, falls sie noch fehlen. Hast du einen Track selbst analysiert, gilt diese Analyse.
- **Nur TrackTab-Acapella-Analyse**: nur die eigene Analyse. Nur wählbar, wenn das Stem-Modell geladen ist (Einstellungen → Stems), funktioniert auch ohne Rekordbox.
- **Aus**: keine Leiste.

Die eigene Analyse trennt die Gesangsspur wie die Stem-Trennung ab und misst ihren Pegel, rund 10–25 Sekunden je Track. Starten kannst du sie einzeln unter **Info** im DJ-Editor (Kreis aus Pfeilen in der Zeile **Vocals**) oder im Zeilenmenü **⋮**, für mehrere Tracks über die Sammelleiste der DJ-Ansicht (Gruppe Analyse). Vorher nennt ein Dialog Anzahl und geschätzte Dauer; schon analysierte Tracks werden übersprungen, außer du setzt das Häkchen **Bereits analysierte neu messen**. Der Lauf geht auch nach einem Neuladen der Seite weiter. Lässt du die Stem-Vorschau eines Tracks erstellen, misst TrackTab die Vocals dabei gleich mit. Der Papierkorb in derselben Zeile löscht die eigene Analyse, danach gelten wieder Rekordbox' Daten. **Rekordbox laden** lässt die eigene Analyse stehen.

Eine eigene Analyse, die Rekordbox noch nicht hat, zählt als Abweichung („Vocals“ in der Spalte Rekordbox). **Rekordbox Update** schreibt sie in Rekordbox' Analysedateien, beim **Zu Rekordbox hinzufügen** geht sie gleich mit. Bei Stems in Rekordbox bekommt das Acapella die Vocals des Haupttracks, das Instrumental eine leere Leiste. Wird später ein anderes Trennmodell eingerichtet, nutzt die Analyse automatisch dieses; ältere Analysen bleiben sichtbar (Hinweis „mit älterem Modell oder älterer Regel gemessen“) und werden bei der nächsten Sammelanalyse neu gemessen.

![Einstellungen → DJ-Ansicht](docs/040-dj-ansicht-settings.png)

*Einstellungen → DJ-Ansicht: Waveform-Quelle, -Farbe und -Fläche, Metronom-Klang, Beatgrid-Modus und Quelle der Anzeige.*

**Beatjumps:** In der ersten Zeile des Reiters Beatjump/Loop stehen Sprünge um 64, 32, 16, 8 und 4 Schläge in beide Richtungen sowie den Sprung zum vorigen und nächsten Cue. Per Tastatur hältst du einen Buchstaben und drückst ← oder →: **A** 64, **S** 32, **D** 16, **F** 8, **G** 4 und **H** 2 Schläge. Die Pfeiltasten allein springen 1 Schlag, mit Shift einen Takt. Hältst du den Buchstaben einen Moment, erscheint links über den Listen eine Anzeige mit der Sprungweite und allen Tasten.

**Cues und Loops**

Memory Cue setzen (mit den Pfeilen zum vorigen und nächsten Memory Cue) und Auto Cue stehen in der Zeile der Reiter und sind in jedem Reiter erreichbar. Die Loops stehen im Reiter **Beatjump/Loop** unter den Beatjumps.

- **Hot Cues A bis H:** Klick auf ein freies Feld oder Taste **1** bis **8** setzt den Cue. Ein belegtes Feld arbeitet wie der Cue-Knopf: Steht der Track, spielt er ab dem Hot Cue, solange du gedrückt hältst, und geht beim Loslassen dorthin zurück. Drückst du währenddessen die Leertaste, läuft er weiter. Spielt der Track schon, springt er hin und spielt weiter. **Shift** und die Zahl (oder Shift-Klick aufs Feld) löscht den Hot Cue. Zum Neusetzen löschst du ihn und setzt ihn wieder, oder du verschiebst ihn im Zoom an der Fahne.
- **Memory Cues:** Knopf oder Taste **M**, höchstens 10 je Track. Die Pfeile links und rechts vom Knopf springen zum vorigen bzw. nächsten Memory Cue. Aus Rekordbox Geladenes bleibt auch darüber sichtbar, nur neue kommen dann nicht dazu.
- **Loops:** **In** und **Out** von Hand oder fertige Längen von 1/8 bis 64 Schlägen. Die Tastenreihe **Q W E R T Z U** startet 64, 32, 16, 8, 4, 2 und 1 Schläge, **I O P** dazu 1/2, 1/4 und 1/8 Schlag. Dieselbe Taste noch einmal beendet die Schleife. Die Schleife läuft ohne Sprung und ohne Lücke. Setzt du bei laufender Schleife einen Cue, wird daraus ein Loop-Cue.
- **Farbe:** Klick auf den Farbpunkt in der Liste rechts oder Rechtsklick auf ein belegtes Feld. Neue Hot Cues sind grün, neue Memory Cues rot, wie in Rekordbox ohne eigene Farbe. Zur Wahl stehen die Farben von Rekordbox: für Hot Cues alle 62 Farben, die ein CDJ anbietet (Rekordbox zeigt sie ebenfalls an, in seiner eigenen Auswahl stehen 16 davon); für Memory Cues acht und „keine Farbe“: Pink, Rot, Orange, Gelb, Grün, Aqua, Blau und Lila. Die Farben auf dem Bildschirm können von denen in Rekordbox leicht abweichen.
- In der Liste gibst du Cues außerdem einen Namen oder löschst sie. Im Zoom lassen sich Cues an ihrer Fahne verschieben.

**Beatgrid**

Die Knöpfe sind aufgebaut wie das GRID-Feld in Rekordbox: Du justierst das Raster nach, das Tempo folgt daraus. Sie stehen in Gruppen nebeneinander: Tempo mit TAP, ×½, ×2 und Metronom, Ganzes Grid / ab hier, 1.1 und Fadenkreuz, Verschieben, Beat-Intervalle und zuletzt die Tempowechsel mit der Abschnittsanzeige. Darunter liegt ein eigener Kasten für die Rampen.

- Tempo eintippen, per **TAP** (Taste **B**, nur solange der Track läuft) klopfen, halbieren oder verdoppeln.
- **Ganzes Grid** oder **ab hier:** bestimmt, wofür die Knöpfe gelten. „Ab hier“ beginnt am nächsten Schlag einen eigenen Abschnitt, davor bleibt alles stehen.
- **Verschieben:** einfache Pfeile um 1 ms, doppelte um 10 ms. Du kannst auch eine Beat-Linie im Zoom direkt ziehen.
- **Beat-Intervalle** verengen oder erweitern: fein um 0,01 BPM, grob um 0,1 BPM, der erste Schlag bleibt stehen. Mit gedrückter **Shift**-Taste dehnt auch das Ziehen einer Beat-Linie das Grid.
- **Fadenkreuz** legt den nächsten Schlag auf die Abspielposition. **1.1** tut dasselbe und macht den Schlag dort zusätzlich zum Taktanfang, das Beatgrid beginnt also genau an der Abspielposition.
- **Tempowechsel** beginnt ab diesem Schlag einen eigenen Abschnitt mit eigenem Tempo. Die Taktzählung läuft dabei durch, wie in Rekordbox' eigenen Grids: Ein Taktsprung (eine neue 1 mitten im Takt) könnte beim Sync, der auch die Stelle im Takt angleicht, das andere Deck springen lassen, und Auto Cue lehnt solche Grids ab. Liegt die 1 nach dem Wechsel daneben, stimmt meist schon die 1 davor nicht – **1.1** auf einer richtigen 1 zählt das ganze Grid in beide Richtungen neu, auch über Tempowechsel hinweg. Steht die Abspielposition schon auf einer Tempowechsel-Marke (der Knopf ist dann hervorgehoben), entfernt ein Klick sie wieder. Die Pfeile links und rechts daneben (oder **⌥←** / **⌥→**) springen zur vorigen bzw. nächsten Tempowechsel-Marke, harte Wechsel ebenso wie Rampenbeginn und -ende; gibt es in eine Richtung keine Marke mehr, ist der Pfeil gesperrt.
- Hat ein Track einen Tempowechsel, steht in beiden Wellenformen am ersten Schlag das Anfangstempo und an jeder Marke das Tempo ab dort. Am Rampenbeginn steht das Tempo davor mit einem Pfeil (↗ schneller, ↘ langsamer), am Rampenende das neue.
- **Rampe Start** und **Rampe Ende** sind für Übergänge, in denen das Tempo nach und nach steigt oder fällt, etwa in Transition-Edits von 100 auf 128 BPM:
  1. Abspielposition auf den letzten Schlag stellen, der im alten Tempo noch stimmt, und **Rampe Start** klicken. Das setzt dort einen Tempowechsel, die Rampe ist jetzt offen (Marke „Rampe …“, **Rampe Ende** leuchtet).
  2. Abspielposition auf den ersten Schlag im neuen Tempo stellen und **Rampe Ende** klicken. Das setzt dort genau an der Abspielposition einen Tempowechsel. Steht dort schon eine Marke, etwa aus Rekordbox, springst du mit **⌥→** genau hin, dann wird sie das Ende. Tempowechsel zwischen Start und Ende fallen weg. Das Ende legt das neue Tempo fest: folgende Marken mit (fast) demselben Tempo, etwa aus einer früheren Messung, die erst später beginnen, fallen ebenfalls weg.
  Danach misst TrackTab die Rampe von selbst: das neue Tempo, die Zahl der Schläge und ihre Lage auf den Anschlägen im Audio. Beginnt die Tempoänderung erst später, als du **Rampe Start** gesetzt hast, bleiben die Schläge davor im alten Tempo, am Ende ebenso im neuen. Jeder gefundene Schlag wird ein Anker (umrandete Raute), in stillen Stellen auch einzelne Schläge dazwischen; ein Rückgängig nimmt Ende und Anpassen zusammen zurück. Deine eigenen Anker (gefüllte Raute) bleiben beim Anpassen fest, angepasst wird nur dazwischen.
  Ist ein Tempo im halben Takt gezählt, etwa Trap in 70, das in 128 übergeht, läuft die Rampe in Wirklichkeit von 140 auf 128. TrackTab prüft das am Audio und zählt dann die Schläge im doppelten Tempo; der Abschnitt vor der Rampe bleibt bei 70. Eine ältere Rampe mit falscher Schlagzahl korrigierst du, indem du mit **⌥→** auf ihr Ende springst und noch einmal **Rampe Ende** klickst (nur ohne eigene Anker).
  3. Das Tempo nach der Rampe im Tempofeld prüfen. Zählt TrackTab dort doppelt, etwa 140 statt 70, klickst du **×½** und danach **Rampen analysieren**. Dein halbes Tempo bleibt dann stehen.

  Die Schläge dazwischen gehen weich vom alten ins neue Tempo über, der Bereich bekommt oben einen orangen Streifen und die Marke „Rampe · 16“ (Zahl der Schläge). Die Werkzeuge der Rampe erscheinen im Rampen-Kasten, solange die Abspielposition in einer Rampe steht. Dort zeigt das Tempofeld das Tempo des Schlags an der Abspielposition; Tempofeld, TAP, ×½/×2 und Beat-Intervalle sind gesperrt, weil sich das Tempo aus den Schlägen ergibt:
  - **− / +** ändert die Zahl der Schläge in der Rampe um eins. Deine eigenen Anker bleiben dabei stehen, die übrigen Schläge werden neu angepasst. Liegt auf dem Schlag, der bei **−** wegfiele, ein eigener Anker, musst du ihn zuerst lösen. Daneben steht, auf welchem Schlag im Takt das Ende liegt: „Ende auf 1 ✓“ (grün) oder z. B. „Ende auf 3“. Ein Übergang ist praktisch immer ganze Takte lang, vorgeschlagen wird deshalb die Zahl, mit der das Ende auf der 1 landet. Liegt es trotz passender Schläge nicht auf der 1, steht meist schon die 1 vor der Rampe falsch.
  - Einen Schlag in der Rampe kannst du im Zoom direkt auf den hörbaren Schlag ziehen. Er wird dabei zu deinem eigenen Anker (gefüllte Raute oben an der Linie), die übrigen verteilen sich neu. **Schlag hierher** heftet den nächsten Schlag genau an die Abspielposition, praktisch beim Anhören mit Pause auf dem Schlag. Eigene Anker verschwinden nur, wenn du sie selbst löst.
  - **Schlag einfügen** (Raute mit +) setzt einen zusätzlichen Schlag genau an die Abspielposition, zwischen die beiden Schläge drumherum, als eigenen Anker. **Schlag entfernen** (Raute mit −) nimmt den Schlag nächst der Abspielposition heraus. In beiden Fällen bleiben alle anderen Schläge, wo sie sind; nur die Taktzählung nach der Rampe rückt um einen Schlag weiter bzw. zurück (siehe „Ende auf …“).
  - **Anker lösen** löst den Anker nächst der Abspielposition, der Papierkorb am Ende der Zeile löst die Rampe auf und macht wieder einen Abschnitt mit festem Tempo daraus. Die Tempi davor und danach nennt der Hinweis an der Schlagzahl, in der Wellenform stehen sie als Marken.
  - **Rampe Ende** innerhalb einer Rampe lässt sie an dieser Stelle früher enden.

  Ein Track kann mehrere Rampen haben, etwa hoch und später wieder herunter: jede beginnt mit **Rampe Start** und endet mit **Rampe Ende**. Sie dürfen auch direkt aneinanderstoßen, etwa 100 → 120 → 140; das Tempo an der gemeinsamen Marke bestimmt TrackTab dann aus dem Audio.

  **Rampen analysieren** misst alle Rampen im Track auf einmal neu, zum Beispiel nachdem du Marken versetzt oder ein Tempo halbiert hast. Start, Ende und deine eigenen Anker bleiben, wo sie sind. Neu bestimmt werden die Schläge dazwischen, ihre Zahl (bei einer Rampe mit eigenen Ankern bleibt sie) und das Tempo davor und danach, wenn es nicht zum Audio passt. Ändert sich das Tempo vor der ersten Rampe, bleibt die Taktzählung an ihrem Start, der Anfang des Grids zählt sich danach neu. Ein Rückgängig nimmt alles zusammen zurück. Der Knopf steht in der Rampen-Zeile, solange die Abspielposition nicht in einer Rampe steht; dort passt **An Audio anpassen** nur diese eine Rampe an und lässt die Schlagzahl stehen. Liegt eine Marke daneben, stimmt auch die Schlagzahl nicht, setz sie dann zuerst richtig.

  Mit **Rekordbox Update** bekommt Rekordbox jeden Schlag der Rampe mit seinem eigenen Tempo. Spielst du den Übergang mit Sync, muss der Transition-Track Master sein, dann folgt das andere Deck der Rampe. Ist er selbst gesynct, hält Rekordbox sein Tempo fest und gleicht die Rampe aus. In Rekordbox selbst ist das noch nicht ausprobiert.

  ![DJ-Ansicht mit Rampe](docs/030-dj-ansicht-ramp.png)

  *Transition-Track mit Rampe von 100 auf 127 BPM: Anker, „An Audio anpassen“ und Taktzähler.*
- Das **Metronom** tickt auf dem Grid, der Track wird dabei etwas leiser. Den Klang (Piep, Klick, Woodblock, Rimshot, Cowbell, Hi-Hat) wählst du unter ⚙ Einstellungen → DJ-Ansicht → **Metronom-Klang**; beim Umschalten spielt TrackTab einen Takt zum Probehören vor. Die 1 im Takt klingt jeweils höher. Gegen eine neue Messung schützt die Analyse-Sperre, das Schloss im Reiter **Beatgrid** (jede Bearbeitung setzt sie von selbst); gegen Bearbeiten sperrt es nicht.

Hat ein Track noch kein Grid, misst du es oder beginnst es an der Abspielposition.

**Memory Cues**

Der Reiter zeigt immer zehn Plätze, ein Klick auf einen freien setzt den Cue an der Abspielposition. Nach dem Löschen rückt der nächste nach, mit einem weiteren Klick auf dasselbe Kreuz ist auch er weg. Liegt ein Hot Cue an derselben Stelle, steht sein Buchstabe in der Zeile. Bei aktivem Loop entsteht ein Memory Loop: Vorgabe ist der Active Memory Loop (rot), ein Klick auf das Loop-Symbol wechselt zum normalen (orange) und zurück. Läuft der Track über den Beginn eines Active Memory Loop, greift dieser von selbst. Steht die Abspielposition an einem Cue (ab einem Schlag davor bis einen Takt danach), bekommt sein Farbpunkt einen dunkleren Ring und die Zeit wird fett, im Reiter Hot Cue ebenso.

**Phrasen**

Die Phrasen hängen am Beatgrid: Verschiebst oder dehnst du es, wandern sie mit und bleiben auf ihren Schlägen. Cues bleiben dabei an ihrer Stelle im Track.

Setzt du eine Rampe oder änderst das Tempo deutlich, passen die bisherigen Phrasen nicht mehr. TrackTab misst sie dann kurz danach von selbst auf dem neuen Beatgrid neu und meldet das; **Cmd+Z** nimmt es zusammen mit der Rampe zurück. Eine Rampe ab 16 Schlägen beginnt und endet dabei immer mit einer Phrase. Phrasen, die du von Hand bearbeitet oder gesperrt hast, ersetzt TrackTab nicht: Sie bleiben an ihrer Stelle im Track und rasten nur auf dem neuen Beatgrid ein. Unter der Wellenform erscheint dann ein Hinweis: **Phrasen neu messen** ersetzt sie auf dem neuen Beatgrid und gibt sie frei, weitere Schritte an der Rampe messen also von selbst mit. **Cmd+Z** holt deine Phrasen samt Sperre zurück. **So lassen** behält sie und fragt nicht mehr, solange der Track offen ist. Auch nach **Rekordbox Update** sind die Phrasen gesperrt.

Im farbigen Band unter dem Zoom, die Ränder auch im Band der Gesamtansicht:

- **Am Rand ziehen** funktioniert wie bei einer Tabellenspalte: Beim Überfahren erscheint der Griff, der Rand folgt der Maus und rastet an den Rasterlinien ein. Beim Ziehen steht die neue Länge in Takten dabei. Die Nachbarphrase wird entsprechend kleiner oder größer, alles danach bleibt auf seiner Stelle im Track. Ziehst du über sie hinaus, verschwindet sie und die nächste wird kleiner. Solange du nicht loslässt, holst du sie durch Zurückziehen wieder, danach mit **Cmd+Z**.
- **In der Mitte ziehen** verschiebt sie, ihre Nachbarn geben nach.
- Beides rastet immer auf jedem Schlag ein, auch ohne Quantisieren, mit **Shift** nur auf Takt 1, mit der **Wahltaste** gar nicht.
- **Teilen** (Taste **X**) zerlegt die Phrase am Beatgrid-Marker, der der Abspielposition am nächsten liegt. Mit Shift nimmt es den nächsten Takt 1. Klickst du den Knopf mit gedrückter Wahltaste, teilt es genau an der Abspielposition. Hat der Track noch keine Phrasen, gilt er als eine durchgehende: Teilen legt dann beide Hälften an. In der leeren Phrasenliste stehen außerdem **Phrase anlegen** (eine Phrase vom ersten Schlag bis zum Ende, danach mit X zerlegen) und **Phrasen-Analyse**. Eine Phrase anklicken, dann die Art wählen oder sie entfernen. Zum Entfernen genügt auch die Taste **Entf** bzw. **⌫**, nachdem du die Phrase mit der Maus angeklickt hast – das geht auch in der Beatgrid-Ansicht. Ohne Klick passiert dabei nichts, auch wenn die Phrase unter der Abspielposition markiert ist. Die Nummer vergibt TrackTab selbst: Jede Phrase wird innerhalb ihrer Art in Track-Reihenfolge durchgezählt. Nach Rekordbox geht sie, soweit es sie dort gibt: bei mittlerer Stimmung Verse 1 bis 6, bei niedriger Verse 1 und 2, bei hoher Intro, Chorus und Outro 1 und 2 sowie Up 1 bis 3. Alle anderen Phrasen haben in Rekordbox keine Nummer, eine höhere Zahl wird dort zur höchsten möglichen.

**Quantisieren (Knopf Q):** Cues und Loops rasten auf dem Schlag ein. Mit gedrückter **Wahltaste** rastet nichts ein.

**Analyse-Sperre (Schloss in den Reitern Beatgrid und Phrasen, auch unter Info):** Beatgrid und Phrasen lassen sich einzeln sperren. Bearbeitest du eines davon, sperrt TrackTab es von selbst. Phrasen, die nur mit dem Beatgrid mitwandern, bleiben frei. Die Analyse lässt Gesperrtes aus und nennt die Zahl der übersprungenen Tracks. Die Beatgrid-Sperre gilt auch für „BPM & Tonart analysieren“, Genre und Stimmung laufen weiter. Ein Klick aufs Schloss gibt frei oder sperrt von Hand, die nächste Bearbeitung sperrt wieder. Setzt du eine Bearbeitung zurück, fällt ihre Sperre von selbst. **Rekordbox Update** sperrt den Track zusätzlich: in TrackTab beide Felder und in Rekordbox dessen Analyse-Sperre, die dort immer für alles zusammen gilt. Bei noch nicht analysierten Tracks unterbleibt das. **Rekordbox laden** hebt die Sperre in Rekordbox nicht auf, das geht dort selbst. Unter **Info** startest du Beatgrid-Analyse, Phrasen-Analyse oder beides getrennt. Die Phrasen-Analyse misst auf dem Beatgrid, das gerade gilt. Findet die Analyse kein eindeutiges Tempo (z. B. bei Übergängen von 100 auf 128 BPM), setzt du das Beatgrid von Hand und misst danach die Phrasen; das klappt dann auch mit „Beatgrid + Phrasen“, das Grid bleibt dabei, wie es ist. Auch ein in Rekordbox gesperrter Track lässt sich weiter per **Rekordbox Update** überschreiben.

Phrasen und Beatgrid bleiben aufeinander ausgerichtet: Neu gemessene Phrasen rasten auf dem bestehenden Beatgrid ein, eine neue Beatgrid-Analyse oder eine Änderung von Hand nimmt die Phrasen mit, auch gesperrte. Hat das neu gemessene Beatgrid Tempowechsel, kommen ungesperrte Phrasen gleich aus derselben Messung. In der DJ-Ansicht gilt das Ergebnis einer Analyse sofort, die Spalte Rekordbox zeigt es als Abweichung, bis du es überträgst.

**Mit Rekordbox abgleichen** (Menü am Ast „Rekordbox“) lädt Beatgrid, Phrasen und Cues in TrackTab, soweit dort für den Track noch nichts steht. Der erste Lauf liest jeden Track und dauert etwas. Danach überschreibt nichts mehr von selbst: Ändert sich ein Track in Rekordbox, wird die Rekordbox-Spalte rot und der Editor fragt nach. Übernommen wird nur mit **Rekordbox laden**, in die andere Richtung nur mit **Rekordbox Update**. Hat Rekordbox einen Track noch nie analysiert (etwa weil er ohne Beatgrid per Playlist hinübergekommen ist), legt **Rekordbox Update** die Analysedaten selbst an, wie **Zu Rekordbox hinzufügen**. Rekordbox muss ihn dafür nicht erst analysieren.

**Mehrere Tracks:** Markierst du in der DJ-Liste Tracks, stehen in der Leiste **Zu Rekordbox hinzufügen**, **Rekordbox laden**, **Rekordbox Update**, **BPM & Tonart**, **Genre & Stimmung** (dieselben Analysen wie in Bearbeiten), **Beatgrid-Analyse**, **Phrasen-Analyse**, **Beatgrid + Phrasen** (beides in einem Durchgang) und [**Auto Cue**](#auto-cue). Die Analysen überspringen Gesperrtes (BPM & Tonart hängt an der Beatgrid-Sperre). Laden verwirft die Bearbeitungen der markierten Tracks. Hinzufügen überspringt Tracks, die schon in Rekordbox stehen, und lässt sie dort unverändert. Laden und Update überspringen Tracks, die dort fehlen oder bei denen nichts zu übertragen ist.

**Rückgängig:** **Cmd+Z** und **Cmd+Shift+Z** gelten für alle Änderungen am offenen Track. Alle Tastenkürzel zeigt der Knopf mit der Tastatur rechts über den Werkzeugen, neben **Q**.

**Historie:** Im „…“-Menü einer Zeile, in der DJ-Ansicht und in Bearbeiten, zeigt **Historie**, was mit dem Track wann passiert ist: Messungen von Beatgrid und Phrasen, deine Änderungen (bei Cues jeder einzelne mit alter und neuer Stelle), Auto-Cue-Läufe mit den Gründen für fehlende Cues, Übernahmen, Analyse-Sperren, der Abgleich mit Rekordbox und Änderungen an der Datei. Änderungen, die höchstens fünf Minuten auseinanderliegen, stehen als ein Eintrag da. Die Historie geht mit, wenn die Datei umbenannt oder verschoben wird. Änderungen und Messungen aus der Zeit vor Version 2.5.0 fehlen, oben steht aber immer der heutige Stand mit Datum.

![Historie eines Tracks](docs/046-track-historie.png)

**Hinweise im DJ-Editor** verschwinden nach einigen Sekunden von selbst, nur Fehler bleiben stehen. Was Auto Cue gemeldet hat, findest du danach in der Historie.

### Auto Cue

Auto Cue setzt die Cues eines Tracks selbst: Hot Cues auf Break 1, 32 Schläge vor dem letzten Drop und den letzten Drop, dazu Memory Cues auf Intro, Drop 1, Break 2 und Outro und dazwischen im 32-Beat-Raster. Welcher Cue wohin kommt, stellst du unter ⚙ Einstellungen → **Cue-Belegung** ein.

Beim ersten Mal gehst du so vor: [Slot-Belegung einstellen](#slot-belegung), [ein Modell trainieren](#modell-trainieren) (oder importieren), dann [Cues setzen](#cues-setzen).

#### Slot-Belegung

- **Slot-Belegung (Hot Cues und Memory Cues):** zwei Blöcke, je Hot Cue (A bis H) bzw. Memory Cue eine Zeile. **Rolle** legt eine erkannte Stelle direkt auf den Cue, **Regel** rechnet von einer Stelle aus (zum Beispiel 32 Schläge vor dem letzten Drop), **Automatisch** verteilt freie Memory Cues über den Abschnitt nach oder vor einer Stelle, bis zur nächsten sicher erkannten Stelle. Ist sich Auto Cue bei Break 1 und Drop 1 unsicher, reicht der Abschnitt nach dem Intro also bis Break 2. Dazu Name und Farbe, die Farben sind die von Rekordbox (bei Hot Cues alle 62 Farben eines CDJ). Jeder Block hat einen eigenen Knopf zum Speichern und **Zurücksetzen** (stellt den Standard wieder her); das **Speichern** unten im Dialog nimmt ungespeicherte Änderungen beider Blöcke mit. Die Slot-Belegung beschreibt zugleich, wie du selbst cuest – danach richtet sich auch das Training.
- **Stellen für Regeln:** **Intro** ist der erste Taktanfang im Beatgrid, **Beat-Einsatz** der erste Takt mit Kick und Drums. **Letzter Drop** ist der letzte Drop des Tracks, so wie das Modell ihn aus deinen eigenen Hot Cues gelernt hat – auch wenn der Track nur einen oder drei Drops hat. **Break 2** ist der erste Break nach Drop 1. Den Aufbau vor einem Drop setzt du mit einem Abstand, zum Beispiel 32 Schläge **vor (-)** Letzter Drop.
- **Loop je Slot:** Mit dem Schalter **Loop** setzt Auto Cue den Cue als Loop, mit 4, 8, 16, 32 oder 64 Schlägen. Reicht der Platz bis zum Trackende oder bis zum Ausklang nicht, halbiert Auto Cue die Länge, bis sie passt; passen auch 4 Schläge nicht, bleibt es ein normaler Cue. Andere Cues spielen dabei keine Rolle, ein Loop darf über sie hinweglaufen und auch an derselben Stelle wie ein Memory Cue liegen.
- **Automatisch aktiv** gibt es nur bei Memory Cues: Der Loop startet beim Abspielen von selbst, sobald der Track dort ankommt (in Rekordbox „Active Loop“). Der Schalter steht in jeder belegten Memory-Zeile und schaltet den Loop mit ein. Das geht nur einmal je Track: Ist er in einer Zeile an, ist er in allen anderen gesperrt, und der Tooltip nennt die Zeile, in der du ihn erst ausschalten musst. Zeilen mit automatischem Abstand können mehrere Cues setzen; dort bekommt jeder den Loop, automatisch aktiv kann er nicht sein. Ein Hot-Cue-Loop startet immer erst, wenn du das Pad drückst.

![Einstellungen → Cue-Belegung: Slot-Belegung der Hot Cues](docs/033-dj-autocue-setting.png)

*Slot-Belegung der Hot Cues: Rolle oder Regel, Name und Farbe je Slot.*

#### Modell trainieren

**Training:** Im Block **Training** lernt TrackTab ein neues Modell aus deinen eigenen, von Hand gesetzten Cues – passend dazu, wie du selbst cuest.

1. Lege zwei Playlisten an, normale oder smarte: eine zum Lernen (je mehr Tracks, desto besser, sinnvoll sind Tausende) und eine **Prüfliste** mit anderen Tracks, an denen gemessen wird (gut sind 20 bis 50). Ein Track darf nicht in beiden stehen. Die Tracks brauchen deine Hand-Cues, entweder in der DJ-Ansicht gesetzt oder aus Rekordbox geladen (**Mit Rekordbox abgleichen**).
2. Wähle beide Playlisten aus und gib dem Modell einen Namen. Die Auswahl wird bei jedem Öffnen der Einstellungen neu aufgebaut, eben angelegte Playlisten stehen also gleich drin. Bei einer smarten Playlist zählt ihr Inhalt im Moment des Starts.
3. Was gelernt wird, kommt aus deiner gespeicherten **Slot-Belegung** – derselben, nach der Auto Cue die Cues setzt. Unter **Was gelernt wird** steht es für jede Stelle: Liegt eine Stelle als **Rolle** auf einem Hot Cue, lernt das Training aus deinen Hot Cues an dieser Stelle. Liegen Drop 1, Break 2 oder Outro auf einer Memory-Zeile, lernt es aus deinen Memory Cues. **Regeln** (zum Beispiel 32 Schläge vor dem letzten Drop) werden nicht gelernt, sondern gerechnet, das Intro liegt immer auf der ersten 1 im Beatgrid. Keine Stelle ist Pflicht, mindestens eine muss aber als Rolle auf einem Hot Cue liegen. Was du nicht cuest, lernt das Modell nicht, Auto Cue schätzt es dann über den Aufbau des Tracks (siehe [Welche Stellen lohnen sich?](#welche-stellen-lohnen-sich)).
4. Darunter steht sofort, wie viele Tracks zum Lernen und Prüfen taugen. Dann **Training starten**.

Der Fortschritt steht im Block und, wenn die Einstellungen zu sind, unter dem Titel. Beim ersten Lauf über einige Tausend Tracks rechnet TrackTab etwa eine Stunde; spätere Läufe rechnen nur Geändertes neu. Solange das Training läuft, geht der Mac nicht von selbst in den Ruhezustand, der Bildschirm darf trotzdem ausgehen. **Abbrechen** hält den Lauf an, bereits Berechnetes bleibt für den nächsten Lauf. Am Ende steht das neue Modell oben in der Liste, daneben der Vergleich mit dem bisherigen auf deiner Prüfliste. Gelten wird es erst, wenn du es auswählst – außer es ist dein erstes, das gilt sofort.

Das Training braucht ein aktuelles macOS. Lässt es sich auf deinem Mac nicht starten, steht das im Block. Auto Cue selbst funktioniert dann mit einem importierten Modell, das auf einem anderen Mac trainiert wurde.

##### Welche Stellen lohnen sich?

Du kannst nach deiner eigenen Logik cuen, zum Beispiel Hot Cue A auf das Intro, B auf Break 1 und C auf Drop 1. Wie gut Auto Cue trifft, hängt davon ab, was du belegst:

| Auf Hot Cues belegt | Was Auto Cue daraus macht |
|---|---|
| **Letzter Drop und Break 1** | Beste Wahl. Alle anderen Stellen werden relativ zum letzten Drop gesucht. Drop 1, Break 2 und Outro lernt es auch aus deinen Memory Cues. Es zählen nur Tracks, die beide Hot Cues haben. |
| **Letzter Drop ohne Break 1** | Der letzte Drop wird genauso gut getroffen, Break 1 nur geschätzt (im Test richtig bei 55 statt 77 von 112 Tracks). Das Outro lernt es weiter aus Memory Cues, Drop 1 und Break 2 brauchen einen eigenen Hot Cue. |
| **Ohne letzten Drop** | Der Bezugspunkt fehlt: Auto Cue lernt jede Stelle einzeln und achtet nur auf die Reihenfolge. Aus Memory Cues lernt es dann nichts, und der letzte Drop samt Regeln wie „32 Schläge vor dem letzten Drop“ ist nur geschätzt. Im Test traf es Break 1 (73 statt 77 %) und Outro (79 statt 87 %) etwas seltener, Drop 1 und Break 2 ähnlich gut. |

Eine Stelle braucht mindestens 10 Tracks mit deinem Hot Cue, sonst wird sie nicht gelernt. Eigene Stellen wie „Vocal-Einsatz“ lassen sich nicht trainieren.

#### Modelle verwalten

**Modelle:** Auto Cue lernt aus deinen eigenen, von Hand gesetzten Cues, wo Break 1, der letzte Drop und die übrigen Stellen liegen. Ein fertiges Modell ist nicht dabei: Bevor Auto Cue Cues setzen kann, trainierst du ein Modell (siehe [Modell trainieren](#modell-trainieren)) oder importierst eines als ZIP-Datei. Bis dahin sind Auto Cue und seine Einstellungen gesperrt; die Slot-Belegung lässt sich trotzdem bearbeiten, denn nach ihr richtet sich das Training. Der Block **Modelle** auf der Seite **Auto Cue** listet alle deine Modelle, je mit Datum, Zahl der Tracks und wie oft es auf seiner Prüfliste richtig lag. Es gilt immer das ausgewählte (Punkt links), das erste wird automatisch ausgewählt. So kannst du zum Beispiel je ein Modell für Electro, Rock und Pop anlegen und zwischen ihnen wechseln.

- **Umbenennen:** auf den Namen eines eigenen Modells klicken, tippen, Enter.
- **Exportieren:** das Symbol rechts speichert das Modell als ZIP-Datei, etwa für einen anderen Rechner.
- **Importieren:** **Modell importieren …** lädt eine solche ZIP-Datei. Ist es dein erstes Modell, gilt es sofort, sonst fragt TrackTab, ob es gleich gelten soll.
- **Löschen:** der Papierkorb rechts. War das Modell ausgewählt, gilt danach das neueste verbliebene; war es das letzte, ist Auto Cue wieder gesperrt.
- **Slot-Belegung des Modells übernehmen:** Jedes Modell merkt sich die Slot-Belegung, mit der es gelernt hat. Weicht deine davon ab, setzt dieser Knopf sie passend zum Modell. Du kannst sie danach weiter frei ändern, ein neues Training brauchst du dafür nicht.

![Einstellungen → Auto Cue: Modelle und Training](docs/032-dj-autocue-model.png)

*Einstellungen → Auto Cue: Modelle, Import und Training.*

#### Cues setzen

- **Ein Track:** Im DJ-Editor in der Zeile der Reiter oder unter **Info** auf **Auto Cue** klicken. Hat der Track noch keine Cues, stehen sie sofort da. Hat er schon welche, siehst du zuerst eine Vorschau (siehe unten). Mit **Cmd+Z** machst du das Übernehmen rückgängig.
- **Mehrere Tracks:** In der DJ-Liste markieren und in der Leiste **Auto Cue** wählen. Nach einer Rückfrage läuft ein Track nach dem anderen, je Track einige Sekunden. Tracks ohne Cues bekommen sie direkt. Für Tracks mit Cues (auch solchen aus Rekordbox) legt Auto Cue einen **Vorschlag** ab, ihre Cues bleiben unverändert.
- **Vorschau:** **Vorschau Auto Cue** und **Vorschau bestehende Cues** zeigen den jeweiligen Stand in der Wellenform, den Pads und den Listen. Hot Cues lassen sich anspielen, bearbeiten lässt sich nichts. Ein zweiter Klick übernimmt: **Auto Cue übernehmen** ersetzt die Cues, **Bestehende Cues behalten** verwirft den Vorschlag. **Vorschau beenden** oder Esc lässt beides offen. Ein Track mit offenem Vorschlag öffnet gleich mit der Vorschau.
- **Offene Vorschläge:** In der DJ-Liste tragen diese Tracks das Etikett **Auto-Cue-Vorschlag**. Ein Klick darauf öffnet den Track mit der Vorschau, dort übernimmst oder verwirfst du den Vorschlag. Ändert sich das Beatgrid eines Tracks, verfällt sein Vorschlag.
- **Grundlage:** Auto Cue nimmt das Beatgrid und die Phrasen von TrackTab. Hat TrackTab für einen Track noch keine, übernimmt es die aus Rekordbox in TrackTab (siehe unten), damit du im Editor damit weiterarbeiten kannst. Gibt es auch dort nichts, misst TrackTab vorher Beatgrid und Phrasen.
- **Nach Rekordbox:** Die Cues liegen zunächst nur in TrackTab. Nach Rekordbox gehen sie erst mit **Rekordbox Update**, auch für mehrere Tracks über die Leiste.

![Auto Cue in der Vorschau](docs/056-auto-cue-vorschau.png)

**Beatgrid aus Rekordbox übernehmen:** Hat TrackTab für einen Track noch kein eigenes Beatgrid, übernimmt es das aus Rekordbox samt Phrasen als eigenes: beim Öffnen im DJ-Editor, vor Auto Cue und nach **Mit Rekordbox abgleichen** für alle Tracks auf einmal im Hintergrund (Fortschritt unten rechts). Das ändert in Rekordbox nichts und sperrt nichts; misst du den Track später selbst, gilt deine Messung. Zeigst du unter „Beatgrid & Phrasen anzeigen aus“ nur TrackTab, steht bei solchen Tracks „aus Rekordbox übernommen“.

#### Wie Auto Cue entscheidet

- **Lieber keine Cue als eine falsche:** Ist sich Auto Cue bei einer Stelle nicht sicher genug, lässt es den Cue weg. Findet es außer dem Intro nichts Sicheres oder passt das Beatgrid nicht (zu kurz, Takt springt, zu viele Tempowechsel), bleiben die bisherigen Cues stehen.
- **Ausklang am Trackende:** Läuft am Ende nur noch der Hall oder das Delay aus, setzt Auto Cue dort keinen Cue. Erkannt wird das an der Lautstärke. Hast du die Phrasen von Hand bearbeitet, beginnt der Ausklang genau an der Grenze der ersten leisen Phrase am Ende. Ein lautes Outro bleibt Outro und kann einen Memory Cue bekommen.
- **Outro:** Auto Cue sucht das Outro nach dem letzten Drop bis kurz vor dem Ausklang. Folgt auf die erkannte Stelle noch ein weiterer Drop, liegt das Outro erst dahinter, am Ende des Tracks. Ist der Rest nach dem Drop kurz, wird das Outro kurz oder fällt weg. Bevorzugt setzt Auto Cue es in dem Abstand zum letzten Drop, den deine eigenen Outro-Cues im Training typischerweise hatten (ohne genug Beispiele 16 Takte).
- **Memory Cues:** höchstens 10, wie in Rekordbox. Die automatischen Cues dazwischen liegen im 32-Beat-Raster. Reicht der Platz nicht für jeden Rasterpunkt, nimmt Auto Cue die Stellen, an denen sich die Musik ändert: Bass, Drums oder Melodie setzen ein oder aus, oder eine Phrase beginnt. Ändert sich nichts, verteilt es die Cues gleichmäßig. Die letzten 32 Beats vor dem Ende der Musik bleiben frei, verteilt wird nur der Platz davor.
- **Automatische Phrasen als Hinweis nutzen:** Gemessene Phrasen fließen als Gewicht ein, nie als feste Position. An 50 von Hand gecueten Tracks lag Auto Cue mit Phrasen bei Break 1 öfter richtig, ohne Phrasen etwas öfter beim letzten Drop. Insgesamt nehmen sich beide nichts.
- **Von Hand bearbeitete Phrasen** gelten immer, auch wenn der Schalter aus ist: Drops, Breaks und das Outro rasten auf die nächste Phrasengrenze ein (höchstens 4 Takte entfernt). Das gilt nur für Grenzen, die genau auf einer Takt-1 liegen. Eine mitten im Takt gesetzte Grenze zählt als nicht sauber gesetzt, dort bleibt der Cue, wo Auto Cue ihn gefunden hat.
- **Sicherheit je Stelle:** Sehr sicher, Sicher, Normal, Riskant oder Sehr riskant. Sicher setzt eine Stelle nur, wenn Auto Cue sich sehr sicher ist, und lässt sie sonst lieber weg. Riskant setzt öfter, auch auf Verdacht. Normal ist an den Modellen abgestimmt; ändere es nur, wenn dir zu viele oder zu wenige Cues fehlen. Eine Regel mit festem Abstand richtet sich nach ihrer Stelle: Steht der Cue auf dem letzten Drop, steht auch der 32 Schläge davor. **Übrige Cues** gilt für die automatisch verteilten Memory Cues.
- **Protokoll:** Wie sicher Auto Cue je Stelle war, welche Cues fehlen und warum, schreibt TrackTab bei jedem Lauf in die Datei `autocue.log` im Protokoll-Ordner (⚙ Einstellungen → Backup und Protokoll → „Log-Ordner öffnen“). Für einen einzelnen Track steht es auch in der **Historie** („…“-Menü der Zeile).

Auto Cue ist eine Einschätzung. Am besten trifft es den letzten Drop, Break 1 am seltensten. Bei Tracks ohne klaren Aufbau setzt es bewusst weniger oder keine Hot Cues.

### Abgleich mit Rekordbox

Rechts unten stehen die Knöpfe. Der Text darüber sagt, was noch nicht in Rekordbox ist. Zum Schreiben muss **Rekordbox geschlossen sein**, auch der Hintergrunddienst „rekordboxAgent“. TrackTab sichert vorher die Datenbank und die betroffenen Analysedateien unter `backup/rekordbox/`.

- **Rekordbox laden:** übernimmt den Stand aus Rekordbox und verwirft deine Bearbeitungen, nach Rückfrage.
- **Rekordbox Update:** schreibt deine Bearbeitungen nach Rekordbox: Hot Cues, Memory Cues und Loops samt Namen und Farbe, das Beatgrid und die Phrasen. Weichen Titel, Interpret, Album, Genre, Komponist, Remixer, Label, Jahr, Kommentar, Tonart oder Bewertung in Rekordbox von TrackTab ab (Status „Metadaten“ in der Spalte Rekordbox), gehen sie ebenfalls mit; auch die BPM aus dem Tag der Datei (Abweichungen unter 0,05 zählen nicht). Hast du das Beatgrid in TrackTab bearbeitet, gilt dessen Tempo statt des Tags. Ist das Tempo in Rekordbox nur halb oder doppelt so hoch (80 statt 160), wird die Spalte orange („BPM halb/doppelt“) und nichts geschrieben. Die Tonart wird unabhängig von der Schreibweise verglichen (8A und Am sind gleich) und nur geschrieben, wenn sie in Rekordbox wirklich anders ist. Rekordbox' eigene Tonart-Messung wird dabei überschrieben, bis es den Track neu analysiert. Leere Felder in TrackTab löschen nichts in Rekordbox.
- **Zu Rekordbox hinzufügen:** erscheint bei Tracks, die dort fehlen. Tags, Beatgrid, Phrasen, Cues und Cover werden direkt übernommen, Rekordbox muss den Track nicht erst analysieren. Die farbigen Wellenformen rechnet Rekordbox beim ersten Laden selbst nach. Nur bei wenigen MP3s mit ungewöhnlichem Dateikopf fehlen Beatgrid und Phrasen zunächst, TrackTab sagt das dann: In Rekordbox analysieren lassen und danach **Rekordbox Update** drücken.

![Nach Rekordbox schreiben: Rückfrage](docs/034-rekordbox-schreiben.png)

*Rückfrage vor „Rekordbox Update“: Rekordbox muss geschlossen sein, TrackTab sichert vorher die Datenbank.*

**Änderungen in Rekordbox:** Hast du einen Teil in TrackTab bearbeitet und er wurde danach auch in Rekordbox geändert, erscheint beim Öffnen ein Hinweis. **Vorschau Rekordbox** bzw. **Vorschau TrackTab** zeigt den jeweiligen Stand in der Wellenform, den Pads und den Listen (Rahmen um die Wellenform). Hot Cues lassen sich darin anspielen, bearbeiten lässt sich nichts. Danach heißt der Knopf **Rekordbox übernehmen** bzw. **TrackTab übernehmen**; **Vorschau beenden** oder Esc kehrt ohne Änderung zurück. Unbearbeitetes zeigt ohnehin immer den aktuellen Stand aus Rekordbox.

> [!warning]
> Rekordbox hat keine offizielle Schnittstelle dafür. Die Daten werden direkt in seine Bibliothek geschrieben. Prüfe das Ergebnis deshalb zuerst an einem Track in Rekordbox selbst.

## Genre, Stimmung und Energie

TrackTab hört sich einen Track an und schätzt, welcher Stil er ist, welche Stimmung er hat und wie viel Energie er mitbringt — komplett auf deinem Mac, ohne Internet und ohne etwas hochzuladen. Grundlage sind die frei verfügbaren Musik-Modelle von Essentia (Music Technology Group, Universitat Pompeu Fabra Barcelona).

- **Starten:** Über das Menü ⋮ einer Zeile oder in der Sammelleiste über das Symbol „Genre & Stimmung analysieren“, in den Einzelprüfungen genauso. Je Track dauert das etwa eine Sekunde.
- **Ganze Bibliothek:** Im Dialog „Bibliothek scannen“ gibt es den Schalter „Genre, Stimmung & Energie“. Nach dem normalen Scan werden dann alle Tracks analysiert, die noch kein Ergebnis haben. Beim ersten Mal dauert das für eine große Bibliothek mehrere Stunden; du kannst jederzeit abbrechen, der nächste Scan macht beim Rest weiter. BPM und Tonart haben dort einen eigenen Schalter. Das Ergebnis der Genre-/Stimmungsanalyse speichert TrackTab immer; in die Dateien wird nur geschrieben, was die Schreib-Optionen (BPM & Tonart, Kommentar, Stimmung) erlauben — sind sie ausgeschaltet, bleiben die Dateien unangetastet. Neu hinzugefügte Einzelprüfungen lassen sich automatisch analysieren (⚙ Einstellungen → BPM, Tonart und Genre → „Einzelprüfungen: Genre & Stimmung automatisch“; läuft nach der BPM-/Tonart-Analyse). Dateien über der gemeinsamen Längengrenze (Standard 10 Minuten, z. B. DJ-Mixe) werden übersprungen.
- **Genre-Vorschläge:** Klickst du im Tags-Dialog in das Genre-Feld, zeigt die Auswahlliste oben unter „Vorschläge“ bis zu fünf Treffer mit Wahrscheinlichkeit, z. B. „Electro House 69 %“. Darunter folgen alle Genres deiner Bibliothek (markiert mit „✓ in deiner Bibliothek“) und danach die übrigen rund 380 Stile, die die Erkennung kennt; Tippen filtert die Liste. Ein Klick setzt den Stil ins Feld, gespeichert wird wie immer mit „Speichern“. Wurde der Track noch nicht analysiert, startet der Knopf „Genre-Vorschläge ermitteln“ in der Liste die Analyse direkt. Schwache Treffer blendet die Einstellung „Genre-Vorschläge ab … %“ aus.
- **Energie:** Spalte mit zehn Segmenten und einer Zahl von 1 (ruhig) bis 10 (treibend). Sie berücksichtigt Lautheit und den Charakter des Tracks, ist also eine Einschätzung zum Sortieren und Vorsortieren, keine Messgröße. Sortierbar und in der Suche als `/Energie 7` nutzbar.
- **Stimmung:** Spalte mit farbigen Schildchen. Gefüllt: die fünf Grundstimmungen Aggressiv, Fröhlich, Party, Entspannt, Traurig — jede, die zutrifft. Umrandet: die zwei stärksten DJ-Stimmungen aus Energiegeladen, Groovy, Düster, Deep, Euphorisch, Melancholisch, Beschwingt, Episch, Melodisch, Sommerlich, Romantisch. Ein Track kann mehrere haben oder keine. Tracks, die vor den DJ-Stimmungen analysiert wurden, bekommen sie beim nächsten Bibliotheks-Scan mit eingeschaltetem Schalter „Genre, Stimmung & Energie“ oder per erneuter Analyse.
- **Feld „Tags“ im Tags-Dialog:** Stimmungen und eigene Tags stehen in einem gemeinsamen Feld, zuerst die Stimmungen (farbig), dahinter die eigenen Tags (gestrichelt). „+ Stimmung hinzufügen“ ergänzt eine Stimmung aus der festen Liste. Im Eingabefeld dahinter tippst du einen Namen und bestätigst mit Enter oder Komma: Ist es der Name einer Stimmung (z. B. „Düster“ oder „dark“), wird daraus die Stimmung, alles andere wird ein eigener Tag (z. B. „Warm-up“, „Peak Time“); bereits vergebene Tags werden vorgeschlagen. × entfernt einen Eintrag, Rücktaste im leeren Feld den letzten. Mit „Speichern“ gilt deine Auswahl überall (Tags-Spalte, Filter, Suche, Generator, Rekordbox-My-Tags); geänderte Stimmungen bleiben auch bei einer neuen Analyse oder einem vollständigen Scan stehen, „Messung übernehmen“ holt die erkannten zurück. Bei mehreren markierten Tracks zeigt das Feld, was alle gemeinsam haben; Hinzufügen und Entfernen gilt für alle.
- **Eigene Tags und Datei:** Eigene Tags stehen nur in TrackTab, außer „Stimmung & eigene Tags in die Datei schreiben“ ist eingeschaltet (siehe unten). Dann stehen sie hinter den Stimmungen im Mood-Feld der Datei, z. B. „Party, Happy, Warm-up“. Der Tooltip eines Eintrags sagt, wo er gespeichert wird. Kommt eine Datei neu in die Bibliothek, liest TrackTab ihr Mood-Feld ein: bekannte Stimmungen werden Stimmungen (englisch oder deutsch, z. B. „Happy“ oder „Fröhlich“), alles andere eigene Tags. Eine Analyse ersetzt im Mood-Feld nur die Stimmungen, eigene Tags bleiben immer stehen; steht dort ein Wort, das TrackTab noch nicht kennt (z. B. aus einem anderen Programm), wird es vorher als eigener Tag übernommen.
- **Liste „Tags“:** Im Seitenbaum neben Genre, Album und Künstler. Oben im Listenkopf stehen alle Tags der Bibliothek als Bubbles mit Trackzahl — erkannte Stimmungen ganz in ihrer Farbe, eigene Tags neutral mit gestricheltem Rand. Ein Klick filtert, mehrere gewählte Tags müssen alle zutreffen (z. B. „Party“ und „Deep“). Eigene Tags haben wie die Genre-Bubbles einen Bearbeiten-Knopf: Damit benennst du den Tag in allen Tracks um; gibt es den neuen Namen schon, werden beide zusammengeführt.
- **Suchen:** `/Energie 8`, `/Energie >7` oder `/Energie 3-5` (Energie wie in der Spalte angezeigt, also gerundet); `/Stimmung Party` oder `/Tag Warm-up` für erkannte Stimmungen und eigene Tags — nach dem Parameter erscheinen alle vergebenen Tags als Auswahl. Mit `/No` davor ausschließen.
- **In die Datei schreiben (optional):** Standardmäßig bleibt die Datei unberührt, die Ergebnisse stehen nur in TrackTab. Die Energie kann Teil des gemeinsamen Kommentar-Eintrags werden ([Kommentar-Feld](#kommentar-feld), z. B. `8A - 128 - E7`, so auch in Rekordbox sichtbar). Stimmungen und eigene Tags landen im Mood-Feld (Abschnitt Stimmung & Energie, „Stimmung & eigene Tags in die Datei schreiben“): **Ja** schreibt immer, **Ja, nur wenn leer** lässt bei der Analyse ein Feld mit Inhalt stehen (z. B. aus einem anderen Programm), **Nein** schreibt nie. Änderungen von Hand im Tags-Dialog werden bei „Ja“ und „Ja, nur wenn leer“ immer geschrieben. Das Genre selbst schreibt TrackTab nie ungefragt — dafür ist der Klick auf einen Vorschlag da.
- **Als „My Tag“ nach Rekordbox (optional):** Rekordbox liest den Mood-Tag aus der Datei nicht, hat dafür aber „My Tag“. Ist unter ⚙ Einstellungen → Rekordbox „Tags als ‚My Tag‘ übertragen“ eingeschaltet, setzt TrackTab beim Hinzufügen zu einer Rekordbox-Playlist (Knopf oder Drag & Drop), beim Abgleich verknüpfter Playlisten und bei „Rekordbox Update“ dieselben Einträge wie im Mood-Feld der Datei (Stimmungen englisch, dann deine eigenen Tags) als My Tags — auch bei Tracks, die schon in der Playlist stehen. Ein erneutes Hinzufügen legt nichts doppelt an. Vorher einmal in Rekordbox eine der vier My-Tag-Spalten umbenennen (Rechtsklick auf den Spaltenkopf im My-Tag-Fenster), z. B. in „TrackTab“, und denselben Namen im Feld „My-Tag-Spalte“ eintragen; neue Spalten lässt Rekordbox nicht zu. Weichen die My Tags eines Tracks in Rekordbox ab (z. B. weil du nur eine Stimmung geändert hast), zeigt TrackTab das wie geänderte Metadaten an, und „Rekordbox Update“ nimmt den Track mit. TrackTab ist dabei die Quelle. Änderst du in Rekordbox selbst etwas in dieser Spalte (Tag hinzugefügt, entfernt oder umbenannt), übernimmt TrackTab das nicht von selbst: Nach „Mit Rekordbox abgleichen“ erscheint der Dialog „My Tags in Rekordbox geändert“, später über „…“ am Ast „Rekordbox“ → „Geänderte My Tags prüfen“ (ein roter Punkt am Ast zeigt Offenes). Die Änderungen stehen dort je Tag zusammengefasst, eine Umbenennung als „alt → neu“. Je Zeile wählst du **Übernehmen** (TrackTab ändert seine Tags; ein Stimmungsname, auch deutsch, wird zur Stimmung), **Verwerfen** (der TrackTab-Stand wird beim nächsten Update zurückgeschrieben) oder **Später**. Solange etwas offen ist, schreibt TrackTab bei diesen Tracks keine My Tags. Wechselst du in den Einstellungen die My-Tag-Spalte, erscheinen deren vorhandene Tags dort als neu, nichts wird ungefragt übernommen oder überschrieben. Tags, die nach dem Schreiben keinem Track mehr zugeordnet sind, entfernt TrackTab aus der Spalte. Andere Tags in dieser Spalte, die für einen Track nicht mehr zutreffen, werden dort entfernt. Die übrigen My-Tag-Spalten bleiben unberührt.
- **Gut zu wissen:** Die Modelle wurden an Discogs-Daten trainiert und kennen 400 Stile; bei Nischen-Genres oder Edits liegen sie auch mal daneben. Die Funktion ist nur auf Macs mit Apple Silicon ab macOS 14 verfügbar; sonst erscheinen die Knöpfe nicht, und die zugehörigen Einstellungen sind ausgegraut. Die Modelle stehen unter der Lizenz CC BY-NC-SA 4.0 und dürfen nur nicht-kommerziell genutzt werden.

![Genre-Vorschläge im Tags-Dialog](docs/027-genre-vorschlag.png)

*Genre-Vorschläge mit Wahrscheinlichkeit oben im Genre-Feld des Tags-Dialogs, darunter alle Genres deiner Bibliothek.*

## Stems erzeugen (Acapella & Instrumental)

TrackTab kann einen Track in **Gesang (Acapella)** und **Begleitung (Instrumental)** trennen — komplett auf deinem Mac, ohne Internet. Grundlage ist das Modell Demucs. Es gehört aus Lizenzgründen nicht zur App: Lade es einmalig unter **Einstellungen → Stems → Modell laden** (nach Bestätigung des Lizenzhinweises, rund 170 MB). Bis dahin sind die Stem-Funktionen ausgeblendet und die übrigen Stem-Einstellungen ausgegraut.

![Einstellungen: Stems](docs/035-settings-stems.png)

*Einstellungen → Stems: Modell laden oder entfernen, Titel-Zusatz, Genre und Längenlimit.*

- **Starten:** Menü ⋮ einer Zeile → „Stems generieren …“. Du wählst, ob du Acapella, Instrumental oder beides möchtest, dazu die Qualität (Schnell: etwa 15 % kürzere Rechenzeit, an den Abschnittsübergängen selten leichte Artefakte; Genau: volle Überlappung), und startest mit „Stems generieren“. Der Fortschritt steht in Prozent im Dialog, eine laufende Trennung lässt sich abbrechen; mit „Minimieren“ blockiert er die Oberfläche nicht mehr, ein Fortschritts-Hinweis läuft unten mit, und bei Abschluss öffnet ein Klick auf den Hinweis die Hörprobe wieder.
- **Hörprobe zuerst:** Nach dem Trennen (auf Grafikchip und Neural Engine des Macs; ein 4-Minuten-Track braucht rund 15–25 Sekunden. Beim allerersten Mal bereitet TrackTab das Modell zusätzlich bis zu einer Minute lang vor, danach nach jedem App-Start einmalig rund 10 Sekunden) erscheint für jeden Stem eine Wellenform mit Play/Pause, Stopp und Zeitanzeige. Ein Klick (oder Ziehen) in die Wellenform springt an die Stelle und spielt dort vor; es spielt immer nur ein Stem. **Es ist noch nichts gespeichert.** Erst „Speichern“ legt die Datei an; „Herunterladen“ lädt den Stem nur als Datei herunter (mit denselben Tags, Cover und Namen wie beim Speichern, aber ohne ihn neben das Original zu legen oder irgendwo einzutragen; danach kannst du ihn trotzdem noch speichern); „Löschen“ oder Schließen wirft die Hörprobe weg.
- **Was bei „Speichern“ passiert:** Die Datei landet im Ordner des Originals. Der Name folgt dem Namensmuster aus ⚙ Einstellungen → Dateien und Kommentar. Alle Tags und das Cover stammen vom Haupttrack; nur der **Titel** bekommt „(Acapella)“ bzw. „(Instrumental)“ angehängt und das **Genre** lautet „Acapella“ bzw. „Instrumental“ (beides unter ⚙ Einstellungen → Stems änderbar). Danach wird die Datei in TrackTab aufgenommen, in die Music-Bibliothek importiert (wenn Music eingestellt ist) und — steht der Haupttrack in Rekordbox — dort angelegt.
- **Format:** Der Stem hat immer das Format des Originals: MP3 ergibt MP3 (320 kbit/s), AAC ergibt AAC (256 kbit/s), AIFF, WAV, FLAC und ALAC bleiben AIFF, WAV, FLAC und ALAC. Verlustfreie Stems haben 16 oder 24 Bit wie das Original. Nur aus Ogg, Opus und WMA entsteht ein MP3. FLAC-Stems kommen nicht in die Music-Bibliothek, weil Music.app kein FLAC kann.
- **Rekordbox:** Übernommen wird der Stem, wenn der Haupttrack in Rekordbox steht. Ausnahme sind Ogg, Opus und WMA: Der Stem ist dort ein MP3, das Beatgrid würde nicht passen (der Dialog sagt das). Unter ⚙ Einstellungen → Rekordbox → „Stems in Rekordbox übernehmen“ (ausgegraut, solange das Stem-Modell nicht geladen ist; der Link darunter führt zur Seite Stems) wählst du „Ja, mit Cues“ (Standard), „Ja, ohne Cues“ oder „Nein“. Der Stem bekommt BPM, Tonart, Dauer, Beatgrid und Cover des Haupttracks — mit Cues zusätzlich alle Hot Cues, Memory Cues und Loops — und steht in denselben Playlists. Als Wellenform zeigt Rekordbox zunächst die des Haupttracks. Analysierst du den Stem in Rekordbox neu, bekommt er seine eigene, Rekordbox setzt dabei aber auch das Beatgrid neu (bei einer Acapella meist schlechter). Läuft Rekordbox, wird der Stem vorgemerkt (Zähler hinter „Nach Rekordbox schreiben …“ im Menü am Ast „Rekordbox“). Übernommen wird er, wenn du Rekordbox schließt und dort „Vorgemerkte Tags und Pfade übertragen“ ausführst. Die Übernahme von Beatgrid und Cues ist noch nicht in Rekordbox selbst geprüft — schau dir den ersten Stem dort an.
- **Gut zu wissen:** Die Trennung ist nie perfekt — Gesangsreste im Instrumental oder Instrumentenreste in der Acapella kommen vor. Dateien über dem Limit (Standard 15 Minuten) werden nicht getrennt. Das Modell steht laut Quelle unter CC BY-NC 4.0 (nicht-kommerziell). Nur im Zeilenmenü der Bibliothek, noch nicht in der Sammelleiste und den Einzelprüfungen.

![Stems generieren: Auswahl und Qualität](docs/038-stem-generieren.png)

*Dialog „Stems generieren“: Acapella, Instrumental oder beides, dazu die Qualität.*

![Hörprobe eines Stems](docs/039-stem-speichern.png)

*Hörprobe: Erst nach „Speichern“ landet die Datei neben dem Original, „Herunterladen“ lädt sie nur als Datei, „Löschen“ verwirft sie.*

## Tags bearbeiten

Über das Stift-Symbol öffnest du einen Dialog für Titel, Interpret, Album, Albumkünstler, Komponist, Remixer, Label, Genre, Jahr, BPM, Tonart, Cover, Kommentar, Bewertung und „Herkunft“. Änderungen werden direkt in die Datei geschrieben, unter demselben Namen am selben Ort. Nur die Bewertung und „Herkunft“ bleiben in TrackTab (siehe [Bewertung und Plays](#bewertung-und-plays) und [Herkunft](#herkunft)). Beim Tippen schlägt das Feld bereits in der Bibliothek vorhandene Werte vor, damit keine Mehrfachschreibweisen entstehen (z. B. „Rock" und „rock").

![Dialog zum Bearbeiten der Metadaten](docs/006-metadaten-edit.png)

*Metadaten bearbeiten mit Online-Vorschlägen.*

Oben stehen Dateiname und Ordner, daneben **Pfad kopieren**, **Im Finder zeigen** und die Pfeile zum vorherigen bzw. nächsten Track mit der Position (z. B. „3 von 12“). Die drei Symbole unter dem Cover wählen ein Bild, fügen es aus der Zwischenablage ein oder löschen das Cover; ein Bild lässt sich auch direkt auf das Cover ziehen. Geänderte Felder sind farbig umrandet und leicht eingefärbt, unten steht, wie viele es sind. Der kleine Pfeil neben dem Namen eines geänderten Felds setzt nur dieses Feld auf den ursprünglichen Wert zurück (er steht im Tooltip). Das hilft etwa, wenn ein Online-Vorschlag alle Felder übernommen hat, du aber den alten Titel behalten willst. Dasselbe gibt es für das Cover und die eigenen Tags. Hat der Track einen Tempowechsel im Beatgrid, steht rechts über dem Titel eine kleine Schaltfläche mit der Tempo-Folge (etwa „100 → 128 BPM“). Ein Klick schreibt den Titel um: Vorhandene Tempo-Angaben wie „100-128 Transition“ oder „(128 - 80 BPM)“ fallen samt dem Wort „Transition“ weg, ans Ende kommt „(100 → 128 BPM)“. Den neuen Titel zeigt der Tooltip vorher. Danach kannst du den Titel noch von Hand nachbessern. Ein zweiter Klick auf die (jetzt hervorgehobene) Schaltfläche holt den Titel von vor dem Klick zurück. Gespeichert wird wie immer erst mit „Speichern“. Lautet der Titel schon so, ist die Schaltfläche nicht da.

Mit den Pfeilen zum vorherigen oder nächsten Track bleiben deine Änderungen erhalten: Sie werden vorgemerkt und stehen wieder da, wenn du zurückblätterst. Der Knopf **Speichern** zählt mit, wie viele Tracks Änderungen haben (z. B. „Speichern (3)“), und schreibt sie alle auf einmal. **Abbrechen** (oder Escape) verwirft alle vorgemerkten Änderungen, gespeichert wird dann nichts.

Ist eine Datei schreibgeschützt (im Finder unter „Informationen“ als „Geschützt“ markiert) oder fehlen dir die Schreibrechte, zeigt der Dialog oben einen Hinweis mit Schloss. Felder, Cover, Online-Suche und Umbenennen sind dann gesperrt und ausgegraut. Eigene Tags, Bewertung und „Herkunft“ kannst du trotzdem ändern, die speichert TrackTab nicht in der Datei. Im Mehrfach-Modus werden geschützte Dateien beim Speichern übersprungen; der Hinweis nennt, wie viele es sind.

**Online suchen** unten links klappt die Online-Suche rechts neben den Feldern aus und sucht gleich los; in schmalen Fenstern (unter 980 Pixel) erscheint sie unter den Feldern. Ein zweiter Klick oder das × klappt sie wieder ein, die Treffer bleiben. In großen Fenstern (ab 1.280 Pixel) ist sie von Anfang an aufgeklappt und sucht erst, wenn du auf **Suchen** klickst oder Enter drückst. Ob du sie auf- oder zugeklappt hast, merkt sich TrackTab, getrennt für große und kleinere Fenster. Interpret und Titel sind im Suchfeld schon eingetragen, auch nach dem Blättern; die Suche fragt damit iTunes, Deezer und MusicBrainz ab — ganz ohne Konto. Den Suchbegriff kannst du vorher ändern. Treffer von Deezer bringen meist auch das Label mit. Ein Klick auf den Text eines Vorschlags übernimmt alle Angaben samt Cover, ein Klick auf das Cover oder auf **Nur Cover** darunter nur das Bild. Beides füllt nur das Formular; gespeichert wird erst durch den Klick auf „Speichern“. Lange Trefferlisten scrollen für sich, die Felder und „Speichern“ bleiben stehen.

Sind mehrere Tracks ausgewählt, öffnet sich derselbe Dialog im Mehrfach-Modus: Nur die Felder, die du tatsächlich änderst, werden bei allen ausgewählten Dateien überschrieben. Das gilt auch für die Bewertung und „Herkunft“.

### Bewertung und Plays

**Bewertung:** Du vergibst 0 bis 5 Sterne im Metadaten-Dialog, in der Spalte **Bewertung** oder in der Player-Leiste. Ein Klick auf den bereits gesetzten Stern entfernt die Bewertung. Sie steht nur in der Datenbank von TrackTab, nie in der Musikdatei.

**Abgleich mit Rekordbox:**

- Bewertest du in TrackTab, gehen die Sterne mit **Metadaten nach Rekordbox übertragen** oder **Rekordbox Update** nach Rekordbox, nie von selbst.
- Änderst du die Sterne in Rekordbox, übernimmt TrackTab sie.
- TrackTab fragt nach, wenn sich beide Seiten geändert haben, wenn eine Bewertung in Rekordbox gelöscht wurde und wenn beim ersten Abgleich nur Rekordbox eine hat. Diese Tracks findest du im Menü „…“ am Ast **Rekordbox** unter **Bewertungen prüfen**. Bis du entscheidest, bleibt alles, wie es ist.

![Bewertungen in Rekordbox prüfen](docs/058-bewertungen-pruefen.png)

*Abweichende Bewertungen einzeln oder gesammelt entscheiden.*

**Plays:** TrackTab führt zwei Zähler getrennt. **Plays Rekordbox** ist der Zähler aus Rekordbox, TrackTab liest ihn nur. **Plays TrackTab** zählt, was du in TrackTab mindestens 30 Sekunden lang hörst. Im Metadaten-Dialog hat jede Seite eine eigene Box, mit den Plays und dem Tag, an dem der Track dort zuletzt lief. Beide Zähler gibt es auch als Spalten, dazu **Zuletzt gespielt** mit dem Datum aus dem Verlauf in Rekordbox.

In bereits gespeicherten Ansichten sind die Spalten Remixer, Label, Bewertung, Herkunft, Plays und Zuletzt gespielt zunächst ausgeblendet. Du schaltest sie über das Spalten-Symbol ein (siehe [Spalten anpassen](#spalten-anpassen)). Alle Felder gibt es auch in der Suche und als Regeln für Smart Playlists.

### Herkunft

Ganz unten im Metadaten-Dialog steht, woher ein Track stammt, zum Beispiel Beatport, iTunes, Amazon, Volumo oder SoundCloud. Das Feld ist freier Text.

Dateien aus dem iTunes Store erkennt TrackTab selbst und trägt „iTunes“ ein, sobald sie neu in die Bibliothek kommen, auch auf einem neuen Rechner. Mit welchem Apple-Konto sie gekauft wurden, spielt keine Rolle und wird nicht gespeichert. Tracks, die schon in der Bibliothek waren, ergänzt TrackTab nach dem Update einmal. Was du selbst einträgst oder leerst, bleibt so.

Bei Beatport, Beatsource, Volumo und Amazon liest TrackTab den Kaufvermerk im Kommentar, zum Beispiel „Purchased at Beatport“, „Volumo - purchased at volumo.com“ oder „Amazon.com Song ID: …“. Das gilt für MP3, AIFF, WAV und FLAC. Der Name eines Shops allein reicht nicht. Ist der Kommentar schon überschrieben, etwa von Mixed In Key, erkennt TrackTab MP3, AIFF und WAV dieser Shops an unsichtbaren Angaben, die der Shop zusätzlich in die Datei schreibt. Bei FLAC klappt das nur mit Dateien von Volumo. Bei allen anderen Shops trägst du die Herkunft von Hand ein.

Räumst du den Kommentar mit einer Regel oder dem Quick Fix auf, bleibt die Herkunft erhalten. TrackTab liest sie, sobald der Track in die Bibliothek kommt. Bei Einzelprüfungen geschieht das schon beim Öffnen der Datei, also vor jeder Änderung: Die Herkunft steht dann gleich im Metadaten-Dialog, du kannst sie dort ändern, und beim Aufnehmen kommt sie mit in die Bibliothek. Findet TrackTab in der Datei keinen Hinweis auf den Shop, bleibt das Feld leer.

Die Herkunft gilt nur für die Originaldatei. Korrigierst du die Bitrate oder konvertierst du das Format, leert TrackTab das Feld und übernimmt auch die Kaufdaten von Apple (Konto, Name, Kaufdatum) und die Amazon-Kennung nicht in die neue Datei. Tags und Cover zu ändern hat darauf keinen Einfluss. Es schlägt die Shops vor, die in deiner Bibliothek schon vorkommen, dazu einige gängige. Die Angabe steht nur in der Datenbank von TrackTab, nie in der Musikdatei, und geht nicht nach Rekordbox oder Music.app. Bei Einzelprüfungen, die du nicht aufnimmst, vergisst TrackTab sie beim Beenden. Wie viele Tracks aus welchem Shop stammen, zeigt die [Statistik](#statistik) im Reiter „Bibliothek“.

## Suchen & Ersetzen

Das Symbol neben der Suchhilfe (vor dem Album-Schalter) öffnet **Suchen & Ersetzen**. In der Player-Ansicht ist es deaktiviert. Es arbeitet auf den Tracks, die gerade in der Liste stehen: die offene Liste samt Suche und Filtern, oder nur die markierten, wenn welche markiert sind. In den Einzelprüfungen gibt es den Knopf nicht (dort gibt es [Regeln & Auffälligkeiten](#ersetzungsregeln)).

- **Suchen:** ein oder mehrere Begriffe, durch Komma getrennt, z. B. `ft, ft., feat, FEAT.`. Das **?** hinter dem Label „Suchen“ zeigt die Kurzhilfe zur Syntax als Tooltip.
  - Ohne Zeichen gilt das ganze Wort: „ft“ trifft „Artist ft X“, aber nicht „Loft“.
  - `*nervo*` sucht ein Teilstück irgendwo im Wort, `nervo*` den Wortanfang, `*mix` das Wortende.
  - `„Original Mix“` in Anführungszeichen ist eine genaue Phrase und darf Leerzeichen und Kommas enthalten.
- **Felder:** Als Chips wählst du beliebig viele aus: Titel, Künstler, Album, Albumkünstler, Komponist, Genre, Kommentar und **Eigene Tags** (in TrackTab gespeichert; in der Datei nur, wenn „Stimmung & eigene Tags in die Datei schreiben“ eingeschaltet ist), oder **Alle Felder** mit einem Klick. So lässt sich etwa nur Künstler und Albumkünstler zusammen ersetzen. TrackTab merkt sich die Auswahl bis zum Neuladen. Der Dateiname gehört nicht dazu, dafür gibt es das [automatische Umbenennen](#dateien-automatisch-umbenennen).
- **Optionen:** Zwei Schalter, beide standardmäßig aus: **Groß/klein beachten** und **Akzente beachten**. Aus heißt, „nervo“ findet „Nervo“, „NERVO“ und „Nérvo“. Weitere Optionen kommen an derselben Stelle dazu.
- **Ersetzen durch:** der neue Text, genau so geschrieben. Endet er auf ein Satzzeichen, das hinter dem Treffer schon steht, wird es nicht verdoppelt („ft“ → „feat.“ macht aus „ft. X“ „feat. X“). **Leer gelassen** entfernt der Dialog den Treffer samt einem angrenzenden Leerzeichen („Song (Original Mix) X“ → „Song X“); die Vorschau markiert die Stelle mit ∅. Bliebe ein Feld dadurch leer, wird es nicht geändert.

Die Vorschau gruppiert nach Track: Ein Track, der an mehreren Stellen geändert wird, steht einmal mit Titel und Künstler im Kopf, darunter je Feld eine Zeile mit vorher (Treffer rot) und nachher (grün). Der Kopf ist farbig hinterlegt; sein Haken (wie in der Duplikate-Liste: Kreis mit Haken, leerer Kreis, Kreis mit Strich bei halber Auswahl) wählt alle Änderungen des Tracks an oder ab, die Haken darunter einzelne Felder. Ein Klick auf die Zeile genügt. „Alle“ und „Keine“ setzen alle. Entspricht die Suche im Dialog genau einer gespeicherten Regel, bleiben Tracks außen vor, an denen diese Regel unter Auffälligkeiten ignoriert ist (die Kopfzeile nennt die Zahl). Fehlende und geschützte Dateien stehen ausgegraut in der Liste und sind nicht auswählbar, ebenso eine Änderung, nach der ein Feld leer wäre.

![Suchen & Ersetzen mit Vorschau](docs/045-suchen-ersetzen.png)

Vor dem Schreiben fragt TrackTab nach und nennt die Zahl der Dateien, die Felder und wohin abgeglichen wird. Danach stehen die neuen Werte in den Dateien und in der Bibliothek, Music.app wird abgeglichen und Rekordbox aktualisiert (vorher legt TrackTab eine Sicherung an). Läuft Rekordbox gerade, wird die Änderung vorgemerkt und über „Nach Rekordbox schreiben“ nachgeholt. Rückgängig machen lässt sich das nicht; jede Änderung steht mit altem und neuem Wert im Änderungsprotokoll. Hat sich ein Wert zwischen Vorschau und Schreiben geändert (etwa in einem zweiten Fenster), wird diese Datei übersprungen.

### Ersetzungsregeln

„Als Regel speichern“ merkt sich die aktuelle Suche samt Feldern und Optionen, „Regel laden …“ holt eine gespeicherte zurück. Unter ⚙ Einstellungen → Titel bereinigen → **Ersetzungsregeln** steht jede Regel als eine Zeile: Haken (aktiv), Suchbegriffe → Ersatz, die Felder als Kürzel (T = Titel, K = Künstler, Al = Album, AK = Albumkünstler, Ko = Komponist, G = Genre, Kom = Kommentar, Tag = Eigene Tags; der Tooltip nennt sie ausgeschrieben), die eingeschalteten Optionen und die Zahl der **Treffer** – wie viele Tracks der Bibliothek die Regel für sich allein gerade ändern würde („–“ = keiner). Bei einer gespeicherten, aktiven Regel springt ein Klick auf die Zahl zu den betroffenen Tracks unter Auffälligkeiten. Ein Klick auf die Zeile klappt den Editor auf: ein freiwilliger Titel, Suchen → Ersetzen durch, dieselben Feld- und Options-Chips wie im Dialog und bis zu drei Beispiele aus der Bibliothek mit Vorher und Nachher. Darüber stehen ein Suchfeld, die Sortierung (gespeicherte Reihenfolge, nach Treffern, A–Z) und Filter (Aktiv, Inaktiv, Mit Treffern, Ohne Treffer, Doppelt sowie je Feld). Haben mehrere Regeln dieselben Begriffe und denselben Ersatz und unterscheiden sich nur in den Feldern, erscheint ein Hinweis mit **Zusammenführen**: es bleibt eine Regel mit allen Feldern. Hat eine Regel einen **Titel**, steht er überall anstelle der Suchbegriffe, auch unter Auffälligkeiten. Alle Änderungen gelten erst nach „Regeln speichern“. Aktive Regeln wirken an drei Stellen:

![Einstellungen → Titel bereinigen: Ersetzungsregeln](docs/048-settings-ersetzungsregeln.png)

- **Auffälligkeiten:** Jede aktive Regel erscheint als **eigene Kategorie** (Bubble „Regel: ft … → feat.“, in einer eigenen Zeile hinter dem Label „Ersetzungsregeln“; „Ignorierte Auffälligkeiten“ steht an erster Stelle) mit Quick Fix, einzeln oder für alle Tracks über die Bubble. Das Auge ignoriert die Meldung für einen Track; der Quick Fix wendet eine ignorierte Regel dort nicht an. Ändert man in den Einstellungen Suchbegriff oder Ersatz einer Regel, gilt sie als neue Regel: ihre Ignorierungen verfallen, alle betroffenen Tracks erscheinen wieder. Beim Löschen einer Regel werden ihre Ignorierungen mitgelöscht. An-/Abschalten, Felder und Optionen ändern daran nichts.
- **Tags-Dialog:** Unter dem betroffenen Feld erscheint „Vorschlag übernehmen“ mit dem Wert nach allen Regeln, auch während du tippst. Der Tooltip nennt die Regel.
- **Einzelprüfungen:** „Regeln & Auffälligkeiten“ (vor „In die Bibliothek aufnehmen“) zeigt für die ausgewählten Dateien eine Vorschau mit allen Regeltreffern und den beim Import geprüften [Auffälligkeiten](#auffälligkeiten-metadaten-probleme) und benennt die Dateien auf Wunsch danach automatisch um.

#### Standardregeln

Vier Regeln sind schon dabei. Sie verhalten sich wie deine eigenen: Titel oder Begriffe ändern, Felder wählen, abschalten oder löschen. „Standardregeln wiederherstellen“ setzt sie zurück und ergänzt gelöschte, deine eigenen bleiben.

| Regel | Wirkung |
|---|---|
| **Promo-Wörter** | entfernt „[Promo]“, „(Beatport)“, „[Free DL]“ und Ähnliches, auch im Kommentar |
| **Video- und Download-Zusätze** | entfernt „(Official Video)“, „[HD]“, „(Free Download)“, „(Out Now)“ oder „- Official Audio“ am Ende |
| **Doppelte Unterstriche** | zwei oder mehr Unterstriche werden zu „ - “ |
| **Unterstriche** | ein einzelner Unterstrich wird zum Leerzeichen; „Daft_Punk__Get_Lucky“ ergibt so „Daft Punk - Get Lucky“ |

Die ersten beiden nutzen die Option **Nur ganze Zusätze**, die auch deinen Regeln offensteht: Entfernt wird eine Klammer nur, wenn sie ganz aus Suchbegriffen besteht. „(Video Mix)“ und „(Free)“ bleiben deshalb stehen. Ohne Klammer zählt nur ein Zusatz am Ende nach „ - “ oder „ | “ aus mehreren Begriffen. „Titel - Official Video“ wird gekürzt, „Titel - Video“ bleibt.

Hattest du die früheren Wortlisten oder Schalter der Titel-Bereinigung geändert, übernimmt TrackTab sie in diese Regeln.

Die frühere Prüfung „Featuring nicht in der gewählten Schreibweise“ gibt es nicht mehr. Lege dafür eine Regel an, z. B. `ft, ft., feat, featuring` → `feat.` im Künstler.

## Auffälligkeiten (Metadaten-Probleme)

Neben der Frage „stimmt die Bitrate?" prüft TrackTab jede Datei zusätzlich auf **Metadaten-Probleme** — beschädigte oder unsauber gesetzte Tags, die zwar die Audioqualität nicht betreffen, aber z. B. beim Export als Playlist, beim Sortieren oder in anderen Programmen für Ärger sorgen können. Diese Auffälligkeiten sind eine eigene, von Korrekt/Verdächtig/Fake/Unklar **unabhängige** Kategorie: ein Track mit Verdikt „Korrekt" kann trotzdem Tag-Probleme haben, und umgekehrt.

Auslöser für diese Funktion war ein realer Fund: Ein Track hatte ein unsichtbares Zeilenumbruch-Zeichen mitten im Interpreten-Tag — dadurch wurde beim M3U8-Export aus einer Playlist-Zeile plötzlich zwei, und alle nachfolgenden Zeilen verschoben sich.

![Dialog zum Bearbeiten der Metadaten](docs/026-auffaeligkeiten.png)
*Identifizierte Auffälligkeiten lassen sich in einer extra Spalte manuell oder je nach Problem automatisch bearbeiten.*


**Gleiches Cover bei verschiedenen Alben:** Dieselbe Bilddatei steckt in Tracks von mindestens zwei verschiedenen Alben, fast immer ein falsch eingebettetes Cover. Mehrere Tracks desselben Albums mit gleichem Cover sind normal und werden nie gemeldet; Als Album gilt wie in Apple Music Albumtitel plus Albumkünstler (fehlt der, der Interpret); Sampler, die als „Compilation“ markiert sind, zählen nur nach Albumtitel. Gemeldet werden nur die Alben, die vom Rest abweichen: das Album mit den meisten Tracks zu diesem Bild gilt als das richtige (bei Gleichstand werden alle gemeldet). Tracks ohne Album-Tag zählen je Datei als eigenes Album. Zwei eigene Auffälligkeiten prüfen, ob alle Tracks eines Albums dasselbe Bild tragen: **Cover weicht vom Rest des Albums ab** (anderes Bild) und **Cover fehlt, andere Tracks des Albums haben eins** (gar kein Bild). Jeder der beiden Filter zeigt nur Alben mit seinem eigenen Befund, samt der übrigen Tracks des Albums zum Vergleich; unter „Cover weicht ab“ fehlen dabei die Tracks ohne Cover. Das Bild, das die meisten Tracks haben, gilt als richtig; der Quick Fix (Funken-Symbol) kopiert es in die übrigen Tracks. Bei Gleichstand (z. B. zwei Tracks mit verschiedenen Bildern) gibt es keinen Quick Fix: Wähle das Cover von Hand im Tags-Dialog. Für Sampler setzt du im Tags-Dialog (auch bei mehreren Tracks gleichzeitig) das Feld „Sampler“ auf „Ja“, dann zählt die Platte als ein Album, egal welche Interpreten die Tracks haben. Klickst du in der Spalte „Cover“ auf die Überschrift, stehen gleiche Bilder nebeneinander; in der Liste Auffälligkeiten mit dem Filter „Doppeltes Cover“ ist das ohne eigene Sortierung schon so. Das lässt sich nicht automatisch beheben: Mit der Bubble filterst du die Treffer, markierst sie und tauschst oder löschst das Cover im Tags-Dialog (auch für mehrere Tracks auf einmal). Bei Alben, deren Cover bewusst geteilt wird, blendest du die Tracks aus. Beim ersten Scan nach dem Update liest TrackTab die Bilder aller Dateien einmal nach (bei rund 11.000 Dateien etwa 15 Sekunden).

### Wo du sie findest

Die Liste **Auffälligkeiten** liegt in der Seitenleiste im Ordner **Prüflisten**, neben **Duplikate**. Im Kopf der Liste erscheint — genau wie bei Genre/Album/Künstler — eine Reihe **Bubbles**, eine je Fehlerart mit Anzahl betroffener Dateien:

- **Ein Klick auf eine Bubble** filtert die Tabelle auf genau diese Fehlerart.
- **Der Knopf daneben** (✨ oder ✎, siehe unten) bearbeitet **alle** Dateien mit genau diesem Fehler auf einmal.

Zusätzlich lässt sich über das Spalten-Symbol eine eigene Spalte **Auffälligkeiten** einblenden, die in jeder Liste (nicht nur in „Auffälligkeiten" selbst) pro Zeile den Klartext jedes gefundenen Problems zeigt, direkt mit den beiden Aktionsknöpfen daneben.

### Zwei Arten der Korrektur

Jedes gefundene Problem gehört zu einer von zwei Gruppen:

- **✨ Quick Fix** — eindeutig sicher behebbar, TrackTab korrigiert es auf Knopfdruck. Beim Symbol einer einzelnen Zeile geschieht das sofort und behebt alle sicher behebbaren Probleme dieser Datei. Bei mehreren Tracks (✨ an einer Bubble oder „Auffälligkeiten beheben“ in der Sammelleiste) öffnet sich zuerst eine **Vorschau** wie bei [Suchen & Ersetzen](#suchen--ersetzen): je Track jede Änderung mit Vorher und Nachher. Mit den Kreisen wählst du einzelne Änderungen oder ganze Tracks ab, „Alle“/„Keine“ schalten alles um; geschrieben wird erst mit „… beheben“. Die ✨ an einer Bubble behebt nur diese eine Auffälligkeit, die Sammelleiste alle der markierten Tracks. Ignorierte Auffälligkeiten bleiben unangetastet. Die ID3-Version wird bei jeder Tag-Änderung ohnehin mit angehoben, auch wenn du diesen Eintrag abwählst.
- **✎ Manuell bearbeiten** — erfordert eine Entscheidung, die nur du treffen kannst (z. B. welches Jahr korrekt ist). Der Knopf öffnet direkt den bekannten Tags-Dialog — bei einer einzelnen Zeile für genau diese Datei, bei einer Bubble im Sammel-Modus für alle betroffenen Dateien auf einmal.

### Die Fehlermeldungen im Einzelnen

| Auffälligkeit | Was das bedeutet | Korrektur |
|---|---|---|
| **Steuerzeichen/Zeilenumbruch im Tag** | Ein Tag-Wert (z. B. der Interpret) enthält ein unsichtbares Steuerzeichen oder einen Zeilenumbruch — sichtbar wird das erst beim Export (siehe oben) oder in manchen Fremdprogrammen. | ✨ Quick Fix |
| **Führendes/nachgestelltes Leerzeichen im Tag** | Ein Tag-Wert beginnt oder endet mit einem Leerzeichen — unsichtbar in der Tabelle, sorgt aber z. B. beim Sortieren oder Gruppieren für scheinbar doppelte Werte. | ✨ Quick Fix |
| **Nur ID3v1 vorhanden (kein ID3v2)** | Die Datei trägt nur das sehr alte, stark begrenzte ID3v1-Format (kurze Textfelder, kein Cover möglich). Moderne Programme lesen meist nur ID3v2. | ✨ Quick Fix |
| **Alter ID3v2.2-Header** | Die Datei nutzt die veraltete ID3v2.2-Variante — wird noch gelesen, aber von manchen Programmen nur eingeschränkt unterstützt. | ✨ Quick Fix |
| **Genre als unaufgelöster Zahlencode** | Das Genre-Feld enthält nur eine Zahl wie `(17)` statt Klartext — ein Überbleibsel aus der alten, festen ID3v1-Genreliste. TrackTab löst den Code automatisch in den passenden Namen auf (z. B. `(17)` → „Rock"). | ✨ Quick Fix |
| **Widersprüchliche Mehrfach-Tags** | Dasselbe Feld (z. B. Titel) ist mehrfach mit unterschiedlichem Inhalt in der Datei gespeichert — Programme können dann den falschen davon anzeigen. TrackTab führt sie auf einen Wert zusammen. | ✨ Quick Fix |
| **Tag nicht Unicode-normalisiert (NFC)** | Der Tag-Text ist technisch korrekt, aber in einer anderen Unicode-Normalform gespeichert als üblich (betrifft z. B. Umlaute) — kann beim Suchen/Sortieren zu scheinbar doppelten, eigentlich identischen Werten führen. | ✨ Quick Fix |
| **Encoding-Artefakt (falsch interpretierte Umlaute)** | Der Text sieht kaputt aus (z. B. „BjÃ¶rk" statt „Björk") — ein Zeichensatz wurde beim Taggen falsch interpretiert. TrackTab zeigt einen möglichen korrigierten Wert zur Vorschau, schreibt ihn aber nie ungefragt, da ein Fehlgriff hier eine Rateaufgabe wäre. | ✎ Manuell |
| **Unausgeglichene Klammer im Titel** | Der Titel enthält eine öffnende ohne passende schließende Klammer (oder umgekehrt) — meist ein abgeschnittener Titel wie „Song (Radio Edi". | ✎ Manuell |
| **Tags entsprechen dem rohen Dateinamen (nie editiert?)** | Interpret UND Titel sind identisch mit dem unbearbeiteten Dateinamen — ein Hinweis, dass die Tags nie gesetzt wurden. | ✎ Manuell |
| **Unplausibles Jahr** | Das Jahr-Feld enthält einen Wert, der kein echtes Erscheinungsjahr sein kann (z. B. vor 1900 oder in der Zukunft). | ✎ Manuell |
| **Tracknummer nicht als Zahl erkennbar** | Das Tracknummer-Feld enthält keinen gültigen Wert im Format „3" oder „3/12". | ✎ Manuell |
| **Titel fehlt** / **Künstler fehlt** | Eines der beiden Pflichtfelder ist komplett leer. | ✎ Manuell |
| **Kein Cover eingebettet** | Die Datei hat kein Cover-Bild. Tipp: Im Tags-Dialog lässt sich über „Online-Vorschläge suchen" oft passendes Cover-Material automatisch finden. | ✎ Manuell |
| **Tempowechsel im Beatgrid fehlt im Titel oder steht dort nicht einheitlich** | Das Beatgrid hat einen Tempowechsel (etwa 100 → 128 BPM), und der Titel endet nicht auf genau „(100 → 128 BPM)“: Die Angabe fehlt, passt nicht zum Grid oder steht in einer anderen Schreibweise da, etwa „(128 - 80 BPM)“, „100-128 Transition“, „(DJ Rukus 100 128 Transition)“ oder „126 To 70 BPM“. Geprüft wird ein Track, sobald er einmal im DJ-Editor offen war. Quick Fix entfernt die vorhandenen Tempo-Angaben samt dem Wort „Transition“ (auch „Trans“ und Tippfehler wie „Transistion“) und hängt „(100 → 128 BPM)“ an, etwa „Need You (128-112 Transition)“ → „Need You (128 → 112 BPM)“ oder „Tall Boys 100-128 Transition (Dirty)“ → „Tall Boys (Dirty) (100 → 128 BPM)“. Das Wort fällt überall im Titel weg, aus „Epic Transition“ wird also „Epic“; im Tags-Dialog lässt sich das vor dem Speichern nachbessern. | ✨ Quick Fix |
| **Cover ungewöhnlich groß** | Das eingebettete Cover ist deutlich größer als üblich (> 2 MB) — bläht die Datei unnötig auf. Quick Fix verkleinert es auf die übliche Kantenlänge von ca. 1000 Pixeln und komprimiert es neu als JPEG; das Seitenverhältnis bleibt erhalten. | ✨ Quick Fix |
| **Cover-Bilddaten beschädigt** | Die eingebetteten Bilddaten lassen sich nicht als Bild öffnen. | ✎ Manuell |
| **Dateiendung passt nicht zum tatsächlichen Codec** | Die Datei heißt z. B. `.mp3`, enthält aber tatsächlich AAC-Audiodaten — kann bei manchen Programmen zu Wiedergabeproblemen führen. | ✎ Manuell |
| **Tonart-Schreibweise weicht von der Einstellung ab** | Die Datei trägt die Tonart in einer anderen Schreibweise als unter ⚙ Einstellungen → BPM, Tonart und Genre → Tonart gewählt (z. B. `8A` statt `1m`); die Tonart-Bubble hat einen gestrichelten Rahmen. Quick Fix schreibt die vorhandene Tonart in der gewählten Schreibweise in die Datei, der Wert selbst bleibt (wie „Tonart-Schreibweise angleichen“). | ✨ Quick Fix |
| **BPM-Feld oder Kommentar weicht vom Beatgrid ab** | Beatgrid, BPM-Feld und das Tempo im Kommentar (z. B. `8A - 128 - E7`) sollen bis auf Rundung gleich sein. Hier stimmen zwei davon überein und eines weicht ab. Geprüft werden nur Tracks mit Beatgrid und festem Tempo, keine Mixtapes. Die drei Werte stehen im Tooltip | ✨ Quick Fix (das abweichende Feld bekommt das gerundete Tempo des Beatgrids) |
| **BPM passt nicht zum Beatgrid, bitte prüfen** | Nur das Beatgrid weicht ab. Dann kann auch das Grid falsch sein, oder halbes bzw. doppeltes Tempo (87 statt 174) ist gewollt | ✎ Manuell; der Stift an der Bubble öffnet eine Vorschau, in der nichts vorausgewählt ist. Im Tags-Dialog steht das Tempo des Beatgrids als Vorschlag unter dem BPM-Feld |
| **Kommentar passt nicht zum Muster** | Eigene Gruppe „Kommentar-Feld“, zählt nicht zur Zahl der Auffälligkeiten. Siehe [Kommentar-Feld](#kommentar-feld) | ✨ Vorschau, dann gesammelt schreiben |
| **Webadresse im Tag** | Ein Tag enthält eine Webadresse (`http://…`, `www.…`, `name.com`) oder „Downloaded from …“, typisch bei Downloads, oft im Kommentar. Welche Domain-Endungen gelten, steht in der Liste **Domain-Endungen** (com, net, org, info, biz, ru, de, io, …) und lässt sich ergänzen. Quick Fix entfernt den Rest (ein Kommentar, der nur daraus besteht, wird leer). Promo-Wörter wie „[Promo]“ erledigt eine [Standardregel](#standardregeln). | ✨ Quick Fix |
| **Mehrfache Leerzeichen im Tag** | Mehrere Leerzeichen hintereinander werden zu einem (nicht im Kommentar). Unterstriche erledigen zwei [Standardregeln](#standardregeln). | ✨ Quick Fix |
| **Tracknummer steht im Titel** / **Interpret steht im Titel** | „01 - Titel“ bzw. „Interpret - Titel“ bei gesetztem Interpret-Tag. Der bereinigte Titel ist als Vorschlag hinterlegt. | ✎ Manuell |
| **Remix nicht in der gewählten Schreibweise** | Erkannt werden „Titel (X Remix)“, „Titel [X Remix]“ und „Titel - X Remix“; gemeldet wird, was von der gewählten Schreibweise (rund, eckig oder Bindestrich am Ende) abweicht. Als Remix-Angabe gilt ein Zusatz, der mit einem Wort der Liste **Wörter, die eine Remix-Angabe kennzeichnen** endet (remix, mix, edit, bootleg, rework, vip, dub, version; ergänzbar). Geprüft wird nur der Titel. | ✎ Manuell |
| **Regel: … → …** | Ein Feld ändert sich, wenn man eine aktive [Ersetzungsregel](#ersetzungsregeln) anwendet, z. B. „ft.“ statt „feat.“ im Künstler. Jede Regel hat ihre eigene Kategorie. | ✨ Quick Fix |
| **Titel/Album: Groß-/Kleinschreibung weicht vom Ziel ab** | Standardmäßig aus (kann Absicht sein). Ziel: jedes Wort groß („Get Lucky“), nur das erste Wort groß, GROSSBUCHSTABEN oder kleinbuchstaben. Bei den ersten beiden werden nur komplett groß oder komplett klein geschriebene Werte gemeldet, bei den letzten beiden jede Abweichung. | ✎ Manuell |
| **Anführungszeichen/Apostrophe weichen von der gewählten Form ab** | „Gerade“ meint die einfachen Zeichen `'` und `"`, „typografisch“ die gebogenen (’ ‘ “ ”). Gewählt wird die Zielform; Standard ist gerade, die Prüfung ist standardmäßig aus. | ✎ Manuell |

Die Prüfungen der Titel (Webadressen, Leerzeichen, Tracknummer, Remix, Groß-/Kleinschreibung, Anführungszeichen) lassen sich unter ⚙ Einstellungen → Titel bereinigen → **Weitere Titel-Prüfungen** einzeln abschalten; dort stehen auch die Wortlisten und die Ziel-Schreibweisen. Nach einer Änderung prüft TrackTab die Auffälligkeiten von selbst im Hintergrund neu.

Im Tags-Dialog erscheint unter Titel, Interpret und Album ein Knopf **Vorschlag übernehmen**, der den vollständig bereinigten Wert (alle Regeln zusammen) ins Feld setzt. Aktive [Ersetzungsregeln](#ersetzungsregeln) liefern solche Vorschläge für alle Textfelder. Der Knopf zeigt oben klein „Vorschlag übernehmen“ und darunter den neuen Wert; ist er zu lang, steht er beim Überfahren vollständig im Tooltip. Das Auge rechts im selben Kasten ignoriert den Vorschlag für diesen Track (die zugrunde liegende Auffälligkeit bzw. Regel). Alle übrigen Auffälligkeiten des Tracks, etwa „Kein Cover eingebettet“, stehen oben im Dialog unter **Auffälligkeiten** und lassen sich dort ebenfalls per Auge ignorieren.

### Erneute Prüfung

Wie beim Qualitäts-Verdikt gilt: Eine Auffälligkeit wird bei jeder Art von Analyse neu geprüft — beim regulären Scan, bei „Track neu analysieren", bei den Einzelprüfungen und nach einer Bitrate-Korrektur. Wurde nur die **Erkennung selbst** verbessert (z. B. nach einem TrackTab-Update), ohne dass sich an den Dateien etwas geändert hat, prüft TrackTab beim nächsten Start alle Dateien einmal im Hintergrund neu (siehe [Bibliothek scannen](#bibliothek-scannen)) — nur die Tags, nicht die Audiodaten.

## Konverter

Ist mindestens ein Track ausgewählt (Haupttabelle oder Einzelprüfung), erscheint in der Buttonleiste ein zusätzliches Symbol für den Konverter. Ein Popup lässt dich das Zielformat wählen:

![Konverter-Popup mit Zielformat-Auswahl](docs/011-konverter.png)

*Der Konverter mit Zielformat-Auswahl.*

- **MP3 320 kbit/s** — jeder Frame hat 320 kbit/s (wie CBR), Samplerate der Quelle (Quellen mit 88,2/96 kHz und mehr werden auf 44,1 bzw. 48 kHz gebracht, MP3 kennt nur 32/44,1/48 kHz). Mit dem mitgelieferten `lame` bleibt dabei auch der Frequenzbereich über 20 kHz erhalten, ein normales 320er-CBR schneidet dort ab. Fehlt `lame`, kodiert TrackTab über ffmpeg (Lowpass bei etwa 20 kHz). In der Spektralanalyse hat eine solche Datei keine Kante und gleicht einer MP3 ohne Lowpass.
- **AAC 256 kbit/s** — als `.m4a`, mit Apples Encoder (derselbe wie in Music.app), 256 kbit/s wie die Titel aus dem iTunes Store. Erlaubt aus verlustfreien Dateien und aus verlustbehafteten ab 256 kbit/s (eine MP3 320 also ja, eine MP3 192 nicht); eine AAC ab 256 kbit/s liegt schon im Zielformat.
- **AIFF, WAV, FLAC, ALAC** — verlustfrei, Samplerate und Bittiefe der Quelle bleiben erhalten. ALAC ist zunächst ausgeblendet. FLAC kann Music.app nicht: Die Datei steht dann nur in TrackTab, ein ersetztes Original wird aus der Music-Bibliothek entfernt.

Welche Formate zur Wahl stehen, legst du unter ⚙ Einstellungen → Dateien und Kommentar → **Format konvertieren** fest. Der Dialog zeigt zu jedem Format, für wie viele der ausgewählten Dateien es passt.

Jedes Format gibt es nur in der höchsten Qualitätsstufe, und TrackTab verhindert „Hochrechnen": Eine Datei, die schon verlustbehaftet ist, lässt sich nicht in ein verlustfreies Format konvertieren, und eine MP3 mit weniger als 320 kbit/s nicht zu 320 kbit/s hochkodieren. Solche Tracks werden übersprungen, ebenso Dateien, die bereits genau im Zielformat vorliegen (nichts zu gewinnen). Am Ende zeigt ein Bericht, wie viele Dateien konvertiert und wie viele aus welchem Grund übersprungen wurden.

Tags, Tonart, Stimmung und Cover werden aus der Originaldatei übernommen (die Tonart in derselben Schreibweise wie im Original; fehlt sie dort, kommt sie aus TrackTabs Datenbank in der eingestellten Schreibweise). In der Haupttabelle wird die konvertierte Datei **immer automatisch in deine Music.app-Bibliothek aufgenommen** (außer FLAC) — unabhängig davon, ob das Original dort bereits geführt wurde oder nicht (Music.app hat keine Funktion zum „Ersetzen", ein bereits vorhandener Track wird beim Ersetzen deshalb entfernt und die konvertierte Datei neu importiert, siehe unten). In der Einzelprüfung passiert das **nicht** — dort hat TrackTab ohnehin keine Datenbankzeile und rührt Music.app nicht an.

Nach dem Konvertieren misst TrackTab BPM, Tonart sowie Genre, Stimmung und Energie der neuen Dateien im Hintergrund neu (sofern die Analysen eingerichtet sind). Was davon in die Datei geschrieben wird, richtet sich wie sonst nach ⚙ Einstellungen → BPM, Tonart und Genre.

Ein Schalter im Popup, „Originaldatei in den Papierkorb legen", bestimmt, was mit dem Original geschieht (standardmäßig an):

- **Aktiviert (Standard):** Das Original wandert nach erfolgreicher Konvertierung in den Papierkorb (nie Hard-Delete) — die neue Datei trägt denselben Namen mit neuer Endung, im selben Ordner, und ersetzt den Track in der Liste. War der Track bereits in Music.app, wird er dort zuerst entfernt (dabei können Playlist-Zugehörigkeiten in Music.app verloren gehen), dann die konvertierte Datei importiert. War er in Rekordbox bekannt, ersetzt TrackTab den Eintrag dort: Beatgrid, Phrasen und Cues werden auf das neue Format umgerechnet (Rekordbox spielt jedes Format mit einem anderen Versatz ab), Playlisten, My Tags, Bewertung und Farbe bleiben erhalten. Ist Rekordbox gerade geöffnet, wird das vorgemerkt und beim nächsten „Nach Rekordbox schreiben“ nachgeholt. Dasselbe gilt für „Bitrate korrigieren“.
- **Deaktiviert:** Das Original bleibt unangetastet liegen (Datei, Bibliothekseintrag und Music.app-Verknüpfung), die konvertierte Datei entsteht zusätzlich daneben und erscheint als eigener, neuer Eintrag in der Liste (bzw. in den Einzelprüfungen) — und wird ebenfalls neu in Music.app importiert. Rekordbox bleibt in diesem Fall unangetastet.

## Einzelprüfung von neuen Dateien (nicht in der Mediathek)

Der Bereich „Einzelprüfungen" ist zunächst ausgeblendet. Er erscheint, sobald du eine Datei über das Symbol „Datei öffnen" in der Kopfzeile hinzufügst oder eine Datei auf die Seite ziehst, und verschwindet wieder mit „Liste leeren".

Für eine Datei, die noch nicht in der Bibliothek liegt, gibt es zwei unterschiedliche Wege — beide landen **nicht** in der Datenbank und beeinflussen weder Statistik noch Export, unterscheiden sich aber deutlich im Funktionsumfang:

- **Drag & Drop** — ziehst du eine Audiodatei auf die Seite, wird sie sofort gemessen und angezeigt: eine reine Schnellanalyse. In der Zeile stehen dafür nur eingeschränkte Aktionen zur Verfügung (Abspielen, Löschen, Shop-Suche).
- **„Dateien öffnen"** — das Symbol „Datei öffnen" in der Kopfzeile (bzw. der Button im Bereich Einzelprüfungen) öffnet einen Auswahl-Dialog. Dort wählst du Dateien, ganze Ordner oder beides zusammen; Ordner werden samt Unterordnern durchsucht. Bei mehr als 100 Dateien fragt TrackTab vorher nach, mehr als 2.000 auf einmal gehen nicht. Jeder Track erscheint in der Liste, sobald er gemessen ist; mit „Abbrechen“ in der Meldung hörst du früher auf, das bis dahin Gemessene bleibt stehen. Nur auf diesem Weg erhältst du den vollen Funktionsumfang: Metadaten bearbeiten, neu messen, konvertieren, automatisch umbenennen und den Track anschließend [in die Bibliothek aufnehmen](#in-die-bibliothek-aufnehmen).

Vor „In die Bibliothek aufnehmen“ steht der Knopf **Regeln & Auffälligkeiten**. Er prüft die ausgewählten Dateien mit den aktiven [Ersetzungsregeln](#ersetzungsregeln) und den [Auffälligkeiten](#auffälligkeiten-metadaten-probleme), die vor dem Import Sinn ergeben: alle automatisch behebbaren (Steuerzeichen, Leerzeichen, Unicode, doppelte Tags, Genre-Code, ID3-Version, Webadressen, mehrfache Leerzeichen, Tonart-Schreibweise) und die unter ⚙ Einstellungen → Titel bereinigen → Weitere Titel-Prüfungen eingeschalteten (Tracknummer oder Interpret im Titel, Remix-Schreibweise, Groß-/Kleinschreibung, Anführungszeichen). Die Vorschau zeigt jede Änderung mit Vorher und Nachher, einzeln abwählbar; mit dem Haken „Dateien danach automatisch umbenennen“ werden sie anschließend nach dem Muster aus den Einstellungen umbenannt. Was nur von Hand zu beheben ist (z. B. „Künstler fehlt“, falsche Umlaute) und alle Cover-Prüfungen kommen erst in der Bibliothek dran. Dieselben Auffälligkeiten zeigt die Spalte „Auffälligkeiten“ der Einzelprüfung, und im Tags-Dialog steht unter dem betroffenen Feld „Vorschlag übernehmen“ mit dem bereinigten Wert (der Tooltip nennt den Grund).

**Schon in der Bibliothek?** Jede geöffnete Datei wird gleich mit der Bibliothek verglichen, nach denselben Regeln wie die Liste [Duplikate](#die-seitenleiste). Gibt es dort schon eine Kopie, bekommt die Zeile einen lila Rahmen mit dem Etikett **Bereits in Bibliothek** (gleicher Ton) bzw. **Bereits in Bibliothek?** (nur Interpret, Titel und Länge passen). Der Hinweis beim Überfahren des Etiketts nennt die Treffer mit Format und Bitrate. Ein Klick zeigt sie in der Bibliothek. Nach dem Bearbeiten der Tags oder einem erneuten Messen wird neu verglichen.

![Einzelprüfung über „Dateien öffnen" mit vollem Funktionsumfang](docs/017-einzelpruefung.png)

*Über „Dateien öffnen" hinzugefügt: voller Funktionsumfang.*

Der Unterschied auf einen Blick — dieselbe Datei einmal per Drag & Drop (eingeschränkte Aktionen), einmal über „Dateien öffnen" (volle Aktionsleiste):

![Vergleich Drag & Drop vs. „Dateien öffnen"](docs/019-einzelpruefung-drag-and-drop-vs-datei-oeffnen.png)

*Drag & Drop (unten) im Vergleich zu „Dateien öffnen" (oben).*

### In die Bibliothek aufnehmen

„In die Bibliothek aufnehmen“ kopiert die ausgewählten Dateien in den Ordner **TrackTab** in deinem Bibliotheksordner (bei mehreren in den obersten der Liste in den Einstellungen). TrackTab legt ihn beim ersten Mal an. Die Originale bleiben, wo sie sind.

- **Mit Music.app:** Was Music.app abspielen kann, gibt TrackTab dorthin weiter. Music.app legt die Datei in seinem Medienordner ab und sortiert sie nach Interpret und Album. TrackTab übernimmt den neuen Speicherort und legt seine Zwischenkopie in den Papierkorb.
- **FLAC:** Music.app unterstützt das Format nicht. Die Datei bleibt im Ordner „TrackTab“ und lässt sich in TrackTab und Rekordbox normal verwenden. In eine Playlist von Music.app kommt sie nicht; bei verknüpften Playlisten lässt TrackTab sie dort aus.
- **Ohne Music.app:** Alle Dateien bleiben im Ordner „TrackTab“.

Liegt derselbe Ton schon in der Bibliothek, nimmt TrackTab die Datei nicht noch einmal auf und nennt dir den vorhandenen Track. Lehnt Music.app eine Datei ab, bleibt sie im Ordner „TrackTab“; „Details“ in der Meldung nennt den Grund.

Dateien, die du selbst in einen Bibliotheksordner legst, räumt TrackTab nicht um. Sie erscheinen wie gewohnt unter „Neue Dateien“.

## Kommentar-Feld

TrackTab schreibt Tonart, Tempo, Energie und andere Werte nach einem Muster in den Kommentar, zum Beispiel `8A - 128 - E7 - Purchased at Beatport`. Das Muster steht unter ⚙ Einstellungen → Dateien und Kommentar → **Kommentar-Feld**. Ist es leer, schreibt TrackTab keinen Kommentar.

| Platzhalter | Wert |
|---|---|
| `{key}` | Tonart in deiner Schreibweise, z. B. `8A` |
| `{bpm}` | Tempo, z. B. `128` |
| `{energy}` | Energie von TrackTab, z. B. `E7` |
| `{energy_mik}` | Energie von Mixed In Key, z. B. `Energy 7`. Sie hat eine andere Skala als `{energy}` |
| `{mood}` · `{genre}` · `{year}` | Stimmung, Genre, Erscheinungsjahr |
| `{comment}` | eigener Text, der schon im Kommentar steht |

![Einstellungen → Dateien und Kommentar: Muster für den Kommentar](docs/047-settings-kommentar.png)

- **Geschrieben wird, was da ist.** Fehlt ein Wert, entfällt er samt Trennzeichen. Kommt er später dazu, wird er ergänzt: aus `E7` wird `8A - 128 - E7`, sobald Mixed In Key Tonart und Tempo geliefert hat. TrackTab muss dafür nichts selbst messen, die Tag-Felder gehen vor.
- **Eigener Text bleibt.** Er steht dort, wo im Muster `{comment}` steht. Ohne `{comment}` lässt TrackTab Tracks mit eigenem Text unverändert. `Energy 7` aus Mixed In Key zählt nicht als eigener Text und entfällt.
- **Vorhandene Werte:** „Behalten“ lässt stehen, was im Kommentar steht, und fügt nur Fehlendes an. „Aktualisieren“ übernimmt die Werte aus den Tag-Feldern.
- **Automatisch schreiben:** nach einer Analyse, und beim Scan, wenn zu einem Eintrag von TrackTab ein Wert dazukommt. Ausgeschaltet schreibt TrackTab nur aus der Liste „Auffälligkeiten“.
- **Markierungen** wie `---` und `---MIXTAPE` bleiben unberührt, ebenso Tracks der **Genres ohne Eintrag** (Vorgabe: Mixtape). Beide Listen kannst du ändern. Aufnahmen ohne Kommentar, die länger sind als unter ⚙ Einstellungen → BPM, Tonart und Genre → „Längere Dateien überspringen“ erlaubt (Vorgabe: 10 Minuten), bleiben leer.

Unter dem Muster siehst du sofort Beispiele aus deiner Bibliothek und wie viele Tracks abweichen, auch vor dem Speichern.

**Bibliothek ergänzen:** Unter **Auffälligkeiten** steht die Gruppe „Kommentar-Feld“. Die Funken an der Bubble öffnen eine Vorschau mit altem und neuem Kommentar. Haken lassen sich einzeln entfernen, geschrieben wird erst nach einer Rückfrage. Eine Vorschau zeigt höchstens 1.000 Tracks, danach öffnest du sie für die nächsten. Sind Tracks der Liste markiert, gilt sie nur für diese. Tracks, deren BPM noch dem Beatgrid widerspricht, erscheinen erst, wenn das geklärt ist.

**Einzelner Track:** Im Tags-Dialog steht der neue Kommentar als Vorschlag unter dem Feld „Kommentare“. Ein Klick übernimmt ihn, geschrieben wird beim Speichern.

**Track ausnehmen:** Das Ignorieren-Symbol am Badge oder neben dem Vorschlag im Tags-Dialog nimmt einen Track vom Muster aus. Auch die Analysen schreiben dann keinen Kommentar mehr hinein, und das gilt auch nach einem neuen Muster. Ausgenommene Tracks findest du über die Bubble „Vom Muster ausgenommen“; in den Einstellungen lassen sich alle auf einmal wieder einbeziehen.

Schreibt Mixed In Key bei dir ebenfalls in den Kommentar, schalte das dort ab, sonst überschreiben sich beide.

## Dateien automatisch umbenennen

Frisch gekaufte Tracks kommen je nach Shop mit sehr unterschiedlichen Dateinamen — die Metadaten in der Datei sind dagegen einheitlich. Der Button „Dateien automatisch umbenennen" in den Einzelprüfungen baut daraus einen einheitlichen Namen, für alle gerade ausgewählten Zeilen auf einmal.

Das Muster legst du in den Einstellungen unter **Dateien und Kommentar → Namensmuster** fest. Vorgabe:

```
{artist}_{title}_{bpm}_{key}_{bitrate}_{year}
```

Verfügbare Platzhalter: `{artist}`, `{title}`, `{album}`, `{albumartist}`, `{composer}`, `{genre}`, `{bpm}`, `{key}`, `{bitrate}`, `{year}`, `{samplerate}`, `{track}`.

So werden die Namen gebaut:

- **Unterstrich** trennt die Kategorien, **Bindestrich** die Wörter innerhalb einer Kategorie: `daft-punk_get-lucky_116bpm_8a_320kbps_2013.mp3`
- Alles klein geschrieben, Umlaute ausgeschrieben (ä → ae), Sonderzeichen werden zu Bindestrichen.
- Ein Platzhalter ohne Wert lässt seine Kategorie **ersatzlos entfallen** — es bleibt keine Lücke zurück. Bei verlustfreien Formaten (FLAC, WAV, AIFF, ALAC) gibt es keine aussagekräftige Bitrate, dort fällt `{bitrate}` also automatisch weg: `bicep_glue_130bpm_4a_2017.flac`
- Die Tonart `{key}` liest TrackTab aus der Datei — sie steht dort, wenn Mixed In Key den Track analysiert hat.
- Existiert der Zielname schon, wird `-2`, `-3` … angehängt; die Dateiendung bleibt erhalten, der Ordner ebenfalls (es wird nichts verschoben).

Übersprungen wird:

- **Dateien, die schon in einem deiner Bibliotheksordner liegen.** Dort sind sie über ihren Pfad verknüpft (Music.app, Rekordbox, Playlisten) — ein neuer Name würde diese Verweise zerreißen. Dafür gibt es einen eigenen Weg, der sie mitzieht: siehe [Bibliothekstracks umbenennen](#bibliothekstracks-umbenennen).
- **Dateien ohne Interpret und Titel.** Ein Name aus lauter technischen Werten (`320kbps.mp3`) sagt weniger aus als der vorhandene Dateiname.
- Dateien, die bereits genau so heißen.

### Bibliothekstracks umbenennen

Auch Tracks in der Bibliotheksliste lassen sich nach demselben Muster umbenennen: im Zeilenmenü **Datei umbenennen** oder als Sammelaktion für eine Auswahl. TrackTab zieht dabei alles nach, was am Pfad hängt:

![Zeilenmenü mit „Datei umbenennen“](docs/055-datei-umbenennen.png)

- **Datenbank, Playlisten, Merklisten** — laufen mit.
- **Music.app** — der Track wird auf die neue Datei umgebogen (Playlisten und Wiedergabezähler bleiben). Lehnt Music.app das ab, wird die Umbenennung zurückgenommen. Dieses Umbiegen ist noch nicht an echtem Material geprüft — schau dir nach dem ersten Umbenennen an, ob der Track in Music.app weiter abspielbar ist. Nach einer späteren Tag-Änderung kann Music.app die Datei in seinem Medienordner wieder selbst umsortieren, wenn dort „Medienordner automatisch organisieren“ an ist.
- **Rekordbox** — der Pfad wird in der Sammlung korrigiert. Läuft Rekordbox, wird der neue Pfad nur vorgemerkt und beim nächsten „Nach Rekordbox schreiben“ (Rekordbox vorher beenden) in die Sammlung geschrieben.

Ein Fortschritts-Hinweis zeigt an, wie weit das Umbenennen ist; am Ende steht, wie viele Dateien umbenannt und wie viele aus welchem Grund übersprungen wurden. Die Zuordnung in TrackTab wird dabei sofort mitgezogen — Abspielen, Metadaten bearbeiten, neu messen und der Import funktionieren direkt weiter, ohne die Dateien erneut öffnen zu müssen.

## Statistik

Der Button „Statistik" in der Kopfzeile zeigt eine Jahres-/Monats-Auswertung: wie viele Aktionen (Korrekturen, Konvertierungen, Tag-Änderungen, Cover, Papierkorb, Umbenennungen, Rekordbox-/Music.app-Abgleich, …) in welchem Monat passiert sind, wie viel insgesamt gehört wurde, und welche Titel, Interpreten und Genres am meisten Wiedergabezeit hatten. Die meistgehörten Titel sind nach Anzahl der Wiedergaben sortiert (bei Gleichstand nach Hörzeit). Ein Jahres-Dropdown wechselt zwischen den Jahren, für die es Daten gibt; „Neu berechnen" aktualisiert die Zahlen sofort. Bei den meistgehörten Titeln legt „Playlist aus Top 50 erstellen" eine neue Playlist mit den bis zu 50 meistgehörten Titeln des gewählten Jahres an. Entsprechend legt „Playlist aus vollständig Gehörten erstellen“ bei „Am vollständigsten gehört“ eine Playlist aus den dort gelisteten Titeln an. Ganz unten listet „Aktionen im Jahr“ alles, was TrackTab geändert hat, nach Bereichen gruppiert und mit einem Ring-Diagramm; fährt man über einen Eintrag, erklärt ein Hinweis, was er bedeutet. Darunter hat jeder Bereich eine eigene Karte mit seinen Aktionen. Der Reiter „Bibliothek“ zeigt außerdem, wie viele Tracks in TrackTab sind und wie viele davon in Music.app bzw. Rekordbox stehen – die beiden nur, wenn sie in den Einstellungen ausgewählt sind. Ein Klick auf einen Balken oder ein Ringsegment zeigt die genauen Werte.

![Statistik-Dashboard](docs/013-statistik.png)

![Statistik: Reiter Bibliothek](docs/013-1-statistik-bib.png)

*Statistik, Reiter „Bibliothek“: Formate, Tag-Vollständigkeit, Jahrgänge und BPM-Verteilung.*

Der Reiter „Bibliothek" im Statistik-Fenster zeigt stattdessen eine Momentaufnahme des Bestands: Trackzahl, Spielzeit, Speicherbedarf und durchschnittliche Länge, Formate, Herkunft (siehe [Herkunft](#herkunft); Tracks ohne Eintrag stehen als „Unbekannte Herkunft“), Tag-Vollständigkeit (wie viele Tracks Cover, Genre, BPM, Tonart, Jahr und Albuminterpret haben), Jahrgänge, BPM- und Tonart-Verteilung sowie die Zugänge pro Monat und Jahr laut Music.app. Dazu kommen die Abdeckung (in Rekordbox, in Playlisten, in Merklisten, ausgeblendet, als korrekt bestätigt) und Pflegehinweise (Tag-Auffälligkeiten, Duplikat-Gruppen). Tracks ohne Hinzufüge-Datum aus Music.app fehlen bei den Zugängen und werden dort ausdrücklich genannt. Dieselben Zahlen gibt `./run.command stats` im Terminal aus.

Ein Klick auf einen Balken eines Diagramms (in beiden Reitern) zeigt die genauen Werte: Zeitraum bzw. Bereich, Anzahl und Anteil am Gesamt, bei „Aktionen pro Monat“ zusätzlich die häufigsten Aktionen des Monats. Ein zweiter Klick auf denselben Balken oder ein Klick daneben schließt den Hinweis.

Ist Rekordbox in den Einstellungen ausgewählt, wird die Historie aus Rekordbox geladen und man erhält ebenfalls eine Statistik.


![Statistik-Dashboard](docs/020-statistik-rekordbox.png)


*Das Statistik-Dashboard.*

## Genre, Album, Künstler + Korrekturvorschläge

In der Seitenleiste liegt je eine Liste für Genre, Album und Künstler — jede zeigt die komplette Bibliothek gruppiert nach dem jeweiligen Wert, mit eigener Spaltenansicht, Warteschlange und Export wie jede andere Liste. Im Kopf der Liste erscheint ein Buchstaben-Index: oben eine A–Z-Leiste (Ziffern und Sonderzeichen unter „#", Umlaute unter ihrem Grundbuchstaben; Buchstaben ohne Einträge sind grau), darunter je Buchstabe ein Abschnitt mit allen Werten als Bubbles samt Anzahl. Ein Klick auf einen Buchstaben springt direkt zum Abschnitt; ein „ausklappen"-Link darunter vergrößert den Bereich bei vielen Werten. Das Stift-Symbol an einer Bubble oder an einer Gruppenüberschrift in der Tabelle öffnet denselben Umbenennen-Dialog und benennt den Wert für ALLE betroffenen Tracks auf einmal um — geschrieben wird in die Datei-Tags selbst sowie, sofern zutreffend, in den Music.app-Import und in Rekordbox, damit alle drei Orte im Gleichschritt bleiben. Für Rekordbox merkt TrackTab die Änderung vor, übertragen wird sie mit „Nach Rekordbox schreiben …“ im Menü am Ast „Rekordbox“. Bei Album ist zusätzlich der Künstler festgelegt, damit zwei gleichnamige Alben verschiedener Künstler nie versehentlich vermischt werden.

![Dialog zum Bearbeiten der Metadaten](docs/027-genre.png)
*Alle Genres werden als Bubble angezeigt, mit der Anzahl der betroffenen Tracks. Mit Klick auf eine Bubble wird dieser als Filter für die Liste angewendet.*

Oben rechts im Listenkopf schaltet ein Umschalter wie bei Player/DJ/Bearbeiten zwischen **A–Z** (alle Werte als Bubbles), **Vorschläge** (mit der Zahl offener Vorschläge) und **Ausgeblendet** um. Die Vorschläge erscheinen an derselben Stelle wie die A–Z-Liste: automatisch erkannte, vermutlich zusammengehörige Werte (unnötiges Leerzeichen, Groß-/Kleinschreibung, möglicher Tippfehler, mögliche Variante wie Single/Remix), jeweils als Karte mit Grund. Ein Klick auf eine Karte zeigt zuerst die betroffenen Tracks in der Tabelle darunter (Vorschau, die Karte wird hervorgehoben, „Vorschau beenden“ hebt sie auf). Unter jedem Vorschlag stehen die beiden möglichen Ergebnisse als Knöpfe („Zusammenführen zu …“ mit Trackzahl, unsichtbarer Leerraum farblich hervorgehoben): Bei einer Karte ohne Vorschau schaltet der erste Klick die Vorschau ein, erst der nächste schreibt den gewählten Wert in alle betroffenen Dateien. „Ausblenden“ verschiebt einen Vorschlag nach „Ausgeblendet“ (es wird nichts geändert); dort holt „Wieder anzeigen" ihn zurück.

![Dialog zum Bearbeiten der Metadaten](docs/028-album-clean-up-vorschlaege.png)
**Vorschläge werden angezeigt und können einzeln behoben werden.**

## Tracks ausblenden

Das Augen-Symbol markiert einen Track als Fehlalarm — er verschwindet aus den Kennzahlen und dem Export. Du findest ihn in der Liste **Ausgeblendet** in der Seitenleiste und blendest ihn dort über dasselbe Symbol wieder ein; nichts geht dabei verloren, die Datei selbst wird nie angefasst.

## Gelöschte und verschobene Dateien

Löschst du eine Datei außerhalb von TrackTab, bleibt ihr Eintrag zunächst als „Datei fehlt" stehen; ein Button räumt solche Einträge auf. Fehlen auffällig viele oder ist ein ganzer Musikordner nicht erreichbar, fragt er vorher nach. Verschiebt oder benennt Music.app eine Datei nach einer Tag-Änderung eigenständig um, erkennt TrackTab das automatisch wieder und verknüpft den Eintrag neu.

**In Rekordbox fehlende Dateien:** Steht ein Track in Rekordbox, zieht TrackTab dort den neuen Pfad gleich mit. Klappt das nicht (z. B. weil Rekordbox gerade lief und der Eintrag später nicht mehr zu finden war), erscheint ein Hinweis. Beheben lässt sich das über das Menü am Ast „Rekordbox“ → „Nach Rekordbox schreiben“ → „Gelöschte/verschobene Dateien korrigieren“. Der Dialog führt in Schritten durch bis zu vier Seiten, mit „Weiter“/„Zurück“ oder per Klick auf die Schrittleiste oben (die Zahl dort nennt die ausgewählten von allen Einträgen): **Verschoben** (neuer Ort gefunden; „sicher“ über die Rekordbox-ID oder TrackTabs Protokoll, „geschätzt“ über Merkmale – geschätzte sind nicht vorab angehakt), **Doppelt in Rekordbox** (Rekordbox führt die Datei schon unter einem zweiten Eintrag; Zusammenführen hängt die Playlist-Einträge um und entfernt den fehlenden Eintrag. Je Track zeigen zwei kleine Wellenformen die Hot Cues und Memory Cues beider Einträge, du wählst, welche bleiben – bei anderem Dateiformat nur die des vorhandenen), **Mehrdeutig** (mehrere Dateien passen: jede Datei erscheint mit Wellenform, Länge, Bitrate und den Cues des Rekordbox-Eintrags darauf; sitzen die Cues auf Drops und Breaks und liegt keiner hinter dem Dateiende, ist es meist die richtige) und **Ohne Datei** (nichts gefunden; angehakte Einträge werden aus der Rekordbox-Sammlung entfernt, ihre Analyse vorher gesichert). Die letzte Seite **Übersicht** fasst zusammen, was „Übernehmen“ schreibt. Steht bei einem Eintrag „Fehlt auch in TrackTab“, zuerst in TrackTab „Auto-Relocate“ ausführen.

## Verwaiste Ordner

**⚙ Einstellungen → Bibliothek → Verwaiste Ordner** findet leere Ordner in deinen Musikordnern (z. B. Reste nach dem Löschen von Tracks in Music.app) und verschiebt sie nach Rückfrage in den Papierkorb.

![Dialog zum Bearbeiten der Metadaten](docs/029-verweiste-ordner.png)
*Verwaiste Ordner löschen.*

## Backup

Beim Beenden von TrackTab wird automatisch ein Backup deiner Analysedaten erstellt. Aufbewahrt werden die letzten 3 Backups und zusätzlich je eines pro Tag für 3 Tage, ebenso bei der Rekordbox-Datenbank, die TrackTab vor jeder Änderung sichert — so bleibt auch nach vielen Sitzungen am selben Tag ein älterer Stand erhalten. Was darüber hinausgeht, wird automatisch entfernt. Die Backups werden gepackt gespeichert und belegen nur etwa ein Fünftel des Platzes der Datenbank. Entstehen in derselben Stunde mehrere Backups, zählt nur das letzte. Über die Einstellungen lässt sich jederzeit manuell ein Backup erstellen oder ein früherer Stand wiederhergestellt werden; der aktuelle wird davor eigens gesichert. Betroffen sind nur die Analysedaten von TrackTab selbst — deine Musikdateien fasst das Backup nicht an.

**Wenn ein Bibliotheksordner nicht erreichbar ist** (externe Festplatte nicht angeschlossen), räumt ein Scan die Tracks darin nicht auf. Dasselbe gilt, wenn ungewöhnlich viele Dateien auf einmal fehlen. Die Tracks bleiben mit dem Hinweis „Datei fehlt“ stehen, die Scan-Meldung nennt ihre Anzahl. Sind sie wirklich gelöscht, entfernst du sie über den Knopf in der gelben Hinweisleiste.

**Wenn du eine Datei durch eine andere Fassung ersetzt** (gleicher Name, z. B. eine bessere Qualität im Finder darübergelegt), erkennt TrackTab das beim nächsten Scan am Audioinhalt. Genre, Stimmung, Beatgrid und Phrasen der alten Datei werden dann verworfen und beim nächsten Analyse-Lauf neu gemessen. Eine reine Tag-Änderung löst das nicht aus. Deine eigenen Bearbeitungen in der DJ-Ansicht (Cues, Grid) bleiben stehen — prüfe sie nach einem Austausch.

**Wenn das Schreiben von Tags abbricht** (Speicher voll, Absturz, Laufwerk getrennt), stellt TrackTab den vorherigen Stand der Musikdatei wieder her, notfalls beim nächsten Start.

**Fehlerprotokoll:** Unerwartete Fehler schreibt TrackTab in die Datei `errors.log` im Protokoll-Ordner (⚙ Einstellungen → Backup und Protokoll → „Log-Ordner öffnen“). Die Datei hilft, wenn etwas nicht funktioniert und du den Fehler melden möchtest.

> **Trotzdem gilt:** TrackTab kann deine Musikdateien bearbeiten, umbenennen, umkodieren oder in den Papierkorb verschieben. Sichere deine Musikbibliothek regelmäßig und unabhängig von TrackTab, damit im Zweifel immer ein früherer Stand verfügbar ist.

### Komplettes Backup

Zusätzlich zum täglichen Datenbank-Backup sichert **⚙ Einstellungen → Backup und Protokoll → Komplettes Backup** alles in einen Ordner deiner Wahl, am besten auf eine externe Festplatte. Regelmäßig geht das über Backup-Pläne, zwischendurch über ein einmaliges Backup. Die lokalen Backups von TrackTab und Rekordbox laufen unverändert weiter.

![Einstellungen → Backup und Protokoll](docs/049-settings-backup.png)

| Teil | Inhalt |
|---|---|
| `TrackTab.zip` | Datenbank mit Playlisten, Merklisten, Messwerten und DJ-Daten, Einstellungen, Protokolle, eigene Modelle. Immer dabei |
| `Rekordbox.zip` | Sammlung, Playlisten, Cues, Analysedateien und Cover (wenn eingeschaltet) |
| `Musik/` | deine Musikordner als normale Dateien (wenn eingeschaltet). Folgebackups kopieren nur Neues und Geändertes |

**Backup-Pläne**

**Plan hinzufügen …** legt fest, wohin, was, wie oft und wie viele Stände gesichert werden. Du kannst mehrere Pläne anlegen, zum Beispiel wöchentlich alles auf die eine Platte und monatlich nur TrackTab und Rekordbox auf eine andere.

![Dialog „Backup-Plan hinzufügen“](docs/043-backup-plan.png)

- **Rhythmus:** täglich, wöchentlich, alle zwei Wochen, monatlich oder nur von Hand, solange TrackTab läuft. Bei wöchentlich und alle zwei Wochen wählst du auf Wunsch einen Wochentag, dazu eine Uhrzeit, ab der gesichert wird. War TrackTab zu dem Termin nicht offen, holt es das Backup beim nächsten Mal nach, auch zu einer anderen Zeit. Danach gilt wieder dein Wochentag.
- **Nachfrage vor dem Start:** Ist ein Backup fällig, fragt TrackTab nach. Du kannst sofort sichern, um 1 Stunde, 3 Stunden oder bis morgen verschieben, oder es dieses Mal überspringen, dann ist der nächste reguläre Termin dran. Deine Antwort gilt auch, wenn du TrackTab zwischendurch beendest. Antwortest du nicht, startet das Backup nach 5 Minuten von selbst. Abbrechen kannst du es jederzeit.
- **Erstes Backup:** Bei einem neuen Plan ist es sofort fällig, TrackTab fragt kurz nach dem Speichern nach, außer bei „Nur von Hand“. **Jetzt sichern** startet sofort, mit den gespeicherten Einstellungen des Plans.
- **Letztes Backup:** Jeder Plan zeigt, wann zuletzt vollständig gesichert wurde, auch wenn die Platte gerade nicht angeschlossen ist.
- **Platte nicht angeschlossen:** TrackTab meldet ein fälliges Backup beim Start und fragt nach, sobald die Platte wieder da ist. Andere Pläne laufen weiter.
- **Ein Ordner je Plan:** Zwei Pläne können nicht in denselben Ordner sichern.
- **Stände aufbewahren:** Als Vorgabe bleiben 3 vollständige Stände, der älteste weicht dem neuen.
- **Plan löschen:** Die Backups des Plans bleiben auf der Platte.

![Nachfrage vor einem fälligen Backup](docs/060-backup-nachfrage.png)

*Vor einem fälligen Backup fragt TrackTab nach.*

**Einmaliges Backup**

**Einmaliges Backup …** legt im gewählten Ordner einen eigenen Ordner „TrackTab-Backup one-time“ mit Datum und Uhrzeit an, zum Beispiel vor einem Umzug oder zum Weglegen. Es ist jedes Mal ein ganz neues Backup, mit Musik dauert es also so lange wie beim ersten Mal. Am Ende meldet TrackTab nur den Abschluss. In der Liste der Backups steht es nicht, und deine Pläne ändern sich nicht. Konnte etwas nicht gesichert werden, nennt TrackTab den Grund, und der Ordner trägt den Zusatz „(incomplete)“. Brichst du ab, bleibt nichts zurück.

**So sieht der Sicherungsordner aus**

```text
TrackTab-Backup/<Name deines Macs>/
  2026-12-31-1900/    ein Ordner je Backup: TrackTab.zip, Rekordbox.zip, manifest.json
  Files/              deine Musikdateien, nur einmal für alle Backups
    Music/            je Musikordner ein Unterordner mit dessen Namen
    _Rekordbox/       nur Tracks aus Rekordbox, die außerhalb deiner Musikordner liegen
  Files-Archive/      in der Bibliothek gelöschte Dateien, 30 Tage lang
  music.json          welcher Musikordner wo liegt
  copied.json         was schon kopiert ist
  mac.json            zu welchem Mac der Ordner gehört
  README.txt          erklärt diesen Aufbau
```

TrackTab, Music.app und Rekordbox nutzen dieselben Dateien, deshalb liegt jeder Track nur einmal im Backup. Ohne Rekordbox fehlen `Rekordbox.zip` und `_Rekordbox`, ohne Musik `Files` und `Files-Archive`. Backups mit den früheren deutschen Namen (`Musik`, `Musik-Archiv`) bleiben lesbar, das nächste Backup mit Musik benennt sie um.

![Backup-Plan mit drei vorhandenen Backups](docs/062-backup-plaene.png)

*Ein Plan mit seinen vorhandenen Backups.*

**Für alle Backups**

- **Nur Neues wird kopiert:** Neue Dateien kommen dazu, geänderte überschreiben die bisherige Kopie, alles andere bleibt unberührt. Beim Kopieren steht neben den neuen und geänderten Dateien, wie viele unverändert sind.
- **Verlauf:** Jeder Plan listet unter „Verlauf“ seine letzten 30 Läufe mit Ergebnis und Grund, auch abgebrochene. Der Eintrag bleibt, auch wenn das Backup selbst längst durch ein neueres ersetzt ist.
- **Ergebnis bestätigen:** Wie ein Lauf ausging, steht unter dem Plan, bis du auf **OK** klickst.
- **Prüfen** liest einen Stand vollständig zurück und vergleicht Prüfsummen, bei der Musik Anzahl und Größe der Dateien. So weißt du, ob das Backup lesbar und vollständig ist. Nach jedem Backup passiert das automatisch.
- **Löschen:** Der Papierkorb neben einem vorhandenen Backup löscht es nach Rückfrage endgültig. Die Musikkopie bleibt, alle Backups nutzen sie gemeinsam.
- **Vergleichen** (mit Rekordbox) zeigt, was sich seit dem Backup in Rekordbox geändert hat: Tracks, Playlisten, Cues, Beatgrids und My Tags. Es wird nur gelesen.
- **Gelöschte Musik:** Was in der Bibliothek gelöscht wurde, wandert im Backup für 30 Tage nach `Files-Archive`. Fehlen auffällig viele Dateien auf einmal, bleibt die Musikkopie unangetastet und TrackTab fragt nach.
- **Dateien, die sich nicht lesen lassen,** meldet TrackTab und sichert den Rest. Ihre letzte Kopie im Backup bleibt liegen. Das Backup gilt dann als unvollständig, der nächste Versuch folgt am nächsten Tag.
- **Restzeit:** Beim Kopieren der Musik siehst du, wie viele Dateien fertig sind und wie lange es noch etwa dauert. Die Schätzung erscheint nach rund 10 Sekunden. In den übrigen Schritten steht, wie lange das letzte Backup gedauert hat.
- **Fortschritt unter dem Titel:** Sind die Einstellungen geschlossen, steht der Fortschritt unter dem TrackTab-Logo, auch neben einem laufenden Scan. Ein Klick darauf führt zum Backup, dort kannst du es abbrechen.
- **Browser geschlossen:** Das Backup läuft in TrackTab weiter, nicht im Browser. Öffnest du die Seite wieder, siehst du den aktuellen Stand.
- **Ruhezustand:** Während eines Backups hält TrackTab den Mac wach. Klappst du das MacBook zu, pausiert das Backup und läuft danach weiter. War die Platte inzwischen getrennt, bricht es ab, und TrackTab fragt später erneut nach.
- **Absturz oder Stromausfall:** Deine Musik und frühere vollständige Backups bleiben unberührt. Beim nächsten Start meldet TrackTab die Unterbrechung. War das Backup fällig, fragt es kurz darauf nach und kopiert nur die Musik, die noch fehlt. Ein einmaliges Backup beginnt von vorn, den Ordner mit dem Zusatz „(unfinished)“ räumt das nächste einmalige Backup am selben Ort weg.
- **Beenden:** Solange ein Backup oder eine Wiederherstellung läuft, lässt sich TrackTab nicht beenden. Warte, bis der Lauf fertig ist, oder brich ihn ab. Beim Knopf **Beenden** zeigt TrackTab dir den laufenden Vorgang gleich mit **Abbrechen**. Auch das Abmelden oder Ausschalten des Macs hält TrackTab so lange auf.
- Das Backup ist **nicht verschlüsselt**. Wer die Platte hat, kann alles lesen.

---

## Umzug auf einen neuen Mac

Gemeint ist auch ein anderes Benutzerkonto, ein anderer Musikordner oder eine neue Platte. Playlisten, Messwerte, Merklisten und DJ-Daten bleiben erhalten, nichts muss neu gemessen werden.

![Dialog „Backup einlesen und umziehen“](docs/044-umzug.png)

**Auf dem alten Mac**

1. In TrackTab unter **⚙ Einstellungen → Backup und Protokoll → Komplettes Backup** **Einmaliges Backup …** öffnen, einen Ordner auf einer externen Platte wählen, Rekordbox und Musik einschalten und **Jetzt sichern**. Sicherst du dort schon nach einem Plan mit Rekordbox und Musik, reicht bei ihm **Jetzt sichern**.
2. Rekordbox einmal beenden und wieder öffnen, damit die letzten Änderungen gespeichert sind. Dann in Rekordbox **Datei → Bibliothek → Bibliothek sichern** ausführen. Dieses Backup brauchst du, um Rekordbox auf dem neuen Mac zu füllen. Rekordbox danach beenden.
3. Den alten Mac nicht löschen, bis auf dem neuen alles geprüft ist.

**Auf dem neuen Mac**

1. Rekordbox und TrackTab installieren. Rekordbox sollte mindestens so neu sein wie auf dem alten Mac.
2. In Rekordbox **Datei → Bibliothek → Bibliothek wiederherstellen** ausführen, dann Rekordbox beenden. Dass Tracks als fehlend erscheinen, ist an dieser Stelle normal.
3. In TrackTab **⚙ Einstellungen → Backup und Protokoll → Backup einlesen / Umzug …** öffnen und den Backup-Ordner wählen. Liegen dort Backups mehrerer Macs, wähle den Ordner mit dem Namen des alten Macs. Auch eine einzelne `TrackTab.zip` oder ein Datenbank-Backup (`.db`, `.db.zst`) geht.
4. **Musikordner:** Hast du die Musik schon kopiert, wähle den neuen Ordner. Sonst kopiert TrackTab sie aus dem Backup; vorhandene Dateien überschreibt es nie.
5. **Zuordnen:** TrackTab sucht zu jedem Track die Datei, auch wenn sie umbenannt oder verschoben wurde. Unsichere Fälle entscheidest du selbst. Tracks ohne Datei bleiben mit allen Daten erhalten.
6. **Übernehmen** ersetzt die Datenbank auf diesem Mac. Der bisherige Stand wird vorher gesichert. Bis hierher lässt sich der Umzug jederzeit folgenlos abbrechen.
7. **Rekordbox prüfen**, dann **Pfade korrigieren**. Geändert werden nur die Dateipfade, vorher entsteht eine Sicherung. **Mit dem Backup vergleichen** zeigt, ob Playlisten, Cues und Beatgrids vollständig sind.
8. **Umzug abschließen.**

Solange der Umzug offen ist, sind Scan, Tag-Änderungen und der Abgleich mit Music.app und Rekordbox gesperrt. Du kannst TrackTab zwischendurch beenden und später weitermachen.

**Was TrackTab in Rekordbox vorfinden kann**

| Rekordbox ist … | Was passiert |
|---|---|
| aus dem Backup wiederhergestellt | Pfade werden korrigiert |
| noch leer | TrackTab ändert nichts und bittet, zuerst das Rekordbox-Backup einzuspielen |
| neu mit derselben Musik befüllt | Pfade stimmen schon, es gibt nichts zu korrigieren. Playlisten und Cues aus dem alten Rekordbox fehlen dann |
| eine andere Sammlung | TrackTab ändert nichts |

Getestet ist das mit Rekordbox 7.3.0 (7.3.0.0379). Bei einer anderen Version weist TrackTab darauf hin und fragt nach, bei einer älteren als im Backup schreibt es nicht. Ist das installierte Rekordbox älter als das im Backup oder wird es nicht gefunden, steht das schon bei der Auswahl des Backups.

**TrackTab-Version:** Ein Backup aus einer älteren Version lässt sich immer einlesen. Eines aus einer neueren Version lehnt TrackTab ab, bis du TrackTab aktualisiert hast, auch beim Wiederherstellen eines einzelnen Datenbank-Backups. Datenbank-Backups aus der Zeit vor Version 2.6.0 enthalten noch keine Versionsangabe und werden ohne diese Prüfung eingelesen.

---

## Grenzen

- Ein niedriger Cutoff-Wert kann auch von einem bandbegrenzten Master, einem Vinyl-Rip oder einer alten Aufnahme stammen — TrackTab liefert eine Prüfliste, kein Urteil.
- AAC-Dateien: Die Grenzen sind an Apples Encoder gemessen (Music.app/iTunes). Eine 128er-Quelle lässt sich dort nicht sicher von einer 160er unterscheiden, weil Apple den Tiefpass je nach Musik um gut 1 kHz verschiebt. Eine echte 256er-Datei von Apple hat oft gar keine harte Kante. Wurde eine laute Datei mit einem Werkzeug neu kodiert, das unterwegs auf 16 Bit wandelt (z. B. ffmpeg mit Apples Encoder, oft auch libfdk_aac), kann Übersteuerung die frühere Kante verdecken. Solche Fälle erkennt TrackTab meist nicht.
- 224 kbps und 256 kbps lassen sich nicht voneinander unterscheiden.
- Der Papierkorb lässt sich nicht aus TrackTab heraus leeren — das bleibt bewusst dem Finder überlassen.
- Die Wiedergabe im Player hängt vom Browser ab: AIFF und ALAC spielen zuverlässig nur in Safari (siehe [Unterstützte Dateiformate](#unterstützte-dateiformate)).
- Tag-Änderungen gibt TrackTab beim Speichern an Music.app weiter (Titel, Interpret, Album, Albumkünstler, Komponist, Genre, Jahr, BPM als ganze Zahl, Kommentar, Tracknummer, Sampler). Tonart und Stimmung kennt Music.app nicht. Räumt Music.app die Datei dabei in einen neuen Ordner um, zieht TrackTab den Pfad nach. Findet TrackTab einen Track in Music.app nicht, erscheint ein Hinweis, dort stehen dann weiter die alten Tags.
- Online-Metadatenvorschläge liefern selten ein BPM.
