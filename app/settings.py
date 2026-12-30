"""
Einstellungen fuer die Oberflaeche.

Geaenderte Werte landen in config.local.yaml — die dokumentierte config.yaml
mit den Kalibrier-Messwerten bleibt unangetastet und dient weiter als
Rueckfallebene. Ein leeres config.local.yaml bedeutet also: alles auf Vorgabe.

Die Klassengrenzen werden je Codec (MP3, AAC) als einzelne Felder gezeigt
statt als verschachtelte Liste; sie werden beim Speichern wieder zu ihrer
jeweiligen Leiter in cfg["cutoff_classes"] zusammengesetzt.
"""
from __future__ import annotations

import functools
import math
import os
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit

import yaml

from . import ableton as ableton_mod
from . import commentfield as commentfield_mod
from . import config as cfgmod
from . import fullbackup
from . import rename as rename_mod

_CLASS_KEYS_MP3 = {"class_320_khz": 320, "class_256_khz": 256,
                    "class_192_khz": 192, "class_128_khz": 128}
_CLASS_KEYS_AAC = {"aac_class_256_khz": 256, "aac_class_192_khz": 192,
                    "aac_class_128_khz": 128}
# Ladder-Name (siehe cfg["cutoff_classes"]) je Key-Set
_LADDER_KEYS = {"mp3": _CLASS_KEYS_MP3, "aac": _CLASS_KEYS_AAC}

# Auto-Cue-Konfidenz als Stufe (autocue/slots.py: CONFIDENCE_LEVELS).
_CONF_LEVELS = [{"value": "very_safe", "label": "Sehr sicher"},
                          {"value": "safe", "label": "Sicher"},
                          {"value": "normal", "label": "Normal"},
                          {"value": "risky", "label": "Riskant"},
                          {"value": "very_risky", "label": "Sehr riskant"}]


