# Screenshots der Dokumentation

Alle Bilder in `docs/` (ausser `docs/icons/` und `docs/apple-music-config.png`) entstehen
automatisch aus einer Demo-Instanz mit erfundenen Tracks. Die echte Bibliothek, Music.app
und Rekordbox werden nie angefasst.

## Ablauf

Voraussetzungen: `.venv`, `ffmpeg`, `node` ab 22, Google Chrome.

```bash
.venv/bin/python tools/screenshots/make_demo.py      # Demo neu anlegen (~2 min)
.venv/bin/python tools/screenshots/run_demo.py       # Server auf Port 8797, im Hintergrund laufen lassen
node tools/screenshots/shoot.mjs --out <tmp-ordner>  # Probelauf, Bilder ansehen
node tools/screenshots/shoot.mjs                     # schreibt nach docs/
```

- Einzelne Szenen: `shoot.mjs 031 043` (Namensanfaenge). Fehler suchen: `--eval "<js>"`.
- `FEHL <name>` in der Ausgabe = das alte Bild bleibt liegen. Jeder Fehlschlag gehoert behoben.
- Nach Code-Aenderungen an der Oberflaeche die Demo neu anlegen, sonst ist der Report alt.
- Danach den Server beenden (nur den selbst gestarteten). `/Users/Shared/TrackTabDemo` darf weg.

## Dateien

| Datei | Zweck |
|---|---|
| `demo_env.py` | Abschottung: eigener Datenordner und HOME, `osascript`/`open`/`mdfind` gesperrt, Port |
| `make_demo.py` | Tracks, Cover, Scan, Playlisten, Statistikdaten |
| `run_demo.py` | Server mit Einmal-Adresse in `url.txt`, Rekordbox-Datenbank abgeklemmt |
| `shoot.mjs` | Chrome ohne Fenster, Deutsch, hell. Ganze Ansichten 1680×1000 (Faktor 1,25), Ausschnitte 1440×900 (Faktor 1,5). Blendet die Versionsnummer aus |
| `scenes.mjs` | Eine Szene je Bild; der Name ist der Dateiname in `docs/` |

`shoot.mjs` bricht ab, wenn die Gegenstelle nicht die Demo-Instanz ist. Diese Pruefung nie entfernen.

## Neue oder geaenderte Szene

- `run` ist JavaScript in der Seite; `wait(ms)` und `$(selektor)` stehen bereit.
- **Dialoge und Popups als einzelnes Overlay aufnehmen** (`clip` bzw. `box('xyzOverlay')`):
  der Hintergrund wird ausgeblendet. Ganze Ansicht nur, wenn die Seite selbst das Thema ist.
- Was es in der Demo nicht gibt (Music.app, Rekordbox, Dateiauswahl), ueber `mock()` bzw. ein
  ersetztes `fetch` in der Seite nachstellen, nie ueber echte Programme.
- Neues Bild = naechste freie Nummer, Einbindung in `manual.de.md` **und** `manual.md`
  (bzw. `quickstart`, `installation`) an derselben Stelle.

## Nach jedem Lauf pruefen

1. Jedes geaenderte Bild ansehen: richtiger Zustand, nichts abgeschnitten, keine Meldungen
   (Toasts), keine offenen Vorschlagslisten.
   Keine umgebrochene Sammelleiste, keine abgeschnittene Spalte, keine Versionsnummer.
2. Keine privaten Angaben: Pfade beginnen mit `/Users/Shared/TrackTabDemo`, keine echten
   Kuenstler, Ordner oder Kontonamen.
3. Bildunterschriften und umgebender Text passen noch zum Bild.

Nicht automatisch: `docs/apple-music-config.png` (Einstellungen von Music.app, nur von Hand,
wenn Apple den Dialog aendert) und die Icons in `docs/icons/`.
