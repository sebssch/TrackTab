"""
Ausgabe: HTML-Report, CSV und M3U-Playlist.

Der HTML-Report ist eine einzelne Datei ohne externe Abhaengigkeiten. Die
Tabelle wird im Browser aus einem eingebetteten Datenarray aufgebaut, damit
auch zehntausend Zeilen fluessig sortier- und filterbar bleiben.
"""
from __future__ import annotations

import base64
import csv
import hashlib
import itertools
import json
import marshal
import math
import os
import re
import time
from pathlib import Path

from . import __version__
from . import classify as classify_mod
from . import config as cfgmod
from . import coverhash as coverhash_mod
from . import genremood as genremood_mod
from . import taganomaly as taganomaly_mod
from . import tags as tags_mod

_FLAGGED = (classify_mod.VERDICT_FAKE, classify_mod.VERDICT_SUSPECT)


def _json_for_script(obj) -> str:
    """
    JSON fuer die Einbettung in ein <script>-Element (siehe _template()).

    json.dumps() escapet '<' nicht: ein '</script>' in einem Tag (Interpret,
    Titel, Album, Kommentar, Dateipfad, Listenname) beendet damit den
    Skriptblock, und der Rest der Zeichenkette landet als HTML im Dokument --
    eine untergeschobene Audiodatei koennte so beliebiges Skript im Origin
    der Oberflaeche ausfuehren, der saemtliche API-Endpunkte offenstehen.
    U+2028/U+2029 sind ausserdem JS-Zeilenumbrueche.

    Die \\uXXXX-Schreibweise ist gueltiges JSON und liefert beim Parsen
    exakt dieselben Zeichen zurueck -- die Daten aendern sich nicht.
    """
    return (json.dumps(obj, ensure_ascii=False)
            .replace("<", "\\u003c")
            .replace(">", "\\u003e")
            .replace("&", "\\u0026")
            .replace("\u2028", "\\u2028")
            .replace("\u2029", "\\u2029"))


def rows_to_payload(rows, cfg: dict, ignored: set[str] | None = None,
                     corrected: set[str] | None = None,
                     rekordbox: set[str] | None = None,
                     music_added: dict[str, float] | None = None,
                     dup_dismissed: set[str] | None = None,
                     genremood: dict[str, dict] | None = None) -> list:
    """Kompakte Zeilen als Liste, siehe iter_payload()."""
    return list(iter_payload(rows, cfg, ignored, corrected, rekordbox,
                             music_added, dup_dismissed, genremood))


def iter_payload(rows, cfg: dict, ignored: set[str] | None = None,
                 corrected: set[str] | None = None,
                 rekordbox: set[str] | None = None,
                 music_added: dict[str, float] | None = None,
                 dup_dismissed: set[str] | None = None,
                 genremood: dict[str, dict] | None = None):
    """
    Kompakte Struktur fuer das eingebettete JSON.

    Dateiname, Ordner und file://-URLs werden im Browser aus dem Pfad
    abgeleitet statt mitgeschickt — bei zehntausend Zeilen halbiert das die
    Groesse der Seite. Spektrum und Begruendung tragen nur auffaellige
    Dateien; bei OK ergibt sich der Text aus dem Messwert. Merkliste-
    Mitgliedschaft steht NICHT hier -- die kommt clientseitig aus
    META.playlists/META.playlistItems (siehe app.js::merkPlaylists()).

    Das Format der Endpunkte. Der Report selbst traegt dieselben Felder
    gepackt, siehe _baked_rows().
    """
    ignored = ignored or set()
    corrected = corrected or set()
    rekordbox = rekordbox or set()
    # Kein 'or {}': eine leere MusicAdded traegt trotzdem Daten (own).
    music_added = {} if music_added is None else music_added
    dup_dismissed = dup_dismissed or set()
    genremood = genremood or {}
    rows = list(rows)
    # Cover-Kennung: gleiche Bilder mit kleiner Abweichung teilen eine Kennung
    # (coverhash.canonical()). Erst alle anmelden, dann zuordnen -- sonst
    # haengt die Gruppierung von der Zeilenreihenfolge ab.
    coverhash_mod.register_all(r["cover_hash"] for r in rows)
    min_p, off_codes = _row_rules(cfg)
    for idx, r in enumerate(rows):
        marks = _row_marks(r["path"], ignored, corrected, dup_dismissed, rekordbox, music_added)
        yield {"i": idx, **_compact(r, genremood.get(r["path"]) or {}, marks, min_p, off_codes)}