GROUPS = [
    {
        "id": "library", "title": "Bibliothek",
        "note": "Nach Änderungen hier ist ein neuer Scan nötig.",
        "fields": [
            {"key": "library_paths", "type": "folderlist", "label": "Ordner",
             "help": "Über den Knopf einen oder mehrere Ordner auswählen. "
                     "~ steht für dein Benutzerverzeichnis."},
            {"key": "watch_library", "type": "bool", "width": "full", "break": True,
             "label": "Ordner automatisch überwachen",
             "help": "Neue Dateien in den Ordnern werden gemeldet, auch solche, die "
                     "bei geschlossenem TrackTab hinzugekommen sind."},
            # Eintrag mit "/" = genau dieser Ordner, sonst jeder Ordner dieses
            # Namens (scanner._exclusions()).
            {"key": "exclude_dirs", "type": "folderlist", "label": "Ordner überspringen",
             "names": True, "allow_empty": True,
             "help": "Gewählte Ordner werden samt Unterordnern nicht durchsucht. "
                     "Ein reiner Name (z. B. „Ableton“) überspringt jeden Ordner, "
                     "der so heißt."},
            {"key": "extensions", "type": "list", "label": "Dateiendungen", "break": True, "width": "half",
             "help": "Komma-getrennt. Empfehlung: .mp3, .m4a, .flac, .wav, .aiff — "
                     "ALAC/AAC werden im .m4a-Container automatisch anhand des "
                     "Codecs unterschieden. .aac (Rohdaten ohne Container) nur "
                     "bei Bedarf ergänzen, kommt selten vor."},
            {"key": "min_duration_s", "type": "number", "label": "Mindestdauer", "break": True, "width": "half",
             "unit": "s", "min": 0, "max": 600, "step": 1,
             "help": "Kürzere Dateien werden nicht beurteilt."},
            {"key": "workers", "type": "number", "width": "half",
             "label": "Gleichzeitig analysierte Dateien",
             "min": 0, "max": 32, "step": 1,
             "help": "Wie viele Dateien der Scan parallel misst, je eine pro "
                     "Prozessorkern. 0 = alle Kerne bis auf einen (schnellster "
                     "Scan). Ein kleinerer Wert lässt den Mac während des Scans "
                     "flüssiger bedienbar, der Scan dauert dafür länger. Gilt ab "
                     "dem nächsten Scan, ohne neu scannen zu müssen."},
            {"key": "orphan_cleanup", "type": "button", "label": "Verwaiste Ordner",
             "icon": "trash", "after": "library_paths"},
        ],
    },
    {
        "id": "display", "title": "Sprache & Schrift",
        "fields": [
            {"key": "ui_language", "type": "select", "label": "Sprache",
             "options": [{"value": "auto", "label": "Automatisch (Browser)"},
                         {"value": "de", "label": "Deutsch"},
                         {"value": "en", "label": "English"}],
             "help": "„Automatisch“ übernimmt die Spracheinstellung des Browsers. "
                     "Beim Speichern laedt die Seite automatisch neu."},
            {"key": "keyboard_layout", "type": "select", "label": "Tastaturlayout",
             "options": [{"value": "auto", "label": "Automatisch (nach Sprache)"},
                         {"value": "qwertz", "label": "QWERTZ"},
                         {"value": "qwerty", "label": "QWERTY"},
                         {"value": "azerty", "label": "AZERTY"}],
             "help": "Für die Tastenkürzel der DJ-Ansicht (Loops, Sprünge, Cues). "
                     "„Automatisch“ leitet das Layout aus der Sprache ab."},
            {"key": "font_size", "type": "select", "label": "Schriftgröße",
             "options": [{"value": "klein", "label": "Klein"},
                         {"value": "mittel", "label": "Mittel"},
                         {"value": "gross", "label": "Groß"}],
             "help": "Wirkt sofort auf die gesamte Oberfläche."},
        ],
    },
    {
        "id": "design", "title": "Design",
        "fields": [
            {"key": "accent_color", "type": "color", "label": "Designfarbe",
             "options": [
                 {"value": "red", "label": "Rot"},
                 {"value": "orange", "label": "Orange"},
                 {"value": "yellow", "label": "Gelb"},
                 {"value": "green", "label": "Grün"},
                 {"value": "skyblue", "label": "Hellblau"},
                 {"value": "blue", "label": "Blau"},
                 {"value": "indigo", "label": "Indigo"},
                 {"value": "crimson", "label": "Pink"},
                 {"value": "purple", "label": "Lila"},
                 {"value": "brown", "label": "Braun"},
                 {"value": "slate", "label": "Schiefergrau"},
                 {"value": "dustyrose", "label": "Altrosa"},
             ],
             "help": "Akzentfarbe für aktive Knöpfe, den Player-Fortschritt und "
                     "Ähnliches. Wirkt sofort auf die gesamte Oberfläche. "
                     "Dieselbe Palette wie Merklisten und Playlisten."},
            {"key": "theme", "type": "select", "label": "Farbschema",
             "options": [{"value": "auto", "label": "Automatisch (System)"},
                         {"value": "light", "label": "Hell"},
                         {"value": "dark", "label": "Dunkel"}],
             "help": "„Automatisch“ folgt der Systemeinstellung des Rechners."},
            {"key": "waveform_style", "type": "select",
             "label": "Waveform-Farbe in Bearbeiten und Player",
             "options": [{"value": "standard", "label": "Standard (grau)"},
                         {"value": "rgb", "label": "RGB"},
                         {"value": "3band", "label": "3-Band"}],
             "help": "Die Waveform erzeugt TrackTab hier immer selbst, auch für "
                     "Tracks in Rekordbox. Beim ersten Öffnen eines Tracks dauert "
                     "die Farbe rund eine Sekunde, danach ist sie gespeichert."},
        ],
    },
    {
        "id": "behavior", "title": "Verhalten",
        "fields": [
            {"key": "pin_filter_bar", "type": "bool",
             "label": "Filterleiste anheften",
             "help": "Hält Listen, Status, Suche und die Sammelaktionen beim "
                     "Scrollen am oberen Fensterrand fest. Je nach "
                     "Fensterbreite bricht die Leiste auf mehrere Zeilen um "
                     "und kostet dann einiges an Höhe."},
            {"key": "infinite_scroll", "type": "bool",
             "label": "Endlos-Scrollen",
             "help": "Lädt beim Erreichen des unteren Listenendes automatisch "
                     "20 weitere Treffer nach, statt \"weitere laden\" von "
                     "Hand anklicken zu müssen."},
            {"key": "external_browser", "type": "app", "appList": "browsers",
             "label": "Browser für Web-UI", "break": True, "width": "half",
             "help": "Programm, in dem sich die Oberfläche beim App-Start "
                     "und beim Klick aufs Dock-Symbol öffnet. Leer lassen, "
                     "dann wird der Standardbrowser des Systems verwendet."},
            {"key": "update_check_on_start", "type": "bool", "break": True,
             "label": "Beim Start nach Updates suchen",
             "help": "Fragt beim Start der App bei GitHub nach, ob es eine "
                     "neuere Version gibt, und zeigt dann einen Hinweis mit "
                     "den Änderungen. Gesendet wird nur die Anfrage selbst, "
                     "nichts aus deiner Bibliothek. „Auf Updates prüfen“ unten "
                     "links funktioniert auch, wenn der Schalter aus ist."},
        ],
    },
    {
        "id": "search", "title": "Suche",
        "fields": [
            {"key": "search_typo_tolerance", "type": "number", "label": "Tippfehler-Toleranz",
             "min": 0, "max": 1, "step": 0.05,
             "help": "Wie tolerant die Suche gegenüber Tippfehlern ist. 0 = nur "
                     "exakte Treffer, 1 = sehr tolerant. Wirkt wortweise, auch "
                     "in den /Parameter-Werten."},
            {"key": "search_autocomplete_min_chars", "type": "number",
             "label": "Mindestzeichen für Autovervollständigung",
             "min": 0, "max": 10, "step": 1,
             "help": "Ab wie vielen getippten Zeichen die Werte-Vorschläge "
                     "eines /Parameters erscheinen (z. B. /Genre ho…). Gilt "
                     "nicht für die Vorschlagsliste der Parameternamen selbst "
                     "(/al → /Album) — die greift immer schon ab dem ersten "
                     "Zeichen — und nicht für /Status, dessen kurze feste "
                     "Werteliste sofort vollständig erscheint."},
            {"key": "default_search_filters", "type": "paths", "label": "Standard-Suchfilter",
             "break": True, "allow_empty": True,
             "help": "Ein /Parameter-Ausdruck je Zeile, gleiche Syntax wie das "
                     "Suchfeld (siehe Suchhilfe dort), z. B. „/No /Genre "
                     "Acapella“. Wird IMMER zusätzlich zur eingegebenen Suche "
                     "angewendet (UND-verknüpft) und als eigene, andersfarbige "
                     "Chips unter der Suchleiste angezeigt. Ein Klick auf × "
                     "dort blendet einen Filter nur für die aktuelle Sitzung "
                     "aus. Das Speichern-Symbol an einem Such-Badge trägt ihn "
                     "hier ein, das durchgestrichene an einem Standardfilter "
                     "entfernt ihn."},
        ],
    },
    {
        "id": "bpmkey", "title": "Analyse: BPM, Tonart, Genre & Stimmung",
        "fields": [
            {"key": "bpmkey_max_minutes", "type": "number", "width": "half",
             "requires": "analysis",
             "label": "Längere Dateien überspringen", "unit": "min",
             "min": 1, "max": 600, "step": 1,
             "help": "Dateien über dieser Länge (z. B. DJ-Mixe) werden nicht "
                     "gemessen. Gilt für alle Analysen auf dieser Seite."},
        ],
    },
    {
        "id": "bpmkey_key", "parent": "bpmkey", "title": "Tonart",
        "fields": [
            {"key": "measure_key", "type": "bool", "width": "half", "reload": True,
             "requires": "bpmkey",
             "label": "Tonart messen",
             "help": "Aus = die Tonart wird nirgends gemessen (Knöpfe, Scan, "
                     "Einzelprüfungen)."},
            {"key": "bpmkey_write_key", "type": "select", "width": "half",
             "requires": ["bpmkey", "on:measure_key"],
             "label": "In Tonart-Feld schreiben",
             "options": [{"value": "yes", "label": "Ja"},
                         {"value": "if_empty", "label": "Ja, nur wenn leer"},
                         {"value": "no", "label": "Nein"}],
             "help": "Tag „Initial Key“ (TKEY). „Nur wenn leer“ lässt eine "
                     "vorhandene Tonart stehen, „Ja“ überschreibt sie."},
            {"key": "key_auto_drops", "type": "bool", "width": "half",
             "requires": ["bpmkey", "on:measure_key"],
             "label": "Tonart automatisch messen",
             "help": "Misst neue Dateien in den Einzelprüfungen sofort."},
            {"key": "key_notation", "type": "select", "label": "Tonart-Schreibweise",
             "width": "half",
             "options": [{"value": "camelot", "label": "Camelot (8A)"},
                         {"value": "openkey", "label": "Open Key (1m)"},
                         {"value": "notes", "label": "Notennamen (Am)"}],
             "help": "Gilt für neu analysierte Tonarten und für „Tonart-"
                     "Schreibweise angleichen“ (Dateien mit gestricheltem "
                     "Rahmen, Notenschlüssel-Symbol in der Sammelleiste). Wirkt "
                     "außerdem in der Tabelle, im Tags-Dialog, im Kommentar "
                     "und beim Übertrag nach Rekordbox. Beim Einlesen werden "
                     "alle drei Schreibweisen erkannt. Die Farben der "
                     "Tonart-Bubbles folgen immer dem Camelot-Rad."},
        ],
    },
    {
        "id": "bpmkey_bpm", "parent": "bpmkey", "title": "BPM",
        "fields": [
            {"key": "measure_bpm", "type": "bool", "width": "half", "reload": True,
             "requires": "bpmkey",
             "label": "BPM messen",
             "help": "Aus = das Tempo wird nirgends gemessen (Knöpfe, Scan, "
                     "Einzelprüfungen)."},
            {"key": "bpmkey_write_bpm", "type": "select", "width": "half",
             "requires": ["bpmkey", "on:measure_bpm"],
             "label": "In BPM-Feld schreiben",
             "options": [{"value": "yes", "label": "Ja"},
                         {"value": "if_empty", "label": "Ja, nur wenn leer"},
                         {"value": "no", "label": "Nein"}],
             "help": "Wird als ganze Zahl gespeichert. „Nur wenn leer“ lässt "
                     "einen vorhandenen Wert stehen, „Ja“ überschreibt ihn."},
            {"key": "bpm_auto_drops", "type": "bool", "width": "half",
             "requires": ["bpmkey", "on:measure_bpm"],
             "label": "BPM automatisch messen",
             "help": "Misst neue Dateien in den Einzelprüfungen sofort."},
        ],
    },
    {
        "id": "bpmkey_genre", "parent": "bpmkey", "title": "Genre",
        "fields": [
            {"key": "measure_genre", "type": "bool", "width": "half", "reload": True,
             "requires": "genremood",
             "label": "Genre messen",
             "help": "Liefert Vorschläge im Genre-Feld des Tags-Dialogs, in die "
                     "Datei schreibt TrackTab sie nie von selbst. Aus = keine "
                     "Vorschläge. Bereits gemessene Tracks bleiben, wie sie sind."},
            {"key": "genremood_min_percent", "type": "number", "width": "half",
             "requires": ["genremood", "on:measure_genre"],
             "label": "Genre-Vorschläge ab", "unit": "%",
             "min": 1, "max": 90, "step": 1,
             "help": "Schwächere Treffer werden nicht vorgeschlagen. Es "
                     "erscheinen höchstens fünf Vorschläge."},
            {"key": "genre_auto_drops", "type": "bool", "width": "half",
             "requires": ["genremood", "on:measure_genre"],
             "label": "Genre automatisch messen",
             "help": "Misst neue Dateien in den Einzelprüfungen sofort."},
        ],
    },
    {
        "id": "bpmkey_mood", "parent": "bpmkey", "title": "Stimmung & Energie",
        "fields": [
            {"key": "measure_mood", "type": "bool", "width": "half", "reload": True,
             "requires": "genremood",
             "label": "Stimmung & Energie messen",
             "help": "Aus = weder Stimmungen noch Energie werden übernommen."},
            # Ohne requires: eigene Tags und Stimmungen von Hand brauchen keine Analyse.
            {"key": "genremood_write_mood", "type": "select", "width": "half",
             "label": "Stimmung & eigene Tags in die Datei schreiben",
             "options": [{"value": "yes", "label": "Ja"},
                         {"value": "if_empty", "label": "Ja, nur wenn leer"},
                         {"value": "no", "label": "Nein"}],
             "help": "Schreibt erst die Stimmungen, dann die eigenen Tags in das Mood-Feld "
                     "(MP3/WAV/AIFF: TXXX:MOOD, FLAC: MOOD, M4A: Freiform-Atom), z. B. "
                     "„Party, Happy, Warm-up“. Lesbar z. B. in Mp3tag und MusicBrainz Picard. "
                     "„Nur wenn leer“ gilt für die Analyse: ein vorhandener Inhalt bleibt "
                     "stehen. Änderungen von Hand im Tags-Dialog werden immer geschrieben. "
                     "Beim Hinzufügen einer Datei liest TrackTab das Feld ein (bekannte "
                     "Stimmungen als Stimmung, alles andere als eigener Tag)."},
            {"key": "mood_auto_drops", "type": "bool", "width": "half",
             "requires": ["genremood", "on:measure_mood"],
             "label": "Stimmung & Energie automatisch messen",
             "help": "Misst neue Dateien in den Einzelprüfungen sofort."},
        ],
    },
    {
        "id": "stems", "title": "Stems",
        "fields": [
            {"key": "stems_model", "type": "model"},
            {"key": "stems_title_acapella", "type": "text", "width": "half",
             "requires": "stems",
             "label": "Titel-Zusatz Acapella",
             "help": "Wird an den Titel angehängt."},
            {"key": "stems_title_instrumental", "type": "text", "width": "half",
             "requires": "stems",
             "label": "Titel-Zusatz Instrumental"},
            {"key": "stems_genre_acapella", "type": "text", "width": "half",
             "requires": "stems",
             "break": True, "label": "Genre Acapella",
             "help": "Ersetzt das Genre des Haupttracks."},
            {"key": "stems_genre_instrumental", "type": "text", "width": "half",
             "requires": "stems",
             "label": "Genre Instrumental"},
            {"key": "stems_max_minutes", "requires": "stems", "type": "number", "width": "half",
             "break": True,
             "label": "Längere Dateien überspringen", "unit": "min",
             "min": 1, "max": 600, "step": 1,
             "help": "Dateien über dieser Länge (z. B. DJ-Mixe) werden nicht "
                     "getrennt. Rechenzeit rund ein Zehntel der Spieldauer, ohne "
                     "Grafikbeschleunigung rund ein Sechstel."},
        ],
    },
    {
        "id": "rename", "title": "Dateinamen",
        "fields": [
            {"key": "rename_pattern", "type": "text", "label": "Namensmuster",
             "placeholder": rename_mod.DEFAULT_PATTERN,
             "help": "## Platzhalter\n"
                     + "\n".join("• {" + k + "} = " + label
                                 for k, label in rename_mod.PLACEHOLDERS)
                     + "\n## Regeln\n"
                       "• „_“ trennt die Kategorien, „-“ Wörter innerhalb einer "
                       "Kategorie.\n"
                       "• Ein Platzhalter ohne Wert lässt seine Kategorie "
                       "ersatzlos entfallen — {bitrate} bleibt bei verlustfreien "
                       "Formaten (FLAC/WAV/AIFF/ALAC) leer.\n"
                       "• Alles wird klein geschrieben, Umlaute werden "
                       "ausgeschrieben (ä → ae).\n"
                       "## Beispiel\n"
                       "> daft-punk_get-lucky_116bpm_8a_320kbps_2013.mp3"},
        ],
    },
    {
        "id": "commentfield", "title": "Kommentar-Feld",
        "note_help": True,
        "note": "TrackTab schreibt Tonart, Tempo, Energie und andere Werte nach einem festen "
                "Muster in den Kommentar. Geschrieben wird, was da ist; kommt ein Wert später "
                "dazu, wird er ergänzt.",
        "fields": [
            {"key": "comment_pattern", "type": "text", "label": "Muster", "allow_empty": True,
             "placeholder": commentfield_mod.DEFAULT_PATTERN,
             "help": "Leer = TrackTab schreibt keinen Kommentar.\n"
                     "## Platzhalter\n"
                     + "\n".join("• {" + k + "} = " + label
                                 for k, label in commentfield_mod.PLACEHOLDERS)
                     + "\n## Regeln\n"
                       "• Zwischen zwei Platzhaltern steht ein Trennzeichen, z. B. „ - “, „ | “ "
                       "oder „, “. Ein Platzhalter ohne Wert entfällt samt Trennzeichen.\n"
                       "• {comment} setzt eigenen Text ein, z. B. „Purchased at Beatport“. Ohne "
                       "{comment} bleiben Tracks mit eigenem Text unverändert.\n"
                       "• „Energy 7“ stammt von Mixed In Key und hat eine andere Skala. Es "
                       "entfällt, außer das Muster enthält {energy_mik}.\n"
                       "• Die Tonart folgt der Schreibweise unter „BPM, Tonart und Genre“.\n"
                       "## Beispiel\n"
                       "> 8A - 128 - E7 - Purchased at Beatport"},
            {"key": "comment_mode", "type": "select", "width": "half",
             "label": "Vorhandene Werte",
             "options": [{"value": "keep", "label": "Behalten"},
                         {"value": "update", "label": "Aktualisieren"}],
             "help": "Behalten: Was im Kommentar steht, bleibt, nur Fehlendes kommt dazu. "
                     "Aktualisieren: Tonart, Tempo und die übrigen Werte folgen den Tag-Feldern."},
            {"key": "comment_auto", "type": "bool", "width": "half",
             "label": "Automatisch schreiben",
             "help": "Nach einer Analyse, und beim Scan, wenn zu einem Eintrag von TrackTab ein "
                     "Wert dazukommt. Ausgeschaltet schreibt TrackTab nur über die Liste "
                     "„Auffälligkeiten“."},
            {"key": "comment_markers", "type": "list", "width": "half", "break": True,
             "allow_empty": True, "label": "Markierungen",
             "help": "Komma-getrennt. Diese Kommentare bleiben unberührt. Die Zahl der Striche, "
                     "Leerzeichen und Groß-/Kleinschreibung zählen nicht."},
            {"key": "comment_skip_genres", "type": "list", "width": "half",
             "allow_empty": True, "label": "Genres ohne Eintrag",
             "help": "Komma-getrennt, z. B. Mixtape."},
        ],
    },
    {
        "id": "convert", "title": "Format konvertieren",
        "note": "Diese Zielformate stehen im Dialog „Format konvertieren“ zur Wahl, "
                 "immer in der höchsten Qualitätsstufe. Hochgerechnet wird nie: "
                 "Verlustfreie Ziele gibt es nur aus verlustfreien Dateien.",
        "note_help": True,
        "fields": [
            {"key": "convert_mp3_320", "type": "bool", "width": "half", "label": "MP3 320 kbit/s"},
            {"key": "convert_aac_256", "type": "bool", "width": "half", "label": "AAC 256 kbit/s"},
            {"key": "convert_aiff", "type": "bool", "width": "half", "label": "AIFF"},
            {"key": "convert_wav", "type": "bool", "width": "half", "label": "WAV"},
            {"key": "convert_flac", "type": "bool", "width": "half", "label": "FLAC",
             "help": "Music.app kann kein FLAC."},
            {"key": "convert_alac", "type": "bool", "width": "half", "label": "ALAC (Apple Lossless)"},
        ],
    },
    {
        "id": "tagclean", "title": "Weitere Titel-Prüfungen",
        "note_help": True,
        "note": "Prüfungen, die mehr als Suchen und Ersetzen brauchen. Alles andere steht oben als Ersetzungsregel.",
        "fields": [
            {"key": "tagclean_spaces", "type": "bool", "width": "full", "break": True,
             "label": "Mehrfache Leerzeichen",
             "help": "Macht mehrere Leerzeichen zu einem und entfernt sie am Rand. Nicht im Kommentar."},
            {"key": "tagwatch_trackno", "type": "bool", "width": "full", "break": True,
             "label": "Tracknummer / Interpret im Titel",
             "help": "Meldet „01 - Titel“, „1. Titel“ und „Interpret - Titel“. Die Korrektur steht als Vorschlag im Tags-Dialog."},
            {"key": "tagclean_web", "type": "bool", "width": "full", "break": True,
             "label": "Webadressen",
             "help": "Entfernt http://…, www.…, name.com und „Downloaded from …“."},
            {"key": "tagclean_web_tlds", "type": "list", "width": "half", "break": True,
             "box": "tagclean_web", "requires": ["on:tagclean_web"],
             "label": "Domain-Endungen",
             "help": "„name.com“, „site.ru“ gilt als Webadresse, wenn die Endung hier steht."},
            {"key": "tagwatch_remix", "type": "bool", "width": "full", "break": True,
             "label": "Remix-Schreibweise",
             "help": "Meldet Remix-Angaben, die von der gewählten Schreibweise abweichen. Der Vorschlag steht im Tags-Dialog."},
            {"key": "tagwatch_remix_style", "type": "select", "width": "half", "break": True,
             "box": "tagwatch_remix", "requires": ["on:tagwatch_remix"],
             "label": "Remix schreiben als",
             "options": [{"value": "round", "label": "Rund: (X Remix)"},
                         {"value": "square", "label": "Eckig: [X Remix]"},
                         {"value": "dash", "label": "Bindestrich: - X Remix"}]},
            {"key": "tagwatch_remix_words", "type": "list", "width": "half", "break": False,
             "box": "tagwatch_remix", "requires": ["on:tagwatch_remix"],
             "label": "Wörter, die eine Remix-Angabe kennzeichnen",
             "help": "Ein Zusatz in Klammern oder nach „ - “ gilt als Remix-Angabe, wenn er mit einem dieser Wörter endet, z. B. „(Club Remix)“, „(Radio Edit)“, „- Extended Mix“. „(Live)“ bleibt unberührt. Gesucht wird nur im Titel."},
            {"key": "tagwatch_case", "type": "bool", "width": "full", "break": True,
             "label": "Nur Groß- oder Kleinbuchstaben",
             "help": "Meldet Titel und Album, die komplett groß oder komplett klein geschrieben sind."},
            {"key": "tagwatch_case_style", "type": "select", "width": "half", "break": True,
             "box": "tagwatch_case", "requires": ["on:tagwatch_case"],
             "label": "Vorschlag in",
             "options": [{"value": "title", "label": "Jedes Wort groß"},
                         {"value": "sentence", "label": "Nur erstes Wort groß"},
                         {"value": "upper", "label": "GROSSBUCHSTABEN"},
                         {"value": "lower", "label": "kleinbuchstaben"}]},
            {"key": "tagwatch_quotes", "type": "bool", "width": "full", "break": True,
             "label": "Anführungszeichen und Apostrophe",
             "help": "Meldet Zeichen, die nicht zur gewählten Form passen."},
            {"key": "tagwatch_quotes_style", "type": "select", "width": "half", "break": True,
             "box": "tagwatch_quotes", "requires": ["on:tagwatch_quotes"],
             "label": "Anführungszeichen schreiben als",
             "options": [{"value": "straight", "label": "Gerade: don't, \"Titel\""},
                         {"value": "typographic", "label": "Typografisch: don’t, “Titel”"}]},
        ],
    },
    {
        "id": "analysis", "title": "Analyse",
        "note_help": True,
        "note": "Nach Änderungen hier muss neu gemessen werden (Scan erzwingen).",
        "fields": [
            {"key": "max_analysis_s", "type": "number", "label": "Analysierte Länge",
             "unit": "s", "min": 30, "max": 3600, "step": 10,
             "help": "Nur die ersten N Sekunden — kappt lange DJ-Sets."},
            {"key": "cliff_min_db", "type": "number", "label": "Mindesthöhe der Kante",
             "unit": "dB", "min": 5, "max": 40, "step": 0.5,
             "help": "Darunter gilt: kein Tiefpass vorhanden. Gemessen wurden "
                     "5 dB ohne und 55–65 dB mit Encoder-Tiefpass."},
            {"key": "steep_brickwall_db", "type": "number", "label": "Schwelle harte Kante",
             "unit": "dB", "min": 10, "max": 60, "step": 1,
             "help": "Ab hier gilt die Flanke als eindeutiger Encoder-Tiefpass."},
            {"key": "gate_rms_percentile", "type": "number", "label": "Lautheits-Gate",
             "unit": "%", "min": 0, "max": 95, "step": 5,
             "help": "Nur die lautesten Blöcke werden ausgewertet. Höher = strenger."},
        ],
    },
    {
        "id": "classes", "parent": "analysis", "title": "Klassifikation (MP3)",
        "note_help": True,
        "note": "Wirkt sofort — die Neubewertung braucht keine neue Messung.",
        "fields": [
            {"key": "class_320_khz", "type": "number", "label": "ab Klasse 320",
             "unit": "kHz", "min": 15, "max": 22.05, "step": 0.05},
            {"key": "class_256_khz", "type": "number", "label": "ab Klasse 256",
             "unit": "kHz", "min": 14, "max": 22.05, "step": 0.05},
            {"key": "class_192_khz", "type": "number", "label": "ab Klasse 192",
             "unit": "kHz", "min": 12, "max": 22.05, "step": 0.05},
            {"key": "class_128_khz", "type": "number", "label": "ab Klasse 128",
             "unit": "kHz", "min": 8, "max": 22.05, "step": 0.05},
            {"key": "verdict_suspect_steps", "type": "number", "label": "Stufen bis VERDÄCHTIG",
             "break": True, "min": 1, "max": 4, "step": 1},
            {"key": "verdict_fake_steps", "type": "number", "label": "Stufen bis FAKE",
             "min": 1, "max": 4, "step": 1},
        ],
    },
    {
        "id": "classes_aac", "parent": "analysis", "title": "Klassifikation (AAC)",
        "note_help": True,
        "note": "Wirkt sofort. Vorgabewerte an Apples Encoder (wie Music.app) "
                "gemessen — nachmessen mit ./run.command calibrate.",
        "fields": [
            {"key": "aac_class_256_khz", "type": "number", "label": "ab Klasse 256",
             "unit": "kHz", "min": 14, "max": 22.05, "step": 0.05},
            {"key": "aac_class_192_khz", "type": "number", "label": "ab Klasse 192",
             "unit": "kHz", "min": 12, "max": 22.05, "step": 0.05},
            {"key": "aac_class_128_khz", "type": "number", "label": "ab Klasse 128",
             "unit": "kHz", "min": 8, "max": 22.05, "step": 0.05},
        ],
    },
    {
        "id": "classes_lossless", "parent": "analysis", "title": "Klassifikation (verlustfrei)",
        "note_help": True,
        "note": "Gilt für ALAC/FLAC/WAV/AIFF. Ohne deklarierte Bitrate zählt "
                "hier nur, ob und wo eine harte Encoder-Kante liegt.",
        "fields": [
            {"key": "lossless_suspect_khz", "type": "number", "label": "Kante ab hier VERDÄCHTIG",
             "unit": "kHz", "min": 10, "max": 22.05, "step": 0.05},
            {"key": "lossless_fake_khz", "type": "number", "label": "Kante ab hier FAKE",
             "unit": "kHz", "min": 10, "max": 22.05, "step": 0.05},
            {"key": "lossless_min_steepness_db", "type": "number", "label": "Mindest-Flankenhöhe",
             "unit": "dB", "min": 3, "max": 40, "step": 0.5,
             "help": "Niedriger als bei MP3, weil 16-Bit-PCM nahezu stille "
                     "Höhen oberhalb des Cutoffs grob quantisiert und die "
                     "Flanke dadurch verflacht."},
        ],
    },
    {
        "id": "loudness", "title": "Lautheit",
        "note_help": True,
        "note": "Reiner Hinweis, kein Verdikt — Lautheit hängt von Genre und "
                "Erscheinungsjahr ab. Änderungen gelten sofort nach dem Speichern.",
        "fields": [
            {"key": "loudness_ref_low_lufs", "type": "number",
             "label": "Club-Referenz ab (leise)", "unit": "LUFS",
             "min": -30, "max": 0, "step": 0.5,
             "help": "Integrated Loudness darunter gilt als leiser als der "
                     "DJ/Club-Standard — kein Fehler, nur ein Hinweis fürs Gain-Staging."},
            {"key": "loudness_ref_high_lufs", "type": "number",
             "label": "Club-Referenz bis (laut)", "unit": "LUFS",
             "min": -30, "max": 0, "step": 0.5,
             "help": "Integrated Loudness darüber gilt als lauter als der DJ/Club-Standard."},
            {"key": "loudness_clip_dbtp", "type": "number",
             "label": "True-Peak-Warnung ab", "unit": "dBTP",
             "min": -9, "max": 0, "step": 0.5,
             "help": "Ab hier droht Intersample-Clipping — anders als die Referenzwerte "
                     "oben unabhängig von Genre oder Epoche immer ein technischer Fehler."},
        ],
    },
    {
        "id": "tools", "title": "Externe Programme",
        "fields": [
            {"key": "external_editor", "type": "app", "appList": "editors", "width": "half",
             "label": "Audio-Editor", "reload": True,
             "help": "Programm hinter dem Spektrum-Knopf, z. B. iZotope RX oder "
                     "Audacity (Übersicht in der Dokumentation). Ohne Auswahl "
                     "hier bleibt der Knopf komplett ausgeblendet, auch wenn "
                     "ein unterstütztes Programm installiert ist."},
            {"key": "external_mik", "type": "app", "appList": "miks", "label": "Mixed In Key", "width": "half",
             "reload": True,
             "help": "Programm hinter „In Mixed In Key öffnen“. Öffnet Tracks dort "
                     "zum Importieren — MIK analysiert (Key/BPM/Energy) und schreibt "
                     "die Tags danach selbst, im Hintergrund. Ohne Auswahl hier "
                     "bleiben die zugehörigen Knöpfe komplett ausgeblendet, auch "
                     "wenn Mixed In Key installiert ist."},
            {"key": "external_daw", "type": "app", "appList": "daws", "label": "DAW", "width": "half",
             "reload": True,
             "help": "Programm hinter „In DAW öffnen“ pro Zeile (z. B. Logic, "
                     "Ableton, Cubase). Anders als die anderen Programme hier "
                     "keine automatische Suche — ohne Auswahl bleibt der Knopf "
                     "komplett ausgeblendet statt nur ausgegraut."},
            {"key": "external_daw_template", "type": "text", "label": "Ableton-Vorlage",
             "width": "half", "placeholder": "Pfad zu einer .als-Datei",
             "pick": "/api/pick-daw-template",
             "show_if": {"key": "external_daw", "contains": "ableton"},
             "help": "Nur bei Ableton als DAW: Projekt mit der gewünschten "
                     "FX-Kette auf Spur 1, aber OHNE eigenen Clip im "
                     "Arrangement-Fenster dort. Ableton importiert eine per "
                     "„In DAW öffnen“ übergebene Datei sonst nicht in ein "
                     "offenes Set — mit Vorlage wird stattdessen bei jedem "
                     "Klick ein frisches Projekt mit dem Track auf Spur 1 "
                     "erzeugt. Leer = die mitgelieferte Standard-Vorlage "
                     "wird verwendet."},
        ],
    },
    {
        "id": "music", "title": "Music.app",
        "fields": [
            {"key": "external_music", "type": "app", "appList": "musics", "label": "Music App",
             "reload": True,
             "help": "Schaltet die Music.app-Integration frei: Playlisten-Baum, "
                     "„In Music öffnen“, Bibliothek-Import aus der Einzelprüfung, "
                     "„Mit Music.app abgleichen“ und Cover-Autofill. Anders als bei "
                     "Editor/Mixed In Key kein automatisches Suchen — Music.app "
                     "ist auf jedem Mac vorhanden, die Auswahl hier ist deshalb "
                     "ein bewusstes Ein-/Ausschalten. Leer = nichts davon wird "
                     "angezeigt oder ausgeführt."},
            {"key": "cover_auto_fill", "type": "bool", "width": "half",
             "label": "Cover aus Music.app übernehmen",
             "show_if": {"key": "external_music", "not_empty": True},
             "help": "Trägt beim Bibliothek-Scan automatisch das in Music.app "
                     "hinterlegte Cover nach, wenn eine neu gefundene Datei "
                     "noch keins hat — unabhängig vom Dateiformat, auch für "
                     "WAV/AIFF, wo Music.app das Cover nicht in der Datei "
                     "selbst speichert. Prüft bei jedem Scan außerdem, ob ein "
                     "so übernommenes Cover sich in Music.app inzwischen "
                     "geändert hat oder dort entfernt wurde. Löst NICHT beim "
                     "Import über die Einzelprüfung aus — der Knopf „Manuell "
                     "neu analysieren“ gleicht das Cover dagegen immer ab, "
                     "unabhängig von dieser Einstellung."},
        ],
    },
    {
        "id": "djview", "title": "DJ-Ansicht",
        "fields": [
            {"key": "dj_waveform_source", "type": "select", "width": "half",
             "label": "Waveform-Quelle",
             "options": [{"value": "fallback", "label": "Rekordbox, sonst TrackTab"},
                         {"value": "tracktab", "label": "Nur TrackTab"}],
             "help": "Woher die Waveform im DJ-Editor stammt. Das App-Symbol oben rechts "
                     "in der Waveform zeigt die tatsächliche Quelle."},
            {"key": "dj_waveform_style", "type": "select", "width": "half",
             "label": "Waveform-Farbe",
             "options": [{"value": "standard", "label": "Standard (grau)"},
                         {"value": "rgb", "label": "RGB"},
                         {"value": "3band", "label": "3-Band"}],
             "help": "Gilt nur für die DJ-Ansicht und für beide Quellen. Für "
                     "Bearbeiten und Player gibt es eine eigene Einstellung unter "
                     "Darstellung."},
            {"key": "dj_waveform_surface", "type": "select", "width": "half",
             "label": "Waveform-Fläche",
             "options": [{"value": "dark", "label": "Dunkel"},
                         {"value": "light", "label": "Hell"},
                         {"value": "ui", "label": "UI-Farbe (folgt dem Design)"}],
             "help": "Auf heller Fläche nimmt die Waveform eigene, dunklere Farben, "
                     "damit Weiß und helle Töne sichtbar bleiben."},
            {"key": "dj_metronome_sound", "type": "select", "width": "half",
             "label": "Metronom-Klang",
             "options": [{"value": "beep", "label": "Piep (Standard)"},
                         {"value": "click", "label": "Klick"},
                         {"value": "wood", "label": "Woodblock"},
                         {"value": "rim", "label": "Rimshot"},
                         {"value": "cowbell", "label": "Cowbell"},
                         {"value": "hihat", "label": "Hi-Hat"}],
             "help": "Klang des Metronoms im DJ-Editor, die 1 im Takt klingt höher. "
                     "Beim Umschalten ist der Klang kurz zu hören."},
            # Geltende Quelle (Rueckfall, wenn die gewaehlte nicht verfuegbar
            # ist) rechnen vocals.source() und djVocalsSource() (dj.js).
            {"key": "dj_vocals_source", "type": "select", "width": "half",
             "requires": "vocals",
             "label": "Vocals anzeigen",
             "options": [{"value": "rekordbox", "label": "Rekordbox (eigene Analyse hat Vorrang)",
                          "requires": "rekordbox"},
                         {"value": "tracktab", "label": "Nur TrackTab-Acapella-Analyse",
                          "requires": "stems"},
                         {"value": "off", "label": "Aus"}],
             "help": "Leiste über der Waveform, wo Gesang liegt. Rekordbox liefert sie "
                     "für dort analysierte Tracks, die Acapella-Analyse von TrackTab "
                     "braucht das Stem-Modell (rund 20 Sekunden je Track) und lässt "
                     "sich per „Rekordbox Update“ übertragen."},
        ],
    },
    {
        "id": "bpmkey_phrases", "parent": "djview", "title": "Beatgrid & Phrasen",
        "fields": [
            {"key": "phrase_grid_mode", "type": "select", "width": "half",
             "requires": "phrases",
             "label": "Beatgrid-Modus",
             "options": [{"value": "auto", "label": "Auto (Flex nur bei Tempowechsel)"},
                         {"value": "normal", "label": "Normal (ein festes Tempo)"},
                         {"value": "flex", "label": "Flex (folgt Tempowechseln, für DJ-Edits)"}],
             "help": "Gilt für neue Analysen, bereits gemessene Tracks bleiben, "
                     "bis sie neu analysiert werden."},
            {"key": "beatgrid_source", "type": "select", "width": "half",
             "label": "Beatgrid & Phrasen anzeigen aus",
             "options": [{"value": "fallback", "label": "Rekordbox, sonst TrackTab"},
                         {"value": "rekordbox", "label": "Nur Rekordbox"},
                         {"value": "tracktab", "label": "Nur TrackTab"}],
             "help": "„Rekordbox, sonst TrackTab“ greift auf die eigene Analyse "
                     "zurück, solange Rekordbox noch keine Daten hat, etwa bei "
                     "einem dort gerade hinzugefügten Track."},
        ],
    },
    {
        "id": "autocue", "title": "Auto Cue",
        "note": "Auto Cue setzt Cues aus dem Beatgrid und den Phrasen von TrackTab "
                "(fehlen sie, aus Rekordbox, sonst wird vorher gemessen). Die Cues "
                "ersetzen die bisherigen des Tracks; nach Rekordbox gehen sie erst "
                "mit „Rekordbox Update“.",
        "fields": [
            {"key": "autocue_use_phrases", "type": "bool", "requires": "autocue",
             "label": "Automatische Phrasen als Hinweis nutzen",
             "help": "Gemessene Phrasen fließen als Gewicht ein, nie als feste Position. "
                     "Von Hand bearbeitete Phrasen gelten immer: Die Cues rasten auf ihren "
                     "Grenzen ein."},
            {"key": "autocue_conf_drop2", "type": "select", "width": "half", "requires": "autocue",
             "label": "Sicherheit letzter Drop", "options": _CONF_LEVELS, "break": True,
             "help": "Lieber keine Cue als eine falsche. Sicher setzt eine Stelle nur, wenn Auto Cue "
                     "sich sehr sicher ist, riskant setzt öfter, auch auf Verdacht. Normal ist "
                     "an den Modellen abgestimmt."},
            {"key": "autocue_conf_drop1", "type": "select", "width": "half", "requires": "autocue",
             "label": "Sicherheit Drop 1", "options": _CONF_LEVELS},
            {"key": "autocue_conf_break1", "type": "select", "width": "half", "requires": "autocue",
             "label": "Sicherheit Break 1", "options": _CONF_LEVELS},
            {"key": "autocue_conf_break2", "type": "select", "width": "half", "requires": "autocue",
             "label": "Sicherheit Break 2", "options": _CONF_LEVELS},
            {"key": "autocue_conf_intro_1", "type": "select", "width": "half", "requires": "autocue",
             "label": "Sicherheit Intro", "options": _CONF_LEVELS},
            {"key": "autocue_conf_outro_start", "type": "select", "width": "half", "requires": "autocue",
             "label": "Sicherheit Outro", "options": _CONF_LEVELS},
            {"key": "autocue_conf_default", "type": "select", "width": "half", "requires": "autocue",
             "label": "Sicherheit Übrige Cues", "options": _CONF_LEVELS,
             "help": "Gilt für automatisch verteilte Memory Cues. Eine Regel mit festem Abstand (z. B. „32 Schläge vor dem letzten Drop“) richtet sich nach der Stufe ihrer Stelle."},
        ],
    },
    {
        "id": "rekordbox", "title": "Rekordbox",
        "fields": [
            {"key": "external_rekordbox", "type": "app", "appList": "rekordboxes",
             "label": "Rekordbox", "reload": True,
             "help": "Programm hinter dem Rekordbox-Symbol — die Auswahl zeigt nur "
                     "installierte Rekordbox-Versionen, keine anderen Programme. "
                     "Sind mehrere installiert (z.B. „rekordbox 6“ und "
                     "„rekordbox 7“), legt sie auch fest, welche Version für den "
                     "Bibliothekszugriff (Playlisten bearbeiten, Präsenz-Abgleich, "
                     "Cues) verwendet wird. Ohne Auswahl ist die Rekordbox-"
                     "Integration aus (Seitenbaum, Knöpfe, Abgleich) und die "
                     "Einstellungen darunter sind gesperrt."},
            {"key": "rekordbox_quality_check", "type": "bool", "width": "half",
             "requires": "rekordbox",
             "label": "Qualitätsprüfung beim Import",
             "help": "Prüft beim Hinzufügen zu einer Rekordbox-Playlist "
                     "(Knopf oder Drag & Drop) den "
                     "gemessenen Cutoff jedes Tracks gegen den Mindest-Cutoff darunter "
                     "— unabhängig von Verdikt oder manueller "
                     "Korrektur-Markierung. Liegt ein Track darunter (oder ist "
                     "der Cutoff nicht messbar), kommt vor dem Hinzufügen eine "
                     "Warnung mit der Wahl, trotzdem hinzuzufügen."},
            {"key": "rekordbox_min_cutoff_khz", "type": "number", "unit": "kHz",
             "requires": ["rekordbox", "on:rekordbox_quality_check"],
             "box": "rekordbox_quality_check",
             "min": 0, "max": 22, "step": 0.5, "label": "Mindest-Cutoff",
             "help": "Tracks mit gemessenem Cutoff darunter lösen die Warnung aus."},
            {"key": "rekordbox_mytags", "type": "bool", "break": True, "width": "half",
             "requires": "rekordbox",
             "label": "Tags als „My Tag“ übertragen",
             "help": "Setzt beim Hinzufügen zu einer Rekordbox-Playlist die "
                     "erkannten Stimmungen und eigenen Tags jedes Tracks als "
                     "Rekordbox-„My Tag“ — auch bei Tracks, die schon in der "
                     "Playlist stehen. Die Spalte darunter gehört dann TrackTab: "
                     "dort nicht mehr zutreffende Tags werden entfernt, die "
                     "übrigen My-Tag-Spalten bleiben unberührt."},
            {"key": "rekordbox_mytag_category", "type": "text", "width": "half",
             "requires": ["rekordbox", "on:rekordbox_mytags"], "box": "rekordbox_mytags",
             "label": "My-Tag-Spalte",
             "placeholder": "TrackTab",
             "help": "Name einer My-Tag-Spalte in Rekordbox. Rekordbox hat "
                     "vier feste Spalten, neue lassen sich nicht anlegen — "
                     "eine davon in Rekordbox umbenennen (Rechtsklick auf den "
                     "Spaltenkopf im My-Tag-Fenster), z. B. in „TrackTab“."},
            {"key": "stems_rekordbox", "type": "select", "width": "half",
             "break": True, "requires": ["rekordbox", "stems"],
             "label": "Stems in Rekordbox übernehmen",
             "options": [{"value": "cues", "label": "Ja, mit Cues"},
                         {"value": "no_cues", "label": "Ja, ohne Cues"},
                         {"value": "off", "label": "Nein"}],
             "help": "Für „Stems generieren“ → „Speichern“. Cues = Hot Cues, "
                     "Memory Cues und Loops des Haupttracks. Nur wenn der "
                     "Haupttrack in Rekordbox steht und Stem und Haupttrack "
                     "dasselbe Format haben. Das ist nur bei Ogg, Opus und WMA "
                     "nicht so: dort entsteht ein MP3-Stem, dessen Beatgrid "
                     "nicht passen würde. Beatgrid, BPM und Tonart kommen immer vom "
                     "Haupttrack."},
            {"key": "rekordbox_backup_folder", "type": "button", "danger": False,
             "icon": "folder", "label": "Rekordbox-Backup-Ordner öffnen",
             "help": "Bevor TrackTab die Rekordbox-Datenbank öffnet, legt es dort "
                     "eine Kopie der master.db ab. Es bleiben die letzten 3 und je "
                     "eine der letzten 3 Tage, wie bei der TrackTab-Datenbank. Bei "
                     "Problemen mit Rekordbox lässt sich daraus der vorige Stand "
                     "zurückholen."},
        ],
    },
    {
        # Ohne eigene Felder: Plaene, Backups und Knoepfe baut renderFullBackup() (backup.js),
        # gespeichert wird je Plan ueber save_backup_plan().
        "id": "fullbackup", "title": "Komplettes Backup",
        "fields": [],
    },
]

