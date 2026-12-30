<div align="center">
  <img src="docs/app-icon.png" alt="TrackTab App-Icon" width="128">
</div>

<h1 align="center">
  TrackTab — Music Library Toolkit by sgt.works
</h1>

<p align="center">
  <a href="https://github.com/sebssch/TrackTab/releases/latest"><img src="https://img.shields.io/github/v/release/sebssch/TrackTab?label=aktuelles%20Release" alt="Aktuelles Release"></a>
  <a href="https://github.com/sebssch/TrackTab/releases"><img src="https://img.shields.io/github/downloads/sebssch/TrackTab/total?label=Downloads" alt="Downloads"></a>
  <a href="readme.md"><img src="https://img.shields.io/badge/Language-English-blue" alt="English"></a>
  <a href="readme.de.md"><img src="https://img.shields.io/badge/Sprache-Deutsch-blue" alt="Deutsch"></a>
  <img src="https://komarev.com/ghpvc/?username=sebssch&repo=TrackTab&label=Aufrufe&color=blue&style=flat" alt="README-Aufrufe">
</p>

<p align="center">
  <a href="manual.de.md">Dokumentation</a> ·
  <a href="installation.de.md">Installation</a> ·
  <a href="changelog.de.md">Changelog</a>
</p>

<p align="center">
  <b>TrackTab ist eine Mac-App für deine Musikbibliothek: Qualität prüfen, Tags pflegen, Cues setzen und mit Music.app und Rekordbox abgleichen.</b>
</p>

![TrackTab startet, öffnet einen Track in der DJ-Ansicht und setzt mit Auto Cue fünf Cues](docs/tracktab-auto-cue.de.gif)

*Ein Klick auf Auto Cue: Beatgrid, Phrasen und Cues sind gesetzt.*

## Was ist TrackTab?

Wer eine Musiksammlung pflegt, wechselt oft zwischen Music.app, Tag-Editor, Analyse-Tool und Rekordbox. TrackTab bringt diese Schritte an einen Ort. Du prüfst neue Tracks, benennst sie einheitlich um, ergänzt Tags und siehst bei jedem Track, ob er schon in Music.app und Rekordbox liegt.

Music.app, Rekordbox und Mixed In Key sind optional. TrackTab funktioniert auch allein.

## Das Wichtigste in Kürze

- **Bitraten prüfen:** findet Dateien, die vermutlich nur hochgerechnet sind, und zeigt das Spektrogramm dazu
- **DJ-Ansicht mit Auto Cue:** Beatgrid, Phrasen und Cues bearbeiten oder Cues nach deinem eigenen Stil vorschlagen lassen
- **Abgleich mit Music.app und Rekordbox:** Playlisten verknüpfen, Tags übertragen, verschobene Dateien wiederfinden
- **Tags und Cover:** viele Tracks auf einmal bearbeiten, mit Online-Vorschlägen und Suchen & Ersetzen
- **Lokale Analyse:** BPM, Tonart, Genre, Stimmung und Energie, ohne Upload
- **Playlist-Generator:** baut ein Set entlang einer Energiekurve
- **Stems:** trennt Gesang und Instrumental direkt auf dem Mac
- **Backup und Umzug:** sichert TrackTab, Rekordbox und Musik, auch für den Wechsel auf einen neuen Mac

![Spektrogramm eines Tracks mit Cutoff-Linie](docs/042-pruefliste-spectrum.png)

*Bitraten prüfen: Die Datei gibt 320 kbps an, über 15,4 kHz ist aber nichts mehr.*

![Playlist-Generator mit Energiekurve](docs/037-playlist-builder-output.png)

*Playlist-Generator: ein Set entlang einer Energiekurve.*

## Für wen ist TrackTab?

- **DJs mit Rekordbox**, die Tracks vorbereiten und ihre Sammlung sauber halten wollen
- **Sammler mit eigenen Musikdateien**, die Qualität, Tags und Duplikate im Griff haben möchten

## So läuft TrackTab

TrackTab läuft lokal auf deinem Mac und öffnet sich im Browser, am besten in Safari. Alle Analysen passieren auf deinem Rechner. Internet brauchst du nur für Extras wie Online-Vorschläge, die Update-Prüfung und den einmaligen Download des Stem-Modells.

Die fertige App (Version 2.6.0) braucht einen Mac mit Apple Silicon und macOS 27. Für ältere Systeme und Intel-Macs gibt es den Weg über das Terminal, dort mit weniger Funktionen.

→ [Installation](installation.de.md) · [Schnellstart](quickstart.de.md)

---

## Funktionen