def _row_rules(cfg: dict) -> tuple[float, frozenset]:
    """Einstellungen, von denen eine kompakte Zeile abhaengt: Schwelle der
    Genre-Vorschlaege und abgeschaltete Auffaelligkeiten. Liest _compact()
    kuenftig eine weitere, gehoert sie hierher (Schluessel des Zeilen-Speichers)."""
    # Genre-Vorschlaege unter dieser Schwelle (Prozent) bleiben weg -- bei 400
    # Stilen haette sonst fast jede Zeile einen langen Schwanz an 1-%-Treffern.
    min_p = max(0.0, float(cfg.get("genremood_min_percent", 5) or 0)) / 100.0
    return min_p, frozenset(taganomaly_mod.disabled_codes(cfg))


def _row_marks(path: str, ignored, corrected, dup_dismissed, rekordbox, music_added) -> tuple:
    return (int(path in ignored), int(path in corrected), int(path in dup_dismissed),
            int(path in rekordbox), int(path in music_added),
            int(music_added.get(path) or getattr(music_added, "own", {}).get(path) or 0),
            # Geloeschte Dateien bleiben in der Datenbank, bis aufgeraeumt wird.
            0 if os.path.isfile(path) else 1)


_VERDICTS = frozenset(classify_mod.VERDICT_ORDER)


def _num(value) -> float:
    """Endliche Zahl aus einer DB-Spalte, sonst 0. SQLite prueft keine Typen, und eine
    einzige Zeile mit inf oder Text (fremdes Backup) legte die ganze Oberflaeche lahm."""
    try:
        value = float(value or 0)
    except (TypeError, ValueError, OverflowError):
        return 0.0
    return value if math.isfinite(value) else 0.0