_FIELDS = {f["key"]: f for g in GROUPS for f in g["fields"]}


def _by_kbps(cfg: dict, ladder: str) -> dict[int, float]:
    return {int(c["kbps"]): float(c["min_khz"]) for c in cfg["cutoff_classes"][ladder]}


def current(cfg: dict | None = None) -> dict:
    """Aktuelle Werte aller bearbeitbaren Felder."""
    cfg = cfg or cfgmod.load()
    values: dict = {}
    by_kbps = {name: _by_kbps(cfg, name) for name in _LADDER_KEYS}
    for key, field in _FIELDS.items():
        for ladder, class_keys in _LADDER_KEYS.items():
            if key in class_keys:
                values[key] = by_kbps[ladder].get(class_keys[key], 0.0)
                break
        else:
            values[key] = cfg.get(key)
    return values


def describe() -> dict:
    from . import autocue, bpmkey, genremood, media, phrases, rekordbox, stems
    from .autocue import slots as autocue_slots
    migrate_column_view_default()
    migrate_drop_column_view()
    migrate_issues_column_view()
    migrate_standard_column_views()
    migrate_status_column()
    migrate_standard_rules()
    defaults = current(_defaults_cfg())
    detected = media.find_audio_editor()
    detected_mik = media.find_mixed_in_key()
    detected_rekordbox = media.find_rekordbox()
    from .report import library_roots
    return {"groups": GROUPS, "values": current(), "defaults": defaults,
            "library_roots": library_roots(cfgmod.load()),
            "extensions": cfgmod.allowed_extensions(cfgmod.load()),
            "local_file": str(cfgmod.local_config_path()),
            "detected_editor": detected or "",
            "detected_mik": detected_mik or "",
            "detected_rekordbox": detected_rekordbox or "",
            # libsonare vorhanden? Ohne blendet die Oberflaeche die BPM-/Tonart-
            # Analyse aus (siehe bpmkey.available()).
            "bpmkey_available": bpmkey.available() and bool(
                cfgmod.load().get("measure_bpm", True) or cfgmod.load().get("measure_key", True)),
            # onnxruntime + Modelle vorhanden? Sonst Genre-/Stimmungs-Analyse
            # ausblenden (siehe genremood.available()).
            "genremood_available": genremood.available() and bool(
                cfgmod.load().get("measure_genre", True) or cfgmod.load().get("measure_mood", True)),
            # onnxruntime + Demucs-Modell vorhanden? Sonst „Stems erzeugen“
            # ausblenden (siehe stems.available()).
            "stems_available": stems.available(),
            # Nur "installiert?" -- anders als *_available oben unabhaengig von
            # den Mess-Schaltern. Daran haengt das Sperren der Einstellungen
            # (Feld-Attribut "requires"); sonst sperrte "BPM und Tonart aus"
            # die eigenen Schalter und liesse sich nicht zuruecknehmen.
            "bpmkey_installed": bpmkey.available(),
            "genremood_installed": genremood.available(),
            # onnxruntime + Phrasenmodell vorhanden? Sonst Aktion ausblenden.
            "phrases_available": phrases.available(),
            # Eigenes Modell gewaehlt? Sonst Auto Cue sperren (Training geht trotzdem).
            "autocue_available": autocue.available(),
            # Modellbibliothek (autocue/library.py): eigene Modelle, je mit
            # Name, Datum und Ergebnis auf der Pruefliste; "active" = geltendes.
            "autocue_models": autocue_models_info(),
            # Training in der App moeglich (LightGBM importierbar)? Sonst Block aus.
            "autocue_train_available": autocue_train_available(),
            "autocue_slots": cfgmod.load().get("autocue_slots") or autocue_slots.defaults(),
            "autocue_slots_default": autocue_slots.defaults(),
            "autocue_choices": {"roles": list(autocue_slots.ROLES), "anchors": list(autocue_slots.ANCHORS),
                                "offsets": list(autocue_slots.OFFSETS),
                                "loops": list(autocue_slots.LOOP_BEATS)},
            "cue_palettes": rekordbox.cue_palettes(),
            # Kein UI-Feld (kein Setting zum Editieren, nur Anzeige im
            # Backup-Block) -- deshalb hier separat statt ueber _FIELDS/current().
            "backup_keep": int(cfgmod.load().get("backup_keep", 3)),
            "backup_keep_days": int(cfgmod.load().get("backup_keep_days", 3)),
            "browsers": media.browser_apps(),
            "rekordboxes": media.list_rekordbox_apps(),
            "miks": media.list_mixed_in_key_apps(),
            "daws": media.list_daw_apps(),
            "editors": media.list_audio_editor_apps(),
            "musics": media.list_music_apps(),
            "shops": cfgmod.load().get("shops", []),
            "column_order": cfgmod.load().get("column_order", {"edit": [], "player": []}),
            "hidden_columns": cfgmod.load().get("hidden_columns", {"edit": [], "player": []}),
            "column_widths": cfgmod.load().get("column_widths", {"edit": {}, "player": {}}),
            "column_views": cfgmod.load().get("column_views", []),
            "generator_curves": cfgmod.load().get("generator_curves", []),
            "replace_rules": cfgmod.load().get("replace_rules", []),
            "standard_rules": cfgmod.standard_replace_rules(),
            "column_view_assign": cfgmod.load().get("column_view_assign", {}),
            "column_view_default": cfgmod.load().get("column_view_default", ""),
            "column_view_music_default": cfgmod.load().get("column_view_music_default", ""),
            "column_view_drop": cfgmod.load().get("column_view_drop", ""),
            "column_view_edit": cfgmod.load().get("column_view_edit", ""),
            "column_view_player": cfgmod.load().get("column_view_player", ""),
            "drop_column_order": cfgmod.load().get("drop_column_order", []),
            "drop_hidden_columns": cfgmod.load().get("drop_hidden_columns", []),
            "drop_column_widths": cfgmod.load().get("drop_column_widths", {})}


