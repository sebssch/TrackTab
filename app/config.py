"""
Konfigurations-Loader und Pfad-Aufloesung.

Die Konfiguration hat drei Ebenen, jede ueberschreibt die vorherige:
  1. Defaults im Code
  2. config.yaml       — dokumentierte Vorgabe samt Kalibrier-Messwerten
  3. config.local.yaml — was ueber die Einstellungen im Browser geaendert wird

Dadurch bleibt config.yaml mit allen Kommentaren unangetastet, auch wenn im
UI an den Parametern gedreht wird.

Pfade haengen davon ab, wie das Tool laeuft: aus dem Quellbaum heraus liegt
alles im Projektordner, als gepackte App darf nicht ins Bundle geschrieben
werden — dann landen Daten und Konfiguration unter Application Support.
"""
from __future__ import annotations

import ctypes
import errno
import fcntl
import os
import shutil
import sys
import threading
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).parent.parent
APP_NAME = "TrackTab"
# Eigener Datenordner fuer ein .app-Bundle, das noch nicht nach /Applications
# verschoben wurde (z.B. dist/TrackTab.app aus build_app.sh, direkt geoeffnet
# zum Testen) -- sonst wuerden Scans/Tag-Aenderungen/Bitrate-Korrekturen einer
# Testversion die echte Bibliotheksdatenbank der installierten App treffen.
# Beide Varianten bleiben dasselbe Bundle (gleiche bundle_identifier, siehe
# tracktab.spec), nur der beschreibbare Ort unterscheidet sich.
_BUILD_APP_NAME = "TrackTab-Build"
_OLD_APP_NAMES = ("TrackLab", "Audio Quality Check", "MP3 Quality Check")

# Dateiendungen, die "extensions" annehmen darf (settings.validate()) und die
# der Server ueberhaupt ausliefert (server._get_audio()). Bewusst eine feste
# Liste an einer einzigen Stelle: die Autorisierung von Dateizugriffen haengt
# daran, dass eine Datei in der Datenbank steht -- und welche Dateien dorthin
# gelangen, entscheidet allein diese Liste zusammen mit library_paths. Waere
# sie frei waehlbar, liesse sich ueber "extensions" plus einem Scan jede
# beliebige Datei des Benutzerkontos einlesbar machen.
AUDIO_EXTENSIONS = frozenset({
    ".mp3", ".m4a", ".mp4", ".aac", ".flac", ".wav", ".aif", ".aiff",
    ".ogg", ".oga", ".opus", ".wma", ".alac", ".aifc",
})


def allowed_extensions(cfg: dict) -> list[str]:
    """
    Die in den Einstellungen hinterlegten Endungen ("extensions"), klein,
    mit Punkt und auf AUDIO_EXTENSIONS beschraenkt -- in Reihenfolge der
    Einstellung, ohne Doppelte. Dieselbe Menge, die der Scan aufnimmt; die
    Dateiauswahl der Einzelpruefung ("Datei oeffnen") und Drag & Drop
    lassen ebenfalls nur diese zu.
    """
    out: list[str] = []
    for e in cfg.get("extensions") or []:
        e = str(e).strip().lower()
        if e and not e.startswith("."):
            e = "." + e
        if e in AUDIO_EXTENSIONS and e not in out:
            out.append(e)
    return out


# ── Umgebung ──────────────────────────────────────────────────────────────

def is_frozen() -> bool:
    """Laeuft der Code aus einem PyInstaller-Bundle?"""
    return bool(getattr(sys, "frozen", False))


def bundle_dir() -> Path:
    """Nur-lesbare Ressourcen: Weboberflaeche, Standard-Config, vendor/."""
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS", PROJECT_ROOT))
    return PROJECT_ROOT


def is_installed_location() -> bool:
    """Laeuft dieses Bundle aus /Applications (oder ~/Applications)?

    Nur im gepackten Betrieb aussagekraeftig -- im Quellbaum zeigt
    sys.executable auf den venv-Python, nicht auf ein .app-Bundle.
    """
    try:
        exe = Path(sys.executable).resolve()
    except OSError:
        return True
    installed_roots = (Path("/Applications"), Path.home() / "Applications")
    return any(root in exe.parents for root in installed_roots)


# Nur fuer Entwicklerbefehle (cli.py, z. B. autocue-train): mit den Daten einer anderen
# Instanz arbeiten, etwa der installierten App. Die App selbst setzt das nie.
_BASE_OVERRIDE: Path | None = None


def use_base_dir(path) -> None:
    """Datenordner dieses Prozesses umstellen (None = wieder der eigene) und die
    Konfiguration neu laden: DB, config.local.yaml und Rekordbox-Pfad kommen danach
    aus diesem Ordner."""
    global _BASE_OVERRIDE
    _BASE_OVERRIDE = Path(path).expanduser().resolve() if path is not None else None
    load.cache_clear()


def base_dir() -> Path:
    """Beschreibbarer Ort fuer Datenbank, Reports und lokale Konfiguration."""
    if _BASE_OVERRIDE is not None:
        return _BASE_OVERRIDE
    if is_frozen():
        installed = is_installed_location()
        name = APP_NAME if installed else _BUILD_APP_NAME
        target = Path.home() / "Library" / "Application Support" / name
        if not target.exists():
            # Umbenennung: die Daten unter dem alten Namen weiterverwenden statt
            # mit leerer Datenbank neu anzufangen. Gilt nur fuer die installierte
            # App -- eine Build-Kopie startet immer mit einer leeren Datenbank.
            for old_name in (_OLD_APP_NAMES if installed else ()):
                old = Path.home() / "Library" / "Application Support" / old_name
                if old.is_dir():
                    old.rename(target)
                    break
        target.mkdir(parents=True, exist_ok=True)
        return target
    return PROJECT_ROOT


def vendor_dir() -> Path:
    return bundle_dir() / "vendor"


def webui_dir() -> Path:
    return bundle_dir() / "app" / "webui"


def default_daw_template_path() -> Path:
    """Mitgelieferte Ableton-Vorlage (siehe app/ableton.py), nur lesend."""
    return bundle_dir() / "resources" / "ableton_template.als"


def config_path() -> Path:
    """Die dokumentierte config.yaml — im App-Betrieb einmalig herauskopiert."""
    target = base_dir() / "config.yaml"
    if is_frozen() and not target.exists():
        source = bundle_dir() / "config.yaml"
        if source.exists():
            shutil.copyfile(source, target)
    return target


def local_config_path() -> Path:
    """Vom Einstellungs-Dialog geschriebene Ebene."""
    return base_dir() / "config.local.yaml"