def _compact(r, gm: dict, marks: tuple, min_p: float, off_codes) -> dict:
    """Eine Zeile (ohne ihre Nummer 'i'). Alles, was das Ergebnis bestimmt, steht
    in den Argumenten -- darauf verlaesst sich der Zeilen-Speicher von _baked_rows()."""
    flagged = r["verdict"] != classify_mod.VERDICT_OK
    reasons = []
    spectrum = []
    try:
        tag_issues = json.loads(r["tag_issues"] or "[]")
    except (TypeError, ValueError):
        tag_issues = []
    tag_issues = [i for i in tag_issues if i.get("code") not in off_codes]
    if flagged:
        try:
            reasons = json.loads(r["reasons"] or "[]")
        except (TypeError, ValueError):
            reasons = []
        try:
            spectrum = [p[1] for p in json.loads(r["spectrum"] or "[]")]
        except (TypeError, ValueError):
            spectrum = []
    return {
        "p": r["path"],
        "a": r["artist"] or "",
        "t": r["title"] or "",
        "al": r["album"] or "",
        "aa": r["album_artist"] or "",
        "cp": r["composer"] or "",
        "rx": r["remixer"] or "",
        "lb": r["label"] or "",
        "ge": r["genre"] or "",
        "yr": int(_num(r["year"])),
        "bp": round(_num(r["bpm"]), 1),
        "ky": r["key"] or "",
        "kr": r["key_raw"] or "",
        "cm": r["comment"] or "",
        "tn": int(_num(r["track_no"])),
        "tt": int(_num(r["track_total"])),
        "cv": int(_num(r["has_cover"])),
        "ch": coverhash_mod.canonical(r["cover_hash"]),
        "cc": coverhash_mod.placeholder(r["cover_hash"]),
        "cl": int(_num(r["compilation"])),
        "v": r["verdict"] if r["verdict"] in _VERDICTS else classify_mod.VERDICT_UNKNOWN,
        "fam": r["codec_family"] or "lossy_mp3",
        "cd": r["codec"] or "",
        "kb": int(_num(r["declared_kbps"])),
        "mk": int(_num(r["measured_kbps"])),
        "co": round(_num(r["cutoff_hz"]) / 1000.0, 2),
        "st": round(_num(r["steepness_db"]), 1),
        "bw": int(_num(r["is_brickwall"])),
        "cf": round(_num(r["confidence"]), 2),
        "du": int(_num(r["duration_s"])),
        "sr": int(_num(r["sample_rate"])) or 44100,
        "mo": r["bitrate_mode"] or "",
        "en": r["encoder"] or "",
        "lp": round(_num(r["lame_lowpass_hz"]) / 1000.0, 1),
        "lu": round(_num(r["integrated_lufs"]), 1),
        "tp": round(_num(r["true_peak_dbtp"]), 1),
        "lra": round(_num(r["lra_lu"]), 1),
        "sz": int(_num(r["size"])),
        "hs": (r["file_hash"] or "")[:16],
        # Beide Kennungen dienen dem Client nur zum Vergleich auf Gleichheit
        # (Duplikate) und sind deshalb auf 16 Hex-Zeichen = 64 Bit gekuerzt.
        # ah = Audio-Kennung ohne Tags (media.audio_fingerprint()).
        "ah": (r["audio_hash"] or "")[:16],
        "rs": reasons,
        "sp": spectrum,
        "ti": tag_issues,
        "ig": marks[0],
        "mc": marks[1],
        "dd": marks[2],
        "rb": marks[3],
        "im": marks[4],
        "da": marks[5],
        "mt": int(_num(r["mtime"])),
        # Genre-Vorschlaege [[Stil, Prozent], ...] (hoechstens 5),
        # Energie 1..10 (0 = nicht analysiert), Stimmungen {Name: 0..1}.
        "gs": [[g, round(p * 100)] for g, p in (gm.get("g") or [])[:5]
               if p >= min_p],
        "eg": round(gm.get("e") or 0.0, 1),
        "mm": {k: round(v, 2) for k, v in (gm.get("m") or {}).items()},
        # Geloeschte Dateien bleiben in der Datenbank, bis aufgeraeumt wird.
        # Die Oberflaeche soll sie als solche zeigen statt still zu scheitern.
        "gone": marks[6],
    }


# ── Eingebackene Zeilen ───────────────────────────────────────────────────
# Der Report traegt die Zeilen platzsparender als die Endpunkte: Feldnamen
# einmal, Stilnamen und Stimmungen als Nummern. expandBaked() in app.js macht
# daraus dieselben Objekte, die iter_payload() liefert.
#
# Fertig kodierte Zeilen bleiben im Speicher: nach einer Tag-Aenderung aendert
# sich EINE von 11.000 Zeilen, gerechnet wurden frueher alle. Der Schluessel
# umfasst alles, was in die Zeile eingeht.
_baked: dict[str, tuple[int, str]] = {}
_baked_rules: tuple | None = None
# Nummern bleiben ueber die Laufzeit gleich (nur anhaengen), sonst passten die
# gemerkten Zeilen nicht mehr.
_style_no: dict[str, int] = {}
_mood_no: dict[str, int] = {}
_baked_keys: list[str] = []


def _bake_row(item: dict) -> str:
    global _baked_keys
    item["gs"] = [n for g, p in item["gs"] for n in (_style_no.setdefault(g, len(_style_no)), p)]
    item["mm"] = [n for k, v in item["mm"].items()
                  for n in (_mood_no.setdefault(k, len(_mood_no)), round(v * 100))]
    if not _baked_keys:
        _baked_keys = list(item)
    return _json_for_script(list(item.values()))