def _defaults_cfg() -> dict:
    """Nur Code-Defaults plus config.yaml — ohne die lokale Ebene."""
    cfg = cfgmod.defaults()
    # Ueber _read_yaml() wie config.load(): eine kaputte config.yaml zaehlt als
    # leer, statt den Einstellungs-Dialog mit einer Ausnahme zu sperren.
    cfg.update({k: v for k, v in cfgmod._read_yaml(cfgmod.config_path()).items()
                if v is not None})
    cfgmod.split_auto_drops(cfg)
    cfgmod._normalize_cutoff_classes(cfg)
    return cfg


def _clean_number(field: dict, raw):
    value = float(raw)
    lo, hi = field.get("min"), field.get("max")
    if lo is not None and value < float(lo):
        raise ValueError(f"{field['label']}: kleiner als {lo}")
    if hi is not None and value > float(hi):
        raise ValueError(f"{field['label']}: größer als {hi}")
    if float(field.get("step", 1)) >= 1 and field.get("unit") != "kHz":
        return int(round(value))
    return round(value, 3)


def _clean_list(raw, newline_only: bool = False) -> list[str]:
    # Ordnernamen duerfen Kommas enthalten ("Chromeo, Chris Lorenzo"):
    # fuer Ordnerlisten deshalb nur an Zeilenumbruechen trennen.
    if isinstance(raw, str):
        raw = raw.split("\n") if newline_only else raw.replace("\n", ",").split(",")
    return [str(x).strip() for x in raw if str(x).strip()]


# Der Scan liefe durch das ganze System, und jede Audiodatei dort waere freigegeben.
_NO_LIBRARY = ("/", "/System", "/Library", "/Users", "/Volumes", "/private")


