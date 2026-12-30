# Changelog

Alle nennenswerten Änderungen an TrackTab werden hier festgehalten.
Format lose angelehnt an [Keep a Changelog](https://keepachangelog.com/de/1.1.0/) (Added/Changed/Fixed).

## [2.6.0] - 2026-12-28

### Added
- Einstellungen → Shops: Die Reihenfolge der Such-Icons lässt sich festlegen, durch Ziehen am Griff vor dem Shop.
- Komplettes Backup: Sichert TrackTab, auf Wunsch auch Rekordbox und die Musikordner, in einen Ordner deiner Wahl, auch auf eine externe Platte. Backup-Pläne sichern täglich, wöchentlich, alle zwei Wochen, monatlich oder von Hand, auf Wunsch an einem festen Wochentag und ab einer bestimmten Uhrzeit, solange TrackTab läuft, auf Wunsch mehrere Platten mit eigenem Umfang und Rhythmus. Jeder Plan zeigt sein letztes Backup. „Einmaliges Backup …“ legt unabhängig davon ein ganz neues an. Jeder Stand wird nach dem Sichern geprüft; Folgebackups kopieren nur neue und geänderte Musik. Das Backup ist nicht verschlüsselt. Zu finden unter Einstellungen → Backup und Protokoll.
- Bevor ein fälliges Backup startet, fragt TrackTab nach: jetzt sichern, um eine oder drei Stunden oder bis morgen verschieben, oder dieses Mal überspringen. Ohne Antwort startet es nach 5 Minuten von selbst.
- Beim Kopieren der Musik zeigt das Backup die Zahl der Dateien und die geschätzte Restzeit, davor die Dauer des letzten Backups. Wurde ein Backup durch einen Absturz unterbrochen, meldet TrackTab das beim nächsten Start und kopiert nur, was noch fehlt.
- Ein laufendes Backup steht jetzt auch bei geschlossenen Einstellungen unter dem Titel, mit Fortschritt und Restzeit. Ein Klick darauf öffnet die Stelle zum Abbrechen.
- Komplettes Backup: Jeder Plan hat einen Verlauf mit den letzten 30 Läufen: vollständig, unvollständig, abgebrochen, gescheitert oder unterbrochen, dazu die Zahl der kopierten und unveränderten Dateien. Das Ergebnis eines Laufs bleibt stehen, bis du es mit OK bestätigst.
- Umzug auf einen neuen Mac: „Backup einlesen / Umzug …“ holt TrackTab aus einem Backup zurück, auch mit anderem Benutzerkonto oder Musikordner. TrackTab sucht zu jedem Track die Datei, auch wenn sie umbenannt oder verschoben wurde, unsichere Fälle entscheidest du. Bis zum Übernehmen ändert sich nichts. Danach lassen sich die Dateipfade in Rekordbox korrigieren. Getestet mit Rekordbox 7.3.0.
- Backups enthalten jetzt die TrackTab-Version. Stammt eines aus einer neueren Version, lehnt TrackTab es beim Einlesen und Wiederherstellen ab, statt Daten zu verlieren. Ist das installierte Rekordbox älter als das im Backup, steht das schon bei der Auswahl.
- „Mit Rekordbox vergleichen“ zeigt, was sich seit einem Backup in Rekordbox geändert hat: Tracks, Playlisten, Cues, Beatgrids und My Tags.
- Rekordbox ist geöffnet: Tracks in Playlisten ziehen sowie Playlisten anlegen, duplizieren, verschieben und umbenennen geht jetzt trotzdem. TrackTab merkt die Änderungen vor, auch über das Beenden hinaus, und überträgt sie nach dem Schließen von Rekordbox, wenn du es auslöst. Jede Vormerkung lässt sich einzeln verwerfen. Was nur bei geschlossenem Rekordbox geht, trägt ein Schloss und nennt beim Überfahren den Grund. Am Rekordbox-Ast steht solange „geöffnet“.
- Playlisten in Rekordbox und Music.app lassen sich duplizieren, in Rekordbox auch Smart Playlists und ganze Ordner („Mit Inhalt duplizieren“).
- Rekordbox: Smart Playlists lassen sich jetzt in TrackTab anlegen und ihre Regeln bearbeiten, auch wenn Rekordbox geöffnet ist (dann vorgemerkt). Der Dialog zeigt alle Regeln; was Rekordbox nicht kennt, ist gesperrt.
- Label und Remixer: Beide Felder lassen sich im Metadaten-Dialog bearbeiten, auch für mehrere Tracks, stehen in der Datei und gehen mit nach Rekordbox. Die Online-Suche liefert das Label, wenn Deezer es kennt. Vorhandene Dateien liest TrackTab nach dem Update einmal neu ein.
- Bewertung: 0 bis 5 Sterne im Metadaten-Dialog, in der Liste und in der Player-Leiste, gespeichert nur in TrackTab. Der Abgleich mit Rekordbox geht in beide Richtungen; haben sich beide Seiten geändert, fragt TrackTab nach („Bewertungen prüfen“ im Menü von Rekordbox).
- Herkunft: Neues Textfeld ganz unten im Metadaten-Dialog, woher ein Track stammt, z. B. Beatport oder iTunes, auch für mehrere Tracks auf einmal. Dateien aus dem iTunes Store erkennt TrackTab selbst, egal mit welchem Apple-Konto sie gekauft wurden. Bei Beatport, Beatsource, Volumo und Amazon liest es den Kaufvermerk im Kommentar. Hat ihn etwa Mixed In Key schon überschrieben, helfen unsichtbare Angaben, die der Shop zusätzlich in die Datei schreibt. In den Einzelprüfungen steht die Herkunft gleich nach dem Öffnen im Metadaten-Dialog, bevor Regeln oder andere Programme etwas ändern, und kommt beim Aufnehmen mit in die Bibliothek. Vorhandene Tracks ergänzt es nach dem Update einmal. Nach „Bitrate korrigieren“ oder „Format konvertieren“ ist das Feld leer, weil die Datei kein Original mehr ist. Beim Tippen erscheinen die Shops, die in der Bibliothek schon vorkommen. Gibt es auch als Spalte, in der Suche (`/Herkunft Beatport`), in der erweiterten Suche und in Smart Playlists. Die Statistik zeigt im Reiter „Bibliothek“, wie viele Tracks aus welchem Shop stammen; ohne Eintrag zählen sie als „Unbekannte Herkunft“. Steht nur in TrackTab, nie in der Datei.
- Plays: Die Zähler aus Rekordbox und TrackTab stehen getrennt, im Metadaten-Dialog in zwei Boxen mit „Zuletzt gespielt“ für jede Seite. Als Spalte, in der Suche und in Smart Playlists meint „Zuletzt gespielt“ den Verlauf in Rekordbox.
- Suche und Smart Playlists kennen Label, Remixer, Bewertung, Plays und „Zuletzt gespielt“. In bereits gespeicherten Ansichten sind die neuen Spalten zunächst ausgeblendet.
- Playlist-Generator: Unter „Wunschzeit (Min.)“ trägst du ein, wie lange das Set dauern soll. Füllen und Neu würfeln bestimmen die Slotzahl dann selbst, mit rund 10 % mehr Spielzeit zur Auswahl.
- Playlist-Generator: Neue Tonart-Stufe „Harmonic Mixing (mit Sprüngen)“. Zu den sicher passenden Tonarten kommen vereinzelt Sprünge (Energy Boost +2, Dramatischer Wechsel −5, selten Überraschung −3), vor allem bei steigender Energiekurve. Ein Hinweis in der Slot-Liste markiert sie.
- Playlist-Generator: BPM-Abstand auch ±5 und ±7.
- Ordner in TrackTab lassen sich über „Mit Inhalt duplizieren“ kopieren, samt Unterordnern, Playlisten und Tracks.
- Vorhandene komplette Backups lassen sich in den Einstellungen einzeln löschen.
- Während ein Backup oder eine Wiederherstellung läuft, lässt sich TrackTab nicht beenden, erst wenn der Lauf fertig ist oder du ihn abbrichst.
- Konverter: WAV, FLAC und ALAC als neue Zielformate, verlustfrei und nur aus verlustfreien Dateien. Unter Einstellungen → Dateien und Kommentar → „Format konvertieren“ wählst du, welche Formate der Dialog anbietet (ALAC ist zunächst aus). FLAC kommt nicht in die Music-Bibliothek, weil Music.app es nicht kann.
- Neue Musik aufnehmen geht jetzt auch ohne Music.app und mit FLAC: „In die Bibliothek aufnehmen“ in den Einzelprüfungen (bisher „In Music-Bibliothek importieren“) kopiert die Dateien in den neuen Ordner „TrackTab“ in deinem Bibliotheksordner. Ist Music.app ausgewählt, übernimmt und sortiert es die Formate, die es kann. FLAC bleibt im Ordner und steht in TrackTab und Rekordbox bereit. Was schon in der Bibliothek ist, wird nicht noch einmal aufgenommen.
- Ersetzungsregeln: Neue Option „Nur ganze Zusätze“. Sie entfernt Klammern nur, wenn sie ganz aus Suchbegriffen bestehen.
- Ersetzungsregeln können einen Titel bekommen. Er steht in der Regelliste, unter Auffälligkeiten und im Dialog; ohne Titel erscheinen wie bisher die Suchbegriffe. Auch die mitgelieferten Regeln lassen sich umbenennen.
- Terminal: `backup full [--plan NAME] [--music]` erstellt ein komplettes Backup, `backup check <Ordner>` prüft eines.
- Auffälligkeiten: TrackTab vergleicht BPM-Feld und Tempo im Kommentar mit dem Beatgrid. Weicht eines der drei ab, behebt es der Quick Fix. Steht nur das Beatgrid allein, kannst du die Tracks in einer Vorschau einzeln prüfen.
- Kommentar-Feld nach Muster: Unter Einstellungen → Dateien und Kommentar legst du fest, was TrackTab in den Kommentar schreibt, z. B. `{key} - {bpm} - {energy} - {comment}`. Fehlende Werte werden ergänzt, sobald sie da sind, eigener Text bleibt stehen. Markierungen wie `---MIXTAPE` rührt TrackTab nicht an. Unter „Auffälligkeiten“ ergänzt du die ganze Bibliothek mit Vorschau und nimmst einzelne Tracks aus. Im Metadaten-Dialog steht der neue Kommentar als Vorschlag unter dem Feld.

### Changed
- Installation aus dem Quellcode: Jedes Python-Paket wird mit einer festgehaltenen Prüfsumme verglichen. Weicht eine Datei ab, bricht die Einrichtung ab, statt ungeprüfte Versionen zu laden.
- BPM und Tonart: Vorgabe ist jetzt „Ja, nur wenn leer“. Vorhandene Werte, etwa aus Mixed In Key, bleiben beim Messen stehen. Das gilt auch für bestehende Installationen, in denen „Ja“ nie geändert wurde. Wer überschreiben möchte, stellt es unter Einstellungen → BPM, Tonart und Genre wieder auf „Ja“.
- Neue Installationen zeigen in Bearbeiten und Player Cover, Künstler und Titel vor den Messwerten, ebenso „Reihenfolge zurücksetzen“ im Spalten-Menü. Gespeicherte Spalten bleiben, wie sie sind.
- Schnellstart und Installation neu geschrieben: erst der einfache Start bis zur ersten Playlist, danach die Messungen.
- Metadaten-Dialog: Die Online-Suche klappt rechts neben den Feldern aus statt darunter, in großen Fenstern ist sie von Anfang an offen. TrackTab merkt sich deine Wahl, „Speichern“ bleibt immer unter den Feldern.
- Metadaten-Dialog: Das Cover ist größer.
- Online-Suche: Die Vorschläge sind breiter. Ein Klick auf den Text übernimmt alle Angaben, ein Klick auf das Cover oder „Nur Cover“ darunter nur das Bild.
- Smart Playlists: Hinter den Vergleichen steht jetzt das Zeichen, z. B. „ist ungleich (≠)“ oder „kleiner als (<)“. Der Regel-Dialog ist breiter.
- Einstellungen übersichtlicher: Die Erklärungen zu den Feldern stehen hinter einem ? am Namen – Überfahren zeigt sie als Tooltip, ein Klick groß in einem eigenen Fenster. Das gilt auch für die Erklärungen zu „Datenbank-Backups“ und „Änderungsprotokoll“. Die Programmauswahl (Browser, Music.app, Rekordbox usw.) steht rechts neben dem Namen. „Neue Dateien in den Ordnern erkennen“ heißt jetzt „Ordner automatisch überwachen“ und steht direkt unter den Ordnern.
- „Ordner überspringen“ ist eine Liste wie die Bibliotheksordner: Ordner lassen sich auswählen (gilt nur für genau diesen Ordner) oder per Name eintragen (gilt für jeden Ordner dieses Namens).
- Rekordbox-Playlisten: Änderungen laufen im Hintergrund, du kannst sofort weitermachen. Jede steht gleich im Baum, die Zahl neben „Rekordbox“ zeigt, wie viele noch offen sind. Beim Beenden fragt TrackTab nach, solange noch geschrieben wird.
- Tracks auf eine Rekordbox-Playlist ziehen: Tracks, die Rekordbox schon kennt, werden ohne Rückfrage nur eingetragen. Ihr Beatgrid, ihre Phrasen und Cues überträgst du über „Mit TrackTab abgleichen …“ im Menü der Playlist. Rote Meldungen heißen jetzt immer, dass ein Track nicht in der Playlist ist, mit Grund unter „Details“.
- Playlist-Generator: Die Tonart-Stufen heißen „Egal“, „Ähnliche Tonarten“ und „Nur sicher passende“ (bisher „Beliebig“, „Locker“, „Streng“). Darunter steht, welche Tonarten nach 8A erlaubt sind. Belegte Slots, Ziel, volle und halbe Zeit stehen in eigenen Boxen.
- Playlist-Generator: „Füllen“, „Neu würfeln“ und „Leeren“ stehen jetzt zwischen Energiekurve und Slots und bleiben beim Scrollen immer sichtbar. Beschriftungen stehen nicht mehr in Großbuchstaben.
- Tonart-Erkennung genauer: An 400 Tracks stimmen 72 % exakt mit Mixed In Key überein, vorher 65 %. Schon gemessene Tracks behalten ihren Wert bis zur nächsten Messung.
- „Datei fehlt“ aufräumen: Fehlen auffällig viele Dateien oder ist ein ganzer Musikordner nicht erreichbar, fragt TrackTab vorher nach.
- Update beim Scannen: Hat ein anderes Programm (z. B. Music.app) nur die Tags einer Datei geändert, übernimmt TrackTab Cutoff und Lautheit, statt sie neu zu messen. Das geht deutlich schneller, und die Messwerte bleiben auch dann erhalten, wenn ihr Schalter aus ist. „Vollständig“ misst weiterhin alles neu.
- Mit Rekordbox abgleichen: Fehlen auf einmal auffällig viele bekannte Tracks, fragt TrackTab nach, bevor es ihre Zuordnung entfernt.
- Titel-Bereinigung: Promo-Wörter, Video- und Download-Zusätze und Unterstriche sind jetzt mitgelieferte Ersetzungsregeln, die du wie eigene ergänzen, abschalten oder löschen kannst. Geänderte Wortlisten und Schalter werden übernommen. Ein einzelnes „- Video“ oder „- Audio“ am Titelende bleibt jetzt stehen.
- Stems haben immer das Format des Originals: AAC ergibt AAC, WAV ergibt WAV, FLAC ergibt FLAC, ALAC ergibt ALAC. Bisher entstand MP3 oder AIFF. Stems aus AAC-Tracks lassen sich damit auch in Rekordbox übernehmen.
- Einstellungen: Zusammengehörige Felder stehen in einer Box unter ihrem Schalter, zum Beispiel „Mindest-Cutoff“ unter „Qualitätsprüfung beim Import“. „Komplettes Backup“ ist in „Backup-Pläne“, „Backups“ und „Wiederherstellen und umziehen“ gegliedert.
- Einstellungen → BPM, Tonart und Genre: Tonart, BPM, Genre sowie Stimmung & Energie haben je einen eigenen Abschnitt mit allem, was dazugehört. Neue Einzelprüfungen lassen sich je Wert automatisch messen, zum Beispiel nur die Tonart. Deine bisherige Auswahl wird übernommen.
- Einstellungen → Darstellung: „Sprache & Schrift“, „Design“ und „Verhalten“ sind getrennte Abschnitte.
- Einstellungen neu gegliedert: 15 Seiten in den Gruppen „Allgemein“, „Musikdateien“, „DJ“, „Analyse“ und „Verbindungen“. „Bibliothek“ und „Darstellung und Suche“ sind jetzt getrennt, ebenso „Dateien und Kommentar“ und „Titel bereinigen“. Die Slot-Belegung von Auto Cue hat die eigene Seite „Cue-Belegung“, und „Messwerte“ heißt jetzt „Qualitätsprüfung“.
- Die Auswahl „In Kommentar-Feld schreiben“ ist im neuen Kommentar-Muster aufgegangen, deine Einstellung wird übernommen. „Überschreiben“ behält eigenen Text jetzt, statt ihn zu löschen, und `Energy 7` von Mixed In Key entfällt aus dem Kommentar.
- Backups brauchen weniger Platz: Von der TrackTab- und der Rekordbox-Datenbank bleiben jetzt je die letzten 3 Backups und zusätzlich je eines der letzten 3 Tage (bisher 10 und 7 Tage bzw. 3 und 5 Tage). Ältere werden beim nächsten Backup entfernt. Nur zum Lesen sichert TrackTab die Rekordbox-Datenbank höchstens einmal am Tag. Vom kompletten Backup bleiben als Vorgabe 3 Stände.
- Mitgelieferte Programme und Bibliotheken aktualisiert, darunter FFmpeg 9.1, LAME 4.1 und libsonare 2.1.0.
- TrackTab braucht deutlich weniger Arbeitsspeicher und gibt ihn nach dem Messen wieder frei. Gemessen: nach der Phrasen-Analyse von 5 Tracks 0,2 statt 1,5 GB, nach dem Aufklappen von 14 langen Mixen 0,1 statt 1,8 GB. Die Ergebnisse bleiben gleich.

### Fixed
- Sicherheit: Das ganze Tool wurde durchgesehen. Präparierte Musikdateien, Cover, Backups, Auto-Cue-Modelle und Antworten aus dem Netz können TrackTab nicht mehr anhalten, den Speicher füllen oder Einstellungen einschleusen.
- Titel oder Interpreten mit sehr vielen Leerzeichen ließen die Oberfläche hängen. Tonart-Tags wie „constructor“ brachten die Tabelle durcheinander.
- Rekordbox: Scheitert ein Schreibvorgang, nimmt TrackTab auch schon geänderte Beatgrids und Cues zurück. Die Sicherung enthält jetzt auch die Playlisten-Datei von Rekordbox.
- Umzug: Bricht das Übernehmen mittendrin ab, macht TrackTab beim nächsten Mal dort weiter.
- Datenbank-Backups: Beim Aufräumen löscht TrackTab nur noch seine automatischen Backups, nie eigene Dateien im Ordner. Von Hand erstellte heißen jetzt `TrackTab-Backup-<Zeit>.db`.
- Läuft beim Start noch eine ältere Fassung von TrackTab, bittet die App darum, sie zuerst zu beenden, statt eine zweite daneben zu öffnen.
- „Spaltenansicht …“ im Menü von TrackTab, Music, Rekordbox und den festen Listen wie „Alle“ speicherte die Auswahl nicht.
- Neue Dateien aufnehmen: Playlisten und Prüflisten zählten die neuen Tracks erst nach dem Neuladen der Seite.
- Papierkorb und doppelte Einträge entfernen: Music.app öffnet dabei keine Rückfrage mehr, die TrackTab bisher warten ließ. Antwortet Music.app nicht, sagt TrackTab das verständlich.
- Metadaten-Dialog mit mehreren Tracks: Der Papierkorb „Bei allen Tracks leeren“ neben den Feldern ist wieder da.
- Neue Dateien aufnehmen: Lehnte Music.app eine Datei ab, brach der ganze Block ab, und die übrigen fehlten in Music.app. Jetzt kommen sie an, und die Meldung nennt den Grund.
- Neue Dateien aufnehmen: Lag eine Datei lose im Medienordner von Music.app, verschob Music.app sie beim Hinzufügen, statt sie zu kopieren. TrackTab zeigte sie danach als fehlend an. Jetzt übernimmt es den neuen Ort.
- FLAC-Tracks konnten mit einer MP3 gleichen Titels in Music.app verwechselt werden. Verknüpfte Playlisten boten sie außerdem bei jedem Abgleich zum Import an. Beides ist behoben.
- Metadaten-Dialog: Wer während einer laufenden Online-Suche weiterblätterte, sah beim nächsten Track die Treffer des vorigen.
- Einstellungen: Im Hinweis zur Schreibweise der Tonart stand „undefined“ statt eines Symbols.
- Mehrfachauswahl: Der Metadaten-Dialog zeigte den Knopf zum Umbenennen, obwohl er nur für einen einzelnen Track gilt.
- Kommentar: Bei Dateien mit mehreren Kommentarfeldern las TrackTab manchmal das falsche und zeigte etwa `0` statt `---MIXTAPE`. Betroffene Tracks liest TrackTab nach dem Update einmal neu ein. Beim Speichern eines Kommentars bleiben außerdem die iTunes-Angaben zu Lautstärke und lückenloser Wiedergabe erhalten.
- Auffälligkeiten: AIFF- und WAV-Dateien blieben immer ohne Meldung, etwa bei Web-Adressen im Kommentar, doppelten Leerzeichen oder fehlendem Cover. Jetzt prüft TrackTab sie wie alle anderen Formate, und der Quick Fix behebt sie. Vorhandene Tracks prüft es nach dem Update einmal neu.
- Rekordbox: Die Liste „CUE-Analyse Wiedergabeliste“, die Rekordbox für sich selbst führt und in seinem Baum nicht zeigt, erscheint nicht mehr unter den Playlisten.
- Rekordbox: Beim Ersetzen einer Datei durch eine andere Pressung und beim Zusammenführen doppelter Einträge konnten Cues und Beatgrid um einen Schlag verschoben landen, wenn der Track stark aus Loops besteht. TrackTab misst den Versatz jetzt über den ganzen Track.
- Rekordbox: Der Sammel-Abgleich nennt jetzt den Grund, wenn sich ein Track in Rekordbox nicht lesen ließ, statt ihn nur als übersprungen zu zählen.
- Rekordbox: Bei Smart Playlists mit einem Zeitraum („zwischen“) fehlten in TrackTab die Tracks vom ersten Tag, bei „ist“ mit einem Datum alle. „Vor“ einem Datum zählte dagegen den Tag selbst mit.
- Cover: Direkt nach dem Start fehlten manche Cover, wenn viele gleichzeitig geladen wurden, obwohl sie in der Datei stehen.
- Bei sehr vielen gleichzeitigen Anfragen (mehrere Fenster, viele Cover) wurden einzelne Verbindungen abgewiesen.
- Mehrfachauswahl: Reicht der Platz nicht, verteilen sich die Aktionen gleichmäßig auf zwei Zeilen, statt dass eine einzelne Gruppe mit einer losen Trennlinie umbricht. „Auswahl aufheben“ bleibt oben rechts.
- Sicherheit: Ein manipulierter Backup-Ordner konnte beim Umzug Dateien in Systemordner des Benutzers legen (z. B. `LaunchAgents`), Programme von der Backup-Platte als Browser oder Editor eintragen und beim nächsten Backup Dateien außerhalb des Sicherungsordners verschieben. TrackTab prüft jetzt alle Angaben aus einem Backup, was nicht passt, wird ausgelassen und gemeldet.
- Datenbank-Backup: Wer beim Speichern die laufende Datenbank als Ziel wählte, verlor sie. TrackTab lehnt das jetzt ab. Scheitert ein Export, bleibt die vorhandene Datei erhalten.
- Datenbank wiederherstellen: Beschädigte Backups fallen vorher auf. Bricht das Einspielen ab, gilt weiter der alte Stand, und gleichzeitige Änderungen gehen nicht mehr still verloren. Im Terminal geht es nur noch, wenn TrackTab beendet ist.
- Bitrate korrigieren: Ließen sich die Tags einer Datei nicht lesen, entstand eine neue Datei ohne Tags und Cue-Punkte. Jetzt bricht TrackTab ab, die Datei bleibt unverändert.
- Konverter: Ließen sich die Tags einer Datei nicht lesen, fehlten der neuen Datei ohne Meldung Tags, Cover und Cue-Punkte. Jetzt bricht die Konvertierung mit einer Meldung ab, das Original bleibt.
- Komplettes Backup: Ältere Stände löscht TrackTab erst, wenn der neue sicher auf der Platte liegt. Bisher konnte ein Stromausfall oder zu frühes Abziehen beide kosten.
- Komplettes Backup: Auf Laufwerken, die das Änderungsdatum der Dateien nicht behalten (manche Netzlaufwerke), kopierte jedes Backup die ganze Musik neu. TrackTab merkt sich jetzt selbst, was schon kopiert ist, kopiert nur Neues und überschreibt Geändertes. Lässt sich die vorhandene Kopie nicht lesen, bricht es mit einer Meldung ab, statt alles neu zu kopieren.
- Komplettes Backup: Ordner und Dateien im Backup heißen jetzt einheitlich englisch (`Files`, `Files-Archive`, `music.json`), eine `README.txt` erklärt den Aufbau. Vorhandene Backups benennt das nächste Backup mit Musik um, neu kopiert wird dabei nichts.

## [2.5.0] - 2026-12-24

### Added
- Startbildschirm: Beim Öffnen der App erscheint das animierte TrackTab-Logo. Die Animation läuft immer einmal ganz durch; dauert das Laden länger, wechseln die Reiter und die Wellenform pegelt, bis die Bibliothek bereit ist. Beim Neuladen der Seite erscheint er nicht, mit „Bewegung reduzieren“ (macOS) steht das Logo still.
- Zugriffsschutz: Nur noch Browser, die TrackTab selbst öffnet oder die du freigibst, kommen an deine Bibliothek. Andere Programme und Benutzerkonten auf demselben Mac sehen eine Sperrseite. Dort lässt sich mit „Zugriff anfragen“ eine Freigabe holen, bestätigt wird sie in einem macOS-Fenster mit Vergleichszahl. **Nach dem Update braucht ein bereits offener Browser oder die Dock-App einmalig diese Freigabe.**
- Schutz beim Tag-Schreiben: Vor jeder Änderung an Tags oder Cover hält TrackTab den alten Stand der Datei fest. Bricht das Schreiben ab (voller Speicher, Absturz, Laufwerk getrennt), wird er zurückgespielt, notfalls beim nächsten Start. Ohne zusätzlichen Platzbedarf auf APFS-Laufwerken.
- Auto Cue: Hat ein Track schon Cues, ersetzt Auto Cue sie nicht mehr sofort. Im DJ-Editor siehst du zuerst eine Vorschau („Vorschau Auto Cue“ / „Vorschau bestehende Cues“) und übernimmst oder verwirfst sie. Bei mehreren Tracks entsteht für jeden Track mit Cues ein Vorschlag, in der DJ-Liste am Etikett „Auto-Cue-Vorschlag“ zu erkennen; Tracks ohne Cues bekommen sie weiterhin direkt.
- Auto Cue: Jeder Slot lässt sich als Loop setzen (4, 8, 16, 32 oder 64 Schläge). Reicht der Platz bis zum Trackende nicht, wird der Loop kürzer. Ein Memory-Loop je Track kann „Automatisch aktiv“ sein und startet dann beim Abspielen von selbst (in Rekordbox „Active Loop“).
- Auto Cue: Automatische Memory Cues sitzen jetzt dort, wo sich die Musik ändert (Bass, Drums oder Melodie setzen ein oder aus, eine Phrase beginnt), statt stumpf in der Mitte eines Bereichs. Sie bleiben im 32-Beat-Raster, die letzten 32 Beats vor dem Ende bleiben frei.
- Auto Cue: Folgt auf die erkannte Outro-Stelle noch ein Drop, liegt das Outro erst dahinter, am Ende des Tracks.
- Auto Cue, Slot-Belegung: Bei Regeln steht jetzt „vor (-)“ und „nach (+)“. Die Abstände 256 und 512 Schläge sind entfallen, ebenso die doppelten Stellen „Erster Schlag“ (gleich Intro), „32 Schläge vor Drop 1“ und „Build (32 Schläge vor Drop 2)“ samt eigener Sicherheit: Die Regel „32 Schläge vor“ setzt dasselbe. Gespeicherte Belegungen setzen ihre Cues weiter an dieselben Stellen.
- Auto Cue, Slot-Belegung: „Drop 2“ heißt jetzt „Letzter Drop“, denn der kann auch der einzige oder dritte sein. „Build 1“ und „Build 2“ sind entfallen, weil Auto Cue sie in vielen Tracks nicht fand. Gespeicherte Regeln darauf zählen jetzt ab 32 Schlägen vor dem Drop.
- Auto Cue: Bekommt ein Track ohne Cues neue, nennt die Meldung im DJ-Editor, welche fehlen und warum (Stelle nicht erkannt, zu unsicher, kein Platz). Jeder Lauf steht zusätzlich in der Datei `autocue.log` im Protokoll-Ordner.
- Auto Cue, Training: Letzter Drop und Break 1 sind nicht mehr Pflicht. Es genügt eine beliebige Stelle auf einem Hot Cue, zum Beispiel nur Break 1 und Drop 1. Nicht belegte Stellen schätzt Auto Cue, und die Einstellungen zeigen je Stelle, ob sie gelernt wird. Mit letztem Drop und Break 1 trifft es weiterhin am besten; vorhandene Modelle gelten unverändert. Modelle ohne diese beiden Stellen lassen sich nicht in ältere TrackTab-Fassungen importieren.
- Beatgrid: TrackTab erkennt Tempowechsel und Rampen jetzt auch ohne Tempoangabe im Dateinamen, auch kleine Wechsel wie 128 auf 126 BPM (Modi Flex und Auto). Trap-Übergänge wie 70 → 128 werden in der Rampe als 140 → 128 gezählt, statt mitten in der Rampe umzuspringen. Bei Tracks mit festem Tempo ändert sich nichts.
- DJ-Ansicht: Neuer Knopf „Rampen analysieren“ im Beatgrid-Editor. Du setzt nur Start und Ende jeder Rampe, TrackTab misst dazwischen Schlagzahl und Schläge und berichtigt das Tempo davor und danach, wenn es nicht zum Audio passt. Das gilt für alle Rampen im Track auf einmal, auch für direkt aneinanderstoßende (100 → 120 → 140), und nach „Rampe Ende“ von selbst.
- DJ-Ansicht und Bearbeiten: „Historie“ im „…“-Menü jeder Zeile zeigt, wann was gemessen, bearbeitet, von Auto Cue gesetzt oder weggelassen, übernommen und mit Rekordbox abgeglichen wurde. Änderungen und Messungen werden ab dieser Version festgehalten.
- Einzelprüfungen: „Dateien öffnen“ nimmt jetzt auch Ordner, einzeln oder zusammen mit Dateien. Unterordner werden mit durchsucht, bei mehr als 100 Dateien fragt TrackTab vorher nach. Jeder Track erscheint, sobald er gemessen ist, und der Lauf lässt sich abbrechen.
- Fehlgeschlagene Analysen beim Scan und beim Aufnehmen neuer Dateien erscheinen als Hinweis mit Anzahl; „Details“ nennt je Track den Grund.

### Changed
- Warteschlange wie bei Spotify: Ein Klick auf einen Track spielt danach die **ganze** Liste (Playlist, Smart Playlist, Ansicht, Generator) statt höchstens 25 Titel. Von Hand Eingereihtes („Als nächstes“, „Zur Warteschlange“) steht in einem eigenen Abschnitt, kommt immer zuerst, wird nie gemischt und bleibt erhalten, wenn du in einer anderen Liste abspielst.
- Zufallswiedergabe mischt die ganze Liste, jeder Titel kommt genau einmal dran. Zwei Fassungen desselben Liedes kommen nicht kurz nacheinander, derselbe Interpret möglichst nicht zweimal direkt hintereinander. Einschalten während der Wiedergabe mischt alles noch nicht Gespielte, Ausschalten macht in Listenreihenfolge nach dem laufenden Titel weiter.
- Am Ende der Liste hält die Wiedergabe an; mit „Liste wiederholen“ beginnt eine neue Runde (mit Zufallswiedergabe neu gemischt). Das zufällige Weiterspielen aus der Ansicht entfällt.
- Fügst du der laufenden Playlist Titel hinzu oder entfernst welche, zieht die Warteschlange das nach.
- Warteschlangen-Fenster mit den Abschnitten „Als Nächstes eingereiht“ und „Weiter aus „Liste““; es zeigt zunächst 25 Titel und lädt beim Scrollen nach.
- Das Phrasenmodell ist auf GlideMix 1.3.0 festgeschrieben und wird nicht mehr bei GlideMix geladen, sondern aus einer eigenen, geprüften Kopie des Quellarchivs.
- Die Seite ist bei großen Bibliotheken rund 40 % kleiner und wird nach Änderungen schneller neu gebaut (gemessen an 11.104 Tracks: 18,2 → 11,0 MB, 0,8 → 0,3 s).
- Die Datenbank braucht weniger Platz: Beatgrids liegen gepackt vor (gemessen 246 → 188 MB). Vorhandene werden beim ersten Start im Hintergrund umgewandelt, kleiner wird die Datei beim nächsten Beenden. Ältere TrackTab-Fassungen lesen gepackte Beatgrids nicht und behandeln diese Tracks wie ohne Grid.
- Backups: Von mehreren Backups in derselben Stunde zählt nur das letzte, ältere Stände bleiben dadurch länger erhalten. Der Stand vor einer Wiederherstellung wird eigens gesichert.
- Mehr Fehler landen im Fehlerprotokoll, statt still übergangen zu werden; derselbe Fehler höchstens alle zehn Minuten.
- Aufgeklappter Track: Unter der Wellenform stehen die Messwerte als Kacheln mit kurzer Einordnung (Cutoff, Lautheit, True Peak, Dynamik, Format, Samplerate, Dateigröße). Der Abspielen-Knopf sitzt links neben der Wellenform, die Zeit oben rechts darin.
- Auto Cue: Abstände stehen überall in Schlägen statt in Takten („32 Schläge vor dem letzten Drop“ statt „8 Takte“). Deine Slot-Belegung bleibt unverändert.
- Auto Cue: Eine Regel mit festem Abstand richtet sich nach der Sicherheit ihrer Stelle: Steht der Cue auf dem letzten Drop, steht auch der davor. „Übrige Cues“ gilt nur noch für automatisch verteilte Memory Cues.
- Auto Cue: Automatische Memory Cues verteilen sich gleichmäßiger und reichen bis zur nächsten sicher erkannten Stelle, statt bei einer unsicheren wegzufallen. Wird außer dem Intro nichts erkannt, bleiben die bisherigen Cues stehen.
- DJ-Ansicht: „An Audio anpassen“ trifft Rampen genauer, auch wenn die Tempoänderung erst nach „Rampe Start“ beginnt. Ist ein Tempo im halben Takt gezählt (70 → 128 ist in Wirklichkeit 140 → 128), zählt TrackTab die Schläge der Rampe passend.
- DJ-Ansicht: Gelbe Hinweise verschwinden nach einigen Sekunden von selbst, statt auf einen Klick zu warten. Fehler bleiben stehen.
- DJ-Ansicht: „Info“ steht als erster Reiter in der Seitenleiste und ist beim Öffnen eines Tracks ausgewählt. Die Tastenkürzel stehen nicht mehr darin, sondern in einem eigenen Fenster, zu öffnen über den Knopf mit der Tastatur neben „Q“.
- DJ-Ansicht: „Info“ ist neu geordnet: oben das Tempo mit Hinweis, wenn der BPM-Tag der Datei nicht passt, darunter je eine Zeile für Beatgrid, Phrasen, Vocals und Cues mit Herkunft, Anzahl und den Aktionen dazu. Eine reine Messung heißt dort und in der Historie jetzt „Eigene Analyse“ statt „bearbeitet“. Vocals haben überall dasselbe neue Mikrofon-Symbol.
- DJ-Ansicht: „Analysieren“ unter Info misst jetzt nacheinander Beatgrid, Phrasen und Vocals und setzt danach die Cues mit Auto Cue. Was nicht eingerichtet oder gesperrt ist, entfällt; die Symbole auf dem Knopf zeigen die Schritte.
- DJ-Ansicht: Die Seitenleiste zeigt die Reiter in der Reihenfolge Info, Phrasen, Memory Cue, Hot Cue. Der Reiter „Beatgrid“ über den Werkzeugen öffnet rechts Info, „Phrasen“ die Phrasen, „Beatjump/Loop“ lässt die Seitenleiste, wie sie ist.
- DJ-Ansicht: Die Analyse-Sperre ist jetzt ein Schloss direkt im Reiter „Beatgrid“ bzw. „Phrasen“ und unter Info, statt eines Schilds daneben.
- DJ-Ansicht: Unter Info steht Auto Cue als Symbol in der Zeile der Cues. Beim Zurücksetzen nennt TrackTab, welcher Stand danach gilt; gibt es keinen, steht dort ein Papierkorb und der Bereich wird gelöscht. Das Symbol ist immer da und blass, wenn es nichts zu tun gibt. „Wo wird gespeichert?“ steht jetzt im Tooltip des App-Symbols in der Waveform.

### Fixed
- DJ-Ansicht: Eine Rampe oder ein „ab hier“ verschobenes Raster vor der Stelle, an der das Beatgrid verankert ist, brachte die Tempowechsel-Marken durcheinander; „An Audio anpassen“ und „Rampen analysieren“ brachen dann ab. Betroffene Tracks werden beim Öffnen im DJ-Editor berichtigt.
- Wiedergabe: Schnelles Weiterspringen meldete fälschlich „Wiedergabe fehlgeschlagen“, und ein Wiederholungsversuch konnte einen schon übersprungenen Track erneut laden.
- Warteschlange: Tracks, die während der Wiedergabe in den Papierkorb gelegt wurden oder als „Datei fehlt“ gelten, werden übersprungen, statt die Wiedergabe anzuhalten.
- Zwei Benutzerkonten auf einem Mac: Lief TrackTab schon in einem Konto, öffnete ein Start im anderen dessen Bibliothek statt der eigenen. Jetzt bekommt jedes Konto sein eigenes TrackTab.
- Die App nennt jetzt die macOS-Version, die sie wirklich braucht. Bisher stand dort immer „ab macOS 13“, auch wenn enthaltene Bibliotheken ein neueres System verlangten.
- Rekordbox: Phrasen lagen falsch, wenn das Beatgrid dort nach der Phrasenanalyse geändert wurde (etwa bei „100 → 128 BPM“): Sie endeten zu früh oder liefen über das Trackende hinaus. TrackTab erkennt das meist und rechnet sie um, von Hand verschobene bleiben. **Nach dem Update einmal „Mit Rekordbox abgleichen“ starten.**
- DJ-Ansicht: Nach dem Setzen einer Rampe oder einem Tempowechsel lagen die Phrasen verschoben oder waren zu kurz. TrackTab misst sie jetzt auf dem neuen Beatgrid von selbst neu. Von Hand bearbeitete oder gesperrte bleiben an ihrer Stelle und rasten nur neu ein, ein Hinweis unter der Wellenform bietet „Phrasen neu messen“ an (mit Cmd+Z rückgängig). Außerdem sperrt eine Änderung am Beatgrid nicht mehr nebenbei die Phrasen. **Bei Tracks, deren Rampe du schon gesetzt hast, das Schloss im Reiter „Phrasen“ öffnen und die Phrasen-Analyse starten.**
- Rekordbox: Wurde nur das Beatgrid nach Rekordbox geschrieben, zeigten die dort vorhandenen Phrasen danach auf falsche Stellen. Sie werden jetzt mitgeführt.
- Beatgrid: Beginnt ein Track mit Tempowechsel ohne Kicks und klingen dort nur Töne zwischen den Schlägen, lag das Beatgrid einen halben Schlag daneben, und die Rampe danach ging nicht auf. TrackTab richtet sich jetzt nach den Kicks, die zum Übergang einsetzen.
- Beatgrid: Ein einzelner defekter Abschnitt in der Datei verhinderte die Tempoerkennung des ganzen Tracks.
- Suche: In Safari schob sich beim Tippen und Löschen der Kontakte-Knopf des Browsers über den Text im Suchfeld.
- Scan: Ein kurzer Verbindungsaussetzer ließ einen laufenden Scan als fertig erscheinen.
- Scan: Schnipsel, die für eine Analyse zu kurz sind, zählten bei jedem Update wieder als „ohne Daten“.

## [2.4.0] - 2026-12-20

### Added
- Neue Dateien ohne Scan: TrackTab bemerkt neue Audiodateien in den Bibliotheksordnern (Käufe aus iTunes, von Hand hineingelegte Tracks) über macOS selbst – auch solche, die gespeichert wurden, während TrackTab geschlossen war. Gemessen wird dabei nichts; ein Hinweis nennt die Anzahl und führt zum Aufnehmen. Abschaltbar unter Einstellungen → Bibliothek („Neue Dateien in den Ordnern erkennen“).
- Neue Dateien aufnehmen: misst nur die neuen Dateien (Cutoff, Lautheit, BPM & Tonart, Genre – vorausgewählt ist, was in den Einstellungen an ist), prüft sie gegen Music.app und fügt fehlende dort hinzu, sieht in Rekordbox nach (nur lesend) und übernimmt danach fehlende Cover aus Music.app. Kopiert Music.app eine Datei in seinen Medienordner, führt TrackTab den Track unter der Kopie und legt das Original in den Papierkorb – nur bei nachweislich gleichem Ton und wenn die Kopie in einem Bibliotheksordner liegt. Regeln, Umbenennen und Schreiben nach Rekordbox laufen hier nie mit.
- Verschobene oder umbenannte Dateien werden beim Scan und beim Aufnehmen wiedergefunden, statt als neuer Track plus „Datei fehlt“ aufzutauchen: Playlisten, Cues, Messungen und Rekordbox-Zuordnung ziehen mit. Nur bei eindeutigem Treffer; Tracks auf einer gerade nicht angeschlossenen Platte bleiben unangetastet.
- Einzelprüfungen: Jede geöffnete Datei wird gleich mit der Bibliothek verglichen. Liegt dort schon eine Kopie, bekommt die Zeile einen lila Rahmen mit dem Etikett „Bereits in Bibliothek“ (gleicher Ton) bzw. „Bereits in Bibliothek?“ (nur Interpret, Titel und Länge passen). Der Hinweis beim Überfahren nennt die Treffer mit Format und Bitrate, ein Klick zeigt sie in der Bibliothek.
- Duplikate: Kopien mit identischem Ton werden auch dann erkannt, wenn sich ihre Tags unterscheiden (Tippfehler im Titel, vertauschter Interpret). Der Gruppenkopf sagt dann „Gleiches Audio, andere Tags“. Kommt durch die neue Erkennung eine Kopie zu einer schon als „Kein Duplikat“ bestätigten Gruppe, erscheint die Gruppe wieder unter „Offen“; deine bisherigen Bestätigungen bleiben erhalten.
- Suche: Ein „/“ am Feldanfang öffnet einen Badge, in dem Parameter und Wert getippt werden; Enter oder Esc übernimmt, × verwirft. Mehrere Wörter im Wert gelten als ein Begriff, ein unbekannter Parameter wird rot markiert.
- Suche: Jeder Badge lässt sich per Speichern-Symbol als Standard-Suchfilter festhalten (gilt auch nach dem Neuladen), das durchgestrichene Symbol entfernt ihn wieder. Gespeicherte Badges lassen sich per Klick direkt im Suchfeld bearbeiten.
- Rückgängig nach dem Entfernen aus Playlisten (TrackTab, Generator, Music.app, Rekordbox) über den Hinweis unten.
- Fehlgeschlagene Tracks eines Laufs (Analysen, Sammelaktionen, Datei öffnen) stehen als Liste hinter „Details“ im Hinweis, statt nur den letzten Fehler zu nennen.
- Rekordbox: neues Fenster „Nach Rekordbox schreiben …“ (offene Pfadkorrekturen, Metadaten, Pfade reparieren) im „…“-Menü des Rekordbox-Asts.

### Changed
- „Bibliothek scannen“ ist ein Dialog mit drei Reitern: „Neue Dateien“ (aufnehmen), „Update der Bibliothek“ (geänderte Dateien messen, fehlende Messungen nachholen, Verschiebungen erkennen, Fehlende entfernen) und „Vollständiger Scan“ (alles neu messen). Update und vollständiger Scan nehmen neue Dateien nicht mehr selbst auf, sondern merken sie für den ersten Reiter vor. Die Kommandozeile (`scan`) nimmt weiterhin direkt auf.
- Auffälligkeiten werden automatisch neu geprüft, wenn sich ihre Regeln oder die zugehörigen Einstellungen ändern; der Schalter dafür im Scan-Dialog entfällt.
- Tabelle: Ausgewählte und zuletzt angeklickte Tracks tragen einen Rahmen in der Designfarbe (Einstellungen → Darstellung), auch aufgeklappt um die ganze Karte. Der gerade abgespielte Track behält nur sein Wiedergabe-Symbol.
- Suche: Badges mit Pfad zeigen nur den Dateinamen („…/Datei.mp3“) in der Schreibweise der Datei, der volle Pfad steht im Tooltip.
- Abgleiche mit Music.app und Rekordbox stehen jetzt im „…“-Menü des jeweiligen Asts im Seitenbaum („Playlisten neu laden“, „Mit … abgleichen“). Das Datenbank-Symbol öffnet direkt „Bibliothek scannen“; offene Rekordbox-Arbeit zeigt ein Punkt am Rekordbox-Ast.
- Neue Dateien: Verschobene oder umbenannte Dateien werden zugeordnet, bevor sie unter „Neue Dateien“ erscheinen – sie tauchen dort nicht mehr kurz als neu auf.
- Suche: Zahl- und Datumswerte vertragen Leerzeichen, >=/<=/≥/≤, Dezimalkomma, weitere Datumsformate, Bereiche und relative Tage („30d“); ein unlesbarer Wert lässt den Filter aus, statt alles zu verbergen.
- Scan-Dialog mit fester Höhe und Symbolen in den Reitern; nach dem Aufnehmen ein kurzer grüner Abschluss-Hinweis.

### Fixed
- Duplikate: Ein Gast-Interpret, der einmal im Titel („Latch [feat. Sam Smith]“) und einmal im Interpreten-Feld („Disclosure & Sam Smith“) steht oder nur bei einer Kopie genannt ist, verhinderte die Erkennung.
- Duplikate: Importierte Tracks und geänderte Tags (Interpret, Titel) wirkten sich erst nach dem Neuladen der Seite auf die Duplikat-Liste aus.
- Duplikate: Zwei gleichnamige Einträge aus Music App oder Rekordbox ohne lokale Datei landeten ungeprüft in einer Gruppe.
- Duplikate: Zwischen den Kopien einer Gruppe standen doppelte Linien, aufgeklappte Kopien rundeten die Karte mitten in der Gruppe ab.
- Suche: „Bereits in Bibliothek“ und der Klick auf den Titel in der Player-Leiste fanden Dateien mit Klammern oder Anführungszeichen im Pfad nicht oder zeigten den ganzen Ordner.
- Suche: Ein großgeschriebener Parameter wie „/Pfad“ wurde im Badge nicht als Parameter erkannt.
- Suche: Parameter mit Umlaut wie „/Länge“ wurden nicht erkannt.
- Aufnehmen: Eine Kopie von Music.app wurde auch ohne bestätigten gleichen Ton übernommen; ohne Erfolg wird ein Track nicht mehr als „in Music.app“ markiert.
- Sehr kurze oder fast stille Dateien zählten als Fehlschlag der Analyse.
- DJ-Ansicht: Die Schlagzahl je Phrase war bei Phrasengrenzen zwischen zwei Schlägen um einen Schlag falsch.

## [2.3.0] - 2026-12-16

### Added
- Seitenbaum: Playlisten und Ordner in Music App und Rekordbox lassen sich wie eigene Listen über „…“ → „Bearbeiten“ mit Symbol und Farbe versehen (Ordner nur Farbe). Beides speichert nur TrackTab, in den Programmen ändert sich nichts; der Name wird weiterhin dort umbenannt.
- DJ-Ansicht: Hinter dem Namen einer Phrase steht ihre Länge in Schlägen, etwa „INTRO [32]“, sofern die Phrase breit genug dafür ist. Nur in TrackTab, Rekordbox kennt für Phrasen keine eigenen Texte.
- DJ-Ansicht: Vocal-Leiste über beiden Wellenformen – zeigt wie in Rekordbox, wo im Track gesungen wird. Quelle unter Einstellungen → DJ-Ansicht → „Vocals anzeigen“: Rekordbox' eigene Erkennung (nur mit hinterlegtem Rekordbox, übernommen beim Rekordbox-Abgleich) oder TrackTabs eigene Acapella-Analyse (nur mit Stem-Modell, auch ohne Rekordbox, rund 10–25 Sekunden je Track). Die eigene Analyse gibt es einzeln (Reiter Info, Zeilenmenü) und für mehrere Tracks (Sammelleiste der DJ-Ansicht, läuft im Hintergrund weiter), sie hat Vorrang vor Rekordbox' Daten, lässt sich verwerfen und wird per „Rekordbox Update“ bzw. beim Hinzufügen zu Rekordbox übertragen. Stems in Rekordbox: das Instrumental bekommt eine leere Vocal-Leiste. Ein anderes Trennmodell wird automatisch genutzt.
- Playlist-Generator: Im Verlauf-Panel steht die geschätzte Set-Spielzeit mit zwei Werten. „Voll“ zählt jeden Track von Ende Intro bis Anfang Outro, „halb“ das Mittel aus Ende Intro bis Breakdown nach dem ersten Drop und Breakdown bis Anfang Outro. Grundlage sind die Phrasen; Tracks ohne Phrasen zählen mit voller Länge, der Tooltip nennt ihre Anzahl.
- Smart Playlists: Die Regel „Hot Cues“ kann neben ja/nein jetzt auch eine Anzahl prüfen (mehr als, weniger als, genau). Neue Regel „Memory Cues“ mit denselben Möglichkeiten; Memory-Loops zählen mit. Es gelten deine Cues aus der DJ-Ansicht vor denen aus Rekordbox, bestehende Regeln bleiben unverändert.

- Einstellungen → Darstellung: Schalter „Beim Start nach Updates suchen“. Die Prüfung beim Start lässt sich damit abschalten, „Auf Updates prüfen“ funktioniert weiterhin.

### Changed
- DJ-Ansicht und Auto-Cue-Slots: Für Hot Cues stehen alle 62 Farben eines CDJ zur Wahl statt der 16 aus Rekordbox' Auswahl – Rekordbox zeigt sie ebenfalls an.
- DJ-Ansicht: Bei „In Rekordbox geändert“ heißen die Knöpfe jetzt „Vorschau Rekordbox“ und „Vorschau TrackTab“: Sie zeigen den Stand zuerst in Wellenform und Pads (Hot Cues lassen sich anspielen, Bearbeiten ist solange gesperrt), danach übernimmt „Rekordbox übernehmen“ bzw. „TrackTab übernehmen“. Esc oder „Vorschau beenden“ bricht ab. Der Hinweis auf die Sperre verschwindet nach wenigen Sekunden von selbst.
- Rekordbox: Tracks, die TrackTab mit eigener Analyse (Beatgrid, Phrasen) neu anlegt, bekommen gleich die Analyse-Sperre. Rekordbox rechnet beim ersten Laden trotzdem seine eigene Wellenform, verschiebt aber Beatgrid und Phrasen nicht mehr um 1–3 ms.
- Tracks mit Tempowechsel oder Beat-Rampe: Ins BPM-Feld der Datei gehört das Tempo, das am längsten im Track vorkommt (Spielzeit je Tempo zusammengezählt, Rampen zählen nicht). Die BPM-/Tonart-Analyse schreibt bei solchen Tracks diesen Wert aus dem Beatgrid statt einer Messung über den ganzen Track – auch bei gesperrtem Beatgrid. Die BPM-Zahl der DJ-Ansicht ist bei ihnen nur noch rot, wenn die Datei davon abweicht; der Hinweis beim Überfahren nennt das längste Tempo. Gilt für Tracks, die einmal im DJ-Editor offen waren, bearbeitete Beatgrids sofort.
- Rekordbox „My Tag“: dieselben Einträge wie im Mood-Feld der Datei (ohne Doppelte, z. B. „Fröhlich“ neben Happy) und jetzt auch bei „Rekordbox Update“ in der DJ-Ansicht und beim Tag-Abgleich, nicht mehr nur beim Hinzufügen zu einer Playlist. Abweichende My Tags zählen als Abweichung zu Rekordbox. Änderungen, die du in Rekordbox in der TrackTab-Spalte machst (hinzugefügt, entfernt, umbenannt), erkennt TrackTab und fragt im Dialog „My Tags in Rekordbox geändert“, ob sie übernommen oder verworfen werden (auch später über Quellen → „Rekordbox-Tags prüfen“, ein Punkt am Quellen-Icon zeigt Offenes); bis dahin bleiben diese Tracks beim Schreiben unberührt. Auch neu angelegte Tracks und Stems bekommen ihre My Tags; leere Tags verschwinden aus der Spalte. Die Spalte „Rekordbox“ aktualisiert sich nach einer Tag-Änderung sofort.
- Tags-Dialog: Stimmungen und eigene Tags in EINEM Feld „Tags“, Stimmungen zuerst. Getippt wird zur Stimmung, was wie eine Stimmung heißt (z. B. „Düster“), alles andere wird eigener Tag. Der Tooltip eines Eintrags sagt, ob er in die Datei geschrieben wird.
- Einstellung „Stimmung & eigene Tags in die Datei schreiben“ (vorher „Stimmung in die Datei schreiben“) mit „Ja“, „Ja, nur wenn leer“ und „Nein“: eigene Tags stehen dann hinter den Stimmungen im Mood-Feld. „Nur wenn leer“ gilt für die Analyse, Änderungen von Hand werden immer geschrieben. Die bisherige Wahl „Als Mood-Tag“ wird zu „Ja“.
- Neue Dateien: TrackTab liest ein vorhandenes Mood-Feld ein. Bekannte Stimmungen werden Stimmungen (englische und deutsche Namen), alles andere eigene Tags; vorher überschrieb die Analyse das Feld. Auch bei schon bekannten Dateien ersetzt eine Analyse nur noch die Stimmungen: unbekannte Wörter im Feld werden vorher eigene Tags.
- Tags-Dialog: Vorschläge zweizeilig – oben klein „Vorschlag übernehmen“, darunter groß der neue Wert, zu lange Werte vollständig im Tooltip. Der Vorschlag nutzt die volle Breite seines Felds, rechts im selben Kasten ignoriert ein Knopf (durchgestrichener Stift) ihn für diesen Track; „Ignorieren aufheben“ zeigt einen Pfeil zurück, auch in der Auffälligkeiten-Spalte. Die übrigen Auffälligkeiten des Tracks (z. B. „Kein Cover eingebettet“) stehen oben im Dialog und lassen sich dort ebenfalls ignorieren. „Cover löschen“ sitzt als kleiner roter Knopf oben links im Cover, „Stimmung hinzufügen“ als Bubble direkt hinter den Stimmungen.
- Einstellungen → Dateinamen → Ersetzungsregeln als kompakte Liste: eine Zeile je Regel mit Begriffen → Ersatz, Feld-Kürzeln, Optionen und der Zahl der Tracks, die die Regel gerade ändern würde (Klick darauf zeigt sie unter Auffälligkeiten). Der Editor klappt nur für die angeklickte Regel auf und zeigt Beispiele mit Vorher und Nachher. Dazu Suche, Sortierung (Reihenfolge, Treffer, A–Z), Filter (Aktiv, Inaktiv, mit/ohne Treffer, Doppelt, je Feld) und ein Hinweis, der doppelte Regeln zusammenführt.
- Meldungen, die von selbst verschwinden, zeigen am unteren Rand eine ablaufende Zeitleiste. Bei abgeschlossenen Vorgängen ersetzt sie den vollen Fortschrittsbalken.
- Update-Hinweis: TrackTab fragt GitHub nur noch einmal je App-Start (bei längerer Laufzeit höchstens einmal am Tag), nicht mehr bei jedem Neuladen der Seite.
- Tabelle flüssiger bei vielen geladenen Zeilen: „weitere laden“ und Endlos-Scrollen hängen nur die neuen Zeilen an, statt die ganze Tabelle neu aufzubauen (bei 600 Zeilen 40 statt 440 ms). Zeilen weit außerhalb des Fensters zeichnet der Browser beim Scrollen nicht mehr mit; ein Bild kostet damit rund 8 ms, unabhängig von der Zahl der geladenen Zeilen (vorher 20 ms bei 600 und rund 40 ms bei 1.200 Zeilen). Die Browser-Suche (Cmd+F) findet solche fernen Zeilen erst, wenn man in ihre Nähe scrollt.
- Schneller an echter Bibliothek (11.073 Tracks gemessen): Listenwechsel rund 40 statt 95 ms – die Zahlen im Seitenbaum werden erst nach dem Zeichnen der Tabelle aktualisiert, und die einmal geöffnete Album-Liste (rund 50.000 Elemente) bremst die übrigen Listen nicht mehr. Ersetzungsregeln werden nach einer Änderung an einem Track nur für diesen neu geprüft statt für die ganze Bibliothek (vorher rund 250 ms Stocken nach jedem Speichern und beim Start zweimal). Auf dem Server: Report-Neubau ~0,2 s kürzer, Einstellungen laden in der Hälfte der Zeit, der Rekordbox-Vergleich der DJ-Spalte (beim Start und nach Änderungen) rund 0,25 s kürzer.
- Scrollbalken in der Designfarbe, schmal und abgerundet, passend zu Hell und Dunkel. Die waagerechte Scrollleiste unter der Tabelle ist ausgeblendet, seitlich scrollt man weiter per Trackpad oder Shift+Mausrad.
- Neu geladene Zeilen blenden nur noch ein, ohne nach oben zu gleiten. Dadurch blitzen beim Nachladen keine Scrollbalken mehr auf.
- Meldungen nach Sammelaktionen für Merklisten und Rekordbox-Playlisten nennen die Anzahl samt „Track“/„Tracks“, z. B. „12 Tracks zu „Warm-up“ hinzugefügt“.
- Statistik übersichtlicher: beide Reiter sind in Abschnitte mit Karten gegliedert (Nutzung: Überblick, Wiedergabe, Rekordbox, Aktivität; Bibliothek: Bestand, Verteilung, Zugänge, Abdeckung & Pflege). „Aktionen im Jahr“ steht jetzt ganz unten, mit Ring-Diagramm je Bereich und einer Erklärung zu jedem Eintrag beim Überfahren. Ring-Diagramme auch für Top-Genres (Anteil an der gesamten Wiedergabezeit) und Formate. Die Knöpfe „Playlist aus … erstellen“ tragen ein Icon.
- Statistik → Bibliothek: Trackzahlen je Programm – in TrackTab, davon in Music.app und davon in Rekordbox, jeweils mit Anteil und der Gesamtzahl der Rekordbox-Sammlung bzw. der Music.app-Bibliothek (wenn kürzlich gelesen). Music.app und Rekordbox erscheinen nur, wenn sie in den Einstellungen ausgewählt sind. „Aktionen im Jahr“ hat zusätzlich je Bereich eine eigene Karte mit Ring-Diagramm.

### Fixed
- DJ-Ansicht: Hot-Cue-Farben, die am CDJ gesetzt wurden, erschienen in TrackTab als Grün, weil der CDJ mehr Farben kennt als Rekordbox' Auswahl. TrackTab liest jetzt alle 62 Gerätefarben und schreibt sie beim „Rekordbox Update“ unverändert zurück; die Markierung, die der CDJ an solchen Cues setzt, bleibt dabei stehen (wie beim Umfärben in Rekordbox). Bearbeitete Tracks mit solchen Farben werden nach dem Update nicht fälschlich als „in Rekordbox geändert“ gemeldet, und der Abgleich übernimmt deswegen keine Beatgrids neu.
- Rekordbox abgleichen: „Beatgrid, Phrasen, Cues und Vocals laden“ zählte Tracks als geändert, an denen sich nur Tags, My Tags oder der Pfad geändert hatten – auch durch TrackTab selbst (z. B. Pfadkorrektur, nachdem Music.app eine Datei nach einer Cover-Änderung umsortiert hat) oder durch Abspielen, ebenso Tracks direkt nach einem eigenen „Rekordbox Update“. Es zählen jetzt nur noch Änderungen an Analyse und Cues in Rekordbox; der bisherige Stand wird ohne erneutes Lesen übernommen.
- Rekordbox: Smart Playlists zeigten auch Tracks, die in Rekordbox gelöscht sind, als „nicht in TrackTab“ – etwa den alten MP3-Eintrag nach einem Formatwechsel neben dem neuen. Rekordbox selbst blendet sie aus, TrackTab jetzt auch (an echter Bibliothek 687 solche Einträge über alle Smart Playlists).
- Rekordbox: Smart Playlists zeigten im Seitenbaum immer 0 Tracks. Jetzt steht dort die tatsächliche Anzahl, ohne gelöschte Tracks.
- Rekordbox: Fügt TrackTab einen Track zu Rekordbox hinzu, analysiert Rekordbox ihn beim ersten Laden nach (für die RGB-Wellenform) und rundet dabei Beatgrid und Phrasen um 1–3 ms neu, manchmal mit einem zusätzlichen Schlag am Ende. TrackTab meldete das als „Beatgrid/Phrasen in Rekordbox geändert“. Solche reinen Neurundungen gelten jetzt als unverändert und werden still übernommen, auch bei bereits so markierten Tracks. Echte Änderungen in Rekordbox (verschobenes Grid, andere Taktnummern oder Phrasen) werden weiter gemeldet.
- Rekordbox: Fand TrackTab einen verschobenen Track automatisch wieder (beim Abspielen oder Speichern), blieb Rekordbox auf dem alten Pfad stehen und zeigte den Track als fehlend. Rekordbox wird jetzt mit korrigiert bzw. vorgemerkt.
- Rekordbox: Wechselte ein Track das Format oder wurde neu kodiert (Konverter, Bitrate korrigieren, Auto-Relocate, Music.app-Umsortieren), bog TrackTab den Rekordbox-Eintrag nur auf die neue Datei um. Beatgrid, Phrasen und Cues lagen danach daneben, weil Rekordbox' Versatz vom Format abhängt (an echtem Material MP3 → AAC bis 48 ms). Jetzt ersetzt TrackTab den Eintrag: neu angelegt mit TrackTabs Beatgrid und Phrasen (fehlen sie, mit denen aus Rekordbox), Cues aus der DJ-Ansicht bzw. aus Rekordbox, alles auf das neue Format umgerechnet. Playlisten (an derselben Position), My Tags, Verlauf, Bewertung und Farbe gehen auf den neuen Eintrag über, der alte wird wie „Von der Sammlung entfernen“ herausgenommen (Analysedateien gesichert). Läuft Rekordbox, merkt TrackTab das Ersetzen vor, „Rekordbox abgleichen“ holt es nach. Ist die neue Datei nicht derselbe Ton wie der Rekordbox-Eintrag (an dessen Wellenform gemessen), ersetzt TrackTab nichts und vermerkt es im Protokoll („rekordbox-nicht-ersetzt“). Getestet an einer Kopie der Rekordbox-Datenbank; ein Formatwechsel MP3 → AAC ist in Rekordbox selbst geprüft.
- Music.app: Hatte TrackTab den Titel eines Tracks geändert, ohne dass Music.app ihn mitbekam (etwa vor dem Music-Tag-Abgleich ab 2.1.0), fand der spätere Tag-Abgleich den Track nicht mehr und meldete nichts. Music.app übernahm die neuen Tags dann erst beim nächsten Aufruf der Datei und benannte sie dabei um, oft Tage später. TrackTab und Rekordbox fehlte sie danach (an echter Bibliothek 12 Tracks einen Tag nach „ft.“ → „feat.“). Der Abgleich sucht jetzt zusätzlich über den Dateipfad in der Music-Bibliothek, und nicht gefundene Tracks stehen im Protokoll.
- Music.app benennt geänderte Dateien beim nächsten Aufruf um, nicht nach einer Wartezeit. „Music.app abgleichen“ und „Rekordbox abgleichen“ lösen das jetzt gezielt aus: TrackTab liest die Music-Bibliothek, erkennt umbenannte Dateien eindeutig an ihrer Dateikennung, sucht schon vorher fehlende Music-Dateien wie Auto-Relocate und zieht Pfade in TrackTab nach. In Rekordbox korrigiert TrackTab sie direkt oder merkt sie vor, wenn Rekordbox läuft. Neuer erster Schritt im Rekordbox-Abgleich: „Music.app-Pfade auffrischen“ (nur mit gewählter Music App). Ein Treffer mit anderer Dateiendung wird nie übernommen, das Format bleibt beim Umsortieren gleich.
- Music.app: Suchen & Ersetzen bzw. Speichern im Tags-Dialog meldete manchmal „x Tracks in der Music.app nicht gefunden“, obwohl die Tracks da waren. Music.app hatte die Dateien in der Zwischenzeit schon nach den neuen Tags umbenannt (etwa „ft.“ → „feat.“ im Ordnernamen), ausgelöst durch ein Lesen der Music-Bibliothek für einen anderen Track. Der Abgleich suchte noch unter dem alten Pfad. Jetzt zieht er solche Umbenennungen vorher nach und schreibt die Tags an den neuen Ort.
- Rekordbox: Lief „Metadaten nach Rekordbox“ oder der Abschluss von Suchen & Ersetzen, während Music.app Dateien umsortierte, meldete TrackTab für jeden umgezogenen Track „steht nicht in der Rekordbox-Sammlung“ (z. B. 92 Fehler nach dem Ersetzen von „feat.“). Beide finden die Tracks jetzt über ihre Rekordbox-ID und lesen die Tags je Abschnitt frisch, statt den Stand vom Start zu schreiben. Tracks, die wirklich nicht übertragen werden konnten, stehen jetzt mit Meldung im Protokoll.
- Einzelprüfungen: „Neu analysieren“ trägt ein fehlendes Cover wieder aus Music.app nach. Ein Programmfehler hatte das bisher still verhindert.
- Rekordbox: Verschiebt Music.app einen Track, findet TrackTab den Rekordbox-Eintrag jetzt über dessen Rekordbox-ID, nicht mehr nur über den zuletzt bekannten Pfad. Vorher ging die Korrektur verloren, wenn der Pfad in TrackTabs Rekordbox-Stand fehlte oder der Track zwischendurch mehrfach umsortiert wurde: Rekordbox meldete die Datei als fehlend, TrackTab zeigte nichts Offenes. Lässt sich ein Eintrag nicht nachziehen, erscheint jetzt ein Hinweis.
- „Rekordbox abgleichen“ → „Gelöschte/verschobene Dateien korrigieren“ findet deutlich mehr: Zuordnung zuerst über die Rekordbox-ID und TrackTabs Protokoll der Verschiebungen (sicher), dann über Merkmale mit angeglichener Schreibweise und auch bei inzwischen korrigiertem Interpreten (geschätzt, vorab nicht angehakt). Vorher scheiterte schon jeder Titel mit Umlaut. Neu im Dialog: in Rekordbox doppelte Einträge zum Zusammenführen und alle Einträge ohne Datei, statt sie wegzulassen.
- Auto-Relocate: Fehlen zwei ähnliche Tracks (gleicher Titel, gleiche Länge) und liegt nur eine Datei am neuen Ort, bekommt sie jetzt die Zeile, zu der sie am besten passt, statt der zuerst geprüften.
- Auto-Relocate: Liegt am neuen Ort eine andere Aufnahme desselben Stücks (z. B. eine bessere Fassung), wird sie sofort neu gemessen. Vorher blieben Verdikt, Wellenform und Beatgrid der alten Datei stehen.
- Verknüpfte Playlisten: Schlägt das Entfernen in Music.app fehl, versucht der nächste Abgleich es erneut. Vorher konnte ein entfernter Track in TrackTab und Rekordbox wieder auftauchen.
- Scan mit „Genre, Stimmung, BPM & Tonart“: In Dateien geschriebene Werte gehen jetzt auch an Music.app, wie bei den Analysen in der Tabelle.
- „Neu analysieren“ gleicht Cover nur noch für die gewählten Tracks mit Music.app ab, nicht mehr für die ganze Bibliothek.
- Format wechseln → MP3: Lässt sich das eigene lame-Programm nicht starten, kodiert ffmpeg stattdessen. Vorher brach die Umwandlung ab.
- Konvertieren mit „Original ersetzen“: Der alte Eintrag bleibt nicht mehr in Music.app stehen, eine durch AAC ersetzte ALAC-Datei behält ihren Namen (kein „-2“ mehr), und eine beschädigte Quelle blockiert die MP3-Konvertierung nicht mehr.
- „Kein Cover eingebettet“ verschwand nicht, wenn ein Track nach dem Scan ein Cover bekam (Tags-Dialog, automatisches Nachfüllen aus Music.app, von Music.app umsortierte Datei). Die Meldung wird jetzt mit dem Cover nachgezogen, schon betroffene Tracks zeigen sie nicht mehr.
- Statistik: Sechs Aktionen (u. a. Suchen & Ersetzen, Stimmung von Hand, Tags an Music.app) erschienen mit ihrem internen Namen wie „tag-replace“ statt übersetzt. Zahlen und Speichergrößen folgen der eingestellten Sprache.
- Merklisten und Playlisten: Ein Track bleibt nach dem Bearbeiten der Tags in seiner Liste, auch wenn Music.app die Datei daraufhin umbenennt oder umsortiert (bisher verschwand er bis zum Neuladen, ein späteres Umsortieren konnte ihn ganz entfernen). Dasselbe gilt für Umbenennen und Auto-Relocate.
- Merklisten: Hinzufügen und Entfernen für mehrere Tracks läuft in einem einzigen Schritt statt Track für Track. Große Auswahlen werden dadurch vollständig gespeichert, und eine gleichzeitig laufende Aktion (z. B. „Zu Rekordbox hinzufügen“ in der DJ-Ansicht) holt gerade entfernte Tracks nicht mehr zurück.
- Verknüpfte Playlisten: Ein Abgleich überschreibt keine Änderung mehr, die während des Abgleichs an der TrackTab-Liste gemacht wurde; er läuft danach neu.
- BPM-/Tonart-Analyse: Die Tonart-Erkennung versteht beide Schreibweisen des Tongeschlechts, die libsonare liefern kann (Zahl oder Name). Andere Tonarten als Dur/Moll bleiben ohne Tonart statt einen Fehler auszulösen.
- Seitenleiste: Ganz unten auf der Seite sprang sie bei jedem Nachladen nach oben zurück, und bei großer Schrift war sie höher als das Fenster. Sie bleibt jetzt stehen und passt in jeder Schriftgröße.
- Beim Nachladen von Zeilen schrumpfte die Seite kurz zusammen, und alles ruckte. Der Platzhalter hält jetzt die Höhe.
- Auto-Cue-Training: Ein von Auto Cue gesetzter Cue, den du verschiebst, zählt jetzt als Hand-Cue. Vorher fiel er wegen seines Namens („A: Drop 2“) immer heraus. Eine verworfene Vorschau macht vorhandene Hand-Cues nicht mehr zu „von Auto Cue“, und ein weiterer Lauf vergisst nicht mehr, was frühere gesetzt haben. Tracks, die aus dem Training herausfallen, bringen ihre alten Lerndaten nicht mehr mit.
- Auto Cue: Kein Outro mehr kurz vor dem Ausklang am Trackende, und Cues im Ausklang belegen keinen Memory-Platz mehr, der dann anderswo fehlte.

## [2.2.0] - 2026-11-30

### Added
- DJ-Ansicht: Pegel- und Lautheits-Meter unter Play und Cue, gemessen vor dem Lautstärkeregler. Oben der klassische Peak-Pegel je Kanal in dBFS (0 = Vollaussteuerung, ab −6 dB gelb, ab −1 dB rot, Peak-Hold, Lampe bei Übersteuerung), darunter die Lautheit in LUFS (Balken mit den letzten 400 ms nach EBU R128, Linie mit der Gesamtlautheit, Streifen mit dem Club-Bereich aus den Einstellungen). Beide Skalen haben denselben dB-Maßstab. Zwei getrennte Leisten, unter jeder ihre Kennzahl: höchster Peak bzw. Gesamtlautheit des Tracks.
- Neue Spalten „Format“, „Samplerate“ und „Dateigröße“, alle sortierbar. Das Format (MP3, AAC, ALAC, FLAC, WAV, AIFF …) kommt aus dem Codec, nicht aus der Dateiendung, damit ALAC und AAC in `.m4a` getrennt erscheinen. In bestehenden Spaltenansichten zunächst ausgeblendet.
- Cover-Großansicht: Mit Cmd+← und Cmd+→ (oder den Pfeilen unter dem Bild) blätterst du durch die Cover der aktuell angezeigten Liste, wie im Tags-Dialog. Unter dem Bild stehen Interpret, Titel und die Position.
- Scan-Optionen: Hinter Lautheit, Cutoff und Genre, Stimmung, Energie, BPM & Tonart steht in Klammern, wie vielen Tracks diese Daten noch fehlen. Mit „Vollständig“ steht dort die Gesamtzahl, weil dann alle neu gemessen werden.
- Scan „Vollständig“ mit „Genre, Stimmung, Energie, BPM & Tonart“ misst alle Tracks neu (bisher nur fehlende). BPM und Tonart werden dabei nach den Einstellungen geschrieben (bei „Ja“ auch überschrieben, außer bei gesperrtem Beatgrid). Ist Genre oder Stimmung in den Einstellungen abgeschaltet, bleibt dessen bisheriges Ergebnis stehen.
- Stimmung von Hand bearbeiten: Im Tags-Dialog steht über „Eigene Tags“ das Feld „Stimmung“ (einzeln und für mehrere Tracks). Die Auswahl gilt statt der erkannten Stimmungen überall, auch für das Mood-Feld der Datei und Rekordbox-My-Tags, und bleibt bei einer neuen Analyse stehen; „Messung übernehmen“ setzt zurück.
- Rekordbox abgleichen: Hinter „Metadaten nach Rekordbox übertragen“ und „Beatgrid, Phrasen und Cues laden“ steht jetzt in Klammern, wie viele Tracks betroffen wären (abweichende Metadaten bzw. seit dem letzten Laden neu oder in Rekordbox geändert). Gibt es keine abweichenden Metadaten, ist der Schalter gesperrt.
- Statistik: Ein Klick auf einen Balken zeigt die genauen Werte im Tooltip – Zeitraum bzw. Bereich (z. B. „März 2026“, „120–129 BPM“), Anzahl und Anteil am Gesamt, bei „Aktionen pro Monat“ zusätzlich die häufigsten Aktionen des Monats.

### Changed
- Playlist-Generator nur noch in „Bearbeiten“: In den Ansichten DJ und Player erscheint ein Generator wie eine normale Playlist mit seinen Tracks in Slot-Reihenfolge (in DJ mit Nummer „#“). Neben dem Listennamen steht dort „Generator-Playlist“.
- ZIP-Export auch im Export-Menü der Kopfzeile: ohne Auswahl exportiert er alle Tracks der aktuell gefilterten Ansicht (wie CSV und Playlist), der Dialog nennt Anzahl und Gesamtgröße. Die Pfade gehen jetzt im Anfragekörper an den Server statt in der Adresse – bisher scheiterte der Export ab einigen hundert Tracks an der Längengrenze der URL. Das ZIP wird jetzt direkt beim Packen geschickt: der Download startet sofort, und es entsteht keine zusätzliche temporäre Kopie auf der Systemplatte. Ein Toast zeigt den Fortschritt („x von y Dateien“) und meldet Ende oder Fehler; die Oberfläche bleibt währenddessen bedienbar.
- Cover laden schneller und flackern nicht mehr: Tabelle, Statistik, Warteschlange und Player-Leiste bekommen eine verkleinerte Fassung (an echtem Material z. B. 1,2 MB → 31 KB). Solange ein Cover lädt, zeigt die Zelle einen Farbverlauf aus den Farben des Covers, dann blendet das Bild ein; schon geladene Cover stehen beim Neuzeichnen sofort da. Tracks eines Albums mit demselben Cover laden das Bild nur einmal. Großansicht und Tags-Dialog zeigen weiter das Original.
- Weniger Arbeitsspeicher: Die Stem-Trennung läuft in einem eigenen Prozess, der fünf Minuten nach der letzten Trennung endet. Bisher blieb das Modell bis zum Beenden der App geladen (mit CoreML bis zu 4 GB, auf der CPU rund 760 MB). Die Spektralanalyse beim Scan braucht je Datei etwa halb so viel Speicher (Ergebnisse unverändert), der Neubau der Oberfläche statt rund 210 MB nur noch etwa 60 MB. Der erste Neubau nach dem Start ist etwas schneller.
- Einzelprüfungen: Der Knopf „Regeln anwenden“ heißt jetzt „Regeln & Auffälligkeiten“. Die Vorschau zeigt neben den Ersetzungsregeln auch die vor dem Import sinnvollen Auffälligkeiten (alle automatisch behebbaren und die in den Einstellungen eingeschalteten Titel-Bereinigungen, ohne Cover und ohne Prüfungen von Hand); der Tags-Dialog bietet sie als Vorschlag an. Auf Wunsch werden die Dateien danach umbenannt.
- „Datei öffnen“ in den Einzelprüfungen zeigt nur Dateien mit den unter Einstellungen erlaubten Endungen; andere Dateien aus Drag & Drop werden übersprungen, ein Hinweis nennt die Anzahl.
- Einzelprüfungen: Hat eine Datei keinen Titel-Tag, steht der Dateiname (ohne Endung) als Titel da, grau und kursiv. Nur Anzeige, die Datei bleibt unverändert.
- Fehlender Titel: Der Dateiname (ohne Endung) steht jetzt auch dann an Stelle des Titels, wenn die Datei andere Tags wie Interpret oder Album hat — bisher nur bei Dateien ganz ohne Metadaten. Gilt für die Spalte „Titel – Interpret (Pfad)“ in Bibliothek und Einzelprüfungen sowie für die Dialoge (Bitrate korrigieren, Auffälligkeiten, Papierkorb, Rekordbox-Übertragung).
- Bearbeiten: Die Wellenform eines aufgeklappten Tracks zeigt darunter eine schmale Leiste mit den Phrasen von TrackTab in ihren festen Farben, sofern es welche gibt (wie in den Slots des Playlist-Generators). Im Player bleibt die Wellenform ohne Leiste.
- Konverter: Die konvertierten Dateien werden danach im Hintergrund auf BPM, Tonart, Genre, Stimmung und Energie analysiert (sofern die Analysen eingerichtet sind), in die Datei geschrieben wird nach den Einstellungen.
- DJ-Ansicht: Der Hinweis „Track ist in Rekordbox.“ nach „Zu Rekordbox hinzufügen“ verschwindet nach 10 Sekunden von selbst.
- Weniger Festplattenplatz: Die automatischen Backups der Datenbank werden gepackt gespeichert (rund 40 statt 190 MB je Backup), ältere ungepackte laufen regulär aus; Wiederherstellen nimmt beide. Von Rekordbox' Datenbank bleiben die letzten 3 Sicherungen und je eine der letzten 5 Tage (bisher die letzten 10, oft alle vom selben Tag), gesicherte Rekordbox-Analysedateien werden nach 30 Tagen gelöscht. Nach einem Update der Stem-Trennung werden die alten, nicht mehr genutzten CoreML-Zwischenspeicher (je rund 600 MB) entfernt.

### Fixed
- Ein Track, der laut letztem Scan ein Cover hat, dessen Datei aber keins mehr liefert, zeigt den leeren Platzhalter statt eines kaputten Bild-Symbols.
- „Nach Album gruppieren“ zusammen mit einer Spaltensortierung: Bisher standen die Alben immer alphabetisch, die Sortierung (z. B. „Hinzugefügt“ in „Zuletzt hinzugefügt“) wurde ignoriert, und ein Klick auf eine Spaltenüberschrift schaltete die Gruppierung ab. Jetzt ordnet die Sortierung die Alben: Jedes steht dort, wo sein erster Track steht, mit allen seinen Tracks. In Playlisten und Music-/Rekordbox-Listen ohne Spaltensortierung folgt die Gruppierung der Reihenfolge der Liste.
- DJ-Ansicht, Rekordbox Update: Bei einem Track, den Rekordbox noch nie analysiert hatte (z. B. ohne Beatgrid per Playlist hinübergezogen), kamen nur die Cues an, Beatgrid und Phrasen nicht, und die Rekordbox-Spalte blieb rot. TrackTab legt die Analysedaten jetzt selbst an, wie bei „Zu Rekordbox hinzufügen“. Die Cues sitzen dabei an der richtigen Stelle (vorher fehlte bei MP3 der Versatz von einigen Millisekunden). Die Sammelaktion nennt Tracks, bei denen das nicht geht.
- Tags bearbeiten bei Tracks in Music.app: Sortiert Music.app die Datei erst einige Sekunden nach dem Speichern in einen neuen Ordner um, stand der Track nach dem nächsten Start als „Datei fehlt“ da. TrackTab prüft jetzt nach dem Abgleich eine Minute lang nach, findet die Datei am neuen Ort und zieht den Pfad sofort nach (auch in Rekordbox und in der offenen Liste). Gilt auch für Suchen & Ersetzen, Schnellkorrekturen und Zusammenführen.

## [2.1.0] - 2026-11-15

### Added
- Suchen & Ersetzen: Neues Symbol neben der Suchhilfe ersetzt Teile von Tag-Werten (Titel, Künstler, Album, Albumkünstler, Komponist, Genre, Kommentar oder alle) in den Tracks der aktuellen Liste bzw. Suche, z. B. „nervo“ → „NERVO“. Mehrere Begriffe durch Komma, ohne Zeichen = ganzes Wort, `*x*` = Teilstück, „…“ = genaue Phrase; Groß-/Kleinschreibung und Akzente sind standardmäßig egal. Die Felder wählt man als Chips (beliebig viele, oder alle; auch die eigenen Tags, die nur in TrackTab stehen), Optionen („Groß/klein beachten“, „Akzente beachten“) stehen als Schalter daneben, ein leeres „Ersetzen durch“ entfernt den Treffer. Eine nach Track gruppierte Vorschau zeigt jede Änderung vorher/nachher zum Ab- und Anwählen, vor dem Schreiben kommt eine Rückfrage. Geschrieben wird in Datei und Bibliothek, Music.app wird abgeglichen, Rekordbox aktualisiert (läuft es, wird vorgemerkt). Jede Änderung steht im Protokoll.
- Ersetzungsregeln: Eine Suche lässt sich als Regel speichern und unter Einstellungen → Dateinamen → Ersetzungsregeln pflegen. Jede aktive Regel erscheint unter Auffälligkeiten als eigene Kategorie in einer eigenen Zeile (mit Quick Fix); an einem Track ignorierte Regeln gelten dort auch in „Suchen & Ersetzen“ nicht mehr, liefern Vorschläge im Tags-Dialog (für alle Textfelder, auch beim Tippen) und lassen sich in den Einzelprüfungen über „Regeln anwenden“ anwenden, auf Wunsch samt automatischem Umbenennen. Ändert man Suchbegriff oder Ersatz einer Regel oder löscht sie, verfallen die an Tracks ignorierten Meldungen dieser Regel; An-/Abschalten, Felder und Optionen behalten sie.
- Papierkorb entfernt den Track auch aus der Rekordbox-Sammlung, wenn Rekordbox eingerichtet ist (einzeln, als Sammelaktion und in der Duplikate-Liste). Die Rückfrage nennt das vorher. Ist Rekordbox geöffnet, wird das Entfernen vorgemerkt und über „Rekordbox abgleichen“ nachgeholt.
- Tags-Dialog, Mehrfachbearbeitung: Ein Papierkorb-Symbol am Label leert das Feld bei allen markierten Tracks (auch bei gemischten Werten). Das Feld ist bis zum Speichern gesperrt und lässt sich über den Zurücksetzen-Pfeil wieder freigeben. Gilt nicht für die Sampler-Markierung.
- Tags-Dialog: Neuer Knopf „Cover in die Zwischenablage kopieren“ neben „Zwischenablage einfügen“. So lässt sich das Cover eines Tracks (auch ein noch nicht gespeichertes) bei einem anderen Track einfügen. Stammt das Bild aus „Kopieren“, wird beim Speichern die Original-Bilddatei übertragen (kein Neu-Kodieren durch TrackTab).
- Zusammenführungs-Vorschläge (Genre/Album/Interpret): Der Unterschied zwischen den beiden Werten ist zeichenweise markiert (z. B. das abweichende Zeichen bei „Rhytm“ gegen „Rythm“, das Apostroph bei „Who's“ gegen „Whos“), auch im Auswahldialog.
- Auffälligkeiten: Die Filter „Cover weicht vom Rest des Albums ab“ und „Cover fehlt, andere Tracks des Albums haben eins“ zeigen auch die Tracks des Albums ohne Meldung, damit man sieht, welches Cover die anderen tragen. Jeder Filter zeigt nur Alben mit seinem eigenen Befund: „Cover fehlt“ nur Alben mit mindestens einem Track ohne Cover, „Cover weicht ab“ nur Alben mit abweichendem Cover und darin nur die Tracks, die ein Cover haben.
- Tags-Dialog: Cmd + Pfeil links/rechts blättert zum vorigen bzw. nächsten Track.
- Auffälligkeiten „Cover weicht ab“ / „Cover fehlt“: Das Auge ignoriert nur diesen Track, das Album bleibt in der Liste, bis jeder Track behoben oder ignoriert ist. Ein zweiter Knopf (Album-Symbol) ignoriert das ganze Album, also alle Tracks, die gerade diese Meldung haben (nur diese: „Cover fehlt“ ignorieren lässt „Cover weicht ab“ desselben Albums stehen); auch an Tracks ohne eigene Meldung („Cover passt“). Kommt später ein Track mit Meldung hinzu, erscheint das Album wieder. Unter „Ignoriert“ lässt sich das Ignorieren je Track oder für das ganze Album aufheben. Andere Auffälligkeiten bleiben davon unberührt.
- Tag-Änderungen gehen an Music.app: Speichern im Tags-Dialog (auch Mehrfachbearbeitung) und Schnellkorrekturen setzen Titel, Interpret, Album, Albumkünstler, Komponist, Genre, Jahr, BPM (nur ganze Zahlen), Kommentar, Tracknummer und Sampler-Markierung auch in der Music.app-Bibliothek. Alle Tracks eines Speichervorgangs gehen in einem einzigen Aufruf an Music.app. Räumt Music.app die Dateien dabei in einen neuen Ordner um, zieht TrackTab die Pfade nach (auch in Rekordbox). Nicht gefundene Tracks meldet ein Hinweis.
- Quick-Fix-Vorschau: Quick Fix für mehrere Tracks (✨ an einer Bubble der Auffälligkeiten, „Auffälligkeiten beheben“ in der Sammelleiste) zeigt vorher jede Änderung je Track mit Vorher und Nachher, wie bei Suchen & Ersetzen. Einzelne Änderungen oder ganze Tracks lassen sich abwählen. Die Vorschau ersetzt die bisherige Rückfrage.
- „Music.app abgleichen“ hat zwei Schalter zum Aufräumen der Music.app-Bibliothek: „Einträge ohne Datei entfernen“ (in Music.app mit Ausrufezeichen) und „Doppelte Einträge entfernen“ (mehrere Einträge für dieselbe Datei; einer bleibt, die Datei bleibt erhalten, Einträge in Playlisten des anderen sind gesperrt). Vor dem Entfernen zeigt eine Vorschau alle Funde.

### Changed
- Quick Fix an einer Bubble behebt nur noch diese eine Auffälligkeit, nicht mehr alle sicher behebbaren der betroffenen Tracks.
- Die Auffälligkeit „Featuring nicht in der gewählten Schreibweise“ und ihre Einstellungen (Titel-Bereinigung: Featuring-Schreibweise) sind entfernt. Die Schreibweise legt jetzt eine eigene Ersetzungsregel fest, z. B. „ft, ft., feat, featuring“ → „feat.“ im Künstler.
- Cover-Auffälligkeiten („Cover weicht vom Rest des Albums ab“, „Gleiches Cover bei verschiedenen Alben“, Sortierung nach Cover) vergleichen den Bildinhalt statt der Bilddaten. Gleiche Cover gelten jetzt auch dann als gleich, wenn Music.app sie beim Setzen neu kodiert hat (das passierte bei jedem Cover-Speichern für Tracks in der Music-Bibliothek). Die gespeicherten Werte liest die App beim nächsten Start einmalig im Hintergrund neu (rund 35 s bei 10.000 Covern), ein Scan ist nicht nötig.
- „Nach Album gruppieren“ fasst Sampler und Mehrfach-Alben zusammen: Alle Interpreten eines Samplers und alle Discs („[Disc 1]“, „[Disc 2]“) stehen unter einem Kopf, darin nach Disc und Tracknummer sortiert. Vorher bekam bei einer Compilation jeder Interpret eine eigene Gruppe. Dieselbe Gruppierung gilt in den Filtern „Cover weicht vom Rest des Albums ab“ und „Cover fehlt“, die dadurch das ganze Album zeigen. Umbenennen im Gruppenkopf gibt es nur noch bei Gruppen mit genau einem Albumnamen und Interpreten.
- Zusammenführungs-Vorschläge für Interpreten erkennen andere Trenner und Reihenfolgen: „Axwell and Ingrosso“, „Axwell & Ingrosso“, „Ingrosso x Axwell“ und „Axwell, Ingrosso“ gelten als gleich (Trenner &, and, und, x, Komma). „feat.“, „ft.“ und „featuring“ sind untereinander gleich, aber nicht gleich einer Zusammenarbeit.
- Einzelprüfungen in die Music-Bibliothek importieren geht deutlich schneller: Die Kopie, die Music.app im Medienordner anlegt, wird nicht mehr ein zweites Mal komplett gemessen, TrackTab übernimmt die Messung der Einzelprüfung (gleicher Audioinhalt). Gemessen: 4 Tracks rund 6 s → 0,2 s. Was dabei doch neu gemessen werden muss (z. B. nach einem Neustart der App), läuft parallel statt nacheinander.

### Fixed
- Tag-Abgleich mit Music.app meldete „in der Music.app nicht gefunden — dort stehen weiter die alten Tags“, obwohl Music.app die neuen Tags übernommen hatte, sobald sich dadurch Album oder Interpret änderten: Music.app liest beim Abfragen des Speicherorts die geänderte Datei neu ein und sortiert sie sofort in einen neuen Ordner um, TrackTab suchte aber am alten Pfad. Die Zeile blieb dadurch auf dem alten Pfad stehen („Datei fehlt“). Ein umsortierter Track wird jetzt an seiner Dateikennung wiedererkannt, der Pfad wird nachgezogen. Gleiches gilt beim Entfernen über den Papierkorb.
- Papierkorb ließ in Music.app Einträge ohne Datei zurück, wenn der Titel in TrackTab geändert worden war und Music.app ihn nicht übernommen hatte: Music.app wurde nur über den aktuellen Titel durchsucht. Jetzt auch über den Dateinamen und den zuletzt an Music.app gegebenen Titel, notfalls über den Pfad; bleibt der Eintrag unauffindbar, erscheint ein Hinweis.
- Quick Fix korrigierte auch Auffälligkeiten, die an diesem Track ignoriert waren (z. B. Leerzeichen am Ende eines Titels).
- Rekordbox-Pfadkorrektur ging verloren, wenn Rekordbox gerade geöffnet war: Nach Auto-Relocate, Formatwechsel und dem Umsortieren durch Music.app lag die offene Korrektur nur im Browser und war nach dem Neuladen weg. Sie wird jetzt wie beim Umbenennen vorgemerkt und über „Rekordbox abgleichen“ geschrieben.
- BPM-/Tonart-Analyse, Genre-/Stimmungs-Analyse und die Schnellkorrektur von Auffälligkeiten geben ihre Änderungen (BPM, Kommentar, bereinigte Felder) jetzt auch an Music.app. Vorher behielt Music.app den alten Stand.
- Tag-Änderungen für Music.app gingen verloren, wenn TrackTab kurz nach dem Speichern beendet wurde oder Music.app nicht antwortete. Beim Beenden wird jetzt abgeschickt, ein fehlgeschlagener Lauf wird bis zu zweimal wiederholt.
- Zusammenführen von Interpret oder Album: Sortiert Music.app die Dateien dabei um, zieht TrackTab die neuen Orte sofort nach (auch in Rekordbox). Vorher standen die Tracks als „Datei fehlt“, bis Auto-Relocate lief.
- Start und Neuladen: Die Liste erschien erst, nachdem der Vergleich mit Rekordbox fertig war. Der las nach jedem App-Start und nach jeder Änderung in Rekordbox die Analysedateien aller in TrackTab bearbeiteten Tracks neu (bei rund 100 Tracks etwa 8 Sekunden). Die Liste steht jetzt sofort, die Rekordbox-Werte (Abweichungen, Hot Cues, Tempo bearbeiteter Grids) folgen nach. Der Vergleich liest nur noch Tracks, die sich in Rekordbox geändert haben, und merkt sich das Ergebnis über einen Neustart hinweg.
- „Cover weicht vom Rest des Albums ab“ blieb stehen, obwohl alle Tracks dasselbe Cover trugen. Hatte Music.app eine Datei umsortiert und dabei neu geschrieben, übernahm TrackTab nur den neuen Pfad und die Änderungszeit, nicht das neue Cover und die Tags, und auch ein Scan las sie nicht nach. Beides wird jetzt beim Umhängen frisch aus der Datei gelesen. Bereits betroffene Tracks: markieren und „Track neu analysieren“.
- Große Importe in die Music-Bibliothek konnten nach 2 Minuten abbrechen: Die Tracks standen dann schon in Music.app, aber nicht in TrackTabs Bibliothek. Das Zeitlimit wächst jetzt mit der Zahl der Dateien.


## [2.0.0] - 2026-11-01

### Added
- Auffälligkeiten: Neue Auffälligkeit „Gleiches Cover bei verschiedenen Alben“. Meldet Cover-Bilder, die bei mindestens zwei verschiedenen Alben vorkommen (fast immer falsch eingebettet); mehrere Tracks desselben Albums mit gleichem Cover zählen nicht. Album wie in Music.app: Albumtitel + Albumkünstler (ersatzweise Interpret); Sampler mit gesetzter Compilation-Markierung zählen nur nach Albumtitel. Gemeldet werden nur die abweichenden Alben, nicht das Album mit den meisten Tracks zu diesem Cover. Zwei neue Auffälligkeiten „Cover weicht vom Rest des Albums ab“ und „Cover fehlt, andere Tracks des Albums haben eins“: das Bild, das die meisten Tracks eines Albums tragen, gilt als richtig und lässt sich per Quick Fix auf die betroffenen Tracks kopieren (bei Gleichstand, z. B. 1:1, kein Quick Fix, das Bild wählst du im Tags-Dialog). Im Tags-Dialog, auch beim Mehrfach-Bearbeiten, lässt sich die Sampler-Markierung (Compilation) setzen. Zusammenführungs-Vorschläge (Genre/Album/Interpret): Umschalter „A–Z | Vorschläge | Ausgeblendet“ im Listenkopf (wie Player/DJ/Bearbeiten), die Vorschläge stehen an der Stelle der A–Z-Liste; je Vorschlag eine Karte mit den beiden Ergebnissen als Knöpfe („Zusammenführen zu …“, ohne Zwischendialog) und Ausblenden. Ein Klick auf eine Karte zeigt zuerst die betroffenen Tracks (Vorschau, „Vorschau beenden“ an der Karte), zusammengeführt wird erst mit aktiver Vorschau; ausgeblendete Vorschläge lassen sich wieder anzeigen. Neue Spalte „Zuletzt geändert“ (Änderungszeit der Datei, Datum und Uhrzeit, sortierbar) in den Spaltenansichten und im Spalten-Menü; sie ist in bestehenden Ansichten zunächst ausgeblendet. Die Spalte Auffälligkeiten schaltet beim Klick auf die Überschrift durch die vorkommenden Auffälligkeiten (häufigste zuerst, Anzeige „2/11“): die Tracks mit der gewählten Auffälligkeit stehen vorn, nach der letzten wird zurückgesetzt. Die Spalte Cover sortiert nach Bild, und in der Auffälligkeiten-Liste mit Filter „Doppeltes Cover“ stehen gleiche Cover nebeneinander. Dafür speichert TrackTab einen Hash der Bilddaten je Datei (beim Scan, nach jedem Cover-Schreiben und einmalig für die vorhandene Bibliothek nachgetragen).
- DJ-Ansicht: Reiter Beatgrid, Phrasen, Beatjump/Loop (Beatjumps mit Label oben, Loops darunter, statt eigener Reiter Beatjumps und Cue/Loop); Memory Cue setzen mit Pfeilen und Auto Cue stehen in der Zeile der Reiter und sind in jedem Reiter erreichbar. Das Schloss zum Sperren des Beatgrids entfällt (gegen Neumessen schützt die Analyse-Sperre); Pfeile neben „Memory Cue setzen“ springen zum vorigen bzw. nächsten Memory Cue.
- DJ-Ansicht, Beatgrid: Tempo-Rampen für Übergänge mit steigendem oder fallendem Tempo (z. B. Transition-Edits 100 → 128 BPM). **Rampe Start** (letzter Schlag im alten Tempo) und **Rampe Ende** (erster Schlag im neuen Tempo) setzen je einen Tempowechsel, dazwischen gehen die Schläge weich vom alten ins neue Tempo über; Zahl der Schläge per − / +, einzelne Schläge per Ziehen im Zoom oder „Schlag hierher“ anheften, die übrigen verteilen sich neu. Beatgrid-Werkzeuge in drei Zeilen (Tempo und Tempowechsel; Raster; Rampen), in einer Rampe bleibt das Tempofeld mit dem Tempo an der Position stehen. Pfeile neben „Tempowechsel“ bzw. ⌥← / ⌥→ springen von Marke zu Marke, „Tempowechsel“ auf einer Marke entfernt sie wieder. Die Taktzählung läuft über Tempowechsel und Rampen durch wie in Rekordbox (kein Taktsprung, der beim Sync stören oder Auto Cue blockieren würde); 1.1 zählt das ganze Grid in beide Richtungen neu. Mehrere Rampen je Track sind möglich. Der aufgeklappte DJ-Editor behält beim Wechsel der Reiter und in/aus einer Rampe seine Höhe (die der höchsten Ansicht). Die Rampe schlägt ihre Schlagzahl so vor, dass das Ende auf der 1 landet, ± ändert um einen Schlag, daneben steht „Ende auf 1 ✓“ bzw. „Ende auf 3“. Wellenformen zeigen bei Tempowechseln das Anfangstempo und an Rampenbeginn und -ende das jeweilige Tempo. Nach „Rampe Ende“ legt TrackTab die Schläge der Rampe auf die Anschläge im Audio („An Audio anpassen“, auch von Hand), und alte Marken mit demselben Tempo danach fallen weg. Eigene Anker (gezogen, „Schlag hierher“, eingefügt; gefüllte Raute) bleiben beim Anpassen und bei − / + fest und verschwinden nur von Hand, eingepasste (umrandete Raute) werden ersetzt. „Schlag einfügen“ / „Schlag entfernen“ fügen an der Abspielposition einen einzelnen Schlag ein bzw. nehmen einen heraus, ohne die übrigen zu verschieben.
- Beatgrid-Analyse: Transition-Tracks mit zwei Tempi im Dateinamen („100-128 Transition“, „126-80bpm“) werden in Flex/Auto als Anfangstempo, Rampe bzw. harter Wechsel und Endtempo gemessen; der DJ-Editor zeigt den Übergang als Rampe mit angehefteten Schlägen. An 52 Tracks der Bibliothek gleich gut oder besser als die bisherige Flex-Messung, wo Flex klar besser trifft, bleibt es bei Flex. Gemessene Tracks ändern sich erst nach erneuter Analyse. Rekordbox Update schreibt jeden Rampen-Schlag mit eigenem Tempo. In Rekordbox selbst noch nicht geprüft.
- Duplikate neu gestaltet: Jede Gruppe ist eine Karte mit den Unterschieden im Kopf („Unterschiede: Album, Genre …“ bzw. „Exakt gleiche Datei“), abweichende Zellen sind gelb markiert, die Spalten folgen der Spaltenansicht. Neue Reiter „Offen“ und „Kein Duplikat“ (bestätigte Gruppen eingeklappt, „Wieder prüfen“). Je Kopie lässt sich „Behalten“ an- und abwählen (Knopf rechts in der Spalte „Öffnen“, mehrere möglich, Vorgabe = beste Kopie nach tatsächlicher Qualität – Fake/verdächtig zählt mit gemessener Bitrate – und dann Metadaten, fehlende Dateien nie); alle Knöpfe stehen fest am rechten Rand, „Übrige in Papierkorb“ legt nach Rückfrage alle anderen in den Papierkorb.
- Duplikate: Die Dauer-Toleranz steigt von 1 auf 3 Sekunden (dasselbe Lied auf Single und Sampler wird jetzt erkannt), Interpret und Titel werden locker verglichen wie bei openDJ: „feat.“ im Titel oder im Interpreten-Feld, eckige statt runder Klammern, „- Remix“ statt „(Remix)“, ein angehängtes „(Original Mix)“, Satzzeichen, Akzente und Apostrophe sowie „&“/„and“/„x“/„vs“ und die Reihenfolge mehrerer Interpreten zählen nicht (an einer Bibliothek mit 10.968 Tracks 115 statt 13 Gruppen). Die beste Kopie steht oben. Sortierung: verlustfrei, höhere Bitrate, vollständigere Tags, in Rekordbox/Music.app, größere Datei.
- Auffälligkeiten: Neue Titel-Bereinigung. Webadressen und Promo-Reste („www…“, „[Promo]“, „Downloaded from …“), Video-Wörter („(Official Video)“, „[HD]“, „(Free Download)“) sowie Unterstriche und doppelte Leerzeichen sind Quick Fixes. Tracknummer oder Interpret im Titel, Remix- und Featuring-Schreibweise (sowie, standardmäßig aus, Groß-/Kleinschreibung und typografische Anführungszeichen) werden nur gemeldet, der bereinigte Wert steht als Vorschlag da. Jede Regel ist unter Einstellungen → Dateinamen → Titel-Bereinigung schaltbar; die Wortlisten (Promo-Wörter, Domain-Endungen, zu löschende Begriffe, Remix-Kennwörter) sind ergänzbar, Remix- und Featuring-Schreibweise, Groß-/Kleinschreibung und Anführungszeichen haben eine wählbare Zielform, doppelte Unterstriche werden zu „ - “ (einstellbar). Der Tags-Dialog bietet unter Titel, Interpret und Album den bereinigten Wert als Vorschlag an; die Titelschreibweise macht aus „don't“ nicht mehr „Don'T“.
- Tags-Dialog: Änderungen bleiben beim Blättern (Vorheriger/Nächster) je Track vorgemerkt und stehen beim Zurückblättern wieder da. „Speichern (N)“ zählt die Tracks mit Änderungen und schreibt alle auf einmal, „Abbrechen“ verwirft alle. Geänderte Felder sind eingefärbt; ein Pfeil am Label setzt einzelne Felder (auch Cover und eigene Tags) auf den ursprünglichen Wert zurück, z. B. nach dem Übernehmen eines Online-Vorschlags.
- Tags-Dialog: Schreibgeschützte Dateien (im Finder „Geschützt“ oder ohne Schreibrechte) werden vorab erkannt. Felder, Cover, Online-Suche und Umbenennen sind dann gesperrt, eigene Tags bleiben bearbeitbar; im Mehrfach-Modus werden geschützte Dateien übersprungen. Schreibfehler melden den Grund statt „Operation not permitted“.
- Bearbeiten: „Aus Playlist entfernen“ steht als Symbol in der Zeile neben „Zur Playlist hinzufügen“ statt im „…“-Menü.
- DJ-Ansicht: Läuft ein Track im Player-Balken, klappt der Wechsel zu DJ ihn auf; die Wiedergabe hält an und der Editor steht an derselben Stelle. Beim Zurückwechseln steht der Player-Balken an der Stelle des Editors.
- Spaltenauswahl als Symbol ganz rechts in der Suchleiste (in DJ gesperrt) statt eigener Leiste über der Tabelle.
- Suchleiste: alle Knöpfe so hoch wie das Suchfeld; der aktive Ansichtsknopf (Player/DJ/Bearbeiten) ist nicht mehr fett, die Knöpfe springen beim Umschalten nicht mehr.
- Shops: YouTube als neuer Standard-Shop. Alle Shops zeigen ihr Favicon; TrackTab holt es einmal von der Seite und speichert es lokal (nur Hosts aus der Shop-Liste, nur öffentliche Adressen, kein SVG). Lädt es nicht, bleibt das bisherige Symbol bzw. der Buchstabe. Wer die Shop-Liste schon einmal gespeichert hat, trägt YouTube von Hand nach.
- Neue Spalte „Track – Interpret“ (Titel und Interpret in einer Zelle, darunter Format und Bitrate mit „Pfad kopieren“ und „Im Finder zeigen“) wie in der DJ-Ansicht, jetzt in jeder Ansicht über die Spaltenauswahl wählbar; im Player die Vorgabe.
- Standard-Spaltenansichten wie in Apple Music: „Standard – Bearbeiten“ und „Standard – Player“ gelten für alle Listen ohne eigene Spaltenansicht in der jeweiligen Ansicht. Eine eigene Spaltenansicht einer Liste gilt in Bearbeiten und Player. Die frühere globale „Standard-Spaltenansicht“ entfällt; ihre Spalten werden einmalig nach „Standard – Bearbeiten“ übernommen, die Ansicht selbst bleibt gespeichert.
- Player-Zeile: kein „…“-Menü mehr; in einer offenen Playlist (TrackTab, Rekordbox, Music.app) steht „Aus Playlist entfernen“ als Knopf neben „Zur Playlist“.
- Zeilen-Play-Knopf wird beim Abspielen zum Pausensymbol; im Player pausiert ein Klick auf den laufenden Track, statt ihn neu zu starten.
- Seitenbaum überarbeitet: TrackTab, Music App und Rekordbox sind Abschnittsköpfe, die sich per Klick ein- und ausblenden lassen. Jede Liste trägt ein farbiges Quadrat (ohne Farbe hellgrau), Ordner zeigen offen/zu. Neu anlegen und M3U-Import liegen im „…“-Menü von TrackTab (die Knöpfe im Kopf entfallen), die Menüs sind in beschriftete Gruppen gegliedert. Ein aufgeklappter Music-/Rekordbox-Ast lädt seine Listen von selbst, auch beim Start.
- Feste Ansichten (Alle, Genre, Album, Duplikate …) und der Ordner Prüflisten verhalten sich wie eigene Listen: verschiebbar auch in Ordner, Farbe änderbar; der Ordner Prüflisten lässt sich zudem umbenennen und nimmt eigene Playlisten auf. Status-Listen behalten Name, Symbol und Statusfarbe.
- Neue feste Ansicht „Zuletzt hinzugefügt“ (alle Tracks, nach „Hinzugefügt“ absteigend).
- Rechtsklick auf Tracks und Listen im Baum öffnet dasselbe Menü wie „…“.
- Spaltenbreite per Doppelklick auf den Rand der Überschrift an den breitesten Eintrag anpassen.
- Ladeplatzhalter passend zur Ansicht (Bearbeiten, Player, DJ) für Tabelle und Baum; Nachladen und Wechsel der Playlist zeigen Platzhalter statt einer leeren Fläche.
- Statistik, Quellen und Datei öffnen sind in allen drei Ansichten erreichbar; „Datei öffnen“ und „Bibliothek scannen“ wechseln dafür nach Bearbeiten.
- Eigene Tooltips im Stil von Tippy.js (Titel fett, Erklärung darunter); Einstellungen: kurze Hilfetexte als ?-Symbol am Label.
- Einstellungen als Seitennavigation mit Suche statt Akkordeons.
- Suchen und Sortieren in großen Tabellen deutlich schneller (vorberechnete Sortierschlüssel, zwischengespeicherter Suchbereich je Zeile, gemessen an 10.822 Zeilen: Wertvorschläge der Suche 161 → 8 ms, Sortierung nach Datei 54 → 32 ms).
- Tabelle: Eine Liste zeigt zuerst 20 statt 150 Tracks, „weitere laden“ und Endlos-Scrollen holen je 20 nach. Die Aktionsspalte („Öffnen“) wird nur für Zeilen im und nahe am Fenster gebaut, der Rest beim Scrollen; alle Zeilenaktionen laufen über einen gemeinsamen Klick-Handler statt rund 35 je Aufbau, und Icons stehen einmal im Dokument statt in jeder Zeile ausgeschrieben. Gemessen an 10.940 Tracks: Listenwechsel „Alle“ 143 → 39 ms, „Album“ 230 → 60 ms, Tastendruck in der Suche rund 110 → 22 ms; bei 150 geladenen Zeilen kostet ein Neuaufbau 59 statt 110 ms. Die tolerante Wortsuche rechnet rund viermal schneller bei identischen Treffern (20 Testabfragen zusammen 3,3 → 0,7 s).
- Listen Album, Künstler und Genre: Die Leiste mit allen Werten wird nicht mehr bei jedem Klick neu aufgebaut, sondern nur nach einer Änderung der Daten; bei langen Listen zeichnet der Browser nur die sichtbaren Buchstaben-Abschnitte. Die Zusammenführungs-Vorschläge werden einmal berechnet statt bei jedem Klick und deutlich schneller (gemessen an 7.043 Alben: 6,0 → 0,1 s, an 5.567 Interpreten 3,9 → 0,15 s, gleiche Vorschläge).
- Wellenform: Zeichnen aus einer gemeinsamen Bildschleife, Balken in einer zwischengespeicherten Ebene, Cue-Marker behalten beim Abspielen ihre Farbe.
- Server: gzip für große Antworten (Report 9,8 → 2,5 MB), Freigabe-Cache für reine Ausliefer-Endpunkte, Report-Neubau gebündelt im Hintergrund.
- Neue Auffälligkeit „Tonart-Schreibweise weicht von der Einstellung ab“ mit Quick Fix (gleicht die Schreibweise in der Datei an). Der Hinweis unter Einstellungen → Tonart-Feld hat dazu einen Link „Anzeigen“, der die betroffenen Dateien in der Liste Auffälligkeiten öffnet.
- DJ-Ansicht, Sammelleiste: „BPM & Tonart“ und „Genre & Stimmung“ analysieren für markierte Tracks (dieselben Analysen wie in Bearbeiten).
- Smart Playlists: neue Regel „Playlist ist in / ist nicht in …“, z. B. „alle House-Tracks, die noch nicht in Set Freitag stehen“. Wählbar sind alle eigenen Listen, auch Merklisten, andere Smart Playlists und Ordner.
- DJ-Ansicht: Spalten „#“ (Reihenfolge in der Playlist, nur in eigenen Playlisten) und „Hinzugefügt“, beide sortierbar. Markierte Tracks lassen sich über die Sammelleiste aus der geöffneten Playlist entfernen (mit Rückgängig, die Dateien bleiben).
- Auto Cue (aus dem Projekt rekordbox-autocue-tool übernommen): setzt in der DJ-Ansicht Hot Cues und Memory Cues für den offenen Track (Cue/Loop und Info, mit Rückgängig) oder für markierte Tracks (Sammelleiste). Grundlage sind Beatgrid und Phrasen von TrackTab; fehlen sie, werden die aus Rekordbox übernommen, sonst wird vorher gemessen. Die Cues ersetzen die bisherigen und liegen in TrackTab, nach Rekordbox gehen sie mit Rekordbox Update. Eigene Einstellungsseite „Auto Cue“ mit Phrasen-Schalter, Memory-Budget, Konfidenz je Stelle und Slot-Belegung (Hot A–H, Memory 1–10: Rolle, Regel oder automatisch, Name, Rekordbox-Farbe). Läuft ohne librosa und LightGBM (eigener Nachbau, gegen das Original geprüft: 99 % gleiche Cues bei gleichem Grid). In Rekordbox selbst noch nicht geprüft.
- Auto Cue selbst trainieren, direkt in der App: Einstellungen → Auto Cue → „Training“ lernt aus den eigenen Hand-Cues einer Playlist und misst an einer zweiten (Prüfliste), mit Fortschritt je Schritt, Restzeit und Abbrechen; der Stand steht auch bei geschlossenen Einstellungen unter dem Titel. Was gelernt wird, kommt aus der Slot-Belegung – derselben, nach der Auto Cue setzt: Hot Cues mit Rolle werden aus den eigenen Hot Cues gelernt, Drop 1, Break 2 und Outro auf Memory-Zeilen aus den eigenen Memory Cues, Regeln werden gerechnet. Pflicht sind nur der letzte Drop (Drop 2) und Break 1 als Hot Cue; was sonst nicht gecuet ist, lernt das Modell nicht, Auto Cue sucht es dann über die Strukturanalyse (Outro per Regel). Ohne Memory Cues bricht das Training nicht mehr ab. Abstände wie „Break 1 mindestens 40 Takte vor Drop 2“ lernt ein solches Training aus den Daten. Dasselbe im Entwicklungsordner per `./run.command autocue-train` (`autocue-train.yaml`, neu `label_slots` und `name`). LightGBM ist dafür jetzt in der App enthalten (wird nur beim Training geladen); wo es sich nicht laden lässt (älteres macOS), bietet die App kein Training an. Von Auto Cue gesetzte Cues fließen nie als Hand-Cues zurück ins Training. Ein Training in der App ist bisher nur an einer Kopie der Bibliothek und mit wenigen Tracks durchgelaufen.
- Auto-Cue-Training: Playlisten-Auswahl wird bei jedem Öffnen der Einstellungen neu aufgebaut (eben angelegte stehen sofort drin) und enthält auch smarte Playlisten.
- Einstellungen → Auto Cue: Slot-Belegung in zwei Blöcke geteilt (Hot Cues, Memory Cues), je mit eigenem Speichern und „Standard wiederherstellen“.
- Auto Cue: Sicherheit je Stelle als fünf Stufen (Sehr sicher, Sicher, Normal, Riskant, Sehr riskant) statt einer Zahl; gespeicherte Werte werden übernommen. „Memory Cues höchstens“ entfällt, es sind fest 10 wie in Rekordbox.
- Auto Cue: Von Hand bearbeitete Phrasen gelten als fester Indikator – Drops, Breaks und Outro rasten auf ihre Grenzen ein, wenn diese sauber auf einer Takt-1 liegen. Der Schalter „Phrasen als Hinweis“ betrifft nur noch automatisch gemessene Phrasen.
- Auto Cue: Das Outro wird bis kurz vor dem Ausklang gesucht statt höchstens 32 Takte nach dem letzten Drop; ist der Rest kurz, wird es kurz oder entfällt. Ein eigenes Training lernt den üblichen Abstand aus den eigenen Outro-Cues.
- Auto-Cue-Modelle verwalten: Einstellungen → Auto Cue → „Modelle“ listet beliebig viele eigene (Name, Datum, Tracks, Ergebnis auf der Prüfliste, gelernte Cue-Konvention). Ein mitgeliefertes Modell gibt es nicht: Jede Installation trainiert ihr eigenes nach den eigenen Cues oder importiert eines als ZIP; bis dahin ist Auto Cue gesperrt, Slot-Belegung und Training bleiben bedienbar. Es gilt das ausgewählte, das erste wird automatisch ausgewählt; umbenennen, als ZIP exportieren, ZIP importieren, löschen. Eine frühere Wahl „mitgeliefertes Modell“ wird durch das neueste eigene ersetzt. „Slot-Belegung des Modells übernehmen“ passt die Slot-Belegung an die Konvention eines Modells an. Ein früher geladenes eigenes Modell wird einmalig in die Liste übernommen und bleibt ausgewählt, wenn es galt.
- Auto Cue setzt im Ausklang am Trackende (Hall-/Delay-Rest, erkannt am Pegel, bei von Hand bearbeiteten Phrasen an deren Grenze) keine Cues mehr; das Training zählt Hand-Cues dort nicht.
- Beatgrid aus Rekordbox übernehmen: Fehlt TrackTabs eigenes Beatgrid, wird das aus Rekordbox samt Phrasen als eigenes gespeichert (beim Öffnen im DJ-Editor, vor Auto Cue und nach „Rekordbox abgleichen“ im Hintergrund). Eine eigene Messung ersetzt es später.
- Behoben: Nach dem Rekordbox-Abgleich meldeten rund drei Viertel der Tracks beim Öffnen „Phrasen in Rekordbox geändert“, obwohl sich dort nichts geändert hatte. Ursache war eine geänderte Lesart der Up-Nummern in TrackTab; der festgehaltene Stand wird jetzt still auf die aktuelle Lesart gebracht.
- DJ-Ansicht, Sammelleiste: „Zu Rekordbox hinzufügen“ für mehrere Tracks (schon vorhandene werden übersprungen) und „Beatgrid + Phrasen“ in einem Durchgang.
- Einstellungen: Beatgrid & Phrasen stehen jetzt unter DJ-Ansicht.
- „Zu Rekordbox hinzufügen“ in der DJ-Ansicht schreibt Beatgrid, Phrasen, Cues, Wellenformen und Cover direkt, Rekordbox muss den Track nicht erst analysieren. In Rekordbox und per USB-Export geprüft (AIF, FLAC, M4A, WAV, MP3); Flex-Tempo noch nicht gesondert. Bei seltenen MP3-Köpfen bleibt es bei Tags und Cues.
- DJ-Ansicht: feste Phrasenfarben je Art und Nummer, für Rekordbox-Phrasen und die eigene Analyse.
- DJ-Ansicht: Zoom und Gesamtansicht reichen einen Takt über Anfang und Ende hinaus. Das Beatgrid bleibt im Track; ein Schlag knapp vor dem Ton steht am Anfang, sodass sich ein Cue auf den ersten Schlag setzen lässt.
- DJ-Ansicht: Sammelaktionen für markierte Tracks: Rekordbox laden, Rekordbox Update, Beatgrid-Analyse und Phrasen-Analyse (gesperrte überspringen).
- „Rekordbox Update“ sperrt den Track für die Analyse, in TrackTab (Beatgrid und Phrasen) und in Rekordbox. Noch nicht in Rekordbox selbst geprüft.
- Der Rekordbox-Status (Logo mit Umrandung) steht auch in der Spalte Rekordbox von Bearbeiten und Player. Bei einer Abweichung steht darunter, was abweicht (Beatgrid, Phrasen, Cues).
- Neue Auffälligkeit: Tempowechsel im Beatgrid steht nicht im Titel, mit Autofix (z. B. „Titel (130 → 150 → 110 BPM)“, alle Wechsel in Track-Reihenfolge). Greift bei Tracks, die einmal im DJ-Editor geöffnet waren. Erkannt werden auch die üblichen Schreibweisen aus DJ-Edits („(128 - 80 BPM)“, „100-128 Transition“, „(DJ Rukus 100 128 Transition)“, „126 To 70 BPM“): steht der Wechsel so im Titel, meldet TrackTab ihn als nicht einheitlich, und der Autofix ersetzt die Angabe samt dem Wort „Transition“ durch das einheitliche Format, statt eine zweite anzuhängen. Im Tags-Dialog schreibt eine Schaltfläche über dem Titel ihn ebenso um, ein zweiter Klick nimmt es zurück.
- DJ-Editor: eine mit der Maus angeklickte Phrase lässt sich wieder in jeder Ansicht (auch Beatgrid) mit Entf/⌫ löschen; die beim Abspielen mitlaufende Markierung löscht die Taste nicht.
- Suche: Schalter `/Tempowechsel` (in der erweiterten Suche unter „Mix“, auch im Liederpool des Playlist-Generators und als Smart-Playlist-Regel; dort neu auch „Cover“ und „Hot Cues“ wie `/Cover` und `/HotCues`) zeigt Tracks mit Tempowechsel: im Beatgrid oder „Transition“ bzw. eine Tempo-Folge wie „100-128“ in Titel oder Dateiname.
- Playlist-Generator: Bei Tracks mit Tempowechsel prüft die BPM-Regel das Tempo am jeweiligen Ende (Transition 100 → 128 passt hinter einen 100er und vor einen 128er) statt das BPM-Tag; die Slot-Liste zeigt „100→128“.
- DJ-Editor: Klang des Metronoms wählbar (Piep, Klick, Woodblock, Rimshot, Cowbell, Hi-Hat) unter Einstellungen → DJ-Ansicht, mit Probehören beim Umschalten; alle Klänge deutlich lauter und gleich laut, der Track tritt bei eingeschaltetem Metronom etwas weiter zurück.
- DJ-Editor, Info: Beatgrid-Analyse, Phrasen-Analyse und beides zusammen als eigene Knöpfe.
- Phrasen-Analyse misst auf dem vorhandenen Beatgrid (Bearbeitung, Übernahme aus Rekordbox oder eigene Messung), statt ein eigenes zu suchen. Damit gibt es Phrasen auch für Tracks ohne eindeutiges Tempo (Übergänge, Tempowechsel), sobald das Grid von Hand gesetzt ist; auch „Beatgrid + Phrasen“ fällt dann darauf zurück und meldet es. Bei gleichmäßigem Tempo an drei Tracks geprüft: dieselben Phrasen wie vorher.
- DJ-Editor, Phrasen ohne vorhandene Phrasen: „Teilen“ legt beide Hälften an (vorher nur ab der Abspielposition, der Anfang blieb leer), die leere Liste bietet „Phrase anlegen“ und „Phrasen-Analyse“ an.
- Phrasen rasten am Beatgrid ein: bei einer Analyse gegen ein gesperrtes Grid, bei einer Grid-Analyse auch gesperrte Phrasen, und nach Änderungen von Hand. In der DJ-Ansicht gilt eine Analyse sofort als Stand des Tracks.
- DJ-Ansicht, Memory Cues: zehn feste Plätze, nach dem Löschen rückt der nächste nach. Ein Hot Cue an derselben Stelle wird angezeigt. Aus einem aktiven Loop entsteht ein Active Memory Loop (rot), ein Klick aufs Symbol wechselt zum normalen (orange). Läuft der Track über einen Active Memory Loop, greift er von selbst. Der Cue an der Abspielposition (ein Schlag davor bis ein Takt danach) ist in der Liste mit einem dunkleren Ring um den Farbpunkt markiert. Nach Rekordbox gehen beide Varianten so, wie Rekordbox sie selbst speichert (an je einem Beispiel abgelesen).
- Rekordbox abgleichen lädt Beatgrid, Phrasen und Cues nach TrackTab, soweit dort noch nichts steht. Spätere Änderungen in Rekordbox überschreiben nichts mehr automatisch: sie werden angezeigt und nur per „Rekordbox laden“ übernommen.
- Spalte Music: Logo wie bei Rekordbox, farbig in Music.app, sonst grau.
- Spalte Rekordbox: Sortieren in vier Stufen (in Rekordbox, grün, rot, nicht in Rekordbox jeweils zuerst).
- Listen: eigene Farbe über das Plus an letzter Stelle der Farbauswahl.
- Rekordbox-Sicherung vollständig: Sie enthält jetzt auch, was Rekordbox noch nicht in die Hauptdatei übernommen hat (die Nebendatei `master.db-wal`). Vorher fehlte darin alles seit dem letzten Abgleich in die Hauptdatei. Eine Sammelaktion sichert einmal statt je Track.
- „Rekordbox Update“ für viele Tracks deutlich schneller: ein Aufruf je zehn Tracks statt zwei je Track, der Versatz zu Rekordbox wird gemerkt statt jedes Mal neu gemessen. An 20 Tracks gemessen (Kopie der Bibliothek): vorher rund 2 s je Track, jetzt 0,7 s beim ersten und 0,2 s bei jedem weiteren Lauf.
- Ein Weg nach Rekordbox: Ziehen auf eine Rekordbox-Playlist (und der Knopf für die Ziel-Playlist) bringt bei neuen Tracks Beatgrid, Phrasen, Cues und Cover aus TrackTab mit. Stehen Tracks schon in Rekordbox, wählt man in einer Liste, welche TrackTabs Fassung bekommen; vorab angehakt sind die abweichenden. Dieselbe Liste gibt es als „Mit TrackTab abgleichen …“ je Rekordbox-Playlist. „Zu Rekordbox hinzufügen“ in der DJ-Ansicht bleibt (nur Sammlung) und erscheint in der Leiste nur noch, wenn ein ausgewählter Track dort fehlt. An einer Kopie der Bibliothek geprüft, nicht in Rekordbox selbst.
- Verknüpfte Playlisten: Eine TrackTab-Playlist oder Smart Playlist lässt sich mit je einer Playlist in Music.app und Rekordbox verknüpfen (oder dort neu anlegen); die Ziele wählt man im Playlist-Baum des jeweiligen Programms. Hinzufügen und Entfernen gilt dann überall, die Reihenfolge bestimmt TrackTab. Abgleich beim Öffnen, nach Änderungen, beim Start und per Knopf; Rekordbox wird nachgeholt, wenn es lief. Smart Playlists füllen die verknüpften Listen nur nach außen. Rückfrage bei fehlenden Music-Tracks und bei vielen Entfernungen. Rekordbox an einer Kopie geprüft, Music.app mit einer Test-Playlist an der echten Mediathek (der Import selbst nicht, nur die Rückfrage und das Weglassen).
- Playlisten und Ordner in Rekordbox und Music.app per Drag & Drop im Baum verschieben (in Ordner, davor/dahinter, in Rekordbox auch zurück auf die oberste Ebene). Während einer Änderung bleibt der Baum aufgeklappt, der Ast ist ausgegraut und gesperrt, die betroffene Playlist pulsiert. Rekordbox an einer Kopie, Music.app mit Test-Ordnern geprüft.
- Playlisten in Rekordbox und Music.app direkt in TrackTab anlegen, umbenennen und löschen (auch Ordner), Tracks per Drag & Drop hinzufügen und über die Leiste entfernen, in Bearbeiten wie in der DJ-Ansicht. Rekordbox löscht dabei wie Rekordbox selbst (die Einträge bleiben als gelöscht markiert stehen). Smart Playlists bleiben nur zum Ansehen. Rekordbox an einer Kopie geprüft, Music.app an der echten Mediathek mit einer Test-Playlist (anlegen im Ordner, umbenennen, hinzufügen, entfernen, löschen). Die Oberfläche für Music.app (Ziehen, Menü, Import-Rückfrage) ist noch nicht im Browser durchgeklickt.
- Ansicht „DJ“ neben Bearbeiten und Player: zeigt TrackTabs eigene Listen und die aus Music.app und Rekordbox (dort nicht in TrackTab vorhandene Titel markiert wie in Bearbeiten, ohne Editor) in einer festen Liste (Cover, Track und Interpret, Dauer, Tonart, BPM, Energie, Tags). Beim Aufklappen öffnet sich ein Editor mit Gesamtansicht und Zoom-Wellenform, acht Hot Cues, bis zu zehn Memory Cues, Farbwahl, Loops bis 64 Schläge ohne Lücke (Web Audio), Beatgrid- und Phrasen-Bearbeitung per Ziehen, Cue-Taste wie am Player, Quantisieren, Metronom, Rückgängig und Tastenkürzeln. Ausgangspunkt sind die Daten aus Rekordbox oder der eigenen Analyse; Änderungen liegen in der TrackTab-Datenbank, nie in der Datei.
- Waveform der DJ-Ansicht: eigene Einstellungen für die Quelle (Rekordbox mit TrackTab als Rückfall oder nur TrackTab) und die Farbe (Standard, RGB, 3-Band), die tatsächliche Quelle zeigt ein Symbol im Zoom. Die Fläche ist einstellbar (dunkel, hell, UI-Farbe), die Kontur feiner, und bei tiefem Zoom erscheinen die einzelnen Schwingungen des Tons.
- Bearbeiten und Player erzeugen die farbige Wellenform (RGB, 3-Band) jetzt immer selbst, also auch für Tracks, die Rekordbox nicht kennt. Die Farbe wird in der Form der grauen Wellenform weich eingeblendet. Die Einstellung „Waveform-Farbe“ liegt unter Darstellung, Beatgrid, Phrasen und Zoom gibt es dort nicht mehr.
- Loops mit 1/2, 1/4 und 1/8 Schlag und den Tasten I, O, P. Metronom hörbar gemacht.
- Phrasen hängen am Beatgrid: Verschieben oder Dehnen nimmt sie mit.
- DJ-Ansicht: Taste X teilt die Phrase am nächsten Beatgrid-Marker (mit Shift am nächsten Takt 1, per Knopf mit Wahltaste genau an der Abspielposition), auch ohne Q. Hält man eine Beatjump-Taste (A, S, D, F, G, H) einen Moment, erscheint die Sprungweite leicht durchscheinend über der Listenspalte, Wellenform und Tracks bleiben frei.
- DJ-Ansicht: Dateien öffnen wie in Bearbeiten, per Ordner-Symbol oder Drag&Drop. Die Einzelprüfung steht dort mit allen Funktionen zur Verfügung.
- Beatjumps im eigenen Reiter, per Tastatur Buchstabe halten und Pfeiltaste (A 64, S 32, D 16, F 8, G 4, H 2). TAP geht nur bei laufendem Track. Die Spalte BPM der DJ-Liste ändert sich nur bei einem wirklich abweichenden bearbeiteten Tempo und wird rot, wenn das Tempo der Datei nicht zum Beatgrid passt. Neue Spalte Rekordbox: Logo farbig oder grau je nach Sammlung, grün oder rot umrandet je nachdem, ob TrackTab und Rekordbox übereinstimmen.
- Analyse-Sperre in der DJ-Ansicht, je Beatgrid und Phrasen: Eine Bearbeitung sperrt das jeweilige Feld für die Analyse, die Beatgrid-Sperre auch für BPM und Tonart. Die Sperren lassen sich von Hand freigeben und setzen. Sie gilt nur in TrackTab, Rekordbox' eigene Analyse-Sperre wird noch nicht gelesen oder geschrieben.
- Abgleich mit Rekordbox in der DJ-Ansicht: „Rekordbox laden“, „Rekordbox Update“ (schreibt Cues, Loops, Beatgrid und Phrasen nach Rekordbox, mit Sicherung) und „Zu Rekordbox hinzufügen“. Ändert sich ein bearbeiteter Teil zwischendurch in Rekordbox, fragt TrackTab nach. Das Ergebnis ist bisher nur an einer Kopie der Bibliothek geprüft, nicht in Rekordbox selbst.
- Beatgrid & Phrasen (Testfunktion): TrackTab erkennt Tempo, Takt und Abschnitte eines Tracks selbst, wahlweise mit festem Tempo (Normal), mit Tempowechseln (Flex) oder automatisch (Auto). Beatgrid und Abschnitte erscheinen in der Wellenform und lassen sich getrennt ein- und ausblenden; als Quelle ist „Rekordbox, sonst TrackTab“, „Nur Rekordbox“ oder „Nur TrackTab“ wählbar. Es wird nichts in die Datei oder nach Rekordbox geschrieben.
- Wellenform-Zoom im Player: bis 64-fach, die Breite bleibt, der Track läuft unter der mittigen Abspielposition durch. Die Lage gegenüber dem hörbaren Ton ist im echten Abspielen noch nicht geprüft.
- Neu laden während der Wiedergabe: Cmd+R, Cmd+Shift+R und F5 sowie der Link „Seite neu laden“ nach einem Scan oder einer Backup-Wiederherstellung fragen erst nach, solange ein Track oder eine Stem-Hörprobe läuft; „Abbrechen“ lässt die Wiedergabe ungestört weiterlaufen. Beim Reload-Knopf des Browsers, beim Schließen des Tabs und bei Cmd+R über einem offenen Dialog erscheint stattdessen der Hinweis des Browsers (dieser Weg ist noch nicht im echten Browser geprüft). Läuft nichts, wird nie gefragt. Das automatische Neuladen nach dem Speichern von Einstellungen und beim Beenden fragt nicht nach.
- Das Neuladen durch Ziehen über den oberen Fensterrand ist abgestellt, damit es die Wiedergabe in Safari nicht ohne Rückfrage beendet. Noch nicht in Safari geprüft.

- Sammelleisten in Bearbeiten, Player, DJ und den Einzelprüfungen sind in beschriftete Gruppen geordnet (Warteschlange, Playlisten, Merken, Rekordbox, Analyse, Bearbeiten, Prüfung, Öffnen, Export, Löschen), das Menü ⋮ einer Zeile in dieselben Gruppen mit Überschriften. Die DJ-Leiste zeigt Symbole statt Textknöpfen wie in Bearbeiten.
- Eigene Tooltips statt der Browser-Hinweise: erscheinen schneller, beim Gleiten über eine Leiste sofort, bei vielen Aktionen mit kurzer Erklärung in einer zweiten Zeile.
- Bearbeiten: Rekordbox laden, Rekordbox Update und Zu Rekordbox hinzufügen jetzt auch hier (Sammelleiste und Menü ⋮), „Aus Rekordbox entfernen“ steht in der Gruppe Rekordbox. Beatgrid, Phrasen und beides als drei eigene Aktionen. Neu: „Als Nächstes abspielen“ für mehrere Tracks.
- DJ-Ansicht: Menü ⋮ am Zeilenende (Playlisten, Rekordbox, Analyse, Tags bearbeiten, Datei, Löschen), Sammelleiste zusätzlich mit „Zur Playlist hinzufügen“ und „Aus Rekordbox entfernen“; die Warteschlange entfällt dort.
- Player: Menü ⋮ und Sammelleiste können Tracks aus der geöffneten Playlist entfernen.
- Aus einer Music-Playlist entfernen geht auch über das Menü ⋮ einer Zeile, mit eigenem Symbol. Tracks, die nur in Rekordbox stehen, haben in Bearbeiten jetzt ebenfalls ein Menü ⋮ (aus der Playlist bzw. aus Rekordbox entfernen).
- „Aus Rekordbox-Sammlung entfernen …“ heißt jetzt „Aus Rekordbox entfernen …“.
- Sammelleisten: Gruppen-Überschriften stehen auf einer Höhe, Symbole größer und mit mehr Abstand. Neue Symbole: Beatgrid (Spalten), Phrasen (Zeilen), Beatgrid & Phrasen (Raster), Bitrate korrigieren, Format konvertieren und Track neu analysieren.
- Tracks lassen sich auf den Knopf Warteschlange ziehen und werden hinten angehängt.
- Titelzeile: Der Zähler der Auffälligkeiten neben dem Titel entfällt (dafür gibt es die Spalte Auffälligkeiten); die Merklisten-Badges haben leicht abgerundete Ecken wie die Stimmungs-Badges statt Pillenform.
- Scan-Dialog: „Lautheit Scan“ und „Cutoff Scan“ sind standardmäßig ausgeschaltet.
- Konverter übernimmt jetzt auch Tonart und Stimmung in die neue Datei (bisher gingen beide verloren). Die Tonart bleibt in der Schreibweise des Originals; fehlt sie dort, kommt sie aus TrackTabs Datenbank.
- Konverter: neues Ziel **AAC 256 kbit/s** (`.m4a`, Apples Encoder wie Music.app) neben MP3 320 und AIFF. Erlaubt aus verlustfreien Dateien und aus verlustbehafteten ab 256 kbit/s; Tags und Cover werden übernommen.
- AAC-Neukodierung (Bitrate korrigieren, Konverter, calibrate) nutzt automatisch Apples Encoder wie Music.app, über `afconvert` aus einer verlustfreien Zwischenstufe in Gleitkomma (ffmpegs eigene Anbindung an Apples Encoder nimmt nur 16 Bit an und übersteuert laute Quellen hörbar), mit Rückfall auf ffmpegs `aac`. Die neue Datei trifft die Zielbitrate genau. Die Einstellung „AAC-Encoder“ entfällt.
- AAC-Erkennung an Apples Encoder kalibriert (`cutoff_classes.aac`, vorher ungeprüfte Platzhalter): calibrate erkennt AAC-Zweitkodierungen jetzt in 18 von 18 Fällen (vorher 1 bzw. 7 von 18). Nie geänderte alte Platzhalterwerte in den eigenen Einstellungen werden automatisch durch die neuen ersetzt.
- Scan holt ausgelassene Messungen nach: Tracks, die ohne Cutoff bzw. ohne Lautheit gescannt wurden (Verdikt „unbekannt“, kein LUFS-Wert), misst der nächste Scan mit eingeschaltetem Schalter nach, auch wenn sich die Datei nicht geändert hat. Fehlgeschlagene Lautheitsmessungen werden erneut versucht. Bisher blieben solche Tracks bis zu einem vollständigen Scan ohne Wert.
- Markierte Tracks bleiben beim Wechsel zwischen Bearbeiten, Player und DJ markiert (bisher wurde die Auswahl verworfen).
- DJ-Ansicht: Sammelleiste mit denselben Aktionen wie Bearbeiten (Tags, Konvertieren, Bitrate, Umbenennen, Prüfung, Mixed In Key, ZIP, Löschen), ohne Warteschlange, mit Auto Cue.
- Entfernt: feste Rekordbox-Ziel-Playlist (Einstellung „Rekordbox-Playlist“ und der Rekordbox-Knopf je Zeile und in der Sammelleiste). In eine Rekordbox-Playlist kommen Tracks per Drag & Drop, in die Sammlung über „Zu Rekordbox hinzufügen“. Die Rekordbox-History in der Statistik hängt jetzt an der Auswahl von Rekordbox statt an der Ziel-Playlist.
- Playlist-Generator: Die Waveform je Slot ist farbig nach der Einstellung Wellenform (RGB oder 3-Band), zeigt Hot Cues und Memory Cues (eigene Bearbeitung vor Rekordbox) und darunter eine Leiste mit TrackTabs Phrasen. Etwas höher als bisher (40 statt 34 px).
- Einstellungen ruhiger: Kurze Hinweise zu einem Feld stehen hinter einem ? am Namen und erscheinen als Tooltip (auch per Klick und Tastatur); die Suche findet sie weiter. Lange Erklärungen, Beispiele, Warnungen und Voraussetzungen bleiben sichtbar. „Standard wiederherstellen“ ist ein schlichter Knopf „Zurücksetzen“ ohne Rahmen.
- Auffälligkeiten: Einzelne Auffälligkeiten lassen sich je Track ignorieren (und wieder zulassen); ignorierte erscheinen grau in einer eigenen Bubble und zählen nicht mehr mit.
- Einstellungen → Allgemein: Tastaturlayout (Automatisch, QWERTZ, QWERTY, AZERTY) für die Tastenkürzel der DJ-Ansicht. Die Kürzel hängen an der Tastenposition statt am Zeichen (Schleifen und Sprünge liegen auf jedem Layout in derselben Reihe), nur die Beschriftung wechselt.
- Update-Hinweis zeigt die Änderungen in der Sprache der Oberfläche (deutsch aus `changelog.de.md`, sonst englisch).
- Dokumentation zweisprachig: `readme`, `manual`, `installation`, `quickstart` und `changelog` gibt es auf Englisch (Standard) und Deutsch (`*.de.md`), gegenseitig verlinkt. `handbuch.md` heißt jetzt `manual.md`, `technische_funktionen.md` jetzt `technical_functions.de.md`.

### Fixed
- Ausgeblendete Tracks: Beim waagrechten Scrollen schienen andere Zellen durch (doppelte Icons, heller Streifen), und in Duplikate rutschte „Behalten“ über die Checkbox. Die Zellen bleiben jetzt deckend, der Inhalt wird über abgeschwächte Farben statt Transparenz dargestellt. Checkbox, „Behalten“ und „Öffnen“ bleiben voll sichtbar und fixiert, die Checkbox liegt immer obenauf.
- DJ-Ansicht: Nachdem ein anderes Programm Musik abgespielt hatte, lief der DJ-Editor in Safari stumm weiter, bis TrackTab neu gestartet wurde. Die Audioausgabe des Editors wird jetzt bei jedem Abspielen nach einer Pause frisch aufgebaut und während der Wiedergabe von selbst erneuert, wenn sich das Ausgabegerät ändert oder die Ausgabe hängt. Bleibt es doch einmal still: anhalten und wieder abspielen.
- DJ-Ansicht: In Genre, Album und Künstler fehlte die Spalte Track, die Zeilen wurden sehr hoch. Ursache war der Gruppenkopf, der über 100 Spalten reichte und der Track-Spalte die ganze Breite nahm.
- Music.app: Eigene Tracks, die Music nur noch als Cloud-Eintrag ohne lokale Datei führt (passiert z. B., wenn man sie am iPhone zu einer Playlist hinzufügt), gelten in Music-Playlisten nicht mehr als unbekannt und lassen sich wieder in Music-Playlisten eintragen, auch über verknüpfte Playlisten. Zugeordnet wird über Titel, Interpret und Dateigröße (sonst Dauer), nur bei eindeutigem Treffer. Geprüft nur lesend an der echten Mediathek, das Eintragen eines solchen Tracks in eine Playlist nicht.
- Die App lief ohne eigenes Fenster fast immer gedrosselt (App Nap von macOS: nur Effizienzkerne, niedrigste Priorität). Scan, Stems, Analysen und vor allem das Auto-Cue-Training rechnen dadurch ein Vielfaches schneller, das Training an echtem Material etwa neunmal. Während eines Trainings geht der Mac außerdem nicht von selbst in den Ruhezustand.
- Phrasen beginnen frühestens am ersten Beat, nicht mehr in der Stille davor; gilt für neue Messungen, bestehende Analysen und das Schreiben nach Rekordbox.
- Einstellungen: Der Punkt in der Navigation zeigt nur noch ungespeicherte Änderungen statt jede Abweichung von der Vorgabe.
- Shop-Links öffnen im Standardbrowser des Systems, nicht im Browser der Oberfläche.
- Touchpad-Zoom vergrößert nicht mehr die Seite; die Geste zoomt nur noch die Waveform im DJ-Editor, auch in Safari.
- DJ-Editor: Die Seitenleiste behält die Höhe der zehn Memory Cues, die anderen Reiter scrollen darin.
- Die Waveform-Farbe für Bearbeiten und Player sprang in der App nach dem Speichern immer auf den alten Wert zurück, wenn die einmal herauskopierte `config.yaml` noch den früheren Einstellungsnamen trug.
- Beim Entfernen aus der Rekordbox-Sammlung blieben der Cover-Ordner und in TrackTab der festgehaltene Rekordbox-Stand zurück; Player und DJ-Ansicht zeigten danach weiter dessen Cues und Grid.
- Phrasen, die TrackTab in einen Track ohne vorhandene Phrasen schrieb, zeigte Rekordbox nicht an (fehlendes Bit in `ContentLink`).
- Up 2 und Up 3 wurden beim Lesen und Schreiben der Rekordbox-Phrasen falsch zugeordnet.
- `.aif`-Dateien ließen sich nicht zu Rekordbox hinzufügen.
- Das Beatgrid bekam beim Schreiben nach Rekordbox je Schlag leicht schwankende Tempi.
- Hover-Kontrast: Aktive Knöpfe wie Q wurden beim Überfahren weiß auf hell und waren kaum lesbar. Text wechselt beim Hover nicht mehr in die Designfarbe, Text auf der Designfarbe ist je nach Design hell oder dunkel, Beschriftungen auf farbigen Flächen wählen die besser lesbare Farbe.
- Programm-Symbole (Music, Finder, Rekordbox, Mixed In Key) werden ohne transparenten Rand ausgeliefert und wirken dadurch gleich groß.
- Hot-Cue-Farben: nur noch die 16 in Rekordbox geprüften Farben, mit den dort gemessenen Farbwerten, auch im Farbwähler.
- Memory-Cue-Farben: Die Zuordnung zu Rekordbox war um eins verschoben, Rot erschien dort orange. Alle Farben sind jetzt in Rekordbox bestätigt, auch „keine Farbe“. Bereits übertragene Cues ändern sich beim nächsten Update.
- Player: In der Spalte Auffälligkeiten und deren Dialog führt kein Weg mehr zum Bearbeiten der Metadaten.
- DJ-Ansicht, Rekordbox Update: Das Beatgrid beginnt jetzt auf dem Audiobeginn statt mit dem ersten späteren Schlag, die erste Phrase und ein Cue am Anfang liegen damit an derselben Stelle (noch nicht in Rekordbox selbst geprüft).
- DJ-Ansicht: Phrasen werden je Kategorie automatisch durchnummeriert und so an Rekordbox übergeben, soweit Rekordbox die Nummer darstellen kann; die Auswahl von Hand entfällt.
- Rekordbox-Hot-Cues ab D wurden um einen Buchstaben verschoben angezeigt (D als E, E als F), H fehlte: Rekordbox zählt sie als 1, 2, 3, 5, 6, 7, 8, 9.

### Changed
- Zeilenknöpfe „Als Nächstes spielen“ und „Zur Warteschlange“ neutral gefärbt, nur Play behält die Designfarbe.
- Icons: DJ-Ansicht „turntable“, Liste „Album“ „disc-3“ (wie „nach Album gruppieren“).
- Konverter, MP3 320: kodiert über das mitgelieferte `lame` (`-V0 -b 320 -B 320`, jeder Frame 320 kbit/s, Kopf-Kennung `Info`) statt über ffmpeg-CBR. Damit bleibt der Frequenzbereich über 20 kHz erhalten, den LAME bei CBR 320 sonst abschneidet. In Rekordbox und auf einem XDJ-RX3 geprüft. Ohne `lame` Rückfall auf ffmpeg. Bitrate korrigieren und Stems bleiben unverändert.
- Reihenfolge der Ansichten: Player, DJ, Bearbeiten.
- Listenkopf: „Rückgängig“ und „Wiederherstellen“ (↩ ↪) erscheinen nur noch bei normalen Playlisten. In festen Ansichten (Album, Künstler, Genre …), Smart-Listen und Listen aus Music.app oder Rekordbox waren sie immer gesperrt und sind jetzt ausgeblendet.
- Lizenzen und Bündelung: LightGBM (MIT) ist für das Auto-Cue-Training jetzt im Bundle (vorher nur im Entwicklungsordner, `requirements-train.txt` entfällt), samt SciPy (nur `scipy.sparse`, BSD-3-Clause) und narwhals (MIT); die OpenMP-Laufzeit libomp (Apache-2.0 mit LLVM-Ausnahme) kommt aus Homebrew mit ins Bundle. `THIRD_PARTY_LICENSES.md`, `collect_licenses.py` (neuer Ordner `licenses/native/`) und `NOTICE.md` sind nachgezogen. Auto Cue selbst braucht LightGBM weiterhin nicht. Wo es sich nicht laden lässt (älteres macOS), fehlt nur das Training.
- Lizenzen nachgezogen: Die Lizenztexte von onnxruntime (samt `ThirdPartyNotices.txt`), flatbuffers, PyObjC-Core, CPython und des in `sqlcipher3-wheels` eingebundenen SQLCipher liegen jetzt in `licenses/` (`collect_licenses.py` nimmt sie mit, von Hand gepflegte Texte in `licenses/other/`). `THIRD_PARTY_LICENSES.md` und `NOTICE.md` nennen bidict (MPL-2.0), SQLCipher/OpenSSL, den aus rbxport übernommenen Code mit Urhebervermerk und die Phrasenerkennung: Modell und Rechenweg stammen aus GlideMix (GPL); `fetch_models.sh` holt das Modell aus dessen Quellarchiv, `package_sources.sh` legt das Archiv zum Release. Der Dialog „Lizenzen & Drittanbieter“ führt zusätzlich LAME, rbxport, GlideMix, librosa, SciPy, LightGBM, SQLCipher, OpenSSL, bidict und CPython sowie den Hinweis „ohne Gewährleistung“.
- Der Rekordbox-Bestand (Anwesenheit der Tracks, Statistik) wird nur noch gelesen, wenn Rekordbox in den Einstellungen ausgewählt ist, nicht mehr abhängig von einer verknüpften Rekordbox-Playlist (die Einstellung entfällt).
- Das Abgleich-Menü (Bibliothek scannen, Rekordbox und Music.app abgleichen) steht auch in der DJ-Ansicht zur Verfügung.
- ZIP-Export startet den Download über einen Download-Link statt über eine Navigation der Seite, damit er während der Wiedergabe keinen Hinweis des Browsers auslöst (noch nicht mit einem echten Download geprüft).

## [1.10.0] - 2026-10-30

### Added
- Stem-Trennung: Menü ⋮ → „Stems generieren …“ trennt einen Track lokal (Demucs v4 über onnxruntime auf Grafikchip/Neural Engine per CoreML, ein 4-Minuten-Track in rund 15 s; ohne CoreML auf der CPU rund 40 s) in Acapella und/oder Instrumental. Fortschritt in Prozent; der Dialog lässt sich minimieren und blockiert dann die Oberfläche nicht (Fortschritts-Hinweis unten, bei Abschluss ein klickbarer Hinweis, der die Hörprobe öffnet). Die Hörprobe zeigt je Stem eine Wellenform mit Play/Pause, Stopp und Zeitanzeige; ein Klick oder Ziehen in der Wellenform spielt ab dieser Stelle vor. Erst „Speichern“ (Symbol Diskette; daneben „Löschen“ verwirft die Hörprobe) legt die Datei an: Datei neben dem Original (Name nach Namensmuster, AIFF bei verlustfreier, MP3 320 kbps bei verlustbehafteter Quelle), Tags und Cover vom Haupttrack, Titel mit Zusatz und Genre „Acapella“/„Instrumental“ (Einstellungen → Stems), Eintrag in TrackTab und Music.
- Stem-Hörprobe: Knopf „Herunterladen“ lädt den Stem mit Tags, Cover und Namen wie beim Speichern als Datei herunter, ohne ihn neben das Original zu legen oder in TrackTab/Music/Rekordbox einzutragen; die Hörprobe bleibt (`GET /api/stems/download`).
- Einstellungen → Rekordbox → „Stems in Rekordbox übernehmen“: Ja, mit Cues (Standard) / Ja, ohne Cues / Nein (`stems_rekordbox`). Ohne geladenes Stem-Modell ist die Einstellung ausgegraut und gesperrt, ein Hinweis verlinkt auf Einstellungen → Stems (neues Feld-Attribut `requires` in `settings.GROUPS`). Ebenso gesperrt: die übrigen Stem-Einstellungen ohne Modell, die BPM-/Tonart-Einstellungen ohne libsonare und die Genre-/Stimmungs-Einstellungen ohne Essentia-Modelle (Längenlimit und Kommentar-Feld erst, wenn beide fehlen), jeweils mit Hinweis auf den Grund. Ohne ausgewähltes Rekordbox (Einstellungen → Rekordbox → Rekordbox) sind alle Rekordbox-Einstellungen gesperrt; die Auswahl gibt sie sofort frei, noch vor dem Speichern. Der Hilfetext dort sagte bisher, ohne Auswahl werde die neueste Version verwendet — die Oberfläche schaltet die Integration ohne Auswahl aber ab. Ebenso gesperrt, sobald der zugehörige Schalter aus ist: BPM-/Tonart-Feld schreiben (BPM bzw. Tonart messen), Genre-Vorschläge ab % und Mood-Tag (Genre bzw. Stimmung messen), die Auto-Läufe der Einzelprüfungen, das Kommentar-Feld (Optionen einzeln nach Tonart/Tempo/Energie), die My-Tag-Spalte und der Mindest-Cutoff. Im Rekordbox-Reiter steht der Mindest-Cutoff jetzt unter „Qualitätsprüfung beim Import“, und der Knopf „Rekordbox-Backup-Ordner öffnen“ ist aus Backup & Protokoll dorthin umgezogen. „Parallele Prozesse“ heißt jetzt „Gleichzeitig analysierte Dateien“, steht im Abschnitt Bibliothek (statt als eigene Gruppe „Leistung“ unter Backup & Protokoll) und erklärt, wofür ein kleinerer Wert gut ist. Übernommen wird nur, wenn Haupttrack und Stem dasselbe Format haben (MP3 → MP3, verlustfrei → AIFF); aus AAC wird ein MP3-Stem, dessen Beatgrid nicht passte, er wird nicht nach Rekordbox übertragen.
- Stems in Rekordbox: neuer Track mit BPM, Tonart, Beatgrid, Wellenform, Cover und allen Hot Cues/Memory Cues/Loops des Haupttracks (kopierte ANLZ-Dateien im Ordnerschema der Content-UUID, `contentFile`-Einträge, `DjmdCue`-Zeilen), in denselben Playlists. Die erste Fassung legte die Analyse in einen falsch benannten Ordner ohne `contentFile`-Einträge: Rekordbox verwarf sie beim Start und analysierte neu, der Stem hatte bis dahin keine Vorschau und nie Cues. Die zweite entfernte den Datei-Index `PVBR` aus der DAT-Datei, woraufhin Rekordbox das Beatgrid verwarf; außerdem stand die Samplerate des Haupttracks statt 44,1 kHz in Rekordbox. MP3-Stems werden jetzt ohne Info-Kopf und auf Rekordbox' Zeitachse des Originals geschrieben (gemessener Versatz: 0 ms bei AIFF/WAV, 26–53 ms bei MP3 mit LAME-Kopf, 47 ms bei AAC), damit Grid und Cues genau sitzen. Läuft Rekordbox, wird der Stem vorgemerkt (Tabelle `rekordbox_stem_pending`) und über „Rekordbox abgleichen“ → „Vorgemerktes übertragen“ übernommen. Die Übernahme von Beatgrid und Cues ist noch nicht in Rekordbox selbst geprüft.
- Stem-Trennung nutzt CoreML (GPU + Neural Engine) statt nur der CPU: rund 2,9× schneller bei unhörbarer Abweichung. Beim ersten Mal wird das Modell rund eine Minute lang übersetzt (Cache `models/demucs/coreml-cache/`, ~635 MB, wird mit „Modell entfernen“ gelöscht), danach je App-Start rund 10 s; der Dialog zeigt dabei „Trennmodell wird vorbereitet …“. Scheitert CoreML, rechnet die CPU wie bisher.
- Das Demucs-Modell (~170 MB) wird nicht mit der App ausgeliefert (Lizenz der Gewichte): Einstellungen → Stems → „Modell laden“ (mit Lizenzhinweis und Bestätigung) legt es unter `models/demucs/` im Datenordner ab. Ohne Modell sind alle Stem-Funktionen ausgeblendet. `fetch_models.sh` lädt es nicht mehr.
- Statistik: Bei „Am vollständigsten gehört“ gibt es den Knopf „Playlist aus vollständig Gehörten erstellen“ (bis zu 50 Titel, Standardname „Vollständig gehört · {Jahr}“); die Rangliste liefert dafür bis zu 50 statt 10 Einträge (angezeigt werden weiter 10).
- Stem-Dialog: Auswahl „Qualität“ (Schnell: etwa 15 % kürzere Rechenzeit, an den Abschnittsübergängen selten leichte Artefakte; Genau: volle Überlappung), die letzte Wahl bleibt gemerkt. Eine laufende Trennung lässt sich abbrechen. Dateien über „Längere Dateien überspringen“ (Einstellungen → Stems, `stems_max_minutes`, Standard 15 Minuten) werden nicht getrennt.
- Bibliothekstracks umbenennen: Zeilenmenü „Datei umbenennen“ und Knopf in der Sammelleiste benennen Dateien nach dem Namensmuster um (`POST /api/rename-library`). Datenbank, Playlisten und Merklisten laufen mit. Der Music.app-Track wird auf die neue Datei umgebogen (Playlisten und Wiedergabezähler bleiben); lehnt Music.app das ab, wird die Umbenennung zurückgenommen. In Rekordbox wird der Pfad korrigiert; läuft Rekordbox, wird er vorgemerkt und über „Rekordbox abgleichen“ geschrieben (neue Spalte `rekordbox_pending.prior_path`, Migration automatisch). Das Umbiegen in Music.app (`set location`) ist noch nicht an echtem Material geprüft.
- Einstellungen → Analyse: Teilanalysen lassen sich einzeln abschalten: „BPM messen“, „Tonart messen“, „Genre-Vorschläge“, „Stimmung & Energie“ (`measure_bpm`, `measure_key`, `measure_genre`, `measure_mood`). Das gilt für Knöpfe, Scan und Einzelprüfungen. BPM und Tonart werden dann gar nicht gemessen; Genre und Stimmung teilen sich einen Modelllauf, das abgeschaltete Ergebnis wird nur nicht übernommen. Sind beide Teile einer Analyse aus, verschwinden auch deren Knöpfe.
- Statistik: Neue Rangliste „Am vollständigsten gehört“. Sie zählt Wiedergaben ab 90 % der Tracklänge, bei Gleichstand die Hörzeit in Vielfachen der Tracklänge, sodass ein einmal gehörter 60-Minuten-Mix keinen fünfmal gehörten Track schlägt. Tracks ohne vollständige Wiedergabe oder ohne bekannte Länge fehlen (`top_tracks_relative`).
- Fußzeile: Link „Lizenzen & Drittanbieter“ öffnet einen Dialog mit den genutzten Programmen und Modellen, ihren Lizenzen und dem Hinweis auf die nicht-kommerziellen Modelle.
- CLI `check`: Die Zeile „Flanke“ nennt zusätzlich den Abstand zum Band über der Kante, die neue Zeile „Abschnitte“ die Kante je 20-s-Abschnitt.

### Changed
- Lizenz: TrackTab steht jetzt unter GPL-3.0-oder-später statt MIT, weil die `.dmg` GPL-Software enthält (FFmpeg-Build mit x264/x265, LAME, mpg123, mutagen). Versionen bis einschließlich 1.9.x bleiben unter MIT nutzbar. Neu: `NOTICE.md`, `THIRD_PARTY_LICENSES.md` und Lizenztexte in `licenses/` (auch im App-Bundle), `collect_licenses.py` sammelt die Lizenztexte, `package_sources.sh` packt die Quell-Archive für das GitHub-Release.
- Einstellungs-Dialog neu aufgebaut: Seitennavigation links (Allgemein, Analyse, Verbindungen, Daten, Erweitert) statt Accordions, dazu eine Suche über Bezeichnungen und Hilfetexte. Ein Punkt in der Navigation markiert Seiten mit geänderten Werten. Schalter, Auswahl und Zahlen stehen als Zeile mit dem Bedienelement rechts. Der Speicherort steht nur noch als Tooltip im Fußfeld.
- Einstellungen: Neue Seite „Music.app“ mit der Music-App-Auswahl (vorher Externe Programme) und „Cover aus Music.app übernehmen“ (vorher Bibliothek). „Verwaiste Ordner“ steht direkt neben „Ordner hinzufügen“. Die Hilfe zum Namensmuster ist in Platzhalter, Regeln und Beispiel gegliedert.
- Statistik: Die Aktionen sind nach Bereichen gruppiert (Analyse, Dateien, Tags & Cover, Music.app, Rekordbox, Sonstiges), je Bereich mit Summe. Neu benannt sind unter anderem Scan-Analyse, BPM/Tonart, Genre/Stimmung/Energie, Stems und Papierkorb durch Music.app; unbekannte Aktionen erscheinen mit ihrem Rohnamen.
- Ein offener Dialog sperrt das Scrollen der Seite dahinter.
- Abhängigkeiten aktualisiert: FFmpeg 9.0.2 (bringt OpenSSL 4 statt 3 mit), libsonare 1.10.0, onnxruntime 1.31.1, PyObjC 13.0.
- Cutoff-Analyse: Eine Kante zählt nur noch, wenn das Spektrum darüber bis ganz oben leise bleibt (Plateau-Prüfung, `plateau_min_ratio`). Zusätzlich wird die Kante je 20-s-Abschnitt gemessen (`edge_segments`): Steht sie in fast jedem Abschnitt, steigt die Konfidenz; springt sie zwischen Bitrate-Klassen, nennt die Begründung „vermutlich aus mehreren Quellen zusammengesetzt“; steht sie in einer verlustfreien Datei durchgehend bei ~20 kHz, heißt es „vermutlich aus einer ~320 kbps Quelle exportiert“. Neue DB-Spalten `plateau_db`/`edge_segments` (Migration automatisch); die Werte entstehen erst mit `scan --force`. Angeregt durch einen Vergleich mit whatsmybitrate.

### Fixed
- Cutoff-Analyse: 320er mit einer Lücke im Spektrum (bei 19,2–20,2 kHz, darüber voller Inhalt bis 22 kHz) galten als FAKE oder VERDÄCHTIG. In einer Stichprobe von 538 Dateien betraf das 14 Tracks eines Albums; alle anderen Verdikte blieben unverändert.
- „In den Papierkorb“ scheiterte mit „Datei existiert nicht mehr“, wenn die Datei schon fehlte (z. B. weil Music.app sie beim Entfernen aus der Mediathek selbst in den Papierkorb gelegt hatte) — die Zeile ließ sich danach nicht mehr entfernen. Jetzt wird der Eintrag trotzdem abgeräumt. Verschwindet die Datei erst während des Vorgangs (Music.app legt sie zeitversetzt in den Papierkorb), gilt das ebenfalls nicht mehr als Fehler.
- Statistik „Meistgehörte Titel“: Die Rangliste war nach gesamter Hörzeit sortiert, sodass ein lang gehörter Einzeltrack (eine Wiedergabe) vor oft gehörten Titeln stehen konnte. Jetzt zählt zuerst die Anzahl der Wiedergaben (ab 30 s tatsächlicher Hörzeit), bei Gleichstand die Hörzeit. Die Statistik wird erst nach „Neu berechnen“ neu sortiert.

## [1.9.5] - 2026-10-26

### Added
- Playlist-Builder: Tracks lassen sich aus der Tabelle auf einen Builder im Baum ziehen (auch wenn er nicht offen ist) oder auf das Fenster eines offenen Builders. Sie werden als neuer Slot am Ende angehängt und sofort gesperrt, damit „Alle neu würfeln“ sie nicht ersetzt. Bereits enthaltene Tracks, fehlende Dateien und Einträge aus Music.app/Rekordbox werden übersprungen; die Liste ist auf 200 Slots begrenzt.

### Changed
- Der gebackene Report heißt jetzt `data/tracktab.html` (statt `report.html`), die CSV `data/tracktab.csv`. Die Oberfläche öffnet unter `/tracktab.html`; `/report.html` bleibt als Alias gültig. Alte `report.*`-Dateien in `data/` werden nicht mehr beschrieben und können gelöscht werden. Eigene Werte für `report_path`/`csv_path` bleiben unverändert.

### Fixed
- Farbige Rekordbox-Wellenform blieb gelegentlich schwarz oder grau, während die Hot Cues erschienen. Ursachen: (1) Rekordbox-Abfragen liefen parallel über eine einzige, nicht thread-sichere Datenbankverbindung (jetzt nacheinander, `_query_lock` in `rekordbox.py`); (2) ein Lesefehler wurde still als „nicht in Rekordbox“ gewertet (jetzt meldet der Server `retry`, der Client versucht es bis zu dreimal); (3) nur aus Nullen bestehende Farbdaten ergaben eine schwarze Wellenform. Unbrauchbare Rekordbox-Wellenformen fallen jetzt auf die graue Standard-Wellenform zurück, die Cues bleiben erhalten.

## [1.9.4] - 2026-10-25

### Added
- Sammelleiste: Neuer Knopf „Korrektur zurücknehmen“ neben „Als korrekt markieren“ — hebt die Markierung für alle Ausgewählten auf. Das Icon (Lucide `circle-dashed-check`) steht auch im Zeilenmenü bei „Korrektur zurücknehmen“.

### Changed
- Listenmenü (Seitenleiste): „Spaltenansicht …“ steht in einer eigenen Gruppe mit Trennlinie davor.
- „Aus Rekordbox-Sammlung entfernen“ hat im Zeilenmenü und in der Sammelleiste das Lucide-Icon „delete“.
- Zeilenmenü: Nach „Aus Playlist entfernen“ steht eine Trennlinie.
- Merk-Knöpfe in der Sammelleiste haben dieselbe Deckkraft wie in der Zeile: gedämpft, solange keine Zeile der Auswahl in der Liste steht; voll deckend bei allen (mit Punkt) oder einem Teil (ohne Punkt).

### Fixed
- In den Papierkorb legen: Fehlt die Datei schon auf der Festplatte, scheiterte das mit „kann nicht in Typ alias umgewandelt werden (-1700)“ und der Eintrag blieb stehen. Häufigster Anlass: Music.app legt die Datei beim Entfernen aus seiner Bibliothek selbst in den Papierkorb. Jetzt wird nur noch der Eintrag entfernt; der Hinweis lautet „liegt im Papierkorb“, wenn Music.app es war, sonst „war schon nicht mehr vorhanden“.

## [1.9.3] - 2026-10-25

### Added
- Update-Hinweis beim Start: TrackTab fragt einmal im Hintergrund die neueste GitHub-Version ab und zeigt bei einer neueren ein Overlay mit Link zum Repository. Der Haken „Diese Version ignorieren“ unterdrückt den Hinweis (`update_ignore_version` in `config.local.yaml`), bis es eine noch höhere Version gibt. Der Hinweis (und die manuelle Prüfung) listet die Änderungen aller neueren Versionen aus `changelog.md` des Repositories. Ohne Netz erscheint nichts; die manuelle Prüfung in den Einstellungen zeigt weiter immer.
- Spektrogramm: Vor dem Cutoff-Wert steht ein Icon, das ein Overlay mit dem Spektrogramm des Tracks öffnet (Haupttabelle und Einzelprüfungen). Es wird bei jedem Klick frisch mit `ffmpeg` gerechnet (rund 1 s bei einem Track von ca. 8 Minuten) und nicht zwischengespeichert. Frequenz- und Zeitachse sind beschriftet, eine gestrichelte Cutoff-Linie mit Bitrate lässt sich per Haken ein- und ausblenden. Neuer Endpunkt `/api/spectrogram`.
- Logo und Titel „TrackTab“ in der Kopfzeile öffnen die Startansicht: Liste „Alle“, Suche und Bubble-Filter zurückgesetzt, nach oben gescrollt — ohne Seiten-Reload, Wiedergabe und Einzelprüfungen bleiben erhalten.

### Changed
- Scan-Optionen neu geordnet: Datenbank, Vollständig, Lautheit, Cutoff, Genre/Stimmung/Energie/BPM/Tonart, Auffälligkeiten, Metadaten.
- Scan-Optionen: „Metadaten“ entfernt. Der Cover-Abgleich mit Music.app läuft bei jedem Scan nach der Einstellung „Cover aus Music.app übernehmen“; erzwingen lässt er sich nur noch per `scan --covers`.
- Scan-Schritt „Genre, Stimmung, Energie, BPM & Tonart“ (vorher nur Genre, Stimmung, Energie): ergänzt zusätzlich fehlende BPM und Tonart (nur leere Felder, nie überschreibend). In die Dateien wird nur nach den Einstellungen geschrieben (BPM & Tonart, Kommentar, Stimmung); vorher schrieb dieser Schritt nie in Dateien. Neue Zähler `bpmkey_done`, `bpmkey_failed`, `tags_written` im Scan-Ergebnis, auch in der CLI (`scan --genremood`).
- Zeilenmenü (⋮) neu geordnet: BPM & Tonart, Genre & Stimmung, Track neu analysieren — Linie — Format konvertieren, Bitrate korrigieren / Tonart angleichen, Als korrekt markieren — Linie — Ausblenden — Linie — Aus Rekordbox-Sammlung entfernen, Löschen. Neu im Menü: „Format konvertieren“.
- Zeilenmenü: „BPM/Tonart analysieren“ heißt „BPM & Tonart analysieren“, „Korrigieren“ heißt „Als korrekt markieren“; bei ausgeblendeten Tracks zeigt „Einblenden“ das normale statt des durchgestrichenen Auges.
- Sammelleiste neu gruppiert (durch Linien getrennt): Warteschlange/Playlist/Rekordbox/Merklisten — Bearbeiten und Analysen — Format konvertieren, Bitrate korrigieren, Als korrekt markieren (jetzt ohne Farbe) — Ausblenden/Einblenden — Mixed In Key — Download — Rekordbox-Entfernen/Löschen. Leere Gruppen fallen samt Linie weg.
- Playlist-Symbole (Seitenleiste, Listenkopf, Auswahldialoge) sind abgerundete Quadrate (4 px) statt Kreise. Die Merken-Knöpfe sind 16 × 16 px, ihr Mitgliedschafts-Punkt 5 × 5 px.
- Wellenform: Solange die Hüllkurve lädt, läuft statt des Textes „Hüllkurve wird berechnet …“ eine langsame Animation aus grauen Halbbalken über die ganze Breite (höchstens 20 s, danach stehen die Balken still).
- Albumgruppen-Zeilen: Schriftgröße 14 px (vorher 12,5 px).

### Fixed
- Player-Balken: Die Hüllkurve des beim Start gewählten Tracks wird nun auch dann geladen, wenn der Server-Modus erst nach dem ersten Zeichnen feststeht. Vorher blieb sie leer und die Ladeanimation lief endlos; ohne Track oder nach einem Ladefehler bleibt sie jetzt stehen.
- Kopfzeile: Im Player-Modus hat die Statistik-Schaltfläche links keine Trennlinie mehr (sie stammte vom ausgeblendeten „Datei öffnen“).

## [1.9.2] - 2026-10-24

### Added
- Player-Balken: Über der Wiedergabelinie steht eine halbe, einfarbige Wellenform (36 px hoch, gespielter Teil in Akzentfarbe, ohne Rekordbox-Farben), die nahtlos mit der Linie verschmilzt. Klicken und Ziehen darauf spult wie auf der Linie.
- Playlist-Generator: Die BPM-Abweichung zwischen zwei Tracks lässt sich auch auf ±5 und ±7 stellen (bisher ±0, ±3, beliebig).

### Changed
- Player-Balken: `.pbarcenter` bis 90 % Breite, Titelbereich 260 px, Lautstärke mit 30 px Abstand, Fortschrittslinie 2 px hoch.
- Playlist-Generator: Die Waveforms der Slots zeigen ebenfalls nur die obere Hälfte als einfarbige Hüllkurve; die Rekordbox-Farbwellenform wird dort nicht mehr geladen.

### Fixed
- Playlist-Generator: Das Laden der Waveforms blockiert die Oberfläche nicht mehr. Erst erscheinen Tracks und Cover, danach werden die Hüllkurven höchstens zwei gleichzeitig nachgeladen und füllen sich nach und nach.

## [1.9.1] - 2026-10-23

### Added
- Playlist-Generator: Die erweiterte Suche des Liederpools hat jetzt den Schalter „Ausgeblendet“ (egal / ja / nein). Vorgabe ist „nein“ — ausgeblendete Tracks bleiben wie bisher draußen, lassen sich aber dazunehmen. Bestehende Generatoren werden beim Öffnen einmalig auf diese Vorgabe umgestellt.
- Kopfzeile: Neue Kombi-Leiste neben „Beenden“ mit den Symbolen Datei öffnen, Statistik, Quellen und Einstellungen. „Quellen“ (Datenbank-Symbol) öffnet ein Menü mit Bibliothek scannen, Rekordbox abgleichen und Music.app abgleichen; ein Punkt am Symbol zeigt Handlungsbedarf (aktuell: für Rekordbox vorgemerkte Änderungen), im Menü ist der betroffene Eintrag markiert.
- Einstellungen → Spaltenansichten: „Spaltenansicht der Einzelprüfung“. Die Einzelprüfung kann Reihenfolge, Sichtbarkeit und Breiten einer gespeicherten Ansicht übernehmen (Vorgabe: weiterhin eigene, unabhängige Spalten).

### Fixed
- Liste „Auffälligkeiten“: Die Bubbles im Listenkopf stehen wieder mit Abstand nebeneinander statt aneinanderzukleben.
- Playlist-Generator: Die Waveform eines Slots zeigt für Tracks aus Rekordbox wieder die farbige RGB-Darstellung statt der grauen Hüllkurve (ohne Cue-Marker, die passen nicht in die Slot-Zeile).

### Changed
- Die Werkzeugleiste unter dem Titel entfällt: Scan und Abgleiche liegen im Quellen-Menü, die Statistik in der Kombi-Leiste. „Auto-Relocate“ und „Aus der Liste entfernen“ bleiben an ihrer Stelle und erscheinen nur bei fehlenden Dateien.
- Die Einzelprüfung ist zunächst ausgeblendet und erscheint, sobald eine Datei über „Datei öffnen“ oder per Drag & Drop hinzukommt; „Liste leeren“ blendet sie wieder aus.
- Der Laufstatus von Scan und Abgleichen steht jetzt unter „TrackTab“, mit breiterem Balken, hervorgehobener Phase und Prozentangabe.
- Graue Waveform etwas weniger geglättet (Stärke 0,6 statt 0,7), Transienten bleiben dadurch schärfer.

## [1.9.0] - 2026-10-23

### Added
- Genre, Stimmung und Energie: TrackTab erkennt Stil, Stimmung und Energie (1–10) lokal mit den Essentia-Modellen der MTG (onnxruntime, Modelle über `fetch_models.sh`). Aufruf im Zeilenmenü, in den Sammelleisten und als Option im Scan-Dialog; Genre-Vorschläge im Genre-Feld des Tags-Dialogs, Energie und Stimmung auf Wunsch im Kommentar bzw. im Mood-Feld der Datei. Neue Spalten Energie und Tags, neue Liste „Tags“ mit eigenen Tags.
- Playlist-Generator (neue Listenart): baut ein Set entlang einer Energiekurve mit Übergangsregeln (BPM, halbes/doppeltes Tempo, Tonart streng/locker), Stimmungsreglern und Kohäsion; gesperrte Slots bleiben beim Neu-Würfeln stehen.
- Generator: Energiekurve mit Skala E1–E10 — ein Klick setzt die Soll-Energie eines Slots, Ziehen zeichnet über mehrere Slots. Eigene Kurven lassen sich unter einem Namen speichern und in jedem Generator wählen (passen sich an die Slotzahl an). Jeder belegte Slot zeigt die Waveform seines Tracks.
- Generator: Der Liederpool ist eine Suchabfrage in derselben Syntax wie die Suchleiste (z. B. `/Genre House /BPM 120-128 /Add 30d`), dazu optional eine eigene Playlist als Quelle. Ältere Generatoren werden beim Öffnen automatisch umgestellt.
- Erweiterte Suche: Über „Erweitert“ neben der Suchhilfe stehen alle Suchparameter als Eingabefelder bereit (mit Wertvorschlägen, Ja/Nein-Felder als Segmentauswahl). Felder und Suchtext bleiben synchron und lassen sich mischen; dasselbe Panel steht im Liederpool des Generators.
- Suche: `/Add 30d` findet Tracks, die in den letzten 30 Tagen hinzugekommen sind.
- Smart Playlists: Regel „Energie“ als Stufe 1–10 (ist, ist nicht, mindestens, höchstens) und Regel „Tags“ mit allen vorhandenen Stimmungen und eigenen Tags.
- Liste „Tags“: Eigene Tags lassen sich über einen Bearbeiten-Knopf in allen Tracks umbenennen bzw. zusammenführen.
- Rekordbox: Beim Übertragen in eine Rekordbox-Playlist werden Stimmungen und eigene Tags auf Wunsch als „My Tag“ gesetzt (Einstellung; die gewählte My-Tag-Spalte muss in Rekordbox existieren).
- Einstellungen → Kommentar-Feld: neue Option „Fehlendes ergänzen“ — vorhandene Werte bleiben stehen, nur fehlende Teile kommen nach dem gewählten Schema dazu (`8A - 128` → `8A - 128 - E7`).

### Changed
- Tracklisten (Bibliothek und Einzelprüfungen): Jede Zeile und die Kopfzeile sind eigene, abgerundete Karten mit Abstand. Titel halbfett, BPM groß mit Beschriftung, „In Music“ und „Rekordbox“ als kleine App-Symbole statt Haken, größere Auswahl-Checkboxen.
- Aufgeklappter Track: ohne Spektrum-Grafik; die Waveform nutzt die volle Breite und wird als leicht geglättete Hüllkurve gezeichnet. Die Aktionsspalte läuft neben dem aufgeklappten Bereich bis ans Kartenende durch.
- Badges für Tags, Tonart und Genre sind leicht abgerundete Rechtecke; Stimmungen füllen ihre Badge ganz in ihrer Farbe.
- Icons: Smart Playlist „book-a“, Playlist-Generator „book-headphones“, „BPM/Tonart analysieren“ Notenschlüssel, „Genre & Stimmung analysieren“ Konfetti, „Tonart-Schreibweise angleichen“ „replace“. In der Listen-Kopfzeile trennt ein Strich die Listenarten vom Ordner.
- „M3U8 Export“ heißt „Playlist Export“, im Listenmenü „Playlist exportieren“.
- „Track neu analysieren“ steht im ⋯-Menü der Zeile. In den Sammelleisten stehen BPM/Tonart, Genre & Stimmung und Neu analysieren als eigene, abgetrennte Gruppe.
- Smart Playlists: Die Feldauswahl im Regel-Editor ist alphabetisch sortiert.
- Generator: Übergänge und Stimmung als eigene Abschnitte (Beschriftung über den Feldern, Tempo als Auswahl „Aus | ½ · 2×“), Slotzahl mit −/+, Quelle ohne die festen Prüflisten, Track-Energie in der Designfarbe, Erklärung der Kohäsion per Fragezeichen.
- Abhängigkeiten aktualisiert: pyrekordbox 0.5.0 (Modul heißt jetzt `pyrekordbox.masterdb`, Code entsprechend umgestellt), libsonare 1.9.1, Pillow 13.0, numpy 2.5.4, SQLAlchemy 2.1.6, python-dateutil 3.0, pyinstaller-hooks-contrib 2026.9. Geprüft: BPM-/Tonart-Messung, Cover-Prüfung und Rekordbox-Lese- und Schreibwege liefern dieselben Ergebnisse wie vorher, `calibrate` (MP3 und Lossless 100 %) und ein Test-Build laufen durch.

## [1.8.0] - 2026-10-10

### Added
- BPM- und Tonart-Analyse: TrackTab misst Tempo und Tonart selbst (libsonare, lokal, ohne Netz) und schreibt sie in die Datei-Tags. Aufruf über „BPM/Tonart analysieren“ im Zeilenmenü und in der Sammelleiste der Tabelle sowie in der Sammelleiste der Einzelprüfungen; neu hinzugefügte Dateien der Einzelprüfungen werden auf Wunsch automatisch analysiert. Neuer Endpunkt `/api/bpmkey`, neues Modul `app/bpmkey.py`.
- Einstellungen: Neue Gruppe „BPM- & Tonart-Analyse“ (Abschnitte Tonart-Feld, BPM-Feld und Kommentar-Feld: Tonart und BPM „Ja“ / „Ja, nur wenn leer“ / „Nein“, im Kommentar bei vorhandenem Text „nur wenn leer“, „überschreiben“ oder „voranstellen“). Die Tonart folgt der Einstellung „Tonart-Schreibweise“. Dateien über einer einstellbaren Länge (Standard 10 Minuten) werden nicht analysiert.
- Einstellungen: Die „Tonart-Schreibweise“ steht jetzt im Abschnitt „Tonart-Feld“ der Gruppe „BPM- & Tonart-Analyse“; die eigene Gruppe „Tonart“ entfällt.
- libsonare ist eine optionale Abhängigkeit (`requirements.txt`; PyPI-Wheel nur für macOS Apple Silicon). Fehlt sie, blendet die Oberfläche die Funktion aus. Die gebaute App wächst dadurch um rund 10 MB.

### Changed
- „Key in Datei schreiben“ heißt jetzt „Tonart-Schreibweise angleichen“ und wird nur noch für Dateien angeboten, deren Tonart-Schreibweise von der Einstellung abweicht (gestrichelter Rahmen). Es gibt sie jetzt auch in den Einzelprüfungen.
- Sammelleisten (Tabelle und Einzelprüfungen): Zwei getrennte Icons ohne Menü: „BPM/Tonart analysieren“ (Wellenform) ist immer da, „Tonart-Schreibweise angleichen“ (Notenschlüssel) nur, wenn in der Auswahl mindestens ein Track abweicht.
- Einstellungen: Die Gruppe heißt „BPM & Tonart“. Im Abschnitt „Tonart-Feld“ erklärt der Hilfetext, dass die Schreibweise sowohl für die Analyse als auch fürs Angleichen gilt, und eine Hinweiszeile nennt, wie viele Bibliotheksdateien abweichen.
- Intern: `tags.key_file_value()` ist die einzige Stelle, die Tonart und `key_notation` zur Dateischreibweise verbindet (Tags-Dialog, Angleichen, Analyse).

## [1.7.4] - 2026-10-10

### Changed
- Listenkopf von Genre, Album und Künstler: Die Zahl oben rechts nennt jetzt die Anzahl der Genres, Alben bzw. Künstler statt der Gesamtzahl der Tracks.

## [1.7.3] - 2026-10-10

### Added
- Statistik: Neuer Reiter „Bibliothek“ mit einer Momentaufnahme des Bestands: Trackzahl, Spielzeit, Speicherbedarf, durchschnittliche Länge, Formate, Tag-Vollständigkeit (Cover, Genre, BPM, Tonart, Jahr, Albuminterpret), Jahrgänge, BPM-Verteilung, Tonarten (in den Camelot-Farben), Zugänge pro Monat und Jahr laut Music.app, Abdeckung (Rekordbox, Playlisten, Merklisten, ausgeblendet, als korrekt bestätigt) sowie Pflegehinweise (Tag-Auffälligkeiten, Duplikat-Gruppen). Neuer Endpunkt `/api/stats/library`.
- `./run.command stats` gibt dieselben Bestandskennzahlen im Terminal aus.

### Changed
- Statistik: Alle Diagramme (auch Aktionen und Wiedergabezeit pro Monat) stehen untereinander in voller Breite; die Achsenbeschriftung ist normaler Text und nicht mehr vertikal gestaucht.
- Statistik: Jahre außerhalb von 1900 bis nächstes Jahr zählen als „fehlt“ und dehnen die Jahrgangs-Achse nicht mehr.

## [1.7.2] - 2026-10-10

### Changed
- Genre-, Album- und Künstler-Liste: Die Werte im Listenkopf erscheinen als Buchstaben-Index mit A–Z-Leiste (Sprung zum Buchstaben), Abschnitten je Buchstabe samt Trennlinie und linksbündig angeordneten Bubbles; die Anzahl steht als Badge, auch bei ausgewähltem Eintrag gut lesbar.

## [1.7.1] - 2026-10-04

### Fixed
- Suche: Umlaute und Akzente werden beim Vergleich ignoriert („Kolsch“ findet „Kölsch“ und umgekehrt, ebenso é/e, ñ/n, č/c). Gilt für die normale Suche, Feldfilter, exakte Vergleiche, die unscharfe Suche und die Vorschläge im Suchfeld. Nicht abgedeckt: ß, ø, æ, ł sowie „oe“/„ae“ für ö/ä.

## [1.7.0] - 2026-10-04

### Added
- Tonart: Neue Spalte „Tonart“ mit farbigen Bubbles in den Farben des Camelot-Rads. Die Tonart wird beim Scannen aus dem Datei-Tag gelesen (ID3 `TKEY`, MP4-Freiform-Atom, Vorbis `INITIALKEY`) und für bestehende Bibliotheken beim nächsten Scan ohne `--force` nachgetragen.
- Tonart: Neuer Einstellungsabschnitt „Tonart“ mit der Schreibweise Camelot, Open Key oder Notennamen. Sie gilt für Tabelle, Tags-Dialog, geschriebene Datei-Tags und den Übertrag nach Rekordbox; gelesen werden immer alle drei Schreibweisen.
- Tonart: Weicht der Wert in der Datei von der Darstellung in TrackTab ab, hat die Bubble einen gestrichelten Rahmen; der Hinweistext nennt den Datei-Wert.
- Tonart: Im Tags-Dialog bearbeitbar (einzeln und für mehrere Tracks) mit Vorschlägen für alle 24 Tonarten in der gewählten Schreibweise.
- Tonart: „Key in Datei schreiben“ im Zeilenmenü ⋮ und in der Sammelleiste schreibt die in TrackTab geführte Tonart in den Datei-Tag (Tracks ohne Tonart und mit schon identischem Wert werden übersprungen).
- Tonart: Suche mit `/Key` bzw. `/Tonart` in jeder Schreibweise (eine reine Zahl trifft Moll und Dur), sortierbar nach der Position auf dem Rad, und als Regelfeld in Smart Playlists.
- Rekordbox: Beim Übertragen neuer Tracks wird die Tonart mit gesetzt (bestehende Rekordbox-Einträge bleiben unberührt).
- Neues Icon `clef-treble` im vendorten Lucide-Satz.

### Changed
- BPM-Spalte: Ganze Werte erscheinen ohne „,0“ (`130` statt `130,0`), echte Nachkommastellen bleiben (`127,5`).
- Tags-Dialog: BPM beginnt eine neue Zeile, die Tonart steht dahinter.
- Einstellungen → Darstellung: Designfarbe über die volle Breite, danach die beiden Schalter je zur Hälfte, dann der Browser für die Web-UI.
- Smart Playlists: „Begrenzen auf“ im Regel-Dialog ist jetzt ein Schalter (bei „aus“ sind die zugehörigen Felder gesperrt); Zahlenfeld und Auswahlfelder passen optisch zu den übrigen Formularfeldern. Als Auswahlkriterium bleiben „zuletzt hinzugefügt“ und „Zufall“ (der niedrigste Cutoff und der Künstler entfallen; bereits so gespeicherte Listen behandeln das wie „zuletzt hinzugefügt“).

## [1.6.1] - 2026-10-03

### Fixed
- Warteschlange: Mehrere Fassungen desselben Liedes (z. B. „Replay“, „Replay (Remix)“, „Replay - … Edit“ vom selben Interpreten) landen nicht mehr direkt hintereinander. Der Titelvergleich ignoriert jetzt Klammer- und „ - “-Zusätze, und die automatisch gefüllte Warteschlange nimmt nur eine Fassung auf (auch ohne Zufallswiedergabe). Weitere Fassungen rücken nur nach, wenn sonst zu wenige Titel übrig bleiben. Von Hand eingereihte Titel bleiben unberührt.

## [1.6.0] - 2026-10-03

### Added
- Suche: Exakter Vergleich mit `=` hinter einem Textfeld (`/Album =Pop` findet nur das Album „Pop", nicht „King of Pop"; auch `="Pop Hits"` und Gruppen wie `(=Pop OR =Rock)`).
- Suche: Leere Felder finden mit `=` allein oder `=""` (z. B. `/Album =`, `/Genre =""`, `/Jahr =""`).
- Suche: Neue Schalter `/Cover`, `/Music` und `/Rekordbox` (mit `/No` verneinbar) für Tracks mit/ohne Cover bzw. in Music.app/Rekordbox.
- Suche: Die Autovervollständigung zeigt hinter jedem Vorschlag, ob es ein Künstler, Titel oder Album ist.

### Changed
- Suche: Der Freitext durchsucht jetzt auch das Album (bisher nur Künstler, Titel und Pfad); Albumnamen erscheinen auch in den Vorschlägen.

## [1.5.2] - 2026-10-03

### Changed
- Statistik: Die Umbenennungen heißen jetzt „Ansicht Künstler/Album/Genre: … umbenannt" (statt „Interpret"/„Album"/„Genre umbenannt").

### Fixed
- Statistik: „Auffälligkeiten-Fix" und „Rekordbox-Tags übertragen" zeigten den rohen Schlüssel statt eines Anzeigenamens.

## [1.5.1] - 2026-10-03

### Fixed
- Music.app: Der Playlisten-Baum folgt jetzt der Reihenfolge der Seitenleiste in Music.app (Ordner und Listen gemischt, vorher erst alle Listen, dann alle Ordner).

## [1.5.0] - 2026-10-03

### Added
- Rekordbox: Tag-Änderungen aus dem Zusammenführen (Genre/Interpret/Album) werden nicht mehr sofort nach Rekordbox geschrieben, sondern vorgemerkt. Der Knopf „Rekordbox abgleichen" zeigt die Anzahl als Zähler; die neue Option „Vorgemerkte Tags übertragen" schreibt alle gesammelt in einem Durchlauf (ein Backup der `master.db` statt eines je Zusammenführung).

### Changed
- Zusammenführen: Der Music.app-Abgleich fragt nur noch einmal alle Tracks mit dem alten Wert ab, statt je Track die ganze Bibliothek nach dem Titel zu durchsuchen (deutlich schneller bei großen Bibliotheken; Titel-Abgleich bleibt als Rückfall).

## [1.4.4] - 2026-10-03

### Changed
- Aufräumen: Bei Alben zeigen die Zusammenführungs-Vorschläge und der Ziel-Dialog den Künstler in eckigen Klammern hinter dem Albumnamen (wie in den Bubbles), damit erkennbar ist, welches Album gemeint ist.
- Aufräumen: Die Box mit den Zusammenführungs-Vorschlägen wird bis 500 px hoch (vorher 240 px), danach scrollt sie.

## [1.4.3] - 2026-10-02

### Fixed
- Tags bearbeiten: Hat eine Datei kein Künstler-Tag, zeigte das Feld „Künstler" ersatzweise den Albumkünstler, und Speichern meldete „Keine Änderungen". Jetzt weist eine Info-Box auf den Ersatzwert hin, und Speichern schreibt ihn als Künstler-Tag in die Datei.
- Tags bearbeiten: Die Auffälligkeiten (z. B. „Künstler fehlt") werden nach dem Speichern neu geprüft und verschwinden sofort, nicht erst nach einem erneuten Scan.

## [1.4.2] - 2026-10-02

### Fixed
- Auffälligkeiten: Der Hinweis „Interpret fehlt" heißt jetzt „Künstler fehlt" und passt damit zur Bezeichnung des Feldes in der übrigen Oberfläche.

## [1.4.1] - 2026-10-02

### Fixed
- Rekordbox: Ordner und Playlisten erscheinen im Seitenbaum jetzt in derselben Reihenfolge wie in Rekordbox (bisher in der Reihenfolge ihres Anlegens).

## [1.4.0] - 2026-10-02

### Added
- Tracks lassen sich per Drag & Drop auf normale Rekordbox-Playlisten im Baum ziehen (Rekordbox muss geschlossen sein; Prüfung beim Ziehen, beim Ablegen und serverseitig). `/api/rekordbox-add-playlist` nimmt dafür optional `playlist_id`.
- Rekordbox-Playlisten bearbeiten: „Aus Rekordbox-Playlist entfernen" und „Aus Rekordbox-Sammlung entfernen" (wie Rekordbox' „Von der Sammlung entfernen", inkl. Sicherung der Analyseordner), Reihenfolge per Verschieben ändern. Gelöscht wird wie bei Rekordbox selbst nur als Markierung (Soft-Delete).
- Neue Spalte „#" zeigt die Position in Rekordbox-, Music-App- und eigenen Playlisten; Spaltensortierung lässt diese Reihenfolge unverändert.

### Fixed
- Rekordbox: In Rekordbox entfernte Tracks und Playlist-Einträge (dort nur als gelöscht markiert) galten in TrackTab weiter als vorhanden — beim Präsenz-Abgleich, bei Cues/Wellenform und beim Hinzufügen (ein früher entfernter Eintrag wurde als „schon vorhanden" übersprungen, ein neuer Eintrag konnte an einem unsichtbaren Track landen).
- Rekordbox: Hinzufügen hinterließ Lücken in der Track-Nummerierung der Playlist.
- Schreibzugriffe auf Rekordbox prüfen jetzt auch den Hintergrunddienst „rekordboxAgent".

## [1.3.1] - 2026-10-01

### Fixed
- Rekordbox-Smart-Playlists mit Zeitregel (z. B. „hinzugefügt in den letzten 6 Monaten") lassen sich jetzt anzeigen. `pyrekordbox` wertet solche Regeln fehlerhaft aus; TrackTab rechnet sie jetzt selbst in einen festen Stichtag um.
- Beim Verschieben in den Papierkorb wird der Track jetzt immer auch aus Music.app entfernt, sobald eine Music App eingestellt ist — nicht mehr nur, wenn TrackTab ihn selbst dorthin importiert hatte. Entfernt wird nur ein Treffer mit exakt gleichem Dateipfad; die Rückmeldung „aus Music.app entfernt" erscheint nur noch, wenn tatsächlich etwas entfernt wurde.

## [1.3.0] - 2026-09-22

### Added
- Die installierte PWA kann TrackTab jetzt direkt starten, wenn der lokale Server nicht läuft: Die Hinweisseite zeigt das TrackTab-Symbol und einen Knopf **Starten**, der die App über ein eigenes URL-Schema (`tracktab://`) öffnet und die Seite automatisch neu lädt, sobald der Server bereit ist. Funktioniert nur mit der gebauten App, nicht im Terminal-Betrieb.

### Changed
- Nach dem Beenden (Knopf **Beenden**) zeigt TrackTab jetzt denselben Bildschirm wie bei einem nicht erreichbaren Server, statt eines separaten Hinweises — die Seite lädt sich automatisch neu, sobald der Server wirklich gestoppt hat.

## [1.2.0] - 2026-09-22

### Added
- Ein eigener App-Build (`dist/TrackTab.app`, auch über die von `build_app.sh` angelegte Verknüpfung in `/Applications`) nutzt jetzt einen eigenen Datenordner (`TrackTab-Build`) und einen eigenen Portbereich statt sich mit einer per .dmg installierten Version Datenbank, Einstellungen und Port zu teilen — beide Varianten können jetzt gleichzeitig laufen, ohne sich gegenseitig zu beeinflussen.

## [1.1.0] - 2026-09-22

### Added
- TrackTab laesst sich jetzt als eigene App installieren (Progressive Web App): ueber das Installiersymbol in der Adressleiste (Chrome/Edge) oder „Zum Dock hinzufuegen" (Safari) oeffnet sich die Oberflaeche danach in einem eigenen Fenster ohne Browser-Tabs/Adressleiste statt in einem normalen Tab. Der lokale Server muss dafuer weiterhin laufen.

## [1.0.3] - 2026-09-20

### Fixed
- Die Scan-Abschlussmeldung („Fertig — … — Seite neu laden“) bleibt nach dem Neuladen nicht mehr stehen: Der Server hält das Ergebnis des letzten Scans bis zum nächsten Scan vor, die frisch geladene Seite zeichnete es sofort wieder. Ein Tab merkt sich jetzt, welche Abschlussmeldung er schon gezeigt hat, ein neuer Scan zeigt wieder eine neue.

## [1.0.2] - 2026-09-20

### Fixed
- Der Track-Zähler einer Merkliste bzw. Playlist im Seitenbaum zählt jetzt sofort mit, wenn Tracks per Sammelaktion, Einzel-Merken, Drag & Drop oder „Aus Liste entfernen" hinzukommen oder wegfallen — bisher erst nach einem Neuladen. Schlägt der Serveraufruf fehl, springt der Zähler auf den alten Stand zurück.

## [1.0.1] - 2026-09-20

### Changed
- Quick Fix „Cover ungewöhnlich groß": übergroße eingebettete Cover werden jetzt auf ca. 1000 px (längere Kante) statt 500 px verkleinert und neu als JPEG komprimiert. Die Erkennung (> 2 MB) bleibt unverändert.

## [1.0.0] - 2026-09-20

Erste Ausgabe.

### Added
- Spektrale Cutoff-Analyse für MP3, AAC/M4A, ALAC, FLAC, WAV, AIFF — erkennt hochgerechnete/transcodierte Dateien anhand der Tiefpasskante des ersten Encodings.
- Verdikt-Logik in zwei Modi: Bitrate-Klasse via Cutoff für verlustbehaftete Formate (MP3, AAC), reine Kantenerkennung für verlustfreie Formate (ALAC/FLAC/WAV/AIFF).
- Lokale Web-Oberfläche: durchsuchbare Prüfliste, Wellenform mit Hot-Cues, Spektrum-Vorschau, Mediaplayer, Sammelaktionen, Bearbeiten- und Player-Layout mit frei konfigurierbaren Spalten.
- Benannte Spaltenansichten (Reihenfolge, Sichtbarkeit, Breite), je Liste zuweisbar, mit wählbarer Standardansicht.
- Play-, Smart- und Merklisten in einem gemeinsamen Baum; Merklisten sind markierte Playlisten und übernehmen deren Farbe und Symbol (bis zu vier). Feste, schreibgeschützte Status-Listen für Korrekt, Verdächtig, Fake, Unklar und Manuell korrigiert.
- Playlisten-Bäume aus Music.app und Rekordbox werden im selben Baum schreibgeschützt mitangezeigt (Ordner und Smart Playlists inklusive).
- Metadaten-Editor (Titel, Interpret, Album, Albumkünstler, Komponist, Genre, Jahr, BPM, Cover, Kommentar) inkl. Online-Vorschlägen (iTunes/Deezer/MusicBrainz) und Sammelbearbeitung.
- Genre-, Album- und Künstler-Clean-up: Vorschläge für zusammenzuführende Schreibweisen, verwaiste Ordner, Auffälligkeiten in den Tags.
- Bitrate-Korrektur per Re-Encoding (MP3/AAC) mit Übernahme aller Tags inkl. Serato-/Rekordbox-Frames.
- Format-Konverter (MP3 320 kbit/s CBR oder AIFF) für ausgewählte Tracks, inkl. Schutz gegen Hochrechnen, automatischem Music.app-Import und Rekordbox-Pfadkorrektur.
- Automatisches Umbenennen nach frei konfigurierbarem Muster (Vorgabe `{artist}_{title}_{bpm}_{key}_{bitrate}_{year}`), ausschließlich für Dateien außerhalb der Bibliotheksordner.
- Duplikaterkennung über Datei-Hash oder Interpret+Titel+Dauer.
- Einzeldatei-Check ohne Bibliotheksscan („Einzelprüfung"/Drops) per Drag & Drop oder Dateiauswahl, mit eigener, unabhängiger Spaltenkonfiguration; „Bitrate korrigieren" und Tag-Bearbeitung funktionieren dort auch ohne Datenbankzeile.
- Music.app-Import (inkl. Pfadkorrektur, wenn Music.app die Datei in seinen Medienordner verschiebt) und Rekordbox-Playlist-Abgleich mit Auto-Relocate für verschobene Dateien.
- Warteschlange mit „Zuletzt gehört"; ist die Liste durchgehört und „Liste wiederholen" nicht aktiv, werden automatisch 25 neue Titel aus der aktuellen Filteransicht nachgelegt.
- Statistik-Dashboard: Jahres-/Monats-Auswertung aus Änderungsprotokoll und tatsächlicher Wiedergabezeit (Aktionen pro Monat, Gesamt-Hörzeit, meistgehörte Titel/Interpreten/Genres); „Playlist aus Top 50 erstellen" legt aus den meistgehörten Titeln eines Jahres eine neue Playlist an.
- Änderungsprotokoll als JSON Lines ohne Auto-Löschung, Drag-Export als ZIP, Playlist-Export, CSV- und M3U8-Export der auffälligen Tracks.
- Scan-Optionen mit Toggles für Cutoff/Lautheit/Metadaten; `scan --covers` für einen reinen Cover-Abgleich mit Music.app ohne vollen Neu-Scan.
- Einstellung „Browser für Web-UI": legt fest, in welchem Browser sich die Oberfläche beim App-Start und per Dock-Symbol öffnet.
- Oberfläche vollständig über Sprachdateien (Deutsch, Englisch angelegt), Hell- und Dunkeldesign mit wählbarer Designfarbe.
- `calibrate`-Regressionsprüfung: testet die Cutoff-Erkennung an selbst erzeugten Transcodes (MP3, AAC, Lossless-Rewrap).
- macOS-App-Bundle per PyInstaller mit eigenem App-Symbol, Einzelinstanz-Schutz, Cmd+Q/Dock-Beenden; `package_dmg.sh` verpackt es mit eigenständig gemachtem ffmpeg/ffprobe zu einer einzelnen `.dmg` — Installation auf einem fremden Mac ganz ohne Terminal.
- README, Handbuch, Installationsanleitung und technische Referenz inkl. Screenshots zu allen Funktionen und Icon-Referenz der Knopfleiste.

### Performance
- Report-Neubau vom Anfrageweg entkoppelt: gebacken wird gebündelt in einem Hintergrund-Thread (0,35 s Sammelfenster) und spätestens beim nächsten Ausliefern der Seite. Ein Neubau kostet an echtem Material rund 600 ms (10.822 Zeilen → 10 MB HTML + CSV + M3U); eine Sammelaktion über 50 Tracks löst damit 2 statt 50 Neubauten aus.
- Server liefert Seite und Daten gepackt aus (gzip): Seitenaufruf 9,8 → 2,5 MB, Markierungslisten 1.430 → 310 KB. Der gepackte Report wird vorgehalten statt bei jedem Aufruf neu erzeugt.
- Messungen laufen außerhalb des globalen Locks: „Track neu analysieren" und der Import aus der Einzelprüfung halten die Oberfläche nicht mehr an (rund 2 s je Datei, bei 20 Tracks also etwa 40 s Stillstand). Dasselbe gilt für Abfragen an Music.app und Rekordbox.
- Wertvorschläge der Suche: ein einmal gebauter `Intl.Collator` statt eines neuen je Vergleich — **161 → 8 ms** je Tastendruck (5.606 Albumwerte, in Chrome gemessen).
- Tabellensortierung über vorberechnete Sortierschlüssel: Sortierung nach „Datei" **54 → 32 ms** bei 10.822 Zeilen, Reihenfolge an allen 17 Spalten in beide Richtungen gegengeprüft.
- Suchbereich je Zeile wird einmal gebildet und behalten: **34 → 21 ms** je Tastendruck, der einmalige Aufbau (58 ms) läuft im Leerlauf nach dem ersten Zeichnen.
- Wellenform: Balken werden einmal in eine eigene Ebene gerechnet und pro Bild nur kopiert; die Abspielposition läuft aus einer einzigen `requestAnimationFrame`-Schleife statt aus `ontimeupdate`; kein `getComputedStyle()` und keine Layout-Abfrage im Zeichenpfad; ein gemeinsamer `MutationObserver` für alle aufgeklappten Zeilen.
- `db.connect()` richtet Schema, Spaltenmigration und feste Listen einmal je Datenbankdatei und Prozess ein statt bei jeder HTTP-Anfrage; Datenbank im WAL-Modus, die reinen Lesepfade brauchen dadurch kein globales Lock mehr.
- `/api/audio` liefert per `sendfile()` aus und unterstützt `ETag`/`If-None-Match`/`If-Range`; `/api/cover` darf zwischengespeichert werden; `/api/waveform` teilt gleichzeitige Anfragen für denselben Pfad auf einen ffmpeg-Lauf auf.
- Markierungstabellen werden einmal je Aufruf gelesen statt je Ausgabezeile (bei 50 importierten Tracks vorher über 800.000 gelesene Zeilen).
- Drag & Drop schreibt blockweise in die temporäre Datei statt den gesamten Inhalt in den Arbeitsspeicher zu laden.

### Security
- Herkunftsprüfung des lokalen Servers gegen Rechnername **und** tatsächlich gebundenen Port — eine andere Seite auf `127.0.0.1` gilt damit nicht als die eigene Oberfläche (Schutz gegen CSRF und DNS-Rebinding).
- Dateizugriffe gegen die Datenbank und zusätzlich gegen eine feste Liste bekannter Audio-Endungen geprüft (`config.AUDIO_EXTENSIONS`). Freigaben aus der nativen Dateiauswahl verfallen nach 12 Stunden ohne Benutzung und sind gedeckelt.
- Beim Setzen eines Covers entscheiden die Kopfbytes über den geschriebenen Bildtyp, nicht der mitgeschickte `Content-Type`. Ausgelieferte Cover-Typen stammen aus einer festen Liste (kein SVG).
- In den Report eingebettete Daten werden für den `<script>`-Kontext escapet — ein `</script>` in einem Tag hätte sonst den Skriptblock beendet.
- Cover-Download aus dem Netz nur von öffentlich erreichbaren Adressen (kein localhost/privates Subnetz), mit Größenlimit und Prüfung des Bildformats. Programmpfade aus den Einstellungen müssen auf ein vorhandenes Programmbündel zeigen, Shop-Adressen auf `http`/`https`.
- Rekordbox-Schreibzugriffe laufen alle über eine gemeinsame eigene Sperre, mit `pgrep`-Prüfung und rohem Backup der `master.db` vor jedem Zugriff.

### Known limitations
- AAC-Bitrate-Klassifikation ist experimentell: weder ffmpegs nativer `aac`-Encoder noch Apples `aac_at` legen einen bitratenkorrelierten Tiefpass an wie LAME bei MP3 — Kalibrierung (28.08.2026) ergab nur 39 % Trefferquote (`aac`) bzw. ~6 % (`aac_at`), gegenüber 100 % bei MP3 und Lossless-Rewrap. AAC-Verdikte entsprechend mit Vorsicht behandeln.
- 224 und 256 kbit/s nutzen bei MP3 denselben LAME-Lowpass und sind spektral nicht unterscheidbar.