def _baked_rows(rows: list, cfg: dict, ignored, corrected, rekordbox, music_added,
                dup_dismissed, genremood_raw: dict[str, tuple]):
    """Je Zeile der fertige JSON-Text. genremood_raw = db.genremood_raw(), der
    JSON-Text darin wird nur fuer geaenderte Zeilen gelesen."""
    global _baked, _baked_rules
    from . import db as db_mod
    coverhash_mod.register_all(r["cover_hash"] for r in rows)
    rules = _row_rules(cfg)
    known = _baked if _baked_rules == rules else {}
    fresh: dict[str, tuple[int, str]] = {}
    for r in rows:
        path = r["path"]
        gm = genremood_raw.get(path)
        marks = _row_marks(path, ignored, corrected, dup_dismissed, rekordbox, music_added)
        # marshal Version 2: ohne Verweise, gleiche Werte ergeben gleiche Bytes.
        key = hash(marshal.dumps((tuple(r), gm, marks), 2))
        hit = known.get(path)
        if hit is None or hit[0] != key:
            parsed = db_mod.genremood_parse(gm) if gm else {}
            hit = (key, _bake_row(_compact(r, parsed, marks, *rules)))
        fresh[path] = hit
        yield hit[1]
    _baked, _baked_rules = fresh, rules


def _cell(text) -> str:
    """Text fuer die CSV. Tabellenprogramme fuehren Zellen, die mit diesen Zeichen
    beginnen, als Formel aus -- ein Titel aus einer fremden Datei koennte das nutzen."""
    text = str(text or "")
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def build_csv(rows, cfg: dict, hidden: set[str] | None = None) -> Path:
    path = cfgmod.resolve(cfg["csv_path"])
    path.parent.mkdir(parents=True, exist_ok=True)
    with cfgmod.atomic_open(path, encoding="utf-8-sig", newline="", fsync=False) as fh:
        w = csv.writer(fh)
        w.writerow([
            "Verdikt", "Konfidenz", "Codec", "Codec-Familie",
            "Deklariert kbps", "Modus", "Klasse laut Spektrum",
            "Cutoff kHz", "Flanke dB", "Brickwall", "LAME-Lowpass kHz", "Encoder",
            "Lautheit LUFS", "True Peak dBTP", "LRA LU",
            "Dauer s", "Größe MB", "Artist", "Titel", "Album", "Pfad", "Begründung",
        ])
        for r in (r for r in rows if r["path"] not in (hidden or set())):
            try:
                reasons = "; ".join(json.loads(r["reasons"] or "[]"))
            except (TypeError, ValueError):
                reasons = ""
            w.writerow([
                r["verdict"], f"{r['confidence'] or 0:.2f}",
                r["codec"] or "", r["codec_family"] or "lossy_mp3",
                r["declared_kbps"],
                r["bitrate_mode"] or "", r["measured_kbps"],
                f"{(r['cutoff_hz'] or 0)/1000:.2f}".replace(".", ","),
                f"{r['steepness_db'] or 0:.1f}".replace(".", ","),
                "ja" if r["is_brickwall"] else "nein",
                f"{(r['lame_lowpass_hz'] or 0)/1000:.1f}".replace(".", ",") if r["lame_lowpass_hz"] else "",
                _cell(r["encoder"]),
                f"{r['integrated_lufs']:.1f}".replace(".", ",") if r["integrated_lufs"] else "",
                f"{r['true_peak_dbtp']:.1f}".replace(".", ",") if r["integrated_lufs"] else "",
                f"{r['lra_lu']:.1f}".replace(".", ",") if r["integrated_lufs"] else "",
                int(r["duration_s"] or 0),
                f"{(r['size'] or 0)/1048576:.1f}".replace(".", ","),
                _cell(r["artist"]), _cell(r["title"]), _cell(r["album"]),
                r["path"], reasons,
            ])
    return path