def validate(incoming: dict) -> dict:
    """Prueft die Eingaben und liefert die zu speichernden Werte."""
    clean: dict = {}
    for key, raw in incoming.items():
        field = _FIELDS.get(key)
        if field is None:
            continue                       # unbekannte Schluessel still verwerfen
        if field["type"] == "number":
            clean[key] = _clean_number(field, raw)
        elif field["type"] == "bool":
            # Der Browser schickt echtes true/false (checkbox.checked); die
            # Strings decken einen Aufruf per curl o.ae. ab.
            clean[key] = raw if isinstance(raw, bool) else \
                str(raw).strip().lower() in ("1", "true", "on", "yes", "ja")
        elif field["type"] == "app":
            clean[key] = _clean_app_path(field, raw)
        elif field["type"] == "text":
            clean[key] = str(raw).strip()
        elif field["type"] in ("select", "color"):
            val = str(raw).strip()
            options = {opt["value"] for opt in field.get("options", [])}
            if options and val not in options:
                raise ValueError(f"{field['label']}: ungültiger Wert")
            clean[key] = val
        elif field["type"] in ("list", "paths", "folderlist"):
            items = _clean_list(raw, newline_only=field["type"] == "folderlist")
            if not items and not field.get("allow_empty"):
                raise ValueError(f"{field['label']}: darf nicht leer sein")
            if field["type"] == "list" and key == "extensions":
                items = [i if i.startswith(".") else "." + i for i in items]
                unknown = [i for i in items
                           if i.lower() not in cfgmod.AUDIO_EXTENSIONS]
                if unknown:
                    raise ValueError(
                        "Keine bekannte Audio-Endung: " + ", ".join(unknown))
            clean[key] = items
        else:
            clean[key] = raw

    # Klassengrenzen muessen absteigend bleiben, sonst wird die Zuordnung wirr
    _check_descending(clean, ("class_320_khz", "class_256_khz",
                               "class_192_khz", "class_128_khz"))
    _check_descending(clean, ("aac_class_256_khz", "aac_class_192_khz",
                               "aac_class_128_khz"))

    targets = [k for k in _FIELDS if k.startswith("convert_")]
    if any(k in clean for k in targets):
        cfg = cfgmod.load()
        if not any(clean.get(k, cfg.get(k)) for k in targets):
            raise ValueError("Format konvertieren: mindestens ein Zielformat auswählen")

    if "rename_pattern" in clean:
        clean["rename_pattern"] = rename_mod.validate_pattern(clean["rename_pattern"])
    if "comment_pattern" in clean:
        clean["comment_pattern"] = commentfield_mod.validate_pattern(clean["comment_pattern"])

    bad = [p for p in clean.get("library_paths") or []
           if not p.startswith(("/", "~")) or os.path.normpath(p) in _NO_LIBRARY]
    if bad:
        raise ValueError(f"Musikordner: „{bad[0]}“ geht nicht. Bitte den Ordner mit der Musik selbst auswählen.")

    if clean.get("external_daw_template"):
        template = Path(clean["external_daw_template"]).expanduser()
        if template.suffix.lower() != ".als" or not template.is_file():
            raise ValueError(
                "Ableton-Vorlage: keine vorhandene .als-Datei.")
        try:
            ableton_mod.validate_template(str(template))
        except ableton_mod.AbletonTemplateError as exc:
            raise ValueError(str(exc)) from exc
        clean["external_daw_template"] = str(template)

    if "loudness_ref_low_lufs" in clean and "loudness_ref_high_lufs" in clean:
        if clean["loudness_ref_low_lufs"] >= clean["loudness_ref_high_lufs"]:
            raise ValueError(
                "Die Club-Referenz „ab (leise)“ muss kleiner sein als „bis (laut)“.")
    return clean


def _clean_app_path(field: dict, raw) -> str:
    """
    Programmpfad aus den Einstellungen pruefen.

    Der Wert landet in `open -a <pfad> <datei>` (media.open_in_app()) und
    startet damit ein Programm mit einer Datei aus der Bibliothek. Ein freier
    Pfad waere ein Weg, aus der Oberflaeche heraus beliebige Programme zu
    starten -- deshalb nur echte, vorhandene Programmbuendel. Leer heisst
    weiterhin "keine Angabe" (dann sucht media.py selbst bzw. der Knopf
    bleibt aus).

    Die Programmauswahl im Dialog kommt aus media.list_apps() und liefert
    ohnehin genau solche Pfade.
    """
    value = str(raw).strip()
    if not value:
        return ""
    expanded = Path(value).expanduser()
    if expanded.suffix.lower() != ".app" or not expanded.is_dir():
        raise ValueError(f"{field['label']}: bitte ein Programm (.app) auswählen.")
    return str(expanded)


def _check_descending(clean: dict, keys: tuple[str, ...]) -> None:
    present = [k for k in keys if k in clean]
    values = [clean[k] for k in present]
    if values != sorted(values, reverse=True):
        raise ValueError(
            f"Die Klassengrenzen müssen von {keys[0]} nach {keys[-1]} abnehmen."
        )


# Um jede Lese-Aendere-Schreibe-Folge auf config.local.yaml. Der Server nimmt
# fuer die Spalten-Endpunkte zwar seinen eigenen Lock, /api/settings und
# /api/settings/reset aber nicht -- ohne diesen hier konnten sich zwei
# gleichzeitige Speichervorgaenge ueberholen. Reentrant, weil save_*-Funktionen
# selbst wieder _write_local() rufen.
_LOCAL_LOCK = threading.RLock()