@contextmanager
def atomic_open(path, encoding: str | None = "utf-8", newline: str | None = None,
                fsync: bool = True):
    """Wie open(pfad, "w"), aber die Datei erscheint erst als Ganzes.
    encoding=None schreibt Bytes statt Text.

    Verlaesst der with-Block mit einer Ausnahme, bleibt die bisherige Datei
    unveraendert stehen.

    Schreibt eine Datei so, dass nie ein halber Stand liegen bleibt.

    Erst in eine Nachbardatei, dann per os.replace() an die Stelle der alten
    -- der Tausch ist auf demselben Dateisystem ein einziger Schritt. Ein
    direktes open(pfad, "w") leert die Datei dagegen sofort; bricht der
    Prozess danach ab (Absturz, Sofort beenden, Stromausfall), bleibt sie
    leer oder halb geschrieben zurueck. Bei config.local.yaml hiess das: alle
    Einstellungen, Spaltenansichten und Merklisten weg.

    fsync=False fuer grosse, jederzeit neu erzeugbare Dateien (der gebackene
    Report): dort zaehlt nur, dass kein Leser einen halben Stand sieht.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}-{threading.get_ident()}.tmp")
    try:
        with open(tmp, "w" if encoding else "wb", encoding=encoding, newline=newline) as fh:
            yield fh
            if fsync:
                fh.flush()
                os.fsync(fh.fileno())
        os.replace(tmp, path)
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass


def atomic_write_text(path, text: str, encoding: str = "utf-8",
                      fsync: bool = True) -> None:
    """Ganzen Text atomar schreiben, siehe atomic_open()."""
    with atomic_open(path, encoding=encoding, fsync=fsync) as fh:
        fh.write(text)


# Bei diesen Fehlern sind die Daten nicht angekommen. Alles andere heisst nur, dass das
# Laufwerk die Anforderung nicht kennt (Netzlaufwerk).
_WRITE_ERRORS = {errno.EIO, errno.ENXIO, errno.ENODEV, errno.ENOSPC, errno.EROFS, errno.ENOENT}


def fsync_file(path) -> None:
    """Eine fertig geschriebene Datei bis auf den Datentraeger bringen. os.fsync() reicht
    auf macOS nicht: die Daten duerfen danach noch im Speicher der Platte liegen."""
    fd = os.open(path, os.O_RDONLY)
    try:
        try:
            fcntl.fcntl(fd, fcntl.F_FULLFSYNC)
        except OSError as exc:
            if exc.errno in _WRITE_ERRORS:
                raise
            os.fsync(fd)
    except OSError as exc:
        if exc.errno in _WRITE_ERRORS:
            raise
    finally:
        os.close(fd)


def flush_volume(path) -> None:
    """Alles, was auf dem Laufwerk von 'path' noch aussteht, auf den Datentraeger bringen
    und darauf warten. Einmal statt fsync_file() je Datei, wenn viele geschrieben wurden."""
    try:
        sync = ctypes.CDLL(None).sync_volume_np
    except AttributeError:
        os.sync()
        return
    sync.argtypes, sync.restype = [ctypes.c_char_p, ctypes.c_int], ctypes.c_int
    code = sync(os.fsencode(str(path)), 1 | 2)      # SYNC_VOLUME_FULLSYNC | SYNC_VOLUME_WAIT
    if code in _WRITE_ERRORS:                       # liefert den Fehler selbst, nicht -1
        raise OSError(code, os.strerror(code), str(path))


def resolve(path_value: str) -> Path:
    """Relative Pfade beziehen sich auf base_dir(), ~ wird expandiert."""
    p = Path(os.path.expanduser(str(path_value)))
    return p if p.is_absolute() else base_dir() / p


# ── Defaults ──────────────────────────────────────────────────────────────


def _autocue_slot_defaults() -> dict:
    # Spaeter Import: app.autocue importiert seinerseits app.config.
    from .autocue.slots import defaults
    return defaults()

def standard_replace_rules() -> list[dict]:
    """Mitgelieferte Ersetzungsregeln, sonst wie jede eigene (aenderbar, abschaltbar,
    loeschbar). Feste Kennungen: an ihnen haengen Anzeigename (i18n "rule.<id>", solange
    der Nutzer keinen eigenen Titel "name" vergibt),
    Ignorierungen und "Standardregeln wiederherstellen". Reihenfolge zaehlt: "__" vor "_"."""
    text = ["title", "artist", "album", "album_artist", "composer"]

    def rule(rid: str, terms: str, replace: str, fields: list[str], bracket: bool = False) -> dict:
        return {"id": rid, "name": "", "on": True, "terms": terms, "fields": fields, "replace": replace,
                "case": False, "accents": False, "bracket": bracket}
    return [
        rule("std_promo", "promo, promo only, free dl, beatport, traxsource, junodownload, "
                          "juno download, bandcamp, soundcloud, zippyshare", "",
             [*text, "comment"], True),
        rule("std_video", "official, video, music video, audio, lyric, lyrics, visualizer, "
                          "visualiser, clip, premiere, hd, hq, 4k, 1080p, 720p, download, dl, "
                          "free download, free dl, out now", "", list(text), True),
        rule("std_underscore2", "____, ___, __", " - ", list(text)),
        rule("std_underscore", "_", " ", list(text)),
    ]


def defaults() -> dict:
    return {
        "version": "1.0",
        "library_paths": ["~/Music/Music"],
        "extensions": [".mp3", ".aif", ".aiff"],
        "exclude_dirs": [".git"],
        "min_duration_s": 30.0,
        # Datei-Beobachter (app/fswatch.py, app/newfiles.py): neue Dateien in
        # den Bibliotheksordnern ueber macOS' FSEvents erkennen, ohne Scan.
        "watch_library": True,

        # Beim Bibliothek-Scan automatisch das in Music.app hinterlegte
        # Cover uebernehmen, wenn eine neue Datei noch keins hat (und bei
        # jedem Scan pruefen, ob ein nur im DB-Cache gehaltenes Cover sich
        # in Music.app geaendert hat) -- siehe app/coverfill.py. Loest NICHT
        # beim Import ueber die Einzelpruefung aus.
        "cover_auto_fill": True,

        # Version, deren Update-Hinweis beim Start nicht mehr erscheint
        # (Haken "Diese Version ignorieren"); wird vom Server geschrieben,
        # kein Eintrag in settings.GROUPS. Leer = nichts ignoriert.
        "update_ignore_version": "",

        # Beim App-Start einmal bei GitHub nach einer neueren Version fragen
        # (lookup.check_update(), Ergebnis haelt der Server 24 h vor). Aus =
        # nur noch der Link "Auf Updates pruefen" in den Einstellungen.
        "update_check_on_start": True,

        # Browser fuer die Web-UI (Programmpfad, siehe settings.py
        # external_browser). Leer = Systemstandard-Browser.
        "external_browser": "/Applications/Safari.app",

        # Muster fuer "Dateien automatisch umbenennen" in der Einzelpruefung
        # (siehe app/rename.py). Unterstrich trennt die Kategorien,
        # Bindestrich Woerter innerhalb einer Kategorie; ein Platzhalter ohne
        # Wert laesst seine Kategorie ersatzlos entfallen -- bei
        # verlustfreien Formaten also z.B. {bitrate}. Umbenannt werden nur
        # Dateien AUSSERHALB der library_paths oben.
        "rename_pattern": "{artist}_{title}_{bpm}_{key}_{bitrate}_{year}",
        # Zielformate, die der Dialog "Format konvertieren" anbietet
        # (convert.TARGETS), mindestens eines.
        "convert_mp3_320": True,
        "convert_aac_256": True,
        "convert_aiff": True,
        "convert_wav": True,
        "convert_flac": True,
        "convert_alac": False,
        # Feste Titel-Pruefungen (Auffaelligkeiten, app/taganomaly.py): was sich nicht
        # als Ersetzungsregel schreiben laesst (standard_replace_rules()). tagclean_*
        # ist sicher automatisch behebbar, tagwatch_* meldet nur.
        "tagclean_web": True,
        "tagclean_spaces": True,
        "tagwatch_trackno": True,
        "tagwatch_remix": True,
        "tagwatch_case": False,
        "tagwatch_quotes": False,
        # Wortlisten und Ziel-Schreibweisen dazu.
        "tagclean_web_tlds": ["com", "net", "org", "info", "biz", "ru", "ws",
                               "cc", "to", "tv", "fm", "me", "us", "de", "eu",
                               "io", "xyz", "club", "top", "site", "co.uk",
                               "pw", "sx", "ac", "nu", "vc"],
        "tagwatch_remix_words": ["remix", "mix", "edit", "bootleg", "rework",
                                  "vip", "dub", "version"],
        "tagwatch_remix_style": "round",         # round | square | dash
        "tagwatch_case_style": "title",          # title | sentence | upper | lower
        "tagwatch_quotes_style": "straight",     # straight | typographic

        "max_analysis_s": 420,
        "skip_head_pct": 0.03,
        "skip_tail_pct": 0.03,

        "fft_size": 8192,
        "block_percentile": 95,
        "gate_rms_percentile": 55,
        "gate_abs_dbfs": -45.0,
        "min_gated_blocks": 8,
        "ref_band_hz": [1000, 6000],
        "noise_band_rel": 0.97,
        "smooth_hz": 200.0,
        "search_floor_hz": 9000.0,
        "cliff_span_hz": 1000.0,
        "cliff_min_db": 15.0,
        "steep_brickwall_db": 25.0,
        # Plateau-Pruefung: das Band ueber einer Kante muss sich um mindestens
        # diesen Anteil der Kantenhoehe vom Pegel darunter absetzen, sonst
        # ist es eine Luecke statt eines Tiefpasses (siehe spectral.py).
        "plateau_min_ratio": 0.8,
        "plateau_ceiling_hz": 22000.0,
        # Kantensuche je Zeitabschnitt (Stabilitaet, zusammengesetzte Quellen)
        "edge_segment_s": 20.0,
        "edge_min_segments": 4,
        "edge_presence_high": 0.8,
        "edge_presence_low": 0.5,
        "edge_cluster_hz": 300.0,
        "edge_mixed_min_hz": 1000.0,

        "cutoff_classes": {
            "mp3": [
                {"min_khz": 19.85, "kbps": 320},
                {"min_khz": 19.20, "kbps": 256},
                {"min_khz": 17.80, "kbps": 192},
                {"min_khz": 15.50, "kbps": 128},
                {"min_khz": 0.0, "kbps": 64},
            ],
            # An Apples Encoder gemessen (Herleitung in config.yaml).
            "aac": [
                {"min_khz": 19.80, "kbps": 256},
                {"min_khz": 19.25, "kbps": 192},
                {"min_khz": 16.60, "kbps": 128},
                {"min_khz": 0.0, "kbps": 96},
            ],
        },
        "verdict_suspect_steps": 1,
        "verdict_fake_steps": 2,
        "lame_lowpass_tolerance_khz": 1.0,

        # --- Verlustfreie Formate (ALAC/FLAC/WAV/AIFF) ---
        # Keine deklarierte Bitrate vorhanden -> Verdikt allein ueber die
        # Kantenposition, nicht ueber einen Bitratenvergleich.
        "lossless_suspect_khz": 19.0,
        "lossless_fake_khz": 17.5,
        # Eigene (niedrigere) Flankenhoehe statt steep_brickwall_db: 16-Bit-
        # PCM quantisiert nahezu stille Bloecke oberhalb des Cutoffs grob,
        # was den messbaren Rauschboden dort anhebt und die Flanke gegenueber
        # einer direkt dekodierten MP3 verflacht (an echtem Material
        # gemessen: ~13-16 dB statt >50 dB). Mit ./run.command calibrate
        # nachjustieren.
        "lossless_min_steepness_db": 10.0,
        # Stabile Kante unterhalb davon im OK-Bereich -> Hinweis "aus einer
        # verlustbehafteten Quelle exportiert" (LAME 320 = 20,2 kHz).
        "lossless_source_max_khz": 21.0,

        # --- Lautheit (EBU R128 / ITU-R BS.1770 ueber ffmpeg 'loudnorm') ---
        # Reiner Hinweis, kein Verdikt: anders als der Encoder-Tiefpass hat
        # Lautheit keine "richtige" Zielgroesse, sie haengt von Genre und
        # Erscheinungsjahr ab. loudness_ref_low/high_lufs spannen ein
        # DJ/Club-Referenzband auf (typisch fuer heutige Club-Masters), keine
        # Qualitaetsgrenze. loudness_clip_dbtp ist die einzige Ausnahme:
        # Intersample-Clipping ist immer ein technischer Fehler.
        "loudness_ref_low_lufs": -9.0,
        "loudness_ref_high_lufs": -6.0,
        "loudness_clip_dbtp": -1.0,

        "db_path": "data/quality.db",
        "report_path": "data/tracktab.html",
        "csv_path": "data/tracktab.csv",
        "m3u_path": "data/verdaechtig.m3u8",
        # Jahres-/Monats-Statistik aus audit_log.py + der events-Tabelle
        # (siehe app/stats.py), lazy neu gebaut wenn eine der Quellen sich
        # geaendert hat. Rein abgeleitet, jederzeit loeschbar.
        "stats_path": "data/stats.json",
        "spectrum_points": 160,

        # Automatisches Backup (siehe backup.py): es bleiben die juengsten
        # backup_keep und zusaetzlich je das letzte Backup der juengsten
        # backup_keep_days Tage mit Backup -- sonst belegten mehrere Sitzungen
        # am selben Tag alle Plaetze und es gaebe keinen aelteren Stand mehr.
        # Dieselben Zahlen gelten fuer die Sicherungen von Rekordbox' master.db
        # (rekordbox._backup_master_db()): hoechstens 5 Dateien je Datenbank.
        "backup_path": "backup",
        "backup_keep": 3,
        "backup_keep_days": 3,

        # Komplettes Backup (fullbackup.py), zusaetzlich zu den lokalen Sicherungen:
        # Liste von Plaenen {id, name, folder, interval, weekday, time, keep, rekordbox, music, training},
        # interval: off | daily | weekly | biweekly | monthly, weekday: 0 = Montag, -1 = egal,
        # time: fruehestens ab "HH:MM", "" = egal. Geschrieben nur ueber
        # settings.save_backup_plan(); der Ordner kommt nur aus der nativen Auswahl.
        "fullbackup_plans": [],

        # Taegliches Aenderungsprotokoll (siehe audit_log.py) -- eine Datei
        # pro Kalendertag (JSON Lines), wird nicht automatisch geloescht.
        "logs_path": "logs",

        "workers": 0,

        # Leer = iZotope RX wird automatisch gesucht
        "external_editor": "",
        # Leer = Mixed In Key wird automatisch gesucht (/Applications)
        "external_mik": "",
        # Kein Auto-detect wie bei Editor/MIK (Music.app ist auf jedem Mac
        # vorhanden, es gaebe also immer einen Treffer) -- die Auswahl hier
        # ist deshalb ein bewusster Opt-in, kein Pfad zum Starten des
        # Programms (AppleScript spricht intern immer "Music" an, siehe
        # media.MUSIC_APP). Leer = die gesamte Music.app-Integration bleibt
        # aus: Baum, "In Music"-Knopf, Bibliothek-Import, "Music.app
        # abgleichen", Cover-Autofill (app/coverfill.py).
        "external_music": "",
        # Leer = neueste installierte Rekordbox-Version wird automatisch
        # gesucht -- bei mehreren installierten Versionen (z.B. "rekordbox 6"
        # und "rekordbox 7") legt dieser Pfad auch fest, welche fuer den
        # Bibliothekszugriff (master.db) verwendet wird
        "external_rekordbox": "",
        # Prueft beim Hinzufuegen zu einer Rekordbox-Playlist den bereits
        # beim Scan gemessenen Cutoff jedes Tracks gegen rekordbox_min_cutoff_khz
        # -- unabhaengig von Verdikt oder manueller "corrected"-Markierung.
        "rekordbox_quality_check": True,
        # Schwelle in kHz; Tracks darunter (oder ohne verwertbaren Messwert)
        # loesen vor dem Hinzufuegen eine Warnung aus.
        "rekordbox_min_cutoff_khz": 19.0,
        # Welcher Rekordbox-Analysedaten-Stil fuer die Player-Waveform genutzt
        # wird, wenn der Track dort analysiert ist ("rgb" oder "3band") --
        # sonst automatisch die graue Standard-Waveform.
        "waveform_style": "rgb",
        "dj_waveform_source": "fallback",
        "dj_waveform_style": "rgb",
        "dj_waveform_surface": "dark",
        "dj_metronome_sound": "beep",
        "dj_vocals_source": "rekordbox",
        # Beim Hinzufuegen zu einer Rekordbox-Playlist erkannte Stimmungen
        # und eigene Tags als Rekordbox-"My Tag" setzen -- in der My-Tag-
        # Spalte rekordbox_mytag_category (muss in Rekordbox existieren,
        # Rekordbox hat vier feste Spalten, die sich nur umbenennen lassen).
        "rekordbox_mytags": False,
        "rekordbox_mytag_category": "TrackTab",
        # DAW fuer "In DAW oeffnen" (Logic, Ableton, ...) -- anders als
        # Editor/MIK/Rekordbox keine automatische Suche (kein einheitlicher
        # Name zum Erraten). Leer = der Knopf bleibt komplett ausgeblendet
        # statt wie bei den anderen Programmen ausgegraut zu erscheinen.
        "external_daw": "",
        # Ableton-Vorlagenprojekt (.als) fuer "In DAW oeffnen" -- siehe
        # app/ableton.py. Nur relevant, wenn external_daw auf Ableton zeigt;
        # leer = Ableton bekommt wie jede andere DAW nur die Audiodatei
        # per open -a (importiert dann NICHT in ein offenes Set).
        "external_daw_template": "",

        "shops": [
            {"id": "beatport", "name": "Beatport",
             "url": "https://www.beatport.com/search?q={q}",
             "color": "#01FF95", "enabled": True},
            {"id": "soundcloud", "name": "SoundCloud",
             "url": "https://soundcloud.com/search?q={q}",
             "color": "#FF5500", "enabled": True},
            {"id": "djcity", "name": "DJ City",
             "url": "https://www.djcity.com/search?q={q}",
             "color": "#E4002B", "enabled": True},
            {"id": "zipdj", "name": "Zip DJ",
             "url": "https://www.zipdj.com/app/search?q={q}",
             "color": "#00A651", "enabled": True},
            # id "itunes" ist reserviert: shopLinks() (app.js) erkennt diesen
            # Eintrag an der id und ersetzt den einfachen Link bei
            # ausgewaehlter Music App (external_music) durch die smarte
            # Preis-/Fund-Suche samt itmss:-Deep-Link (siehe media.py:
            # open_itunes_store()). Die URL hier ist die Web-Fallback-Seite
            # ohne Server/Music App -- music.apple.com, nicht die rohe
            # itunes.apple.com/search-JSON-API.
            {"id": "itunes", "name": "iTunes Store",
             "url": "https://music.apple.com/search?term={q}",
             "color": "#fc3c44", "enabled": True},
            {"id": "youtube", "name": "YouTube",
             "url": "https://www.youtube.com/results?search_query={q}",
             "color": "#FF0000", "enabled": True},
        ],

        # Reihenfolge der ausblendbaren Tabellenspalten (Web-UI, per Drag
        # sortierbar), je Ansicht (Bearbeiten/Player, siehe Layout-Umschalter)
        # getrennt. Leer = Vorgabe-Reihenfolge aus OPTIONAL_COLUMNS in app.js.
        # Seit den festen Spaltenansichten (cv_std_edit/cv_std_player, siehe
        # settings.migrate_standard_column_views()) nur noch Quelle der
        # einmaligen Uebernahme und Rueckfall des Clients ohne Server.
        "column_order": {"edit": [], "player": []},

        # Ausgeblendete Tabellenspalten (Web-UI, Spalten-Menue), ebenfalls je
        # Ansicht getrennt. Server-seitig statt localStorage, damit die Auswahl
        # auch einen Neustart uebersteht -- localStorage haengt am Port/Origin,
        # der beim Bundle nach einem Neustart wechseln kann (siehe _free_port()
        # in desktop.py).
        "hidden_columns": {"edit": [], "player": []},

        # Spaltenbreiten (Web-UI, Ziehgriff am Spaltenkopf), je Ansicht
        # getrennt wie column_order/hidden_columns. Lag frueher nur in
        # localStorage -- seit es gespeicherte Spaltenansichten gibt (siehe
        # column_views), gehoeren auch die Breiten der Standard-Spalten
        # dorthin, wo sie einen Neustart und einen Portwechsel ueberleben.
        "column_widths": {"edit": {}, "player": {}},

        # Gespeicherte Spaltenansichten ("Templates"): benannte Zusammen-
        # stellungen aus Reihenfolge, Sichtbarkeit und Breite, im
        # Spalten-Menue der Web-UI angelegt. Je Eintrag
        # {id, name, order: [], hidden: [], widths: {}}. Bewusst NICHT je
        # Ansicht (Bearbeiten/Player) getrennt -- eine Spaltenansicht ist nur
        # ein Satz Spalten und laesst sich in beiden Ansichten zuweisen.
        "column_views": [],

        # Eigene Energiekurven des Playlist-Generators ("Verlauf" -> Kurve
        # speichern). Je Eintrag {id, name, points: [Energie je Slot]} --
        # die Punkte werden beim Anwenden auf die Slotzahl des jeweiligen
        # Generators umgerechnet (generator.js, genPresetValue()).
        "generator_curves": [],

        # Gespeicherte Ersetzungsregeln (Suchen & Ersetzen, Einstellungen ->
        # Titel bereinigen -> Ersetzungsregeln). Je Eintrag {id, name, on, terms,
        # fields, replace, case, accents, bracket}; name = Titel, darf leer sein. Die Treffer-Logik steht nur in app.js
        # (replaceInValue()). Aktive Regeln melden Abweichungen als
        # Auffaelligkeit und liefern Vorschlaege im Tags-Dialog.
        # Vorgabe sind die Standardregeln; sobald der Nutzer Regeln speichert,
        # steht die ganze Liste in config.local.yaml.
        "replace_rules": standard_replace_rules(),

        # Frueher: globale Standard-Spaltenansicht fuer Bearbeiten UND Player.
        # Wird nicht mehr gesetzt -- settings.migrate_column_view_default()
        # kopiert einen alten Wert einmalig nach "Standard – Bearbeiten"
        # (column_order/hidden_columns/column_widths["edit"]) und leert ihn.
        "column_view_default": "",

        # Frueher: Spaltenansicht fuer alle Apple-Music-Playlisten. Wird nicht
        # mehr gesetzt -- settings.migrate_standard_column_views() macht daraus
        # einmalig eine Zuordnung der Music-Wurzel (root:music), die sich wie
        # jede Ordner-Zuordnung nach unten vererbt.
        "column_view_music_default": "",

        # Standard-Spaltenansicht je Layout (Id aus column_views): gilt fuer jede
        # Liste ohne (geerbte) Zuordnung. Leer = die feste Ansicht des Layouts
        # (cv_std_edit/cv_std_player, siehe settings.STD_*_VIEW).
        "column_view_edit": "",
        "column_view_player": "",

        # Spaltenansicht der Einzelpruefungen (Id aus column_views). Leer = die
        # feste Ansicht "Einzelpruefung" (cv_std_drop, settings.STD_DROP_VIEW).
        # Jede Anpassung im Spalten-Menue der Einzelpruefung aendert die
        # gewaehlte Ansicht selbst. drop_column_* weiter unten sind nur noch
        # Quelle der einmaligen Uebernahme und Rueckfall ohne Server.
        "column_view_drop": "",

        # Welche Spaltenansicht welche Liste bzw. welcher Ordner bekommt:
        # {schluessel: column_view_id}. Listen: Kennung aus VIEWS in app.js
        # ("all", "pl:<id>", "sm:<id>", "mu:<id>", "rb:<id>", ...), Ordner:
        # "fd:<id>" bzw. "mu:<id>"/"rb:<id>", Wurzeln: "root:tracktab",
        # "root:music", "root:rekordbox". Eine Zuordnung vererbt sich nach
        # unten (resolveColumnView() in app.js); ohne Treffer gilt die feste
        # Ansicht des Layouts (cv_std_edit/cv_std_player, settings.py).
        "column_view_assign": {},

        # Spaltenkonfiguration der Einzelprueflungen (Web-UI, eigener
        # "Spalten"-Knopf in den Einzelprueflungen), UNABHAENGIG von
        # column_order/hidden_columns/column_widths der Haupttabelle -- flach,
        # kein Bearbeiten/Player-Split, da die Einzelprueflungen
        # layoutunabhaengig sind (siehe CLAUDE.md, Abschnitt Report & Web-UI).
        "drop_column_order": [],
        "drop_hidden_columns": [],
        "drop_column_widths": {},

        # Haelt die Filterleiste (Listen, Status, Suche, Sammelaktionen) beim
        # Scrollen am oberen Fensterrand fest. Aus, weil die Leiste je nach
        # Fensterbreite mehrere Zeilen hoch wird und dann viel Platz kostet.
        "pin_filter_bar": False,

        # Laedt beim Erreichen des Listenendes automatisch weitere Treffer
        # nach, statt dass "weitere N laden" von Hand angeklickt werden muss.
        "infinite_scroll": False,

        # Schriftgroesse der gesamten Oberflaeche (klein/mittel/gross) --
        # skaliert per CSS zoom in app.js, siehe applyFontSize().
        "font_size": "mittel",

        # Farbschema: auto (folgt dem System), light, dark. Siehe
        # applyTheme() in app.js -- setzt/entfernt data-theme auf <html>,
        # die eigentlichen Farben stehen als CSS-Variablen in app.css.
        "theme": "auto",

        # Akzentfarbe der Oberflaeche (aktive Knoepfe, Player-Fortschritt,
        # ausgewaehlte Chips, ...). Eine von 8 festen Vorgabefarben statt
        # freiem Farbwaehler -- garantiert Kontrast in Hell/Dunkel ohne
        # Theme-Wissen im Einstellungen-Dialog, gleiches Prinzip wie die
        # Playlist-Farben (fl1..fl12, siehe db.py). "blue" entspricht
        # der bisherigen, fest verdrahteten Farbe -- unveraendertes Aussehen
        # ohne diese Einstellung anzufassen. Siehe applyAccentColor() in
        # app.js -- setzt data-accent auf <html>, die Farben selbst stehen
        # als CSS-Variablen (--dc-*) in app.css.
        "accent_color": "blue",

        # Schreibweise der Tonart: camelot ("8A"), openkey ("1m") oder notes
        # ("Am"). Intern steht sie immer als Camelot in der DB; die Einstellung
        # bestimmt Anzeige, den in Dateien geschriebenen Wert (Tag "Initial
        # Key") und den Wert beim Uebertrag nach Rekordbox. Siehe
        # tags.format_key() und app.js::keyLabel().
        "key_notation": "camelot",

        # Analysen: BPM/Tonart (libsonare, app/bpmkey.py) und Genre/Stimmung/
        # Energie (onnxruntime, app/genremood.py) -- eine gemeinsame
        # Einstellungsgruppe. Die Tonart steht in Feld UND Kommentar in der
        # Schreibweise von key_notation.
        # Was gemessen wird (je Teilanalyse einzeln): BPM und Tonart sind zwei
        # getrennte libsonare-Aufrufe (abgeschaltet = wirklich uebersprungen),
        # Genre/Stimmung+Energie teilen sich einen Modelllauf (abgeschaltet =
        # Ergebnis wird nicht uebernommen).
        "measure_bpm": True,
        "measure_key": True,
        "measure_genre": True,
        "measure_mood": True,
        # Neue Einzelpruefungs-Dateien automatisch messen (je Teilanalyse):
        "bpm_auto_drops": True,
        "key_auto_drops": True,
        "genre_auto_drops": False,
        "mood_auto_drops": False,
        # Laengere Dateien (DJ-Mixe) werden nicht analysiert, Minuten (beide):
        "bpmkey_max_minutes": 10,
        # Erkannte Tonart in das Tonart-Feld schreiben: yes (immer, ueberschreibt)
        # | if_empty (nur wenn dort noch keine Tonart steht) | no.
        # Vorgabe if_empty (Nutzervorgabe): vorhandene Werte, etwa aus Mixed In Key, bleiben.
        "bpmkey_write_key": "if_empty",
        # Dasselbe fuer die BPM im BPM-Feld.
        "bpmkey_write_bpm": "if_empty",
        # Kommentar-Feld nach Muster (commentfield.py), leer = TrackTab schreibt keinen
        # Kommentar. Platzhalter: commentfield.PLACEHOLDERS.
        "comment_pattern": "",
        # Weicht ein vorhandener Wert ab: keep (behalten, nur Fehlendes ergaenzen) |
        # update (aus den Tag-Feldern aktualisieren).
        "comment_mode": "keep",
        # Nach einer Analyse bzw. beim Scan automatisch schreiben, sonst nur auf Klick.
        "comment_auto": True,
        # Kommentare, die als Markierung gelten, und Genres ohne Eintrag.
        "comment_markers": ["---", "---MIXTAPE"],
        "comment_skip_genres": ["Mixtape"],
        # Genre-Vorschlaege unter dieser Wahrscheinlichkeit (Prozent) ausblenden:
        "genremood_min_percent": 5,
        # Beatgrid der Phrasen-Analyse: auto | normal | flex (siehe beatgrid.py).
        "phrase_grid_mode": "auto",
        # Woher Beatgrid und Phrasen kommen: fallback (Rekordbox, sonst TrackTab)
        # | rekordbox | tracktab.
        "beatgrid_source": "fallback",
        # Auto Cue (app/autocue/, eigene Modelle in models/autocue-library/): Phrasen als
        # Hinweis, Memory-Budget (Rekordbox: max. 10), Konfidenz-Schwellen je Rolle
        # (an den Modellen kalibriert, Vorgaben aus dem Autocue-Projekt) und die
        # Slot-Belegung (autocue/slots.py, Einstellungsseite "Auto Cue").
        "autocue_use_phrases": True,
        # Konfidenz je Rolle als Stufe (autocue/slots.py: CONFIDENCE_LEVELS), "normal" =
        # an den Modellen kalibrierter Wert. Alte Zahlen uebernimmt _migrate_autocue_conf().
        "autocue_conf_default": "normal",
        "autocue_conf_intro_1": "normal",
        "autocue_conf_break1": "normal",
        "autocue_conf_drop1": "normal",
        "autocue_conf_break2": "normal",
        "autocue_conf_drop2": "normal",
        "autocue_conf_outro_start": "normal",
        "autocue_slots": _autocue_slot_defaults(),
        # Geltendes Modell: die id eines Eintrags der Modellbibliothek
        # (autocue/library.py), leer = keins. Nur ueber die Einstellungsseite.
        "autocue_model": "",
        # Stimmungen als Mood-Tag schreiben (TXXX:MOOD / MOOD): no | tag.
        "genremood_write_mood": "no",

        # Stem-Trennung (Demucs/onnxruntime, app/stems.py): Acapella und
        # Instrumental aus einem Track. Titel-Zusatz und Genre der neuen Datei;
        # alle anderen Tags, das Cover und der Dateiname (rename_pattern) kommen
        # vom Haupttrack. Laengere Dateien (DJ-Mixe) werden nicht getrennt.
        "stems_title_acapella": "(Acapella)",
        "stems_title_instrumental": "(Instrumental)",
        "stems_genre_acapella": "Acapella",
        "stems_genre_instrumental": "Instrumental",
        "stems_max_minutes": 15,
        # Stem in Rekordbox anlegen (nur wenn der Haupttrack dort steht und
        # Haupttrack und Stem dasselbe Format haben, siehe
        # stemjob.rekordbox_compatible()): off | no_cues | cues.
        "stems_rekordbox": "cues",

        # Oberflaechen-Sprache: auto (folgt navigator.language im Browser)
        # oder ein fester Sprachcode. de/en uebersetzt (siehe app/webui/
        # i18n/de.js, en.js) -- resolveLang() in app.js faellt auf "de"
        # zurueck, wenn die Browsersprache nicht vorliegt.
        "ui_language": "auto",

        # Tastaturlayout fuer die Kuerzel der DJ-Ansicht: auto (aus der
        # Sprache abgeleitet) | qwertz | qwerty | azerty.
        "keyboard_layout": "auto",

        # Toleranz fuer Tippfehler in der Suche: 0 = aus (nur exakte Treffer),
        # 1 = sehr tolerant. Wirkt wortweise, siehe fuzzyIncludes() in app.js.
        "search_typo_tolerance": 0.8,

        # Mindestanzahl getippter Zeichen, bevor die Werte-Autovervollstaendigung
        # eines /Parameters (z.B. "/Genre ho...") Vorschlaege zeigt. Gilt NICHT
        # fuer die Vorschlagsliste der Parameternamen selbst ("/al" -> "/Album"),
        # die immer ab dem ersten Zeichen greift. Siehe attachSearchFilterAutocomplete()
        # in app.js.
        "search_autocomplete_min_chars": 3,

        # Immer zusaetzlich zur eingegebenen Suche angewendete /Parameter-
        # Ausdruecke (gleiche Syntax wie das Suchfeld), je Eintrag eine
        # Zeile in den Einstellungen. Leer = kein Standardfilter. Siehe
        # DEFAULT_SEARCH_FILTERS/applyDefaultFilters() in app.js.
        "default_search_filters": [],
    }


# libyaml-Parser, wenn PyYAML mit ihm gebaut ist (Wheels fuer macOS: ja), sonst
# der reine Python-Parser -- gleiches Ergebnis, gleiche Fehlerklassen. Gemessen an
# einer echten config.local.yaml (12 KB): 18 ms -> 2,4 ms je Lesen, und
# settings.describe() liest sie fuenfmal je /api/settings.
_YAML_LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


def yaml_load(stream):
    """yaml.safe_load() mit dem schnellsten verfuegbaren sicheren Parser."""
    return yaml.load(stream, Loader=_YAML_LOADER)


def _read_yaml(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = yaml_load(fh)
    except (OSError, yaml.YAMLError):
        return {}
    # Gueltiges YAML, aber kein Dictionary (Liste, blosser Text): wie leer
    # behandeln, sonst scheitert load() an .items() und nichts startet mehr.
    return data if isinstance(data, dict) else {}


# Ungepruefte AAC-Platzhalter bis 2026-11. Das Speichern der Einstellungen hat
# sie unveraendert nach config.local.yaml geschrieben (im Bundle steht config.yaml
# ausserdem nur als einmalige Kopie im Datenordner) -- dort verdeckten sie die
# kalibrierte Leiter. Genau diese Werte gelten deshalb als nie angefasst.
_OLD_AAC_PLACEHOLDER = {(256, 19.5), (192, 18.5), (128, 17.0), (96, 0.0)}


def _normalize_cutoff_classes(cfg: dict) -> None:
    """cutoff_classes ist eine Leiter je Codec-Familie ({"mp3": [...], ...}).

    Abwaertskompatibel zur alten flachen Liste aus vor dieser Version
    geschriebenen config.yaml/config.local.yaml-Dateien: die wird als
    MP3-Leiter interpretiert. Da jede Konfigurationsebene den Schluessel
    komplett ersetzt (kein Deep-Merge), kann eine alte Datei mit nur der
    MP3-Leiter die AAC-Vorgabe verdecken -- fehlende Leitern werden deshalb
    aus defaults() nachgefuellt. Jede Leiter wird absteigend sortiert,
    damit die Zuordnung in classify.py eindeutig ist.
    """
    classes = cfg["cutoff_classes"]
    if isinstance(classes, list):
        classes = {"mp3": classes}
    for name, ladder in defaults()["cutoff_classes"].items():
        classes.setdefault(name, ladder)
    if {(int(c["kbps"]), round(float(c["min_khz"]), 3))
            for c in classes["aac"]} == _OLD_AAC_PLACEHOLDER:
        classes["aac"] = defaults()["cutoff_classes"]["aac"]
    for name, ladder in classes.items():
        classes[name] = sorted(ladder, key=lambda c: float(c["min_khz"]), reverse=True)
    cfg["cutoff_classes"] = classes


def _normalize_columns(cfg: dict) -> None:
    """column_order/hidden_columns/column_widths sind je Ansicht (Bearbeiten/Player, siehe
    Layout-Umschalter) getrennte Listen. Abwaertskompatibel zur alten flachen
    Liste aus vor dem Layout-Umschalter geschriebenen config.local.yaml-
    Dateien: die wird als Liste der Ansicht "edit" interpretiert, "player"
    startet dann leer -- gleiches Prinzip wie bei _normalize_cutoff_classes().
    """
    for key in ("column_order", "hidden_columns"):
        value = cfg.get(key)
        if isinstance(value, list):
            value = {"edit": value, "player": []}
        elif not isinstance(value, dict):
            value = {}
        value.setdefault("edit", [])
        value.setdefault("player", [])
        cfg[key] = value

    widths = cfg.get("column_widths")
    if not isinstance(widths, dict):
        widths = {}
    for layout in ("edit", "player"):
        if not isinstance(widths.get(layout), dict):
            widths[layout] = {}
    cfg["column_widths"] = widths

    if not isinstance(cfg.get("column_views"), list):
        cfg["column_views"] = []
    if not isinstance(cfg.get("generator_curves"), list):
        cfg["generator_curves"] = []
    if not isinstance(cfg.get("replace_rules"), list):
        cfg["replace_rules"] = []
    if not isinstance(cfg.get("column_view_assign"), dict):
        cfg["column_view_assign"] = {}
    if not isinstance(cfg.get("column_view_default"), str):
        cfg["column_view_default"] = ""
    if not isinstance(cfg.get("column_view_music_default"), str):
        cfg["column_view_music_default"] = ""
    if not isinstance(cfg.get("column_view_drop"), str):
        cfg["column_view_drop"] = ""

    # Einzelpruefungen: flach, kein Ansicht-Split (siehe Kommentar bei den
    # Defaults oben).
    if not isinstance(cfg.get("drop_column_order"), list):
        cfg["drop_column_order"] = []
    if not isinstance(cfg.get("drop_hidden_columns"), list):
        cfg["drop_hidden_columns"] = []
    if not isinstance(cfg.get("drop_column_widths"), dict):
        cfg["drop_column_widths"] = {}


@lru_cache(maxsize=1)
def load() -> dict:
    cfg = defaults()
    old_comment: dict = {}
    for source in (config_path(), local_config_path()):
        values = {k: v for k, v in _read_yaml(source).items() if v is not None}
        # Hiess frueher rekordbox_waveform_style. Je Datei umbenennen, nicht erst am Ende:
        # im Bundle wird config.yaml nur einmal herauskopiert und behaelt den alten Namen,
        # er darf einen spaeter gespeicherten Wert in config.local.yaml nicht schlagen.
        if "rekordbox_waveform_style" in values:
            old = values.pop("rekordbox_waveform_style")
            values.setdefault("waveform_style", old)
        split_auto_drops(values)
        _collect_old_comment(values, old_comment)
        cfg.update(values)

    _normalize_cutoff_classes(cfg)
    _normalize_columns(cfg)
    cfg.update(comment_from_old(old_comment))
    _migrate_autocue_conf(cfg)
    _migrate_backup_plan(cfg)
    # Stimmungs-Feld: frueher "tag" (immer schreiben), jetzt Ja / nur wenn leer / Nein.
    if cfg.get("genremood_write_mood") == "tag":
        cfg["genremood_write_mood"] = "yes"
    # "Nur Rekordbox" gibt es nicht mehr.
    if cfg.get("dj_waveform_source") == "rekordbox":
        cfg["dj_waveform_source"] = "fallback"
    return cfg


# Frueher ein Schalter je Analyse, jetzt einer je Teilanalyse.
_OLD_AUTO_DROPS = {"bpmkey_auto_drops": ("bpm_auto_drops", "key_auto_drops"),
                   "genremood_auto_drops": ("genre_auto_drops", "mood_auto_drops")}


def split_auto_drops(values: dict) -> None:
    """Ersetzt die alten Schluessel einer Konfigurationsdatei durch die neuen. Was dort schon
    unter dem neuen Namen steht, gilt. settings.save() und reset() schreiben das Ergebnis fest."""
    for old, new in _OLD_AUTO_DROPS.items():
        if old in values:
            value = values.pop(old)
            for key in new:
                values.setdefault(key, value)


# Frueher gab es statt des Musters eine Auswahl fester Zusammenstellungen
# (bpmkey_comment_content) und davor die Energie als eigene Option
# (genremood_write_energy: comment). Solange die alten Schluessel in einer der Dateien
# stehen und dort kein Muster, werden sie hier uebersetzt; settings.save() und reset()
# entfernen sie, sobald die neuen gespeichert werden.
OLD_COMMENT_KEYS = ("bpmkey_comment_content", "bpmkey_comment_existing", "genremood_write_energy")
_OLD_COMMENT_PARTS = {"key": ["{key}"], "key_bpm": ["{key}", "{bpm}"],
                      "key_bpm_energy": ["{key}", "{bpm}", "{energy}"],
                      "key_energy": ["{key}", "{energy}"], "energy": ["{energy}"]}


def _collect_old_comment(values: dict, old: dict) -> None:
    """Nimmt die alten Schluessel einer Konfigurationsdatei heraus. Ein Muster in einer
    spaeteren Datei schlaegt alte Schluessel aus der frueheren."""
    found = {k: values.pop(k) for k in OLD_COMMENT_KEYS if k in values}
    if "comment_pattern" in values:
        old.clear()
    else:
        old.update(found)


def comment_from_old(old: dict) -> dict:
    """Muster und Verhalten zu den alten Schluesseln, {} wenn nichts eingestellt war.
    "Nur wenn leer" wird ein Muster ohne {comment}: Tracks mit eigenem Text bleiben, wie sie
    sind. "Ueberschreiben" behaelt den eigenen Text jetzt, statt ihn zu verwerfen."""
    parts = list(_OLD_COMMENT_PARTS.get(old.get("bpmkey_comment_content"), []))
    if old.get("genremood_write_energy") == "comment" and "{energy}" not in parts:
        parts.append("{energy}")
    if not parts:
        return {}
    mode = old.get("bpmkey_comment_existing", "overwrite")
    if mode == "append":
        parts.insert(0, "{comment}")
    elif mode != "if_empty":
        parts.append("{comment}")
    return {"comment_pattern": " - ".join(parts),
            "comment_mode": "keep" if mode in ("complete", "if_empty") else "update"}


def _migrate_autocue_conf(cfg: dict) -> None:
    """Auto-Cue-Konfidenz war frueher eine Zahl je Rolle, jetzt eine Stufe. Gespeicherte
    Zahlen werden zur naechsten Stufe (die kalibrierten Vorgaben = "normal");
    "Memory Cues hoechstens" gibt es nicht mehr (fest 10)."""
    from .autocue.slots import CONFIDENCE_KEYS, confidence_level, upgrade
    for k in CONFIDENCE_KEYS:
        key = f"autocue_conf_{k}"
        if key in cfg:
            cfg[key] = confidence_level(k, cfg[key])
    cfg.pop("autocue_max_memory", None)
    cfg.pop("autocue_conf_setup", None)         # die Stelle "Build vor Drop 2" gibt es nicht mehr
    cfg["autocue_slots"] = upgrade(cfg.get("autocue_slots"))


# Vor den Backup-Plaenen gab es genau einen Ordner. Er wird zum ersten Plan; die alten
# Schluessel entfernt settings._write_backup_plans(), sobald ein Plan gespeichert wird.
LEGACY_BACKUP_PLAN = "bp_1"
LEGACY_BACKUP_KEYS = tuple(f"fullbackup_{k}" for k in (
    "folder", "interval", "keep", "rekordbox", "music", "training"))


def _migrate_backup_plan(cfg: dict) -> None:
    old = {k.removeprefix("fullbackup_"): cfg.pop(k) for k in LEGACY_BACKUP_KEYS if k in cfg}
    folder = str(old.get("folder") or "")
    if cfg.get("fullbackup_plans") or not folder:
        return
    parts = Path(folder).parts
    name = parts[2] if len(parts) > 2 and parts[1] == "Volumes" else Path(folder).name
    cfg["fullbackup_plans"] = [{"interval": "off", **old, "id": LEGACY_BACKUP_PLAN, "name": name or folder}]


def reload() -> dict:
    """Nach dem Speichern von Einstellungen den Cache verwerfen."""
    load.cache_clear()
    return load()


def worker_count() -> int:
    n = load()["workers"]
    if n and n > 0:
        return int(n)
    return max(1, (os.cpu_count() or 2) - 1)