def build_m3u(rows, cfg: dict, hidden: set[str] | None = None) -> Path:
    path = cfgmod.resolve(cfg["m3u_path"])
    path.parent.mkdir(parents=True, exist_ok=True)
    hidden = hidden or set()
    flagged = [r for r in rows
               if r["verdict"] in _FLAGGED and r["path"] not in hidden]
    flagged.sort(key=lambda r: (r["cutoff_hz"] or 0))
    with cfgmod.atomic_open(path, fsync=False) as fh:
        fh.write("#EXTM3U\n")
        fh.write("# Auffällige Dateien aus TrackTab — "
                 "zum Gegenhoeren, nicht zum blinden Loeschen.\n")
        for r in flagged:
            if re.search(r"[\r\n]", r["path"]):
                continue                 # in M3U nicht darstellbar: die Zeile zerfiele in zwei Pfade
            label = " — ".join(x for x in (r["artist"], r["title"]) if x) or Path(r["path"]).stem
            label = re.sub(r"[\x00-\x1f\x7f\x85\u2028\u2029]+", " ", label)
            fh.write(f"#EXTINF:{int(r['duration_s'] or 0)},{label}\n{r['path']}\n")
    return path


def library_roots(cfg: dict) -> list[str]:
    """Bibliotheksordner als absolute Pfade, wie sie in der DB stehen (nur ~
    expandiert, keine Symlinks aufgeloest -- der Scan speichert sie genauso)."""
    return [os.path.normpath(str(cfgmod.resolve(p))) for p in cfg.get("library_paths") or [] if str(p).strip()]