<details>
<summary><b>Neue Dateien & Bibliothek scannen</b> — neue Tracks erkennen, aufnehmen, Verschobenes wiederfinden</summary>

TrackTab bemerkt neue Audiodateien in deinen Musikordnern von selbst (Käufe aus iTunes, von Hand hineingelegte Tracks), auch solche, die dazukamen, während TrackTab geschlossen war. Ein Hinweis nennt die Anzahl; **Aufnehmen** misst nur diese Dateien (Cutoff, Lautheit, BPM & Tonart, Genre), fügt fehlende zu Music.app hinzu, sieht in Rekordbox nach und übernimmt fehlende Cover aus Music.app.

„Bibliothek scannen“ hat drei Reiter: **Neue Dateien**, **Update** (Geändertes messen, fehlende Messungen nachholen) und **Vollständig** (alles neu messen). Verschobene oder umbenannte Dateien werden dabei wiedergefunden, statt als neuer Track plus „Datei fehlt“ aufzutauchen — Playlisten, Cues, Messungen und Rekordbox-Zuordnung ziehen mit.

![Hinweis auf neue Dateien](docs/057-neue-dateien.png)

→ [Details im Handbuch](manual.de.md#bibliothek-scannen) · [Screenshot](docs/008-scan-bibliothek.png)

</details>

<details>
<summary><b>Einzelprüfung neuer Dateien</b> — Dateien prüfen, bevor sie in die Bibliothek kommen</summary>

Dateien außerhalb der Bibliothek, auch ganze Ordner, lassen sich öffnen, messen, taggen, umbenennen, konvertieren und danach in Music.app importieren. Jede geöffnete Datei wird gleich mit der Bibliothek verglichen: liegt dort schon eine Kopie, trägt die Zeile das Etikett **Bereits in Bibliothek** (gleicher Ton) bzw. **Bereits in Bibliothek?** (Interpret, Titel und Länge passen).

![Einzelprüfung geöffneter Dateien](docs/017-einzelpruefung.png)

→ [Details im Handbuch](manual.de.md#einzelprüfung-von-neuen-dateien-nicht-in-der-mediathek)

</details>

<details>
<summary><b>DJ-Ansicht</b> — Beatgrid, Rampen, Phrasen, Cues, Rekordbox-Abgleich</summary>

Eigene Ansicht für TrackTab-, Music- und Rekordbox-Listen: Hot Cues, Memory Cues, lückenlose Loops, Beatgrid (inkl. Tempowechsel und Rampen für Transition-Tracks) und Phrasen bearbeiten, ähnlich wie in Rekordbox. Tempo, Takt und Phrasen (Intro, Up/Verse, Down/Bridge, Chorus, Outro) erkennt TrackTab auch selbst, ohne Rekordbox: mit festem Tempo, mit Tempowechseln und Rampen oder automatisch, mit Rückgängig und Tastenkürzeln. Eine Vocal-Leiste zeigt, wo im Track gesungen wird (aus Rekordbox oder per eigener Acapella-Analyse). Die **Historie** nennt je Track, was wann gemessen, bearbeitet und mit Rekordbox abgeglichen wurde. Speichert in der eigenen Datenbank; Abgleich mit Rekordbox in beide Richtungen auf Knopfdruck, bei Abweichungen mit Vorschau beider Stände, vor dem Schreiben mit Rückfrage und Sicherung. Waveform-Quelle, -Farbe und Metronom-Klang sind einstellbar. Die eigene Erkennung läuft nur auf Apple-Silicon-Macs ab macOS 14; vorhandene Rekordbox-Daten haben auf Wunsch Vorrang.

![DJ-Ansicht mit Rampe](docs/030-dj-ansicht-ramp.png)

→ [Details im Handbuch](manual.de.md#dj-ansicht) · [Beatgrid & Phrasen](manual.de.md#beatgrid-und-phrasen) · [Screenshot](docs/031-dj-ansicht.png) · [Screenshot: Rekordbox schreiben](docs/034-rekordbox-schreiben.png) · [Screenshot: Einstellungen](docs/040-dj-ansicht-settings.png)

</details>

<details>
<summary><b>Konverter</b> — MP3, AAC, AIFF, WAV, FLAC und ALAC, ohne „Hochrechnen“</summary>

Wandelt ausgewählte Tracks (auch mehrere gebündelt) nach MP3 320 kbit/s CBR, AAC 256 kbit/s (Apples Encoder) oder verlustfrei nach AIFF, WAV, FLAC und ALAC (Bittiefe der Quelle bleibt erhalten). Welche Formate der Dialog anbietet, ist einstellbar. Verhindert "Hochrechnen": eine bereits verlustbehaftete Datei lässt sich nicht in ein verlustfreies Format konvertieren, eine MP3 unter 320 kbit/s nicht zu 320 kbit/s hochkodieren — solche Tracks werden übersprungen und am Ende gemeldet. Tags und Cover werden übernommen, die konvertierte Datei wird in der Haupttabelle immer automatisch zu Music.app hinzugefügt (unabhängig davon, ob das Original dort schon war — in der Einzelprüfung nicht). Ein Schalter im Popup bestimmt, ob das Original danach in den Papierkorb wandert und dabei in Music.app/Rekordbox ersetzt wird (Standard), oder ob es unangetastet liegen bleibt und die konvertierte Datei stattdessen als eigener, zusätzlicher Track zur Bibliothek hinzukommt.

<img src="docs/011-konverter.png" alt="Dialog „Format konvertieren“" width="560">

→ [Details im Handbuch](manual.de.md#konverter)

</details>

<details>
<summary><b>Metadaten bearbeiten</b> — Tags und Cover in der Datei, mit Online-Vorschlägen</summary>

Titel, Interpret, Album, Albumkünstler, Komponist, Genre, Jahr, BPM, Tonart, Kommentar und Cover lassen sich direkt in der Audiodatei bearbeiten. Die Tonart erscheint als Spalte in den Farben des Camelot-Rads (Schreibweise wählbar: Camelot, Open Key oder Notennamen).

Über einen Klick können anhand des Dateinamens passende Online-Vorschläge von iTunes, Deezer und MusicBrainz abgerufen und übernommen werden. Alternativ ist auch eine manuelle Suche möglich.

Die Änderungen werden direkt in die Datei geschrieben und anschließend mit der Music.app-Mediathek synchronisiert. Mehrere Tracks lassen sich auf einmal taggen (wie in Music.app). **Suchen & Ersetzen** ändert Begriffe in vielen Tags gleichzeitig mit Vorschau; als Ersetzungsregel gespeichert, meldet TrackTab künftige Treffer selbst. Regeln gegen Promo-Wörter, Video-Zusätze („(Official Video)“) und Unterstriche sind schon dabei.

![Tags-Dialog mit Online-Vorschlägen](docs/006-metadaten-edit.png)

![Suchen & Ersetzen mit Vorschau](docs/045-suchen-ersetzen.png)

→ [Details im Handbuch](manual.de.md#tags-bearbeiten) · [Suchen & Ersetzen](manual.de.md#suchen--ersetzen) · [Screenshot: Genre-Vorschläge](docs/027-genre-vorschlag.png)

</details>

<details>
<summary><b>Auffälligkeiten (Metadaten-Probleme)</b> — kaputte Tags finden und per Quick Fix beheben</summary>

Eigene, vom Qualitäts-Verdikt unabhängige Prüfung auf beschädigte/unsaubere Tags — z. B. Steuerzeichen im Interpreten-Feld, alte ID3-Versionen, unaufgelöste Genre-Codes, fehlendes Cover oder kaputte Umlaute. Eindeutig sichere Fälle lassen sich per „Quick Fix" auf Knopfdruck beheben (einzeln, für alle Dateien mit demselben Fehler auf einmal, oder als eigene Spalte), uneindeutige Fälle springen direkt in den Tags-Dialog.

![Liste der Auffälligkeiten](docs/026-auffaeligkeiten.png)

→ [Details im Handbuch](manual.de.md#auffälligkeiten-metadaten-probleme)

</details>

<details>
<summary><b>BPM- & Tonart-Analyse</b> — Tempo und Tonart lokal messen</summary>

Misst Tempo und Tonart direkt aus dem Audio (lokal, ohne Mixed In Key) und schreibt sie nach einstellbaren Regeln in BPM-Feld, Tonart-Feld und Kommentar. Für markierte Tracks der Bibliothek und der Einzelprüfungen, auf Wunsch automatisch für neue Einzelprüfungen. Nur auf Apple-Silicon-Macs.

→ [Details im Handbuch](manual.de.md#tonart) · [Screenshot: Einstellungen](docs/041-genre-tonart-bpm-settings.png)

</details>

<details>
<summary><b>Genre, Stimmung & Energie</b> — Stil, Stimmung und Energie lokal erkennen</summary>

Erkennt den Stil eines Tracks (400 Discogs-Stile, z. B. „Electro House 69 %“), seine Stimmung (aggressiv, fröhlich, Party, entspannt, traurig plus DJ-Stimmungen wie energiegeladen, deep, düster, melodisch) und eine Energie von 1–10 — lokal mit den [Essentia-Modellen](https://essentia.upf.edu/models.html) der MTG, ohne Upload. Genre-Vorschläge erscheinen im Tags-Dialog zum Übernehmen per Klick, Energie und Stimmung als eigene Spalten; dazu kommen eigene Tags, im selben Feld wie die Stimmungen. Auf Wunsch landen Energie (im Kommentar) sowie Stimmung und eigene Tags (Mood-Feld) auch in der Datei. Nur auf Apple-Silicon-Macs ab macOS 14; Modelle unter CC BY-NC-SA 4.0 (nicht-kommerziell).

![Genre-Vorschläge im Tags-Dialog](docs/027-genre-vorschlag.png)

→ [Details im Handbuch](manual.de.md#genre-stimmung-und-energie)

</details>

<details>
<summary><b>Auto Cue</b> — Cues automatisch setzen, gelernt aus deinen eigenen</summary>

Setzt Hot und Memory Cues eines Tracks selbst (Break 1, letzter Drop, Intro, Outro u. a.) auf Basis von Beatgrid und Phrasen. Das Modell lernt aus deinen eigenen, von Hand gesetzten Cues — du trainierst es in den Einstellungen oder importierst eines. Die Slot-Belegung (welche Stelle auf welchen Hot Cue mit welcher Farbe, auf Wunsch als Loop) legst du selbst fest. Hat ein Track schon Cues, bleiben sie, bis du den Vorschlag nach einer Vorschau übernimmst.

![Vorschau von Auto Cue](docs/056-auto-cue-vorschau.png)

→ [Details im Handbuch](manual.de.md#auto-cue) · [Screenshot: Modelle & Training](docs/032-dj-autocue-model.png) · [Screenshot: Slot-Belegung](docs/033-dj-autocue-setting.png)

</details>

<details>
<summary><b>Duplikate finden</b> — doppelte Tracks per Audio-Abgleich oder Interpret + Titel + Dauer</summary>

Identifiziert doppelte Tracks am gleichen Ton (auch wenn sich die Tags unterscheiden) oder an der Kombination aus *Interpret + Titel + Dauer* (z. B. derselbe Song einmal als MP3 und einmal als FLAC). Die beste Kopie ist zum Behalten vorgewählt.

![Liste gefundener Duplikate](docs/014-duplikate.png)

→ [Details im Handbuch](manual.de.md#die-seitenleiste)

</details>

<details>
<summary><b>Playlist-Generator</b> — Sets entlang einer Energiekurve bauen</summary>

Baut ein Set entlang einer ziehbaren Energiekurve. Dazu kommen Stimmungsregler (Düster, Deep, Groovy, Melodisch …), Übergangsregeln für BPM (±0 bis ±7, halbes/doppeltes Tempo) und Tonart (ähnliche, nur sicher passende oder Harmonic Mixing mit vereinzelten Sprüngen) sowie ein Liederpool, der wie die Suche funktioniert (z. B. `/Genre House /BPM 120-128 /Add 30d`, auch als Eingabefelder über „Erweitert“), plus Quell-Playlist. Trägst du eine Wunschzeit ein, bestimmt der Generator die Zahl der Tracks selbst. Gesperrte Slots bleiben beim Neu-Würfeln stehen; die geschätzte Set-Spielzeit steht dabei. Das Ergebnis ist eine echte Playlist (M3U-Export, Ziehen auf andere Listen). Braucht die Genre-/Stimmungsanalyse.

![Playlist-Generator: Energiekurve und Slots](docs/037-playlist-builder-output.png)

→ [Details im Handbuch](manual.de.md#playlist-generator) · [Screenshot: Einstellungen](docs/036-playlist-builder.png)

</details>

<details>
<summary><b>Globale Suche & Kategorien</b> — tippfehlertolerante Suche mit Parametern und Filtern</summary>

Durchsucht die gesamte Bibliothek mit gezielter Eingrenzung über Kategorien und Filter. Über „Erweitert“ stehen alle Suchparameter auch als Eingabefelder bereit.

![Erweiterte Suche](docs/016-2-erweiterte-suche.png)

→ [Details im Handbuch](manual.de.md#suchen-und-filtern) · [Screenshot](docs/016-suchparameter.png)

</details>

<details>
<summary><b>Smart Playlists</b> — regelbasierte Listen wie in Apple Music</summary>

Regelbasierte Listen nach dem Vorbild von Apple Music: „entspricht allen/beliebigen" Regeln über Status, Format, Cutoff, BPM, Tonart, Jahr, Lautheit, Dateigröße, Anzahl Hot/Memory Cues, Music.app- und Rekordbox-Präsenz und mehr, mit Begrenzung auf Anzahl, Spielzeit oder Speichergröße. Berechnet beim Start und beim Anklicken der Liste, mit Live-Vorschau im Regel-Editor.

![Regel-Editor einer Smart Playlist](docs/007-playlist-smart-regeln.png)

→ [Details im Handbuch](manual.de.md#smart-playlists)

</details>

<details>
<summary><b>Bitraten Analyse</b> — Fake-Transcodes per Cutoff-Analyse aufdecken</summary>

Spektrale Cutoff-Analyse (MP3, M4A, FLAC, WAV, AIFF). Diese deckt hochgerechnete/transcodierte Dateien auf. Ein Spektrogramm mit Cutoff-Linie zeigt die Grenze auf einen Klick. Analyseergebnisse sind filterbar nach **Fake**, **Verdächtig**, **Korrekt**.

Direktes Umkodieren auf die gemessene Bitrate oder manuelles Eingeben der gewünschten Bitrate möglich.

*Wichtig: Das Ergebnis ist eine Prüfliste, kein Urteil. Ein niedriger Cutoff kann auch von einem bandbegrenzten Master, einem Vinyl-Rip oder einer alten Aufnahme stammen.*

![Spektrogramm mit Cutoff-Linie](docs/042-pruefliste-spectrum.png)

→ [Details im Handbuch](manual.de.md#ist-die-bitrate-korrekt) · [Screenshot: Prüfliste](docs/002-bearbeiten-view.png) · [Screenshot: Bitrate korrigieren](docs/018-bitrate-korrigieren.png)

</details>

<details>
<summary><b>Music.app & Rekordbox abgleichen</b> — was wo liegt, Pfade und Tags im Gleichschritt</summary>

Zeigt pro Track, ob er schon in Music.app bzw. [Rekordbox](https://rekordbox.com/de/) liegt. Abgeglichen wird über das „…“-Menü des jeweiligen Asts im Seitenbaum: „Mit Music.app abgleichen“ räumt Einträge ohne Datei und doppelte Einträge auf, „Mit Rekordbox abgleichen“ liest Sammlung, Beatgrid, Phrasen und Cues (nur lesend). Benennt Music.app eine Datei nach einer Tag-Änderung um, zieht TrackTab den Pfad in TrackTab und Rekordbox nach. Geschrieben wird gesammelt über „Nach Rekordbox schreiben …“: vorgemerkte Änderungen, abweichende Metadaten und verschobene Dateien. Das geht nur bei geschlossenem Rekordbox und erst nach einem Backup seiner Datenbank.

<img src="docs/054-rekordbox-vormerkungen.png" alt="Fenster „Nach Rekordbox schreiben“ mit Vormerkungen" width="560">

→ [Rekordbox abgleichen](manual.de.md#rekordbox-abgleichen) · [Music.app abgleichen](manual.de.md#musicapp-abgleichen) · [Screenshot](docs/034-rekordbox-schreiben.png)

</details>

<details>
<summary><b>Backup & Umzug</b> — TrackTab, Rekordbox und Musik sichern, auf einen neuen Mac umziehen</summary>

Beim Beenden sichert TrackTab automatisch seine Datenbank. Das **komplette Backup** nimmt auf Wunsch auch Rekordbox und deine Musikordner mit, am besten auf eine externe Platte. Es läuft täglich, wöchentlich, alle zwei Wochen, monatlich oder von Hand, solange TrackTab geöffnet ist. Folgebackups kopieren nur neue und geänderte Musikdateien, und jedes Backup wird danach geprüft. Es ist nicht verschlüsselt.

**Neuer Mac:** TrackTab liest das Backup ein, ordnet die Tracks wieder zu und korrigiert auf Wunsch die Pfade in Rekordbox (getestet mit Rekordbox 7.3.0). Playlisten, Cues und Messwerte bleiben erhalten.

<img src="docs/062-backup-plaene.png" alt="Backup-Plan mit drei vorhandenen Backups" width="640">

→ [Details im Handbuch](manual.de.md#backup) · [Komplettes Backup](manual.de.md#komplettes-backup) · [Umzug](manual.de.md#umzug-auf-einen-neuen-mac)

</details>

<details>
<summary><b>Waveform zum Anhören</b> — farbige Wellenform mit Hot Cues</summary>

Zeigt die Waveform der Datei. Enthält Hot- und Memory-Cues aus Rekordbox (falls vorhanden), und zeigt die Waveform selbst farbig (RGB oder 3-Band, einstellbar) statt grau, wenn der Track in Rekordbox analysiert ist.

Zifferntasten **1–8** springen zu Hot Cue A–H. In Bearbeiten und Player werden Cues nur angezeigt; bearbeiten lassen sie sich in der DJ-Ansicht.

![Ausgeklappter Track mit Wellenform](docs/005-waveform.png)

→ [Details im Handbuch](manual.de.md#anhören-mit-wellenform)

</details>

<details>
<summary><b>Stems (Acapella & Instrumental)</b> — Gesang und Begleitung lokal trennen</summary>

Trennt einen Track lokal in Gesang und Begleitung (Demucs, ohne Upload). Erst nach einer Hörprobe und deiner Freigabe wird gespeichert, im Format des Originals: Tags und Cover vom Haupttrack, Titel-Zusatz und Genre „Acapella“/„Instrumental“, danach Eintrag in TrackTab, Music und — mit Beatgrid des Haupttracks — Rekordbox. Nur auf Apple-Silicon-Macs. Das Modell (Gewichte nur für wissenschaftliche/nicht-kommerzielle Nutzung) ist nicht Teil der App und wird in den Einstellungen einmalig geladen.

<img src="docs/039-stem-speichern.png" alt="Hörprobe der getrennten Stems" width="560">

→ [Details im Handbuch](manual.de.md#stems-erzeugen-acapella--instrumental) · [Screenshot: Einstellungen](docs/035-settings-stems.png) · [Screenshot: Dialog](docs/038-stem-generieren.png)

</details>

<details>
<summary><b>Dateien automatisch umbenennen</b> — einheitliche Dateinamen nach eigenem Muster</summary>

Baut aus den Metadaten einen einheitlichen Dateinamen nach frei konfigurierbarem Muster (Vorgabe `{artist}_{title}_{bpm}_{key}_{bitrate}_{year}` → `daft-punk_get-lucky_116bpm_8a_320kbps_2013.mp3`). Unterstrich trennt die Kategorien, Bindestrich die Wörter darin; ein Platzhalter ohne Wert lässt seine Kategorie ersatzlos entfallen — bei verlustfreien Formaten also die Bitrate.

Gedacht für frisch gekaufte Tracks: In den Einzelprüfungen wird nur umbenannt, was noch **nicht** in einem der Bibliotheksordner liegt. Bibliothekstracks benennst du über das Zeilenmenü oder die Sammelleiste um; TrackTab zieht dabei Music.app und Rekordbox nach. Die Zuordnung in TrackTab wird sofort mitgezogen, die Tracks bleiben also ohne Umweg weiter bearbeitbar.

→ [Details im Handbuch](manual.de.md#dateien-automatisch-umbenennen)

</details>

<details>
<summary><b>Schnellzugriff per Icon</b> — Programme und Shops je Track mit einem Klick</summary>

Schnellaktionen lassen sich in den Einstellungen individuell festlegen. Die hinterlegten Programme werden anschließend mit ihrem jeweiligen Icon bei jedem Track angezeigt:

- In [Mixed In Key](https://mixedinkey.com/) öffnen
- Im [Audio-Editor öffnen](technical_functions.de.md#im-audio-editor-öffnen) (z. B. [iZotope RX](https://www.izotope.com/products/rx-advanced), [Audacity](https://www.audacityteam.org/) )
- In der eingestellten DAW öffnen (z. B. [Logic](https://www.apple.com/de/logic-pro/), [Ableton](https://www.ableton.com/de/) – nur sichtbar, wenn konfiguriert)
- Der ausgewählte Track wird direkt auf den hinterlegten Plattformen gesucht, jede Suchseite mit ihrem Favicon als Icon. Standardmäßig stehen Beatport, SoundCloud, DJ City, Zip DJ, iTunes Store und YouTube zur Verfügung. Weitere Plattformen können jederzeit in den Einstellungen hinzugefügt werden.

→ [Details im Handbuch](manual.de.md#die-buttonleiste)

</details>

<details>
<summary><b>Playlisten & Ordner</b> — eigene Playlisten und verschachtelte Ordner</summary>

Seitenleiste mit Listen-Baum, in der Breite verstellbar und in allen Ansichten gleich. Eigene Playlisten und verschachtelte Ordner, Tracks per Drag & Drop oder über einen Auswahldialog hinein, freie Reihenfolge per Ziehen, Rückgängig/Wiederherstellen je Playlist (auch Cmd+Z), Duplizieren (auch ganze Ordner mit Inhalt) und Warteschlange. Export als **CSV** und **M3U8** aus ganzen Listen, Filterungen oder einzelnen Tracks.

→ [Details im Handbuch](manual.de.md#playlisten-und-ordner) · [Screenshot](docs/015-neue-plalist.png)

</details>

<details>
<summary><b>Status-Listen</b> — feste Listen je Prüfstatus</summary>

Für jeden Status (Korrekt, Verdächtig, Fake, Unklar, Manuell korrigiert) bringt TrackTab eine feste, schreibgeschützte Liste im Ordner „Prüflisten" mit. Innerhalb jeder beliebigen Liste lässt sich der Status zusätzlich über den Suchparameter `/Status` eingrenzen.

→ [Details im Handbuch](manual.de.md#die-seitenleiste)

</details>

<details>
<summary><b>Music.app- & Rekordbox-Playlisten</b> — im selben Baum anzeigen, bearbeiten und verknüpfen</summary>

Playlisten-Bäume aus Music.app und Rekordbox stehen im selben Baum (Ordner und Smart Playlists inklusive). Playlisten lassen sich dort anlegen, duplizieren, umbenennen, verschieben und löschen, Tracks per Drag & Drop hineinziehen — neue Rekordbox-Tracks bringen TrackTabs Beatgrid, Phrasen und Cues gleich mit. Ist Rekordbox gerade geöffnet, merkt TrackTab die meisten Änderungen vor und überträgt sie nach dem Schließen auf Knopfdruck. **Verknüpfte Playlisten** halten eine TrackTab-Liste mit je einer Playlist in Music.app und Rekordbox auf demselben Stand. Tracks ohne Datei in TrackTab (z. B. Apple-Music-Cloud-Titel) stehen an ihrer Stelle und sind gekennzeichnet.

![Playlist aus Music.app in TrackTab](docs/025-fremde-playlisten.png)

→ [Details im Handbuch](manual.de.md#fremde-playlisten) · [Screenshot](docs/021-playlisten-baum.png)

</details>

<details>
<summary><b>Merken</b> — farbige Merklisten zum Kennzeichnen</summary>

Bis zu 4 eigene Playlisten lassen sich als Merkliste markieren (z. B. „Neu kaufen“, „Im Warenkorb“, "Zu Bearbeiten") zum Kennzeichnen von Tracks. Ein Track kann gleichzeitig in mehreren Merklisten stehen – unabhängig von Status wie *Ausgeblendet* oder *Manuell korrigiert*.

→ [Details im Handbuch](manual.de.md#playlisten-merken)

</details>

<details>
<summary><b>Ansichten: Bearbeiten, Player & DJ</b> — drei Ansichten und ein Mediaplayer</summary>

Umschaltbar zwischen der vollständigen Bearbeiten-Ansicht, einer reduzierten Player-Ansicht fürs reine Anhören und der DJ-Ansicht. Der Listen-Baum bleibt in allen Ansichten vollständig bedienbar und behält seine Auswahl. Ein fixer Mediaplayer (Play/Pause, Vor/Zurück, Zufallswiedergabe, Titel-/Listen-Wiederholung, Warteschlange über die ganze Liste, per Drag & Drop sortierbar) läuft ansichtsübergreifend weiter, inklusive Wellenform-Anzeige mit Hot-Cue-Sprüngen in der Bearbeiten-Ansicht.

![Player-Ansicht](docs/001-player-view.png)

→ [Details im Handbuch](manual.de.md#ansichten-bearbeiten-player-und-dj) · [Screenshot: Warteschlange](docs/012-warteschlange.png)

</details>

<details>
<summary><b>Spaltenansichten</b> — Spalten unter eigenen Namen speichern</summary>

Sichtbare Spalten, ihre Reihenfolge und ihre Breite lassen sich unter eigenen Namen speichern und Listen, Ordnern und ganzen Ästen zuordnen — eine Liste übernimmt die Ansicht ihres Ordners, solange sie keine eigene hat. Alle übrigen nutzen den Standard ihrer Ansicht („Bearbeiten“ bzw. „Player“); eigene Standards gibt es für Prüflisten, Auffälligkeiten und Einzelprüfung.

![Spaltenmenü](docs/022-spalten-anbpassen.png)

→ [Details im Handbuch](manual.de.md#spalten-anpassen)

</details>

<details>
<summary><b>Deutsch & Englisch</b> — zwei Sprachen, automatisch oder fest</summary>

Die Oberfläche ist auf Deutsch und Englisch verfügbar. Die Sprache lässt sich in den Einstellungen unter „Darstellung und Suche" fest wählen oder auf „Automatisch" stellen – dann folgt TrackTab der Spracheinstellung deines Browsers. Ist diese weder Deutsch noch Englisch, wird Deutsch angezeigt.

→ [Details im Handbuch](manual.de.md#einstellungen)

</details>

<details>
<summary><b>Verwaiste Ordner finden & löschen</b> — leere Verzeichnisse aufräumen</summary>

Durchsucht die konfigurierten Bibliotheksordner nach leeren Verzeichnissen (zählt auch als leer, wenn nur eine `.DS_Store`-Datei vorhanden ist) und verschiebt diese nach Rückfrage in den Papierkorb.

→ [Details im Handbuch](manual.de.md#verwaiste-ordner)

</details>

<details>
<summary><b>Zugriffsschutz</b> — nur freigegebene Browser kommen an die Bibliothek</summary>

Nur Browser, die TrackTab selbst öffnet oder die du freigibst, sehen deine Bibliothek. Andere Programme und Benutzerkonten auf demselben Mac landen auf einer Sperrseite; „Zugriff anfragen“ holt dort eine Freigabe, die du in einem macOS-Fenster bestätigst.

→ [Details im Handbuch](manual.de.md#zugriff-auf-tracktab)

</details>

<details>
<summary><b>Log</b> — jede Bearbeitung protokolliert</summary>

Protokolliert jede durchgeführte Bearbeitung lückenlos in einer Log-Datei pro Tag.

</details>

<details>
<summary><b>Statistik</b> — Nutzung und Bibliothek in Zahlen</summary>

Zwei Reiter mit Karten und Ring-Diagrammen. **Nutzung:** Auswertung aus dem Log und der tatsächlichen Hörzeit — Aktionen pro Monat, Gesamt-Wiedergabezeit sowie meistgehörte Titel, Interpreten und Genres. **Bibliothek:** Bestand, Verteilung, Zugänge und wie viele Tracks auch in Music.app und Rekordbox liegen. Aus den meistgehörten Titeln lässt sich direkt eine Playlist mit den Top 50 eines Jahres erstellen.

<img src="docs/013-1-statistik-bib.png" alt="Statistik, Reiter „Bibliothek“" width="560">

→ [Details im Handbuch](manual.de.md#statistik) · [Screenshot: Nutzung](docs/013-statistik.png) · [Screenshot: Rekordbox](docs/020-statistik-rekordbox.png)

</details>

<details>
<summary><b>Aufräumen</b> — Genre, Album und Künstler vereinheitlichen</summary>

Eigene Listen für Genre, Album und Künstler in der Seitenleiste, gruppiert nach dem jeweiligen Wert, samt Bubble-Übersicht und automatischen Zusammenführungs-Vorschlägen (Leerzeichen, Groß-/Kleinschreibung, Tippfehler, Varianten). Ein Wert lässt sich für alle betroffenen Tracks auf einmal umbenennen — geschrieben wird in die Datei-Tags sowie, sofern zutreffend, in Music.app und Rekordbox, damit alle drei Orte im Gleichschritt bleiben.

![Vorschläge zum Zusammenführen von Alben](docs/028-album-clean-up-vorschlaege.png)

→ [Details im Handbuch](manual.de.md#genre-album-künstler--korrekturvorschläge)

</details>


---

## Weiterführende Dokumentation

Die Dokumentation gibt es auf Deutsch und Englisch, die technische Referenz nur auf Deutsch.

- **QuickStart** (einfacher Start bis zur ersten Playlist, danach die Messungen): [quickstart.de.md](quickstart.de.md)
- **Handbuch** (reine Bedienungsanleitung ohne technische Details): [manual.de.md](manual.de.md) · Englisch: [manual.md](manual.md)
- **Installation** (fertige App, eigener Build, Terminal): [installation.de.md](installation.de.md)
- **Technische Funktionen** (Referenz für Weiterentwicklung: Algorithmen, Formeln, Architektur): [technical_functions.de.md](technical_functions.de.md)
- **Änderungshistorie**: [changelog.de.md](changelog.de.md)
- **Aktuelles Release** (Download der `.dmg`): [GitHub Releases](https://github.com/sebssch/TrackTab/releases/latest)

## Unterstützen

Dieses Projekt hat unzählige Arbeitsstunden und jede Menge Tokens (Claude.ai) verschlungen.

Gefällt dir TrackTab? Dann würde ich mich über eine kleine Spende freuen: [paypal.me/SGabler](https://paypal.me/SGabler)

## Lizenz

GPL-3.0-oder-später — siehe [LICENSE](LICENSE) und [NOTICE.md](NOTICE.md). © 2026 Sebastian Gabler (sgt.works). Software und Modelle Dritter stehen unter eigenen Lizenzen ([THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md), Texte in [licenses/](licenses/)); die Modelle für Stem-Trennung (Demucs) und Genre/Stimmung (Essentia) sind nur nicht-kommerziell nutzbar.

Die Icons der Web-UI stammen aus dem [Lucide](https://lucide.dev/icons/)-Set (ISC-Lizenz), lokal
vendort in `app/webui/lucide-icons.js`.