def _locked(fn):
    """Fuehrt fn unter _LOCAL_LOCK aus."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        with _LOCAL_LOCK:
            return fn(*args, **kwargs)
    return wrapper


@_locked
def save(incoming: dict) -> dict:
    """Schreibt die Aenderungen nach config.local.yaml und laedt neu."""
    clean = validate(incoming)

    stored = _read_local()
    cfgmod.split_auto_drops(stored)

    all_class_keys = {k for keys in _LADDER_KEYS.values() for k in keys}
    classes = {k: v for k, v in clean.items() if k in all_class_keys}
    plain = {k: v for k, v in clean.items() if k not in all_class_keys}
    stored.update(plain)
    # Alte Schluessel aus der Zeit vor der gemeinsamen Analyse-Gruppe: das
    # Laengenlimit gilt jetzt fuer beide Analysen (bpmkey_max_minutes).
    stored.pop("genremood_max_minutes", None)
    # Alte Kommentar-Auswahl: mit dem ersten Speichern der neuen Felder abgeloest. Was
    # dabei nicht mitkam, wird aus dem geltenden (uebersetzten) Stand uebernommen.
    if clean.keys() & {"comment_pattern", "comment_mode"}:
        live = cfgmod.load()
        for key in ("comment_pattern", "comment_mode"):
            stored.setdefault(key, live[key])
        for key in cfgmod.OLD_COMMENT_KEYS:
            stored.pop(key, None)
    if "waveform_style" in clean:
        stored.pop("rekordbox_waveform_style", None)

    if classes:
        live = cfgmod.load()["cutoff_classes"]
        existing = stored.get("cutoff_classes")
        if isinstance(existing, list):
            existing = {"mp3": existing}       # alte flache Form vor diesem Feature
        stored_ladders = dict(existing or {})
        for ladder, class_keys in _LADDER_KEYS.items():
            touched = {k: v for k, v in classes.items() if k in class_keys}
            if not touched:
                continue
            base = {int(c["kbps"]): float(c["min_khz"]) for c in live[ladder]}
            for key, kbps in class_keys.items():
                if key in touched:
                    base[kbps] = float(touched[key])
            stored_ladders[ladder] = [
                {"min_khz": round(khz, 3), "kbps": kbps}
                for kbps, khz in sorted(base.items(), key=lambda kv: kv[1], reverse=True)
            ]
        stored["cutoff_classes"] = stored_ladders

    _dump_local(stored)
    return cfgmod.reload()


def _slugify(name: str, taken: set[str]) -> str:
    base = "".join(c if c.isalnum() else "-" for c in name.lower()).strip("-") or "shop"
    slug = base
    n = 2
    while slug in taken:
        slug = f"{base}-{n}"
        n += 1
    return slug


def validate_shops(items: list) -> list[dict]:
    """Prueft die Shop-Liste aus dem Einstellungs-Dialog."""
    clean: list[dict] = []
    used: set[str] = set()
    for raw in items:
        name = str(raw.get("name", "")).strip()
        url = str(raw.get("url", "")).strip()
        if not name and not url:
            continue                       # leere Zeile (z.B. gerade erst angelegt) still uebergehen
        if not name:
            raise ValueError("Ein Shop braucht einen Namen.")
        if urlsplit(url).scheme not in ("http", "https"):
            # Ohne diese Pruefung waere z.B. "javascript:..." moeglich -- der
            # Client baut daraus einen Link, ein Klick fuehrte den Code im
            # Origin der Oberflaeche aus (siehe shopLinks() in app.js).
            raise ValueError(f"{name}: die URL muss mit http:// oder https:// beginnen.")
        if "{q}" not in url:
            raise ValueError(f"{name}: die URL muss {{q}} als Platzhalter enthalten.")
        slug = str(raw.get("id") or "").strip() or _slugify(name, used)
        used.add(slug)
        clean.append({
            "id": slug, "name": name, "url": url,
            "color": str(raw.get("color") or "#888888").strip(),
            "enabled": bool(raw.get("enabled", True)),
        })
    return clean


def _as_layout_map(value) -> dict:
    """Wandelt einen evtl. noch alten, flachen column_order/hidden_columns-
    Wert (vor dem Layout-Umschalter) in die neue, nach Ansicht getrennte Form
    um -- gleiches Prinzip wie config.py::_normalize_columns()."""
    if isinstance(value, list):
        return {"edit": list(value), "player": []}
    if isinstance(value, dict):
        return {"edit": list(value.get("edit") or []),
                "player": list(value.get("player") or [])}
    return {"edit": [], "player": []}


_LOCAL_HEADER = ("# Vom Einstellungs-Dialog geschrieben.\n"
                 "# Überschreibt config.yaml. Datei löschen = zurück auf Vorgabe.\n")


def _read_local() -> dict:
    """config.local.yaml als Dictionary, zum Aendern und Zurueckschreiben.

    Fehlt die Datei, ist das Ergebnis leer. Ist sie da, aber nicht lesbar
    oder kein gueltiges YAML, wird sie NICHT als leer behandelt: der naechste
    Schreibvorgang wuerde sonst alles ueberschreiben, was noch darin steht
    (Spaltenansichten, Merklisten, Shops, saemtliche Einstellungen). Eine
    kaputte Datei wird stattdessen beiseitegelegt (config.local.yaml.defekt-
    <zeit>), damit sie sich von Hand retten laesst; eine nur gerade nicht
    lesbare bricht den Schreibvorgang mit einer Meldung ab.
    """
    path = cfgmod.local_config_path()
    if not path.exists():
        return {}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = cfgmod.yaml_load(fh)
    except OSError as exc:
        raise ValueError(f"Einstellungsdatei nicht lesbar: {exc.strerror or exc}") from exc
    except yaml.YAMLError:
        data = None
        broken = True
    else:
        broken = data is not None and not isinstance(data, dict)
    if broken:
        aside = path.with_name(path.name + time.strftime(".defekt-%Y%m%d-%H%M%S"))
        try:
            os.replace(path, aside)
        except OSError as exc:
            raise ValueError(f"Einstellungsdatei ist beschädigt und ließ sich "
                             f"nicht sichern: {exc.strerror or exc}") from exc
        return {}
    return data or {}


def _dump_local(stored: dict) -> None:
    """Schreibt config.local.yaml als Ganzes -- atomar, siehe
    config.atomic_write_text(). Einzige Stelle, die diese Datei schreibt."""
    text = _LOCAL_HEADER + yaml.safe_dump(stored, allow_unicode=True, sort_keys=True,
                                          default_flow_style=False)
    cfgmod.atomic_write_text(cfgmod.local_config_path(), text)


def _write_local(values: dict) -> None:
    """Schreibt die uebergebenen Schluessel nach config.local.yaml (der Rest
    der Datei bleibt stehen) und verwirft den Konfigurations-Cache. Einziger
    Schreibweg fuer die Einstellungen, die nicht ueber GROUPS laufen (Shops,
    Merklisten, Spalten) -- vorher stand dieselbe Lese-Aendere-Schreibe-Folge
    in jeder dieser Funktionen einzeln."""
    with _LOCAL_LOCK:
        stored = _read_local()
        stored.update(values)
        _dump_local(stored)
    cfgmod.reload()


def validate_backup_plan(item: dict) -> dict:
    """Ein Backup-Plan aus dem Dialog, ohne id und folder (die setzt der Server)."""
    name = " ".join(str(item.get("name") or "").split())
    if not name or len(name) > 60:
        raise ValueError("Der Plan braucht einen Namen mit höchstens 60 Zeichen.")
    interval = str(item.get("interval") or "")
    if interval not in ("off", *fullbackup.INTERVALS):
        raise ValueError("Unbekannter Rhythmus.")
    # Nur, was zum Rhythmus passt: ein Wochentag aus einer frueheren Wahl wirkt sonst still weiter.
    try:
        weekday = int(item.get("weekday", -1)) if interval in ("weekly", "biweekly") else -1
    except (TypeError, ValueError):
        weekday = -2
    if not -1 <= weekday <= 6:
        raise ValueError("Unbekannter Wochentag.")
    at = str(item.get("time") or "") if interval != "off" else ""
    if at and not fullbackup._TIME.fullmatch(at):
        raise ValueError("Die Uhrzeit braucht die Form 20:00.")
    try:
        keep = int(item.get("keep"))
    except (TypeError, ValueError):
        keep = 0
    if not 1 <= keep <= 50:
        raise ValueError("Aufbewahren: 1 bis 50 Stände.")
    return {"name": name, "interval": interval, "weekday": weekday, "time": at, "keep": keep,
            **{k: bool(item.get(k)) for k in ("rekordbox", "music", "training")}}


def _write_backup_plans(plans: list[dict]) -> None:
    with _LOCAL_LOCK:
        stored = {k: v for k, v in _read_local().items() if k not in cfgmod.LEGACY_BACKUP_KEYS}
        _dump_local({**stored, "fullbackup_plans": plans})
    cfgmod.reload()


def save_backup_plan(plan: dict) -> None:
    """Einen Plan anlegen oder ersetzen (nach id). Immer nur dieser eine: ein zweites
    Fenster mit altem Stand ueberschreibt so keinen anderen."""
    with _LOCAL_LOCK:
        plans = list(cfgmod.load().get("fullbackup_plans") or [])
        if any(str(p.get("name")).casefold() == plan["name"].casefold() and p.get("id") != plan["id"] for p in plans):
            raise ValueError(f"Einen Plan namens „{plan['name']}“ gibt es schon.")
        at = next((n for n, p in enumerate(plans) if p.get("id") == plan["id"]), None)
        if at is None:
            plans.append(plan)
        else:
            plans[at] = plan
        _write_backup_plans(plans)


def delete_backup_plan(plan_id: str) -> None:
    with _LOCAL_LOCK:
        _write_backup_plans([p for p in cfgmod.load().get("fullbackup_plans") or []
                             if p.get("id") != plan_id])


# Gehoeren zu diesem Mac und wandern beim Einlesen eines Backups nicht mit.
MACHINE_KEYS = ("db_path", "report_path", "csv_path", "m3u_path", "stats_path", "logs_path",
                "backup_path", "fullbackup_plans", *cfgmod.LEGACY_BACKUP_KEYS)


# Hier liegen installierte Programme, /System/Applications gehoert macOS.
_APP_ROOTS = ("/Applications", "/System/Applications", "~/Applications")


def _is_installed(app: str) -> bool:
    path = os.path.normpath(app)
    return any(path.startswith(os.path.expanduser(root) + os.sep) for root in _APP_ROOTS)


def _flag(raw) -> bool:
    if not isinstance(raw, bool):
        raise ValueError("kein Schalter")
    return raw


def _like(default, raw):
    """Messparameter ohne Feld im Dialog: dieselbe Art und Groessenordnung wie die Vorgabe.
    Ein Abstand von 0 oder eine Blockgroesse von Milliarden legte jede Analyse lahm."""
    if isinstance(default, list):
        if not isinstance(raw, list) or len(raw) != len(default):
            raise ValueError("andere Liste")
        return [_like(d, r) for d, r in zip(default, raw)]
    if isinstance(raw, bool) or not isinstance(raw, (int, float)) or not math.isfinite(raw):
        raise ValueError("keine Zahl")
    if default and not 0.1 <= raw / default <= 10:
        raise ValueError("ausserhalb des Bereichs")
    return int(raw) if isinstance(default, int) else float(raw)


def _clean_ladders(raw) -> dict:
    """cutoff_classes, auch in der alten flachen Form."""
    out = {}
    for name, ladder in ({"mp3": raw} if isinstance(raw, list) else dict(raw)).items():
        steps = [{"min_khz": float(c["min_khz"]), "kbps": int(c["kbps"])} for c in ladder]
        if name not in _LADDER_KEYS or not 0 < len(steps) <= 20 \
                or not all(0 <= c["min_khz"] <= 200 and 0 < c["kbps"] <= 10_000 for c in steps):
            raise ValueError("Klassengrenzen")
        out[name] = steps
    return out


def _short_text(raw, limit: int = 60) -> str:
    if not isinstance(raw, str) or len(raw) > limit or not raw.isprintable():
        raise ValueError("Text")
    return raw


def _within(lo: int, hi: int):
    def check(raw) -> int:
        if isinstance(raw, bool) or not lo <= int(raw) <= hi:
            raise ValueError("ausserhalb des Bereichs")
        return int(raw)
    return check


def _layouts(raw) -> dict:
    return {k: _clean_keys(v) for k, v in _as_layout_map(raw).items()}


def _clean_autocue_model(raw) -> str:
    from .autocue import library
    if raw and not library.valid_id(raw):
        raise ValueError("Modell")
    return str(raw or "")


# Schluessel ohne Feld im Dialog: wer sie im Programm schreibt, prueft sie hiermit auch.
_IMPORT_CHECKS = {
    "cutoff_classes": _clean_ladders,
    "backup_keep": _within(1, 100), "backup_keep_days": _within(0, 365),
    "column_order": _layouts, "hidden_columns": _layouts,
    "column_widths": lambda raw: {k: _clean_widths(v) for k, v in _as_width_map(raw).items()},
    "column_views": lambda raw: validate_column_views(raw),
    "column_view_assign": lambda raw: _as_assign_map(raw),
    "column_view_default": _short_text, "column_view_music_default": _short_text,
    "column_view_drop": _short_text, "column_view_edit": _short_text, "column_view_player": _short_text,
    "drop_column_order": lambda raw: _clean_keys(raw), "drop_hidden_columns": lambda raw: _clean_keys(raw),
    "drop_column_widths": lambda raw: _clean_widths(raw),
    "generator_curves": lambda raw: validate_generator_curves(raw),
    "replace_rules": lambda raw: validate_replace_rules(raw),
    "replace_rules_std": _within(0, 1), "status_column_movable": _flag,
    "autocue_slots": lambda raw: validate_autocue_slots(raw), "autocue_model": _clean_autocue_model,
    "update_ignore_version": _short_text,
    # Namen frueherer Fassungen, config.load() uebersetzt sie.
    **{k: _short_text for k in cfgmod.OLD_COMMENT_KEYS},
    **{k: _flag for k in cfgmod._OLD_AUTO_DROPS},
    "rekordbox_waveform_style": lambda raw: validate({"waveform_style": raw})["waveform_style"],
}
_OLD_VALUES = {("genremood_write_mood", "tag"), ("dj_waveform_source", "rekordbox")}


def _clean_one(key: str, raw):
    """Ein Wert aus einem Backup, geprueft. Wirft, wenn er nicht gelten darf."""
    field = _FIELDS.get(key)
    if key in _IMPORT_CHECKS:
        return _IMPORT_CHECKS[key](raw)
    if field is None:
        default = cfgmod.defaults().get(key)
        if isinstance(default, bool) or not isinstance(default, (int, float, list)):
            raise ValueError("unbekannte Einstellung")
        return _like(default, raw)
    if field["type"] == "bool":
        return _flag(raw)
    if (key, raw if isinstance(raw, str) else None) in _OLD_VALUES:
        return raw
    if key.startswith("autocue_conf_") and not isinstance(raw, str):
        return round(_like(1.0, raw or 0.1), 4)       # frueher eine Zahl je Rolle
    if field["type"] == "button":
        raise ValueError("keine Einstellung")
    if field["type"] == "model":
        return _short_text(raw)
    if field["type"] == "text" and not isinstance(raw, str):
        raise ValueError("Text")
    value = validate({key: raw})[key]
    # Ein Programm auf der Backup-Platte selbst ist nie gemeint.
    if field["type"] == "app" and value and not _is_installed(value):
        raise ValueError(key)
    for text in value if isinstance(value, list) else [value]:
        if isinstance(text, str) and (len(text) > 2000 or "\0" in text):
            raise ValueError("zu lang")
    return value


def clean_imported(values: dict) -> tuple[dict, list[str]]:
    """Einstellungen aus einem Backup, bevor sie gelten: dieselben Pruefungen wie im Dialog.
    Ein Backup kann von einer fremden Platte kommen, deshalb gilt nur, was hier bekannt ist
    und besteht: eine unpassende Art (Text statt Zahl) laesst TrackTab sonst nicht mehr
    starten. Liefert (Werte, [entfallene Angaben]); was durchfaellt, steht danach auf der Vorgabe."""
    clean, dropped = {}, []
    for key, raw in values.items():
        if raw is None or key == "version" or key in cfgmod.LEGACY_BACKUP_KEYS:
            continue
        if key == "library_paths":                      # hat new_settings() zugeordnet
            clean[key] = _clean_list(raw, newline_only=True)
        elif key == "extensions":
            wanted = raw if isinstance(raw, list) else [raw]
            dropped += [str(e) for e in wanted if not cfgmod.allowed_extensions({key: [e]})]
            good = cfgmod.allowed_extensions({key: wanted})
            if good:
                clean[key] = good
        elif key == "shops":
            kept: list[dict] = []
            for shop in raw if isinstance(raw, list) else []:
                try:
                    kept = validate_shops([*kept, shop])
                except (ValueError, AttributeError):
                    dropped.append(str(shop.get("name") or shop.get("url")) if isinstance(shop, dict)
                                   else str(shop))
            if kept or raw == []:       # leere Liste = alle Shops bewusst geloescht
                clean[key] = kept
        else:
            try:
                clean[key] = _clean_one(str(key), raw)
            except (ValueError, TypeError, KeyError, AttributeError, OverflowError, IndexError):
                if key not in _FIELDS and key not in _IMPORT_CHECKS and key not in cfgmod.defaults():
                    continue                            # Rest einer frueheren Fassung, wirkte schon dort nicht mehr
                shown = isinstance(raw, str) and (_FIELDS.get(key) or {}).get("type") in ("app", "text")
                dropped.append((raw if shown else f"{key}: {raw}")[:200])
    return clean, dropped


@_locked
def import_local(values: dict, merge: bool = False) -> None:
    """Einstellungen aus einem Backup uebernehmen (migrate.new_settings()): ersetzt
    config.local.yaml bis auf MACHINE_KEYS, der bisherige Stand bleibt als
    config.local.yaml.vor-umzug-<zeit> liegen. merge=True aendert nur 'values'."""
    path = cfgmod.local_config_path()
    stored = _read_local()
    if path.exists() and not merge:
        cfgmod.atomic_write_text(
            path.with_name(f"{path.name}.vor-umzug-{time.strftime('%Y%m%d-%H%M%S')}"),
            path.read_text("utf-8"))
    keep = stored if merge else {k: v for k, v in stored.items() if k in MACHINE_KEYS}
    before = path.read_bytes() if path.exists() else None
    try:
        _dump_local({**values, **keep} if not merge else {**keep, **values})
        cfgmod.reload()
    except Exception:
        # Mit einer nicht lesbaren Konfiguration startete TrackTab nicht mehr.
        if before is None:
            path.unlink(missing_ok=True)
        else:
            cfgmod.atomic_write_text(path, before.decode("utf-8", "replace"))
        cfgmod.reload()
        raise


def _clean_keys(values) -> list[str]:
    """Spalten-Keys entdoppeln und leere verwerfen. Unbekannte Keys werden
    hier NICHT geprueft, das macht app.js beim Laden gegen OPTIONAL_COLUMNS --
    so faellt eine spaeter umbenannte Spalte dort auf und nicht hier."""
    clean: list[str] = []
    seen: set[str] = set()
    for raw in values if isinstance(values, list) else []:
        key = str(raw).strip()
        if key and key not in seen:
            clean.append(key)
            seen.add(key)
    return clean


def _clean_widths(values) -> dict:
    """Spaltenbreiten in Pixeln. Unter 40 laesst sich eine Spalte nicht mehr
    greifen (gleicher Wert wie der Ziehgriff in app.js), nach oben genuegt ein
    grober Deckel gegen unsinnige Werte."""
    clean: dict = {}
    if not isinstance(values, dict):
        return clean
    for key, raw in values.items():
        name = str(key).strip()
        if not name:
            continue
        try:
            width = int(round(float(raw)))
        except (TypeError, ValueError):
            continue
        clean[name] = max(40, min(2000, width))
    return clean


def _as_width_map(value) -> dict:
    """Wie _as_layout_map(), nur fuer die Breiten-Dictionaries je Ansicht."""
    if not isinstance(value, dict):
        return {"edit": {}, "player": {}}
    return {"edit": dict(value.get("edit") or {}),
            "player": dict(value.get("player") or {})}


def _as_assign_map(value) -> dict:
    """{view_id: column_view_id} aus config.local.yaml, unbrauchbare Eintraege
    fallen weg."""
    if not isinstance(value, dict):
        return {}
    return {str(k): str(v) for k, v in value.items() if k and v}


def save_columns(layout: str, order: list, hidden: list,
                 widths: dict | None = None) -> dict:
    """Schreibt Reihenfolge, ausgeblendete Spalten und Breiten der
    STANDARD-Spalten einer Ansicht (Bearbeiten/Player, siehe Layout-Umschalter)
    nach config.local.yaml -- server-seitig statt localStorage, damit alles
    auch einen Server-Neustart uebersteht. Die Standard-Spalten gelten fuer
    jede Liste ohne eigene Zuordnung (siehe save_column_assign())."""
    if layout not in ("edit", "player"):
        raise ValueError(f"Unbekannte Ansicht: {layout}")

    clean_order = _clean_keys(order)
    clean_hidden = _clean_keys(hidden)
    clean_widths = _clean_widths(widths)

    stored = _read_local()
    column_order = _as_layout_map(stored.get("column_order"))
    hidden_columns = _as_layout_map(stored.get("hidden_columns"))
    column_widths = _as_width_map(stored.get("column_widths"))
    column_order[layout] = clean_order
    hidden_columns[layout] = clean_hidden
    column_widths[layout] = clean_widths
    _write_local({"column_order": column_order, "hidden_columns": hidden_columns,
                  "column_widths": column_widths})
    return {"order": clean_order, "hidden": clean_hidden, "widths": clean_widths}


def save_drop_columns(order: list, hidden: list, widths: dict | None = None) -> dict:
    """Schreibt Reihenfolge, ausgeblendete Spalten und Breiten der
    Einzelpruefungen-Tabelle -- flach, kein Bearbeiten/Player-Split wie bei
    save_columns(), die Einzelpruefungen sind layoutunabhaengig und haben
    keine eigene Liste, der sich eine Spaltenansicht zuweisen liesse."""
    clean_order = _clean_keys(order)
    clean_hidden = _clean_keys(hidden)
    clean_widths = _clean_widths(widths)
    _write_local({"drop_column_order": clean_order, "drop_hidden_columns": clean_hidden,
                  "drop_column_widths": clean_widths})
    return {"order": clean_order, "hidden": clean_hidden, "widths": clean_widths}


# Mehr braucht niemand von Hand auseinanderzuhalten -- der Deckel steht hier
# nur, damit ein fehlerhafter Client die Datei nicht unbegrenzt aufblaeht.
_MAX_COLUMN_VIEWS = 20


MAX_GENERATOR_CURVES = 50


def validate_generator_curves(items: list) -> list[dict]:
    """Eigene Energiekurven des Generators pruefen: Name (eindeutig, ohne
    Gross/Klein), 2..200 Punkte, Energie 1..10 in halben Schritten -- wie
    genClampE() in generator.js. Leere Namen fallen still heraus."""
    if not isinstance(items, list):
        raise ValueError("Kurven müssen eine Liste sein.")
    clean: list[dict] = []
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()[:60]
        if not name or name.lower() in seen:
            continue
        points = item.get("points")
        if not isinstance(points, list) or not 2 <= len(points) <= 200:
            raise ValueError(f"Kurve „{name}“ braucht 2 bis 200 Punkte.")
        try:
            pts = [min(10.0, max(1.0, round(float(p) * 2) / 2)) for p in points]
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Kurve „{name}“ hat ungültige Punkte.") from exc
        cid = str(item.get("id") or "").strip()[:40] or f"c{len(clean) + 1}"
        seen.add(name.lower())
        clean.append({"id": cid, "name": name, "points": pts})
        if len(clean) > MAX_GENERATOR_CURVES:
            raise ValueError(f"Höchstens {MAX_GENERATOR_CURVES} eigene Kurven.")
    return clean


def save_generator_curves(items: list) -> list[dict]:
    """Die Liste eigener Kurven am Stueck ersetzen (wie save_column_views)."""
    clean = validate_generator_curves(items)
    _write_local({"generator_curves": clean})
    return clean


MAX_REPLACE_RULES = 250
# Felder, in denen eine Regel suchen darf (Textfelder des Tags-Dialogs). Eine Regel
# haelt eine Liste davon ('fields'); alte Regeln mit einem einzelnen 'field'
# ("all" = alle) werden beim Pruefen umgewandelt.
REPLACE_TEXT_FIELDS = ("title", "artist", "album", "album_artist",
                       "composer", "remixer", "label", "genre", "comment")
# "user_tags" = eigene Tags (nur Datenbank, nie in der Datei).
REPLACE_RULE_FIELDS = REPLACE_TEXT_FIELDS + ("user_tags",)


def validate_replace_rules(items: list) -> list[dict]:
    """Ersetzungsregeln pruefen: Suchbegriffe (Syntax wie im Dialog, siehe
    parseReplaceTerms() in app.js -- hier nur Text), mindestens ein Feld aus
    REPLACE_RULE_FIELDS, Ersatztext (darf leer sein = Treffer entfernen), ein
    freiwilliger Titel 'name' (leer = die Oberflaeche zeigt die Suchbegriffe) und
    die Optionen 'case'/'accents' (beachten) und 'bracket' (nur ganze Zusaetze).
    Weitere Optionen: hier und in replaceOptionDefs() (replace.js) ergaenzen. Zeilen ohne Suchbegriff fallen
    still heraus (frisch angelegte, nie ausgefuellte Zeilen). Neue Regeln
    bekommen eine zufaellige Kennung -- an ihr haengt die Auffaelligkeit
    'rule:<id>' samt den dort ignorierten Tracks, sie darf nie wieder vergeben
    werden."""
    if not isinstance(items, list):
        raise ValueError("Regeln müssen eine Liste sein.")
    clean: list[dict] = []
    ids: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        terms = str(item.get("terms") or "").strip()[:2000]
        if not terms:
            continue
        raw = item.get("fields")
        if raw is None:
            old = str(item.get("field") or "all")
            raw = list(REPLACE_TEXT_FIELDS) if old == "all" else [old]
        if not isinstance(raw, list):
            raise ValueError("Felder müssen eine Liste sein.")
        fields = [f for f in REPLACE_RULE_FIELDS if f in raw]
        unknown = [f for f in raw if f not in REPLACE_RULE_FIELDS]
        if unknown:
            raise ValueError(f"Unbekanntes Feld „{unknown[0]}“.")
        if not fields:
            raise ValueError(f"Regel „{terms}“ braucht mindestens ein Feld.")
        replace = str(item.get("replace") or "")[:500]
        rid = str(item.get("id") or "").strip()[:40]
        if not rid or rid in ids:
            rid = "r" + uuid.uuid4().hex[:8]
        ids.add(rid)
        name = " ".join(str(item.get("name") or "").split())[:80]
        clean.append({"id": rid, "name": name, "on": item.get("on", True) is not False, "terms": terms,
                      "fields": fields, "replace": replace,
                      "case": bool(item.get("case", False)),
                      "accents": bool(item.get("accents", False)),
                      "bracket": bool(item.get("bracket", False))})
        if len(clean) > MAX_REPLACE_RULES:
            raise ValueError(f"Höchstens {MAX_REPLACE_RULES} Regeln.")
    return clean


class StaleSearchFilterError(ValueError):
    """Die zu ersetzende Zeile gibt es nicht mehr (inzwischen anderswo
    geaendert). lines = aktueller Stand, den der Client uebernimmt."""

    def __init__(self, lines: list[str]):
        super().__init__("Standard-Suchfilter wurde inzwischen geändert")
        self.lines = lines


def save_default_search_filter(add=None, remove=None, replace=None) -> list[str]:
    """Einen Standard-Suchfilter (eine Zeile, Syntax wie das Suchfeld) aus dem
    Suchfeld heraus speichern bzw. entfernen (Speichern-Knopf an einem Badge).
    Einzelne Aenderung statt der ganzen Liste: ein zweites Fenster mit altem
    Stand ueberschreibt so keine Eintraege. Doppelte Zeilen werden nicht
    angelegt; Vergleich ohne Gross/Klein (die Suche kennt keinen).
    replace = {old, new}: Zeile an ihrem Platz ersetzen (Bearbeiten eines
    gespeicherten Badges); gibt es die neue schon, faellt die alte nur weg.
    Fehlt die alte Zeile inzwischen (zweites Fenster mit altem Stand), wird
    nichts geschrieben: StaleSearchFilterError mit dem aktuellen Stand --
    sonst entstuende aus einer Bearbeitung ein zusaetzlicher Filter."""
    with _LOCAL_LOCK:
        lines = [str(x).strip() for x in (cfgmod.load().get("default_search_filters") or [])
                 if str(x).strip()]
        key = lambda s: " ".join(s.split()).casefold()
        if isinstance(replace, dict):
            old = key(str(replace.get("old") or ""))
            text = " ".join(str(replace.get("new") or "").split())
            if not text:
                raise ValueError("Leerer Suchfilter")
            if len(text) > 2000:
                raise ValueError("Suchfilter zu lang")
            at = next((n for n, x in enumerate(lines) if key(x) == old), None)
            if at is None:
                raise StaleSearchFilterError(lines)
            if any(key(x) == key(text) for n, x in enumerate(lines) if n != at):
                lines = [x for n, x in enumerate(lines) if n != at]
            else:
                lines[at] = text
        if remove is not None:
            gone = key(str(remove))
            lines = [x for x in lines if key(x) != gone]
        if add is not None:
            text = " ".join(str(add).split())
            if not text:
                raise ValueError("Leerer Suchfilter")
            if len(text) > 2000:
                raise ValueError("Suchfilter zu lang")
            if all(key(x) != key(text) for x in lines):
                lines.append(text)
        _write_local({"default_search_filters": lines})
    return lines


def save_replace_rules(items: list) -> list[dict]:
    """Die Liste der Ersetzungsregeln am Stueck ersetzen (wie save_generator_curves)."""
    clean = validate_replace_rules(items)
    # Merker: die Liste enthaelt die Standardregeln oder der Nutzer hat sie geloescht
    # -- migrate_standard_rules() fuegt sie dann nie wieder ein.
    _write_local({"replace_rules": clean, "replace_rules_std": 1})
    return clean


def migrate_standard_rules() -> None:
    """Einmalig: die frueher fest eingebauten Pruefungen (Promo-Woerter, unerwuenschte
    Begriffe, Unterstriche) als Standardregeln vor die eigenen Regeln setzen, mit den
    bisherigen Schaltern und Wortlisten des Nutzers. Ohne eigene Regeln und ohne
    geaenderte Werte gilt config.defaults(), dann wird nur der Merker geschrieben: ohne
    ihn gaelte ein spaeter abgeschaltetes tagclean_web/tagclean_spaces als alter Stand
    und schaltete die Regeln mit ab."""
    stored = _read_local()
    if stored.get("replace_rules_std"):
        return
    own = stored.get("replace_rules")
    cfg = cfgmod.load()
    rules = {r["id"]: r for r in cfgmod.standard_replace_rules()}

    def words(key: str) -> list[str]:
        raw = cfg.get(key)
        return [f'"{w}"' if "," in w else w for w in _clean_list(raw)] if isinstance(raw, list) else []

    if cfg.get("tagclean_web") is False:
        rules["std_promo"]["on"] = False
    if words("tagclean_web_words"):
        rules["std_promo"]["terms"] = ", ".join(words("tagclean_web_words"))
    if cfg.get("tagclean_video") is False:
        rules["std_video"]["on"] = False
    video = words("tagclean_video_remove")
    if video:
        # free/music/out/now galten neben einem Listenwort als Fuellwoerter.
        low = {w.lower() for w in video}
        extra = [f"{a} {b}" for a, b in (("music", "video"), ("free", "download"), ("free", "dl"))
                 if b in low]
        rules["std_video"]["terms"] = ", ".join([*video, *extra, "out now"])
    if cfg.get("tagclean_spaces") is False:
        rules["std_underscore"]["on"] = rules["std_underscore2"]["on"] = False
    if cfg.get("tagclean_underscore_single") == "hyphen":
        rules["std_underscore"]["replace"] = "-"
    double = {"endash": " \u2013 ", "pipe": " | ", "space": " "}.get(cfg.get("tagclean_underscore_double"))
    if double:
        rules["std_underscore2"]["replace"] = double

    std = list(rules.values())
    if not isinstance(own, list):
        if std == cfgmod.standard_replace_rules():
            _write_local({"replace_rules_std": 1})
            return
        own = []
    have = {r.get("id") for r in own if isinstance(r, dict)}
    save_replace_rules([*(r for r in std if r["id"] not in have), *own])


def stale_rule_codes(old: list, new: list) -> list[str]:
    """Auffaelligkeits-Codes 'rule:<id>', deren Ignorierungen nach einem
    Speichern nicht mehr gelten: Regel geloescht oder Suchbegriff bzw. Ersatz
    geaendert (dann meint die Meldung etwas anderes als beim Ignorieren).
    Ein-/Ausschalten, Felder und Optionen behalten die Ignorierungen."""
    after = {r.get("id"): r for r in new if isinstance(r, dict)}
    out: list[str] = []
    for r in old or []:
        if not isinstance(r, dict) or not r.get("id"):
            continue
        n = after.get(r["id"])
        if (n is None or str(n.get("terms") or "").strip() != str(r.get("terms") or "").strip()
                or str(n.get("replace") or "") != str(r.get("replace") or "")):
            out.append("rule:" + str(r["id"]))
    return out


def validate_column_views(items: list) -> list[dict]:
    """Prueft die gespeicherten Spaltenansichten aus dem Spalten-Menue. Wie
    validate_shops() wird die 'id' aus dem Namen gebildet, wenn der Client
    keine mitschickt -- anders als dort darf sie sich beim Umbenennen aber
    NICHT aendern: die Zuordnung Liste -> Ansicht (column_view_assign) haengt
    daran und wuerde sonst verwaisen."""
    clean: list[dict] = []
    seen: set[str] = set()
    for i, raw in enumerate(items if isinstance(items, list) else []):
        if not isinstance(raw, dict):
            continue
        name = str(raw.get("name", "")).strip()[:40]
        if not name:
            continue                      # namenlose Ansicht waere nicht waehlbar
        ident = str(raw.get("id", "")).strip()[:40]
        if not ident:
            ident = f"cv{i + 1}"
        # Deckel nur fuer eigene Ansichten. Kein Abbruch der Schleife: feste
        # Ansichten koennen dahinter stehen (Migration haengt sie hinten an)
        # und fielen sonst auf ihre Vorgabe zurueck.
        if ident not in _FIXED_VIEW_NAMES and \
                sum(1 for c in clean if c["id"] not in _FIXED_VIEW_NAMES) >= _MAX_COLUMN_VIEWS:
            continue
        while ident in seen:
            ident += "_"
        seen.add(ident)
        clean.append({
            "id": ident, "name": name,
            "order": _clean_keys(raw.get("order")),
            "hidden": _clean_keys(raw.get("hidden")),
            "widths": _clean_widths(raw.get("widths")),
        })

    return _with_fixed_views(clean)


# Alle Spalten-Keys in der Reihenfolge von OPTIONAL_COLUMNS in app.js (dort
# massgeblich) -- nur zum Anlegen der festen Ansichten hier dupliziert, damit
# 'hidden' = alle minus sichtbare gebildet werden kann. Fehlt hier ein Key,
# haengt ihn normalizeColumnStore() im Client sichtbar hinten an.
_ALL_COLUMNS = ["v", "po", "co", "kb", "fm", "sr", "mk", "cf", "st", "lu", "tp", "du", "sz", "rb", "im",
                "da", "mt", "cv", "al", "tn", "aa", "cp", "rx", "lb", "ge", "yr", "bp", "ky", "eg", "mm",
                "cm", "rt", "pu", "pr", "pt", "lh", "ta", "a", "t", "n", "ti"]

# Feste Spaltenansichten: bearbeitbar, nie loeschbar. Bearbeiten/Player gelten
# fuer jede Liste ohne (geerbte) Zuordnung im jeweiligen Layout, Pruefliste
# haengt bei Erststart am Ordner "Pruefliste" (fd:sys_verdicts) und vererbt
# sich von dort. Der angezeigte Name kommt im Client aus t() (cols.std_*),
# der hier gespeicherte ist nur ein lesbarer Rueckfall.
STD_EDIT_VIEW = "cv_std_edit"
STD_PLAYER_VIEW = "cv_std_player"
STD_CHECK_VIEW = "cv_std_check"
# Einzelpruefung: Vorgabe-Ansicht der Drops (column_view_drop leer = diese). Loest
# die fruehere eigene Spaltenkonfiguration drop_column_* ab (migrate_drop_column_view()).
STD_DROP_VIEW = "cv_std_drop"
# Auffaelligkeiten: haengt bei Erststart an der festen Ansicht "tag_issues"
# (migrate_issues_column_view()).
STD_ISSUES_VIEW = "cv_std_issues"
_FIXED_VIEW_NAMES = {STD_EDIT_VIEW: "Bearbeiten",
                     STD_PLAYER_VIEW: "Player",
                     STD_CHECK_VIEW: "Prüfliste",
                     STD_DROP_VIEW: "Einzelprüfung",
                     STD_ISSUES_VIEW: "Auffälligkeiten"}
_PLAY_COLUMNS = ["pr", "pt", "lh"]
_LEAD_COLUMNS = ["v", "po", "cv", "ta", "a", "t"]
_CHECK_COLUMNS = ["v", "cv", "a", "t", "co", "kb", "mk", "cf", "st", "du", "n"]
_ISSUES_COLUMNS = ["ti", "cv", "ta"]


def _view_from_visible(ident: str, visible: list[str]) -> dict:
    """Ansicht aus einer Liste sichtbarer Spalten: sichtbare vorn, alle uebrigen
    ausgeblendet dahinter."""
    rest = [k for k in _ALL_COLUMNS if k not in visible]
    return {"id": ident, "name": _FIXED_VIEW_NAMES[ident],
            "order": list(visible) + rest, "hidden": rest, "widths": {}}


def _default_fixed_view(ident: str) -> dict:
    """Vorgabe einer festen Ansicht -- dieselbe wie frueher state.columnsByLayout
    in app.js (Bearbeiten ohne "Track – Interpret", Player ohne Titel/Interpret/Datei)."""
    if ident == STD_CHECK_VIEW:
        return _view_from_visible(ident, _CHECK_COLUMNS)
    if ident == STD_ISSUES_VIEW:
        return _view_from_visible(ident, _ISSUES_COLUMNS)
    if ident == STD_DROP_VIEW:
        # Wie state.dropColumns in app.js: alles sichtbar ausser Bewertung, Herkunft und Plays, die es
        # nur in der Bibliothek gibt ("#" blendet dropVisibleCols() ohnehin aus).
        return {"id": ident, "name": _FIXED_VIEW_NAMES[ident],
                "order": list(_ALL_COLUMNS), "hidden": ["rt", "pu", *_PLAY_COLUMNS], "widths": {}}
    # Cover, Interpret und Titel vorn (Nutzervorgabe): sonst standen sie bei einer neuen
    # Installation hinter allen Messspalten ausserhalb des Fensters. Gespeicherte
    # Ansichten bestehender Installationen bleiben, wie sie sind.
    hidden = [*(["ta"] if ident == STD_EDIT_VIEW else ["t", "a", "n"]), "pu", *_PLAY_COLUMNS]
    order = [*_LEAD_COLUMNS, *(k for k in _ALL_COLUMNS if k not in _LEAD_COLUMNS)]
    return {"id": ident, "name": _FIXED_VIEW_NAMES[ident],
            "order": order, "hidden": hidden, "widths": {}}


def _with_fixed_views(views: list[dict]) -> list[dict]:
    """Feste Ansichten vorn einsortieren und fehlende ergaenzen -- ein POST ohne
    sie (geloescht im Client, alter Stand) darf sie nie entfernen."""
    by_id = {v["id"]: v for v in views}
    fixed = []
    for ident, name in _FIXED_VIEW_NAMES.items():
        view = dict(by_id.get(ident) or _default_fixed_view(ident))
        view["name"] = name
        fixed.append(view)
    return fixed + [v for v in views if v["id"] not in _FIXED_VIEW_NAMES]


def save_column_view(item: dict, create: bool = False) -> dict:
    """EINE Ansicht speichern (Spalten-Menue, Ziehgriff, Einzelpruefung) statt
    der ganzen Liste. Eine schon vorhandene Id wird ersetzt, eine unbekannte
    nur mit 'create' angelegt -- sonst ignoriert. Grund: ein zweites Fenster
    mit altem Stand schickte vorher bei jeder Spaltenaenderung die komplette
    Liste und holte damit eine in den Einstellungen geloeschte Ansicht (ohne
    ihre Zuordnungen) zurueck. Die Antwort traegt immer den ganzen Stand, damit
    ein solches Fenster sich angleichen kann."""
    stored = _read_local()
    current = validate_column_views(stored.get("column_views") or [])
    clean = validate_column_views([item])
    view = next((v for v in clean if v["id"] == str((item or {}).get("id", "")).strip()[:40]), None)
    if view:
        ids = [v["id"] for v in current]
        if view["id"] in ids:
            current[ids.index(view["id"])] = view
        elif create:
            current.append(view)
        current = validate_column_views(current)
        _write_local({"column_views": current})
    stored = _read_local()
    return {"column_views": current,
            "column_view_assign": _as_assign_map(stored.get("column_view_assign")),
            "column_view_drop": str(stored.get("column_view_drop") or ""),
            "column_view_edit": str(stored.get("column_view_edit") or ""),
            "column_view_player": str(stored.get("column_view_player") or "")}


def migrate_drop_column_view() -> None:
    """Einmalig: feste Ansicht "Einzelpruefung" aus der bisherigen eigenen
    Spaltenkonfiguration der Drops (drop_column_order/_hidden_columns/_widths).

    Muss VOR migrate_standard_column_views() laufen und schreibt die Liste roh
    (ohne validate_column_views()): sonst legte _with_fixed_views() hier schon
    Bearbeiten/Player an, und deren Migration (samt Zuordnung des Pruefliste-
    Ordners) hielte sich fuer erledigt. column_view_drop bleibt, wie es ist --
    leer heisst ab jetzt "diese Ansicht"."""
    stored = _read_local()
    views = [v for v in stored.get("column_views") or [] if isinstance(v, dict)]
    if any(v.get("id") == STD_DROP_VIEW for v in views):
        return
    view = _default_fixed_view(STD_DROP_VIEW)
    order = _clean_keys(stored.get("drop_column_order"))
    if order:
        view["order"] = order
        view["hidden"] = _clean_keys(stored.get("drop_hidden_columns"))
    view["widths"] = _clean_widths(stored.get("drop_column_widths"))
    _write_local({"column_views": views + [view]})


def migrate_issues_column_view() -> None:
    """Einmalig: feste Ansicht "Auffaelligkeiten" anlegen und der festen Ansicht
    tag_issues zuweisen (nur, wenn dort noch nichts steht). Laeuft wie
    migrate_drop_column_view() VOR migrate_standard_column_views() und schreibt
    roh, aus demselben Grund (siehe dort)."""
    stored = _read_local()
    views = [v for v in stored.get("column_views") or [] if isinstance(v, dict)]
    if any(v.get("id") == STD_ISSUES_VIEW for v in views):
        return
    assign = _as_assign_map(stored.get("column_view_assign"))
    assign.setdefault("tag_issues", STD_ISSUES_VIEW)
    _write_local({"column_views": views + [_default_fixed_view(STD_ISSUES_VIEW)],
                  "column_view_assign": assign})


def migrate_standard_column_views() -> None:
    """Einmalig: feste Ansichten anlegen (Merker = cv_std_edit vorhanden).

    Bearbeiten/Player uebernehmen die bisherigen unbenannten Standard-Spalten
    (column_order/hidden_columns/column_widths je Layout), sonst sahe jede Liste
    ohne Zuordnung nach dem Update anders aus. Pruefliste kommt mit Vorgabe-
    Spalten dazu und wird dem Ordner "Pruefliste" zugewiesen. Eine fruehere
    Vorgabe fuer Apple-Music-Playlisten (column_view_music_default) wird zur
    Zuordnung der Music-Wurzel -- die Einstellung selbst gibt es nicht mehr,
    die Wurzel vererbt dasselbe."""
    stored = _read_local()
    views = [v for v in stored.get("column_views") or [] if isinstance(v, dict)]
    if any(v.get("id") == STD_EDIT_VIEW for v in views):
        return
    order = _as_layout_map(stored.get("column_order"))
    hidden = _as_layout_map(stored.get("hidden_columns"))
    widths = _as_width_map(stored.get("column_widths"))
    fixed = []
    for layout, ident in (("edit", STD_EDIT_VIEW), ("player", STD_PLAYER_VIEW)):
        view = _default_fixed_view(ident)
        if order.get(layout):
            view["order"] = _clean_keys(order[layout])
            view["hidden"] = _clean_keys(hidden.get(layout))
        view["widths"] = _clean_widths(widths.get(layout))
        fixed.append(view)
    fixed.append(_default_fixed_view(STD_CHECK_VIEW))
    assign = _as_assign_map(stored.get("column_view_assign"))
    assign.setdefault("fd:sys_verdicts", STD_CHECK_VIEW)
    music = str(stored.get("column_view_music_default") or "").strip()
    if music and any(v.get("id") == music for v in views):
        assign.setdefault("root:music", music)
    clean = validate_column_views(fixed + views)
    _write_local({"column_views": clean, "column_view_assign": assign,
                  "column_view_music_default": ""})


def save_column_views(items: list, drop_view_id: str | None = None,
                      edit_view_id: str | None = None,
                      player_view_id: str | None = None) -> dict:
    """Schreibt die Spaltenansichten nach config.local.yaml. Zuordnungen auf
    eine inzwischen geloeschte Ansicht fallen dabei weg -- die Liste (bzw. der
    Ordner) erbt danach wieder von oben, statt stumm auf etwas zu zeigen, das
    es nicht mehr gibt. Die festen Ansichten setzt validate_column_views()
    immer wieder ein.

    'drop_view_id' (Spaltenansicht der Einzelpruefung), 'edit_view_id'/
    'player_view_id' (Standard je Layout, leer = feste Ansicht des Layouts):
    None laesst den Wert stehen (Spalten-Menue), mitgeschickt = setzen
    (Einstellungs-Dialog). Eine unbekannte Id wird geleert."""
    clean = validate_column_views(items)
    known = {v["id"] for v in clean}
    stored = _read_local()
    assign = {view: target for view, target
              in _as_assign_map(stored.get("column_view_assign")).items()
              if target in known}
    picked = {}
    for key, value in (("column_view_drop", drop_view_id), ("column_view_edit", edit_view_id),
                       ("column_view_player", player_view_id)):
        if value is None:
            value = str(stored.get(key) or "")
        value = str(value).strip()
        picked[key] = value if value in known else ""
    _write_local({"column_views": clean, "column_view_assign": assign, **picked})
    return {"column_views": clean, "column_view_assign": assign, **picked}


def migrate_column_view_default() -> None:
    """Einmalige Uebernahme der frueheren globalen Standard-Spaltenansicht.

    Frueher galt column_view_default fuer jede Liste ohne eigene Zuordnung,
    in Bearbeiten UND Player. Heute haben beide Ansichten ihren eigenen
    Standard ("Standard – Bearbeiten"/"Standard – Player" = column_order/
    hidden_columns/column_widths je Layout). Die Spalten der alten
    Standardansicht werden deshalb nach "Standard – Bearbeiten" kopiert, die
    Einstellung danach geleert. Die Ansicht selbst bleibt als gespeicherte
    Ansicht erhalten."""
    stored = _read_local()
    default_id = str(stored.get("column_view_default") or "").strip()
    if not default_id:
        return
    view = next((v for v in stored.get("column_views") or []
                 if isinstance(v, dict) and v.get("id") == default_id), None)
    values: dict = {"column_view_default": ""}
    if view:
        column_order = _as_layout_map(stored.get("column_order"))
        hidden_columns = _as_layout_map(stored.get("hidden_columns"))
        column_widths = _as_width_map(stored.get("column_widths"))
        column_order["edit"] = _clean_keys(view.get("order") or [])
        hidden_columns["edit"] = _clean_keys(view.get("hidden") or [])
        column_widths["edit"] = _clean_widths(view.get("widths"))
        values.update({"column_order": column_order, "hidden_columns": hidden_columns,
                       "column_widths": column_widths})
    _write_local(values)
    cfgmod.reload()


def migrate_status_column() -> None:
    """Einmalig: Status (v) in allen gespeicherten Spaltenreihenfolgen nach vorn.

    Frueher stand die Status-Spalte fest direkt nach der Auswahl-Checkbox, ihr
    Eintrag in 'order' wurde nicht ausgewertet (und lag oft irgendwo hinten).
    Seit sie wie jede andere Spalte verschoben werden kann, gilt dieser Eintrag
    -- ohne Umzug sprang die Spalte nach dem Update an eine zufaellige Stelle.
    Vorne einsortiert sieht jede Ansicht aus wie vorher. Merker
    'status_column_movable' in config.local.yaml, damit spaeteres Verschieben
    durch den Nutzer nicht wieder zurueckgesetzt wird."""
    stored = _read_local()
    if stored.get("status_column_movable"):
        return

    def front(order) -> list:
        keys = _clean_keys(order)
        return ["v", *[k for k in keys if k != "v"]] if keys else keys

    values: dict = {"status_column_movable": True}
    if "column_order" in stored:
        column_order = _as_layout_map(stored.get("column_order"))
        values["column_order"] = {lay: front(keys) for lay, keys in column_order.items()}
    if isinstance(stored.get("column_views"), list):
        values["column_views"] = [
            {**v, "order": front(v.get("order"))} if isinstance(v, dict) else v
            for v in stored["column_views"]]
    if "drop_column_order" in stored:
        values["drop_column_order"] = front(stored.get("drop_column_order"))
    _write_local(values)


def save_column_assign(view_id: str, column_view_id: str) -> dict:
    """Ordnet EINER Liste eine gespeicherte Spaltenansicht zu (leere
    column_view_id = zurueck auf die Standard-Spalten). Die Liste selbst wird
    nicht geprueft: es gibt Listen ohne Datenbankzeile (die festen Ansichten
    'all'/'ignored'/... und die Merklisten), und fremde Listen (Music.app,
    Rekordbox) kennt der Server ueberhaupt nur waehrend einer Sitzung."""
    view = str(view_id).strip()
    if not view:
        raise ValueError("Keine Liste angegeben")
    target = str(column_view_id or "").strip()
    known = {v.get("id") for v in cfgmod.load().get("column_views", [])}
    if target and target not in known:
        raise ValueError(f"Unbekannte Spaltenansicht: {target}")
    assign = _as_assign_map(_read_local().get("column_view_assign"))
    if target:
        assign[view] = target
    else:
        assign.pop(view, None)
    _write_local({"column_view_assign": assign})
    return assign


def validate_autocue_slots(raw) -> dict:
    """Slot-Belegung von Auto Cue pruefen (Einstellungsseite, eigener Speichern-Knopf).
    Farben nur aus Rekordbox' Paletten, siehe autocue/slots.py."""
    from . import rekordbox
    from .autocue import slots
    return slots.validate(raw, rekordbox.cue_palettes())