def build_html(rows, cfg: dict, ignored: set[str] | None = None,
               corrected: set[str] | None = None,
               rekordbox: set[str] | None = None,
               music_added: dict[str, float] | None = None,
               playlists: list[dict] | None = None,
               playlist_items: dict[str, list[str]] | None = None,
               dup_dismissed: set[str] | None = None,
               genremood_raw: dict[str, tuple] | None = None,
               user_tags: dict[str, list[str]] | None = None,
               mood_edits: dict[str, list[str]] | None = None) -> Path:
    path = cfgmod.resolve(cfg["report_path"])
    path.parent.mkdir(parents=True, exist_ok=True)

    rows = list(rows)
    # Kennzahlen und Histogramm entstehen im Browser, damit sie sich sofort
    # mitbewegen, wenn Tracks ausgeblendet werden.
    by_kbps = {int(c["kbps"]): float(c["min_khz"]) for c in cfg["cutoff_classes"]["mp3"]}
    meta = {
        "generated": time.strftime("%d.%m.%Y %H:%M"),
        "total": len(rows),
        "thr320": by_kbps.get(320, 19.85),
        "thr192": by_kbps.get(192, 17.8),
        "loudRefLow": float(cfg["loudness_ref_low_lufs"]),
        "loudRefHigh": float(cfg["loudness_ref_high_lufs"]),
        "loudClip": float(cfg["loudness_clip_dbtp"]),
        # Gebacken, damit der Seitenbaum -- und mit ihm die Schnell-Filter-Tabs
        # der als Merkliste markierten Playlisten, siehe app.js::
        # rebuildPlaylistViews() -- schon vor dem ersten
        # /api/playlists-Fetch steht, sonst laesst sich ein zuletzt
        # geoeffneter Knoten beim Neuladen nicht wiederherstellen. Die
        # Aktualisierung danach laeuft live ueber den Endpunkt, nicht ueber
        # einen Rebuild -- siehe server._get_playlists().
        "playlists": playlists or [],
        # Eigene Tags (Pfad -> [Tag]) -- wie playlistItems gebacken, damit die
        # Tag-Liste beim Laden sofort steht; danach live ueber /api/user-tags.
        "userTags": user_tags or {},
        # Von Hand gesetzte Stimmungen (Pfad -> [Schluessel]), danach live ueber
        # /api/mood-edit (adoptMoodEdits() in app.js).
        "moodEdits": mood_edits or {},
        "playlistItems": playlist_items or {},
        # Tonart: Camelot -> [Camelot, Open Key, Notennamen] und
        # Schreibweise -> Camelot (Suche/Eingabe), siehe tags.KEY_TABLE.
        # Eine einzige Quelle fuer Server und Oberflaeche.
        "keyTable": {k: list(v) for k, v in tags_mod.KEY_TABLE.items()},
        "keyAliases": tags_mod.key_aliases(),
        "keyNotation": cfg.get("key_notation", "camelot"),
        # Bibliotheksordner als absolute Pfade (~ aufgeloest) -- die Pfadanzeige
        # kuerzt alles davor auf ".../" (shortPath() in app.js).
        "libraryRoots": library_roots(cfg),
        # Endungen aus den Einstellungen -- nur diese nimmt die Einzelpruefung
        # an (Datei oeffnen, Drag & Drop, setDropExtensions() in app.js).
        "extensions": cfgmod.allowed_extensions(cfg),
        # Stilnamen der Genre-Analyse fuer die Genre-Auswahl im Tags-Dialog
        # (hinter den Bibliotheks-Genres), leer ohne Modelle.
        "genreStyles": genremood_mod.style_names(),
    }

    # Gestreamt statt ein Stueck: der ganze Report stand frueher mehrfach
    # gleichzeitig im Speicher.
    head, middle, tail = _template_parts()
    # Atomar: der Server liefert genau diese Datei aus. Ein direkt
    # geschriebener, halb fertiger Stand (Abbruch mitten im Schreiben, oder
    # ein zweiter Prozess liest gerade) waere eine kaputte Oberflaeche.
    with cfgmod.atomic_open(path, encoding=None, fsync=False) as fh:
        fh.write(head)
        fh.write(_json_for_script(meta).encode("utf-8"))
        fh.write(middle)
        fh.write(b'{"r":[')
        baked = _baked_rows(rows, cfg, ignored or set(), corrected or set(), rekordbox or set(),
                            {} if music_added is None else music_added, dup_dismissed or set(), genremood_raw or {})
        sep = ""
        for batch in itertools.batched(baked, 500):
            fh.write((sep + ",\n".join(batch)).encode("utf-8"))
            sep = ",\n"
        # Die Namenslisten stehen hinter den Zeilen: sie wachsen beim Kodieren.
        fh.write(('],"k":' + _json_for_script(_baked_keys) + ',"g":' + _json_for_script(list(_style_no))
                  + ',"m":' + _json_for_script(list(_mood_no)) + "}").encode("utf-8"))
        fh.write(tail)
    return path


def build_exports(conn, cfg: dict, rows=None) -> dict:
    """Nur CSV und M3U der ganzen Bibliothek (data/tracktab.csv,
    data/verdaechtig.m3u8). Entstehen ausschliesslich auf ausdrueckliche
    Anforderung -- './run.command report' -- und nie nebenbei beim Bedienen,
    Laden oder Beenden der Oberflaeche: die liest beide Dateien nicht, ihre
    eigenen Export-Knoepfe (CSV Export, Playlist Export) erzeugen den Download
    der Auswahl direkt im Browser."""
    from . import db as db_mod
    if rows is None:
        rows = db_mod.fetch(conn, slim=True)
    # Ausgeblendete und manuell korrigierte Faelle sind abgehakt und tauchen
    # deshalb in CSV und Playlist nicht mehr auf, siehe build_all().
    hidden = db_mod.ignored_paths(conn) | db_mod.corrected_paths(conn)
    return {"CSV": build_csv(rows, cfg, hidden), "M3U": build_m3u(rows, cfg, hidden)}


def build_all(conn, cfg: dict, exports: bool = False) -> dict:
    """HTML-Report; mit exports=True zusaetzlich CSV und M3U (nur der
    Befehl 'report', siehe build_exports())."""
    from . import db as db_mod
    # slim: spectrum nur fuer auffaellige Zeilen -- mehr liest weder der
    # Report noch CSV/M3U.
    rows = db_mod.fetch(conn, slim=True)
    ignored = db_mod.ignored_paths(conn)
    corrected = db_mod.corrected_paths(conn)
    rekordbox = db_mod.rekordbox_paths(conn)
    music_added = db_mod.music_added_map(conn)
    playlists = db_mod.playlists_all(conn)
    playlist_items = db_mod.playlist_items_map(conn)
    dup_dismissed = db_mod.dup_dismissed_paths(conn)
    genremood_raw = db_mod.genremood_raw(conn)
    user_tags = db_mod.user_tags_map(conn)
    mood_edits = db_mod.mood_edits_map(conn)
    # Ausgeblendete und manuell korrigierte Faelle sind abgehakt und tauchen
    # deshalb in CSV und Playlist nicht mehr auf. Merken (eine als Merkliste
    # markierte Playlist) ist bewusst unabhaengig davon und haelt Tracks
    # NICHT aus dem Export fern -- anders als das fruehere 'solved'.
    # dup_dismissed ist aus demselben Grund aussen vor: eine bestaetigte
    # Nicht-Duplikat-Zeile ist kein abgehakter Befund, sie soll in CSV/M3U
    # normal weiter auftauchen.
    hidden = ignored | corrected
    out = {
        "HTML": build_html(rows, cfg, ignored, corrected, rekordbox,
                           music_added, playlists, playlist_items, dup_dismissed,
                           genremood_raw, user_tags, mood_edits),
    }
    if exports:
        out["CSV"] = build_csv(rows, cfg, hidden)
        out["M3U"] = build_m3u(rows, cfg, hidden)
    return out


# Aus diesen Dateien backt _template() den Report zusammen.
_UI_FILES = ("index.html", "app.css", "app.js", "generator.js", "dj.js", "replace.js", "backup.js", "rbsmart.js", "rating.js", "i18n/de.js", "i18n/en.js",
             "lucide-icons.js")


def is_stale(cfg: dict) -> bool:
    """
    Ob der gebackene Report aelter ist als die Oberflaeche, aus der er kommt.

    Vor allem fuer die gepackte App wichtig: dort gibt es kein 'report' zum
    Nachschieben. Ohne diese Pruefung zeigt eine frisch gebaute App weiter
    die Oberflaeche vom letzten Rebuild -- neue Knoepfe fehlen dann einfach,
    ohne dass irgendwo ein Fehler auftaucht.
    """
    report = cfgmod.resolve(cfg["report_path"])
    try:
        baked = report.stat().st_mtime
        with open(report, "r", encoding="utf-8", errors="replace") as fh:
            head = fh.read(4096)
    except OSError:
        return True                        # gar keiner da -> auf jeden Fall bauen
    # Andere Version (auch eine reine Versionsaenderung ohne neue
    # Oberflaechen-Dateien): die Nummer im Footer ist eingebacken und waere
    # sonst veraltet. Reports ohne Marke stammen aus einer Version vor 1.9.0.
    if _version_marker() not in head:
        return True
    ui = cfgmod.webui_dir()
    for name in _UI_FILES:
        try:
            if (ui / name).stat().st_mtime > baked:
                return True
        except OSError:
            continue
    return False


# Zusammengebaute Seite: (Stand der Quelldateien, (Kopf, Mitte, Ende)).
_template_cache: tuple[tuple, tuple[bytes, bytes, bytes]] | None = None