def autocue_models_info() -> list[dict]:
    """Eintraege der Modellbibliothek fuer die Einstellungsseite (ohne Pfadlisten)."""
    from .autocue import library
    return library.entries()


def autocue_train_available() -> bool:
    from .autocue.training import boost
    return boost.available()


def save_autocue_model(model_id) -> str:
    """Geltendes Modell waehlen (id der Bibliothek)."""
    from . import autocue
    from .autocue import library
    model_id = str(model_id or "")
    folder = library.folder_of(model_id) if library.valid_id(model_id) else None
    if folder is None or not autocue.complete(folder):
        raise ValueError("Dieses Modell gibt es nicht (mehr).")
    _write_local({"autocue_model": model_id})
    return model_id


def save_autocue_slots(raw) -> dict:
    clean = validate_autocue_slots(raw)
    _write_local({"autocue_slots": clean})
    return clean


def save_shops(items: list) -> list[dict]:
    """Schreibt die Shop-Liste nach config.local.yaml und laedt neu."""
    clean = validate_shops(items)
    _write_local({"shops": clean})
    return clean


@_locked
def reset(group_id: str) -> dict:
    """Eine Gruppe auf die Vorgabe zuruecksetzen. Nie alles auf einmal: in derselben Datei
    stehen Musikordner, Backup-Plaene und Spalten."""
    path = cfgmod.local_config_path()
    if not path.exists():
        return cfgmod.reload()
    group = next((g for g in GROUPS if g["id"] == group_id), None)
    if group is None and group_id != "shops":
        raise ValueError("Unbekannte Gruppe")
    stored = _read_local()
    cfgmod.split_auto_drops(stored)
    if group_id == "shops":
        stored.pop("shops", None)
        _dump_local(stored)
        return cfgmod.reload()
    stored_ladders = stored.get("cutoff_classes")
    if isinstance(stored_ladders, list):
        stored_ladders = {"mp3": stored_ladders}   # alte flache Form vor diesem Feature
        stored["cutoff_classes"] = stored_ladders
    if group_id == "commentfield":
        for key in cfgmod.OLD_COMMENT_KEYS:          # sonst kaeme die alte Auswahl zurueck
            stored.pop(key, None)
    for field in group["fields"]:
        stored.pop(field["key"], None)
        for ladder, class_keys in _LADDER_KEYS.items():
            if field["key"] in class_keys and isinstance(stored_ladders, dict):
                stored_ladders.pop(ladder, None)
    if isinstance(stored_ladders, dict) and not stored_ladders:
        stored.pop("cutoff_classes", None)
    _dump_local(stored)
    return cfgmod.reload()