def _template_parts() -> tuple[bytes, bytes, bytes]:
    """_template() vor, zwischen und hinter den Platzhaltern fuer Meta und Daten, gemerkt
    bis sich eine Quelldatei aendert. Frueher entstand die Seite bei jedem Neubau neu, als
    Text und in mehreren Kopien zu je rund 10 MB (die Emojis darin machen vier Bytes je
    Zeichen). macOS hebt so grosse freie Bloecke auf: an echtem Material wuchs der Prozess
    je Neubau um rund 18 MB, bis knapp 500 MB."""
    global _template_cache
    ui = cfgmod.webui_dir()
    stats = [(ui / name).stat() for name in _UI_FILES]
    stamp = (__version__, str(ui), tuple((s.st_mtime_ns, s.st_size) for s in stats))
    known = _template_cache
    if known is None or known[0] != stamp:
        head, rest = _template().split(b"<!--__META__-->", 1)
        middle, tail = rest.split(b"<!--__DATA__-->", 1)
        known = _template_cache = (stamp, (head, middle, tail))
    return known[1]


def _template() -> bytes:
    """
    Baut die Seite aus den Quelldateien in app/webui zusammen.

    CSS und JS werden eingebettet statt verlinkt: der Report bleibt damit eine
    einzige Datei, die sich auch ohne laufenden Server oeffnen und weitergeben
    laesst. Durchgehend Bytes, siehe _template_parts().
    """
    ui = cfgmod.webui_dir()
    # Alle Skripte laufen in EINEM <script>. i18n und das Lucide-Icon-Lexikon VOR app.js:
    # app.js liest I18N_DE/I18N_EN und LUCIDE_ICONS beim Laden aus. Danach Playlist-Generator,
    # DJ-Editor, Suchen & Ersetzen, Backup und Umzug sowie Rekordbox-Regeln: sie nutzen die Helfer von app.js
    # (t(), keyBubble(), playlistApi(), ...), und app.js ruft ihre Funktionen erst bei Bedarf
    # auf (Funktionsdeklarationen sind im ganzen Skript bekannt).
    scripts = ("i18n/de.js", "i18n/en.js", "lucide-icons.js", "app.js", "generator.js", "dj.js",
               "replace.js", "backup.js", "rbsmart.js", "rating.js")
    html = (ui / "index.html").read_bytes()
    html = html.replace(b"<!--__CSS__-->", (ui / "app.css").read_bytes())
    html = html.replace(b"<!--__JS__-->", b"\n".join((ui / name).read_bytes() for name in scripts))
    html = html.replace(b"<!--__VERSION__-->", f"v{__version__}".encode("utf-8"))
    # Versionsmarke direkt hinter <head> -- is_stale() liest nur den Anfang
    # der Datei und erkennt daran einen Report aus einer anderen Version.
    mark = f"<head>\n{_version_marker()}\n{_script_policy(html)}".encode("utf-8")
    return html.replace(b"<head>", mark, 1)


def _script_policy(html: bytes) -> str:
    """Inhaltsrichtlinie der Seite selbst: ausgefuehrt werden nur die
    eingebetteten Skriptbloecke, erkannt an ihrer Pruefsumme. Ein ueber einen
    Tag, Listennamen oder Online-Vorschlag eingeschleustes <script> oder
    onclick="..." laeuft damit nicht, selbst wenn das Maskieren irgendwo fehlt.

    Als <meta> statt im Antwort-Header des Servers: gehoert so immer zu genau
    den Skripten, die in dieser Datei stehen, und gilt auch beim Oeffnen ohne
    Server. Der Header (server._CSP) gilt zusaetzlich. worker-src, weil der
    Service Worker sonst unter script-src fiele.

    Folge fuer die Oberflaeche: keine onclick=/onerror=-Attribute im Markup."""
    hashes = []
    for block in re.findall(rb"<script>(.*?)</script>", html, re.S):
        digest = base64.b64encode(hashlib.sha256(block).digest()).decode("ascii")
        hashes.append(f"'sha256-{digest}'")
    return ('<meta http-equiv="Content-Security-Policy" content="'
            f"script-src {' '.join(hashes)}; worker-src 'self'\">")


def _version_marker() -> str:
    return f'<meta name="tracktab-version" content="{__version__}">'
