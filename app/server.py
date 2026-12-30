"""
Lokaler Server fuer die Oberflaeche.

Der Report ist eine statische Datei und kann von sich aus weder speichern
noch Audio ausliefern. Dieser Server macht daraus eine Anwendung: er liefert
die Seite, nimmt Entscheidungen entgegen, streamt Musik zum Gegenhoeren und
prueft per Drag & Drop abgelegte Dateien.

Gebunden wird ausschliesslich auf 127.0.0.1 — nichts davon ist im Netz
erreichbar. Das allein reicht aber nicht: aus dem Browser heraus kann JEDE
geoeffnete Seite Anfragen an 127.0.0.1 schicken (CSRF), und ein auf 127.0.0.1
umgebogener fremder Name waere aus Browsersicht sogar derselbe Origin und
duerfte damit auch die Antworten lesen (DNS-Rebinding). Deshalb prueft
_same_origin() bei jeder Anfrage Host und Origin.

Zum Dateizugriff: Endpunkte, die auf eine Audiodatei zugreifen, nehmen zwar
einen Pfad entgegen, geben ihn aber nur frei, wenn er in der Datenbank steht.
Damit ist der Zugriff auf die analysierte Bibliothek begrenzt; beliebige
Systempfade sind ausgeschlossen. Geschrieben wird an eine Audiodatei nur an
einer einzigen Stelle: beim ausdruecklich angestossenen Neukodieren der
Bitrate — und auch dort wandert das Original erst in den Papierkorb.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import mimetypes
import os
import re
import shutil
import stat
import subprocess
import tempfile
import threading
import time
import unicodedata
import uuid
import zipfile
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

from . import __version__
from . import access as access_mod
from . import anlzwrite as anlzwrite_mod
from . import audit_log
from . import backup as backup_mod
from . import fullbackup
from . import migrate
from .backupapi import BackupApi
from . import beatgrid as beatgrid_mod
from . import bpmkey as bpmkey_mod
from . import commentfield as commentfield_mod
from . import genremood as genremood_mod
from . import gridstore
from . import vocals as vocals_mod
from .gridstore import (beats_with_tempo as _dj_beats_with_tempo, dj_hash as _dj_hash,
                        segment_tempo as _dj_segment_tempo, snap_phrases as _snap_phrases)
from . import phrases as phrases_mod
from . import playlistsync
from . import autocue as autocue_mod
from .autocue import package as autocue_package
from .autocue import runlog as autocue_runlog
from .autocue import sources as autocue_sources
from . import probe as probe_mod
from . import wavedetail as wavedetail_mod
from . import config as cfgmod
from . import classify as classify_mod
from . import convert as convert_mod
from . import coverfill
from . import coverthumb
from . import db as db_mod
from . import djhistory
from . import errlog
from . import fswatch
from . import jobs
from . import newfiles as newfiles_mod
from . import lookup as lookup_mod
from . import media
from . import placement
from . import pwa as pwa_mod
from . import ratings as ratings_mod
from . import rbjobs as rbjobs_mod
from . import rbsmart as rbsmart_mod
from . import rekordbox as rekordbox_mod
from . import report as report_mod
from . import rewrite as rewrite_mod
from . import safewrite
from . import scanner
from . import spectral as spectral_mod
from . import stemjob as stemjob_mod
from . import stems as stems_mod
from . import settings as settings_mod
from . import stats as stats_mod
from . import taganomaly as taganomaly_mod
from . import tags as tags_mod

_AUDIO_TYPES = {
    ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".mp4": "audio/mp4",
    ".wav": "audio/wav", ".flac": "audio/flac",
    ".aif": "audio/aiff", ".aiff": "audio/aiff", ".ogg": "audio/ogg",
}

SCAN = jobs.ScanJob()
GRID_SEED = gridstore.SeedJob()
# Zentraler Datei-Beobachter (FSEvents) und sein erster Abnehmer. Ein neuer
# Abnehmer meldet sich ueber FSWATCH.subscribe() an, bevor _start_fswatch()
# laeuft -- kein zweiter Strom, siehe app/fswatch.py.
FSWATCH = fswatch.Watcher()
NEW_FILES = newfiles_mod.NewFiles()


_TAGCHECK_LOCK = threading.Lock()


def _recover_tag_writes() -> None:
    """Dateien reparieren, bei denen das letzte Tag-Schreiben mitten drin
    abgebrochen ist (safewrite.recover())."""
    try:
        safewrite.recover()
    except Exception as exc:                           # noqa: BLE001
        errlog.log("Abgebrochenes Tag-Schreiben pruefen", exc)
    try:
        placement.cleanup(cfgmod.load())
    except Exception as exc:                           # noqa: BLE001
        errlog.log("Reste im Ordner TrackTab entfernen", exc)


def _pack_old_grids(cfg: dict, delay: float = 20.0) -> None:
    """Einmalig nach dem Update: alte Schlaglisten packen (db.pack_old_grids())."""
    time.sleep(delay)                       # der Seitenstart geht vor
    try:
        conn = db_mod.connect(cfg)
        try:
            db_mod.pack_old_grids(conn)
        finally:
            conn.close()
    except Exception as exc:                           # noqa: BLE001
        errlog.log("Beatgrids packen", exc)


# Zaehlt jeden Nachtrag von _fill_labels(). Geht mit /api/new-files an die Oberflaeche: eine
# schon geladene Seite holt die Werte dann nach (adoptFilledTags() in app.js).
_TAGS_FILLED = 0


def _fill_labels(cfg: dict, delay: float = 10.0) -> None:
    """Einmalig nach dem Update: Label, Remixer und Herkunft aller bekannten Dateien lesen
    (jobs.backfill_labels(), jobs.backfill_origins(), nur Tags). Danach findet der Aufruf nichts mehr."""
    global _TAGS_FILLED
    time.sleep(delay)                       # der Seitenstart geht vor
    try:
        conn = db_mod.connect(cfg)
        try:
            found = jobs.backfill_labels(conn) + jobs.backfill_origins(conn)
        finally:
            conn.close()
        if found:
            _TAGS_FILLED += 1
            REPORT.mark_dirty(cfg)
    except Exception as exc:                           # noqa: BLE001
        errlog.log("Label, Remixer und Herkunft nachtragen", exc)


def _recheck_tags_if_new(cfg: dict, delay: float = 20) -> None:
    """Hat sich die Auffaelligkeiten-Erkennung geaendert (taganomaly.stamp():
    VERSION oder eine Einstellung, die detect() liest, weicht vom gemerkten
    Stand in data/tagcheck.json ab), alle bekannten Dateien einmal neu
    bewerten -- nur Tags lesen, kein Messen. Laeuft im eigenen Thread (Start:
    mit Verzoegerung, damit der Start nicht wartet; nach /api/settings kurz).
    Ersetzt den frueheren Schalter "Auffaelligkeiten neu pruefen" im
    Scan-Dialog; die CLI behaelt recheck-tags."""
    from . import taganomaly
    marker = taganomaly.marker_path(cfg)

    def done() -> str | None:
        try:
            return json.loads(marker.read_text("utf-8")).get("stamp")
        except (OSError, ValueError):
            return None
    if done() == taganomaly.stamp(cfg):
        return
    time.sleep(delay)
    with _TAGCHECK_LOCK:
        cfg = cfgmod.load()
        want = taganomaly.stamp(cfg)
        if done() == want or SCAN.is_running():
            return                                   # erledigt bzw. naechster Anlass
        try:
            conn = db_mod.connect(cfg)
            try:
                res = taganomaly.recheck_all(conn, cfg)
            finally:
                conn.close()
            cfgmod.atomic_write_text(marker, json.dumps({"stamp": want, "ts": time.time(),
                                                         "total": res.get("total", 0)}))
            REPORT.mark_dirty(cfg)
        except Exception as exc:                     # noqa: BLE001
            errlog.log("Auffaelligkeiten neu pruefen", exc)


def _start_fswatch(cfg: dict) -> None:
    """Eigener Thread: der erste Start gleicht die Bibliotheksordner einmal ab
    (newfiles), das darf den Serverstart nicht aufhalten."""
    try:
        NEW_FILES.relink_gate = True
        NEW_FILES.on_change = NEW_FILES_RELINK.kick
        NEW_FILES.attach(FSWATCH, cfg)
        # Aus newfiles.json uebernommene, noch nicht gepruefte Eintraege.
        NEW_FILES_RELINK.kick()
        FSWATCH.start(cfg)
    except Exception as exc:                         # noqa: BLE001
        errlog.log("Datei-Beobachter starten", exc)

# Der laufende Server, damit ihn /api/quit und die App-Huelle (macapp.py) von
# aussen anhalten koennen. serve() setzt ihn, request_stop() haelt ihn an.
_HTTPD: ThreadingHTTPServer | None = None

# Namen, unter denen der eigene Server angesprochen werden darf (siehe
# _Handler._same_origin()). Gebunden ist nur 127.0.0.1; ::1 steht der
# Vollstaendigkeit halber dabei, falls das Binden spaeter erweitert wird.
_LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})

# Unter diesen Pfaden liegt die Seite selbst. Nur sie darf von einer fremden
# Seite aus per Link geoeffnet werden (siehe _Handler._fetch_site_ok()).
_PAGE_ROUTES = ("/", "/tracktab.html", "/index.html")

# Was waehrend eines Umzugs (migrate.active()) noch geht: der Umzug selbst, Beenden und
# Wege, die nur etwas anzeigen. Bewusst eine Positivliste: ein neuer Endpunkt ruht mit.
_MOVE_ROUTES = ("/api/migrate/", "/api/fullbackup/", "/api/quit", "/api/access-request",
                "/api/log-folder", "/api/backup-folder", "/api/reveal")


def _split_hostport(raw: str | None, default_port: int) -> tuple[str, int]:
    """Zerlegt eine Autoritaetsangabe ("127.0.0.1:8756", "[::1]:8756",
    "localhost") in Name und Port. Fuer den Host- und den Origin-Abgleich in
    _Handler._same_origin().

    Ohne Portangabe gilt default_port (bei http also 80). Ein ungueltiger
    Wert liefert ("", 0) und faellt damit garantiert durch die anschliessende
    Pruefung -- nie ein Ergebnis, das versehentlich passt.
    """
    raw = (raw or "").strip()
    if not raw:
        return "", 0
    if raw.startswith("["):                 # IPv6 in eckigen Klammern
        end = raw.find("]")
        if end < 0:
            return "", 0
        host, rest = raw[1:end], raw[end + 1:]
        port = rest[1:] if rest.startswith(":") else ""
        if rest and not rest.startswith(":"):
            return "", 0
    elif raw.count(":") == 1:
        host, _, port = raw.partition(":")
    else:                                   # nackte IPv6 oder gar kein Port
        host, port = raw, ""
    if not port:
        return host.lower(), default_port
    if not port.isdigit():
        return "", 0
    return host.lower(), int(port)

# Inhaltsrichtlinie fuer jede Antwort, siehe _Handler._security_headers().
# manifest-src/worker-src explizit noetig fuer /manifest.json bzw. /sw.js
# (PWA-Installierbarkeit, siehe pwa.py) -- ohne eigene Angabe fallen beide auf
# default-src 'none' zurueck und der Browser verweigert Manifest-Fetch bzw.
# Service-Worker-Registrierung stillschweigend.
_CSP = ("default-src 'none'; "
        "img-src 'self' data: blob: https:; "
        "media-src 'self' blob:; "
        "style-src 'self' 'unsafe-inline'; "
        "script-src 'self' 'unsafe-inline'; "
        "connect-src 'self'; "
        "manifest-src 'self'; worker-src 'self'; "
        # 'self': der ZIP-Export ist ein Formular-POST (_post_download_zip()).
        "base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
_DRAIN_MAX = 1_000_000            # so viel ungelesener Anfragekoerper wird noch verworfen
_SOCKET_TIMEOUT_S = 120

# Erlaubte Cover-Bildtypen. Der MIME-Typ eines eingebetteten Covers ist freier
# Text in der Datei (ID3-APIC, FLAC-Picture) -- ungeprueft ginge er als
# Content-Type-Kopfzeile wieder hinaus. send_header() laesst Zeilenumbrueche
# durch (Antwort-Aufspaltung), und ein "text/html" waere ausgeliefertes HTML
# aus dem Origin der Oberflaeche.
# image/svg+xml gehoert bewusst NICHT dazu: SVG kann Skript enthalten und
# wuerde beim direkten Aufruf der Cover-URL im Origin der Oberflaeche laufen.
_COVER_MIMES = frozenset({"image/jpeg", "image/png", "image/gif", "image/webp",
                          "image/avif", "image/bmp"})


def _sniff_image_mime(data: bytes) -> str:
    """Bildtyp aus den Kopfbytes, "" wenn es keiner der erlaubten ist.

    Der Content-Type einer Cover-Anfrage ist eine reine Behauptung des
    Aufrufers. Ohne diese Gegenprobe landet beliebiger Inhalt als "Bild" in
    der Musikdatei -- und wird spaeter von Pillow gelesen
    (taganomaly.detect()), einem Bildparser mit regelmaessigen
    Sicherheitsluecken. Der Rueckweg ueber /api/cover ist zwar durch
    _COVER_MIMES und nosniff abgesichert, der Parser dahinter aber nicht.
    """
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:2] == b"BM":
        return "image/bmp"
    # ISO-BMFF: Laenge, "ftyp", dann die Marke. avis ist die Sequenzvariante.
    if data[4:8] == b"ftyp" and data[8:12] in (b"avif", b"avis"):
        return "image/avif"
    return ""

MAX_UPLOAD = 400 * 1024 * 1024      # Obergrenze fuer per Drag & Drop gepruefte Dateien
_CHUNK = 256 * 1024
_SOURCE_MAX = 200                 # Zeichen im Feld "Herkunft"


class _ZipStream:
    """Nicht spulbarer Schreibstrom fuer zipfile (direkt in die Antwort).

    tell()/seek() fehlen absichtlich: zipfile erkennt daran den
    Strom-Modus und schreibt Datenbeschreiber statt nachtraeglich die
    Kopfzeilen zu flicken. Zaehlt die geschriebenen Bytes fuer den
    Fortschritt.
    """

    def __init__(self, raw):
        self._raw = raw
        self.written = 0

    def write(self, data) -> int:
        self._raw.write(data)
        self.written += len(data)
        return len(data)

    def flush(self) -> None:
        self._raw.flush()

    def tell(self) -> int:
        raise OSError("nicht spulbar")

    def seek(self, *_args) -> int:
        raise OSError("nicht spulbar")


class _ZipProgress:
    """Fortschritt laufender ZIP-Exporte je Kennung des Clients.

    Der Download selbst ist eine Formular-Navigation, der Client sieht davon
    nichts -- er fragt den Stand ueber /api/download-zip-progress ab. Nur im
    Speicher, Eintraege verfallen 10 min nach der letzten Aenderung.
    """

    TTL = 600

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._jobs: dict[str, dict] = {}

    @staticmethod
    def clean_token(token: str) -> str:
        token = str(token or "")
        return token if re.fullmatch(r"[A-Za-z0-9_-]{8,64}", token) else ""

    def _purge(self, now: float) -> None:
        for k in [k for k, v in self._jobs.items() if now - v["ts"] > self.TTL]:
            del self._jobs[k]

    def start(self, token: str, total: int) -> None:
        if not token:
            return
        now = time.time()
        with self._lock:
            self._purge(now)
            self._jobs[token] = {"state": "running", "done": 0, "total": total,
                                 "bytes": 0, "error": "", "ts": now}

    def step(self, token: str, done: int, written: int) -> None:
        if not token:
            return
        with self._lock:
            job = self._jobs.get(token)
            if job:
                job.update(done=done, bytes=written, ts=time.time())

    def finish(self, token: str, written: int, error: str = "") -> None:
        if not token:
            return
        with self._lock:
            job = self._jobs.get(token)
            if job:
                job.update(state="error" if error else "done", error=error,
                           bytes=written, ts=time.time())

    def fail(self, token: str, error: str) -> None:
        """Abgewiesen, bevor etwas gepackt wurde (keine Dateien, Muster)."""
        self.start(token, 0)
        self.finish(token, 0, error)

    def get(self, token: str) -> dict | None:
        with self._lock:
            job = self._jobs.get(token)
            return dict(job) if job else None


ZIP_PROGRESS = _ZipProgress()

# Ab welcher Groesse eine Antwort gepackt wird und welche Inhaltstypen davon
# profitieren. Der gebackene Report sind rund 10 MB Text, der auf etwa ein
# Fuenftel zusammenfaellt; die Markierungslisten (/api/music-added,
# /api/rekordbox) sind Pfadlisten und packen noch besser. Kleine Antworten
# bleiben ungepackt -- darunter kostet der Kopfzeilen-Aufwand mehr, als die
# Ersparnis bringt.
_GZIP_MIN_BYTES = 32 * 1024
_GZIP_TYPES = ("text/", "application/json", "application/javascript",
               "image/svg+xml", "application/xml", "application/manifest+json")
# Stufe 6 ist die zlib-Vorgabe. Am Report gemessen: Stufe 6 braucht 189 ms und
# liefert 20 %, Stufe 1 ist deutlich schneller bei kaum schlechterer Quote --
# und diese Antworten entstehen waehrend der Nutzer wartet, nicht im Voraus.
_GZIP_LEVEL = 1


def _wants_gzip(header: str | None) -> bool:
    """Akzeptiert die Gegenseite gzip?

    Wertet nur aus, was hier zaehlt: kommt gzip (oder *) vor, und ist es
    nicht mit q=0 ausdruecklich abgelehnt. Eine vollstaendige Rangfolge ueber
    alle Verfahren waere fuer einen Server, der den eigenen Browser bedient,
    Aufwand ohne Ertrag -- ein falsch gelesenes q=0 dagegen waere eine
    Antwort, die der Aufrufer nicht auspacken kann.
    """
    for teil in (header or "").lower().split(","):
        name, _, rest = teil.strip().partition(";")
        if name.strip() not in ("gzip", "*"):
            continue
        for param in rest.split(";"):
            schluessel, _, wert = param.partition("=")
            if schluessel.strip() != "q":
                continue
            try:
                return float(wert.strip()) > 0
            except ValueError:
                return False
        return True
    return False


def _gzip_ok(ctype: str, size: int) -> bool:
    return size >= _GZIP_MIN_BYTES and ctype.split(";")[0].strip().startswith(_GZIP_TYPES)


# Der gebackene Report, einmal gepackt. Er aendert sich nur beim Neubau, waere
# aber sonst bei JEDEM Seitenaufruf neu zu packen -- rund 10 MB, die ausserdem
# erst von der Platte gelesen werden muessten. Schluessel ist der Dateizustand
# (mtime + Groesse), damit auch ein Neubau bemerkt wird, der an diesem Prozess
# vorbeilaeuft (./run.command report in einem zweiten Fenster).
_report_gzip: tuple[tuple[int, int], bytes] | None = None
_report_gzip_lock = threading.Lock()

# Wie lange eine einmal gepruefte Pfad-Freigabe gilt (siehe
# _Handler._authorize_path). Kurz genug, dass eine inzwischen verschwundene
# Datei nicht dauerhaft freigegeben bleibt; lang genug, dass eine Lawine von
# Range-Anfragen fuer denselben Track nicht jedes Mal die Datenbank anfasst.
_AUTH_TTL_S = 3.0


# Wie lange eine ueber die native Dateiauswahl freigegebene Datei ohne jede
# Benutzung freigegeben bleibt (siehe _PickedPaths). Grosszuegig, weil die
# Einzelpruefungs-Zeilen in der Oberflaeche stehen bleiben, bis der Nutzer sie
# raeumt -- wer morgens Dateien ablegt und nachmittags importiert, soll nicht
# vor einem "Unbekannter Pfad" stehen. Jede Benutzung setzt die Frist neu.
_PICKED_IDLE_S = 12 * 3600
# Hoechstens so viele Dateien je Auswahl ...
_PICKED_LIMIT = 2000
# ... und so viele Freigaben insgesamt. Muss deutlich darueber liegen: die Zeilen
# frueherer Auswahlen stehen weiter in der Liste und brauchen ihre Freigabe noch.
_PICKED_TOTAL = 10 * _PICKED_LIMIT


class _PickedPaths:
    """Pfade aus /api/open-file-pick, die _authorize_path zusaetzlich zur
    Datenbank freigibt. Prozesslokal.

    Frueher ein einfaches set() -- das wuchs unbegrenzt und gab jede je
    geoeffnete Datei fuer die gesamte Laufzeit des Prozesses frei. Bei einer
    Desktop-App, die tagelang laeuft, sammelt sich das an: jeder Eintrag ist
    eine Datei, die ueber /api/audio gelesen werden darf.

    Die Frist laeuft ab der letzten Benutzung, nicht ab dem Hinzufuegen
    (__contains__ setzt sie neu) -- eine Zeile, mit der noch gearbeitet wird,
    verfaellt also nie, eine vergessene nach _PICKED_IDLE_S. Beim Erreichen
    des Deckels fliegen die aeltesten raus statt alle: anders als bei
    _AuthCache ist ein Eintrag hier keine nachschlagbare Zwischenspeicherung,
    sondern die einzige Quelle der Freigabe -- ihn zu verlieren macht die
    zugehoerige Zeile unbedienbar.
    """

    def __init__(self, idle_s: float = _PICKED_IDLE_S,
                 limit: int = _PICKED_TOTAL) -> None:
        self._data: dict[str, float] = {}
        self._idle_s = idle_s
        self._limit = limit
        self._lock = threading.Lock()

    def __contains__(self, path: str) -> bool:
        now = time.monotonic()
        with self._lock:
            seen = self._data.get(path)
            if seen is None:
                return False
            if now - seen > self._idle_s:
                del self._data[path]
                return False
            self._data[path] = now        # Frist laeuft ab der letzten Benutzung
            return True

    def add(self, *paths: str) -> None:
        """Eine ganze Auswahl in EINEM Aufruf: am Deckel kostet jeder Aufruf ein Sortieren."""
        now = time.monotonic()
        with self._lock:
            self._data.update(dict.fromkeys(paths, now))
            if len(self._data) <= self._limit:
                return
            for p, seen in list(self._data.items()):
                if now - seen > self._idle_s:
                    del self._data[p]
            # Reicht das Aufraeumen nicht, die aeltesten opfern. dict haelt
            # die Einfuegereihenfolge; neu gesetzte Zeitstempel schreiben den
            # Eintrag nicht um, deshalb wird nach Zeit sortiert.
            if len(self._data) > self._limit:
                for p, _ in sorted(self._data.items(), key=lambda kv: kv[1]
                                   )[:len(self._data) - self._limit]:
                    del self._data[p]

    def discard(self, path: str) -> None:
        with self._lock:
            self._data.pop(path, None)


class _AuthCache:
    """Pfad -> (Zeitpunkt, Freigabe ja/nein). Prozesslokal.

    Klein gehalten und ohne LRU: darin landen nur die Pfade, die gerade
    gespielt oder bearbeitet werden. Ist der Deckel erreicht, wird komplett
    geleert -- das kostet hoechstens ein paar Datenbankabfragen mehr.
    """

    def __init__(self, limit: int = 256) -> None:
        self._data: dict[str, tuple[float, bool]] = {}
        self._limit = limit
        self._lock = threading.Lock()

    def get(self, path: str) -> bool | None:
        now = time.monotonic()
        with self._lock:
            hit = self._data.get(path)
            if hit is None:
                return None
            if now - hit[0] > _AUTH_TTL_S:
                self._data.pop(path, None)
                return None
            return hit[1]

    def put(self, path: str, result: bool) -> None:
        with self._lock:
            if len(self._data) >= self._limit:
                self._data.clear()
            self._data[path] = (time.monotonic(), result)

    def drop(self, path: str) -> None:
        with self._lock:
            self._data.pop(path, None)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()


_auth_cache = _AuthCache()


class _ReportBuilder:
    """
    Baeckt data/tracktab.html gebuendelt in EINEM Hintergrund-Thread.

    Warum ueberhaupt: der gebackene Report ist eine einzige Datei mit allen
    Zeilen als JSON darin (bei 10.800 Tracks rund 10 MB). Ein Neubau kostet
    an echtem Material rund 600 ms -- gemessen: 105 ms db.fetch, 230 ms
    rows_to_payload, 87 ms JSON-Escaping, der Rest Schreiben von HTML, CSV
    und M3U. Bisher lief genau das synchron im Anfrage-Thread, meist noch
    innerhalb von `self.lock`. Eine Sammelaktion ueber 50 Tracks (der
    Tags-Dialog schickt einen Aufruf JE Datei) hat damit 50 Neubauten
    ausgeloest: rund 30 Sekunden, in denen jeder andere Endpunkt am Lock
    haengt, und rund 500 MB geschriebene Bytes fuer ein Ergebnis, das nur
    beim naechsten Neuladen der Seite ueberhaupt gelesen wird.

    Statt dessen: `mark_dirty()` merkt sich nur, DASS neu gebacken werden
    muss, und weckt den Worker. Der wartet ein kurzes Sammelfenster ab
    (_DEBOUNCE_S), damit eine Serie von Aenderungen zu einem einzigen Bau
    zusammenfaellt.

    Aktualitaet bleibt garantiert, weil `flush()` vor dem Ausliefern der
    Seite laeuft (siehe _Handler._serve_report()): wer den Report wirklich
    liest, bekommt nie einen veralteten Stand -- er wartet hoechstens auf
    den einen Bau, der ohnehin faellig war. Die laufende Oberflaeche
    braucht die Datei nicht, sie zieht Aenderungen ueber die API nach.

    Reihenfolge-Sicherheit ueber zwei Zaehler statt eines Bool: `_dirty_seq`
    zaehlt jede Markierung hoch, `_built_seq` haelt fest, welcher Stand
    fertig gebaut ist. Eine Markierung, die WAEHREND eines laufenden Baus
    hereinkommt, hebt damit `_dirty_seq` ueber `_built_seq` -- der naechste
    Durchlauf holt sie nach, statt sie zu verschlucken.
    """

    _DEBOUNCE_S = 0.35          # Sammelfenster fuer eine Serie von Aenderungen
    _RETRY_S = 3.0              # Backoff nach einem Fehlschlag
    _FLUSH_TIMEOUT_S = 30.0     # Obergrenze fuers Warten beim Ausliefern

    def __init__(self) -> None:
        self._wake = threading.Event()
        self._build_lock = threading.Lock()     # genau EIN Bau gleichzeitig
        self._state_lock = threading.Lock()
        self._dirty_seq = 0
        self._built_seq = 0
        self._cfg: dict | None = None
        self._thread: threading.Thread | None = None
        self._stopping = False
        self.last_error: str | None = None

    # ── Anmelden ────────────────────────────────────────────────────────
    def start(self) -> None:
        if self._thread is not None:
            return
        self._stopping = False
        self._thread = threading.Thread(target=self._loop, name="report-builder",
                                        daemon=True)
        self._thread.start()

    def mark_dirty(self, cfg: dict) -> None:
        """Vormerken und den Worker wecken. Kehrt sofort zurueck."""
        with self._state_lock:
            self._dirty_seq += 1
            self._cfg = cfg
        self._wake.set()

    def is_pending(self) -> bool:
        with self._state_lock:
            return self._dirty_seq > self._built_seq

    # ── Ausfuehren ──────────────────────────────────────────────────────
    def _loop(self) -> None:
        while not self._stopping:
            self._wake.wait()
            if self._stopping:
                return
            # Sammelfenster: erst schlafen, dann bauen. Alles, was in dieser
            # Zeit noch hereinkommt, faellt in denselben Bau.
            time.sleep(self._DEBOUNCE_S)
            self._wake.clear()
            try:
                self._build_once()
            except Exception as exc:                   # noqa: BLE001
                # Nicht verschlucken: _built_seq bleibt zurueck, der naechste
                # Durchlauf versucht es erneut. Ohne das Wecken bliebe der
                # Report bis zur naechsten Aenderung veraltet.
                self.last_error = str(exc)
                self._log_error("Report-Neubau fehlgeschlagen", exc)
                time.sleep(self._RETRY_S)
                self._wake.set()

    def _build_once(self, timeout: float = -1) -> bool:
        """
        Baut genau dann, wenn etwas offen ist. Serialisiert ueber
        _build_lock -- Worker und flush() koennen sich nie ueberholen.

        timeout gilt fuer das WARTEN auf einen bereits laufenden Bau (-1 =
        unbegrenzt, so wartet der Worker). Liefert False, wenn in dieser
        Zeit kein Zugriff zu bekommen war.
        """
        if not self._build_lock.acquire(timeout=timeout):
            return False
        try:
            with self._state_lock:
                seq = self._dirty_seq
                cfg = self._cfg
                if seq <= self._built_seq:
                    return True                        # jemand war schneller
            cfg = cfg or cfgmod.load()
            conn = db_mod.connect(cfg)
            try:
                # Nur die HTML-Datei. CSV und M3U entstehen ausschliesslich
                # auf Anforderung (./run.command report), siehe report.build_all().
                report_mod.build_all(conn, cfg)
            finally:
                conn.close()
            with self._state_lock:
                # Nur bis zum Stand VOR dem Bau hochsetzen: was waehrend des
                # Baus markiert wurde, war im db.fetch() nicht mehr drin und
                # bleibt damit fuer den naechsten Durchlauf offen.
                self._built_seq = max(self._built_seq, seq)
            self.last_error = None
            return True
        finally:
            self._build_lock.release()

    def flush(self, timeout: float | None = None) -> bool:
        """
        Einen offenen Neubau JETZT erledigen. Aufgerufen vor dem Ausliefern
        der Seite und beim Beenden.

        Liefert False, wenn nichts gebaut werden konnte (Fehler oder
        Zeitueberschreitung) -- der Aufrufer liefert dann den vorhandenen
        Stand aus, statt die Seite ganz zu verweigern.
        """
        if not self.is_pending():
            return True
        limit = self._FLUSH_TIMEOUT_S if timeout is None else timeout
        try:
            return self._build_once(timeout=limit)
        except Exception as exc:                       # noqa: BLE001
            self.last_error = str(exc)
            self._log_error("Report-Neubau beim Ausliefern fehlgeschlagen", exc)
            return False

    def stop(self) -> None:
        """Beim Herunterfahren: offenen Stand noch wegschreiben, damit der
        naechste Start nicht mit einem veralteten Report hochkommt."""
        thread, self._thread = self._thread, None
        try:
            self.flush(timeout=self._FLUSH_TIMEOUT_S)
        finally:
            self._stopping = True
            self._wake.set()
            if thread is not None:
                thread.join(timeout=2.0)

    @staticmethod
    def _log_error(label: str, exc: Exception) -> None:
        errlog.log(f"[report] {label}", exc)


REPORT = _ReportBuilder()


class _MusicTagSync:
    """
    Tag-Aenderungen (/api/tags) an Music.app weitergeben -- gebuendelt.

    Music.app liest Tags nicht von selbst aus der Datei nach, sie fuehrt ihre
    eigene Bibliothek. Ohne Abgleich zeigt sie nach einem Speichern in TrackTab
    weiter den alten Stand, und wer die Werte dann in Music.app nachpflegt,
    loest dort ein Umsortieren der Dateien aus.

    Je Track ein osascript waere bei einem Sammel-Speichern (ein /api/tags je
    Datei) zu langsam. /api/tags merkt deshalb nur vor (add(), Mikrosekunden),
    ausgefuehrt wird ein Lauf fuer alle vorgemerkten Tracks:
      - sofort, wenn der Client nach seinem Speichervorgang /api/music-tags-flush
        ruft (Tags-Dialog, Schnellkorrekturen) -- er bekommt das Ergebnis und
        nachgezogene Pfade zurueck,
      - sonst nach IDLE_S ohne neue Vormerkung (Auffangnetz, z.B. Tab zu).
    Ein Lauf haelt keinen Server-Lock waehrend osascript (Lock-Regel).
    Ergebnisse bleiben je Pfad kurz liegen (done), damit ein Flush auch den
    Ausgang eines Laufs erfaehrt, den das Auffangnetz schon gestartet hatte.
    """
    IDLE_S = 2.0
    _DONE_MAX = 2000
    # Scheitert ein Lauf (Music.app antwortet nicht, AppleScript-Fehler), bleibt die
    # Aenderung vorgemerkt und wird nach RETRY_S erneut versucht, hoechstens TRIES-mal.
    # Vorher war sie nach dem ersten Fehler weg, Music.app behielt den alten Stand.
    TRIES = 3
    RETRY_S = 15.0

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._run_lock = threading.Lock()          # genau ein Lauf gleichzeitig
        self._pending: dict[str, dict] = {}
        self._done: dict[str, dict] = {}
        # alt -> neu: von Music.app umbenannte Pfade (moved()), damit ein Flush,
        # der noch nach dem alten Pfad fragt, das Ergebnis des neuen bekommt.
        self._aliases: dict[str, str] = {}
        self._last_add = 0.0
        self._watcher: threading.Thread | None = None

    def add(self, path: str, old_title: str, new_title: str, fields: dict) -> bool:
        values = media.music_tag_values(fields)
        if not values:
            return False
        with self._lock:
            item = self._pending.get(path)
            if item is None:
                self._pending[path] = {"path": path, "titles": [old_title, new_title],
                                       "fields": dict(values)}
            else:
                # Erster alter Titel bleibt: so heisst der Track in Music.app noch.
                item["titles"][1] = new_title
                item["fields"].update(values)
            self._done.pop(path, None)
            self._last_add = time.monotonic()
            self._ensure_watcher()
        return True

    def add_cover(self, path: str, title: str, cover: dict) -> bool:
        """Cover-Aenderung vormerken ({"op": "set", "data", "mime"} oder {"op":
        "clear"}), sie laeuft im selben osascript wie die Tags
        (media.music_update_tracks()). Die juengste Aenderung gilt. 'title' =
        Titel, unter dem Music.app den Track kennt (ohne Tag: Dateiname)."""
        with self._lock:
            item = self._pending.get(path)
            if item is None:
                self._pending[path] = {"path": path, "titles": [title, Path(path).stem],
                                       "fields": {}, "cover": dict(cover)}
            else:
                item["cover"] = dict(cover)
            self._done.pop(path, None)
            self._last_add = time.monotonic()
            self._ensure_watcher()
        return True

    def titles(self, path: str) -> list[str]:
        """Wie forget(), aber ohne die Vormerkung zu verwerfen -- fuer Abfragen,
        die Music.app nur befragen (neu analysieren)."""
        with self._lock:
            item = self._pending.get(path)
            return list(item["titles"]) if item else []

    def forget(self, path: str) -> list[str]:
        """Vormerkung eines Tracks verwerfen, der gleich geloescht wird, und die
        Titel liefern, unter denen Music.app ihn noch kennen kann (der alte Titel
        steht dort, solange der Abgleich nicht gelaufen ist)."""
        with self._lock:
            item = self._pending.pop(path, None)
            self._done.pop(path, None)
        return list(item["titles"]) if item else []

    def moved(self, pairs: dict[str, str]) -> None:
        """Music.app hat Dateien umbenannt ({alt: neu}, aus _music_relink()):
        Vormerkungen auf den neuen Pfad umhaengen. Anlass: Music.app benennt beim
        naechsten LESEN um (siehe _MusicIndex) -- liest irgendein anderer Weg den
        Bibliotheks-Index zwischen /api/tags und dem Flush (Index-Rueckfall eines
        frueheren Laufs, Papierkorb, Abgleich), suchte der Lauf danach unter dem
        alten, nicht mehr vorhandenen Pfad: keine Inode, Titeltreffer mit fremdem
        Pfad, Index ohne alten Pfad -> "nicht gefunden", obwohl der Track da war."""
        if not pairs:
            return
        with self._lock:
            for old, new in pairs.items():
                if not new or old == new:
                    continue
                self._aliases.pop(new, None)
                self._aliases[old] = new
                item = self._pending.pop(old, None)
                if item is not None:
                    newer = self._pending.get(new)
                    item["path"] = new
                    if newer is None:
                        self._pending[new] = item
                    else:
                        newer["titles"][0] = item["titles"][0]
                        newer["fields"] = {**item["fields"], **newer["fields"]}
                        if "cover" in item and "cover" not in newer:
                            newer["cover"] = item["cover"]
            while len(self._aliases) > self._DONE_MAX:
                self._aliases.pop(next(iter(self._aliases)))

    def _resolve(self, path: str) -> str:
        """Aktueller Pfad zu einem (evtl. alten) Pfad ueber die Alias-Kette.
        Nur unter self._lock aufrufen."""
        seen = {path}
        while path in self._aliases:
            path = self._aliases[path]
            if path in seen:
                break
            seen.add(path)
        return path

    def _ensure_watcher(self) -> None:
        """Nur unter self._lock aufrufen."""
        if self._watcher is None:
            self._watcher = threading.Thread(target=self._watch, daemon=True,
                                             name="music-tags")
            self._watcher.start()

    def _requeue(self, items: list[dict], results: dict[str, dict]) -> None:
        """Fehlgeschlagene Eintraege wieder vormerken. Nur unter self._lock aufrufen.
        Eine inzwischen neu vorgemerkte Aenderung desselben Tracks gilt vor der alten."""
        again = False
        for item in items:
            if (results.get(item["path"]) or {}).get("status") != "error":
                continue
            tries = item.get("tries", 0) + 1
            if tries >= self.TRIES:
                errlog.log("music-tags", RuntimeError(
                    f"aufgegeben nach {tries} Versuchen: {item['path']}: "
                    f"{results[item['path']].get('error')}"))
                continue
            newer = self._pending.get(item["path"])
            if newer is None:
                item["tries"] = tries
                self._pending[item["path"]] = item
            else:
                newer["titles"][0] = item["titles"][0]
                newer["fields"] = {**item["fields"], **newer["fields"]}
                if "cover" in item and "cover" not in newer:
                    newer["cover"] = item["cover"]
                newer["tries"] = tries
            again = True
        if again:
            self._last_add = time.monotonic() + self.RETRY_S - self.IDLE_S
            self._ensure_watcher()

    def _watch(self) -> None:
        while True:
            time.sleep(0.5)
            with self._lock:
                if not self._pending:
                    self._watcher = None
                    return
                if time.monotonic() - self._last_add < self.IDLE_S:
                    continue
            try:
                self.run(None)
            except Exception as exc:                     # noqa: BLE001
                errlog.log("music-tags", exc)

    def run(self, paths: list[str] | None) -> dict[str, dict]:
        """Vorgemerkte Tracks abarbeiten (paths=None: alle) und das Ergebnis je
        angefragtem Pfad liefern, auch aus einem gerade beendeten Lauf."""
        with self._run_lock:
            with self._lock:
                stale = any(not os.path.exists(p) for p in self._pending)
            if stale:
                # Eine vorgemerkte Datei liegt nicht mehr am Pfad: meist hat ein
                # Lesen des Index sie gerade umbenennen lassen, nachgezogen wird
                # erst RELINK_DELAY_S spaeter. Jetzt nachziehen -- moved() haengt
                # die Vormerkung dabei auf den neuen Pfad um.
                try:
                    MUSIC_INDEX.relink_now(cfgmod.load())
                except Exception as exc:                 # noqa: BLE001
                    errlog.log("music-tags-relink", exc)
            with self._lock:
                # Immer alles Vorgemerkte mitnehmen, nicht nur die angefragten
                # Pfade -- ein osascript-Lauf fuer alles ist billiger.
                items = list(self._pending.values())
                self._pending.clear()
            if items:
                results = _music_tags_apply(items)
                with self._lock:
                    self._requeue(items, results)
                    self._done.update(results)
                    while len(self._done) > self._DONE_MAX:
                        self._done.pop(next(iter(self._done)))
            with self._lock:
                wanted = paths if paths is not None else [it["path"] for it in items]
                out: dict[str, dict] = {}
                for p in wanted:
                    key = p if p in self._done else self._resolve(p)
                    if key not in self._done:
                        continue
                    res = self._done[key]
                    if key != p:
                        # Nach dem alten Pfad gefragt: der Client zieht die Zeile
                        # ueber 'new' nach (relinked, idempotent).
                        res = {**res, "new": res.get("new") or key}
                    out[p] = res
                return out


MUSIC_TAGS = _MusicTagSync()


class _MusicIndex:
    """Kurzlebiger Zwischenspeicher von media.music_file_tracks() (~22 s je
    Lesen). Gebraucht vom Papierkorb-Rueckfall (findet der Titel nichts, wird
    ueber den Pfad gesucht -- bei einer Sammel-Loeschung sonst 22 s je Datei)
    von "Music.app abgleichen" (Pruefen, dann Aufraeumen) und von "neu
    analysieren" (_music_dates_checked(): nur dort fehlend = Markierung weg).
    Eintraege, die TrackTab selbst entfernt, nimmt drop() sofort heraus; nach
    eigenen Importen, Umbenennen und Umsortieren durch Music.app verwirft
    invalidate() den Stand.

    Umsortieren beim Lesen: Liest man 'location' eines Tracks, dessen Datei sich
    seit dem letzten Lesen geaendert hat, liest Music.app die Tags neu und
    benennt die Datei sofort nach Interpret/Album/Titel um -- nicht nach einer
    Wartezeit, sondern beim naechsten Aufruf (an echter Bibliothek: 12 Dateien,
    deren Tags einen Tag vorher geaendert worden waren, in derselben Sekunde
    umbenannt, in der der Index gelesen wurde). Jedes frische Lesen merkt sich
    deshalb vorher (Geraet, Inode) jeder Datei aus music_added und vergleicht
    danach: gleiche Inode unter neuem Pfad = von Music.app umbenannt (Umbenennen
    auf demselben Volume behaelt die Inode, kein Raten ueber Merkmale). Diese
    Paare zieht relink_now() bzw. ein verzoegerter Hintergrundlauf ueber
    _music_relink() nach (DB, Rekordbox-Korrektur bzw. Vormerkung)."""
    TTL_S = 600.0
    # Wie lange ein Hintergrundlauf wartet, bevor er gefundene Umbenennungen selbst
    # nachzieht -- Endpunkte, die das Ergebnis brauchen, holen sie vorher mit
    # relink_now() ab.
    RELINK_DELAY_S = 3.0

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._read_lock = threading.Lock()         # nur ein Lesen gleichzeitig
        self._tracks: list[dict] | None = None
        self._ts = 0.0
        self._by_key: dict[str, list[dict]] | None = None
        self._by_ino: dict[tuple, list[dict]] | None = None
        self._moves: dict[str, str] = {}           # alt -> neu, noch nicht nachgezogen
        self._relink_lock = threading.Lock()

    def get(self, max_age: float | None = None) -> list[dict]:
        max_age = self.TTL_S if max_age is None else max_age
        with self._read_lock:
            with self._lock:
                if self._tracks is not None and time.monotonic() - self._ts <= max_age:
                    return list(self._tracks)
            before = self._inode_snapshot()
            tracks = media.music_file_tracks()
            for t in tracks:
                t["path"] = unicodedata.normalize("NFC", t["path"])
            moves = self._detect_moves(before, tracks)
            with self._lock:
                self._tracks, self._ts = tracks, time.monotonic()
                self._by_key = self._by_ino = None
                self._moves.update(moves)
            if moves:
                threading.Thread(target=self._relink_later, daemon=True,
                                 name="music-index-relink").start()
            return list(tracks)

    @staticmethod
    def _inode_snapshot() -> dict[tuple, str]:
        """(Geraet, Inode) -> Pfad aller vorhandenen Dateien aus music_added (nur
        stat(), rund 0,2 s fuer 11.000 Dateien). Leer bei Fehler -- dann wird
        eben nichts nachgezogen, das Lesen selbst darf daran nicht scheitern."""
        try:
            cfg = cfgmod.load()
            if not cfg.get("external_music"):
                return {}
            conn = db_mod.connect(cfg)
            try:
                paths = [r["path"] for r in conn.execute(
                    "SELECT m.path AS path FROM music_added m JOIN files f ON f.path = m.path")]
            finally:
                conn.close()
        except Exception as exc:                         # noqa: BLE001
            errlog.log("music-index-inodes", exc)
            return {}
        out: dict[tuple, str] = {}
        for p in paths:
            try:
                st = os.stat(p)
            except OSError:
                continue
            out[(st.st_dev, st.st_ino)] = p
        return out

    @staticmethod
    def _detect_moves(before: dict[tuple, str], tracks: list[dict]) -> dict[str, str]:
        if not before:
            return {}
        moves: dict[str, str] = {}
        for t in tracks:
            new = t["path"]
            if not new:
                continue
            try:
                st = os.stat(new)
            except OSError:
                continue
            old = before.get((st.st_dev, st.st_ino))
            if old is None or db_mod.path_norm_key(old) == db_mod.path_norm_key(new):
                continue
            if os.path.lexists(old):
                continue                     # Hardlink o.ae., der alte Pfad lebt noch
            moves[old] = new
        return moves

    def _relink_later(self) -> None:
        time.sleep(self.RELINK_DELAY_S)
        try:
            relinked = self.relink_now(cfgmod.load())
        except Exception as exc:                         # noqa: BLE001
            errlog.log("music-index-relink", exc)
            return
        if relinked:
            MUSIC_LATE.publish(relinked)

    def relink_now(self, cfg: dict, rb_out: list | None = None) -> list[dict]:
        """Beim Lesen gefundene Umbenennungen nachziehen (_music_relink()) und im
        Format von /api/relink liefern. Wer zuerst kommt, zieht nach. Nie unter
        _Handler.lock aufrufen."""
        with self._relink_lock:
            with self._lock:
                moves, self._moves = self._moves, {}
            if not moves:
                return []
            for old, new in moves.items():
                audit_log.log("music-umsortiert", new, f"vorher {old} (beim Lesen der Bibliothek)")
            return _music_relink(cfg, moves, rb_out=rb_out)

    def lookup(self, path: str, ino_key: tuple | None) -> list[dict]:
        """Index-Eintraege einer Datei ueber den Pfad, sonst ueber (Geraet, Inode).
        Liest den Index bei Bedarf (siehe get())."""
        tracks = self.get()
        with self._lock:
            if self._by_key is None or self._by_ino is None:
                by_key: dict[str, list[dict]] = {}
                by_ino: dict[tuple, list[dict]] = {}
                for t in tracks:
                    if not t["path"]:
                        continue
                    by_key.setdefault(db_mod.path_norm_key(t["path"]), []).append(t)
                    try:
                        st = os.stat(t["path"])
                        by_ino.setdefault((st.st_dev, st.st_ino), []).append(t)
                    except OSError:
                        pass
                self._by_key, self._by_ino = by_key, by_ino
            hits = self._by_key.get(db_mod.path_norm_key(path)) or []
            if not hits and ino_key is not None:
                hits = self._by_ino.get(ino_key) or []
            return list(hits)

    def peek_count(self) -> int | None:
        """Zahl der Datei-Tracks, nur wenn der Zwischenspeicher frisch ist --
        liest nie selbst (Statistik)."""
        with self._lock:
            if self._tracks is not None and time.monotonic() - self._ts <= self.TTL_S:
                return len(self._tracks)
        return None

    def drop(self, pids) -> None:
        gone = set(pids)
        with self._lock:
            if self._tracks is not None and gone:
                self._tracks = [t for t in self._tracks if t["pid"] not in gone]
                self._by_key = self._by_ino = None

    def invalidate(self) -> None:
        with self._lock:
            self._tracks = None
            self._by_key = self._by_ino = None


MUSIC_INDEX = _MusicIndex()


class _RekordboxTagsSync:
    """Hintergrundlauf fuer "Metadaten nach Rekordbox" (Muster wie gridstore.SeedJob):
    TrackTabs Metadaten fuer alle Tracks der Sammlung schreiben, deren Metadaten
    abweichen (rekordbox.tag_diff_map(), dieselbe Pruefung wie die Spalte Rekordbox).
    NUR Metadaten -- Beatgrid, Phrasen und Cues bleiben dem Knopf "Rekordbox Update"
    vorbehalten (Nutzervorgabe). Halbes/doppeltes Tempo schreibt _write_tags() nie,
    es bleibt als Hinweis stehen. Eine Sicherung fuer den ganzen Lauf
    (backup_session), der Rekordbox-Lock je Abschnitt, damit andere
    Rekordbox-Schreibwege zwischendurch drankommen. Frueher eine einzige Anfrage
    ohne Zwischenstand -- jetzt meldet status() done/total je Abschnitt."""
    CHUNK = 50

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.state = self._fresh(False)

    @staticmethod
    def _fresh(running: bool) -> dict:
        # phase: "prepare" (Abweichungen bestimmen, total noch 0), dann "write".
        return {"running": running, "phase": "prepare", "done": 0, "total": 0,
                "updated": 0, "errors": {}, "stopped": "", "error": None,
                "sticky": False, "finished": None}

    def status(self) -> dict:
        with self._lock:
            out = dict(self.state)
            out["errors"] = dict(out["errors"])
            return out

    def start(self, cfg: dict, rekordbox_lock) -> bool:
        with self._lock:
            if self.state["running"]:
                return False
            self.state = self._fresh(True)
        threading.Thread(target=self._run, args=(cfg, rekordbox_lock), daemon=True).start()
        return True

    def _run(self, cfg: dict, rekordbox_lock) -> None:
        try:
            rows = _tag_rows(cfg)
            todo = [p for p, fields in rekordbox_mod.tag_diff_map(rows).items()
                    if _tag_update_needed(fields)]
            with self._lock:
                self.state.update(phase="write", total=len(todo))
            del rows                                      # je Abschnitt frisch gelesen

            def progress(done: int, written: int, errors: dict) -> None:
                with self._lock:
                    self.state["done"] += done
                    self.state["updated"] += written
                    self.state["errors"].update(errors)

            session = f"tags-sync-{time.time():.0f}"
            with rekordbox_mod.backup_session(session):
                result = _rekordbox_push_tags(cfg, todo, rekordbox_lock, "rekordbox-tags-sync",
                                              on_chunk=progress, chunk_size=self.CHUNK)
            if result["running"]:
                raise rekordbox_mod.RekordboxRunning(result["running"])
            with self._lock:
                if result["stopped"]:
                    self.state["stopped"] = result["stopped"]
                if result["error"]:
                    self.state["error"] = result["error"]
        except rekordbox_mod.RekordboxRunning as exc:
            with self._lock:
                self.state.update(error=str(exc), sticky=True)
        except Exception as exc:                      # noqa: BLE001
            with self._lock:
                self.state["error"] = str(exc) or exc.__class__.__name__
        finally:
            with self._lock:
                self.state["running"] = False
                self.state["finished"] = time.time()


TAGS_SYNC = _RekordboxTagsSync()


def _music_titles(path: str, title: str | None) -> list[str]:
    """Alle Titel, unter denen Music.app einen Track kennen kann: noch nicht
    abgeschickte Vormerkung (alter Titel), aktueller Titel, Dateiname (so
    benennt Music.app taglose Importe). Gleiche Regel wie _post_trash()."""
    return MUSIC_TAGS.titles(path) + [title or "", Path(path).stem]


def _music_dates_checked(rows: list[dict], marked: set[str]) -> dict[str, float | None]:
    """'date added' fuer die Zeilen eines "neu analysieren"-Blocks, als
    {Pfad: Zeit} zum Schreiben (db.set_music_added(); None = Markierung
    loeschen). Pfade, ueber die nichts sicher bekannt ist, fehlen -- ihre
    Markierung bleibt, wie sie ist.

    Frueher loeschte jeder Fehlschlag die Markierung "liegt in Music.app":
    ein Fehler der Abfrage ebenso wie ein Track, den Music.app unter einem
    anderen Titel fuehrt. Jetzt: (1) scheitert die Sammelabfrage, bleibt jede
    Markierung des Blocks stehen; (2) findet die Titelsuche einen markierten
    Track nicht, entscheidet der Pfad im Bibliotheks-Index (MUSIC_INDEX, liest
    beim ersten Mal die ganze Bibliothek, ~22 s, danach 10 min Zwischenspeicher)
    -- nur dort fehlend wird geloescht; (3) unmarkierte ohne Treffer bleiben
    unmarkiert (nichts zu loeschen, kein Index-Lesen). (4) Formate, die Music.app
    nicht aufnimmt (FLAC), werden nie gesucht: die Titelsuche faende sonst dieselbe
    Aufnahme als MP3, und der Tag-Abgleich haengte die Zeile auf sie um."""
    never = {r["path"]: None for r in rows
             if r["path"] in marked and not media.music_supports(r["path"])}
    rows = [r for r in rows if media.music_supports(r["path"])]
    if not rows:
        return never
    try:
        hits = media.music_added_dates_for(
            [(r["path"], _music_titles(r["path"], r["title"])) for r in rows])
    except Exception as exc:                             # noqa: BLE001
        errlog.log("reanalyse-music", exc)
        return never
    out: dict[str, float | None] = {**hits, **never}
    missing = [r["path"] for r in rows if r["path"] not in hits and r["path"] in marked]
    if not missing:
        return out
    try:
        index: dict[str, float] = {}
        for t in MUSIC_INDEX.get():
            if t["path"]:
                key = db_mod.path_norm_key(t["path"])
                index[key] = min(index.get(key, t["added"]), t["added"])
    except Exception as exc:                             # noqa: BLE001
        errlog.log("reanalyse-music", exc)
        return out
    for path in missing:
        ts = index.get(db_mod.path_norm_key(path))
        if ts is None:
            out[path] = None                             # sicher nicht in Music.app
        elif ts > 0:
            out[path] = ts
    return out


def _music_find_entries(path: str, titles: list[str], by_path: bool = True) -> list[tuple[str, str]]:
    """[(persistent ID, Ort)] der Music.app-Eintraege einer noch vorhandenen Datei --
    erst ueber die Titel (schnell), dann, wenn das nichts findet, ueber den Pfad im
    Index. Music.app kennt einen Track unter dem Titel, den es zuletzt gesehen hat; hat
    TrackTab ihn danach geaendert, ohne dass Music.app das erfuhr, lief die Titelsuche
    ins Leere und es blieb eine Karteileiche (an echter Bibliothek 14 Stueck). by_path
    nur fuer Tracks, die TrackTab in Music.app weiss (Tabelle music_added) -- sonst
    kostete jede Datei ausserhalb der Music-Bibliothek ein Lesen des Index."""
    hits = media.music_find_tracks([{"path": path, "titles": titles}])[0]
    if hits or not by_path:
        return hits
    key = db_mod.path_norm_key(path)
    return [(t["pid"], t["path"]) for t in MUSIC_INDEX.get()
            if t["path"] and db_mod.path_norm_key(t["path"]) == key]


def _music_find_pids(path: str, titles: list[str]) -> list[str]:
    return [pid for pid, _ in _music_find_entries(path, titles)]


def _music_follow(path: str, ino: tuple | None, entries: list[tuple[str, str]]) -> str:
    """Wo die Datei jetzt liegt: schon das Lesen des Orts kann Music.app eine Datei mit
    geaenderten Tags umsortieren lassen (siehe media.music_find_tracks()). Nur dieselbe
    Datei (ino = (Geraet, Inode) von vorher), sonst bleibt es bei path."""
    if ino is None or os.path.lexists(path):
        return path
    places = [p for _, p in entries]
    try:
        places += media.music_locations([pid for pid, _ in entries]).values()
    except Exception as exc:                             # noqa: BLE001
        errlog.quiet("server.music_follow", exc)
    for place in places:
        try:
            st = os.stat(place)
        except OSError:
            continue
        if (st.st_dev, st.st_ino) == ino:
            return place
    return path


def _music_dup_folder() -> Path:
    return Path(cfgmod.resolve("backup")) / "music-dup"


def _music_on_dup_copy(path: str) -> bool:
    """Zeigt ein Music-Eintrag noch auf eine Kopie aus _music_delete_keeping()? Dann blieb
    ein Entfernen stecken; die Kopie liegt nicht im Medienordner, Music.app fragt nicht."""
    return db_mod.path_norm_key(path).startswith(db_mod.path_norm_key(str(_music_dup_folder())) + "/")


def _music_delete_keeping(pids: list[str], keep: str) -> list[str]:
    """Eintraege entfernen, die auf die Datei 'keep' zeigen (koennen), ohne sie zu
    verlieren. Liegt die Datei eines Eintrags im Medienordner, fragt Music.app per Dialog
    nach und legt sie danach in den Papierkorb (siehe media.music_delete_tracks()).
    Deshalb zeigt der Eintrag vorher auf eine Kopie im Backup-Ordner; 'keep' wird nie
    angefasst. Was danach nicht entfernt ist, zeigt wieder auf 'keep' -- ausser Music.app
    antwortet nicht: bestaetigt der Nutzer den Dialog spaeter, loeschte es sonst 'keep'.
    Solche Eintraege bietet /api/music-check an (_music_on_dup_copy()). Die Kopie bleibt
    liegen, solange noch ein Eintrag auf sie zeigen kann. Liefert die entfernten IDs."""
    if not pids:
        return []
    folder = _music_dup_folder() / f"{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
    folder.mkdir(parents=True)
    copy = folder / Path(keep).name
    on_copy: set[str] = set()                            # koennen noch auf die Kopie zeigen
    removed: list[str] = []
    waiting = False
    try:
        shutil.copy2(keep, copy)
        _unlock_copy(copy)
        for pid in pids:
            on_copy.add(pid)
            try:
                media.music_set_location(pid, str(copy))
            except media.MediaToolMissing as exc:
                errlog.quiet("server.music_delete_keeping", exc)
                # Eintrag ohne Datei oder schon weg: da fragt Music.app nicht.
                at = media.music_track_location(pid)
                if not at or not _music_on_dup_copy(at):
                    on_copy.discard(pid)
                if at:
                    raise
        removed, _ = media.music_delete_tracks(pids)
        on_copy -= set(removed)
    except (media.MusicNotAnswering, subprocess.TimeoutExpired):
        waiting = True
        raise
    finally:
        for pid in [] if waiting else sorted(on_copy):
            try:
                media.music_set_location(pid, keep)
                on_copy.discard(pid)
            except Exception as exc:                     # noqa: BLE001
                errlog.log("music-delete-keeping", exc)
                try:
                    if media.music_track_location(pid) is None:
                        on_copy.discard(pid)             # Eintrag gibt es nicht mehr
                except Exception as again:               # noqa: BLE001
                    errlog.quiet("server.music_delete_keeping", again)
        if not os.path.lexists(keep) and copy.exists():  # darf nicht vorkommen
            errlog.log("music-delete-keeping", RuntimeError(f"{keep} war weg, aus der Kopie zurueckgeholt"))
            os.makedirs(os.path.dirname(keep), exist_ok=True)
            shutil.copy2(copy, keep)
        if not waiting and not on_copy:
            _music_dup_remove(folder)
    MUSIC_INDEX.drop(removed)
    return removed


def _unlock_copy(copy: Path) -> None:
    """Schutz aus dem Finder ("Geschützt") und fehlende Schreibrechte gehen beim Kopieren
    mit; die eigene Kopie muss sich wieder loeschen lassen."""
    try:
        st = os.stat(copy)
        if getattr(st, "st_flags", 0) & stat.UF_IMMUTABLE:
            os.chflags(copy, st.st_flags & ~stat.UF_IMMUTABLE)
        os.chmod(copy, stat.S_IMODE(st.st_mode) | stat.S_IRUSR | stat.S_IWUSR)
    except OSError as exc:
        errlog.quiet("server.unlock_copy", exc)


def _music_dup_remove(folder: Path) -> None:
    """Einen Unterordner von _music_delete_keeping() wegraeumen. Scheitert das, bleibt er
    fuer _music_dup_sweep() liegen -- der Eintrag in Music.app ist da laengst entfernt."""
    try:
        for item in folder.iterdir():
            _unlock_copy(item)
            item.unlink()
        folder.rmdir()
    except OSError as exc:
        errlog.quiet("server.music_dup_remove", exc)


_MUSIC_DUP_NAME = re.compile(r"\d{8}-\d{6}-[0-9a-f]{6}")


def _music_dup_sweep(tracks: list[dict]) -> None:
    """Liegengebliebene Kopien von _music_delete_keeping() entfernen, auf die kein Eintrag
    mehr zeigt. tracks = frisch gelesene Mediathek; leer = nicht lesbar, dann nichts tun.
    Juenger als eine Stunde: kann noch zu einem laufenden Entfernen gehoeren."""
    if not tracks:
        return
    used = {db_mod.path_norm_key(os.path.dirname(t["path"])) for t in tracks if t["path"]}
    try:
        folders = list(_music_dup_folder().iterdir())
    except OSError:
        return
    for folder in folders:
        if _MUSIC_DUP_NAME.fullmatch(folder.name) and not folder.is_symlink() and folder.is_dir() \
                and db_mod.path_norm_key(str(folder)) not in used \
                and time.time() - folder.stat().st_mtime > 3600:
            _music_dup_remove(folder)


def _music_index_fallback(path: str, ino_key: tuple | None) -> list[tuple[str, str]]:
    """Rueckfall fuer media.music_find_tracks(): Music.app-Eintraege einer Datei
    ueber Pfad bzw. Inode im Bibliotheks-Index (liest ihn beim ersten Mal, ~22 s).
    Gebraucht, wenn Music.app den Track unter einem alten Namen fuehrt."""
    hits = MUSIC_INDEX.lookup(path, ino_key)
    if hits:
        audit_log.log("music-gefunden-ueber-pfad", path,
                      "Name in Music.app: " + " / ".join(dict.fromkeys(t["name"] for t in hits)))
    return [(t["pid"], t["path"]) for t in hits]


def _music_refresh_paths(cfg: dict, relocate: bool = True) -> dict:
    """Pfade aller Music.app-Tracks auffrischen: nach einem frischen Lesen des
    Index (MUSIC_INDEX.get(max_age=0), das loest das Umsortieren geaenderter
    Dateien aus) die dabei umbenannten ueber die Inode nachziehen, dann Zeilen aus
    music_added, deren Datei schon vorher fehlte, wie Auto-Relocate suchen
    (scanner.find_moved(), nur eindeutige Treffer). Rekordbox zieht _music_relink()
    nach bzw. merkt vor. Vorher MUSIC_INDEX.get() aufrufen; nie unter
    _Handler.lock. relocate=False: nur die Inode-Paare (der Aufrufer hat direkt
    davor schon gesucht). Liefert {"relinked", "unmatched", "ambiguous", "rekordbox"}."""
    rb_out: list[dict] = []
    relinked = MUSIC_INDEX.relink_now(cfg, rb_out=rb_out)
    conn = db_mod.connect(cfg)
    try:
        rows = [dict(r) for r in conn.execute(
            "SELECT f.path, f.size, f.duration_s, f.artist, f.title FROM files f "
            "JOIN music_added m ON m.path = f.path")]
        known = {r["path"] for r in conn.execute("SELECT path FROM files")}
    finally:
        conn.close()
    missing = [r for r in rows if not os.path.exists(r["path"])] if relocate else []
    unmatched: list[str] = []
    ambiguous: list[str] = []
    if missing:
        found = scanner.find_moved(cfg, missing, known)
        # Music.app benennt nur um, das Format bleibt. Ein Treffer mit anderer Endung
        # ist eine andere Datei (Rekordbox' Analyse haengt am Encoding) -- nicht
        # umschreiben, er bleibt unter 'unmatched' stehen.
        pairs = {o: n for o, n in found["matches"].items()
                 if os.path.splitext(o)[1].lower() == os.path.splitext(n)[1].lower()}
        for old, new in pairs.items():
            audit_log.log("music-umsortiert", new, f"vorher {old} (Auto-Relocate)")
        if pairs:
            relinked += _music_relink(cfg, pairs, rb_out=rb_out)
        ambiguous = sorted(found.get("ambiguous") or {})
        unmatched = [r["path"] for r in missing
                     if r["path"] not in pairs and r["path"] not in found.get("ambiguous", {})]
    running = [rb for rb in rb_out if rb.get("running")]
    rekordbox = running[-1] if running else (rb_out[0] if rb_out else None)
    return {"relinked": relinked, "unmatched": unmatched, "ambiguous": ambiguous,
            "rekordbox": rekordbox}


def _music_tags_apply(items: list[dict]) -> dict[str, dict]:
    """Ein osascript-Lauf fuer alle Eintraege, danach DB nachziehen: hat
    Music.app die Datei umsortiert, wird die Zeile umgeschrieben (db.move_path),
    sonst Groesse/mtime/Tags nachgelesen (Music.app schreibt die gesetzten Werte
    in die Datei zurueck). Antwort je Pfad: {"status": ok|missing|error,
    "new": neuer Pfad (nur bei Umsortieren), "error"}."""
    cfg = cfgmod.load()
    pids: list[list[str]] = []
    try:
        locations = media.music_update_tracks(items, pids, fallback=_music_index_fallback)
    except Exception as exc:                             # noqa: BLE001
        return {it["path"]: {"status": "error", "error": str(exc)} for it in items}
    pids += [[] for _ in range(len(items) - len(pids))]
    pid_of = {it["path"]: p for it, p in zip(items, pids)}
    results: dict[str, dict] = {}
    moves: list[tuple[str, str]] = []
    touched: list[str] = []
    for item, loc in zip(items, locations):
        path = item["path"]
        if loc is None:
            # Weder ueber Titel noch ueber Pfad/Inode gefunden: frueher ganz
            # still, der Track blieb in Music.app auf dem alten Stand.
            audit_log.log("music-nicht-gefunden", path, "Tag-Abgleich: "
                          + ", ".join(sorted(item["fields"])))
            results[path] = {"status": "missing"}
            continue
        audit_log.log("music-tags", path, ", ".join(
            sorted(item["fields"]) + ([f"cover:{item['cover']['op']}"] if item.get("cover") else [])))
        loc = unicodedata.normalize("NFC", loc)
        if db_mod.path_norm_key(loc) != db_mod.path_norm_key(path) and os.path.isfile(loc):
            moves.append((path, loc))
            results[path] = {"status": "ok", "new": loc}
        else:
            touched.append(path)
            results[path] = {"status": "ok"}
    if moves:
        MUSIC_INDEX.invalidate()  # Pfade in Music.app geaendert -> Index veraltet (_music_dates_checked())
    # Music.app sortiert oft erst nach diesem Lauf um (siehe _MusicLateMoves).
    MUSIC_LATE.watch([(p, pid_of.get(p) or []) for p in touched])
    if not moves and not touched:
        return results
    moved: list[tuple[str, str]] = []
    with _Handler.lock:
        conn = db_mod.connect(cfg)
        try:
            rekordbox_before = db_mod.rekordbox_known_paths(conn)
            for path in touched:
                db_mod.refresh_external(conn, path)
            for old, new in moves:
                if db_mod.move_path(conn, old, new):
                    audit_log.log("verschoben", new, f"vorher {old} (Music.app)")
                    moved.append((old, new))
                else:
                    results[old] = {"status": "ok"}
            if moved:
                MUSIC_TAGS.moved(dict(moved))  # neue Vormerkung am alten Pfad umhaengen
        finally:
            conn.close()
        _Handler._invalidate_path(*touched, *(p for m in moves for p in m))
        REPORT.mark_dirty(cfg)
    rb_moves = [{"path": new, "prior_path": old} for old, new in moved if old in rekordbox_before]
    if rb_moves:
        rb = _rekordbox_relocate(cfg, rb_moves)
        for old, new in moved:
            if old in rekordbox_before:
                results[old]["rekordbox"] = rb
    return results


def _music_relink(cfg: dict, pairs: dict[str, str], synced: list[str] = (),
                  rb_out: list | None = None) -> list[dict]:
    """DB-Zeilen von Music.app umsortierter Dateien umschreiben ({alt: neu}) und
    die Zeilen im Format von /api/relink liefern ({"old", "new", "row"}).
    'synced' = von Music.app beschriebene Pfade: was davon nicht verschoben
    wurde, bekommt Groesse/mtime/Tags nachgelesen. Gemeinsam fuer das
    Zusammenfuehren (_apply_music_moves()) und die Nachkontrolle
    (_MusicLateMoves) und das Lesen des Bibliotheks-Index (_MusicIndex). Zieht
    Rekordbox nach; dessen Ergebnis haengt an 'rb_out' (Liste), wenn uebergeben.
    Nie unter _Handler.lock aufrufen."""
    relinked: list[dict] = []
    done: list[tuple[str, str]] = []
    changed = False
    with _Handler.lock:
        conn = db_mod.connect(cfg)
        try:
            rekordbox_before = db_mod.rekordbox_known_paths(conn)
            # Nicht verschoben, aber von Music.app beschrieben: Groesse/mtime
            # nachziehen, sonst misst der naechste Scan die Datei ohne Not neu.
            for p in synced:
                if p not in pairs:
                    changed = db_mod.refresh_external(conn, p) or changed
            for old, new in pairs.items():
                if db_mod.move_path(conn, old, new):
                    audit_log.log("verschoben", new, f"vorher {old} (Music.app)")
                    done.append((old, new))
            if done:
                MUSIC_TAGS.moved(dict(done))  # Vormerkungen am alten Pfad umhaengen
                rows = _Handler._compact_rows(conn, cfg, [n for _, n in done])
                relinked = [{"old": o, "new": n, "row": row}
                            for (o, n), row in zip(done, rows) if row is not None]
        finally:
            conn.close()
        _Handler._invalidate_path(*synced, *pairs.keys(), *pairs.values())
        if done or changed:
            _auth_cache.clear()
            REPORT.mark_dirty(cfg)
    if done:
        MUSIC_INDEX.invalidate()  # Pfade in Music.app geaendert (_music_dates_checked())
    rb_moves = [{"path": n, "prior_path": o} for o, n in done if o in rekordbox_before]
    if rb_moves:
        rb = _rekordbox_relocate(cfg, rb_moves)
        if rb_out is not None:
            rb_out.append(rb)
    return relinked


class _MusicLateMoves:
    """
    Nachkontrolle nach einem Tag-Abgleich mit Music.app.

    Music.app sortiert eine Datei ihres Medienordners nach geaenderten Tags
    (Interpret/Album/Titel) um -- aber oft erst Sekunden NACH dem Setzen. Das
    'location', das music_update_tracks() direkt danach liest, nennt dann noch
    den alten Pfad, die DB blieb darauf stehen. Die Oberflaeche zeigte den Track
    weiter als vorhanden (gone steckt fest im gebackenen Report), erst nach dem
    naechsten Start stand er als "Datei fehlt" da. An echtem Material: rund ein
    Viertel der Umsortierungen kam erst nach dem Abgleich (Protokoll, 11/2026).

    watch() merkt Pfade vor, die der Abgleich am alten Ort gelassen hat. Ein
    Thread prueft zu den Zeitpunkten CHECKS_S (ab Vormerken), ob die Datei noch
    dort liegt. Ist sie weg: erst Music.app nach dem Ort der bekannten persistent
    IDs fragen (music_locations(), mit Inode-Abgleich, Umsortieren ist ein
    Umbenennen auf demselben Volume), sonst wie Auto-Relocate suchen
    (scanner.find_moved()). Umgeschrieben wird ueber _music_relink(). Der Client
    holt die Ergebnisse ueber /api/music-late-moves ab (since/seq), solange
    'watching' > 0 -- ohne Client ist die DB trotzdem richtig.
    """
    CHECKS_S = (1.5, 4.0, 8.0, 15.0, 30.0, 60.0)
    _KEEP = 500

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._entries: dict[str, dict] = {}
        self._results: list[tuple[int, dict]] = []
        self._seq = 0
        self._watcher: threading.Thread | None = None

    def watch(self, items) -> None:
        """items: [(pfad, [persistent IDs])]. Erneutes Vormerken startet die Frist neu."""
        now = time.monotonic()
        with self._lock:
            for path, pids in items:
                try:
                    ino = os.stat(path).st_ino
                except OSError:
                    ino = None       # schon weg: gleich beim ersten Termin suchen
                prev = self._entries.get(path) or {}
                self._entries[path] = {"t0": now, "step": 0, "ino": ino or prev.get("ino"),
                                       "pids": list(pids) or prev.get("pids") or []}
            if self._entries and self._watcher is None:
                self._watcher = threading.Thread(target=self._watch, daemon=True,
                                                 name="music-late-moves")
                self._watcher.start()

    def since(self, seq: int) -> dict:
        with self._lock:
            return {"seq": self._seq, "watching": len(self._entries) + MUSIC_LATE_ADDS.count(),
                    "relinked": [r for s, r in self._results if s > seq]}

    def cursor(self) -> dict:
        with self._lock:
            return {"seq": self._seq, "watching": len(self._entries) + MUSIC_LATE_ADDS.count()}

    def publish(self, relinked: list[dict]) -> None:
        """Anderswo gefundene Umbenennungen (_MusicIndex) fuer den Client ablegen."""
        with self._lock:
            for r in relinked:
                self._seq += 1
                self._results.append((self._seq, r))
            del self._results[:-self._KEEP]

    def _watch(self) -> None:
        while True:
            time.sleep(0.5)
            now = time.monotonic()
            gone: dict[str, dict] = {}
            with self._lock:
                if not self._entries:
                    self._watcher = None
                    return
                for path, e in list(self._entries.items()):
                    if now - e["t0"] < self.CHECKS_S[e["step"]]:
                        continue
                    if not os.path.exists(path):
                        gone[path] = self._entries.pop(path)
                        continue
                    e["step"] += 1
                    if e["step"] >= len(self.CHECKS_S):
                        del self._entries[path]
            if gone:
                try:
                    self._resolve(gone)
                except Exception as exc:                 # noqa: BLE001
                    errlog.log("music-late-moves", exc)

    def _resolve(self, gone: dict[str, dict]) -> None:
        cfg = cfgmod.load()
        conn = db_mod.connect(cfg)
        try:
            rows = {p: db_mod.row_for_path(conn, p) for p in gone}
        finally:
            conn.close()
        # Zeile schon weg (Papierkorb) oder anderweitig umgeschrieben: nichts zu tun.
        gone = {p: e for p, e in gone.items() if rows.get(p) is not None}
        if not gone:
            return
        pairs: dict[str, str] = {}
        pids = [pid for e in gone.values() for pid in e["pids"]]
        if pids:
            try:
                locs = media.music_locations(pids)
            except Exception as exc:                     # noqa: BLE001
                errlog.log("music-late-moves", exc)
                locs = {}
            for path, e in gone.items():
                for pid in e["pids"]:
                    loc = locs.get(pid)
                    if not loc or db_mod.path_norm_key(loc) == db_mod.path_norm_key(path):
                        continue
                    try:
                        same = e["ino"] is None or os.stat(loc).st_ino == e["ino"]
                    except OSError:
                        same = False
                    if same:
                        pairs[path] = loc
                        break
        rest = [p for p in gone if p not in pairs]
        if rest:
            conn = db_mod.connect(cfg)
            try:
                known = {r["path"] for r in conn.execute("SELECT path FROM files")}
            finally:
                conn.close()
            missing = [{"path": p, "size": rows[p]["size"], "duration_s": rows[p]["duration_s"],
                        "artist": rows[p]["artist"], "title": rows[p]["title"]} for p in rest]
            try:
                pairs.update(scanner.find_moved(cfg, missing, known)["matches"])
            except Exception as exc:                     # noqa: BLE001
                errlog.log("music-late-moves", exc)
        if not pairs:
            return
        self.publish(_music_relink(cfg, pairs))


MUSIC_LATE = _MusicLateMoves()


class _MusicLateAdds:
    """
    Nachkontrolle, wenn Music.app beim Hinzufuegen das Zeitlimit reisst (offener
    Dialog, Abgleich mit iCloud): es nimmt die Dateien dann oft trotzdem noch an. Die
    Zeile stuende weiter auf der eigenen Kopie, die von Music.app angelegte Datei
    erschiene unter "Neue Dateien", ein Aufnehmen legte den Track doppelt an.

    Zu den Zeitpunkten CHECKS_S wird die Mediathek gelesen. Uebernommen wird nur ein
    Track, der seit dem Aufruf dazukam, keine Zeile hat und nachweislich derselbe Ton
    ist (placement.outcome()); umgesetzt wie sonst ueber _Handler._music_settle().
    Nur im Speicher: nach einem Neustart bleibt es beim gemeldeten Fehler.
    """
    CHECKS_S = (30.0, 120.0, 600.0)

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._entries: dict[str, dict] = {}
        self._watcher: threading.Thread | None = None

    def count(self) -> int:
        with self._lock:
            return len(self._entries)

    def watch(self, items, started: float) -> None:
        """items: [(pfad, placement.identity() von vorher, eigene Kopie in den
        Papierkorb legen?)], started = Unix-Zeit vor dem Aufruf."""
        with self._lock:
            for path, before, trash in items:
                self._entries[path] = {"t0": time.monotonic(), "step": 0, "before": before,
                                       "trash": trash, "started": started}
            if self._entries and self._watcher is None:
                self._watcher = threading.Thread(target=self._watch, daemon=True,
                                                 name="music-late-adds")
                self._watcher.start()

    def _watch(self) -> None:
        while True:
            time.sleep(1.0)
            now = time.monotonic()
            with self._lock:
                if not self._entries:
                    self._watcher = None
                    return
                due = {p: e for p, e in self._entries.items()
                       if now - e["t0"] >= self.CHECKS_S[e["step"]]}
            if not due:
                continue
            try:
                done = self.check(due)
            except Exception as exc:                     # noqa: BLE001
                errlog.log("music-late-adds", exc)
                done = set()
            with self._lock:
                for path, e in due.items():
                    e["step"] += 1
                    # Inzwischen neu vorgemerkt (zweiter Versuch): der neue Eintrag bleibt.
                    if self._entries.get(path) is e and (path in done or e["step"] >= len(self.CHECKS_S)):
                        del self._entries[path]

    @staticmethod
    def check(entries: dict[str, dict]) -> set[str]:
        """Einmal nachsehen, liefert die erledigten Pfade."""
        cfg = cfgmod.load()
        if not cfg.get("external_music"):
            return set(entries)
        # Vor der Sperre: liest die ganze Mediathek.
        tracks = [t for t in MUSIC_INDEX.get(0) if t["path"]]
        key = db_mod.path_norm_key
        in_music = {key(t["path"]) for t in tracks}
        done: set[str] = set()
        with _Handler._add_lock:
            for path, e in entries.items():
                conn = db_mod.connect(cfg)
                try:
                    if db_mod.row_for_path(conn, path) is None:
                        continue                         # wird noch gemessen
                    if db_mod.is_music_added(conn, path):
                        done.add(path)                   # ein spaeterer Versuch hat geklappt
                        continue
                    rows = {key(r["path"]) for r in conn.execute("SELECT path FROM files")}
                finally:
                    conn.close()
                new = path if key(path) in in_music else ""
                if not new:
                    for t in tracks:
                        # Zwei Minuten Luft: Music.app rundet und fuehrt eigene Zeiten.
                        if (t["added"] or 0) < e["started"] - 120 or key(t["path"]) in rows:
                            continue
                        kind = placement.outcome(path, e["before"], t["path"])
                        if kind == "copied" and placement.edited(path, e["before"]):
                            # Inzwischen bearbeitet: die eigene Datei gilt, nicht Music.apps aeltere Kopie.
                            if _Handler._ingest_drop_music_copy(cfg, path, t["path"], [t["pid"]]):
                                new = path
                            break
                        if kind in ("copied", "moved"):
                            new, ok = _Handler._music_settle(
                                cfg, path, {"new": t["path"], "kind": kind, "error": ""}, e["trash"])
                            if not ok:
                                new = ""
                            break
                if not new:
                    continue
                done.add(path)
                audit_log.log("import", path, "Music-Bibliothek (verspaetet)")
                with _Handler.lock:
                    conn = db_mod.connect(cfg)
                    try:
                        # Vor dem Umzug: move_path() nimmt die Markierung mit.
                        db_mod.mark_music_added(conn, [path])
                    finally:
                        conn.close()
                if new != path:
                    MUSIC_LATE.publish(_music_relink(cfg, {path: new}))
        return done


MUSIC_LATE_ADDS = _MusicLateAdds()


# Ein Wiederfinden-Lauf ueber neue Dateien zur Zeit (Hintergrund und Aufnehmen):
# beide lesen ohne Lock und schreiben danach -- nacheinander sieht der zweite
# die Zuordnung des ersten.
_NEW_RELINK_LOCK = threading.Lock()


class _NewFilesRelinker:
    """
    Verschoben/umbenannt statt neu -- BEVOR eine Datei unter "Neue Dateien"
    erscheint (Nutzervorgabe). Frueher lief die Zuordnung erst beim Klick auf
    "Aufnehmen": eine in Finder umbenannte Datei stand vorher als neu da und
    verschwand dann wieder.

    NEW_FILES meldet jede Aenderung der Liste (kick()); nach QUIET_S Ruhe prueft
    ein Thread alle fertigen Dateien auf einmal gegen Zeilen mit fehlender Datei
    (_Handler._ingest_relink() = jobs.find_relinks() + apply_relinks() +
    _relink_followup(), derselbe Weg wie beim Aufnehmen). Pool = alle fertigen
    Dateien, sonst waere "eindeutig" wertlos; noch nicht stabile werden bis
    MAX_WAIT_S abgewartet. Gepruefte markiert NEW_FILES.mark_checked(), erst
    dann zaehlt snapshot() sie als neu. Waehrend eines Scans wird gewartet (der
    ordnet selbst zu). Ergebnisse holt der Client ueber /api/new-files?since=.
    """
    QUIET_S = 1.0
    POLL_S = 2.0
    MAX_WAIT_S = 30.0
    IDLE_EXIT_S = 300.0
    _KEEP = 500

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._event = threading.Event()
        self._thread: threading.Thread | None = None
        self._results: list[tuple[int, dict]] = []
        self._seq = 0
        # Nach dem Umzug neu gemessen (_after_move()), siehe _get_new_files().
        self.remeasured: tuple[str, ...] = ()

    def kick(self) -> None:
        self._event.set()
        with self._lock:
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, daemon=True,
                                                name="newfiles-relink")
                self._thread.start()

    def since(self, seq: int | None) -> dict:
        with self._lock:
            out = {"relinked_seq": self._seq}
            if seq is not None:
                out["relinked"] = [r for s, r in self._results if s > seq]
            return out

    def publish(self, moved: list[dict]) -> None:
        with self._lock:
            for m in moved:
                self._seq += 1
                self._results.append((self._seq, m))
            del self._results[:-self._KEEP]

    def _run(self) -> None:
        try:
            while True:
                # Ruhe abwarten: ein Kopiervorgang meldet viele Dateien nacheinander.
                while True:
                    self._event.clear()
                    if not self._event.wait(self.QUIET_S):
                        break
                started = time.monotonic()
                while True:
                    try:
                        done = self._pass(time.monotonic() - started >= self.MAX_WAIT_S)
                    except Exception as exc:             # noqa: BLE001
                        errlog.log("Neue Dateien: verschoben pruefen", exc)
                        # Nie dauerhaft zurueckhalten: das Aufnehmen prueft ohnehin
                        # nochmal. Ohne Datenbank (relink_pool() kann am selben
                        # Fehler scheitern) alle Eintraege freigeben.
                        try:
                            NEW_FILES.mark_checked(NEW_FILES.relink_pool()[1])
                        except Exception as exc2:        # noqa: BLE001
                            errlog.log("Neue Dateien: verschoben pruefen", exc2)
                            NEW_FILES.mark_all_checked()
                        done = True
                    if done and not NEW_FILES.unchecked():
                        break
                    if self._event.is_set():
                        break
                    if time.monotonic() - started > self.IDLE_EXIT_S:
                        break                            # bleibt haengen (leere Datei o. ae.)
                    time.sleep(self.POLL_S)
                if not self._event.is_set():
                    with self._lock:
                        if not self._event.is_set():
                            self._thread = None
                            return
        except Exception as exc:                         # noqa: BLE001
            errlog.log("Neue Dateien: Wiederfinden-Thread", exc)
            with self._lock:
                self._thread = None

    def _pass(self, waited: bool) -> bool:
        """Ein Durchgang. True = alles Fertige geprueft."""
        if SCAN.is_running() or migrate.active():
            return False
        ready, unchecked, waiting = NEW_FILES.relink_pool()
        if waiting and not waited:
            return False
        if not unchecked:
            return not waiting
        cfg = cfgmod.load()
        pool = [p for p in ready if scanner.is_library_file(cfg, p)]
        helper = _Handler.__new__(_Handler)    # _ingest_relink() braucht keinen Request
        moved = helper._ingest_relink(cfg, pool)
        NEW_FILES.mark_checked(unchecked)
        if moved:
            self.publish(moved)
        return not waiting


NEW_FILES_RELINK = _NewFilesRelinker()


def _scan_tags_written(cfg: dict, path: str, fields: dict) -> None:
    """Der Scan-Schritt Genre/Stimmung/BPM/Tonart hat Tags in eine Datei
    geschrieben (jobs._analyse_genremood()): fuer Music.app vormerken, wie
    _Handler._queue_music_tags() nach den Analysen der Tabelle. Nur fuer dort
    importierte Tracks; abgeschickt wird gebuendelt (_MusicTagSync)."""
    if not fields or not cfg.get("external_music"):
        return
    conn = db_mod.connect(cfg)
    try:
        row = conn.execute(
            "SELECT f.title AS title FROM files f JOIN music_added m ON m.path = f.path "
            "WHERE f.path = ?", (path,)).fetchone()
    finally:
        conn.close()
    if row is None:
        return
    title = row["title"] or ""
    MUSIC_TAGS.add(path, title, title, fields)


def _remeasure_replaced(cfg: dict, moves: list[tuple[str, str]]) -> list[str]:
    """Nach einem Relink: (neuer Pfad, bisherige Audio-Kennung der Zeile). Liegt am
    neuen Ort eine ANDERE Aufnahme (Treffer nur ueber Tags + Dauer, z. B. eine
    bessere Fassung desselben Stuecks), wird sie sofort neu gemessen -- move_path()
    schreibt Groesse/mtime der neuen Datei fest, der naechste Scan hielte sie sonst
    fuer aktuell und Verdikt, Cutoff, Wellenform und Beatgrid der alten Datei
    blieben stehen. run_scan() verwirft dabei die Messungen aus db._AUDIO_TABLES.
    Ausserhalb von self.lock aufrufen (ffmpeg). Liefert die neu gemessenen Pfade."""
    changed = []
    for new_path, old_hash in moves:
        if not old_hash:
            continue
        fresh = media.audio_fingerprint(new_path)
        if fresh and fresh != old_hash:
            changed.append(new_path)
    if changed:
        try:
            jobs.run_scan(cfg, paths=changed, force=True)
        except Exception as exc:                          # noqa: BLE001
            errlog.log("relink-neumessung", exc)
    return changed


def _note_relocate_result(cfg: dict, result: dict, why: str) -> None:
    """Ergebnis von rekordbox.update_relocated_tracks() festhalten: ContentIDs
    merken, alles protokollieren. 'Nicht gefunden' und 'doppelt' liefen frueher
    still durch -- der Track stand danach in Rekordbox als fehlend, ohne dass
    TrackTab ihn je wieder erwaehnte. Sie stehen jetzt im Protokoll und in der
    Antwort; behoben werden sie ueber "Rekordbox abgleichen" -> Pfade korrigieren
    (_post_rekordbox_scan())."""
    ids = result.get("content_ids") or {}
    if ids:
        with _Handler.lock:
            conn = db_mod.connect(cfg)
            try:
                db_mod.mark_rekordbox_present(conn, list(ids), ids)
            finally:
                conn.close()
    for p in result.get("updated") or []:
        audit_log.log("rekordbox-korrigiert", p, why)
    for p in result.get("not_found") or []:
        audit_log.log("rekordbox-nicht-gefunden", p, why)
    for d in result.get("duplicates") or []:
        audit_log.log("rekordbox-doppelt", d["path"],
                      f"{why}: tote Zeile {d['stale_id']}, lebende {d['live_id']}")


def _rekordbox_same_audio(cfg: dict, moves: list[dict],
                          replaced=()) -> tuple[list[dict], list[dict]]:
    """Trennt Verschiebungen, die Rekordbox' Eintrag umziehen duerfen, von denen,
    die eine ANDERE Datei meinen: andere Dateiendung (Formatwechsel) oder andere
    Aufnahme (Kennung des Audioinhalts weicht ab, bzw. 'replaced' = vom Aufrufer
    schon als andere Aufnahme erkannt, siehe _remeasure_replaced()). Rekordbox'
    Beatgrid, Cues und Analyse haengen an der Kodierung -- ein umgebogener Pfad
    behielte sie, sie passten nicht mehr (Nutzervorgabe: dann nie umbiegen).
    Vergleich: gespeicherte audio_hash der Zeile (nach move_path() noch die der
    alten Datei, solange nicht neu gemessen) gegen media.audio_fingerprint() der
    neuen Datei (~0,1 s). Unbekannt auf einer Seite = gleich. Gleicher Pfad
    (prior_path == path) wird hier nicht beurteilt. Liefert (ok, abgelehnt mit
    'reason' format|audio)."""
    replaced = set(replaced or ())
    conn = db_mod.connect(cfg)
    try:
        hashes = {}
        for m in moves:
            row = db_mod.row_for_path(conn, m["path"])
            hashes[m["path"]] = (row["audio_hash"] or "") if row is not None else ""
    finally:
        conn.close()
    ok: list[dict] = []
    refused: list[dict] = []
    for m in moves:
        old, new = m.get("prior_path") or m["path"], m["path"]
        if old == new:
            ok.append(m)
            continue
        if os.path.splitext(old)[1].lower() != os.path.splitext(new)[1].lower():
            refused.append({**m, "reason": "format"})
            continue
        if new in replaced:
            refused.append({**m, "reason": "audio"})
            continue
        stored = hashes.get(new) or ""
        fresh = media.audio_fingerprint(new) if stored and os.path.isfile(new) else ""
        if stored and fresh and stored != fresh:
            refused.append({**m, "reason": "audio"})
            continue
        ok.append(m)
    return ok, refused


def _rekordbox_replace_plan(cfg: dict, path: str, content_id: str) -> dict:
    """Bereitet das Ersetzen EINES Rekordbox-Eintrags durch die neue Datei 'path' vor
    (ohne Lock, liest nur, misst): {"ok": True, "row", "prep", "mytags"} oder
    {"ok": False, "reason"}.

    Zeitachse: TrackTab dekodiert alte und neue Kodierung gleich (MP3 -> AAC an echtem
    Material 0 Samples Unterschied), nur Rekordbox' Versatz haengt am Format. Der
    Versatz des ALTEN Eintrags wird an seiner Wellenform (PWV3) gegen die neue Datei
    gemessen (rekordbox.content_lead()) -- die alte Datei ist meist schon weg. Scheitert
    die Messung, ist es nicht derselbe Ton (andere Fassung) und es wird nicht ersetzt.
    Was TrackTab hat, gilt zuerst (Bearbeitung, eigene Analyse); fehlt Grid/Phrasen,
    wird der alte Rekordbox-Stand uebernommen (gridstore.seed_from_rekordbox() mit
    diesem Versatz), Cues ohne Bearbeitung kommen vom alten Eintrag. Geschrieben wird
    alles mit dem Versatz der NEUEN Datei (_dj_rb_prepare(), wie Hinzufuegen)."""
    conn = db_mod.connect(cfg)
    try:
        row = db_mod.row_for_path(conn, path)
        edits = db_mod.get_dj_track(conn, path)
    finally:
        conn.close()
    if row is None or not os.path.isfile(path):
        return {"ok": False, "reason": "file"}
    state = rekordbox_mod.content_state(content_id)
    if not state.get("available"):
        raise RuntimeError(state.get("error") or "Rekordbox nicht lesbar")
    if not state.get("present"):
        return {"ok": False, "reason": "missing"}
    if anlzwrite_mod.lead_samples(path, row["codec_family"] or "") is None:
        return {"ok": False, "reason": "lead"}       # neue Datei: Versatz unbekannt
    own_cues = None
    if state.get("analysed"):
        mono, sr, _depth = anlzwrite_mod._decode(path)
        old = rekordbox_mod.content_lead(content_id, mono, sr)
        if old is None:
            return {"ok": False, "reason": "audio"}
        old_lead = old / sr
        gridstore.seed_from_rekordbox(cfg, path, lock=_Handler.lock, state=state,
                                      refresh=True, lead=old_lead)
        if edits["cues"] is None and state.get("cues"):
            own_cues = gridstore.cues_to_own(state["cues"], old_lead)
    elif state.get("cues") and edits["cues"] is None:
        # Nie analysiert, aber Cues: ohne Wellenform kein Versatz, die Cues lagen falsch.
        return {"ok": False, "reason": "audio"}
    helper = _Handler.__new__(_Handler)        # _dj_rb_prepare() braucht keinen Request
    prep = helper._dj_rb_prepare(path, "add", ["grid", "phrases", "cues"], row, cfg,
                                 own_cues=own_cues)
    return {"ok": True, "row": row, "prep": prep,
            "mytags": _mytag_items(cfg, [path]).get(path)}


_REPLACE_REASONS = {"file": "Datei fehlt", "missing": "alter Eintrag nicht mehr in Rekordbox",
                    "lead": "Versatz der neuen Datei unbekannt",
                    "audio": "nicht derselbe Ton wie der alte Eintrag"}


def _rekordbox_replace(cfg: dict, items: list[dict]) -> dict:
    """_replace_in_rekordbox() mit einer Sicherung fuer alle Tracks zusammen."""
    with rekordbox_mod.shared_session():
        return _replace_in_rekordbox(cfg, items)


def _drive_missing(path: str) -> bool:
    """Liegt die Datei auf einem Laufwerk, das gerade nicht angeschlossen ist? Dann ist sie
    nicht geloescht, und Vorgemerktes muss warten."""
    volume = fullbackup._volume_of(path)
    return bool(volume) and not os.path.exists(f"/Volumes/{volume}")


def _replace_in_rekordbox(cfg: dict, items: list[dict]) -> dict:
    """Rekordbox-Eintraege durch neue Dateien ersetzen statt umzubiegen (Formatwechsel,
    Neukodierung, Nutzervorgabe): items = [{path (neu), prior_path, content_id?}].
    Neu anlegen mit TrackTabs Grid/Phrasen/Cues, Playlisten/My Tags/Verlauf uebernehmen,
    alten Eintrag weich entfernen (rekordbox.replace_track()). Laeuft Rekordbox, wird in
    rekordbox_replace_pending vorgemerkt und "Rekordbox abgleichen" holt es nach.
    Nicht ersetzbare (siehe _rekordbox_replace_plan()) bleiben in Rekordbox stehen, der
    neue Pfad verliert Praesenz + ID. Nie unter _Handler.lock.
    Liefert {"running", "replaced": [...], "refused": [{path, prior_path, reason}],
    "queued", "pending", "errors": {pfad: text}}."""
    conn = db_mod.connect(cfg)
    try:
        ids = db_mod.rekordbox_content_ids(conn, [i["path"] for i in items])
    finally:
        conn.close()
    todo = []
    lookup = [i.get("prior_path") or i["path"] for i in items
              if not (i.get("content_id") or ids.get(i["path"]))]
    try:
        by_path = rekordbox_mod.resolve_content_ids(lookup) if lookup else {}
    except Exception:                                    # noqa: BLE001
        by_path = {}
    for i in items:
        cid = i.get("content_id") or ids.get(i["path"]) or by_path.get(i.get("prior_path") or i["path"])
        todo.append({"path": i["path"], "prior_path": i.get("prior_path") or i["path"],
                     "content_id": str(cid) if cid else None})
    out: dict = {"running": False, "replaced": [], "refused": [], "errors": {}}
    if rekordbox_mod.is_running() or rekordbox_mod.agent_running():
        with _Handler.lock:
            conn = db_mod.connect(cfg)
            try:
                db_mod.rekordbox_replace_pending_add(conn, todo)
                out.update(running=True, queued=len(todo),
                           pending=db_mod.rekordbox_pending_count(conn)
                           + db_mod.rekordbox_stem_pending_count(conn))
            finally:
                conn.close()
        for t in todo:
            audit_log.log("rekordbox-ersetzen-vorgemerkt", t["path"], f"alt {t['prior_path']}")
        return out
    done: list[str] = []
    for t in todo:
        path = t["path"]
        try:
            if _drive_missing(path):
                raise RuntimeError("Das Laufwerk mit der Datei ist nicht angeschlossen.")
            if not t["content_id"]:
                plan = {"ok": False, "reason": "missing"}
            else:
                plan = _rekordbox_replace_plan(cfg, path, t["content_id"])
            if not plan["ok"]:
                out["refused"].append({**t, "reason": plan["reason"]})
                done.append(path)
                continue
            prep = plan["prep"]
            with _Handler._rekordbox_lock:
                res = rekordbox_mod.replace_track(
                    t["content_id"], path, plan["row"], prep["cues"], beats=prep["beats"],
                    phrases=prep["phrases"], lead=prep["lead"],
                    audio_start_ms=prep["audio_start_ms"], vocals=prep["vocals"],
                    mytags=plan["mytags"])
        except rekordbox_mod.RekordboxRunning:
            # Zwischendurch gestartet: Rest vormerken.
            rest = [x for x in todo if x["path"] not in done and x["path"] not in
                    {r["path"] for r in out["replaced"]}]
            with _Handler.lock:
                conn = db_mod.connect(cfg)
                try:
                    db_mod.rekordbox_replace_pending_add(conn, rest)
                finally:
                    conn.close()
            out.update(running=True, queued=len(rest))
            break
        except Exception as exc:                          # noqa: BLE001
            out["errors"][path] = str(exc)
            errlog.log("rekordbox-ersetzen", exc)
            audit_log.log("rekordbox-ersetzen-fehler", path, str(exc)[:200])
            continue
        if res.get("status") != "replaced":
            reason = "duplicate" if res.get("status") == "duplicate" else "missing"
            out["refused"].append({**t, "reason": reason})
            done.append(path)
            continue
        helper = _Handler.__new__(_Handler)
        names = ["grid", "phrases", "cues"]
        helper._dj_rb_after(path, "add", names, {"written": res["written"],
                                                  "content_id": res["content_id"]}, cfg)
        if plan["mytags"] is not None and isinstance(res.get("mytags"), dict) \
                and "error" not in res["mytags"]:
            _mytag_set_base(cfg, {path: plan["mytags"].get("names") or []})
        wavedetail_mod.forget(path)
        moved = ", ".join(f"{k} {v}" for k, v in (res.get("moved") or {}).items()) or "keine"
        audit_log.log("rekordbox-ersetzt", path,
                      f"vorher {res.get('old_path') or t['prior_path']} (ID {res['old_id']} -> "
                      f"{res['content_id']}), {'/'.join(res['written']) or 'nur Tags'}, uebernommen: {moved}")
        out["replaced"].append({"path": path, "prior_path": t["prior_path"],
                                "content_id": res["content_id"], "written": res["written"],
                                "moved": res.get("moved") or {}})
        done.append(path)
    refused_paths = [r["path"] for r in out["refused"]]
    with _Handler.lock:
        conn = db_mod.connect(cfg)
        try:
            db_mod.rekordbox_replace_pending_clear(conn, done)
            for p in refused_paths:
                conn.execute("DELETE FROM rekordbox WHERE path = ?", (p,))
                conn.execute("DELETE FROM rekordbox_ids WHERE path = ?", (p,))
            conn.commit()
            out["pending"] = (db_mod.rekordbox_pending_count(conn)
                              + db_mod.rekordbox_stem_pending_count(conn))
        finally:
            conn.close()
    for r in out["refused"]:
        audit_log.log("rekordbox-nicht-ersetzt", r["path"],
                      f"{_REPLACE_REASONS.get(r['reason'], r['reason'])}, Rekordbox behaelt {r['prior_path']}")
    if out["replaced"] or refused_paths:
        _auth_cache.clear()
        REPORT.mark_dirty(cfg)
    return out


def _rekordbox_relocate(cfg: dict, moves: list[dict], replaced=()) -> dict:
    """Rekordbox' eigene Zeile (FolderPath + Tags) verschobener Tracks
    nachziehen -- gemeinsam fuer /api/relink, den Music-Tag-Abgleich und den
    Formatwechsel. Laeuft Rekordbox, wird in der Datenbank vorgemerkt
    (rekordbox_pending mit prior_path, wie beim Umbenennen) und "Rekordbox
    abgleichen" holt es nach: {"running": True, "queued": n, "pending": gesamt}.
    Frueher lag die offene Korrektur nur im Browser und ging mit dem Neuladen
    verloren. Nach db.move_path() aufrufen, nie unter _Handler.lock.

    Umgebogen wird nur dieselbe Aufnahme im selben Format (_rekordbox_same_audio()).
    Eine andere Kodierung wird ersetzt (_rekordbox_replace(), Ergebnis unter
    'replace'); was sich nicht sicher ersetzen laesst, bleibt in Rekordbox stehen und
    steht unter 'refused' ([{path, prior_path, reason}])."""
    moves, refused = _rekordbox_same_audio(cfg, moves, replaced)
    # Andere Kodierung: ersetzen statt umbiegen (_rekordbox_replace()); was sich nicht
    # sicher ersetzen laesst, bleibt in Rekordbox stehen (dort 'refused').
    replace = _rekordbox_replace(cfg, refused) if refused else None
    refused_out = (replace or {}).get("refused") or []
    if not moves:
        out = {"running": bool(replace and replace.get("running")), "updated": [], "not_found": [],
               "duplicates": [], "errors": {}, "content_ids": {}, "refused": refused_out,
               "replace": replace}
        if replace and replace.get("running"):
            out.update(queued=replace.get("queued", 0), pending=replace.get("pending", 0), moves=[])
        return out
    conn = db_mod.connect(cfg)
    try:
        metadata = {m["path"]: db_mod.row_for_path(conn, m["path"]) for m in moves}
        metadata = {k: v for k, v in metadata.items() if v is not None}
        # Die gemerkte ContentID ist mit move_path() schon zum neuen Pfad gewandert.
        ids = db_mod.rekordbox_content_ids(conn, [m["path"] for m in moves])
    finally:
        conn.close()
    moves = [{**m, "content_id": m.get("content_id") or ids.get(m["path"])} for m in moves]
    try:
        with _Handler._rekordbox_lock:
            result = rekordbox_mod.update_relocated_tracks(moves, metadata)
        _note_relocate_result(cfg, result, "nach Verschiebung")
        return {"running": False, **result, "refused": refused_out, "replace": replace}
    except rekordbox_mod.RekordboxRunning:
        with _Handler.lock:
            conn = db_mod.connect(cfg)
            try:
                for m in moves:
                    if m["prior_path"] != m["path"]:
                        db_mod.rekordbox_pending_add_rename(conn, m["path"], m["prior_path"])
                    else:
                        # Gleicher Pfad, neuer Inhalt (Formatwechsel ALAC -> AAC).
                        db_mod.rekordbox_pending_add(conn, [m["path"]])
                pending = (db_mod.rekordbox_pending_count(conn)
                           + db_mod.rekordbox_stem_pending_count(conn))
            finally:
                conn.close()
        # "moves" bleibt leer: aeltere Aufrufer lasen daraus die Wiederholung.
        return {"running": True, "queued": len(moves) + ((replace or {}).get("queued") or 0),
                "pending": pending, "moves": [], "refused": refused_out, "replace": replace}


def _rekordbox_forget(cfg: dict, paths: list[str], session: str = "") -> dict | None:
    """In den Papierkorb gelegte Tracks auch aus Rekordbox' Sammlung nehmen (wie
    dort "Von der Sammlung entfernen", rekordbox.remove_from_collection(): weich
    geloescht, Analysedateien nach backup/). Nur bei eingerichtetem Rekordbox.
    Laeuft Rekordbox, wird vorgemerkt und "Rekordbox abgleichen" holt es nach.
    Nie unter _Handler.lock aufrufen. None = Rekordbox nicht eingerichtet bzw.
    Track dort unbekannt; sonst {"removed": n} | {"queued": n, "pending": gesamt}
    | {"error": text}."""
    if not paths or not cfg.get("external_rekordbox"):
        return None
    try:
        ids = rekordbox_mod.resolve_content_ids(paths)      # nur lesen, geht immer
    except Exception as exc:                             # noqa: BLE001
        errlog.quiet("server.rekordbox_forget", exc)
        return {"error": str(exc)}
    if not ids:
        return None
    try:
        with rekordbox_mod.backup_session(session), _Handler._rekordbox_lock:
            result = rekordbox_mod.remove_from_collection(list(ids.values()))
    except rekordbox_mod.RekordboxRunning:
        with _Handler.lock:
            conn = db_mod.connect(cfg)
            try:
                db_mod.rekordbox_remove_pending_add(conn, list(ids))
                pending = (db_mod.rekordbox_pending_count(conn)
                           + db_mod.rekordbox_stem_pending_count(conn))
            finally:
                conn.close()
        return {"queued": len(ids), "pending": pending}
    except Exception as exc:                             # noqa: BLE001
        errlog.log("rekordbox-forget", exc)
        return {"error": str(exc)}
    for p in ids:
        wavedetail_mod.forget(p)
        audit_log.log("rekordbox", p, "aus Sammlung entfernt (Papierkorb)")
    return {"removed": len(result["removed"])}


# Gleichzeitige Anfragen fuer dieselbe Huellkurve teilen sich EINEN
# ffmpeg-Lauf. Vorher startete jede gleichzeitig aufgeklappte Zeile ihren
# eigenen Unterprozess, der die Datei komplett nach f32 dekodiert (bei 8 kHz
# mono rund 10 MB je 5-Minuten-Track, vollstaendig im Speicher) -- beim
# Aufklappen mehrerer Zeilen kurz hintereinander also mehrfach dasselbe.
# Der dauerhafte Speicher bleibt der DB-Cache (db.waveform_put); _wave_result
# haelt das Ergebnis nur, bis die Wartenden es abgeholt haben.
_wave_inflight: dict[str, threading.Event] = {}
_wave_result: dict[str, list] = {}
_wave_lock = threading.Lock()


def _render_spectrogram(path: str) -> bytes:
    """Spektrogramm als PNG (ffmpeg showspectrumpic), bewusst ohne Cache.

    Auf 44,1 kHz gebracht, damit die Frequenzachse (linear) immer
    0..22,05 kHz zeigt und der Client die Cutoff-Linie ohne weiteres
    Wissen ueber die Samplerate einzeichnen kann.
    """
    flt = ("aresample=44100,showspectrumpic=s=1600x512:legend=0:"
           "color=magma:scale=log:fscale=lin")
    proc = subprocess.run(
        [media.ffmpeg_path(), "-v", "error", "-i", path, "-lavfi", flt,
         "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "pipe:1"],
        capture_output=True, timeout=300)
    if proc.returncode != 0 or not proc.stdout:
        raise RuntimeError(proc.stderr.decode("utf-8", "replace").strip()[-300:]
                           or "ffmpeg lieferte kein Bild")
    return proc.stdout


def _waveform_shared(path: str, mtime: float) -> list:
    with _wave_lock:
        waiting = _wave_inflight.get(path)
        owner = waiting is None
        if owner:
            waiting = threading.Event()
            _wave_inflight[path] = waiting

    if not owner:
        waiting.wait(timeout=300)
        with _wave_lock:
            result = _wave_result.get(path)
        if result is not None:
            return result
        raise RuntimeError("Berechnung im Nebenlauf fehlgeschlagen")

    try:
        peaks = media.waveform_peaks(path)
        conn = db_mod.connect(cfgmod.load())
        try:
            db_mod.waveform_put(conn, path, mtime, peaks)
        finally:
            conn.close()
        with _wave_lock:
            _wave_result[path] = peaks
        return peaks
    finally:
        with _wave_lock:
            _wave_inflight.pop(path, None)
        waiting.set()
        # Kurz stehen lassen, damit die Wartenden es noch abholen -- danach
        # ist der DB-Cache zustaendig.
        threading.Timer(5.0, lambda: _wave_result.pop(path, None)).start()


# Warum das Beenden gerade nicht geht (fullbackup.quit_blocker()), fuer Terminal und App-Huelle.
QUIT_BLOCKED = {"backup": "Es läuft noch ein Backup.",
                "restore": "Es läuft noch eine Wiederherstellung."}


def request_stop(delay: float = 0.0) -> bool:
    """
    Beendet serve_forever() von aussen: Beenden-Knopf, Menue, Cmd+Q.

    Immer in einem eigenen Thread, nie direkt: shutdown() wartet auf das Ende
    genau der Schleife, die den aufrufenden Request bedient -- aus einem
    Handler heraus wuerde es sich selbst blockieren. Das kurze delay gibt der
    Antwort Zeit, den Browser noch zu erreichen.

    Liefert False, wenn gar kein Server laeuft.
    """
    httpd = _HTTPD
    if httpd is None:
        return False

    def _stop() -> None:
        if delay:
            time.sleep(delay)
        httpd.shutdown()

    threading.Thread(target=_stop, daemon=True).start()
    return True


def is_running() -> bool:
    """Ob serve() gerade eine Schleife dreht -- fuer die App-Huelle."""
    return _HTTPD is not None


def _wave_color_json(data: bytes, style: str) -> dict:
    """Spalten (je vier Bytes) im Format von drawRgbWave()/drawBandWave()."""
    n = len(data) // 4
    col = [data[i * 4:i * 4 + 4] for i in range(n)]
    if style == "rgb":
        return {"style": "rgb", "height": [round(c[3] / 255, 4) for c in col],
                "color": [[c[0], c[1], c[2]] for c in col]}
    return {"style": "3band", "low": [round(c[0] / 255, 4) for c in col],
            "mid": [round(c[1] / 255, 4) for c in col], "high": [round(c[2] / 255, 4) for c in col]}


def _rb_snapshot_sync(snap: dict | None, state: dict, take: list = (), seen: list = ()) -> dict:
    """Festgehaltenen Stand fortschreiben. Leere Felder werden aus Rekordbox gefuellt, was
    schon da ist bleibt. take: Felder, die neu aus Rekordbox gelten sollen (Knopf, eigenes
    Update). seen: Abweichung gesehen, eigener Stand bleibt. Danach stimmt changed wieder."""
    out = snap or {f: None for f in db_mod.DJ_TRACK_FIELDS} | {"seen": {}, "changed": [], "stamp": None}
    for f in db_mod.DJ_TRACK_FIELDS:
        live = state[f]
        digest = _dj_hash(live)
        if f in take or (out[f] is None and live):
            out[f] = live or None
            out["seen"][f] = digest
        elif f in seen:
            out["seen"][f] = digest
    _rb_reround_settle(out, state)
    out["changed"] = _rb_snapshot_changed(out, state)
    return out


def _rb_snapshot_changed(snap: dict, state: dict) -> list:
    return [f for f in db_mod.DJ_TRACK_FIELDS
            if snap[f] is not None and snap["seen"].get(f) != _dj_hash(state[f])]


def _base_note_rb(base: dict, field: str, state: dict) -> None:
    """Abgleich-Stand eines bearbeiteten Felds auf Rekordbox' jetzigen Stand setzen:
    Pruefsumme in base["rb"], bei Grid/Phrasen dazu der Inhalt in base["held"] -- nur
    daran erkennt _rb_reround_settle() spaeter eine reine Neurundung durch Rekordbox,
    ohne dass es einen festgehaltenen Stand (rb_snapshot) geben muss."""
    base["rb"][field] = _dj_hash(state[field])
    held = base.setdefault("held", {})
    if field in gridstore.REROUND_FIELDS:
        held[field] = state[field]
    else:
        held.pop(field, None)


def _base_drop_rb(base: dict, field: str) -> None:
    base["rb"].pop(field, None)
    base.setdefault("held", {}).pop(field, None)


def _rb_reround_settle(snap: dict | None, state: dict, base: dict | None = None) -> list:
    """Felder (Grid, Phrasen), in denen Rekordbox seit dem gemerkten Stand nur neu
    gerundet hat (gridstore.same_after_reround(), z. B. Nachanalyse fuer die RGB-
    Wellenform): den Stand still nachziehen statt "in Rekordbox geaendert" zu melden.
    Getrennt fuer den festgehaltenen Stand (snap: Inhalt + seen, nur wenn er den
    gesehenen Stand selbst haelt -- nach "Behalten" fehlt der Inhalt, dann bleibt die
    Rueckfrage) und den Abgleich-Stand eines bearbeiteten Tracks (base["rb"]; Inhalt aus
    base["held"], sonst aus dem Snapshot, wenn der genau auf diesem Stand steht).
    Verglichen wird immer Rekordbox gegen Rekordbox. Aendert snap/base in place,
    liefert die Felder, bei denen etwas nachgezogen wurde."""
    if not state.get("available") or not state.get("present"):
        return []

    def base_held(f):
        """Rekordbox' Inhalt zur Pruefsumme in base["rb"][f], sonst None."""
        if base is None or f not in base["rb"]:
            return None
        held = (base.get("held") or {}).get(f)
        if held is not None and _dj_hash(held) == base["rb"][f]:
            return held
        if snap and snap.get(f) is not None and _dj_hash(snap[f]) == base["rb"][f]:
            return snap[f]
        return None

    # Vor dem ersten Nachziehen festhalten: die Phrasen brauchen das ALTE Grid
    # (Ende der letzten Phrase folgt dem letzten Schlag).
    old_base = {f: base_held(f) for f in gridstore.REROUND_FIELDS}
    old_snap = {f: (snap.get(f) if snap else None) for f in gridstore.REROUND_FIELDS}
    done = []
    for f in gridstore.REROUND_FIELDS:
        digest = _dj_hash(state[f])
        touched = False
        held = old_base[f]
        if held is not None and base["rb"][f] != digest and gridstore.same_after_reround(
                f, held, state[f], grids=(old_base["grid"], state["grid"])):
            _base_note_rb(base, f, state)
            touched = True
        snap_held = old_snap[f]
        snap_known = _dj_hash(snap_held) if snap_held is not None else None
        if (snap_held is not None and snap_known != digest and snap["seen"].get(f) == snap_known
                and gridstore.same_after_reround(f, snap_held, state[f],
                                                 grids=(old_snap["grid"], state["grid"]))):
            snap[f] = state[f]
            snap["seen"][f] = digest
            touched = True
        if touched:
            done.append(f)
    if done and snap:
        snap["changed"] = _rb_snapshot_changed(snap, state)
    return done


def _rb_stamp(rb_stamp: str | None) -> str | None:
    """Stempel eines festgehaltenen Stands: Aenderungsstand in Rekordbox plus Lesart."""
    return None if rb_stamp is None else f"{rb_stamp}#r{rekordbox_mod.READER_VERSION}"


def _rb_stamp_same(saved: str | None, rb_stamp: str | None, anlz_time: str = "") -> bool:
    """Steht der festgehaltene Stand (saved) auf dem jetzigen Rekordbox-Stand? Stempel
    frueherer Fassungen ("Analyse|Cue|updated_at", rekordbox._track_stamp()) gelten als
    gleich, wenn beide Zaehler stimmen und keine ANLZ-Datei seither neu eingetragen wurde
    (anlz_time = juengstes updated_at in contentFile) -- sonst zaehlte die Umstellung
    jeden Track einmal als geaendert und der Abgleich laese alle neu."""
    if rb_stamp is None or not saved:
        return False
    if saved == _rb_stamp(rb_stamp):
        return True
    body, _sep, reader = str(saved).partition("#r")
    old = body.split("|")
    # Fruehere Fassung: drei Teile, der letzte ein Datum. Die ContentID kennt sie nicht;
    # ein neu importierter Track hat aber juengere ANLZ-Eintraege und faellt so heraus.
    if reader != str(rekordbox_mod.READER_VERSION) or len(old) != 3 or old[2][:1] in ("a", "u"):
        return False
    if old[:2] != rb_stamp.split("|")[1:3]:
        return False
    if not anlz_time:
        return True
    try:
        # Rekordbox traegt contentFile im selben Schreibvorgang Sekundenbruchteile nach
        # der Track-Zeile ein (an echtem Material bis 0,2 s) -- das ist kein neuer Stand.
        return (datetime.fromisoformat(anlz_time) - datetime.fromisoformat(old[2])).total_seconds() <= 5
    except (ValueError, TypeError):                     # TypeError: mit/ohne Zeitzone gemischt
        return False


def _rb_snapshot_reread(snap: dict | None, state: dict, rb_stamp: str | None) -> dict | None:
    """Neuen Stand, wenn sich seit dem Festhalten nur die Lesart geaendert hat, nicht
    Rekordbox: dann gilt das Gelesene von heute still, ohne "geaendert". Felder mit einer
    offenen Abweichung (snap["changed"]) bleiben, die entscheidet der Nutzer. None =
    nichts zu tun (gleiche Lesart oder Rekordbox selbst hat sich geaendert)."""
    if not snap or rb_stamp is None or not snap.get("stamp") or not state.get("present"):
        return None
    old = str(snap["stamp"])
    if old == _rb_stamp(rb_stamp) or old.split("#r")[0] != rb_stamp:
        return None
    take = [f for f in db_mod.DJ_TRACK_FIELDS if snap[f] is not None and f not in (snap.get("changed") or [])]
    # Vorher festhalten: _rb_snapshot_sync() schreibt snap in place fort.
    digest = lambda v: None if v is None else _dj_hash(v)
    before = {f: digest(snap[f]) for f in gridstore.REROUND_FIELDS}
    out = _rb_snapshot_sync(snap, state, take=take)
    out["stamp"] = _rb_stamp(rb_stamp)
    out["reread"] = True                   # nur fuer den Aufrufer, wird nicht gespeichert
    # Hat die neue Lesart Grid oder Phrasen veraendert? Nur dann muss eine fruehere
    # Uebernahme (gridstore) nachziehen -- eine Lesart nur fuer Cues (3 = CDJ-Farben)
    # loeste sonst fuer jeden Track eine neue Dekodierung aus. Nicht gespeichert.
    out["reread_grid"] = any(before[f] != digest(out[f]) for f in gridstore.REROUND_FIELDS)
    return out


def _base_follow_reread(base: dict | None, snap: dict | None, state: dict, rb_stamp: str | None) -> list:
    """Abgleich-Stand eines bearbeiteten Tracks (base["rb"]) nach einer neuen Lesart
    (rekordbox.READER_VERSION) still nachziehen -- sonst meldet jeder bearbeitete Track,
    dessen Gelesenes sich mit der Lesart aendert, "in Rekordbox geaendert" (z. B. Hot Cues
    mit CDJ-Farbe, Lesart 3). Bruecke ist der festgehaltene Stand in ALTER Lesart (snap):
    Rekordbox unveraendert seit dem Festhalten (gleicher Stempel), base["rb"][f] = dessen
    Pruefsumme -> gilt jetzt das neu Gelesene. Felder mit offener Abweichung bleiben.
    Aufrufen VOR dem Speichern eines nachgelesenen Snapshots (danach fehlt die Bruecke).
    Aendert base in place, liefert die nachgezogenen Felder."""
    if not base or not base["rb"] or not snap or rb_stamp is None or not snap.get("stamp"):
        return []
    if not state.get("available") or not state.get("present"):
        return []
    old = str(snap["stamp"])
    if old == _rb_stamp(rb_stamp) or old.split("#r")[0] != rb_stamp:
        return []
    done = []
    for f in db_mod.DJ_TRACK_FIELDS:
        if (f in base["rb"] and snap.get(f) is not None and f not in (snap.get("changed") or [])
                and base["rb"][f] == _dj_hash(snap[f]) and base["rb"][f] != _dj_hash(state[f])):
            _base_note_rb(base, f, state)
            done.append(f)
    return done


def _phrases_follow_reread(conn, path: str, snap: dict | None, state: dict) -> dict:
    """Bearbeitete Phrasen, die nur die ALTE Lesart mitgespeichert haben (Grid bearbeitet,
    Phrasen nie), folgen der neuen -- sonst blieben falsch gelesene Phrasen (phrasefit.py)
    an bearbeiteten Tracks haengen. snap wie bei _base_follow_reread() vor dem Speichern.
    Rueckgabe: Felder fuer db.save_dj_track(), leer = nichts zu tun."""
    if not snap or not snap.get("phrases") or "phrases" in (snap.get("changed") or []):
        return {}
    edits = db_mod.get_dj_track(conn, path)
    moved = gridstore.follow_phrases(edits["phrases"], snap["phrases"], state.get("phrases"))
    if moved is None:
        return {}
    beats = gridstore.own_inputs(conn, path)["beats"]
    return {"phrases": _snap_phrases(moved, beats, False) if beats else moved}


def _dj_rb_hashes(state: dict) -> dict:
    """Pruefsummen dessen, was Rekordbox zu einem Track hat, je Feld auf SEINER
    Zeitachse. Daran haengt die Rueckfrage bei Abweichungen."""
    return {"grid": _dj_hash(state["grid"]), "phrases": _dj_hash(state["phrases"]), "cues": _dj_hash(state["cues"])}


# Pfad -> (Stand von master.db, Pruefsumme der Bearbeitung, Ergebnis). Rekordbox zu
# lesen kostet rund 50 ms je Track und /api/dj-bpms laeuft bei jedem syncMarks().
#
# Schluessel ist der Aenderungsstand DES TRACKS in Rekordbox (track_stamps()), nicht
# der der ganzen master.db: sonst liest jede Aenderung dort (Rekordbox schreibt im
# Betrieb laufend ins WAL) alle bearbeiteten Tracks neu -- an echtem Material 109
# Tracks, rund 8 s je Seitenaufruf. Der Cache liegt ausserdem als Datei vor
# (_DJ_RB_COMPARE_FILE), damit auch der erste Aufruf nach einem App-Start nichts
# liest, was sich nicht geaendert hat. Nur ein Zwischenspeicher: fehlt die Datei
# oder passt ein Eintrag nicht, wird Rekordbox gelesen wie bisher.
_dj_rb_compare_cache: dict = {}
_dj_rb_compare_lock = threading.Lock()
_dj_rb_compare_loaded = False
_DJ_RB_COMPARE_FILE = "data/rb-compare-cache.json"
# Aendert sich, WIE verglichen wird (2 = Neurundung durch Rekordbox zaehlt nicht),
# erhoehen: der gespeicherte Cache traegt sonst alte Ergebnisse weiter.
_DJ_RB_COMPARE_VERSION = 2


def _dj_rb_compare_load() -> None:
    """Gespeicherten Vergleichs-Cache einmal je Prozess einlesen. Eine andere Lesart
    (rekordbox.READER_VERSION) verwirft ihn ganz: die Pruefsummen passen dann nicht."""
    global _dj_rb_compare_loaded
    with _dj_rb_compare_lock:
        if _dj_rb_compare_loaded:
            return
        _dj_rb_compare_loaded = True
        try:
            data = json.loads(cfgmod.resolve(_DJ_RB_COMPARE_FILE).read_text(encoding="utf-8"))
            if data.get("reader") != rekordbox_mod.READER_VERSION or data.get("v") != _DJ_RB_COMPARE_VERSION:
                return
            for path, (stamp, digest, result) in data["tracks"].items():
                _dj_rb_compare_cache.setdefault(path, (str(stamp), str(digest), list(result)))
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            pass


def _dj_rb_compare_save(keep: set) -> None:
    """Cache wegschreiben, nur fuer Tracks mit Bearbeitung (keep) und nur Eintraege mit
    dem Stand des Tracks als Schluessel (der Rueckfall auf den Stand der master.db ist
    eine Zahl und gilt nur fuer diesen Prozess)."""
    with _dj_rb_compare_lock:
        # list(): andere Anfragen tragen waehrenddessen ohne diese Sperre ein.
        for path in [p for p in list(_dj_rb_compare_cache) if p not in keep]:
            _dj_rb_compare_cache.pop(path, None)
        tracks = {p: list(v) for p, v in list(_dj_rb_compare_cache.items()) if isinstance(v[0], str)}
    try:
        target = cfgmod.resolve(_DJ_RB_COMPARE_FILE)
        target.parent.mkdir(parents=True, exist_ok=True)
        cfgmod.atomic_write_text(target, json.dumps(
            {"reader": rekordbox_mod.READER_VERSION, "v": _DJ_RB_COMPARE_VERSION, "tracks": tracks}, ensure_ascii=False), fsync=False)
    except OSError:
        pass


def _dj_rb_diff(path: str, edits: dict, base: dict, stamps: dict | None = None,
                settled: list | None = None) -> tuple[list, bool]:
    """Worin weicht die Bearbeitung eines Tracks von Rekordbox ab? Noch nicht dorthin
    geschrieben: diese Felder, ohne Rekordbox zu lesen. Sonst: seither dort geaendert.
    stamps: rekordbox.track_stamps(). Zweiter Wert: wurde Rekordbox dafuer gelesen
    (dann hat sich der Cache geaendert). Hat Rekordbox Grid/Phrasen nur neu gerundet
    (_rb_reround_settle()), zaehlt das nicht; solche Tracks landen als (pfad, state) in
    settled -- speichern muss der Aufrufer, unter self.lock und auf frisch gelesenem
    Stand (base/snapshot koennen sich seit dem Lesen geaendert haben)."""
    fields = [f for f in db_mod.DJ_TRACK_FIELDS if edits[f] is not None]
    pending = [f for f in fields if base["pushed"].get(f) != _dj_hash(edits[f])]
    if pending:
        return pending, False
    # Ohne Stand des Tracks (nicht in der Sammlung, Rekordbox nicht lesbar) gilt wie
    # frueher der Stand der ganzen master.db. base["rb"] gehoert in die Pruefsumme:
    # "Abweichung gesehen" aendert es, ohne dass sich Bearbeitung oder Rekordbox aendern.
    stamp = (stamps or {}).get(path) or rekordbox_mod.master_db_mtime()
    digest = _dj_hash([edits, base["rb"]])
    hit = _dj_rb_compare_cache.get(path)
    if hit and hit[0] == stamp and hit[1] == digest:
        return hit[2], False
    state = rekordbox_mod.track_state(path)
    if not state["available"]:
        return [], False
    hashes = _dj_rb_hashes(state)
    result = [f for f in fields if f in base["rb"] and base["rb"][f] != hashes[f]]
    if settled is not None and result:
        conn = db_mod.connect(cfgmod.load())
        try:
            snap = db_mod.get_rb_snapshot(conn, path)
        finally:
            conn.close()
        rb_stamp = (stamps or {}).get(path) or rekordbox_mod.track_stamp(path)
        # Erst die neue Lesart (Bruecke = Snapshot in alter Lesart), dann die Neurundung.
        if (_base_follow_reread(base, snap, state, rb_stamp)
                + _rb_reround_settle(snap, state, base)):
            # Gespeichert wird erst unter self.lock, dort frisch gelesen (_get_dj_bpms()).
            settled.append((path, state))
            result = [f for f in fields if f in base["rb"] and base["rb"][f] != hashes[f]]
            digest = _dj_hash([edits, base["rb"]])
    _dj_rb_compare_cache[path] = (stamp, digest, result)
    return result, True


def _cue_counts(cfg: dict) -> dict:
    """{Pfad: (Hot Cues, Memory Cues)} nach derselben Regel wie die DJ-Ansicht
    (_dj_track_payload()): eine Bearbeitung in TrackTab (DJ-Editor, Auto Cue) gilt
    vor allem anderen; ohne sie die Cues aus Rekordbox, zuerst der festgehaltene
    Stand (rb_snapshot), sonst der aktuelle -- ausser beatgrid_source ist
    "tracktab", dann zaehlt nur TrackTabs eigener Stand. Fuer /HotCues der Suche und
    die Smart-Regeln Hot Cues/Memory Cues. Nur Pfade mit mindestens einem Cue."""
    conn = db_mod.connect(cfg)
    try:
        edited, snap = db_mod.cue_count_maps(conn)
        in_rb = db_mod.rekordbox_paths(conn)
    finally:
        conn.close()
    out = {p: n for p, n in edited.items() if any(n)}
    if str(cfg.get("beatgrid_source") or "fallback") == "tracktab":
        return out
    # Rekordbox' FolderPath kann in anderer Unicode-Form/Schreibweise stehen als
    # TrackTabs Pfad (Umlaute in NFD): auf die DB-Schreibweise umschluesseln.
    by_key = {db_mod.path_norm_key(p): p for p in in_rb}
    live = {}
    for p, n in rekordbox_mod.cue_counts().items():
        live[p if p in in_rb else by_key.get(db_mod.path_norm_key(p), p)] = n
    out.update({p: n for p, n in snap.items() if any(n) and p not in edited})
    out.update({p: n for p, n in live.items() if p not in edited and p not in snap})
    return out


def _tag_update_needed(fields: list) -> bool:
    """Gibt es Metadaten zu uebertragen? bpm_half allein ist nur ein Hinweis."""
    return any(f != "bpm_half" for f in fields)


def _mytag_names(cfg: dict, paths: list[str]) -> dict | None:
    """My Tags je Pfad fuer Rekordbox: dieselbe Zusammenstellung wie das Mood-Feld
    der Datei (genremood.tag_names()). None = Einstellung rekordbox_mytags aus,
    die My Tags in Rekordbox bleiben dann unberuehrt. Kurz lesend, ohne self.lock
    (WAL erlaubt paralleles Lesen)."""
    if not cfg.get("rekordbox_mytags") or not paths:
        return None
    conn = db_mod.connect(cfg)
    try:
        if len(paths) <= 20:
            # Wenige Pfade (DJ-Editor, je Track der Sammelaktion): gezielt lesen
            # statt drei ganze Tabellen.
            moods, user_tags, mood_edits = {}, {}, {}
            for p in paths:
                r = conn.execute("SELECT moods FROM genremood WHERE path = ?", (p,)).fetchone()
                try:
                    moods[p] = {"m": json.loads(r["moods"] or "{}")} if r else {}
                except (TypeError, ValueError):
                    moods[p] = {}
                user_tags[p] = db_mod.user_tags_of(conn, p)
                edited = db_mod.mood_edit(conn, p)
                if edited is not None:
                    mood_edits[p] = edited
        else:
            # Nur die Stimmungen -- genremood_map() parst auch die Genre-Listen
            # (doppelt so viel JSON), die hier keiner braucht.
            moods = {}
            for r in conn.execute("SELECT path, moods FROM genremood"):
                try:
                    moods[r["path"]] = {"m": json.loads(r["moods"] or "{}")}
                except (TypeError, ValueError):
                    moods[r["path"]] = {}
            user_tags = db_mod.user_tags_map(conn)
            mood_edits = db_mod.mood_edits_map(conn)
    finally:
        conn.close()
    return {p: genremood_mod.tag_names((moods.get(p) or {}).get("m") or {},
                                       mood_edits.get(p), user_tags.get(p, []))
            for p in paths}


def _mytag_category(cfg: dict) -> str:
    return str(cfg.get("rekordbox_mytag_category") or "").strip() or "TrackTab"


def _mytag_set_base(cfg: dict, items: dict) -> None:
    """Nach erfolgreichem Schreiben der My Tags: Abgleich-Stand festhalten
    (db.mytag_base, je Spalte), {pfad: Namen}. Kurz unter dem globalen Lock."""
    if not items:
        return
    with _Handler.lock:
        conn = db_mod.connect(cfg)
        try:
            db_mod.set_mytag_base(conn, items, _mytag_category(cfg))
        finally:
            conn.close()


def _mytag_changes(cfg: dict, paths=None, names: dict | None = None) -> dict | None:
    """Was wurde in Rekordbox' TrackTab-Spalte seit dem letzten Abgleich geaendert?
    {pfad: {"added": [Name], "removed": [Name]}}, nur Tracks mit Aenderung.
    TrackTab schreibt nach Rekordbox (Quelle); Aenderungen dort werden nie still
    uebernommen, sondern im Dialog entschieden (/api/mytag-changes, -resolve).
    Bis dahin bekommt der Track keine My Tags geschrieben (_mytag_open_paths()).

      added   = in Rekordbox, nicht im Stand, in TrackTab nicht geltend
      removed = im Stand, nicht mehr in Rekordbox, in TrackTab noch geltend
    Ohne Stand (nie abgeglichen oder andere Spalte): Stand = Rekordbox & TrackTab,
    also nur "added". Was beide Seiten gleich geaendert haben, ist keine Aenderung.
    None = Einstellung aus, Rekordbox nicht lesbar oder Spalte fehlt.
    names: schon berechnetes _mytag_names() (Pfad -> Namen), spart das zweite
    Lesen, wenn der Aufrufer es fuer dieselben Pfade ohnehin gebildet hat."""
    if not cfg.get("rekordbox_mytags"):
        return None
    category = _mytag_category(cfg)
    try:
        values = rekordbox_mod.mytag_values(category)
    except Exception:                                  # noqa: BLE001
        values = None
    if values is None:
        return None
    conn = db_mod.connect(cfg)
    try:
        known = {r["path"] for r in conn.execute("SELECT path FROM files")}
        base = db_mod.mytag_base_map(conn, category)
    finally:
        conn.close()
    todo = [p for p in (paths if paths is not None else values) if p in values and p in known]
    if not todo:
        return {}
    if names is not None and all(p in names for p in todo):
        mine_all = names
    else:
        mine_all = _mytag_names(cfg, todo) or {}
    out: dict = {}
    for p in todo:
        rb = values[p]                                   # klein -> Name
        mine = {genremood_mod.field_word(n).casefold(): n for n in mine_all.get(p, [])}
        b = base.get(p)
        if b is None:
            b = set(rb) & set(mine)
        added = [rb[k] for k in rb if k not in b and k not in mine]
        removed = [mine[k] for k in b if k not in rb and k in mine]
        if added or removed:
            out[p] = {"added": sorted(added, key=str.casefold), "removed": sorted(removed, key=str.casefold)}
    return out


def _mytag_open_paths(cfg: dict, paths=None, names: dict | None = None) -> set:
    """Tracks mit offenen Aenderungen in Rekordbox: deren My Tags schreibt TrackTab
    nicht, bis im Dialog entschieden ist (sonst ueberschriebe ein Update sie)."""
    return set(_mytag_changes(cfg, paths, names) or {})


def _mytag_groups(changes: dict) -> list[dict]:
    """Aenderungen je Tag zusammenfassen statt je Track. Eine Umbenennung in
    Rekordbox erscheint dort als "alt weg, neu da" auf denselben Tracks: verschwindet
    ein Name auf GENAU den Tracks, auf denen genau ein neuer Name auftaucht, wird
    daraus eine Gruppe "renamed"."""
    added: dict = {}
    removed: dict = {}
    for p, ch in changes.items():
        for n in ch["added"]:
            g = added.setdefault(n.casefold(), {"name": n, "paths": []})
            g["paths"].append(p)
        for n in ch["removed"]:
            g = removed.setdefault(n.casefold(), {"name": n, "paths": []})
            g["paths"].append(p)
    groups: list[dict] = []
    for rk, rg in list(removed.items()):
        rset = set(rg["paths"])
        hits = [ak for ak, ag in added.items() if set(ag["paths"]) == rset]
        if len(hits) == 1:
            ag = added.pop(hits[0])
            removed.pop(rk)
            groups.append({"kind": "renamed", "old": rg["name"], "name": ag["name"],
                           "paths": sorted(rset)})
    groups += [{"kind": "added", "name": g["name"], "paths": sorted(g["paths"])} for g in added.values()]
    groups += [{"kind": "removed", "name": g["name"], "paths": sorted(g["paths"])} for g in removed.values()]
    order = {"renamed": 0, "added": 1, "removed": 2}
    groups.sort(key=lambda g: (order[g["kind"]], -len(g["paths"]), g["name"].casefold()))
    for i, g in enumerate(groups):
        g["id"] = i
    return groups


def _mytag_base_from_results(cfg: dict, items: list[dict], results: dict) -> None:
    """Abgleich-Stand von Bewertung (ratings.written()) und My Tags nach rekordbox.update_tracks()/update_track(): nur Tracks,
    deren My Tags ohne Fehler geschrieben wurden."""
    ratings_mod.written(cfg, items, results, _Handler.lock)
    done = {}
    for it in items:
        res = results.get(it["path"]) or {}
        mt = it.get("mytags")
        if mt is not None and isinstance(res.get("mytags"), dict) and "error" not in res["mytags"]:
            done[it["path"]] = mt.get("names") or []
    _mytag_set_base(cfg, done)


def _mytag_items(cfg: dict, paths: list[str]) -> dict:
    """{pfad: {"category", "names"}} fuer rekordbox.update_track(s)(); leer = aus.
    Tracks mit offenen Aenderungen in Rekordbox fehlen (_mytag_open_paths())."""
    names = _mytag_names(cfg, paths)
    if names is None:
        return {}
    blocked = _mytag_open_paths(cfg, paths, names)
    category = _mytag_category(cfg)
    return {p: {"category": category, "names": n} for p, n in names.items() if p not in blocked}


def _tag_rows(cfg: dict, path: str | None = None, paths: list[str] | None = None) -> dict:
    """Pfad -> Zeile mit den Metadaten, die nach Rekordbox gehen (rekordbox.TAG_FIELDS).
    path = ein Pfad, paths = mehrere (frisches Lesen je Abschnitt in
    _rekordbox_push_tags()), beides leer = alle."""
    if path is not None:
        paths = [path]
    conn = db_mod.connect(cfg)
    try:
        cols = ", ".join(f'"{f}"' for f in rekordbox_mod.TAG_FIELDS)
        if paths is None:
            found = list(conn.execute(f"SELECT path, {cols} FROM files"))
            grid_edited = {r["path"] for r in conn.execute("SELECT path FROM dj_track WHERE grid IS NOT NULL")}
        else:
            found, grid_edited = [], set()
            wanted = list(dict.fromkeys(paths))
            for i in range(0, len(wanted), 500):
                part = wanted[i:i + 500]
                marks = ",".join("?" * len(part))
                found += conn.execute(f"SELECT path, {cols} FROM files WHERE path IN ({marks})", part)
                grid_edited |= {r["path"] for r in conn.execute(
                    f"SELECT path FROM dj_track WHERE grid IS NOT NULL AND path IN ({marks})", part)}
        rows = {}
        for r in found:
            row = dict(r)
            # Bearbeitetes Grid: Rekordbox' BPM kommt aus dem Grid, nie aus dem Tag der
            # Datei (der weicht dann oft ab -- die rote BPM in der DJ-Liste).
            if row["path"] in grid_edited:
                row["bpm"] = None
            rows[row["path"]] = row
    finally:
        conn.close()
    # My Tags gehoeren zum Abgleich der Metadaten (rekordbox.tag_diff_map(), Feld
    # "mytags"): eine Aenderung nur an Stimmungen/eigenen Tags gilt als Abweichung.
    # Offene Aenderungen in Rekordbox (Dialog) zaehlen dort nicht als Abweichung.
    names = _mytag_names(cfg, list(rows))
    if names is not None:
        category = _mytag_category(cfg)
        blocked = _mytag_open_paths(cfg, None if paths is None else list(dict.fromkeys(paths)), names)
        for p, row in rows.items():
            if p in blocked:
                continue
            row["mytags"] = names.get(p, [])
            row["mytag_category"] = category
    # Sterne nur dort, wo TrackTabs Wert nach Rekordbox gehoert (ratings.plan()).
    for p, value in ratings_mod.outgoing(cfg, None if paths is None else list(rows)).items():
        if p in rows:
            rows[p]["rating"] = value
    return rows


def _only_parts(cfg: dict, payload: dict, keys: tuple[str, ...]) -> dict:
    """Konfiguration fuer eine Teilanalyse: "parts" (z. B. ["key"]) schaltet die uebrigen
    measure_*-Teile fuer diesen Aufruf ab. Ohne "parts" gilt cfg, wie es ist; ein in den
    Einstellungen abgeschalteter Teil bleibt immer aus."""
    parts = payload.get("parts")
    if not isinstance(parts, list):
        return cfg
    return {**cfg, **{f"measure_{k}": bool(cfg.get(f"measure_{k}", True)) and k in parts for k in keys}}


def _rekordbox_push_tags(cfg: dict, paths: list[str], rekordbox_lock, action: str,
                         on_chunk=None, chunk_size: int = 50) -> dict:
    """Metadaten (Tags + My Tags) aus TrackTabs DB nach Rekordbox schreiben, in
    Abschnitten unter rekordbox_lock -- gemeinsamer Kern von "Metadaten nach
    Rekordbox" (_RekordboxTagsSync) und dem Abschluss von Suchen & Ersetzen
    (_rekordbox_write_tags()). Die Sicherung (backup_session) klammert der Aufrufer.

    Ein Lauf dauert bei vielen Tracks Minuten. Waehrenddessen sortiert Music.app
    Dateien um (Tag-Abgleich), TrackTab zieht DB-Pfad und Rekordbox' FolderPath
    nach. Frueher hielt der Lauf Pfade und Tags vom Start fest: ein umgezogener
    Track stand in Rekordbox schon unter dem neuen Pfad und kam als "steht nicht
    in der Sammlung" zurueck (an echtem Material: 92 von 1.137 nach einem
    Ersetzen), und ein noch laufendes Ersetzen konnte mit altem Stand
    ueberschrieben werden. Jetzt:
      - je Track die ContentID (rekordbox_ids, sonst einmal aus Rekordbox gelesen),
        gesucht wird darueber (_update_in()). Rekordbox stellt Pfade nur unter
        rekordbox_lock um -- waehrend eines Abschnitts trifft die ID also sicher;
      - je Abschnitt ID -> aktueller DB-Pfad und Tags/My Tags frisch gelesen.
    Tracks ohne DB-Zeile (zwischendurch geloescht) fallen still weg.

    Liefert {"written": [pfad], "errors": {pfad: meldung}, "stopped": text,
    "running": text, "error": text, "rest": [pfad]} -- running = Rekordbox lief
    beim Oeffnen eines Abschnitts, stopped = wurde mitten in einem gestartet,
    error = unerwarteter Fehler eines Abschnitts (Lauf endet dort); rest = noch
    nicht geschrieben (aktuelle Pfade, fuer rekordbox_pending). on_chunk(done, written,
    errors) meldet den Fortschritt je Abschnitt."""
    paths = list(dict.fromkeys(paths))
    conn = db_mod.connect(cfg)
    try:
        ids = db_mod.rekordbox_content_ids(conn, paths)
    finally:
        conn.close()
    missing = [p for p in paths if p not in ids]
    if missing:
        try:
            found = rekordbox_mod.resolve_content_ids(missing)   # nur lesen
        except Exception as exc:                                  # noqa: BLE001
            errlog.log("rekordbox-ids", exc)
            found = {}
        if found:
            ids.update(found)
            with _Handler.lock:
                conn = db_mod.connect(cfg)
                try:
                    db_mod.remember_content_ids(conn, found)
                finally:
                    conn.close()

    def current_paths(part: list[str]) -> list[tuple[str, str | None]]:
        """(aktueller Pfad, ContentID) je Eintrag -- move_path() nimmt die ID mit.
        Umgeleitet wird nur, wenn der Pfad selbst keine files-Zeile mehr hat: eine
        ID kann an mehreren Zeilen haengen (Duplikate, "Datei fehlt" neben dem
        neuen Ort), ein noch vorhandener Pfad behaelt deshalb seine eigenen Tags."""
        conn = db_mod.connect(cfg)
        try:
            gone = [p for p in part
                    if conn.execute("SELECT 1 FROM files WHERE path = ?", (p,)).fetchone() is None]
            now = db_mod.rekordbox_paths_for_ids(conn, [ids[p] for p in gone if p in ids])
        finally:
            conn.close()
        gone_set = set(gone)
        return [(now.get(ids[p], p) if p in gone_set and p in ids else p, ids.get(p))
                for p in part]

    written: list[str] = []
    errors: dict = {}
    stopped = running = failure = ""
    rest: list[str] = []
    for i in range(0, len(paths), chunk_size):
        part = paths[i:i + chunk_size]
        targets = list(dict.fromkeys(current_paths(part)))
        rows = _tag_rows(cfg, paths=[p for p, _ in targets])
        items = []
        for p, cid in targets:
            row = rows.get(p)
            if row is None:
                continue
            mytags = ({"category": row["mytag_category"], "names": row["mytags"]}
                      if "mytags" in row else None)
            items.append({"path": p, "cues": None, "beats": None, "phrases": None,
                          "audio_start_ms": 0, "tags": row, "mytags": mytags,
                          "content_id": cid})
        if not items:
            if on_chunk:
                on_chunk(len(part), 0, {})
            continue
        try:
            with rekordbox_lock:
                result = rekordbox_mod.update_tracks(items)
        except rekordbox_mod.RekordboxRunning as exc:
            running = str(exc)
            rest = [it["path"] for it in items] + [p for p, _ in current_paths(paths[i + chunk_size:])]
            break
        except Exception as exc:                          # noqa: BLE001
            # Bis hierher Geschriebenes zaehlt, der Rest wird vorgemerkt statt
            # stumm verloren (frueher: Antwort "0 geschrieben", nichts vorgemerkt).
            errlog.log("rekordbox-tags", exc)
            failure = str(exc)[:300] or exc.__class__.__name__
            rest = [it["path"] for it in items] + [p for p, _ in current_paths(paths[i + chunk_size:])]
            break
        _mytag_base_from_results(cfg, items, result["results"])
        learned = {}
        n_written = 0
        for p, res in result["results"].items():
            written.append(p)
            cid = res.get("content_id")
            if cid and cid != next((it["content_id"] for it in items if it["path"] == p), None):
                learned[p] = cid
            if res.get("written"):
                n_written += 1
                audit_log.log(action, p, ",".join(res["written"]))
        for p, msg in result["errors"].items():
            audit_log.log("rekordbox-tags-fehler", p, msg)
        errors.update(result["errors"])
        if learned:
            with _Handler.lock:
                conn = db_mod.connect(cfg)
                try:
                    db_mod.remember_content_ids(conn, learned)
                finally:
                    conn.close()
        if on_chunk:
            on_chunk(len(part), n_written, result["errors"])
        if result["stopped"]:
            stopped = result["stopped"]
            rest = ([it["path"] for it in items
                     if it["path"] not in result["results"] and it["path"] not in result["errors"]]
                    + [p for p, _ in current_paths(paths[i + chunk_size:])])
            break
    return {"written": written, "errors": errors, "stopped": stopped,
            "running": running, "error": failure, "rest": rest}


def _dj_tempo_lookup(grid, stored):
    """sec -> BPM an dieser Stelle, fuer BeatLoopSize. 0 = unbekannt."""
    segments = (grid or {}).get("segments") or []
    if segments:
        return lambda sec: _dj_segment_tempo(segments, sec)
    bpm = (stored or {}).get("bpm") or 0
    return lambda _sec: bpm


_PHRASE_RESULT_GRID = ("mode", "used", "bpm", "confidence", "first_beat", "downbeat", "changes", "beats",
                       "grid_origin")
_PHRASE_RESULT_PHRASES = ("phrases", "mood", "phrases_origin")


def _merge_phrase_result(stored: dict | None, result: dict, wanted: set) -> dict:
    """Ein Messgang liefert immer beides, gespeichert wird nur das Gewuenschte. Der Rest
    bleibt, wie er war; ohne alten Stand gibt es nichts zu erhalten."""
    if stored is None:
        return result
    merged = dict(result)
    keep = (_PHRASE_RESULT_GRID if "grid" not in wanted else ()) + (_PHRASE_RESULT_PHRASES if "phrases" not in wanted else ())
    merged.update({k: stored[k] for k in keep})
    return merged


# DJ-Ansicht: der Server prueft nur die Form, gerechnet wird im Client (dj.js).
_DJ_PHRASE_KINDS = {"intro", "up", "down", "verse", "bridge", "chorus", "outro"}
_DJ_HOT_LETTERS = "ABCDEFGH"


def _dj_time(value, lo: float = 0) -> float:
    t = float(value)
    if not lo <= t < 86_400:                # auch NaN faellt hier durch
        raise ValueError(f"Zeit außerhalb des Bereichs: {value}")
    return round(t, 4)


def _clean_dj_ramp(ramp) -> dict:
    """Tempo-Rampe eines Abschnitts (dj.js, djRampTimes()): Schlagzahl, Anker [[k, s]] bzw.
    [[k, s, 1]] (von Hand gesetzt, "An Audio anpassen" laesst ihn stehen) und das Tempo je
    Schlag, das der Client aus den ungerundeten Zeiten rechnet. octave: Randtempi nach
    djRampPeriods(); fehlt bei Rampen, die vor dieser Regel gespeichert wurden. from: Tempo am
    Anfang, wenn direkt davor eine andere Rampe endet (djRampBpms())."""
    beats = int(ramp["beats"])               # 0 = offen ("Rampe Start" ohne Ende)
    if not 0 <= beats <= 4096:
        raise ValueError("Ungültige Rampe")
    anchors = []
    for anchor in ramp.get("anchors") or []:
        k, sec = anchor[0], anchor[1]
        if not 0 < int(k) < beats:
            raise ValueError("Ungültiger Rampen-Anker")
        manual = len(anchor) > 2 and bool(anchor[2])
        anchors.append([int(k), _dj_time(sec), 1] if manual else [int(k), _dj_time(sec)])
    tempos = [round(float(b), 3) for b in ramp.get("tempos") or []]
    if len(anchors) > beats or len(tempos) > beats or any(not 20 <= b <= 400 for b in tempos):
        raise ValueError("Ungültige Rampe")
    start = round(float(ramp.get("from") or 0), 3)
    if start and not 20 <= start <= 400:
        raise ValueError("Ungültige Rampe")
    return {"beats": beats, "anchors": anchors, "tempos": tempos, **({"octave": True} if ramp.get("octave") else {}),
            **({"from": start} if start else {})}


def _clean_dj_grid(grid) -> dict | None:
    if grid is None:
        return None
    segments, beats = grid["segments"], grid["beats"]
    if len(segments) > 2000 or len(beats) > 60_000:
        raise ValueError("Beatgrid zu groß")
    clean_segments = []
    for seg in segments:
        bpm, beat = float(seg["bpm"]), int(seg["n"])
        if not 20 <= bpm <= 400 or not 1 <= beat <= 4:
            raise ValueError("Ungültiger Grid-Abschnitt")
        clean = {"t": _dj_time(seg["t"]), "bpm": round(bpm, 3), "n": beat}
        if seg.get("ramp"):
            clean["ramp"] = _clean_dj_ramp(seg["ramp"])
        clean_segments.append(clean)
    return {"segments": clean_segments, "locked": bool(grid.get("locked")),
            "beats": [[int(b[0]), int(b[1])] for b in beats]}


def _clean_dj_phrases(phrases) -> list | None:
    if phrases is None:
        return None
    if len(phrases) > 500:
        raise ValueError("Zu viele Phrasen")
    out = []
    for p in phrases:
        kind, start, end = str(p["kind"]), _dj_time(p["start"]), _dj_time(p["end"])
        if kind not in _DJ_PHRASE_KINDS or end <= start:
            raise ValueError("Ungültige Phrase")
        out.append({"start": start, "end": end, "kind": kind, "num": max(0, min(9, int(p.get("num") or 0)))})
    return out


def _same_cues(a: list, b: list) -> bool:
    """Zwei Cue-Listen gleich, unabhaengig von der Reihenfolge? Zeiten auf 5 ms genau
    (Rekordbox speichert ganze Millisekunden). Jeder Cue sucht sich seinen Partner:
    nach Zeit sortieren reicht nicht, Cue und Loop duerfen an derselben Stelle liegen."""
    def equal(x, y):
        if any(x.get(k) != y.get(k) for k in ("kind", "slot")) or (x.get("name") or "") != (y.get("name") or ""):
            return False
        if list(x.get("color") or []) != list(y.get("color") or []) or bool(x.get("active")) != bool(y.get("active")):
            return False
        lx, ly = x.get("loop_s"), y.get("loop_s")
        return (abs(float(x["position_s"]) - float(y["position_s"])) <= 0.005 and (lx is None) == (ly is None)
                and (lx is None or abs(float(lx) - float(ly)) <= 0.005))

    if len(a) != len(b):
        return False
    rest = list(b)
    for x in a:
        hit = next((i for i, y in enumerate(rest) if equal(x, y)), None)
        if hit is None:
            return False
        del rest[hit]
    return True


def _same_spot(a: dict, b: dict) -> bool:
    return (a["kind"], a.get("slot")) == (b["kind"], b.get("slot")) and abs(a["position_s"] - b["position_s"]) < 0.002


def _clean_dj_cues(cues) -> list | None:
    if cues is None:
        return None
    if len(cues) > 500:
        raise ValueError("Zu viele Cues")
    out, slots = [], set()
    for c in cues:
        kind = str(c["kind"])
        # Cues duerfen vor dem Track liegen: der erste Schlag kann knapp davor sein.
        pos = _dj_time(c["position_s"], lo=-60)
        loop = c.get("loop_s")
        loop = _dj_time(loop) if loop is not None else None
        if loop is not None and loop <= pos:
            raise ValueError("Ungültige Schleife")
        color = [max(0, min(255, int(v))) for v in c["color"]][:3]
        if len(color) != 3:
            raise ValueError("Ungültige Farbe")
        name = str(c.get("name") or "")[:80]
        if kind == "hot":
            slot = int(c["slot"])
            if not 1 <= slot <= 8 or slot in slots:
                raise ValueError("Ungültiger Hot-Cue-Platz")
            slots.add(slot)
            out.append({"kind": "hot", "slot": slot, "label": _DJ_HOT_LETTERS[slot - 1], "name": name,
                        "position_s": pos, "loop_s": loop, "color": color})
        elif kind == "memory":
            item = {"kind": "memory", "slot": None, "label": name, "name": name,
                    "position_s": pos, "loop_s": loop, "color": color}
            # Nur wenn gesetzt, damit die Pruefsumme normaler Cues gleich bleibt.
            if loop is not None and c.get("active"):
                item["active"] = True
            out.append(item)
        else:
            raise ValueError("Unbekannte Cue-Art")
    return out


class _Server(ThreadingHTTPServer):
    # Vorgabe 5: kommen mehr Verbindungen auf einmal (mehrere Fenster, viele Cover),
    # weist macOS sie ab, und im Browser fehlt das Bild.
    request_queue_size = 128


class _Handler(BackupApi, BaseHTTPRequestHandler):
    report_path: Path
    lock = threading.Lock()
    # Nur fuer Schreibzugriffe auf Rekordbox' master.db. Frueher uebernahm das
    # 'lock' oben mit -- und legte damit die ganze Oberflaeche still, solange
    # pyrekordbox die SQLCipher-Datei sicherte und beschrieb (Sekunden, inkl.
    # rohem copyfile der master.db). Ein Pfad (die Pfadkorrektur nach einem
    # Relink) lief ausserdem schon bisher ganz ohne Lock, zwei Rekordbox-
    # Schreibzugriffe konnten sich also ueberholen.
    #
    # REIHENFOLGE-REGEL: Wer 'lock' haelt, darf '_rekordbox_lock' zusaetzlich
    # nehmen -- NIE umgekehrt. Sonst warten zwei Anfragen ueber Kreuz
    # aufeinander. Wer beide braucht und 'lock' nicht schon haelt, nimmt sie
    # deshalb nacheinander, nicht ineinander (siehe
    # _post_rekordbox_add_playlist).
    _rekordbox_lock = threading.Lock()
    _rekordbox_jobs_lock = threading.Lock()
    # Ein Aufnehmen in die Bibliothek zur Zeit: die Pruefung "derselbe Ton ist schon
    # da" sieht nur fertige Zeilen, ein Doppelklick legte sonst alles zweimal an.
    # Aussen, nie nehmen, wer 'lock' haelt.
    _add_lock = threading.Lock()
    protocol_version = "HTTP/1.1"
    timeout = _SOCKET_TIMEOUT_S       # sonst haelt eine offene, stumme Verbindung ihren Thread fuer immer
    _body_left = 0                    # noch ungelesene Bytes des Anfragekoerpers, siehe _guarded()
    # Pfade aus /api/open-file-pick -- landen bewusst nicht in der DB (siehe
    # dort), duerfen aber trotzdem editiert werden (siehe _authorize_path).
    # Prozesslokal, kein Neustart-Ueberlebender; Freigabe verfaellt nach
    # Untaetigkeit (siehe _PickedPaths).
    _unscanned_paths = _PickedPaths()
    # Herkunft der Einzelpruefungen beim ERSTEN Einlesen (tags.read_origin()): Regeln, Quick Fix
    # oder Mixed In Key koennen den Kaufvermerk vor dem Aufnehmen entfernen. Im Tags-Dialog
    # aenderbar (_post_track_source()).
    # "" = von TrackTab neu kodiert, kein Original mehr. Prozesslokal wie _unscanned_paths.
    _drop_origins: dict[str, str] = {}
    # Negativer Cache fuer _try_relocate(): verhindert, dass mehrere Anfragen
    # fuer denselben (weiterhin) fehlenden Pfad je einen vollen
    # Bibliotheks-Scan ausloesen. Prozesslokal, kein Neustart-Ueberlebender.
    _relocate_negative_cache: dict = {}
    _RELOCATE_RETRY_S = 30.0

    def log_message(self, fmt, *args):        # noqa: A003
        pass

    # ── Antwort-Helfer ────────────────────────────────────────────────────
    def _security_headers(self) -> None:
        """
        Grundhaertung fuer jede Antwort -- auch fuer die von Hand gebauten
        (Audio-Streaming, ZIP-Buendel), deshalb eine eigene Methode statt
        ein paar Zeilen in _send().

        nosniff: der MIME-Typ eines Covers steht als freier Text in der
        Audiodatei (siehe _get_cover()); der Browser soll ihn keinesfalls
        selbst uminterpretieren.
        DENY/frame-ancestors: die Oberflaeche hat Knoepfe, die Dateien in den
        Papierkorb legen -- in eine fremde Seite eingebettet waeren die per
        Clickjacking bedienbar.
        CSP: die Seite laedt nichts aus dem Netz nach (CSS, JS, Icons und
        Uebersetzungen sind eingebettet, siehe report._template()), also darf
        sie es auch nicht duerfen. 'unsafe-inline' steht hier, weil genau diese
        Einbettung inline ist; welche Skripte wirklich laufen, begrenzt die Seite
        selbst per Pruefsumme (report._script_policy()). Ausnahme img-src https: -- die
        Cover-Vorschauen der Online-Suche (iTunes/Deezer) kommen von dort.
        """
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        # Nicht "no-referrer": damit schickt der Browser Formulare mit "Origin: null", und
        # _same_origin() lehnt den ZIP-Export ab. Fremde Seiten erfahren auch so nichts.
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("Content-Security-Policy", _CSP)

    def _get_favicon(self) -> None:
        """Favicon eines konfigurierten Shops (?shop=<id>).

        Nur Hosts aus der Shop-Liste -- kein offener Abruf-Proxy. Der Server
        holt das Bild einmal und legt es unter base_dir()/favicons ab.
        """
        qs = parse_qs(urlparse(self.path).query)
        shop_id = (qs.get("shop") or [""])[0]
        host = ""
        for s in cfgmod.load().get("shops", []):
            if s.get("id") == shop_id:
                host = urlparse(str(s.get("url", ""))).hostname or ""
                break
        data = lookup_mod.fetch_favicon(host, cfgmod.resolve("favicons")) if host else None
        if not data:
            self._send(404, b"", "text/plain")
            return
        body, mime = data
        self._send(200, body, mime, {"Cache-Control": "private, max-age=86400"})

    def _send(self, code: int, body: bytes, ctype: str, extra: dict | None = None,
              gzipped: bool = False) -> None:
        """Antwort mit den Standardkopfzeilen.

        'gzipped' heisst: body ist BEREITS gepackt (der Aufrufer hat das
        Ergebnis vorliegen, siehe _serve_report) -- dann wird hier nur noch
        die Kopfzeile gesetzt, nicht erneut gepackt.
        """
        extra = dict(extra or {})
        if gzipped or (_wants_gzip(self.headers.get("Accept-Encoding"))
                       and "Content-Encoding" not in extra
                       and _gzip_ok(ctype, len(body))):
            if not gzipped:
                body = gzip.compress(body, _GZIP_LEVEL)
            extra.setdefault("Content-Encoding", "gzip")
        # Vary immer setzen, auch bei ungepackter Antwort: ob gepackt wird,
        # haengt an der Anfragekopfzeile, und ein Zwischenspeicher darf eine
        # gepackte Antwort nicht an einen Client ohne gzip weiterreichen.
        extra.setdefault("Vary", "Accept-Encoding")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        # Vorgabe ist 'no-store'; ein eigener Cache-Control-Wert in extra
        # ERSETZT ihn, statt zusaetzlich gesendet zu werden. Zwei Header
        # gleichen Namens fasst der Browser zu einer Liste zusammen, in der
        # 'no-store' immer gewinnt -- das eigene max-age blieb dadurch
        # wirkungslos (betraf bisher schon /api/appicon).
        if not any(k.lower() == "cache-control" for k in extra):
            self.send_header("Cache-Control", "no-store")
        self._security_headers()
        for key, value in extra.items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200) -> None:
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    def _fail(self, message: str, code: int = 400) -> None:
        self._json({"ok": False, "error": message}, code)

    def _require_music(self, cfg: dict) -> bool:
        """True wenn Music.app-Integration eingeschaltet ist (cfg["external_music"]
        gesetzt) -- sonst Fehlerantwort und False. Zweite Sicherung hinter der
        Client-Seite (Baum/Knoepfe bleiben dort schon ausgeblendet, siehe
        app.js:MUSIC_NAME) fuer jeden Endpunkt, der sonst still AppleScript an
        Music.app schickt, obwohl der Nutzer die Integration abgeschaltet hat.
        Fuer best-effort-Abgleiche (Papierkorb, Cover, Tag-Umbenennung,
        Konvertieren), die nicht scheitern duerfen, wenn nur der
        Music.app-Teil misslingt, wird cfg["external_music"] direkt an der
        jeweiligen Stelle geprueft statt ueber diese Methode (die antwortet
        mit einem Fehler, was fuer einen Nebeneffekt falsch waere).
        """
        if cfg.get("external_music"):
            return True
        self._fail("Keine Music App in den Einstellungen ausgewählt")
        return False

    def _rekordbox_available(self, cfg: dict) -> bool:
        """True wenn Rekordbox eingestellt ODER automatisch gefunden ist --
        dieselbe Bedingung wie app.js:REKORDBOX_NAME, die dort schon Baum und
        Knoepfe ausblendet. Anders als _require_music() liefert das hier
        keine Fehlerantwort, nur ein bool: die Live-Checks, die diese Methode
        schuetzt (Rekordbox-Praesenz bei "neu analysieren"), sind
        Nebeneffekte eines Erfolgs, kein eigener Endpunkt -- ohne
        installiertes/eingestelltes Rekordbox waeren sie ohnehin nur ein
        Fehlschlag nach Zeitaufwand fuer die (nie vorhandene) master.db,
        kein Fehler, den der Aufrufer melden muesste.
        """
        return bool(cfg.get("external_rekordbox") or media.find_rekordbox())

    # ── Gemeinsame Pruefungen ─────────────────────────────────────────────
    def _query(self) -> dict:
        return {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}

    def _is_own_address(self, host: str, port: int) -> bool:
        """Zeigt Name+Port auf genau diesen Server?

        Der Port gehoert zwingend dazu. Nur den Namen zu pruefen hiesse, jeder
        anderen Seite auf 127.0.0.1 zu vertrauen -- ein Entwicklungsserver auf
        Port 3000, eine Electron-App mit Web-Ansicht, eine beliebige lokal
        ausgelieferte Seite. Alle haetten damit denselben Rang wie die eigene
        Oberflaeche und koennten schreibende Endpunkte bedienen (/api/trash,
        /api/rewrite, /api/settings). Lesen bliebe ihnen zwar verwehrt (es gibt
        keine CORS-Kopfzeilen), Schreiben aber nicht.

        127.0.0.1, localhost und ::1 bleiben alle drei gueltig: die Oberflaeche
        laesst sich unter jedem dieser Namen oeffnen, und welcher davon in der
        Adresszeile steht, entscheidet der Nutzer.
        """
        return bool(host) and host in _LOCAL_HOSTS \
            and port == self.server.server_address[1]

    def _same_origin(self) -> bool:
        """
        Wehrt zwei Angriffe ab, die beide aus dem Browser des Nutzers kommen
        und die die Bindung an 127.0.0.1 nicht verhindert:

        CSRF -- eine beliebige geoeffnete Webseite schickt Schreib-Anfragen an
        den Server. Ohne Content-Type-Pruefung (siehe _body(), es wird einfach
        json.loads() aufgerufen) genuegt dafuer eine "simple request", die der
        Browser ohne Vorabfrage durchlaesst. Angreifbar waere damit alles von
        /api/trash bis /api/settings. Der Abgleich laeuft ueber Name UND Port
        (siehe _is_own_address) -- eine andere Seite auf demselben Rechner ist
        genauso fremd wie eine aus dem Netz.

        DNS-Rebinding -- ein fremder Name, dessen Adresse nach dem ersten
        Laden auf 127.0.0.1 wechselt. Aus Browsersicht ist das derselbe
        Origin, die Antworten waeren also lesbar (Bibliothek, Audiodateien,
        Einstellungen). Dagegen hilft nur der Host-Abgleich: die Anfrage kam
        dann unter einem fremden Namen herein.

        Origin schickt jeder Browser bei POST mit; fehlt er, stammt die
        Anfrage nicht aus einem Browser (curl, eigenes Skript). Lesend bleibt
        das erlaubt, schreibend nicht -- ein Aufruf per curl braucht also
        -H "Origin: http://127.0.0.1:<port>" mit dem echten Port.
        """
        # Host traegt keinen Plan mit sich; ohne Portangabe gilt die
        # http-Vorgabe 80 -- die trifft nur zu, wenn der Server selbst dort
        # laeuft, und wird sonst korrekt abgewiesen.
        if not self._is_own_address(*_split_hostport(self.headers.get("Host"), 80)):
            return False
        if not self._fetch_site_ok():
            return False
        origin = self.headers.get("Origin")
        if origin:
            parts = urlparse(origin)
            # Nur http: der eigene Server spricht nichts anderes. Ein
            # https-Origin auf demselben Port waere ein anderer Origin.
            if parts.scheme != "http":
                return False
            return self._is_own_address(*_split_hostport(parts.netloc, 80))
        return self.command == "GET"

    def _fetch_site_ok(self) -> bool:
        """Weist Anfragen ab, die eine FREMDE Seite ausgeloest hat.

        Luecke, die Host- und Origin-Abgleich offen lassen: ein GET ohne
        Origin ist erlaubt (so ruft der Browser die Seite selbst auf), und
        genau so sieht auch ein <img src="http://127.0.0.1:8756/api/...">
        auf einer beliebigen Webseite aus. Lesen kann die fremde Seite die
        Antwort nicht, ausloesen aber schon: ffmpeg-Laeufe ueber
        /api/spectrogram oder /api/dj-pcm, Temp-Dateien ueber
        /api/download-zip, Netzabrufe ueber /api/check-update.

        Sec-Fetch-Site sagt, woher eine Anfrage stammt; der Browser setzt die
        Kopfzeile selbst, eine Seite kann sie nicht faelschen. "same-origin"
        ist die eigene Oberflaeche, "none" der Nutzer (Adresszeile,
        Lesezeichen, von der App geoeffnet). "cross-site" und "same-site"
        sind fremde Seiten -- "same-site" ist z. B. ein anderer Port auf
        127.0.0.1, also genau der Fall aus _is_own_address().

        Einzige Ausnahme: ein Link auf die Seite selbst (Navigation auf
        _PAGE_ROUTES) -- das laedt nur die Oberflaeche, wie ein Lesezeichen.

        Fehlt die Kopfzeile (aeltere Browser, curl), entscheiden wie bisher
        Host und Origin.
        """
        site = (self.headers.get("Sec-Fetch-Site") or "").strip().lower()
        if site not in ("cross-site", "same-site"):
            return True
        return (self.command == "GET"
                and (self.headers.get("Sec-Fetch-Mode") or "").strip().lower() == "navigate"
                and (self.headers.get("Sec-Fetch-Dest") or "").strip().lower() == "document"
                and urlparse(self.path).path in _PAGE_ROUTES)

    def _known_file(self, path: str):
        """Pfad nur freigeben, wenn er analysiert wurde und noch existiert.

        Ohne self.lock: unter WAL (siehe db.connect) duerfen mehrere Leser
        gleichzeitig ran. Der Lock hat hier nichts geschuetzt -- er hat nur
        alle Endpunkte hintereinander gestellt, auch Audio-Range gegen Cover
        gegen Waveform.
        """
        conn = db_mod.connect(cfgmod.load())
        try:
            row = db_mod.row_for_path(conn, path)
        finally:
            conn.close()
        if row is None:
            return None
        return row if os.path.isfile(path) else None

    def _reject_missing(self, path: str) -> bool:
        """Sagt klar, ob der Pfad unbekannt oder die Datei inzwischen weg ist."""
        conn = db_mod.connect(cfgmod.load())
        try:
            known = db_mod.row_for_path(conn, path) is not None
        finally:
            conn.close()
        if not known:
            self._fail("Unbekannter Pfad", 404)
        else:
            self._fail("Datei existiert nicht mehr", 410)
        return True

    def _authorize_path(self, path: str):
        """Wie _known_file, akzeptiert zusaetzlich Pfade aus einer eigenen
        nativen Dateiauswahl (_post_open_file_pick), die noch nicht gescannt
        sind -- damit Metadaten schon vor dem ersten vollen Scan korrigierbar
        sind. Gibt (DB-Zeile-oder-None, ok) zurueck; row ist None bei einer
        noch ungescannten, aber autorisierten Datei."""
        row = self._known_file(path)
        if row is not None:
            return row, True
        if path in self._unscanned_paths and os.path.isfile(path):
            return None, True
        return None, False

    def _authorize_fast(self, path: str) -> bool:
        """Nur die Ja/Nein-Freigabe, mit kurzem Zwischenspeicher -- fuer die
        reinen Ausliefer-Endpunkte (Audio, Cover, Waveform, Rekordbox-Extras,
        ZIP-Buendel), die die DB-Zeile ohnehin nicht anfassen.

        Anlass: ein Sprung im Track erzeugt eine Range-Anfrage, ein Zug ueber
        den Fortschrittsbalken Dutzende -- alle fuer denselben Pfad, und jede
        ging vorher einzeln durch die Datenbank.

        Bewusst NICHT fuer Endpunkte, die die zurueckgegebene Zeile
        weiterverwenden (_post_rename, _post_rewrite, ...): dort waere eine
        veraltete Zeile ein echter Fehler, keine Unschaerfe. _AUTH_TTL_S ist
        kurz gehalten, und jede Stelle, die selbst schreibt, verschiebt,
        umbenennt oder loescht, verwirft den Eintrag zusaetzlich sofort
        (_invalidate_path()).
        """
        cached = _auth_cache.get(path)
        if cached is not None:
            return cached
        ok = self._authorize_path(path)[1]
        _auth_cache.put(path, ok)
        return ok

    @staticmethod
    def _invalidate_path(*paths: str) -> None:
        """Verwirft gemerkte Freigaben. Pflicht ueberall, wo eine Datei
        geschrieben, verschoben, umbenannt oder geloescht wird."""
        for p in paths:
            if p:
                _auth_cache.drop(p)

    def _try_relocate(self, path: str) -> str | None:
        """Sucht eine Datei, die Music.app nach einer Tag-Aenderung in seinem
        Medienordner umsortiert hat (siehe scanner.find_moved()), an ihrem
        neuen Ort und schreibt die Datenbank darauf um (db.move_path()) --
        wie /api/relink, aber automatisch fuer einen einzelnen Pfad. Nur fuer
        Zeilen, die in der Music.app-Bibliothek stehen -- nur die raeumt
        Music.app eigenstaendig um, ein manuell verwaltetes fehlendes File
        soll keinen vollen Bibliotheks-Scan ausloesen.

        Liefert den neuen Pfad bei einem eindeutigen Treffer, sonst None.
        """
        now = time.monotonic()
        last = self._relocate_negative_cache.get(path)
        if last is not None and now - last < self._RELOCATE_RETRY_S:
            return None

        cfg = cfgmod.load()
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                row = db_mod.row_for_path(conn, path)
                if row is None or not db_mod.is_music_added(conn, path):
                    return None
                known = {r["path"] for r in conn.execute("SELECT path FROM files")}
                missing_row = {"path": path, "size": row["size"],
                               "duration_s": row["duration_s"],
                               "artist": row["artist"], "title": row["title"]}
                old_hash = row["audio_hash"] or ""
                in_rekordbox = path in db_mod.rekordbox_known_paths(conn)
            finally:
                conn.close()

        try:
            found = scanner.find_moved(cfg, [missing_row], known)
        except Exception:                     # noqa: BLE001
            self._relocate_negative_cache[path] = now
            return None

        new_path = found["matches"].get(path)
        if not new_path:
            self._relocate_negative_cache[path] = now
            return None

        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                moved = db_mod.move_path(conn, path, new_path)
            finally:
                conn.close()
        if not moved:
            self._relocate_negative_cache[path] = now
            return None
        audit_log.log("automatisch verschoben", new_path, f"vorher {path}")
        self._relocate_negative_cache.pop(path, None)
        replaced = _remeasure_replaced(cfg, [(new_path, old_hash)])
        if replaced:
            self._rebuild(cfg)
        if in_rekordbox:
            # Frueher blieb Rekordbox hier ganz aussen vor: der Track fehlte dort,
            # bis "Rekordbox abgleichen" ihn ueber andere Wege fand. Im Hintergrund,
            # das Speichern/Abspielen, das hierher fuehrte, wartet nicht darauf.
            # _rekordbox_relocate() biegt nur dieselbe Aufnahme im selben Format um.
            threading.Thread(
                target=self._relocate_rekordbox_later,
                args=(cfg, [{"path": new_path, "prior_path": path}], replaced),
                daemon=True, name="relocate-rekordbox").start()
        # Der alte Pfad ist ab hier unbekannt, der neue freigegeben -- dieser
        # Weg laeuft an _rebuild() vorbei (siehe dort), also hier selbst.
        self._invalidate_path(path, new_path)
        return new_path

    @staticmethod
    def _relocate_rekordbox_later(cfg: dict, moves: list[dict], replaced) -> None:
        try:
            _rekordbox_relocate(cfg, moves, replaced)
        except Exception as exc:                          # noqa: BLE001
            errlog.log("relocate-rekordbox", exc)

    def _authorize_or_relocate(self, path: str):
        """Wie _authorize_path(), sucht aber bei einer fehlenden, in der
        Music.app-Bibliothek stehenden Datei zuerst automatisch nach ihrem
        neuen Ort (siehe _try_relocate), bevor endgueltig "fehlt" gemeldet
        wird -- sonst schlaegt das Speichern nach einer Metadaten-Aktualisierung
        fehl, sobald Music.app die Datei zwischenzeitlich umsortiert hat.
        Gibt (DB-Zeile-oder-None, ok, aktueller_pfad) zurueck."""
        row, ok = self._authorize_path(path)
        if not ok:
            new_path = self._try_relocate(path)
            if new_path is not None:
                path = new_path
                row, ok = self._authorize_path(path)
        return row, ok, path

    @staticmethod
    def _mark_sets(conn) -> tuple:
        """Die Markierungsmengen (plus Genre-/Stimmungs-Analysen), die
        rows_to_payload() braucht.

        Jede davon liest ihre Tabelle vollstaendig -- zusammen an echtem
        Material rund 16.400 Zeilen (vor allem music_added und rekordbox).
        Deshalb gibt es _compact_rows(): fuer eine Liste von Pfaden werden sie
        EINMAL gelesen statt je Pfad neu.
        """
        return (db_mod.ignored_paths(conn), db_mod.corrected_paths(conn),
                db_mod.rekordbox_paths(conn), db_mod.music_added_map(conn),
                db_mod.dup_dismissed_paths(conn), db_mod.genremood_map(conn))

    @staticmethod
    def _compact_rows(conn, cfg: dict, paths, marks: tuple | None = None) -> list:
        """Mehrere DB-Zeilen im kompakten Report-Format, positionsgleich zu
        'paths' -- None, wo es den Pfad nicht (mehr) gibt.

        Die Markierungsmengen werden einmal fuer den ganzen Aufruf gelesen
        (siehe _mark_sets). Wer sie schon hat, reicht sie als 'marks' durch.

        Achtung: rows_to_payload() wird bewusst je Zeile einzeln aufgerufen,
        nicht einmal fuer alle. Es vergibt das Feld 'i' aus der Position in
        seiner Eingabe -- ein Sammelaufruf wuerde daraus 0,1,2,... machen,
        waehrend der Client hier wie bisher ueberall 0 erwartet und den
        richtigen Index selbst setzt.
        """
        if marks is None:
            marks = _Handler._mark_sets(conn)
        out = []
        for path in paths:
            row = db_mod.row_for_path(conn, path)
            out.append(None if row is None
                       else report_mod.rows_to_payload([row], cfg, *marks)[0])
        return out

    @staticmethod
    def _add_sources(sources: dict[str, str], rows: list) -> None:
        """Herkunft (db.sources_map()) in kompakte Zeilen neuer Tracks: sonst fehlte sie bis
        zum naechsten /api/track-stats."""
        for row in rows:
            if row:
                row["pu"] = sources.get(row["p"], "")

    def _compact_row(self, conn, cfg: dict, path: str):
        """Eine DB-Zeile im kompakten Report-Format, wie es der Client fuer
        seine DATA-Zeilen erwartet -- None, wenn es den Pfad nicht (mehr)
        gibt. Erwartet eine offene Verbindung.

        Fuer mehrere Pfade IMMER _compact_rows() nehmen: hier werden die fuenf
        Markierungstabellen je Aufruf komplett gelesen.
        """
        return self._compact_rows(conn, cfg, [path])[0]

    def _body(self, limit: int) -> bytes:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > limit:
            # Nicht gelesener Koerper bleibt bei Keep-Alive im Puffer stehen
            # und wuerde als naechste Anfrage gedeutet -- siehe _body_to_file.
            self.close_connection = True
            raise ValueError(f"Ungültige Länge: {length}")
        return self._read_body(length)

    def _read_body(self, count: int) -> bytes:
        """Einziger Weg an den Anfragekoerper: zaehlt mit, was noch aussteht."""
        data = self.rfile.read(count)
        self._body_left = max(0, self._body_left - len(data))
        return data

    def _body_length(self) -> int:
        """Laenge des Koerpers. ValueError, wenn nicht eindeutig ist, wo die naechste Anfrage
        beginnt: doppelte oder krumme Content-Length, Transfer-Encoding (kann der Server nicht)."""
        given = self.headers.get_all("Content-Length") or []
        if self.headers.get("Transfer-Encoding") or len(given) > 1 \
                or not all(re.fullmatch(r"[0-9]{1,15}", v.strip()) for v in given):
            raise ValueError("Länge der Anfrage ist nicht eindeutig")
        return int(given[0]) if given else 0

    def _body_to_file(self, fh, limit: int) -> int:
        """Liest den Anfragekoerper blockweise in eine offene Datei.

        Warum nicht _body(): dort entsteht der gesamte Inhalt als ein einziges
        bytes-Objekt im Arbeitsspeicher, bevor das erste Byte auf die Platte
        geht. Beim Drag & Drop einer Datei sind das bis zu MAX_UPLOAD, also
        400 MB je Anfrage -- und der Server beantwortet mehrere Anfragen
        gleichzeitig (ThreadingHTTPServer), zwei parallele Ablagen grosser
        WAV-Dateien reichen also fuer einen Speicherengpass.

        Bei unzulaessiger Laenge wird der Koerper NICHT gelesen und die
        Verbindung geschlossen: unter HTTP/1.1 mit Keep-Alive laege er sonst
        noch im Puffer und der Server wuerde ihn als naechste Anfrage lesen.
        """
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > limit:
            self.close_connection = True
            raise ValueError(f"Ungültige Länge: {length}")
        rest = length
        while rest > 0:
            block = self._read_body(min(_CHUNK, rest))
            if not block:
                self.close_connection = True
                raise ValueError("Verbindung brach beim Lesen ab")
            fh.write(block)
            rest -= len(block)
        return length

    # ── Auffangnetz ───────────────────────────────────────────────────────
    def send_response(self, code, message=None):
        # Merken, dass die Antwort begonnen hat -- _guarded() darf dann keine
        # zweite hinterherschicken.
        self._responded = True
        super().send_response(code, message)

    def _guarded(self, dispatch) -> None:
        """Faengt alles, was ein Endpunkt nicht selbst behandelt.

        Ohne das beendet eine unerwartete Ausnahme (ein int("abc") auf einem
        Anfragefeld, ein Sonderfall in einer Bibliothek) die Verbindung ohne
        Antwort: der Browser meldet nur "Failed to fetch", und in der per
        Doppelklick gestarteten App sieht den Traceback niemand. Jetzt gibt es
        eine 500-Antwort mit Text und einen Eintrag im Fehlerprotokoll
        (errlog.py).

        Die Verbindung wird danach geschlossen: ob der Anfragekoerper schon
        gelesen wurde, ist an dieser Stelle unbekannt, und ein Rest im Puffer
        wuerde als naechste Anfrage gedeutet.

        Dasselbe gilt fuer jeden Endpunkt, der seinen Koerper nicht liest: ohne das
        Verwerfen unten koennte eine fremde Webseite im Koerper einer erlaubten Anfrage
        eine zweite mit beliebigen Kopfzeilen verstecken, vorbei an _same_origin().
        """
        self._responded = False
        try:
            self._body_left = self._body_length()
        except ValueError as exc:
            self.close_connection = True
            self._fail(str(exc))
            return
        try:
            dispatch()
            if self._body_left > _DRAIN_MAX:
                self.close_connection = True
            while self._body_left and not self.close_connection:
                if not self._read_body(min(_CHUNK, self._body_left)):
                    self.close_connection = True
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True       # Browser hat abgebrochen
        except Exception as exc:               # noqa: BLE001
            errlog.log(f"{self.command} {self.path.split('?')[0]}", exc)    # urlparse() kann hier selbst werfen
            self.close_connection = True
            if not self._responded:
                try:
                    self._fail(f"Interner Fehler: {exc}", 500)
                except Exception:              # noqa: BLE001
                    pass

    def do_GET(self):                          # noqa: N802
        self._guarded(self._dispatch_get)

    def do_POST(self):                         # noqa: N802
        self._guarded(self._dispatch_post)

    # ── Freigabe des Browsers (access.py) ─────────────────────────────────
    def _access_ok(self, route: str) -> bool:
        """Ob diese Anfrage bedient wird. False = Antwort ist schon geschickt.
        Jeder Dispatcher ruft das direkt nach _same_origin()."""
        port = self.server.server_address[1]
        if self.command == "GET" and route in _PAGE_ROUTES:
            key = (parse_qs(urlparse(self.path).query).get("k") or [""])[0]
            if key:
                # Weiterleiten, damit die Einmal-Kennung nicht in Adresszeile,
                # Verlauf und Lesezeichen stehen bleibt. Ist sie abgelaufen,
                # entscheidet danach das Cookie.
                extra = {"Location": "/tracktab.html"}
                if access_mod.redeem(key):
                    extra["Set-Cookie"] = access_mod.cookie_header(port)
                self._send(303, b"", "text/plain; charset=utf-8", extra)
                return False
        if route in access_mod.OPEN_ROUTES or access_mod.allowed(self.headers.get("Cookie"), port):
            return True
        # Der Koerper eines POST ist ungelesen, siehe _guarded().
        self.close_connection = True
        if route in _PAGE_ROUTES:
            self._send(401, access_mod.LOCKED_HTML.encode("utf-8"), "text/html; charset=utf-8")
        else:
            self._fail("Dieser Browser ist nicht freigegeben. Bitte die Seite neu laden.", 401)
        return False

    def _post_access_request(self) -> None:
        payload = self._json_payload()
        if payload is None:
            return
        req = access_mod.request(str(payload.get("lang") or ""))
        if req is None:
            self._fail("Gerade nicht möglich", 429)
        else:
            self._json(req)

    def _get_access_status(self) -> None:
        state = access_mod.status((parse_qs(urlparse(self.path).query).get("id") or [""])[0])
        extra = {}
        if state == "granted":
            extra["Set-Cookie"] = access_mod.cookie_header(self.server.server_address[1])
        self._send(200, json.dumps({"state": state}).encode("ascii"), "application/json; charset=utf-8", extra)

    # ── GET ───────────────────────────────────────────────────────────────
    def _dispatch_get(self) -> None:
        if not self._same_origin():
            self._send(403, "Anfrage von fremder Herkunft abgelehnt.".encode("utf-8"),
                       "text/plain; charset=utf-8")
            return
        route = urlparse(self.path).path
        if not self._access_ok(route):
            return

        if self._backup_route(self._GET, route):
            return
        if route in _PAGE_ROUTES:
            self._serve_report()
        elif route == "/manifest.json":
            self._get_manifest()
        elif route == "/sw.js":
            self._get_service_worker()
        elif route == "/icon-192.png":
            self._send(200, pwa_mod.ICON_192_PNG, "image/png")
        elif route == "/icon-512.png":
            self._send(200, pwa_mod.ICON_512_PNG, "image/png")
        elif route == "/apple-touch-icon.png":
            self._send(200, pwa_mod.ICON_APPLE_TOUCH_PNG, "image/png")
        elif route == "/api/ping":
            tools_ok, tools_msg = media.available()
            nonce = (parse_qs(urlparse(self.path).query).get("n") or [""])[0]
            self._json({"ok": True, "version": "2.0", "instance": access_mod.instance_id(),
                        "proof": access_mod.ping_proof(nonce, self.server.server_address[1]),
                        "tools_ok": tools_ok, "tools_message": tools_msg})
        elif route == "/api/access-status":
            self._get_access_status()
        elif route == "/api/favicon":
            self._get_favicon()
        elif route == "/api/check-update":
            self._get_check_update()
        elif route == "/api/music-late-moves":
            self._get_music_late_moves()
        elif route == "/api/ignored":
            self._get_ignored()
        elif route == "/api/user-tags":
            self._get_user_tags()
        elif route == "/api/track-stats":
            self._json({"ok": True, **ratings_mod.stats(cfgmod.load(), labels="labels" in self._query())})
        elif route == "/api/rating-changes":
            self._get_rating_changes()
        elif route == "/api/mytag-changes":
            self._get_mytag_changes()
        elif route == "/api/mood-edit":
            self._get_mood_edits()
        elif route == "/api/corrected":
            self._get_corrected()
        elif route == "/api/dup-dismissed":
            self._get_dup_dismissed()
        elif route == "/api/ignored-issues":
            self._get_ignored_issues()
        elif route == "/api/rekordbox":
            self._get_rekordbox()
        elif route == "/api/rekordbox-status":
            self._get_rekordbox_status()
        elif route == "/api/rekordbox-jobs":
            self._get_rekordbox_jobs()
        elif route == "/api/rekordbox-pending":
            self._get_rekordbox_pending()
        elif route == "/api/rekordbox-sync-counts":
            self._get_rekordbox_sync_counts()
        elif route == "/api/scan-counts":
            self._get_scan_counts()
        elif route == "/api/rekordbox-extras":
            self._get_rekordbox_extras()
        elif route == "/api/dj-track":
            self._get_dj_track()
        elif route == "/api/dj-rb-preview":
            self._get_dj_rb_preview()
        elif route == "/api/dj-history":
            self._get_dj_history()
        elif route == "/api/dj-vocals":
            self._get_dj_vocals()
        elif route == "/api/vocals/status":
            self._json({"ok": True, **vocals_mod.JOB.status(),
                        "seconds_per_track": vocals_mod.JOB.seconds_per_track()})
        elif route == "/api/dj-bpms":
            self._get_dj_bpms()
        elif route == "/api/dj-pcm":
            self._get_dj_pcm()
        elif route == "/api/dj-wave":
            self._get_dj_wave()
        elif route == "/api/wave-color":
            self._get_wave_color()
        elif route == "/api/wave-phrases":
            self._get_wave_phrases()
        elif route == "/api/music-added":
            self._get_music_added()
        elif route == "/api/merge-dismissed":
            self._get_merge_dismissed()
        elif route == "/api/audio":
            self._get_audio()
        elif route == "/api/download-zip":
            self._get_download_zip()
        elif route == "/api/download-zip-progress":
            self._get_download_zip_progress()
        elif route == "/api/waveform":
            self._get_waveform()
        elif route == "/api/spectrogram":
            self._get_spectrogram()
        elif route == "/api/appicon":
            self._get_appicon()
        elif route == "/api/settings":
            self._json(settings_mod.describe())
        elif route == "/api/scan/status":
            self._json({"ok": True, **SCAN.state})
        elif route == "/api/new-files":
            self._get_new_files()
        elif route == "/api/new-files/plan":
            self._get_new_files_plan()
        elif route == "/api/grid-seed/status":
            self._json({"ok": True, **GRID_SEED.status()})
        elif route == "/api/rekordbox-tags-sync/status":
            self._json({"ok": True, **TAGS_SYNC.status()})
        elif route == "/api/stems/status":
            self._get_stems_status()
        elif route == "/api/stems/download":
            self._get_stems_download()
        elif route == "/api/stems/model":
            self._json({"ok": True, **self._stems_model_info()})
        elif route == "/api/autocue/proposals":
            self._get_autocue_proposals()
        elif route == "/api/autocue/models":
            self._json({"ok": True, "models": settings_mod.autocue_models_info()})
        elif route == "/api/autocue/model-export":
            self._get_autocue_model_export()
        elif route == "/api/autocue/train-status":
            from .autocue.training import job as autocue_job
            try:
                since = int(self._query().get("from", "0"))
            except ValueError:
                since = 0
            self._json({"ok": True, **autocue_job.JOB.state(since)})

        elif route == "/api/backups":
            self._get_backups()
        elif route == "/api/stats":
            self._get_stats()
        elif route == "/api/stats/library":
            self._get_stats_library()
        elif route == "/api/cover":
            self._get_cover()
        elif route == "/api/playlists":
            self._get_playlists()
        elif route == "/api/playlist-links":
            self._get_playlist_links()
        elif route == "/api/music-playlists":
            self._get_music_playlists()
        elif route == "/api/music-playlist":
            self._get_music_playlist()
        elif route == "/api/rekordbox-playlists":
            self._get_rekordbox_playlists()
        elif route == "/api/rekordbox-playlist":
            self._get_rekordbox_playlist()
        elif route == "/api/rekordbox-smart":
            self._get_rekordbox_smart()
        else:
            self._send(404, b"Not found", "text/plain; charset=utf-8")

    def _serve_report(self) -> None:
        # Der einzige Leser des gebackenen Reports -- und damit die Stelle,
        # an der ein vorgemerkter Neubau faellig wird (siehe _rebuild()).
        # Schlaegt er fehl, wird der vorhandene Stand ausgeliefert: eine
        # leicht veraltete Seite ist besser als gar keine, und der Worker
        # versucht es im Hintergrund weiter.
        global _report_gzip
        REPORT.flush()
        try:
            st = self.report_path.stat()
        except OSError:
            self._send(404, "Report fehlt. Zuerst 'report' ausführen.".encode("utf-8"),
                       "text/plain; charset=utf-8")
            return

        if _wants_gzip(self.headers.get("Accept-Encoding")):
            schluessel = (st.st_mtime_ns, st.st_size)
            with _report_gzip_lock:
                gemerkt = _report_gzip
            if gemerkt is not None and gemerkt[0] == schluessel:
                # Treffer: die Datei wird gar nicht erst gelesen.
                self._send(200, gemerkt[1], "text/html; charset=utf-8", gzipped=True)
                return
            try:
                gepackt = gzip.compress(self.report_path.read_bytes(), _GZIP_LEVEL)
            except OSError:
                self._send(404, "Report fehlt. Zuerst 'report' ausführen.".encode("utf-8"),
                           "text/plain; charset=utf-8")
                return
            with _report_gzip_lock:
                _report_gzip = (schluessel, gepackt)
            self._send(200, gepackt, "text/html; charset=utf-8", gzipped=True)
            return

        try:
            body = self.report_path.read_bytes()
        except OSError:
            self._send(404, "Report fehlt. Zuerst 'report' ausführen.".encode("utf-8"),
                       "text/plain; charset=utf-8")
            return
        self._send(200, body, "text/html; charset=utf-8")

    # Die reinen Lesepfade unten laufen ohne self.lock: unter WAL (siehe
    # db.connect) duerfen Leser parallel zu einem Schreiber ran. Mit Lock
    # warteten sie hinter jedem langen Schreibvorgang (Neubewertung,
    # Umbenennen eines Tag-Werts ueber viele Dateien). _get_playlists()
    # behaelt ihn: es liest zwei Tabellen, die zueinander passen muessen.
    def _get_ignored(self) -> None:
        conn = db_mod.connect(cfgmod.load())
        try:
            paths = sorted(db_mod.ignored_paths(conn))
        finally:
            conn.close()
        self._json({"ignored": paths})

    def _get_rating_changes(self) -> None:
        """Bewertungen, bei denen TrackTab und Rekordbox auseinanderliegen und der Nutzer
        entscheiden muss (ratings.changes()). Nur lesend."""
        groups = ratings_mod.changes(cfgmod.load())
        self._json({"ok": True, "available": groups is not None, "groups": groups or []})

    def _post_rating(self) -> None:
        """Sterne setzen: {paths, rating: 0..5}. Nur Datenbank, nie die Datei
        (Nutzervorgabe). Nach Rekordbox gehen sie mit den uebrigen Metadaten."""
        payload = self._json_payload()
        if payload is None:
            return
        try:
            value = ratings_mod.stars(payload["rating"])
            paths = list(dict.fromkeys(str(p) for p in payload["paths"]))
        except (KeyError, TypeError, ValueError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        cfg = cfgmod.load()
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                if not paths or any(db_mod.row_for_path(conn, p) is None for p in paths):
                    self._fail("Unbekannter Pfad")
                    return
                db_mod.set_ratings(conn, {p: value for p in paths})
            finally:
                conn.close()
        self._json({"ok": True, "rating": value, "count": len(paths)})

    def _post_track_source(self) -> None:
        """Herkunft setzen: {paths, source}, "" leert. Nur Datenbank, nie die Datei
        (Nutzervorgabe), geht auch nicht nach Rekordbox oder Music.app. Einzelpruefungen
        haben keine Zeile: vorgemerkt bis zum Aufnehmen (_drop_origins)."""
        payload = self._json_payload()
        if payload is None:
            return
        source, raw = payload.get("source"), payload.get("paths")
        if not isinstance(source, str) or not isinstance(raw, list) or not raw:
            self._fail("Ungültige Anfrage")
            return
        source = " ".join(source.split())[:_SOURCE_MAX]
        paths = list(dict.fromkeys(str(p) for p in raw))
        with self.lock:
            conn = db_mod.connect(cfgmod.load())
            try:
                drops = {p for p in paths if db_mod.row_for_path(conn, p) is None}
                if any(p not in self._unscanned_paths for p in drops):
                    self._fail("Unbekannter Pfad")
                    return
                db_mod.set_sources(conn, {p: source for p in paths if p not in drops})
                self._drop_origins.update(dict.fromkeys(drops, source))
            finally:
                conn.close()
        self._json({"ok": True, "source": source, "count": len(paths)})

    def _post_rating_resolve(self) -> None:
        """Entscheidungen aus dem Bewertungs-Dialog (ratings.resolve())."""
        payload = self._json_payload()
        if payload is None:
            return
        cfg = cfgmod.load()
        try:
            done = ratings_mod.resolve(cfg, payload.get("decisions") or [], self.lock)
        except ValueError as exc:
            self._fail(str(exc))
            return
        audit_log.log("rekordbox-bewertung", f"{done} Tracks", "entschieden")
        self._json({"ok": True, "changed": done, "groups": ratings_mod.changes(cfg) or [],
                    "stats": ratings_mod.stats(cfg)})

    def _get_mytag_changes(self) -> None:
        """Offene Aenderungen in Rekordbox' TrackTab-Spalte, je Tag zusammengefasst
        (_mytag_groups()). available False = Einstellung aus, Rekordbox nicht lesbar
        oder Spalte fehlt. Nur lesend."""
        cfg = cfgmod.load()
        changes = _mytag_changes(cfg)
        if changes is None:
            self._json({"ok": True, "available": False, "groups": [], "tracks": 0})
            return
        self._json({"ok": True, "available": True, "groups": _mytag_groups(changes),
                    "tracks": len(changes)})

    def _post_mytag_resolve(self) -> None:
        """Entscheidungen aus dem Dialog. decisions: [{kind, name, old, paths,
        action: "take"|"discard"}] ("Spaeter" schickt der Client nicht).
        take    = Aenderung in TrackTab uebernehmen (Stimmungsname -> mood_edit,
                  sonst eigener Tag; renamed = alt entfernen, neu hinzufuegen)
        discard = TrackTab-Stand gilt, das naechste Schreiben setzt ihn in Rekordbox
        In BEIDEN Faellen wandert der Name in den Abgleich-Stand (added/renamed neu:
        hinein, removed/renamed alt: hinaus) -- danach ist die Aenderung nicht mehr
        offen. Fehlt der Stand, beginnt er bei Rekordbox & TrackTab, damit nicht
        entschiedene Aenderungen offen bleiben. Mood-Feld der Dateien nach Einstellung."""
        payload = self._json_payload()
        if payload is None:
            return
        decisions = [d for d in (payload.get("decisions") or [])
                     if isinstance(d, dict) and d.get("action") in ("take", "discard")
                     and d.get("kind") in ("added", "removed", "renamed")]
        cfg = cfgmod.load()
        category = _mytag_category(cfg)
        values = rekordbox_mod.mytag_values(category) if cfg.get("rekordbox_mytags") else None
        if values is None:
            self._fail("Rekordbox-My-Tags sind nicht verfügbar")
            return
        paths = sorted({str(p) for d in decisions for p in (d.get("paths") or []) if str(p) in values})
        mine_all = _mytag_names(cfg, paths) or {}
        changed: set = set()
        now = time.time()
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                base = db_mod.mytag_base_map(conn, category)
                new_base: dict = {}
                for p in paths:
                    b = base.get(p)
                    if b is None:
                        mine = {genremood_mod.field_word(n).casefold() for n in mine_all.get(p, [])}
                        b = set(values[p]) & mine
                    new_base[p] = set(b)

                def add_tag(p, name):
                    key = genremood_mod.mood_key_for_word(name)
                    if key:
                        cur = genremood_mod.effective_mood_keys(
                            db_mod.genremood_moods(conn, p), db_mod.mood_edit(conn, p))
                        if key not in cur:
                            db_mod.set_mood_edit(conn, p, [*cur, key])
                    else:
                        conn.execute("INSERT OR IGNORE INTO user_tags (path, tag, ts) VALUES (?, ?, ?)",
                                     (p, genremood_mod.field_word(name)[:self._USER_TAG_MAX], now))
                    changed.add(p)

                def remove_tag(p, name):
                    key = genremood_mod.mood_key_for_word(name)
                    want = genremood_mod.field_word(name).casefold()
                    if key:
                        cur = genremood_mod.effective_mood_keys(
                            db_mod.genremood_moods(conn, p), db_mod.mood_edit(conn, p))
                        if key in cur:
                            db_mod.set_mood_edit(conn, p, [k for k in cur if k != key])
                    for (tag,) in conn.execute("SELECT tag FROM user_tags WHERE path = ?", (p,)).fetchall():
                        if genremood_mod.field_word(tag).casefold() == want:
                            conn.execute("DELETE FROM user_tags WHERE path = ? AND tag = ?", (p, tag))
                    changed.add(p)

                for d in decisions:
                    name = str(d.get("name") or "").strip()
                    old = str(d.get("old") or "").strip()
                    take = d["action"] == "take"
                    for p in (str(x) for x in d.get("paths") or []):
                        if p not in new_base:
                            continue
                        if d["kind"] in ("added", "renamed") and name:
                            new_base[p].add(name.casefold())
                            if take:
                                add_tag(p, name)
                        gone = name if d["kind"] == "removed" else old if d["kind"] == "renamed" else ""
                        if gone:
                            new_base[p].discard(gone.casefold())
                            if take:
                                remove_tag(p, gone)
                conn.commit()
                db_mod.set_mytag_base(conn, new_base, category)
                tags = db_mod.user_tags_map(conn)
                edits = db_mod.mood_edits_map(conn)
            finally:
                conn.close()
        for d in decisions:
            audit_log.log("rekordbox-mytags", d.get("kind"), f"{d['action']}: {d.get('old') or ''} {d.get('name') or ''} ({len(d.get('paths') or [])})")
        failed: list = []
        if changed:
            rows = {p: self._known_file(p) for p in changed}
            _written, failed = self._write_mood_field(cfg, sorted(changed),
                                                      {p: r for p, r in rows.items() if r is not None})
            self._rebuild(cfg)
        rest = _mytag_changes(cfg) or {}
        self._json({"ok": True, "changed": len(changed), "failed": failed,
                    "user_tags": tags, "mood_edits": edits,
                    "groups": _mytag_groups(rest), "tracks": len(rest)})

    def _get_user_tags(self) -> None:
        conn = db_mod.connect(cfgmod.load())
        try:
            tags = db_mod.user_tags_map(conn)
        finally:
            conn.close()
        self._json({"ok": True, "tags": tags})

    _USER_TAG_MAX = 60

    @classmethod
    def _clean_user_tags(cls, raw) -> list[str]:
        """Freie Tag-Namen: getrimmt, Leerraum zusammengefasst, ohne Doppelte
        (Gross/Klein egal), hoechstens _USER_TAG_MAX Zeichen."""
        out, seen = [], set()
        for item in raw or []:
            # Komma/Semikolon trennen im Mood-Feld der Datei Werte (genremood.field_word()).
            tag = " ".join(str(item).replace(",", " ").replace(";", " ").split())[:cls._USER_TAG_MAX]
            if tag and tag.casefold() not in seen:
                seen.add(tag.casefold())
                out.append(tag)
        return out

    def _adopt_mood_field(self, cfg: dict, paths: list[str]) -> None:
        """Vor einer Aenderung, die das Mood-Feld neu schreibt: fremde Woerter
        darin als eigene Tags uebernehmen (db.adopt_mood_field_tags()), sonst
        gingen sie verloren. Dateien ohne self.lock lesen."""
        if genremood_mod.write_mode(cfg) == "no":
            return
        texts = {p: tags_mod.read_mood(p) for p in paths}
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                for p, text in texts.items():
                    if text:
                        db_mod.adopt_mood_field_tags(conn, p, text)
            finally:
                conn.close()

    def _post_user_tags(self) -> None:
        """Eigene Tags setzen. {path, tags, base}: ersetzt die Tags eines Tracks
        (Tags-Dialog); base = Stand, den der Dialog kannte -- was seither dazukam
        (Rekordbox' My Tags, Mood-Feld), bleibt. {paths, add, remove}: Sammelaktion, uebrige Tags
        bleiben. Wie Merklisten reine Nutzer-Angabe in der DB, nie in der
        Datei; erlaubt sind Bibliothekspfade und eigene Dateiauswahl
        (_authorize_path). Antwort: alle Tags (wie GET), der Client uebernimmt
        sie komplett."""
        try:
            payload = json.loads(self._body(1_000_000).decode("utf-8"))
            single = "path" in payload
            paths = [str(payload["path"])] if single else [str(p) for p in payload["paths"]]
            tags = self._clean_user_tags(payload.get("tags") if single else payload.get("add"))
            remove = [] if single else self._clean_user_tags(payload.get("remove"))
            base = payload.get("base") if single else None
            base = None if base is None else self._clean_user_tags(base)
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        rows: dict = {}
        for p in paths:
            row, ok = self._authorize_path(p)
            if not ok:
                self._fail("Unbekannter Pfad")
                return
            rows[p] = row
        cfg = cfgmod.load()
        self._adopt_mood_field(cfg, paths)
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                if single:
                    if base is not None:
                        seen = {t.casefold() for t in [*base, *tags]}
                        tags += [t for t in db_mod.user_tags_of(conn, paths[0])
                                 if t.casefold() not in seen]
                    db_mod.set_user_tags(conn, paths[0], tags)
                else:
                    db_mod.change_user_tags(conn, paths, tags, remove)
            finally:
                conn.close()
        # Eigene Tags stehen nach der Einstellung mit im Mood-Feld der Datei.
        written, failed = self._write_mood_field(cfg, paths, rows)
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                all_tags = db_mod.user_tags_map(conn)
            finally:
                conn.close()
            # Die Tags stecken auch gebacken in META.userTags -- ohne Neubau
            # stuende nach einem Neuladen der alte Stand da.
            self._rebuild(cfg)
        self._json({"ok": True, "tags": all_tags, "written": written, "failed": failed})

    def _get_mood_edits(self) -> None:
        conn = db_mod.connect(cfgmod.load())
        try:
            edits = db_mod.mood_edits_map(conn)
        finally:
            conn.close()
        self._json({"ok": True, "edits": edits})

    def _post_mood_edit(self) -> None:
        """Stimmungen von Hand setzen (Tags-Dialog). {path, moods}: ersetzt die
        Liste eines Tracks, moods = null nimmt die Bearbeitung zurueck (es gilt
        wieder die Messung). {paths, add, remove}: Sammelaktion auf die jeweils
        geltende Liste. Eine Liste, die genau der Messung entspricht, wird nicht
        als Bearbeitung gespeichert. Steht genremood_write_mood auf "tag",
        landet die geltende Liste auch im Mood-Feld der Datei (ausserhalb von
        self.lock). Antwort: alle Bearbeitungen (wie GET), der Client
        uebernimmt sie komplett."""
        try:
            payload = json.loads(self._body(1_000_000).decode("utf-8"))
            single = "path" in payload
            paths = [str(payload["path"])] if single else [str(p) for p in payload["paths"]]
            moods = payload.get("moods") if single else None
            moods = None if moods is None else genremood_mod.clean_mood_keys(moods)
            add = [] if single else genremood_mod.clean_mood_keys(payload.get("add"))
            remove = [] if single else genremood_mod.clean_mood_keys(payload.get("remove"))
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        rows: dict = {}
        for p in paths:
            row, ok = self._authorize_path(p)
            if not ok:
                self._fail("Unbekannter Pfad")
                return
            rows[p] = row
        cfg = cfgmod.load()
        self._adopt_mood_field(cfg, paths)
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                for p in paths:
                    measured = genremood_mod.mood_keys(db_mod.genremood_moods(conn, p))
                    if single:
                        new = moods
                    else:
                        cur = db_mod.mood_edit(conn, p)
                        base = genremood_mod.clean_mood_keys(cur) if cur is not None else measured
                        new = [m for m in base if m not in remove] + [m for m in add if m not in base]
                    if new is not None and set(new) == set(measured):
                        new = None
                    db_mod.set_mood_edit(conn, p, new)
                conn.commit()
            finally:
                conn.close()
        written, failed = self._write_mood_field(cfg, paths, rows)
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                edits = db_mod.mood_edits_map(conn)
                all_tags = db_mod.user_tags_map(conn)
            finally:
                conn.close()
            # Die Bearbeitungen stecken gebacken in META.moodEdits.
            self._rebuild(cfg)
        self._json({"ok": True, "edits": edits, "tags": all_tags,
                    "written": written, "failed": failed})

    def _write_mood_field(self, cfg: dict, paths: list[str], rows: dict):
        """Mood-Feld der Dateien nach einer Aenderung von Hand (Stimmungen oder
        eigene Tags): geltende Stimmungen, dann eigene Tags (genremood.mood_text()),
        Stand aus der DB. Schreibt bei "Ja" UND "Ja, nur wenn leer" -- "nur wenn
        leer" gilt nur fuer die Analyse (Nutzervorgabe). Schreiben ausserhalb von
        self.lock, nur das DB-Update darin. Gibt (geschrieben, [Pfade mit Fehler])
        zurueck."""
        if genremood_mod.write_mode(cfg) == "no":
            return 0, []
        texts: dict[str, str] = {}
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                for p in paths:
                    texts[p] = genremood_mod.mood_text(db_mod.genremood_moods(conn, p),
                                                       db_mod.mood_edit(conn, p),
                                                       db_mod.user_tags_of(conn, p))
            finally:
                conn.close()
        written, failed = 0, []
        for path, text in texts.items():
            try:
                if text == tags_mod.read_mood(path).strip():
                    continue
                tags_mod.write_tags(path, {"mood": text})
            except Exception:                              # noqa: BLE001
                failed.append(path)
                continue
            audit_log.log("mood-edit", path, "mood")
            written += 1
            row = rows.get(path)
            if row is None:
                continue
            issues = taganomaly_mod.detect(path, row["codec_family"] or "")
            with self.lock:
                conn = db_mod.connect(cfg)
                try:
                    db_mod.update_tag_issues(conn, path, issues)
                    db_mod.refresh_stat(conn, path)
                finally:
                    conn.close()
            self._queue_music_tags(cfg, path, row, {"mood": text})
        return written, failed

    def _get_playlists(self) -> None:
        """Baum-Definitionen und Zuordnungen in einem Zug.

        Gehoert wie /api/ignored und /api/corrected zur
        _rebuild()-Ausnahme: der gebackene data/tracktab.html traegt zwar die
        Definitionen (report.build_html -> META.playlists, damit der Baum schon
        vor dem ersten Fetch steht), aber jede Aenderung daran ueber einen
        vollen Rebuild zu schicken waere bei ueber 10.000 Zeilen und knapp 9 MB
        Report unbrauchbar. Der Client zieht stattdessen live nach.
        """
        with self.lock:
            conn = db_mod.connect(cfgmod.load())
            try:
                nodes = db_mod.playlists_all(conn)
                items = db_mod.playlist_items_map(conn)
            finally:
                conn.close()
        self._json({"ok": True, "playlists": nodes, "items": items})

    def _get_music_playlists(self) -> None:
        """Playlisten-Baum aus Music.app -- nur lesend.

        Wird bewusst NICHT beim Laden der Seite geholt, sondern erst beim
        Aufklappen des Astes: der AppleScript-Aufruf startet Music.app, wenn
        es nicht laeuft, und das soll nicht als Nebenwirkung eines
        Seitenaufrufs passieren.
        """
        if not self._require_music(cfgmod.load()):
            return
        try:
            nodes = media.music_playlists()
        except Exception as exc:                  # noqa: BLE001
            self._json({"ok": False, "error": str(exc)[:300]})
            return
        self._json({"ok": True, "playlists": nodes})

    def _get_music_playlist(self) -> None:
        """Tracks einer Music.app-Playlist in ihrer Reihenfolge.

        Ergaenzt jeden Track um 'known': ob TrackTab eine Datenbankzeile zu
        diesem Pfad hat. Daran haengt die Markierung im Baum -- ein Track ohne
        lokale Datei (Apple-Music-Cloud) oder einer, den unser Scan nie
        gesehen hat, wird in der Liste als solcher gekennzeichnet, statt still
        zu fehlen.
        """
        # _query() liefert bereits flache Zeichenketten (siehe dort) -- ein
        # zusaetzliches [0] wuerde daraus den ersten Buchstaben machen.
        pid = self._query().get("id", "")
        if not pid:
            self._fail("Keine Playlist angegeben")
            return
        if not self._require_music(cfgmod.load()):
            return
        try:
            tracks = media.music_playlist_tracks(pid)
        except Exception as exc:                  # noqa: BLE001
            self._json({"ok": False, "error": str(exc)[:300]})
            return
        conn = db_mod.connect(cfgmod.load())
        try:
            meta = playlistsync.file_meta(conn)
        finally:
            conn.close()
        known = set(meta)
        cloud = playlistsync.cloud_matcher(meta)
        for tr in tracks:
            # Eigener Track, den Music nur noch als Cloud-Eintrag fuehrt (z. B. nach
            # einer Aenderung am iPhone): ueber Titel/Interpret/Groesse zuordnen.
            if not tr.get("path"):
                hit = cloud(tr)
                if hit:
                    tr["path"] = hit
                    tr["cloud"] = True
            # Music.app und unsere Datenbank koennen denselben Pfad in
            # unterschiedlicher Unicode-Normalform fuehren (macOS liefert
            # Umlaute je nach Quelle als NFD oder NFC) -- ohne den Abgleich
            # ueber beide Formen gaelte "Grueoesse.mp3" faelschlich als
            # unbekannt.
            path = tr.get("path") or ""
            tr["known"] = bool(path) and (
                path in known
                or unicodedata.normalize("NFC", path) in known
                or unicodedata.normalize("NFD", path) in known)
        self._json({"ok": True, "tracks": tracks})

    def _get_rekordbox_playlists(self) -> None:
        """Playlisten-Baum aus Rekordbox -- nur lesend.

        Laeuft ueber rekordbox._open_cached(), oeffnet master.db also nur
        dann neu, wenn sie sich geaendert hat. Wie beim Music-Ast erst beim
        Aufklappen geholt, nicht beim Laden der Seite.
        """
        try:
            nodes = rekordbox_mod.playlists()
        except Exception as exc:                  # noqa: BLE001
            self._json({"ok": False, "error": str(exc)[:300]})
            return
        self._json({"ok": True, "playlists": nodes})

    def _get_rekordbox_smart(self) -> None:
        """Regeln einer Rekordbox-Smart-Playlist (id, samt Vorgemerktem) und die Werte fuer
        den Regel-Editor (Tonarten, My Tags). Ohne id nur die Werte. Schreibt nichts."""
        node_id = self._query().get("id", "")
        try:
            rules = rbjobs_mod.smart_rules(node_id, self._rekordbox_jobs()) if node_id else None
            options = rekordbox_mod.smart_options()
        except Exception as exc:                  # noqa: BLE001
            self._fail(str(exc)[:300], 500)
            return
        self._json({"ok": True, "rules": rules, **options})

    def _post_rekordbox_smart_count(self) -> None:
        """Vorschau im Regel-Editor: wie viele Tracks trifft {rules}? count = null, wenn sich
        eine Regel nicht nachrechnen laesst. base wie bei "rules". Schreibt nichts."""
        payload = self._json_payload()
        if payload is None:
            return
        try:
            base = payload.get("base")
            rules = rbsmart_mod.clean(payload.get("rules"), base if base else None)
        except ValueError as exc:
            self._json({"ok": True, "count": None, "invalid": str(exc)})
            return
        try:
            count = rekordbox_mod.smart_match_count(rules)
        except Exception as exc:                  # noqa: BLE001
            errlog.quiet("server.rekordbox_smart_count", exc)
            count = None
        self._json({"ok": True, "count": count})

    def _get_rekordbox_playlist(self) -> None:
        """Tracks einer Rekordbox-Playlist samt Abgleich gegen unsere Datenbank."""
        # _query() liefert bereits flache Zeichenketten (siehe dort) -- ein
        # zusaetzliches [0] wuerde daraus den ersten Buchstaben machen.
        pid = self._query().get("id", "")
        if not pid:
            self._fail("Keine Playlist angegeben")
            return
        try:
            tracks = rekordbox_mod.playlist_tracks(pid)
        except rekordbox_mod.SmartListUnsupported as exc:
            # Kein Fehlerfall der Anwendung, sondern eine bekannte Grenze der
            # Bibliothek (siehe SmartListUnsupported) -- als leere, aber
            # gueltige Antwort melden, damit der Baum nicht wie kaputt wirkt.
            self._json({"ok": True, "tracks": [], "unsupported": True,
                        "error": str(exc)[:200]})
            return
        except Exception as exc:                  # noqa: BLE001
            self._json({"ok": False, "error": str(exc)[:300]})
            return
        conn = db_mod.connect(cfgmod.load())
        try:
            known = {r["path"] for r in conn.execute("SELECT path FROM files")}
        finally:
            conn.close()
        # macOS-Standardvolumes sind case-insensitiv, aber case-preserving:
        # derselbe Ordner kann in Rekordbox' FolderPath und in unserem
        # eigenen Scan mit unterschiedlicher Gross-/Kleinschreibung stehen
        # (z.B. ein von Hand umbenannter Artist-Ordner), obwohl es dieselbe
        # Datei ist. loose_index bildet Normalisierung+Kleinschreibung auf
        # den tatsaechlichen DB-Pfad ab, damit ein Treffer trotzdem zaehlt.
        loose_index: dict[str, str] = {}
        for p in known:
            for variant in (p, unicodedata.normalize("NFC", p), unicodedata.normalize("NFD", p)):
                loose_index[variant.casefold()] = p
        for tr in tracks:
            path = tr.get("path") or ""
            if not path:
                tr["known"] = False
                continue
            if path in known:
                tr["known"] = True
                continue
            match = (loose_index.get(unicodedata.normalize("NFC", path).casefold())
                      or loose_index.get(unicodedata.normalize("NFD", path).casefold())
                      or loose_index.get(path.casefold()))
            if match:
                # Client indiziert Zeilen exakt ueber den DB-Pfad
                # (ROW_BY_PATH) -- ohne diese Korrektur waere der Track als
                # "known" markiert, aber ueber seinen eigenen (abweichend
                # geschriebenen) Pfad trotzdem nicht auffindbar.
                tr["path"] = match
                tr["known"] = True
            else:
                tr["known"] = False
        self._json({"ok": True, "tracks": tracks})

    def _get_corrected(self) -> None:
        conn = db_mod.connect(cfgmod.load())
        try:
            paths = sorted(db_mod.corrected_paths(conn))
        finally:
            conn.close()
        self._json({"corrected": paths})

    def _get_dup_dismissed(self) -> None:
        conn = db_mod.connect(cfgmod.load())
        try:
            paths = sorted(db_mod.dup_dismissed_paths(conn))
        finally:
            conn.close()
        self._json({"dup_dismissed": paths})

    def _get_ignored_issues(self) -> None:
        conn = db_mod.connect(cfgmod.load())
        try:
            data = db_mod.ignored_issues_map(conn)
        finally:
            conn.close()
        self._json({"ignored_issues": data})

    def _post_ignore_issues(self) -> None:
        """Einzelne Auffaelligkeiten je Track ignorieren: {items: [{path, code}], flag}."""
        try:
            payload = json.loads(self._body(1_000_000).decode("utf-8"))
            items = [(str(i["path"]), str(i["code"])) for i in payload["items"]]
            flag = bool(payload["flag"])
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        if not items:
            self._fail("Keine Einträge angegeben")
            return
        with self.lock:
            conn = db_mod.connect(cfgmod.load())
            try:
                for p, _c in items:
                    if db_mod.row_for_path(conn, p) is None:
                        self._fail("Unbekannter Pfad")
                        return
                db_mod.set_issues_ignored(conn, items, flag)
            finally:
                conn.close()
        self._json({"ok": True, "flag": flag, "count": len(items)})

    def _post_comment_plan(self) -> None:
        """Kommentar-Feld nach Muster (commentfield.plan_map()): je Track, dessen Kommentar
        nicht passt, der neue. {paths} grenzt ein. Mit {draft: {comment_*: Wert}} die
        Vorschau der Einstellungsseite fuer noch nicht gespeicherte Werte: nur Zahlen und
        Beispiele. Liest nur, geschrieben wird ueber /api/tag-replace."""
        try:
            payload = json.loads(self._body(2_000_000).decode("utf-8") or "{}")
            paths = payload.get("paths")
            paths = None if paths is None else [str(p) for p in paths]
            draft = payload.get("draft")
            cfg = dict(cfgmod.load())
            if draft is not None:
                clean = settings_mod.validate({k: v for k, v in draft.items() if k.startswith("comment_")})
                cfg.update(clean)
        except (ValueError, TypeError, AttributeError) as exc:
            self._fail(str(exc))
            return
        # Liest Dateien, wenn das Muster {energy_mik} enthaelt -- deshalb ohne self.lock.
        conn = db_mod.connect(cfg)
        try:
            commentfield_mod.fill_mik_energy(conn, cfg, paths)
        finally:
            conn.close()
        counts: dict[str, int] = {}
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                plans = commentfield_mod.plan_map(conn, cfg, paths, counts)
                ignored = {p for p, codes in db_mod.ignored_issues_map(conn).items()
                           if commentfield_mod.CODE in codes}
            finally:
                conn.close()
        on = commentfield_mod.pattern_of(cfg) is not None
        if draft is None:
            self._json({"ok": True, "on": on, "plans": plans})
            return
        change = [p for p in plans if p not in ignored]
        self._json({"ok": True, "on": on, "change": len(change), "ignored": len(ignored),
                    "same": counts.get("same", 0), "text": counts.get("text", 0),
                    "skipped": counts.get("marker", 0) + counts.get("genre", 0),
                    "examples": commentfield_mod.examples({p: plans[p] for p in change})})

    def _get_rekordbox(self) -> None:
        conn = db_mod.connect(cfgmod.load())
        try:
            paths = sorted(db_mod.rekordbox_paths(conn))
        finally:
            conn.close()
        self._json({"paths": paths})

    def _get_rekordbox_pending(self) -> None:
        """Anzahl der fuer Rekordbox vorgemerkten Tag-Aenderungen (Zaehler am
        Knopf "Rekordbox abgleichen")."""
        conn = db_mod.connect(cfgmod.load())
        try:
            count = (db_mod.rekordbox_pending_count(conn)
                     + db_mod.rekordbox_stem_pending_count(conn))
        finally:
            conn.close()
        self._json({"count": count})

    def _get_scan_counts(self) -> None:
        """Zaehler im Scan-Dialog (jobs.scan_counts()): wie viele Tracks noch keine
        Cutoff-/Lautheits-/Genre-Daten haben, dazu die Gesamtzahl fuer "Vollstaendig".
        Reiner Lesezugriff (WAL), ohne self.lock."""
        cfg = cfgmod.load()
        conn = db_mod.connect(cfg)
        try:
            counts = jobs.scan_counts(conn, cfg)
        finally:
            conn.close()
        self._json({"ok": True, **counts})

    def _get_rekordbox_sync_counts(self) -> None:
        """Zaehler im Dialog "Rekordbox abgleichen": tags = Tracks, deren Metadaten von
        Rekordbox abweichen (dieselbe Auswahl wie _RekordboxTagsSync), load = Tracks, deren
        Stand in Rekordbox seit dem letzten Laden neu oder geaendert ist (dieselbe Auswahl
        wie _post_rekordbox_import(), ohne die Analysedateien zu lesen). Beide aus EINEM
        Durchlauf ueber Rekordbox (gemerkt bis sich die master.db aendert). None = Rekordbox
        nicht lesbar."""
        cfg = cfgmod.load()
        stamps = rekordbox_mod.track_stamps()
        if not stamps:
            self._json({"ok": True, "tags": None, "load": None, "vocals": None})
            return
        tags = sum(1 for fields in rekordbox_mod.tag_diff_map(_tag_rows(cfg)).values()
                   if _tag_update_needed(fields))
        conn = db_mod.connect(cfg)
        try:
            paths, snaps = db_mod.rekordbox_paths(conn), db_mod.rb_snapshot_stamps(conn)
        finally:
            conn.close()
        anlz_times = rekordbox_mod.track_anlz_times()
        load = sum(1 for p in paths if p in stamps
                   and not _rb_stamp_same(snaps.get(p), stamps[p], anlz_times.get(p, "")))
        # Vocal-Leiste: liest derselbe Schritt mit (gridstore.SeedJob), None = Quelle nicht Rekordbox.
        vocal_todo = vocals_mod.rekordbox_todo(cfg, rekordbox_mod.track_vocal_stamps())
        self._json({"ok": True, "tags": tags, "load": load,
                    "vocals": None if vocal_todo is None else len(vocal_todo)})

    def _get_rekordbox_status(self) -> None:
        """
        Leichter Vorab-Check, ob Rekordbox gerade laeuft -- die Oberflaeche
        fragt das VOR einem Schreibversuch ab (Knopf-Klick), damit ein
        laufendes Rekordbox erst gar keinen Schreibzugriff mehr ausloest.
        add_tracks_to_playlist() prueft ohnehin nochmal selbst (die
        eigentliche Absicherung gegen eine beschaedigte Bibliothek), dieser
        Endpunkt ist nur die schnellere, klarere Rueckmeldung davor.
        """
        try:
            # Der Cloud-Sync-Dienst schreibt ebenfalls in master.db -- fuer
            # die Oberflaeche zaehlt er wie ein geoeffnetes Rekordbox, nur
            # mit eigener Meldung ("agent").
            running, agent = rekordbox_mod.running_state()
        except Exception as exc:                     # noqa: BLE001
            self._fail(str(exc), 500)
            return
        conn = db_mod.connect(cfgmod.load())
        try:
            jobs, rev = db_mod.rekordbox_job_count(conn), db_mod.rekordbox_jobs_rev(conn)
        finally:
            conn.close()
        # jobs: warten Auftraege, reiht der Client weitere dahinter ein (Reihenfolge).
        # rev: hat ein anderes Fenster etwas daran geaendert, laedt er sie neu.
        self._json({"ok": True, "running": running or agent, "agent": agent and not running,
                    "jobs": jobs, "rev": rev})

    def _rekordbox_jobs(self, fn=None, *args):
        """Wartende Auftraege (rbjobs.py); fn(conn, *args) laeuft vorher im selben Lock."""
        with self.lock:
            conn = db_mod.connect(cfgmod.load())
            try:
                if fn is not None:
                    fn(conn, *args)
                return db_mod.rekordbox_jobs(conn)
            finally:
                conn.close()

    def _get_rekordbox_jobs(self) -> None:
        self._json({"ok": True, "jobs": self._rekordbox_jobs()})

    def _post_rekordbox_jobs(self) -> None:
        """Aenderung am Rekordbox-Baum vormerken: {op, id, parent_id, before_id, name,
        node_name, folder, tmp_id, paths, rules, base} (rbjobs.clean()). Schreibt nichts nach Rekordbox."""
        payload = self._json_payload()
        if payload is None:
            return
        skipped: list[str] = []
        try:
            jobs = self._rekordbox_jobs()
            job = rbjobs_mod.clean(payload, jobs)
            if job["op"] == "add":
                paths = list(dict.fromkeys(str(p) for p in (payload.get("paths") or []) if p))
                if not paths:
                    raise ValueError("Keine Datei angegeben.")
                for p in paths:
                    if self._known_file(p) is None:
                        self._reject_missing(p)
                        return
                try:
                    skipped = rbjobs_mod.already_there(job["node_id"], paths, jobs)
                except Exception as exc:              # noqa: BLE001
                    # Nicht lesbar: vormerken, beim Uebertragen wird ohnehin geprueft.
                    errlog.quiet("server.rekordbox_jobs", exc)
                job["paths"] = [p for p in paths if p not in set(skipped)]
            if job["op"] != "add" or job["paths"]:
                with self.lock:
                    conn = db_mod.connect(cfgmod.load())
                    try:
                        # Unter dem Lock noch einmal: ein anderes Fenster kann inzwischen uebertragen haben.
                        rbjobs_mod.clean(payload, db_mod.rekordbox_jobs(conn))
                        job["id"] = db_mod.rekordbox_job_add(conn, job)
                    finally:
                        conn.close()
        except ValueError as exc:
            self._fail(str(exc))
            return
        self._json({"ok": True, "id": job.get("id"), "queued": job["paths"], "skipped": skipped,
                    "jobs": self._rekordbox_jobs()})

    def _post_rekordbox_jobs_discard(self) -> None:
        """Vorgemerktes verwerfen: {ids: [...]} (samt allem, was darauf aufbaut) oder
        {id, paths: [...]} = einzelne Tracks eines "add"."""
        payload = self._json_payload()
        if payload is None:
            return
        # Waehrend ein Schritt laeuft, kann genau dieser Auftrag gerade nach Rekordbox gehen:
        # verworfen hiesse dann "steht nirgends", obwohl er dort landet.
        if not self._rekordbox_jobs_lock.acquire(blocking=False):
            self._fail("Die Änderungen werden gerade übertragen. Bitte danach noch einmal versuchen.", 409)
            return
        try:
            if payload.get("paths") is not None:
                jobs = self._rekordbox_jobs(db_mod.rekordbox_job_drop_paths, int(payload["id"]),
                                            [str(p) for p in payload["paths"]])
            else:
                jobs = self._rekordbox_jobs(db_mod.rekordbox_jobs_discard, [int(i) for i in payload["ids"]])
        except (KeyError, TypeError, ValueError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        finally:
            self._rekordbox_jobs_lock.release()
        self._json({"ok": True, "jobs": jobs})

    def _post_rekordbox_jobs_step(self) -> None:
        """Uebertraegt den naechsten wartenden Auftrag (rbjobs.step()). Der Client ruft so
        lange auf, bis nichts mehr wartet: jeder Schritt steht danach fest, und startet
        Rekordbox zwischendurch, bleibt der Rest vorgemerkt."""
        payload = self._json_payload()
        if payload is None:
            return
        cfg = cfgmod.load()
        session = str(payload.get("session") or "")
        # Auftraege, die in diesem Lauf schon gescheitert sind (rbjobs.held()).
        skip = {i for i in (payload.get("skip") or []) if isinstance(i, int)}

        def write(fn):
            with rekordbox_mod.backup_session(session), self._rekordbox_lock:
                return fn()

        # Zwei Fenster duerfen denselben Auftrag nicht gleichzeitig uebertragen. Kurz warten:
        # auch das Verwerfen haelt die Sperre, aber nur fuer Millisekunden.
        if not self._rekordbox_jobs_lock.acquire(timeout=0.5):
            self._json({"ok": False, "error": "Die Änderungen werden gerade schon übertragen."}, 409)
            return
        try:
            out = rbjobs_mod.step(
                lambda: db_mod.connect(cfg), self.lock,
                lambda paths, rows, pid: self._rekordbox_push(paths, rows, pid, session, cfg),
                write, self._known_file, skip)
        except rekordbox_mod.RekordboxRunning as exc:
            self._json({"ok": False, "error": str(exc), "sticky": True}, 500)
            return
        except Exception as exc:                     # noqa: BLE001
            errlog.quiet("server.rekordbox_jobs_step", exc)
            self._fail(str(exc), 500)
            return
        finally:
            self._rekordbox_jobs_lock.release()
        job = out["job"]
        if job and job["op"] != "add" and not out.get("failed"):
            audit_log.log("rekordbox", "", f"Playlist {job['op']} (vorgemerkt): „{job['name'] or job['node_name']}\""
                          + (f" entfallen: {out['dropped']}" if out.get("dropped") else ""))
        self._json({"ok": True, **out, "jobs": self._rekordbox_jobs()})

    def _get_merge_dismissed(self) -> None:
        """Dauerhaft ausgeblendete Zusammenfuehrungs-Vorschlaege aller drei
        Felder (Genre/Interpret/Album) -- Werte- und Gruppenlisten selbst
        kommen aus dem bereits im Client gehaltenen DATA, ein Server-Roundtrip
        dafuer waere unnoetig (siehe app.js groupCounts())."""
        conn = db_mod.connect(cfgmod.load())
        try:
            dismissed = {
                field: [{"a": a, "b": b} for a, b in
                        sorted(db_mod.merge_dismissed_pairs(conn, field))]
                for field in ("genre", "artist", "album")
            }
        finally:
            conn.close()
        self._json({"dismissed": dismissed})

    def _get_music_added(self) -> None:
        conn = db_mod.connect(cfgmod.load())
        try:
            added = db_mod.music_added_map(conn)
        finally:
            conn.close()
        self._json({"added": added, "own": added.own})

    def _get_rekordbox_extras(self) -> None:
        """
        Cues + farbige Waveform aus Rekordbox fuer einen Track, falls dort
        analysiert. 'Nicht in Rekordbox' ist der erwartete Normalfall und
        deshalb kein Fehlerstatus, sondern {"available": false}.
        """
        path = self._query().get("path", "")
        if not path or not self._authorize_fast(path):
            self._reject_missing(path)
            return
        cfg = cfgmod.load()
        extras = rekordbox_mod.get_track_extras(path)
        # In der DJ-Ansicht bearbeitete Cues gelten ueberall, auch fuer Tracks,
        # die Rekordbox gar nicht kennt. cues_own: sie liegen schon auf der
        # eigenen Zeitachse, der Versatz zu Rekordbox faellt weg.
        conn = db_mod.connect(cfg)
        try:
            own_cues = db_mod.get_dj_track(conn, path)["cues"]
            snap = db_mod.get_rb_snapshot(conn, path)
        finally:
            conn.close()
        # Festgehaltener Stand wie im DJ-Editor. Loops zeigen diese Player nicht.
        if snap and snap["cues"] is not None and extras and "error" not in extras:
            extras = {**extras, "cues": [c for c in snap["cues"] if c.get("loop_s") is None]}
        if own_cues is not None and (extras is None or "error" not in extras):
            # Die anderen Player kennen nur die Tracklaenge, nichts davor.
            own_cues = [{**c, "position_s": max(0.0, c["position_s"])} for c in own_cues]
            self._json({"available": True, "cues": own_cues, "cues_own": True})
            return
        if extras is None:
            self._json({"available": False})
            return
        if "error" in extras:
            self._json({"available": False, "retry": True})
            return
        self._json({"available": True, **extras})

    # Anschluesse fuer BackupApi (backupapi.py).
    def _scan_busy(self) -> bool:
        # followup: die Nacharbeit (_after_scan()) schreibt noch in die Datenbank.
        return SCAN.is_running() or bool(SCAN.state.get("followup"))

    def _after_move(self, cfg: dict, remeasure: list[str]) -> None:
        """Nach dem Umzug: bestaetigte andere Aufnahmen neu messen (migrate.build()), neue
        Ordner beobachten, Liegengebliebenes pruefen, Auffaelligkeiten neu bewerten (das
        Backup kann von einer aelteren Fassung stammen)."""
        with self.lock:
            self._rebuild(cfg)
        helper = _Handler.__new__(_Handler)              # der Lauf ueberlebt die Anfrage

        def resume() -> None:
            if remeasure:
                try:
                    jobs.run_scan(cfg, paths=remeasure, force=True)
                    with helper.lock:
                        conn = db_mod.connect(cfg)
                        try:
                            rows = helper._compact_rows(conn, cfg, remeasure)
                        finally:
                            conn.close()
                        helper._rebuild(cfg)
                    NEW_FILES_RELINK.remeasured = tuple(remeasure)
                    NEW_FILES_RELINK.publish([{"old": p, "new": p, "row": r}
                                              for p, r in zip(remeasure, rows) if r])
                except Exception as exc:                 # noqa: BLE001
                    errlog.log("Umzug: andere Aufnahme neu messen", exc)
            FSWATCH.refresh()
            NEW_FILES.reconcile()
            NEW_FILES_RELINK.kick()
            _recheck_tags_if_new(cfg, 0)
        threading.Thread(target=resume, name="fswatch-refresh", daemon=True).start()

    def _get_backups(self) -> None:
        cfg = cfgmod.load()
        backups = backup_mod.list_backups(cfg)
        items = [{"name": p.name, "size": p.stat().st_size} for p in reversed(backups)]
        self._json({"ok": True, "backups": items, "dir": str(backup_mod.backup_dir(cfg))})

    def _get_stats(self) -> None:
        """Jahres-/Monats-Statistik, lazy gebaut (siehe stats.is_stale()).

        Kein self.lock: reiner Lesezugriff auf events/files unter WAL,
        Schreiben geht nur an stats.json (Dateisystem), nicht an die DB.
        """
        cfg = cfgmod.load()
        conn = db_mod.connect(cfg)
        try:
            data = (stats_mod.build(cfg, conn) if stats_mod.is_stale(cfg, conn)
                    else stats_mod.read(cfg))
        finally:
            conn.close()
        self._json({"ok": True, **data})

    def _get_stats_library(self) -> None:
        """Bibliotheks-Kennzahlen (Bestand, Zugaenge, Abdeckung). Kein
        self.lock und kein Cache: reine Leseabfrage unter WAL, siehe
        stats.library()."""
        cfg = cfgmod.load()
        conn = db_mod.connect(cfg)
        try:
            data = stats_mod.library(cfg, conn)
        finally:
            conn.close()
        # Gesamtzahlen der anderen Programme, nur wenn sie eingestellt sind.
        # Music.app nur aus dem Zwischenspeicher (ein frisches Lesen kostet
        # ~22 s und startet Music.app), Rekordbox ueber die gecachte Verbindung.
        sources = data["sources"]
        if cfg.get("external_music"):
            sources["music"]["library"] = MUSIC_INDEX.peek_count()
        else:
            sources.pop("music")
        # Bewusst nur ausgewaehlt, kein automatisch gefundenes Rekordbox --
        # dieselbe Bedingung wie app.js:REKORDBOX_NAME.
        if cfg.get("external_rekordbox"):
            sources["rekordbox"]["collection"] = rekordbox_mod.collection_count()
        else:
            sources.pop("rekordbox")
        self._json({"ok": True, **data})

    def _post_stats_rebuild(self) -> None:
        """Expliziter 'Neu berechnen'-Knopf -- erzwingt den Rebuild
        unabhaengig vom Staleness-Vergleich."""
        cfg = cfgmod.load()
        conn = db_mod.connect(cfg)
        try:
            data = stats_mod.build(cfg, conn)
        finally:
            conn.close()
        self._json({"ok": True, **data})

    def _get_check_update(self) -> None:
        """Update-Pruefung gegen die GitHub-Releases-API (lookup.check_update()).

        Ohne Parameter = manuell (Link im Einstellungen-Dialog), immer frisch.
        `auto=1` = Start-Hinweis (app.js, checkUpdateOnStart()): nur bei
        eingeschaltetem update_check_on_start, sonst `disabled` ohne
        Netzabruf; das Ergebnis kommt aus dem Zwischenspeicher, damit nicht
        jedes Neuladen der Seite GitHub fragt."""
        query = self._query()
        auto = query.get("auto") == "1"
        if auto and not cfgmod.load().get("update_check_on_start", True):
            self._json({"ok": True, "disabled": True})
            return
        result = lookup_mod.check_update_cached(__version__, fresh=not auto)
        if result is None:
            self._json({"ok": True, "reachable": False})
        else:
            # Der Start-Hinweis (app.js, checkUpdateOnStart()) zeigt sich nur,
            # wenn die neueste Version HOEHER ist als die ignorierte.
            ignored = lookup_mod._version_tuple(
                str(cfgmod.load().get("update_ignore_version") or ""))
            latest = lookup_mod._version_tuple(result["latest_version"])
            show = bool(result["update_available"]
                        and (ignored is None or latest > ignored))
            lang = str(query.get("lang") or "en")[:2].lower()
            changes = (lookup_mod.fetch_changes_cached(__version__, result["latest_version"], lang)
                       if result["update_available"] else [])
            self._json({"ok": True, "reachable": True, **result,
                        "changes": changes,
                        "show_on_start": show,
                        "repo_url": lookup_mod.REPO_URL})

    def _post_ignore_update(self) -> None:
        """Merkt sich eine Version, fuer die der Start-Hinweis nicht mehr
        erscheinen soll (config.local.yaml, update_ignore_version)."""
        try:
            payload = json.loads(self._body(10_000).decode("utf-8"))
            version = str(payload["version"]).strip()
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        if lookup_mod._version_tuple(version) is None:
            self._fail("Keine gültige Versionsnummer")
            return
        with self.lock:
            settings_mod._write_local({"update_ignore_version": version})
        self._json({"ok": True})

    def _get_appicon(self) -> None:
        """Symbol von Finder bzw. dem eingestellten Audio-Editor."""
        which = self._query().get("which", "")
        if which == "finder":
            app_path = media.FINDER_APP
        elif which == "music":
            app_path = media.MUSIC_APP
        elif which == "mik":
            app_path = media.mik_path(cfgmod.load())
        elif which == "rekordbox":
            app_path = media.rekordbox_path(cfgmod.load())
        elif which == "daw":
            app_path = media.daw_path(cfgmod.load())
        elif which == "editor":
            app_path = media.editor_path(cfgmod.load())
        else:
            self._fail("Unbekanntes Symbol", 404)
            return
        if not app_path:
            self._fail("Kein Editor eingestellt", 404)
            return
        try:
            png = media.app_icon_png(app_path)
        except Exception as exc:                     # noqa: BLE001
            self._fail(f"Symbol nicht lesbar: {exc}", 404)
            return
        # Symbole aendern sich praktisch nie — der Browser darf sie behalten
        self._send(200, png, "image/png", {"Cache-Control": "max-age=86400"})

    # ── PWA: Installierbarkeit ───────────────────────────────────────────
    def _get_manifest(self) -> None:
        """Web-App-Manifest, siehe pwa.py. Kein Cache-Control-Override --
        aendert sich genau dann, wenn TrackTab selbst aktualisiert wird, eine
        veraltete Kopie nach einem In-Place-Update waere schlechter als der
        vernachlaessigbare Mehraufwand eines Neu-Fetches."""
        self._send(200, pwa_mod.MANIFEST_JSON, "application/manifest+json; charset=utf-8")

    def _get_service_worker(self) -> None:
        """Service Worker fuer die PWA-Installation, siehe app/webui/sw.js.
        Anders als /manifest.json (in Python generiert) frisch von der Platte
        gelesen -- reine Textdatei, kein Grund fuer eine eigene Konstante."""
        try:
            body = (cfgmod.webui_dir() / "sw.js").read_bytes()
        except OSError:
            self._send(404, "sw.js fehlt.".encode("utf-8"), "text/plain; charset=utf-8")
            return
        self._send(200, body, "application/javascript; charset=utf-8")

    # ── Audio-Streaming mit Range ─────────────────────────────────────────
    def _get_audio(self) -> None:
        """
        Liefert die Originaldatei aus. Range-Unterstuetzung ist Pflicht:
        ohne sie kann der Browser im Track nicht springen.
        """
        path = self._query().get("path", "")
        # Endung zusaetzlich pruefen: die Freigabe haengt an einer Zeile in der
        # Datenbank, und welche Dateien dort landen, bestimmen "extensions"
        # und die gescannten Ordner. Ohne diese zweite Huerde waere jede Datei
        # mit passend eingestellter Endung ueber diesen Endpunkt lesbar
        # (siehe cfgmod.AUDIO_EXTENSIONS).
        if (not path or Path(path).suffix.lower() not in cfgmod.AUDIO_EXTENSIONS
                or not self._authorize_fast(path)):
            self._reject_missing(path)
            return

        # Erst oeffnen, dann messen: die Groesse muss vom selben Deskriptor
        # stammen, aus dem gleich gelesen wird. Sonst kann die Datei zwischen
        # getsize() und dem Lesen kleiner werden (z.B. durch das Neukodieren
        # der Bitrate) und der Server verspricht mehr Bytes als er liefert.
        try:
            fh = open(path, "rb")
        except OSError as exc:
            self._send(404, f"Datei nicht lesbar: {exc.strerror or exc}".encode("utf-8"),
                       "text/plain; charset=utf-8")
            return

        with fh:
            st = os.fstat(fh.fileno())
            size = st.st_size
            ctype = _AUDIO_TYPES.get(Path(path).suffix.lower()) \
                or mimetypes.guess_type(path)[0] or "application/octet-stream"
            # Kennung aus Inode, Groesse und mtime: aendert sich, sobald die
            # Datei angefasst wird (Bitrate korrigieren, Tags schreiben).
            etag = '"%s"' % hashlib.blake2b(
                f"{st.st_ino}:{size}:{st.st_mtime_ns}".encode("utf-8"),
                digest_size=12).hexdigest()

            if self.headers.get("If-None-Match") == etag:
                self.send_response(304)
                self.send_header("ETag", etag)
                self.send_header("Content-Length", "0")
                self._security_headers()
                self.end_headers()
                return

            start, end = 0, size - 1
            status = 200
            rng = self.headers.get("Range", "")
            # If-Range: passt die Kennung nicht mehr, will der Browser die
            # ganze Datei -- ein Teilbereich bezoege sich sonst auf eine
            # andere Fassung (z.B. nach einer Bitratenkorrektur).
            if_range = self.headers.get("If-Range")
            if rng.startswith("bytes=") and (if_range is None or if_range == etag):
                spec = rng[6:].split(",")[0].strip()
                first, _, last = spec.partition("-")
                try:
                    if first:
                        start = int(first)
                        end = int(last) if last else size - 1
                    elif last:                   # Suffix-Range: letzte N Bytes
                        start = max(0, size - int(last))
                    if start >= size or start > end:
                        raise ValueError
                    end = min(end, size - 1)
                    status = 206
                except ValueError:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    self._security_headers()
                    self.end_headers()
                    return

            length = end - start + 1
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(length))
            self._security_headers()
            self.send_header("ETag", etag)
            # Der ETag deckt jede Aenderung an der Datei ab -- der Browser
            # darf sie also behalten und muss nur nachfragen, statt bei jedem
            # Sprung im Track alles erneut zu holen.
            self.send_header("Cache-Control", "private, max-age=0, must-revalidate")
            if status == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()

            remaining = length
            try:
                # sendfile() laesst den Kernel direkt vom Dateideskriptor in
                # den Socket schaufeln -- kein bytes-Objekt je 256-KB-Haeppchen
                # in Python. wfile puffert die Header, die muessen vorher raus.
                self.wfile.flush()
                self.connection.settimeout(None)     # Pause im Player: der Browser liest nicht weiter
                offset = start
                while remaining > 0:
                    sent = self.connection.sendfile(fh, offset, remaining)
                    if not sent:
                        break
                    offset += sent
                    remaining -= sent
            except (BrokenPipeError, ConnectionResetError):
                return                           # Browser hat abgebrochen — normal
            except OSError:
                remaining = -1                   # Lesefehler mitten im Stream
            finally:
                self.connection.settimeout(self.timeout)
            if remaining != 0:
                # Weniger geschrieben als im Content-Length versprochen. Die
                # Verbindung ist damit unbrauchbar: bliebe sie offen, liest der
                # Browser die naechste Antwort als Rest dieser Datei und meldet
                # "no supported sources". Also zumachen.
                self.close_connection = True

    def _post_download_zip(self) -> None:
        """
        Wie _get_download_zip(), aber mit den Parametern als Formular im
        Koerper (Export-Dialog, Formular-POST). Eine GET-URL traegt nur
        ~65 KB (BaseHTTPRequestHandler antwortet darueber mit 414) -- das
        reicht fuer einige hundert Pfade, nicht fuer eine ganze Liste.
        """
        try:
            raw = self._body(32 * 1024 * 1024)
        except ValueError as exc:
            self._fail(str(exc), 400)
            return
        q = {k: v[0] for k, v in parse_qs(raw.decode("utf-8", "replace")).items()}
        self._get_download_zip(q)

    def _get_download_zip(self, q: dict | None = None) -> None:
        """
        Buendelt mehrere Tracks als ein ZIP fuer den DownloadURL-Mechanismus
        beim Ziehen aus dem Browser hinaus (z.B. auf den Finder) -- der kann
        pro Zug nur eine Datei liefern, ein Buendel ist die einzige
        Moeglichkeit, eine Mehrfachauswahl in einem Rutsch zu kopieren. Auch
        Ziel des Export-Dialogs (Sammelleiste und Export-Menue, dort per POST
        ueber _post_download_zip(); optional mit Umbenennen nur innerhalb des
        Archivs, siehe unten).
        """
        if q is None:
            q = self._query()
        token = ZIP_PROGRESS.clean_token(q.get("token", ""))
        try:
            paths = json.loads(q.get("paths", "[]"))
        except (json.JSONDecodeError, TypeError, ValueError):
            paths = []
        if not isinstance(paths, list):
            paths = []

        known = [p for p in paths if isinstance(p, str)
                 and self._authorize_fast(p) and os.path.isfile(p)]
        def reject(code: int, msg: str) -> None:
            # Mit Kennung kommt die Anfrage aus dem Export-Dialog (Formular-
            # Navigation): 204 laesst die Oberflaeche stehen, den Grund zeigt
            # der Toast ueber den Fortschritt. Ohne (Drag-out) wie bisher.
            if token:
                ZIP_PROGRESS.fail(token, "no_files" if code == 404 else msg)
                self._send(204, b"", "text/plain; charset=utf-8")
            else:
                self._send(code, msg.encode("utf-8"), "text/plain; charset=utf-8")

        if not known:
            reject(404, "Keine gueltigen Dateien")
            return

        # Dateiname aus der Query kommt vom Client (t()-generiert) -- gegen
        # Header-Injection und Pfadwechsel absichern, nicht blind uebernehmen.
        name = q.get("name", "Tracks.zip")
        name = "".join(c for c in name if c.isprintable() and c not in '"/\\')[:200] or "Tracks.zip"
        if not name.lower().endswith(".zip"):
            name += ".zip"

        # Optionales Umbenennen NUR innerhalb des Archivs -- die Originale in
        # der Bibliothek bleiben unangetastet (kein os.rename, kein
        # db.move_path). Nutzt dieselben reinen Lesefunktionen wie das echte
        # Umbenennen der Einzelpruefungen (app/rename.py), aber nie plan()/
        # rename_file() selbst.
        rename_pattern: str | None = None
        if q.get("rename") == "1":
            from . import rename as rename_mod
            rename_pattern = q.get("pattern", "") or cfgmod.load()["rename_pattern"]
            try:
                rename_pattern = rename_mod.validate_pattern(rename_pattern)
            except ValueError as exc:
                reject(400, str(exc))
                return

        # Direkt in die Antwort schreiben statt erst als Temp-Datei: der
        # Download startet sofort, und ein grosser Export (ganze Ansicht,
        # zig GB) belegt nicht zusaetzlich denselben Platz auf der
        # Systemplatte. Die Groesse steht vorher nicht fest -> keine
        # Content-Length, Ende = Verbindung schliessen. zipfile schreibt
        # auf einen nicht spulbaren Strom mit Datenbeschreibern (Zip64 bei
        # Bedarf automatisch).
        ZIP_PROGRESS.start(token, len(known))
        self.close_connection = True
        self.send_response(200)
        self.send_header("Content-Type", "application/zip")
        # Kopfzeilen sind Latin-1: der echte Name steht kodiert daneben (RFC 5987).
        plain = name.encode("ascii", "replace").decode("ascii").replace("?", "_")
        self.send_header("Content-Disposition",
                         f"attachment; filename=\"{plain}\"; filename*=UTF-8''{quote(name, safe='')}")
        self.send_header("Connection", "close")
        self._security_headers()
        self.end_headers()
        self.connection.settimeout(None)
        out = _ZipStream(self.wfile)
        try:
            used_names: set[str] = set()
            with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as zf:
                for i, p in enumerate(known):
                    arcname = os.path.basename(p)
                    if rename_pattern is not None:
                        try:
                            meta = rename_mod.read_meta(p)
                            values = rename_mod.values_for(meta)
                            if rename_mod.has_identity(values, rename_pattern):
                                ext = os.path.splitext(p)[1]
                                arcname = rename_mod.render_name(values, rename_pattern) + ext
                        except Exception:                # noqa: BLE001
                            pass                          # Originalname als Fallback
                    if arcname in used_names:
                        stem, ext = os.path.splitext(arcname)
                        n = 2
                        while f"{stem} ({n}){ext}" in used_names:
                            n += 1
                        arcname = f"{stem} ({n}){ext}"
                    used_names.add(arcname)
                    try:
                        zf.write(p, arcname)
                    except FileNotFoundError:
                        pass                              # zwischendurch verschwunden
                    ZIP_PROGRESS.step(token, i + 1, out.written)
            ZIP_PROGRESS.finish(token, out.written)
        except (BrokenPipeError, ConnectionResetError):
            ZIP_PROGRESS.finish(token, out.written, "aborted")   # Browser hat abgebrochen
        except Exception as exc:                          # noqa: BLE001
            # Kopfzeilen sind schon raus -- ein 500 geht nicht mehr. Die
            # Verbindung bricht ab (Browser meldet den Download als
            # fehlgeschlagen), der Grund steht im Fortschritt und im Log.
            ZIP_PROGRESS.finish(token, out.written, str(exc) or exc.__class__.__name__)
            errlog.log("download-zip", exc)

    def _get_download_zip_progress(self) -> None:
        """Stand eines laufenden ZIP-Exports (Toast im Client), je Kennung."""
        token = ZIP_PROGRESS.clean_token(self._query().get("token", ""))
        state = ZIP_PROGRESS.get(token) if token else None
        self._json(state or {"state": "unknown"})

    def _get_waveform(self) -> None:
        path = self._query().get("path", "")
        if not path or not self._authorize_fast(path):
            self._reject_missing(path)
            return

        mtime = os.path.getmtime(path)
        conn = db_mod.connect(cfgmod.load())
        try:
            peaks = db_mod.waveform_get(conn, path, mtime)
        finally:
            conn.close()

        if peaks is None:
            try:
                peaks = _waveform_shared(path, mtime)
            except Exception as exc:             # noqa: BLE001
                self._fail(f"Waveform fehlgeschlagen: {exc}", 500)
                return
        self._json({"peaks": peaks})

    def _get_spectrogram(self) -> None:
        """Spektrogramm-PNG; wird je Aufruf frisch gerechnet (kein Cache).

        Rechnet ausserhalb von self.lock: ffmpeg ist externe Arbeit und
        dauert je nach Laenge ein bis mehrere Sekunden.
        """
        path = self._query().get("path", "")
        if not path or not self._authorize_fast(path):
            self._reject_missing(path)
            return
        try:
            png = _render_spectrogram(path)
        except Exception as exc:                 # noqa: BLE001
            self._fail(f"Spektrogramm fehlgeschlagen: {exc}", 500)
            return
        self._send(200, png, "image/png")

    def _get_cover(self) -> None:
        """Eingebettetes Cover einer Datei, falls vorhanden.

        Die Antwort darf zwischengespeichert werden: aendert sich das Cover
        durch uns selbst, haengt der Client ohnehin ein neues &v=<rev> an die
        URL (siehe bumpCoverRev() in app.js), und der ETag deckt jede
        Aenderung an der Datei ab. Vorher schickte _send() pauschal
        'no-store' -- jede Neuzeichnung der Tabelle und jeder Trackwechsel
        holte damit jedes Bild erneut, und serverseitig hiess das jedes Mal
        die komplette Datei durch mutagen parsen.
        """
        q = self._query()
        path = q.get("path", "")
        if not path or not self._authorize_fast(path):
            self._reject_missing(path)
            return
        # size=N: verkleinerte Fassung fuer Tabelle/Statistik/Warteschlange
        # (coverthumb.py), ohne size das Original (Grossansicht, Tags-Dialog).
        size = coverthumb.snap_size(q.get("size"))
        try:
            st = os.stat(path)
        except OSError:
            self._fail("Datei existiert nicht mehr", 410)
            return
        etag = '"cov-%s%s"' % (hashlib.blake2b(
            f"{st.st_size}:{st.st_mtime_ns}".encode("utf-8"), digest_size=12).hexdigest(),
            f"-{size}" if size else "")
        headers = {"ETag": etag, "Cache-Control": "private, max-age=604800"}
        if size:
            cached = coverthumb.CACHE.get((etag, size))
            if cached is not None and self.headers.get("If-None-Match") != etag:
                self._send(200, cached, "image/jpeg", headers)
                return
        if self.headers.get("If-None-Match") == etag:
            self.send_response(304)
            self.send_header("ETag", etag)
            self.send_header("Content-Length", "0")
            self._security_headers()
            self.end_headers()
            return

        result = tags_mod.read_cover(path)
        if result is None:
            # Fallback: ein Cover, das write_cover() nicht in die Datei
            # einbetten konnte (siehe coverfill.py), liegt stattdessen im
            # DB-Cache.
            conn = db_mod.connect(cfgmod.load())
            try:
                result = db_mod.cached_cover(conn, path)
            finally:
                conn.close()
        if result is None:
            self._fail("Kein eingebettetes Cover", 404)
            return
        data, mime = result
        if size:
            # Verkleinern kostet Pillow-Arbeit (~5-20 ms), aber keinen DB-Zugriff
            # -- laeuft ohne self.lock wie das Lesen der Datei davor.
            thumb = coverthumb.make(data, size)
            if thumb is not None:
                coverthumb.CACHE.put((etag, size), thumb)
                self._send(200, thumb, "image/jpeg", headers)
                return
        mime = (mime or "").split(";")[0].strip().lower()
        if mime not in _COVER_MIMES:
            mime = "image/jpeg"          # siehe _COVER_MIMES
        self._send(200, data, mime, headers)

    # ── POST ──────────────────────────────────────────────────────────────
    def _dispatch_post(self) -> None:
        if not self._same_origin():
            self.close_connection = True        # Koerper ungelesen, siehe _guarded()
            self._fail("Anfrage von fremder Herkunft abgelehnt", 403)
            return
        route = urlparse(self.path).path
        if not self._access_ok(route):
            return
        if not route.startswith(_MOVE_ROUTES) and migrate.active():
            # Umzugsmodus (migrate.py): nichts, was Pfade, Dateien, Music.app oder
            # Rekordbox anfasst, solange die Datenbank noch zugeordnet wird.
            self.close_connection = True        # Koerper ungelesen, siehe _guarded()
            self._json({"ok": False, "moving": True, "error":
                        "Es läuft gerade ein Umzug. Bitte ihn zuerst abschließen oder abbrechen "
                        "(Einstellungen → Backup und Protokoll)."}, 409)
            return
        if self._backup_route(self._POST, route):
            return
        if route == "/api/access-request":
            self._post_access_request()
        elif route == "/api/ignore":
            self._post_ignore()
        elif route == "/api/download-zip":
            self._post_download_zip()
        elif route == "/api/play":
            self._post_play()
        elif route == "/api/correct":
            self._post_correct()
        elif route == "/api/dup-dismiss-bulk":
            self._post_dup_dismiss_bulk()
        elif route == "/api/ignore-issues":
            self._post_ignore_issues()
        elif route == "/api/comment-plan":
            self._post_comment_plan()
        elif route == "/api/reveal":
            self._post_reveal()
        elif route == "/api/analyse":
            self._post_analyse()
        elif route == "/api/reanalyse":
            self._post_reanalyse()
        elif route == "/api/new-files/ingest":
            self._post_new_files_ingest()
        elif route == "/api/prune":
            self._post_prune()
        elif route == "/api/relink":
            self._post_relink()
        elif route == "/api/open-in":
            self._post_open_in()
        elif route == "/api/open-music":
            self._post_open_music()
        elif route == "/api/open-mik":
            self._post_open_mik()
        elif route == "/api/open-daw":
            self._post_open_daw()
        elif route == "/api/orphan-cleanup":
            self._post_orphan_cleanup()
        elif route == "/api/rekordbox-import":
            self._post_rekordbox_import()
        elif route == "/api/grid-seed":
            # Nach dem Abgleich: Rekordbox-Grids als eigene uebernehmen (gridstore.SeedJob).
            self._json({"ok": True, "started": GRID_SEED.start(cfgmod.load(), self.lock), **GRID_SEED.status()})
        elif route == "/api/grid-seed/cancel":
            GRID_SEED.cancel()
            self._json({"ok": True})
        elif route == "/api/vocals":
            self._post_vocals()
        elif route == "/api/vocals/cancel":
            vocals_mod.JOB.cancel()
            self._json({"ok": True})
        elif route == "/api/vocals/discard":
            self._post_vocals_discard()
        elif route == "/api/open-file-pick":
            self._post_open_file_pick()
        elif route == "/api/analyse-path":
            self._post_analyse_path()
        elif route == "/api/bpmkey":
            self._post_bpmkey()
        elif route == "/api/stems":
            self._post_stems()
        elif route == "/api/stems/model-download":
            self._json({"ok": True, "started": stems_mod.download_start(),
                        **self._stems_model_info()})
        elif route == "/api/stems/model-cancel":
            stems_mod.download_cancel()
            self._json({"ok": True})
        elif route == "/api/stems/model-remove":
            if stems_mod.download_state()["running"]:
                self._fail("Download läuft noch", 409)
            else:
                stems_mod.remove_model()
                self._json({"ok": True, **self._stems_model_info()})
        elif route == "/api/stems/cancel":
            stemjob_mod.JOBS.cancel()
            self._json({"ok": True})
        elif route == "/api/stems/discard":
            self._post_stems_discard()
        elif route == "/api/stems/approve":
            self._post_stems_approve()
        elif route == "/api/ignore-update":
            self._post_ignore_update()
        elif route == "/api/genremood":
            self._post_genremood()
        elif route == "/api/phrases":
            self._post_phrases()
        elif route == "/api/autocue":
            self._post_autocue()
        elif route == "/api/autocue/discard":
            self._post_autocue_discard()
        elif route == "/api/dj-track":
            self._post_dj_track()
        elif route == "/api/dj-tempo":
            self._post_dj_tempo()
        elif route == "/api/dj-ramp-fit":
            self._post_dj_ramp_fit()
        elif route == "/api/dj-rekordbox":
            self._post_dj_rekordbox()
        elif route == "/api/rating":
            self._post_rating()
        elif route == "/api/rating-resolve":
            self._post_rating_resolve()
        elif route == "/api/track-source":
            self._post_track_source()
        elif route == "/api/mytag-resolve":
            self._post_mytag_resolve()
        elif route == "/api/user-tags":
            self._post_user_tags()
        elif route == "/api/mood-edit":
            self._post_mood_edit()
        elif route == "/api/rename":
            self._post_rename()
        elif route == "/api/rename-library":
            self._post_rename_library()
        elif route == "/api/add-to-library":
            self._post_add_to_library()
        elif route == "/api/rekordbox-add-playlist":
            self._post_rekordbox_add_playlist()
        elif route == "/api/rekordbox-remove-entries":
            self._post_rekordbox_remove_entries()
        elif route == "/api/rekordbox-restore-entries":
            self._post_rekordbox_restore_entries()
        elif route == "/api/playlist-links":
            self._post_playlist_links()
        elif route == "/api/playlist-link-sync":
            self._post_playlist_link_sync()
        elif route == "/api/dj-rekordbox-batch":
            self._post_dj_rekordbox_batch()
        elif route == "/api/rekordbox-playlist-edit":
            self._post_rekordbox_playlist_edit()
        elif route == "/api/rekordbox-smart-count":
            self._post_rekordbox_smart_count()
        elif route == "/api/music-playlist-edit":
            self._post_music_playlist_edit()
        elif route == "/api/music-playlist-add":
            self._post_music_playlist_add()
        elif route == "/api/music-playlist-remove":
            self._post_music_playlist_remove()
        elif route == "/api/rekordbox-reorder":
            self._post_rekordbox_reorder()
        elif route == "/api/rekordbox-remove-collection":
            self._post_rekordbox_remove_collection()
        elif route == "/api/rekordbox-membership":
            self._post_rekordbox_membership()
        elif route == "/api/rekordbox-sync":
            self._post_rekordbox_sync()
        elif route == "/api/rekordbox-jobs":
            self._post_rekordbox_jobs()
        elif route == "/api/rekordbox-jobs-discard":
            self._post_rekordbox_jobs_discard()
        elif route == "/api/rekordbox-jobs-step":
            self._post_rekordbox_jobs_step()
        elif route == "/api/rekordbox-pending-apply":
            self._post_rekordbox_pending_apply()
        elif route == "/api/rekordbox-tags-sync":
            self._post_rekordbox_tags_sync()
        elif route == "/api/rekordbox-scan":
            self._post_rekordbox_scan()
        elif route == "/api/rekordbox-fix-paths":
            self._post_rekordbox_fix_paths()
        elif route == "/api/rekordbox-fix-preview":
            self._post_rekordbox_fix_preview()
        elif route == "/api/music-refresh-paths":
            self._post_music_refresh_paths()
        elif route == "/api/music-added-sync":
            self._post_music_added_sync()
        elif route == "/api/music-check":
            self._post_music_check()
        elif route == "/api/music-cleanup":
            self._post_music_cleanup()
        elif route == "/api/pick-folder":
            self._post_pick_folder()
        elif route == "/api/pick-daw-template":
            self._post_pick_daw_template()
        elif route == "/api/backup/create":
            self._post_backup_create()
        elif route == "/api/backup/restore-pick":
            self._post_backup_restore_pick()
        elif route == "/api/log-folder":
            self._post_log_folder()
        elif route == "/api/backup-folder":
            self._post_backup_folder()
        elif route == "/api/open-store":
            self._post_open_store()
        elif route == "/api/open-browser":
            self._post_open_browser()
        elif route == "/api/trash":
            self._post_trash()
        elif route == "/api/convert":
            self._post_convert()
        elif route == "/api/rewrite":
            self._post_rewrite()
        elif route == "/api/rewrite-drop":
            self._post_rewrite_drop()
        elif route == "/api/tags":
            self._post_tags()
        elif route == "/api/music-tags-flush":
            self._post_music_tags_flush()
        elif route == "/api/tag-replace":
            self._post_tag_replace()
        elif route == "/api/tag-replace-finish":
            self._post_tag_replace_finish()
        elif route == "/api/replace-rules":
            self._post_replace_rules()
        elif route == "/api/default-search-filter":
            self._post_default_search_filter()
        elif route == "/api/file-writable":
            self._post_file_writable()
        elif route == "/api/wave-phrases-batch":
            self._post_wave_phrases_batch()
        elif route == "/api/fix-tag-issues":
            self._post_fix_tag_issues()
        elif route == "/api/fix-tag-issues-preview":
            self._post_fix_tag_issues_preview()
        elif route == "/api/genre-rename":
            self._post_genre_rename()
        elif route == "/api/artist-rename":
            self._post_artist_rename()
        elif route == "/api/album-rename":
            self._post_album_rename()
        elif route == "/api/merge-dismiss":
            self._post_merge_dismiss()
        elif route == "/api/cover":
            self._post_cover()
        elif route == "/api/cover-copy":
            self._post_cover_copy()
        elif route == "/api/cover-delete":
            self._post_cover_delete()
        elif route == "/api/lookup":
            self._post_lookup()
        elif route == "/api/lookup-cover":
            self._post_lookup_cover()
        elif route == "/api/settings":
            self._post_settings()
        elif route == "/api/shops":
            self._post_shops()
        elif route == "/api/autocue-slots":
            self._post_autocue_slots()
        elif route == "/api/autocue/model-import":
            self._post_autocue_model_import()
        elif route == "/api/autocue/model-select":
            self._post_autocue_model_select()
        elif route == "/api/autocue/model-rename":
            self._post_autocue_model_rename()
        elif route == "/api/autocue/model-delete":
            self._post_autocue_model_delete()
        elif route == "/api/autocue/train-check":
            self._post_autocue_train(check_only=True)
        elif route == "/api/autocue/train":
            self._post_autocue_train()
        elif route == "/api/autocue/train-cancel":
            from .autocue.training import job as autocue_job
            autocue_job.JOB.cancel()
            self._json({"ok": True})
        elif route == "/api/columns":
            self._post_columns()
        elif route == "/api/column-views":
            self._post_column_views()
        elif route == "/api/generator-curves":
            self._post_generator_curves()
        elif route == "/api/column-assign":
            self._post_column_assign()
        elif route == "/api/drop-columns":
            self._post_drop_columns()
        elif route == "/api/playlist":
            self._post_playlist()
        elif route == "/api/playlist-items":
            self._post_playlist_items()
        elif route == "/api/playlist-import":
            self._post_playlist_import()
        elif route == "/api/settings/reset":
            self._post_settings_reset()
        elif route == "/api/reclassify":
            self._post_reclassify()
        elif route == "/api/stats/rebuild":
            self._post_stats_rebuild()
        elif route == "/api/scan":
            self._post_scan()
        elif route == "/api/scan/cancel":
            SCAN.cancel()
            self._json({"ok": True})
        elif route == "/api/quit":
            self._post_quit()
        else:
            self._send(404, b"Not found", "text/plain; charset=utf-8")

    def _post_ignore(self) -> None:
        try:
            payload = json.loads(self._body(1_000_000).decode("utf-8"))
            path = str(payload["path"])
            flag = bool(payload["ignored"])
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return

        with self.lock:
            conn = db_mod.connect(cfgmod.load())
            try:
                if db_mod.row_for_path(conn, path) is None:
                    self._fail("Unbekannter Pfad")
                    return
                db_mod.set_ignored(conn, path, flag)
                count = conn.execute("SELECT COUNT(*) FROM ignored").fetchone()[0]
            finally:
                conn.close()
        self._json({"ok": True, "ignored": flag, "count": count})

    def _post_play(self) -> None:
        """Protokolliert eine qualifizierende Wiedergabe (>= 30s tatsaechliche
        Hoerzeit, siehe listenFinish() in app.js) fuer die spaetere
        Statistik-Ansicht (Issue #15/#16). Rein additiv -- ein unbekannter
        Pfad (z.B. eine noch nicht gescannte Einzelpruefung) oder ein Fehler
        hier darf die Wiedergabe selbst nie stoeren, deshalb immer {"ok": true}
        statt eines Fehlers."""
        try:
            payload = json.loads(self._body(10_000).decode("utf-8"))
            path = str(payload["path"])
            duration_s = float(payload["duration_s"])
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        if duration_s < 30:
            self._json({"ok": True})
            return

        with self.lock:
            conn = db_mod.connect(cfgmod.load())
            try:
                row = db_mod.row_for_path(conn, path)
                if row is not None:
                    cap = (row["duration_s"] or duration_s) + 5
                    db_mod.log_event(
                        conn, "play", path,
                        duration_s=min(duration_s, cap),
                        in_music=db_mod.is_music_added(conn, path),
                    )
            finally:
                conn.close()
        self._json({"ok": True})

    def _post_correct(self) -> None:
        """Track als manuell korrigiert markieren oder zurueckholen."""
        try:
            payload = json.loads(self._body(1_000_000).decode("utf-8"))
            path = str(payload["path"])
            flag = bool(payload["corrected"])
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return

        with self.lock:
            conn = db_mod.connect(cfgmod.load())
            try:
                if db_mod.row_for_path(conn, path) is None:
                    self._fail("Unbekannter Pfad")
                    return
                db_mod.set_corrected(conn, path, flag)
                count = conn.execute("SELECT COUNT(*) FROM corrected").fetchone()[0]
            finally:
                conn.close()
        self._json({"ok": True, "corrected": flag, "count": count})

    def _post_dup_dismiss_bulk(self) -> None:
        """
        Alle aktuell lebenden Mitgliedspfade EINER Duplikat-Gruppe auf einen
        Schlag als "kein Duplikat" markieren oder zuruecknehmen -- sowohl fuer
        den Knopf im Gruppenkopf der Duplikate-Ansicht als auch fuer den
        automatischen Reset, wenn eine neue Kopie zu einer bereits
        bestaetigten Gruppe dazukommt. r.dg selbst ist ephemer (pro
        Seitenladung neu vergeben), deshalb schickt der Client die volle,
        aktuelle Pfadliste statt einer Gruppen-ID.
        """
        try:
            payload = json.loads(self._body(1_000_000).decode("utf-8"))
            paths = [str(p) for p in payload["paths"]]
            flag = bool(payload["flag"])
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        if not paths:
            self._fail("Keine Pfade angegeben")
            return

        with self.lock:
            conn = db_mod.connect(cfgmod.load())
            try:
                for p in paths:
                    if db_mod.row_for_path(conn, p) is None:
                        self._fail("Unbekannter Pfad")
                        return
                db_mod.set_dup_dismissed_bulk(conn, paths, flag)
                count = conn.execute("SELECT COUNT(*) FROM dup_dismissed").fetchone()[0]
            finally:
                conn.close()
        self._json({"ok": True, "flag": flag, "count": count})

    def _post_reveal(self) -> None:
        """
        Zeigt die Datei im Finder. Browser koennen das nicht: ein file://-Link
        auf einen Ordner landet bestenfalls in einer Verzeichnisauflistung.
        """
        try:
            payload = json.loads(self._body(1_000_000).decode("utf-8"))
            path = str(payload["path"])
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return

        if self._known_file(path) is None:
            self._reject_missing(path)
            return
        try:
            subprocess.run(["open", "-R", path], check=True, timeout=10)
        except (OSError, subprocess.SubprocessError) as exc:
            self._fail(f"Finder konnte nicht geöffnet werden: {exc}", 500)
            return
        self._json({"ok": True})

    def _post_open_browser(self) -> None:
        """Link (Shop) im Standardbrowser des Systems oeffnen. Nur http/https, sonst
        liesse sich darueber jedes URL-Schema und damit jedes Programm starten."""
        try:
            url = str(json.loads(self._body(100_000).decode("utf-8"))["url"])
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        parts = urlparse(url)
        if parts.scheme not in ("http", "https") or not parts.netloc:
            self._fail("Nur http- und https-Links")
            return
        media.open_url(url)
        self._json({"ok": True})

    def _post_open_in(self) -> None:
        """Datei im externen Editor oeffnen (Vorgabe: iZotope RX)."""
        try:
            payload = json.loads(self._body(1_000_000).decode("utf-8"))
            path = str(payload["path"])
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        if not self._authorize_path(path)[1]:
            self._reject_missing(path)
            return
        try:
            editor = media.open_in_editor(path, cfgmod.load())
        except Exception as exc:                     # noqa: BLE001
            self._fail(str(exc), 500)
            return
        self._json({"ok": True, "editor": Path(editor).stem})

    def _post_open_daw(self) -> None:
        """Datei in der eingestellten DAW oeffnen (siehe media.daw_path)."""
        try:
            payload = json.loads(self._body(1_000_000).decode("utf-8"))
            path = str(payload["path"])
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        if not self._authorize_path(path)[1]:
            self._reject_missing(path)
            return
        try:
            daw = media.open_in_daw(path, cfgmod.load())
        except Exception as exc:                     # noqa: BLE001
            self._fail(str(exc), 500)
            return
        self._json({"ok": True, "editor": Path(daw).stem})

    def _post_open_mik(self) -> None:
        """
        Bekannte oder ueber _authorize_path autorisierte Datei(en) in Mixed In
        Key oeffnen -- importiert sie dort, MIK analysiert (Key/BPM/Energy)
        und schreibt Tags danach selbst, im Hintergrund. Ein Pfad oder eine
        Liste, wie bei /api/reanalyse. Bewusst _authorize_path statt
        _known_file: der Bulk-Knopf in den Einzelpruefungen ruft dies fuer
        Zeilen auf, die nie in der DB landen (siehe /api/open-file-pick).
        """
        try:
            payload = json.loads(self._body(1_000_000).decode("utf-8"))
            raw = payload.get("paths")
            paths = [str(p) for p in raw] if raw is not None else [str(payload["path"])]
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        if not paths:
            self._fail("Keine Datei angegeben")
            return
        for p in paths:
            if not self._authorize_path(p)[1]:
                self._reject_missing(p)
                return
        try:
            media.open_in_mik(paths, cfgmod.load())
        except Exception as exc:                     # noqa: BLE001
            self._fail(str(exc), 500)
            return
        self._json({"ok": True, "count": len(paths)})

    def _post_open_file_pick(self) -> None:
        """
        Native Auswahl von Dateien und Ordnern (auch gemischt) fuer die
        Einzelpruefung per "Dateien öffnen" -- Ordner werden samt Unterordnern
        in ihre Audiodateien aufgeloest (scanner.expand_picked()). Liefert nur
        die Pfade zurueck, analysiert wird
        NICHT hier. Der Client ruft dafuer /api/analyse-path einzeln je Datei
        auf (siehe dropPick in app.js) -- nur so laesst sich beim Auswaehlen
        mehrerer Dateien ein "x von y"-Fortschritt anzeigen, statt dass die
        Oberflaeche bis zum letzten Ergebnis reaktionslos wartet.
        Landet bewusst NICHT in der Datenbank, wie bei /api/analyse -- das
        soll die Bibliotheks-Statistik nicht verfaelschen. Der echte Pfad
        macht die Zeilen fuer /api/add-to-library importierbar (r.nativePath,
        siehe app.js).
        """
        # Nur die Endungen aus den Einstellungen ("extensions") -- der Dialog
        # sperrt alles andere schon selbst, geprueft wird trotzdem hier: das
        # Ergebnis wird ueber _unscanned_paths fuer /api/audio freigegeben.
        cfg = cfgmod.load()
        exts = cfgmod.allowed_extensions(cfg)
        try:
            picked = media.choose_audio_files_or_folders(
                "Tracks oder Ordner öffnen", exts)
        except Exception as exc:                     # noqa: BLE001
            self._fail(str(exc), 500)
            return
        if picked is None:
            self._json({"ok": True, "cancelled": True})
            return
        if not picked:
            self._fail("Keine Datei ausgewählt")
            return
        paths, skipped, too_many = scanner.expand_picked(
            exts, cfg["exclude_dirs"], picked, _PICKED_LIMIT)
        if too_many:
            self._json({"ok": True, "too_many": _PICKED_LIMIT, "extensions": exts})
            return

        self._unscanned_paths.add(*paths)
        self._json({"ok": True, "paths": paths, "skipped": skipped,
                    "extensions": exts})

    def _post_analyse_path(self) -> None:
        """
        Misst Dateien der Einzelpruefung an ihrem Ort noch einmal -- der
        "neu analysieren"-Knopf dort. Bewusst NICHT /api/reanalyse: das
        verlangt eine DB-Zeile und schreibt das Ergebnis zurueck, waehrend
        eine Einzelpruefung nie in der Datenbank landet (siehe
        _post_open_file_pick). Ergebnis geht nur an den Client.

        Anlass ist vor allem Mixed In Key: es schreibt Key/BPM/Energy erst
        nach seiner eigenen Analyse in die Datei, also lange nachdem
        /api/open-mik geantwortet hat.

        'extra_checks' (optional, bool): schaltet denselben Cover-/Music.app-/
        Rekordbox-Abgleich wie bei /api/reanalyse zu, rein informativ (siehe
        app.js:reanalyseDrops()). Wird NUR vom "neu analysieren"-Knopf einer
        Einzelpruefung gesetzt, NICHT beim erstmaligen Oeffnen/Ablegen einer
        Datei (_post_open_file_pick) -- sonst wuerde jeder erste Import
        zusaetzliche AppleScript-/Rekordbox-Aufrufe kosten, obwohl nur nach
        dem Knopf gefragt war. Schreibt NIE in music_added/rekordbox: diese
        Tabellen sind an eine files-Zeile gebunden, die eine Einzelpruefung
        nie hat -- nur die Datei selbst kann ein Cover bekommen (siehe
        coverfill.fill_cover_for_untracked()). Ist eine Datei weder in
        Music.app noch in Rekordbox bekannt, bleibt das jeweilige Feld in
        der Antwortzeile einfach weg.
        """
        from .analyzer import MEASURE_CACHE, analyse_file

        try:
            payload = json.loads(self._body(1_000_000).decode("utf-8"))
            raw = payload.get("paths")
            paths = [str(p) for p in raw] if raw is not None else [str(payload["path"])]
            extra_checks = bool(payload.get("extra_checks"))
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        if not paths:
            self._fail("Keine Datei angegeben")
            return
        for p in paths:
            if not self._authorize_path(p)[1]:
                self._reject_missing(p)
                return

        cfg = cfgmod.load()
        rows = []
        for p in paths:
            try:
                st = os.stat(p)
                # MEASURE_CACHE: haelt die Messung fuer den Import fest (Music.app
                # legt dabei eine Kopie an, _post_add_to_library() misst sie
                # sonst noch einmal); unveraenderter Audioinhalt wird auch hier
                # nicht erneut dekodiert (Mixed In Key aendert nur Tags).
                rows.append(analyse_file((p, st.st_size, st.st_mtime, cfg),
                                         cache=MEASURE_CACHE))
                rows[-1]["file_origin"] = self._first_origin(cfg, p, rows[-1].get("file_origin"))
            except OSError as exc:
                rows.append({"path": p, "status": "error", "error": str(exc)})

        rekordbox_running = False
        # Ohne ausgewaehlte Music App bzw. ohne eingestelltes/gefundenes
        # Rekordbox bleibt der jeweilige Abgleich hier ganz aus (siehe
        # _require_music()/_rekordbox_available()) -- sonst wuerde jede
        # "neu analysieren"-Anfrage eine nie vorhandene master.db suchen.
        music_enabled = bool(cfg.get("external_music"))
        rekordbox_enabled = self._rekordbox_available(cfg)
        if extra_checks:
            rekordbox_running = rekordbox_enabled and rekordbox_mod.is_running()
            music_dates: dict[str, float] = {}
            if music_enabled:
                try:
                    music_dates = media.music_added_dates_for(
                        [(r["path"], _music_titles(r["path"], r.get("title")))
                         for r in rows if r.get("status") != "error"
                         and media.music_supports(r["path"])])   # sonst traefe der Titel eine MP3
                except Exception:                          # noqa: BLE001
                    music_dates = {}
            for row in rows:
                if row.get("status") == "error":
                    continue
                path = row["path"]
                if music_dates.get(path):
                    row["music_added_ts"] = music_dates[path]
                if rekordbox_enabled and not rekordbox_running:
                    try:
                        present = rekordbox_mod.content_present(path)
                    except Exception:                  # noqa: BLE001
                        present = False
                    if present:
                        row["rekordbox_present"] = True
                if music_enabled:
                    try:
                        if coverfill.fill_cover_for_untracked(
                                path, str(row.get("title") or ""), bool(row.get("has_cover"))):
                            row["has_cover"] = 1
                    except Exception as exc:                      # noqa: BLE001
                        errlog.quiet("server.post_analyse_path", exc)
                        pass

        self._json({"ok": True, "rows": rows, "rekordbox_running": rekordbox_running})

    def _post_rename(self) -> None:
        """
        Benennt Dateien der Einzelpruefung nach dem konfigurierten
        Namensmuster um (cfg["rename_pattern"], siehe app/rename.py) -- der
        Knopf "Dateien automatisch umbenennen" dort.

        Nur fuer Dateien AUSSERHALB der konfigurierten Bibliotheksordner:
        was schon in der Bibliothek liegt, ist dort ueber seinen Pfad
        verlinkt (Music.app, Rekordbox, Playlisten) und wird uebersprungen
        statt umbenannt (siehe rename.is_in_library()).

        Nach dem Umbenennen ist die Datei unter ihrem alten Pfad weg -- jede
        Zuordnung, die daran haengt, wird hier sofort nachgezogen:
        _unscanned_paths (sonst verweigert _authorize_path jeden weiteren
        Zugriff, vom Abspielen bis zum Tag-Speichern) und, falls es doch
        eine Datenbankzeile gibt, db.move_path() samt Report-Neubau. Der
        Client zieht seinerseits ueber die zurueckgegebenen Pfade nach.

        Die Antwort ist positionsgleich zu 'paths', ein Eintrag je Datei mit
        status 'renamed' | 'unchanged' | 'in_library' | 'no_data' | 'error'.
        """
        from . import rename as rename_mod

        try:
            payload = json.loads(self._body(1_000_000).decode("utf-8"))
            raw = payload.get("paths")
            paths = [str(p) for p in raw] if raw is not None else [str(payload["path"])]
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        if not paths:
            self._fail("Keine Datei angegeben")
            return
        for p in paths:
            if not self._authorize_path(p)[1]:
                self._reject_missing(p)
                return

        cfg = cfgmod.load()
        results = []
        moved_db_rows = False
        for old in paths:
            try:
                res = rename_mod.rename_file(old, cfg)
            except rename_mod.RenameError as exc:
                results.append({"path": old, "status": "error", "error": str(exc)})
                continue
            except Exception as exc:                     # noqa: BLE001
                results.append({"path": old, "status": "error", "error": str(exc)})
                continue
            if res["status"] != "rename":
                results.append(res)
                continue

            new = res["new_path"]
            if old in self._drop_origins:
                self._drop_origins[new] = self._drop_origins.pop(old)
            # Autorisierung mitnehmen: die Datei ist dieselbe, nur ihr Pfad
            # ist neu -- ohne das faellt sie fuer jeden folgenden Endpunkt
            # (Audio, Tags, Cover, neu messen) in "Unbekannter Pfad".
            self._unscanned_paths.discard(old)
            self._unscanned_paths.add(new)
            with self.lock:
                conn = db_mod.connect(cfg)
                try:
                    if db_mod.move_path(conn, old, new):
                        moved_db_rows = True
                finally:
                    conn.close()
            audit_log.log("umbenannt", new, f"vorher {os.path.basename(old)}")
            results.append({"path": old, "status": "renamed", "new_path": new,
                            "name": os.path.basename(new)})

        # Nur wenn wirklich eine Datenbankzeile mitgewandert ist -- der
        # Regelfall (Einzelpruefung ausserhalb der Bibliothek) hat keine.
        if moved_db_rows:
            self._rebuild(cfg)
        self._json({"ok": True, "results": results})

    def _post_rename_library(self) -> None:
        """
        Benennt Bibliothekstracks nach cfg["rename_pattern"] um und zieht
        alles nach, was am Pfad haengt: DB-Zeile (db.move_path(), damit auch
        Playlisten, Merklisten, Wellenform ...), den Music.app-Track (zeigt
        per 'set location' auf die neue Datei, Playlisten und Wiedergabe-
        zaehler bleiben) und Rekordbox' DjmdContent-Zeile.

        Reihenfolge je Datei: Music-IDs ermitteln (solange der alte Ort noch
        lesbar ist) -> Datei umbenennen -> Music umbiegen. Lehnt Music.app ab,
        wird die Umbenennung zurueckgenommen, damit kein toter Track
        entsteht. Ist Rekordbox geoeffnet, wird der Pfad nur vorgemerkt
        (rekordbox_pending.prior_path) und spaeter ueber "Rekordbox
        abgleichen" geschrieben -- ein Schreibzugriff auf master.db
        waehrend es laeuft ist riskant.

        Lock-Regel: ffprobe, AppleScript und Rekordbox AUSSERHALB von
        self.lock, nur move_path() darin.

        Antwort positionsgleich zu 'paths'; status 'renamed' | 'unchanged' |
        'no_data' | 'error'.
        """
        from . import rename as rename_mod

        try:
            payload = json.loads(self._body(1_000_000).decode("utf-8"))
            paths = [str(p) for p in payload["paths"]]
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        if not paths:
            self._fail("Keine Datei angegeben")
            return

        cfg = cfgmod.load()
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                known = {p: db_mod.row_for_path(conn, p) for p in paths}
                in_rekordbox = db_mod.rekordbox_known_paths(conn)
            finally:
                conn.close()
        for p in paths:
            if known[p] is None:
                self._reject_missing(p)
                return

        rb_blocked = False
        if cfg.get("external_rekordbox") and any(p in in_rekordbox for p in paths):
            try:
                rb_blocked = rekordbox_mod.is_running() or rekordbox_mod.agent_running()
            except Exception:                            # noqa: BLE001
                rb_blocked = False

        music_on = bool(cfg.get("external_music"))
        results = []
        renamed: list[tuple[str, str]] = []
        for old in paths:
            row = known[old]
            if not os.path.isfile(old):
                results.append({"path": old, "status": "error", "error": "Datei fehlt"})
                continue
            try:
                new_plan = rename_mod.plan(old, cfg, allow_library=True)
                if new_plan["status"] != "rename":
                    results.append(new_plan)
                    continue
                new = new_plan["new_path"]
                music_ids = []
                if music_on:
                    music_ids = media.music_track_ids(old, row["title"] or Path(old).stem)
                safewrite.move_new(old, new)
                try:
                    for pid in music_ids:
                        media.music_set_location(pid, new)
                    if music_ids:
                        MUSIC_INDEX.invalidate()  # Pfade in Music.app geaendert -> Index veraltet (_music_dates_checked())
                except Exception:                        # noqa: BLE001
                    safewrite.move_new(new, old)         # kein toter Music-Track
                    raise
            except Exception as exc:                     # noqa: BLE001
                results.append({"path": old, "status": "error", "error": str(exc)})
                continue
            with self.lock:
                conn = db_mod.connect(cfg)
                try:
                    db_mod.move_path(conn, old, new)
                finally:
                    conn.close()
            audit_log.log("umbenannt", new, f"vorher {os.path.basename(old)}")
            renamed.append((old, new))
            results.append({"path": old, "status": "renamed", "new_path": new,
                            "name": os.path.basename(new),
                            "music": bool(music_ids)})

        rekordbox_result = None
        rb_moves = [{"path": n, "prior_path": o} for o, n in renamed if o in in_rekordbox]
        if rb_moves:
            conn = db_mod.connect(cfg)
            try:
                metadata = {m["path"]: db_mod.row_for_path(conn, m["path"]) for m in rb_moves}
                metadata = {k: v for k, v in metadata.items() if v is not None}
                rb_ids = db_mod.rekordbox_content_ids(conn, [m["path"] for m in rb_moves])
            finally:
                conn.close()
            rb_moves = [{**m, "content_id": rb_ids.get(m["path"])} for m in rb_moves]
            queue = rb_blocked
            if not queue:
                try:
                    with self._rekordbox_lock:
                        res = rekordbox_mod.update_relocated_tracks(rb_moves, metadata)
                    rekordbox_result = {"running": False, "queued": 0, **res}
                    _note_relocate_result(cfg, res, "nach Umbenennen")
                except rekordbox_mod.RekordboxRunning:
                    queue = True        # Rekordbox ging zwischendurch auf
            if queue:
                # Vormerken statt abbrechen: "Rekordbox abgleichen" schreibt
                # die Pfade spaeter gebuendelt (siehe _post_rekordbox_pending_apply()).
                with self.lock:
                    conn = db_mod.connect(cfg)
                    try:
                        for m in rb_moves:
                            db_mod.rekordbox_pending_add_rename(conn, m["path"], m["prior_path"])
                        pending = (db_mod.rekordbox_pending_count(conn)
                                   + db_mod.rekordbox_stem_pending_count(conn))
                    finally:
                        conn.close()
                rekordbox_result = {"running": True, "queued": len(rb_moves),
                                    "pending": pending}

        rows = []
        if renamed:
            with self.lock:
                conn = db_mod.connect(cfg)
                try:
                    rows = self._compact_rows(conn, cfg, [n for _, n in renamed])
                finally:
                    conn.close()
            self._rebuild(cfg)
        new_rows = {n: r for (_, n), r in zip(renamed, rows)}
        for res in results:
            if res["status"] == "renamed":
                res["row"] = new_rows.get(res["new_path"])
        self._json({"ok": True, "results": results, "rekordbox": rekordbox_result})

    def _music_import(self, cfg: dict, paths: list[str], trash: bool = False) -> dict[str, dict]:
        """Dateien an Music.app geben und feststellen, was es damit gemacht hat:
        {pfad: {"new": Ort laut Music.app, "kind": placement.outcome(), "error": Text}}.
        Einziger Weg fuer Bibliothek aufnehmen und "Neue Dateien". Ohne self.lock
        aufrufen. Scheitert der ganze Aufruf (Zeitlimit, Music.app nicht erreichbar),
        steht der Fehler an jeder Datei. Nach einem Zeitlimit koennen Dateien trotzdem
        noch ankommen: MUSIC_LATE_ADDS sieht spaeter nach. trash wie bei
        _music_settle(), Kopien im Ordner "TrackTab" gelten immer als eigene."""
        started = time.time()
        before = {p: placement.identity(p) for p in paths}
        try:
            results = media.music_add(paths)
        except Exception as exc:                     # noqa: BLE001
            errlog.log("Music.app: hinzufuegen", exc)
            text = "Music.app hat nicht rechtzeitig geantwortet" \
                if isinstance(exc, subprocess.TimeoutExpired) else str(exc) or type(exc).__name__
            results = [("", text)] * len(paths)
            if isinstance(exc, subprocess.TimeoutExpired):
                MUSIC_LATE_ADDS.watch([(p, before[p], trash or placement.is_placed(cfg, p))
                                       for p in paths], started)
        finally:
            MUSIC_INDEX.invalidate()  # Pfade in Music.app geaendert -> Index veraltet (_music_dates_checked())
        out = {}
        for path, (new, error) in zip(paths, results):
            try:
                kind = placement.outcome(path, before[path], new)
            except OSError as exc:
                errlog.log(f"Music.app: Ergebnis pruefen {path}", exc)
                kind = "unclear"
            out[path] = {"new": new, "kind": kind, "error": error}
        return out

    @classmethod
    def _music_settle(cls, cfg: dict, path: str, res: dict, trash: bool) -> tuple[str, bool]:
        """Ergebnis von _music_import() fuer eine Datei umsetzen. Liefert (Ort, den die
        Datenbank fuehren soll; steht dieser Ort in Music.app). trash: hat Music.app
        kopiert, die Datei am alten Ort in den Papierkorb legen -- nur bei
        nachweislich gleichem Ton."""
        new, kind = res["new"], res["kind"]
        if res["error"]:
            return path, False
        if kind == "stayed":
            return path, True
        if kind == "moved":
            return new, True
        if new and new != path and kind in ("copied", "unclear") and cls._other_track(cfg, path, new):
            # Der genannte Ort gehoert schon einem anderen Track: weder dessen Zeile
            # ueberschreiben noch seine Datei weglegen.
            errlog.log("Music-Import", RuntimeError(f"Music.app nennt fuer {path} einen anderen Track: {new}"))
            return path, False
        if kind == "copied":
            # Kopie ausserhalb der Bibliotheksordner: die Zeile bleibt beim Original
            # (dort wuerde der naechste Scan sie als fehlend entfernen) -- und das
            # Original bleibt liegen.
            if not scanner.is_library_file(cfg, new):
                audit_log.log("import", path, f"Music-Kopie ausserhalb der Bibliothek: {new}")
                return path, True
            if not trash:
                return new, True
            try:
                media.move_to_trash(path)
                audit_log.log("papierkorb", path, f"Original nach Music-Kopie {new}")
                return new, True
            except Exception as exc:                 # noqa: BLE001
                errlog.log("Music-Import: Original in den Papierkorb", exc)
        elif not os.path.isfile(path):
            errlog.log("Music-Import", RuntimeError(f"{path} ist weg, Music.app nennt {new or 'keinen Ort'}"))
            return path, False
        return path, cls._ingest_drop_music_copy(cfg, path, new)

    def _post_add_to_library(self) -> None:
        """
        Dateien in die Bibliothek aufnehmen (Knopf in der Einzelpruefung, Import vor
        dem Eintragen in eine Music-Playlist). Nur Pfade mit DB-Zeile oder aus der
        eigenen Dateiauswahl (_authorize_path()): was hier hineinkommt, ist danach
        ueber /api/audio lesbar. Immer nur ein Lauf zur Zeit (_add_lock).

        Ablauf je Datei (Nutzervorgabe):
        1. Liegt sie ausserhalb der Bibliothek: gibt es denselben Ton schon, nur
           melden ("exists"), sonst Kopie in den Ordner "TrackTab" (placement.place()).
           Das Original bleibt unberuehrt. Bibliotheksdateien bleiben, wo sie sind.
        2. Kann Music.app das Format und ist es eingerichtet: dort hinzufuegen und dem
           Ort folgen, den es nennt. Hat es kopiert, geht die Kopie aus dem Ordner
           "TrackTab" in den Papierkorb (nie eine Datei von anderswo).
        3. FLAC, ohne Music.app oder abgelehnt: die Datei bleibt im Ordner "TrackTab".
        4. Messen am endgueltigen Pfad, DB-Zeile, "Hinzugefuegt".

        Antwort: results [{path, final, known, status: imported|exists|failed, existing,
        music: added|unsupported|failed|off, error}] (known = stand schon vorher in der
        Bibliothek) und rows positionsgleich zu
        paths, moved wie bei den Umbenennen-Endpunkten.
        """
        cfg = cfgmod.load()
        try:
            payload = json.loads(self._body(1_000_000).decode("utf-8"))
            raw = payload.get("paths")
            paths = list(dict.fromkeys([str(p) for p in raw] if raw is not None else [str(payload["path"])]))
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        if not paths:
            self._fail("Keine Datei angegeben")
            return
        for p in paths:
            if not self._authorize_path(p)[1]:
                self._reject_missing(p)
                return
        with self._add_lock:
            self._add_to_library(cfg, paths)

    def _add_to_library(self, cfg: dict, paths: list[str]) -> None:
        """Kern von _post_add_to_library(), unter _add_lock."""
        from .analyzer import MEASURE_CACHE, analyse_file

        # Erst hier: ein Lauf davor kann Dateien verschoben oder aufgenommen haben.
        for p in paths:
            if not os.path.isfile(p):
                self._fail("Datei existiert nicht (mehr)", 410)
                return
        conn = db_mod.connect(cfg)
        try:
            known = {p for p in paths if db_mod.row_for_path(conn, p) is not None}
        finally:
            conn.close()
        with_music = bool(cfg.get("external_music"))
        # Was schon eine Zeile hat, bleibt liegen, auch ausserhalb der Bibliotheksordner.
        inside = {p for p in paths if p in known or scanner.is_library_file(cfg, p)}
        target = ""
        if len(inside) < len(paths):
            try:
                target = placement.folder(cfg, create=True)
            except (placement.PlacementError, OSError) as exc:
                self._fail(str(exc), 409)
                return

        info = {p: {"path": p, "final": p, "known": p in known, "status": "imported", "existing": "",
                    "music": "off", "error": ""} for p in paths}
        # Alles bis zur Datenbank ohne Lock: Kopieren, ffmpeg und AppleScript.
        batch_audio: dict[str, str] = {}
        for p in paths:
            if p in inside:
                continue
            audio = media.audio_fingerprint(p)
            conn = db_mod.connect(cfg)
            try:
                twin = batch_audio.get(audio) or db_mod.existing_with_audio(conn, audio)
            finally:
                conn.close()
            if twin:
                info[p].update(status="exists", existing=twin)
                continue
            try:
                info[p]["final"] = placement.place(p, cfg)
            except (placement.PlacementError, OSError) as exc:
                info[p].update(status="failed", error=str(exc))
                continue
            audit_log.log("aufgenommen", info[p]["final"], f"Kopie von {p}")
            if audio:
                batch_audio[audio] = info[p]["final"]

        todo = [i for i in info.values() if i["status"] == "imported"]
        if with_music:
            for i in todo:
                i["music"] = "added" if media.music_supports(i["final"]) else "unsupported"
            asked = [i for i in todo if i["music"] == "added"]
            done = self._music_import(cfg, [i["final"] for i in asked]) if asked else {}
            for i in asked:
                at = i["final"]
                i["final"], in_music = self._music_settle(cfg, at, done[at],
                                                          trash=placement.is_placed(cfg, at))
                if not in_music:
                    i.update(music="failed", error=done[at]["error"]
                             or "Music.app hat die Datei anders abgelegt als erwartet")
                else:
                    audit_log.log("import", at, "Music-Bibliothek")
                # Doppelte im selben Aufruf zeigen auf den endgueltigen Ort.
                for other in info.values():
                    if other["existing"] == at:
                        other["existing"] = i["final"]

        # Erster Abschnitt unter dem Lock: nur Datenbankarbeit. Die Messung
        # selbst liegt bewusst DAZWISCHEN und ohne Lock (siehe unten).
        moved: list[dict] = []
        rb_moves: list[dict] = []
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                in_rekordbox = db_mod.rekordbox_paths(conn)
                for i in todo:
                    old, new = i["path"], i["final"]
                    if old != new:
                        if old in self._unscanned_paths:
                            self._unscanned_paths.discard(old)
                            self._unscanned_paths.add(new)
                        # Eine Zeile gibt es nur bei Bibliotheksdateien.
                        if db_mod.move_path(conn, old, new) and old in in_rekordbox \
                                and not os.path.isfile(old):
                            rb_moves.append({"path": new, "prior_path": old})
                        audit_log.log("verschoben", new, f"vorher {old}")
                        moved.append({"old": old, "new": new, "row": None})
                zu_messen = [i["final"] for i in todo
                             if db_mod.row_for_path(conn, i["final"]) is None]
            finally:
                conn.close()

        # Neuzugaenge aus der Einzelpruefung: am endgueltigen Pfad messen,
        # nicht das Ergebnis vom alten Ort uebernehmen -- Music.app kann die
        # Datei beim Kopieren umschreiben, und der Cache-Schluessel (Pfad,
        # Groesse, mtime) muss zum Ziel passen.
        #
        # OHNE Lock: analyse_file() startet ffprobe und ffmpeg und braucht an
        # echtem Material rund 2 Sekunden JE DATEI. Unter dem Lock stand
        # solange die gesamte Oberflaeche still.
        #
        # MEASURE_CACHE: die Einzelpruefung hat denselben Audioinhalt gerade
        # erst gemessen (/api/analyse-path). Die Kopie hat dieselben
        # Audio-Pakete, also wird nur Probe/Tags/Pruefsummen frisch gelesen
        # (~0,2 s statt ~2-3 s je Datei). Was der Cache nicht kennt (Server
        # neu gestartet, Messparameter geaendert), wird parallel gemessen --
        # analyse_file() wartet fast nur auf ffmpeg/ffprobe, Threads genuegen.
        def _measure(path: str):
            try:
                st = os.stat(path)
            except OSError:
                return None
            return analyse_file((path, st.st_size, st.st_mtime, cfg), cache=MEASURE_CACHE)

        if len(zu_messen) > 1:
            from concurrent.futures import ThreadPoolExecutor
            workers = min(len(zu_messen), cfgmod.worker_count())
            with ThreadPoolExecutor(max_workers=workers) as pool:
                fresh = [r for r in pool.map(_measure, zu_messen) if r is not None]
        else:
            fresh = [r for r in map(_measure, zu_messen) if r is not None]
        self._set_drop_origins(cfg, fresh, {i["final"]: i["path"] for i in todo})

        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                if fresh:
                    db_mod.save(conn, fresh)
                # Nur Pfade mit 'files'-Zeile vormerken: fuer eine Datei, die
                # sich nicht messen liess, gibt es in der Liste nichts, woran
                # ein Hinzugefuegt-Datum haengen koennte. Muss VOR dem Bauen der
                # kompakten Zeilen passieren -- die tragen das Datum als Feld
                # 'da', nach dem der Client anschliessend sortiert.
                kept = [i for i in todo if db_mod.row_for_path(conn, i["final"]) is not None]
                db_mod.mark_music_added(conn, [i["final"] for i in kept if i["music"] == "added"])
                measured = set(zu_messen)
                for i in kept:
                    # Schon bekannte Tracks nur, wenn sie wirklich in Music.app kamen.
                    if i["final"] in measured or i["music"] == "added":
                        db_mod.log_event(conn, "track_added", i["final"], in_music=i["music"] == "added")
                # Positionsgleich zu 'paths', Unbekanntes als None -- der
                # Client haengt diese Zeilen an seine Bibliotheksliste an.
                rows = self._compact_rows(conn, cfg, [
                    i["final"] if i["status"] == "imported" else "" for i in info.values()])
                self._add_sources(db_mod.sources_map(conn), rows)
            finally:
                conn.close()
            self._rebuild(cfg)
        row_of = {i["final"]: row for i, row in zip(info.values(), rows) if row is not None}
        for entry in moved:
            if entry["old"] in inside:                    # nur diese stehen schon in der Liste
                entry["row"] = row_of.get(entry["new"])
        if rb_moves and self._rekordbox_available(cfg):
            try:
                _rekordbox_relocate(cfg, rb_moves, [])
            except Exception as exc:                 # noqa: BLE001
                errlog.log("In die Bibliothek aufnehmen: Rekordbox", exc)
        # Music.app sortiert manchmal erst Sekunden spaeter um -- oder nimmt nach einem
        # Zeitlimit doch noch an, deshalb auch die fehlgeschlagenen.
        MUSIC_LATE.watch([(i["final"], []) for i in todo if i["music"] in ("added", "failed")])
        self._json({"ok": True, "count": len(todo), "results": list(info.values()),
                    "folder": target, "moved": moved, "rows": rows,
                    "late": MUSIC_LATE.cursor()})

    def _first_origin(self, cfg: dict, path: str, found: str | None) -> str:
        """Herkunft einer Einzelpruefung: der Stand vom ersten Einlesen bzw. aus dem
        Tags-Dialog, sonst found (und das ab jetzt). "" fuer von TrackTab neu Kodiertes."""
        if path not in self._drop_origins:
            if not found:
                return ""
            own = audit_log.reencoded_paths(cfg, audit_log.NOT_ORIGINAL)
            self._drop_origins[path] = "" if unicodedata.normalize("NFC", path) in own else found
        return self._drop_origins[path]

    def _set_drop_origins(self, cfg: dict, rows: list[dict], source_of: dict[str, str]) -> None:
        """Herkunft frisch aufgenommener Dateien: was die Einzelpruefung beim ersten Einlesen
        fand oder im Tags-Dialog steht, zaehlt vor dem heutigen Stand der Datei."""
        for r in rows:
            r["file_origin"] = self._first_origin(cfg, source_of[r["path"]], r.get("file_origin"))
            self._drop_origins.pop(source_of[r["path"]], None)

    # ── Stems (Acapella / Instrumental) ────────────────────────────────────

    @staticmethod
    def _stems_model_info() -> dict:
        """Stand des Stem-Modells fuer den Einstellungs-Dialog."""
        return {"available": stems_mod.available(),
                "size": stems_mod.model_size(),
                "download": stems_mod.download_state()}

    def _get_stems_status(self) -> None:
        """Stand des laufenden oder zuletzt fertigen Stem-Auftrags. Fertige
        Vorschau-Dateien werden hier fuer /api/audio freigegeben (der
        Vorschau-Player nutzt denselben Auslieferungsweg wie jeder Track)."""
        state = stemjob_mod.JOBS.state
        for info in (state.get("previews") or {}).values():
            self._unscanned_paths.add(info["path"])
        self._json({"ok": True, **state})

    def _get_stems_download(self) -> None:
        """Eine Hoerprobe als fertige Datei herunterladen (Tags, Cover und
        Name wie beim Speichern, stemjob.export()), ohne sie neben das
        Original zu legen. Die getaggte Kopie wird nach dem Ausliefern
        geloescht, die Hoerprobe bleibt."""
        q = self._query()
        try:
            path, name = stemjob_mod.JOBS.export(
                q.get("job", ""), q.get("kind", ""), cfgmod.load())
        except (stemjob_mod.JobError, tags_mod.TagError, OSError) as exc:
            self._send(404, str(exc).encode("utf-8"), "text/plain; charset=utf-8")
            return
        try:
            mime = _AUDIO_TYPES.get(Path(path).suffix.lower(), "application/octet-stream")
            # Name kommt aus Tags (freier Text): ASCII-Ersatz fuer alte
            # Browser plus RFC-5987-Form, ohne Zeichen fuer Header-Injection.
            safe = "".join(c for c in name if c not in ('\r', '\n', '"', "/", "\\"))
            ascii_name = safe.encode("ascii", "replace").decode("ascii").replace("?", "_")
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(os.path.getsize(path)))
            self.send_header("Content-Disposition",
                             f'attachment; filename="{ascii_name}"; '
                             f"filename*=UTF-8''{quote(safe, safe='')}")
            self._security_headers()
            self.end_headers()
            with open(path, "rb") as fh:
                while True:
                    chunk = fh.read(_CHUNK)
                    if not chunk:
                        break
                    try:
                        self.wfile.write(chunk)
                    except (BrokenPipeError, ConnectionResetError):
                        return
        finally:
            try:
                os.remove(path)
            except OSError:
                pass

    def _post_stems(self) -> None:
        """Startet die Trennung (nur Vorschau, es entsteht keine Datei im
        Zielordner). Antwort sofort; Fortschritt ueber /api/stems/status."""
        cfg = cfgmod.load()
        if not stems_mod.available():
            self._fail("Stem-Trennung ist nicht verfügbar (Modell fehlt)", 501)
            return
        payload = self._json_payload()
        if payload is None:
            return
        path = str(payload.get("path") or "")
        kinds = [str(k) for k in (payload.get("kinds") or [])]
        row, ok, path = self._authorize_or_relocate(path)
        if not ok:
            self._reject_missing(path)
            return
        try:
            state = stemjob_mod.JOBS.start(path, kinds, cfg,
                                           fast=payload.get("quality") == "fast")
        except stemjob_mod.JobError as exc:
            self._fail(str(exc), 409)
            return
        self._json({"ok": True, **state})

    def _post_stems_discard(self) -> None:
        payload = self._json_payload()
        if payload is None:
            return
        kinds = payload.get("kinds")
        removed = stemjob_mod.JOBS.discard(
            str(payload.get("job") or ""),
            [str(k) for k in kinds] if kinds else None)
        for p in removed:
            self._unscanned_paths.discard(p)
        self._json({"ok": True, **stemjob_mod.JOBS.state})

    def _post_stems_approve(self) -> None:
        """
        Gibt EINEN Stem aus der Vorschau frei: Datei neben das Original legen
        (Name nach rename_pattern), Tags und Cover des Haupttracks
        uebernehmen, in die Datenbank aufnehmen, in die Music.app-Bibliothek
        importieren und -- steht der Haupttrack in Rekordbox -- dort samt
        Beatgrid anlegen. Laeuft Rekordbox, wird der Stem vorgemerkt und erst
        ueber "Rekordbox abgleichen" uebernommen.

        Lock-Regel wie _post_add_to_library(): Dateiarbeit, Messung, AppleScript
        und Rekordbox laufen AUSSERHALB von self.lock.
        """
        from .analyzer import analyse_file

        cfg = cfgmod.load()
        payload = self._json_payload()
        if payload is None:
            return
        job_id = str(payload.get("job") or "")
        kind = str(payload.get("kind") or "")
        state = stemjob_mod.JOBS.state
        preview = ((state.get("previews") or {}).get(kind) or {}).get("path", "")
        source = state.get("path") or ""
        try:
            done = stemjob_mod.JOBS.finalize(job_id, kind, cfg)
        except (stemjob_mod.JobError, tags_mod.TagError, OSError) as exc:
            self._fail(str(exc), 409)
            return
        if preview:
            self._unscanned_paths.discard(preview)
        final = done["path"]
        self._unscanned_paths.add(final)
        audit_log.log("stems", final, f"{kind} von {source}")

        # Music.app: best effort -- scheitert nur dieser Teil, bleibt der Stem
        # trotzdem gespeichert (siehe _require_music zu diesem Muster).
        music = None
        if cfg.get("external_music") and not media.music_supports(final):
            music = "unsupported"
        elif cfg.get("external_music"):
            try:
                # Der Stem ist eben erst entstanden: hat Music.app ihn kopiert, bliebe er im
                # Bibliotheksordner sonst als "Neue Datei" liegen.
                trash = scanner.is_library_file(cfg, final)
                sent = self._music_import(cfg, [final], trash=trash)[final]
                new_path, music = self._music_settle(cfg, final, sent, trash=trash)
                if new_path != final:
                    self._unscanned_paths.discard(final)
                    self._unscanned_paths.add(new_path)
                    audit_log.log("verschoben", new_path, f"vorher {final}")
                    final = new_path
                if music:
                    audit_log.log("import", final, "Music-Bibliothek (Stem)")
                else:
                    music = sent["error"] or "Music.app hat die Datei anders abgelegt als erwartet"
            except Exception as exc:                  # noqa: BLE001
                music = str(exc)

        # Messen ohne Lock, dann speichern (wie _post_add_to_library).
        fresh = []
        try:
            st = os.stat(final)
            fresh.append(analyse_file((final, st.st_size, st.st_mtime, cfg)))
            # Der Kommentar mit dem Kaufvermerk kommt vom Haupttrack, der Stem ist kein Original.
            fresh[0]["file_origin"] = ""
        except OSError:
            pass
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                if fresh:
                    db_mod.save(conn, fresh)
                has_row = db_mod.row_for_path(conn, final) is not None
                if has_row and music is True:
                    db_mod.mark_music_added(conn, [final])
                if has_row:
                    db_mod.log_event(conn, "track_added", final,
                                     in_music=music is True)
                in_rekordbox = source in db_mod.rekordbox_paths(conn)
                metadata = {final: db_mod.row_for_path(conn, final)}
            finally:
                conn.close()

        # Rekordbox: nur wenn der Haupttrack dort steht, die Einstellung es
        # will und Stem und Haupttrack dasselbe Format haben (sonst passt das
        # kopierte Beatgrid nicht, siehe stemjob.rekordbox_compatible()).
        rb_mode = cfg.get("stems_rekordbox") or "cues"
        rb = {"status": "skipped"}
        if in_rekordbox and has_row and rb_mode != "off":
            try:
                if not stemjob_mod.rekordbox_compatible(source):
                    rb = {"status": "format"}
            except Exception:                         # noqa: BLE001
                rb = {"status": "format"}
        if in_rekordbox and has_row and rb_mode != "off" and rb["status"] != "format":
            busy = False
            try:
                busy = rekordbox_mod.is_running() or rekordbox_mod.agent_running()
            except Exception:                         # noqa: BLE001
                busy = True
            if not busy:
                try:
                    with self._rekordbox_lock:
                        res = rekordbox_mod.add_stems(
                            [{"path": final, "source": source, "kind": kind}], metadata,
                            cues=rb_mode == "cues", mytags=_mytag_items(cfg, [final]))
                    _mytag_set_base(cfg, {p: (_mytag_items(cfg, [p]).get(p) or {}).get("names") or []
                                          for p in res.get("mytags_ok") or []})
                    if res["added"]:
                        rb = {"status": "added", "grid": bool(res["grid"].get(final)),
                              "errors": res["errors"]}
                        with self.lock:
                            conn = db_mod.connect(cfg)
                            try:
                                db_mod.mark_rekordbox_present(conn, [final], res.get("content_ids"))
                            finally:
                                conn.close()
                    else:
                        rb = {"status": "error",
                              "error": next(iter(res["errors"].values()), "übersprungen")}
                except rekordbox_mod.RekordboxRunning:
                    busy = True
                except Exception as exc:              # noqa: BLE001
                    rb = {"status": "error", "error": str(exc)}
            if busy:
                with self.lock:
                    conn = db_mod.connect(cfg)
                    try:
                        db_mod.rekordbox_stem_pending_add(conn, final, source)
                        pending = (db_mod.rekordbox_pending_count(conn)
                                   + db_mod.rekordbox_stem_pending_count(conn))
                    finally:
                        conn.close()
                rb = {"status": "pending", "pending": pending}

        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                rows = self._compact_rows(conn, cfg, [final])
            finally:
                conn.close()
            self._rebuild(cfg)
        self._json({"ok": True, "path": final, "kind": kind, "row": rows[0],
                    "music": music, "rekordbox": rb,
                    "state": stemjob_mod.JOBS.state})

    def _post_rekordbox_add_playlist(self) -> None:
        """
        Fuegt Dateien der in den Einstellungen hinterlegten, bereits
        bestehenden Rekordbox-Playlist hinzu. Schreibt direkt in Rekordbox'
        master.db (siehe app/rekordbox.py) -- Rekordbox muss dafuer beendet
        sein.
        """
        try:
            payload = json.loads(self._body(1_000_000).decode("utf-8"))
            raw = payload.get("paths")
            paths = [str(p) for p in raw] if raw is not None else [str(payload["path"])]
            playlist_id = str(payload.get("playlist_id") or "")
            session = str(payload.get("session") or "")
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        if not paths:
            self._fail("Keine Datei angegeben")
            return
        # Zeilen gleich mitnehmen statt nur auf Vorhandensein zu pruefen --
        # sie liefern Titel/Interpret/Album/Genre/BPM fuer neu in Rekordbox
        # anzulegende Tracks (siehe _content_tag_kwargs() in rekordbox.py).
        metadata: dict = {}
        for p in paths:
            row = self._known_file(p)
            if row is None:
                self._reject_missing(p)
                return
            metadata[p] = row
        cfg = cfgmod.load()
        try:
            result = self._rekordbox_push(paths, metadata, playlist_id, session, cfg)
        except rekordbox_mod.RekordboxRunning as exc:
            self._json({"ok": False, "error": str(exc), "sticky": True}, 500)
            return
        except Exception as exc:                     # noqa: BLE001
            self._fail(str(exc), 500)
            return
        self._json({"ok": True, **result})

    def _rekordbox_push(self, paths: list[str], metadata: dict, playlist_id: str,
                        session: str, cfg: dict) -> dict:
        """Kern von /api/rekordbox-add-playlist, auch fuer verknuepfte Playlisten
        (playlistsync.write_rekordbox()): Tracks in eine bestehende Rekordbox-Playlist,
        neue mit TrackTabs Grid/Phrasen/Cues, My Tags nach Einstellung, danach dieselbe
        Nacharbeit wie nach dem DJ-Knopf. metadata = DB-Zeile je Pfad. Wirft bei
        Fehlern (RekordboxRunning, wenn Rekordbox laeuft)."""
        # Ziel nur noch ueber die ID (Drag & Drop, verknuepfte Playlisten); die
        # fruehere feste Ziel-Playlist aus den Einstellungen gibt es nicht mehr.
        playlist_name = ""
        # My Tags: dieselbe Zusammenstellung wie das Mood-Feld der Datei
        # (_mytag_names()). None = Einstellung aus, My Tags bleiben unberuehrt.
        # Tracks mit offenen Aenderungen in Rekordbox (Dialog) bleiben aussen vor.
        mytags = _mytag_names(cfg, paths)
        if mytags is not None:
            blocked = _mytag_open_paths(cfg, paths)
            mytags = {p: n for p, n in mytags.items() if p not in blocked}
        # Tracks, die Rekordbox noch nicht kennt, kommen wie ueber den DJ-Knopf
        # "Zu Rekordbox hinzufuegen" mit TrackTabs Beatgrid, Phrasen und Cues an
        # (ein Weg nach Rekordbox). Vorbereiten misst (ffmpeg), also ohne Lock.
        prepared: dict = {}
        try:
            known = rekordbox_mod.resolve_content_ids(paths)
        except Exception:                            # noqa: BLE001
            known = {p: "" for p in paths}           # im Zweifel nur Tags, wie bisher
        for p in paths:
            if p in known:
                continue
            try:
                prepared[p] = self._dj_rb_prepare(p, "add", list(db_mod.DJ_TRACK_FIELDS), metadata[p], cfg)
            except Exception as exc:                        # noqa: BLE001
                errlog.quiet("server.rekordbox_push", exc)
                pass                                 # ohne eigene Daten: nur Tags
        # Die beiden Locks NACHEINANDER, nicht ineinander (siehe
        # Reihenfolge-Regel bei _rekordbox_lock): der Rekordbox-Schreib-
        # zugriff braucht die Oberflaeche nicht anzuhalten, und zwischen
        # den beiden Abschnitten liegt nichts, was zusammenhaengen muss --
        # mark_rekordbox_present() ist ein reiner Praesenz-Cache.
        with rekordbox_mod.backup_session(session), self._rekordbox_lock:
            result = rekordbox_mod.add_tracks_to_playlist(
                paths, playlist_name, ratings_mod.with_ratings(cfg, metadata), playlist_id or None,
                mytags, str(cfg.get("rekordbox_mytag_category") or "").strip() or "TrackTab",
                prepared=prepared)
        if result["added"] or result.get("content_ids"):
            with self.lock:
                conn = db_mod.connect(cfg)
                try:
                    # Auch uebersprungene (schon in der Playlist): deren ContentID
                    # merken, Praesenz stimmt dort ohnehin.
                    db_mod.mark_rekordbox_present(
                        conn, list(dict.fromkeys(result["added"] + list(result.get("content_ids") or {}))),
                        result.get("content_ids"))
                finally:
                    conn.close()
        if mytags is not None and not result.get("mytag_error"):
            done = set(result.get("added") or []) | set(result.get("skipped") or [])
            _mytag_set_base(cfg, {p: n for p, n in mytags.items() if p in done})
        names = list(db_mod.DJ_TRACK_FIELDS)
        for p, fields in (result.get("written") or {}).items():
            # Wie nach dem DJ-Knopf: Pruefsummen, Sperren, Praesenz.
            try:
                self._dj_rb_after(p, "add", names, {"written": fields}, cfg)
            except Exception as exc:                 # noqa: BLE001
                import sys
                print(f"Rekordbox-Nacharbeit fuer {p}: {exc}", file=sys.stderr)
        if result.get("created"):
            self._rebuild(cfg)
        for p in result["added"]:
            audit_log.log("rekordbox", p, f"zu „{result.get('playlist') or playlist_name}\"")
        return result

    # ── Verknuepfte Playlisten (playlistsync.py) ──────────────────────────────
    _link_sync_locks: dict = {}
    _link_sync_guard = threading.Lock()

    def _get_playlist_links(self) -> None:
        conn = db_mod.connect(cfgmod.load())
        try:
            links = db_mod.playlist_links(conn)
        finally:
            conn.close()
        self._json({"ok": True, "links": links})

    def _post_playlist_links(self) -> None:
        """Verknuepfen/Trennen: {playlist_id, music, rekordbox} mit je einer fremden
        Playlist-ID, "new" (mit dem TrackTab-Namen anlegen) oder null (trennen);
        ein fehlender Schluessel laesst die Seite unveraendert. Nur normale und
        smarte TrackTab-Listen, nur normale fremde Playlisten."""
        payload = self._json_payload()
        if payload is None:
            return
        pid = str(payload.get("playlist_id") or "")
        cfg = cfgmod.load()
        conn = db_mod.connect(cfg)
        try:
            node = conn.execute("SELECT id, kind, name FROM playlists WHERE id = ?", (pid,)).fetchone()
        finally:
            conn.close()
        if node is None or node["kind"] not in ("playlist", "smart"):
            self._fail("Nur normale und smarte Playlisten lassen sich verknüpfen")
            return
        changes: dict = {}
        for source in db_mod.LINK_SOURCES:
            if source not in payload:
                continue
            want = payload.get(source)
            if want in (None, ""):
                changes[source] = (None, "")
                continue
            want = str(want)
            try:
                if source == "music":
                    if not cfg.get("external_music"):
                        raise ValueError("Keine Music App in den Einstellungen ausgewählt")
                    if want == "new":
                        ext_id, ext_name = media.music_create_playlist(node["name"], "", False), node["name"]
                    else:
                        hit = next((n for n in media.music_playlists() if n["id"] == want), None)
                        if hit is None or hit["kind"] != "playlist":
                            raise ValueError("Nur normale Music-Playlisten lassen sich verknüpfen")
                        ext_id, ext_name = want, hit["name"]
                else:
                    if want == "new":
                        with self._rekordbox_lock:
                            made = rekordbox_mod.create_playlist(node["name"])
                        ext_id, ext_name = made["id"], made["name"]
                    else:
                        hit = next((n for n in rekordbox_mod.playlists() if n["id"] == want), None)
                        if hit is None or hit["kind"] != "playlist":
                            raise ValueError("Nur normale Rekordbox-Playlisten lassen sich verknüpfen")
                        ext_id, ext_name = want, hit["name"]
            except rekordbox_mod.RekordboxRunning as exc:
                self._json({"ok": False, "error": str(exc), "sticky": True}, 409)
                return
            except Exception as exc:                 # noqa: BLE001
                self._fail(str(exc)[:300], 500)
                return
            changes[source] = (ext_id, ext_name)
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                for source, (ext_id, ext_name) in changes.items():
                    db_mod.set_playlist_link(conn, pid, source, ext_id, ext_name)
                links = db_mod.playlist_links(conn)
            finally:
                conn.close()
        for source, (ext_id, ext_name) in changes.items():
            audit_log.log("playlist-link", "", f"{node['name']} -> {source}: {ext_name or 'getrennt'}")
        self._json({"ok": True, "links": links})

    def _post_playlist_link_sync(self) -> None:
        """Abgleich einer verknuepften Liste (Regel: playlistsync.merge()).
        {playlist_id, paths (nur smarte Listen: Inhalt aus dem Browser), apply,
        allow_guard, skip_import: [pfade], session}. Ohne apply nur der Plan (fuer
        Rueckfragen: guard, needs_import). Music/Rekordbox lesen und schreiben
        ausserhalb von self.lock; Rekordbox, wenn es laeuft, als "pending" auslassen."""
        payload = self._json_payload()
        if payload is None:
            return
        pid = str(payload.get("playlist_id") or "")
        apply = bool(payload.get("apply"))
        with self._link_sync_guard:
            plock = self._link_sync_locks.setdefault(pid, threading.Lock())
        if not plock.acquire(blocking=False):
            self._json({"ok": True, "busy": True})
            return
        try:
            self._link_sync(pid, payload, apply)
        finally:
            plock.release()

    def _link_sync(self, pid: str, payload: dict, apply: bool) -> None:
        cfg = cfgmod.load()
        conn = db_mod.connect(cfg)
        try:
            node = conn.execute("SELECT id, kind, name FROM playlists WHERE id = ?", (pid,)).fetchone()
            links = db_mod.playlist_links(conn, pid)
            base = db_mod.link_baselines(conn, pid)
            items = db_mod.playlist_items_map(conn).get(pid, [])
            meta = playlistsync.file_meta(conn)
            music_lib = set(db_mod.music_added_map(conn))
        finally:
            conn.close()
        if node is None or not links:
            self._fail("Keine verknüpfte Playlist")
            return
        known = set(meta)
        kind = "smart" if node["kind"] == "smart" else "playlist"
        if kind == "smart":
            tracktab = [str(p) for p in (payload.get("paths") or []) if str(p) in known]
        else:
            tracktab = list(items)
        resolve = playlistsync.resolver(known)
        reads: dict = {}
        status: dict = {}
        for link in links:
            src, ext_id = link["source"], link["ext_id"]
            try:
                if src == "rekordbox":
                    # Wartet eine Kopie der Playlist, darf sie sich bis dahin nicht aendern.
                    if (rekordbox_mod.is_running() or rekordbox_mod.agent_running()
                            or rbjobs_mod.copy_waits(ext_id, self._rekordbox_jobs())):
                        status[src] = "pending"
                        continue
                    reads[src] = playlistsync.read_rekordbox(ext_id, resolve)
                else:
                    if not cfg.get("external_music"):
                        status[src] = "error"
                        continue
                    reads[src] = playlistsync.read_music(ext_id, resolve, playlistsync.cloud_matcher(meta))
                status[src] = "ok"
            except playlistsync.LinkBroken:
                status[src] = "broken"
            except Exception as exc:                 # noqa: BLE001
                status[src] = "error"
                reads.pop(src, None)
                status[f"{src}_error"] = str(exc)[:200]
        first = {link["source"]: link["synced_ts"] is None for link in links}
        # FLAC nimmt Music.app nicht: nie zum Import anbieten, sonst fragte jeder Abgleich neu.
        cannot = {"music": {p for p in known if not media.music_supports(p)}}
        plan = playlistsync.merge(kind, tracktab, {s: r["paths"] for s, r in reads.items()}, base, first,
                                  cannot)
        needs_import = [p for p in plan.get("music", {}).get("add", []) if p not in music_lib] if "music" in reads else []
        summary = {s: {"add": len(plan[s]["add"]), "remove": len(plan[s]["remove"])}
                   for s in ("tracktab", *reads) if s in plan}
        response = {"ok": True, "kind": kind, "summary": summary, "guard": plan["guard"],
                    "needs_import": needs_import, "status": status}
        if not apply or (plan["guard"] and not payload.get("allow_guard")):
            # Stand der fremden Seiten trotzdem festhalten (pending/broken/error).
            self._link_store(pid, links, status, {}, None, cfg)
            self._json({**response, "applied": False})
            return
        skip = {str(p) for p in (payload.get("skip_import") or [])}
        session = str(payload.get("session") or "") or uuid.uuid4().hex
        results: dict = {}
        new_base: dict = {}
        changed_items = False
        if kind != "smart" and plan["items"] != tracktab:
            # Der Plan beruht auf dem Stand vom Anfang (davor liegen Sekunden
            # fuer Music/Rekordbox). Hat sich die Liste inzwischen geaendert
            # (/api/playlist-items), wuerde 'set' diese Aenderung ueberschreiben
            # -- gerade entfernte Tracks kaemen zurueck. Dann nichts schreiben
            # und als "busy" melden; die Aenderung selbst plant den naechsten
            # Abgleich (scheduleLinkSync() im Client).
            with self.lock:
                conn = db_mod.connect(cfg)
                try:
                    now_items = db_mod.playlist_items_map(conn).get(pid, [])
                    stale = now_items != tracktab
                    if not stale:
                        db_mod.set_playlist_items(conn, pid, plan["items"])
                finally:
                    conn.close()
            if stale:
                self._json({"ok": True, "busy": True})
                return
            changed_items = True
        ext = {link["source"]: link["ext_id"] for link in links}
        if "music" in reads:
            try:
                w = playlistsync.write_music(ext["music"], plan["music"], reads["music"], meta, skip)
                results["music"] = {k: v for k, v in w.items() if k != "state"}
                new_base["music"] = w["state"]
            except Exception as exc:                 # noqa: BLE001
                status["music"] = "error"
                status["music_error"] = str(exc)[:200]
        if "rekordbox" in reads:
            def push(paths):
                rows = {p: self._known_file(p) for p in paths}
                rows = {p: r for p, r in rows.items() if r is not None}
                return self._rekordbox_push(list(rows), rows, ext["rekordbox"], session, cfg)
            try:
                with rekordbox_mod.backup_session(session):
                    w = playlistsync.write_rekordbox(ext["rekordbox"], plan["rekordbox"], reads["rekordbox"],
                                                     plan["items"], push, self._rekordbox_lock)
                results["rekordbox"] = {k: v for k, v in w.items() if k != "state"}
                new_base["rekordbox"] = w["state"]
            except rekordbox_mod.RekordboxRunning:
                status["rekordbox"] = "pending"
            except Exception as exc:                 # noqa: BLE001
                status["rekordbox"] = "error"
                status["rekordbox_error"] = str(exc)[:200]
        new_base["tracktab"] = set(plan["items"])
        links_now = self._link_store(pid, links, status, new_base, plan, cfg)
        if changed_items:
            self._rebuild(cfg)
        audit_log.log("playlist-sync", "", f"{node['name']}: " + ", ".join(
            f"{s} +{len(plan[s]['add'])}/-{len(plan[s]['remove'])}" for s in summary))
        self._json({**response, "applied": True, "items": plan["items"], "results": results,
                    "links": links_now})

    def _link_store(self, pid: str, links: list, status: dict, new_base: dict, plan, cfg: dict) -> list:
        """Baselines und Status unter self.lock festhalten. Eine Seite bekommt nur dann
        eine neue Baseline, wenn in sie geschrieben wurde."""
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                for side, paths in new_base.items():
                    db_mod.set_link_baseline(conn, pid, side, paths)
                for link in links:
                    src = link["source"]
                    state = status.get(src, "ok")
                    db_mod.set_link_state(conn, pid, src, "ok" if state == "ok" else state,
                                          status.get(f"{src}_error"), synced=src in new_base)
                return db_mod.playlist_links(conn, None)
            finally:
                conn.close()

    def _rekordbox_write(self, fn, session: str = "") -> dict | None:
        """Gemeinsamer Rahmen der Rekordbox-Bearbeitungen: eigener Lock (nicht
        self.lock, siehe Reihenfolge-Regel bei _rekordbox_lock), laufendes
        Rekordbox/Agent als bleibender Hinweis, alles andere als Fehler.
        session: Token des Warteschlangen-Laufs im Client (rbEnqueue()), eine Sicherung
        je Lauf statt je Auftrag (rekordbox.backup_session()).
        Liefert das Ergebnis oder None (Antwort ist dann schon gesendet)."""
        try:
            with rekordbox_mod.backup_session(session), self._rekordbox_lock:
                return fn()
        except rekordbox_mod.RekordboxRunning as exc:
            self._json({"ok": False, "error": str(exc), "sticky": True}, 500)
        except Exception as exc:                     # noqa: BLE001
            self._fail(str(exc), 500)
        return None

    def _rekordbox_write_list(self, pid: str, fn, session: str = "") -> dict | None:
        """Wie _rekordbox_write() fuer den Inhalt einer Playlist (Entfernen, Umsortieren,
        Wiederherstellen). Das laesst sich nicht vormerken und wird deshalb abgelehnt,
        solange eine Kopie der Playlist wartet (rbjobs.copy_waits())."""
        jobs = self._rekordbox_jobs()

        def write():
            if rbjobs_mod.copy_waits(pid, jobs):
                raise ValueError("Eine Kopie dieser Playlist wartet noch auf die Übertragung. "
                                 "Zuerst die vorgemerkten Änderungen übertragen oder verwerfen.")
            return fn()
        return self._rekordbox_write(write, session)

    def _json_payload(self) -> dict | None:
        try:
            payload = json.loads(self._body(1_000_000).decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("kein Objekt")
            return payload
        except (ValueError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return None

    def _post_rekordbox_remove_entries(self) -> None:
        """Einzelne Eintraege (DjmdSongPlaylist.ID) aus einer Rekordbox-
        Playlist entfernen -- der Track bleibt in der Sammlung. Adressiert
        wird ueber Rekordbox' eigene IDs statt ueber Pfade, deshalb ohne
        _known_file(): auch Titel ohne lokale Datei lassen sich entfernen."""
        payload = self._json_payload()
        if payload is None:
            return
        pid = str(payload.get("playlist_id") or "")
        entry_ids = [str(e) for e in (payload.get("entry_ids") or []) if e]
        if not pid or not entry_ids:
            self._fail("Keine Playlist oder keine Einträge angegeben")
            return
        result = self._rekordbox_write_list(
            pid, lambda: rekordbox_mod.remove_entries_from_playlist(pid, entry_ids),
            str(payload.get("session") or ""))
        if result is None:
            return
        audit_log.log("rekordbox", "", f"{len(result['removed'])} aus „{result['playlist']}\" entfernt")
        self._json({"ok": True, **result})

    def _post_rekordbox_restore_entries(self) -> None:
        """Rueckgaengig nach "Aus Playlist entfernen" (Toast): content_ids = Folge der
        Playlist vor dem Entfernen, fehlende Eintraege werden neu angelegt, die
        Reihenfolge wiederhergestellt (rekordbox.restore_playlist_entries())."""
        payload = self._json_payload()
        if payload is None:
            return
        pid = str(payload.get("playlist_id") or "")
        ids = [str(c) for c in (payload.get("content_ids") or []) if c]
        if not pid or not ids:
            self._fail("Keine Playlist oder keine Einträge angegeben")
            return
        result = self._rekordbox_write_list(
            pid, lambda: rekordbox_mod.restore_playlist_entries(pid, ids),
            str(payload.get("session") or ""))
        if result is None:
            return
        audit_log.log("rekordbox", "", f"{len(result['restored'])} in „{result['playlist']}\" wiederhergestellt")
        self._json({"ok": True, **result})

    def _post_rekordbox_playlist_edit(self) -> None:
        """Playlisten-Baum in Rekordbox bearbeiten: op "create" (name, parent_id,
        folder oder rules = Smart Playlist), "rules" (id, rules, base: Regeln einer Smart
        Playlist, siehe rekordbox.set_smart_rules()), "rename" (id, name), "duplicate"
        (id, name), "move" (id, parent_id, before_id), "delete" (id, weich wie Rekordbox selbst, siehe
        rekordbox.delete_playlist()). Rekordbox muss geschlossen sein."""
        payload = self._json_payload()
        if payload is None:
            return
        op = str(payload.get("op") or "")
        node_id = str(payload.get("id") or "")
        name = str(payload.get("name") or "").strip()
        if op == "create":
            parent = str(payload.get("parent_id") or "") or None
            folder = bool(payload.get("folder"))
            fn = lambda: rekordbox_mod.create_playlist(name, parent, folder)   # noqa: E731
            if payload.get("rules") is not None and not folder:
                try:
                    rules = rbsmart_mod.clean(payload["rules"])
                except ValueError as exc:
                    self._fail(str(exc))
                    return
                fn = lambda: rekordbox_mod.create_smart_playlist(name, parent, rules)   # noqa: E731
        elif op == "rules" and node_id:
            try:
                base = rbsmart_mod.shape(payload.get("base"))
                rules = rbsmart_mod.clean(payload.get("rules"), base)
            except ValueError as exc:
                self._fail(str(exc))
                return
            fn = lambda: rekordbox_mod.set_smart_rules(node_id, rules, base)   # noqa: E731
        elif op == "rename" and node_id:
            fn = lambda: rekordbox_mod.rename_playlist(node_id, name)          # noqa: E731
        elif op == "duplicate" and node_id:
            fn = lambda: rekordbox_mod.duplicate_playlist(node_id, name)       # noqa: E731
        elif op == "delete" and node_id:
            fn = lambda: rekordbox_mod.delete_playlist(node_id)                # noqa: E731
        elif op == "move" and node_id:
            parent = str(payload.get("parent_id") or "") or None
            before = str(payload.get("before_id") or "") or None
            fn = lambda: rekordbox_mod.move_playlist(node_id, parent, before)   # noqa: E731
        else:
            self._fail("Ungültige Anfrage")
            return
        if op in ("create", "rename", "duplicate") and not name:
            self._fail("Kein Name angegeben")
            return
        result = self._rekordbox_write(fn, str(payload.get("session") or ""))
        if result is None:
            return
        audit_log.log("rekordbox", "", f"Playlist {op}: „{result.get('name') or name}\"")
        self._json({"ok": True, **result})

    def _music_call(self, fn, *args):
        """AppleScript an Music.app ausserhalb von self.lock; Fehler als Antwort.
        Liefert (True, Ergebnis) oder (False, None) -- dann ist die Antwort raus."""
        try:
            return True, fn(*args)
        except Exception as exc:                     # noqa: BLE001
            self._json({"ok": False, "error": str(exc)[:300]}, 500)
            return False, None

    def _post_music_playlist_edit(self) -> None:
        """Playlisten-Baum in Music.app bearbeiten: op "create" (name, parent_id,
        folder), "rename" (id, name), "duplicate" (id, name), "move" (id, parent_id),
        "delete" (id)."""
        payload = self._json_payload()
        if payload is None or not self._require_music(cfgmod.load()):
            return
        op = str(payload.get("op") or "")
        node_id = str(payload.get("id") or "")
        name = str(payload.get("name") or "").strip()
        if op in ("create", "rename", "duplicate") and not name:
            self._fail("Kein Name angegeben")
            return
        if op == "create":
            ok, new_id = self._music_call(media.music_create_playlist, name,
                                          str(payload.get("parent_id") or ""), bool(payload.get("folder")))
            result = {"id": new_id, "name": name}
        elif op == "rename" and node_id:
            ok, _ = self._music_call(media.music_rename_playlist, node_id, name)
            result = {"id": node_id, "name": name}
        elif op == "duplicate" and node_id:
            ok, new_id = self._music_call(media.music_duplicate_playlist, node_id, name)
            result = {"id": new_id, "name": name}
        elif op == "delete" and node_id:
            ok, _ = self._music_call(media.music_delete_playlist, node_id)
            result = {"id": node_id}
        elif op == "move" and node_id:
            parent = str(payload.get("parent_id") or "")
            ok, _ = self._music_call(media.music_move_playlist, node_id, parent)
            result = {"id": node_id, "parent": parent or None}
        else:
            self._fail("Ungültige Anfrage")
            return
        if not ok:
            return
        audit_log.log("music", "", f"Playlist {op}: „{name or node_id}\"")
        self._json({"ok": True, **result})

    def _post_music_playlist_add(self) -> None:
        """Bibliothekstracks einer Music.app-Playlist hinzufuegen. Nur Pfade mit
        DB-Zeile; was Music.app nicht in seiner Mediathek findet, steht in
        "missing" (der Client importiert solche Tracks vorher)."""
        payload = self._json_payload()
        if payload is None or not self._require_music(cfgmod.load()):
            return
        pid = str(payload.get("playlist_id") or "")
        paths = [str(p) for p in (payload.get("paths") or []) if p]
        if not pid or not paths:
            self._fail("Keine Playlist oder keine Tracks angegeben")
            return
        items = []
        for p in paths:
            row = self._known_file(p)
            if row is None:
                self._reject_missing(p)
                return
            # Interpret/Groesse/Dauer fuer Eintraege, die Music nur noch in der Cloud fuehrt.
            items.append((p, row["title"] or Path(p).stem, row["artist"] or "",
                          int(row["size"] or 0), float(row["duration_s"] or 0)))
        ok, flags = self._music_call(media.music_add_to_playlist, pid, items)
        if not ok:
            return
        added = [p for p, hit in zip(paths, flags) if hit]
        missing = [p for p, hit in zip(paths, flags) if not hit]
        audit_log.log("music", "", f"{len(added)} zu Playlist {pid} hinzugefügt")
        self._json({"ok": True, "added": added, "missing": missing})

    def _post_music_playlist_remove(self) -> None:
        """Tracks (persistent IDs) aus einer Music.app-Playlist entfernen, nicht aus
        der Mediathek."""
        payload = self._json_payload()
        if payload is None or not self._require_music(cfgmod.load()):
            return
        pid = str(payload.get("playlist_id") or "")
        ids = [str(i) for i in (payload.get("track_ids") or []) if i]
        if not pid or not ids:
            self._fail("Keine Playlist oder keine Tracks angegeben")
            return
        ok, removed = self._music_call(media.music_remove_from_playlist, pid, ids)
        if not ok:
            return
        audit_log.log("music", "", f"{removed} aus Playlist {pid} entfernt")
        self._json({"ok": True, "removed": removed})

    def _post_rekordbox_reorder(self) -> None:
        """Neue Gesamtreihenfolge einer Rekordbox-Playlist (Eintrags-IDs)."""
        payload = self._json_payload()
        if payload is None:
            return
        pid = str(payload.get("playlist_id") or "")
        entry_ids = [str(e) for e in (payload.get("entry_ids") or []) if e]
        if not pid or not entry_ids:
            self._fail("Keine Playlist oder keine Einträge angegeben")
            return
        result = self._rekordbox_write_list(pid, lambda: rekordbox_mod.reorder_playlist(pid, entry_ids),
                                            str(payload.get("session") or ""))
        if result is None:
            return
        audit_log.log("rekordbox", "", f"„{result['playlist']}\" umsortiert")
        self._json({"ok": True, **result})

    def _content_ids_from_payload(self, payload: dict) -> list[str]:
        """content_ids direkt (aus einer Rekordbox-Playlist) und/oder Pfade
        (Bibliothekszeilen kennen nur den Pfad) -> IDs lebender Tracks."""
        ids = [str(c) for c in (payload.get("content_ids") or []) if c]
        paths = [str(p) for p in (payload.get("paths") or []) if p]
        if paths:
            ids += list(rekordbox_mod.resolve_content_ids(paths).values())
        return list(dict.fromkeys(ids))

    def _post_rekordbox_membership(self) -> None:
        """Wie viele Rekordbox-Playlisten ein Track betrifft -- nur lesend,
        fuer den Warndialog vor dem Entfernen aus der Sammlung."""
        payload = self._json_payload()
        if payload is None:
            return
        try:
            ids = self._content_ids_from_payload(payload)
            counts = rekordbox_mod.collection_membership(ids) if ids else {}
        except Exception as exc:                     # noqa: BLE001
            self._fail(str(exc), 500)
            return
        self._json({"ok": True, "found": len(ids), "playlists": counts})

    def _post_rekordbox_remove_collection(self) -> None:
        """Tracks aus der Rekordbox-Sammlung entfernen (wie Rekordbox'
        "Von der Sammlung entfernen"); die Audiodateien bleiben liegen."""
        payload = self._json_payload()
        if payload is None:
            return
        try:
            ids = self._content_ids_from_payload(payload)
        except Exception as exc:                     # noqa: BLE001
            self._fail(str(exc), 500)
            return
        if not ids:
            self._fail("Keiner der Tracks steht in der Rekordbox-Sammlung")
            return
        result = self._rekordbox_write(lambda: rekordbox_mod.remove_from_collection(ids))
        if result is None:
            return
        paths = [r["path"] for r in result["removed"] if r["path"]]
        if paths:
            # Erst NACH dem Rekordbox-Lock (Reihenfolge-Regel). Der Haken und
            # alles andere vom Rekordbox-Stand soll sofort verschwinden.
            with self.lock:
                conn = db_mod.connect(cfgmod.load())
                try:
                    db_mod.forget_rekordbox_tracks(conn, paths)
                finally:
                    conn.close()
            for p in paths:
                wavedetail_mod.forget(p)
        for p in paths:
            audit_log.log("rekordbox", p, "aus Sammlung entfernt")
        self._json({"ok": True, **result, "paths": paths})

    def _post_rekordbox_sync(self) -> None:
        """Voller Abgleich gegen Rekordbox' Sammlung -- ein Fehlschlag darf
        die bestehenden Haken nicht loeschen, der letzte bekannte Stand
        bleibt stehen. "kept" = IDs, die ein Massenverlust stehen liess;
        "confirmed_loss" = genau diese Zahl hat der Nutzer bestaetigt."""
        try:
            confirmed = int(json.loads(self._body(1_000) or b"{}").get("confirmed_loss") or 0)
        except (ValueError, TypeError, AttributeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        try:
            present = rekordbox_mod.collection_ids()
        except Exception as exc:                     # noqa: BLE001
            self._fail(str(exc), 500)
            return
        with self.lock:
            conn = db_mod.connect(cfgmod.load())
            try:
                matched = db_mod.sync_rekordbox_presence(conn, present, confirmed)
                kept = db_mod.rekordbox_kept_ids(conn, present)
                total = conn.execute("SELECT COUNT(*) FROM files").fetchone()[0]
            finally:
                conn.close()
        self._json({"ok": True, "matched": matched, "checked": total, "kept": kept})

    def _post_rekordbox_import(self) -> None:
        """Rekordbox' Beatgrid, Phrasen und Cues festhalten, gestueckelt (der Client ruft
        mit wachsendem offset, je Track rund 50 ms). Vorhandenes bleibt: gefuellt wird nur,
        was noch leer ist, Abweichungen werden nur vermerkt (_rb_snapshot_sync()).
        Rekordbox lesen laeuft ausserhalb von self.lock."""
        try:
            payload = json.loads(self._body(10_000).decode("utf-8"))
            offset = max(0, int(payload.get("offset") or 0))
            limit = max(1, min(500, int(payload.get("limit") or 100)))
        except (ValueError, TypeError, AttributeError, OverflowError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        cfg = cfgmod.load()
        conn = db_mod.connect(cfg)
        try:
            paths = sorted(db_mod.rekordbox_paths(conn))
            todo = [(p, db_mod.get_rb_snapshot(conn, p)) for p in paths[offset:offset + limit]]
        finally:
            conn.close()
        imported, changed, updates, follow = 0, 0, [], []
        for path, snap in todo:
            rb_stamp, anlz_time = rekordbox_mod.track_stamp_info(path)
            stamp = _rb_stamp(rb_stamp)
            # Gemeldete Abweichungen an Grid/Phrasen werden auch bei gleichem Stempel neu
            # geprueft: eine reine Neurundung durch Rekordbox (_rb_reround_settle()) loest
            # sich so auch bei Tracks, die schon vorher so markiert waren.
            same = bool(snap) and _rb_stamp_same(snap["stamp"], rb_stamp, anlz_time)
            recheck = same and any(f in gridstore.REROUND_FIELDS for f in snap["changed"])
            if stamp is None or (same and not recheck):
                changed += bool(snap and snap["changed"])
                if same and snap["stamp"] != stamp:
                    # Stempel frueherer Fassung, Rekordbox unveraendert: nur umschreiben.
                    updates.append((path, {**snap, "stamp": stamp}))
                continue
            state = rekordbox_mod.track_state(path)
            if not state["available"] or not state["present"]:
                changed += bool(snap and snap["changed"])
                continue
            reread = _rb_snapshot_reread(snap, state, rb_stamp)
            if reread is not None:
                # Nur die Lesart ist neu: still nachziehen, auch eine fruehere Uebernahme.
                changed += bool(reread["changed"])
                updates.append((path, reread))
                follow.append((path, state, rb_stamp))
                continue
            before = {f: snap[f] is not None for f in db_mod.DJ_TRACK_FIELDS} if snap else {}
            out = _rb_snapshot_sync(snap, state)
            out["stamp"] = stamp
            imported += any(out[f] is not None and not before.get(f) for f in db_mod.DJ_TRACK_FIELDS)
            changed += bool(out["changed"])
            updates.append((path, out))
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                # Abgleich-Stand bearbeiteter Tracks folgt der neuen Lesart -- VOR dem
                # Speichern der Snapshots, deren alte Fassung ist die Bruecke.
                for path, state, rb_stamp in follow:
                    base, old = db_mod.get_dj_base(conn, path), db_mod.get_rb_snapshot(conn, path)
                    moved = _phrases_follow_reread(conn, path, old, state)
                    if _base_follow_reread(base, old, state, rb_stamp) or moved:
                        db_mod.save_dj_track(conn, path, moved, base, auto_lock=False)
                for path, out in updates:
                    db_mod.save_rb_snapshot(conn, path, out)
            finally:
                conn.close()
        # Fruehere Uebernahmen dieser Tracks folgen der neuen Lesart -- im Hintergrundlauf
        # nach dem Abgleich (je Track eine Dekodierung), nicht hier.
        GRID_SEED.refresh_later(p for p, out in updates if out.get("reread_grid"))
        self._json({"ok": True, "total": len(paths), "next": offset + len(todo),
                    "imported": imported, "changed": changed})

    def _post_rekordbox_tags_sync(self) -> None:
        """Abgleich-Schalter "Metadaten nach Rekordbox": startet TAGS_SYNC (siehe
        _RekordboxTagsSync), der Client fragt den Stand ueber
        /api/rekordbox-tags-sync/status ab. Laeuft Rekordbox, sofort 409 statt
        eines Laufs, der beim ersten Track aufgibt."""
        try:
            rekordbox_mod._check_writable()
        except rekordbox_mod.RekordboxRunning as exc:
            self._json({"ok": False, "error": str(exc), "sticky": True}, 409)
            return
        started = TAGS_SYNC.start(cfgmod.load(), self._rekordbox_lock)
        self._json({"ok": True, "started": started, **TAGS_SYNC.status()})

    _pending_lock = threading.Lock()

    def _post_rekordbox_pending_apply(self) -> None:
        """_apply_rekordbox_pending() mit einer Sicherung fuer alles. Nie zweimal zugleich
        (zweites Fenster, Doppelklick): beide arbeiteten dieselbe Liste ab und legten
        Tracks doppelt an."""
        if not self._pending_lock.acquire(blocking=False):
            self._fail("Die vorgemerkten Änderungen werden gerade schon übertragen.", 409)
            return
        try:
            with rekordbox_mod.shared_session():
                self._apply_rekordbox_pending()
        finally:
            self._pending_lock.release()

    def _apply_rekordbox_pending(self) -> None:
        """Schreibt alle vorgemerkten Aenderungen in EINEM Durchlauf nach
        master.db: Tag-Aenderungen (siehe _rename_tag_value()) und freigegebene
        Stems (siehe _post_stems_approve()) -- ein Oeffnen, ein Backup, ein
        Commit je Art. Rekordbox laeuft -> sticky-Fehler, die Vormerkungen
        bleiben erhalten. Bearbeitete Pfade (auch 'nicht gefunden') werden
        abgeraeumt, nur Einzelfehler bleiben stehen."""
        cfg = cfgmod.load()
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                pending_items = db_mod.rekordbox_pending_list(conn)
                paths = [i["path"] for i in pending_items]
                metadata = {p: db_mod.row_for_path(conn, p) for p in paths}
                pending_ids = db_mod.rekordbox_content_ids(conn, paths)
                for i in pending_items:
                    i["content_id"] = pending_ids.get(i["path"])
                stem_items = db_mod.rekordbox_stem_pending_list(conn)
                stem_meta = {i["path"]: db_mod.row_for_path(conn, i["path"])
                             for i in stem_items}
                remove_paths = db_mod.rekordbox_remove_pending_list(conn)
                replace_items = db_mod.rekordbox_replace_pending_list(conn)
            finally:
                conn.close()
        metadata = {k: v for k, v in metadata.items() if v is not None}
        # Vorgemerktes Ersetzen (Formatwechsel bei laufendem Rekordbox).
        replaced_result = None
        if replace_items:
            if rekordbox_mod.is_running() or rekordbox_mod.agent_running():
                self._json({"ok": False, "error": "Rekordbox läuft – bitte schließen.",
                            "sticky": True}, 500)
                return
            replaced_result = _rekordbox_replace(cfg, replace_items)
        so_far = f" Schon übertragen: {len(replaced_result['replaced'])}." \
            if replaced_result and replaced_result["replaced"] else ""
        # Vorgemerktes Entfernen (Papierkorb bei laufendem Rekordbox). Liegt die
        # Datei wieder da, wurde sie zurueckgeholt: dann bleibt der Track.
        removed: list[str] = []
        if remove_paths:
            gone = [p for p in remove_paths if not os.path.lexists(p)]
            try:
                ids = rekordbox_mod.resolve_content_ids(gone) if gone else {}
                if ids:
                    with self._rekordbox_lock:
                        rekordbox_mod.remove_from_collection(list(ids.values()))
                    removed = list(ids)
            except rekordbox_mod.RekordboxRunning as exc:
                self._json({"ok": False, "error": f"{exc}{so_far}", "sticky": True}, 500)
                return
            except Exception as exc:                      # noqa: BLE001
                self._fail(f"{exc}{so_far}", 500)
                return
            if removed:
                so_far += f" Aus der Sammlung entfernt: {len(removed)}."
            for p in removed:
                wavedetail_mod.forget(p)
                audit_log.log("rekordbox", p, "aus Sammlung entfernt (vorgemerkt)")
            with self.lock:
                conn = db_mod.connect(cfg)
                try:
                    db_mod.rekordbox_remove_pending_clear(conn, remove_paths)
                finally:
                    conn.close()
        if not paths and not stem_items:
            with self.lock:
                conn = db_mod.connect(cfg)
                try:
                    remaining = (db_mod.rekordbox_pending_count(conn)
                                 + db_mod.rekordbox_stem_pending_count(conn))
                finally:
                    conn.close()
            self._json({"ok": True, "updated": [], "not_found": [], "errors": {},
                        "pending": remaining, "stems_added": [], "removed": removed,
                        "replace": replaced_result})
            return
        result = {"updated": [], "not_found": [], "errors": {}}
        stem_result = {"added": [], "skipped": [], "errors": {}, "grid": {}}
        try:
            with self._rekordbox_lock:
                if paths:
                    result = rekordbox_mod.update_relocated_tracks(
                        pending_items, metadata)
                if stem_items:
                    # Stems ohne DB-Zeile (Datei inzwischen weg) gibt es nicht
                    # mehr -- sie wandern ohne Eintrag aus der Warteschlange.
                    todo = [i for i in stem_items
                            if stem_meta.get(i["path"]) is not None
                            and os.path.isfile(i["path"])]
                    for i in todo:
                        i["kind"] = stemjob_mod.guess_kind(stem_meta.get(i["path"]), cfg)
                    if todo:
                        stem_mytags = _mytag_items(cfg, [i["path"] for i in todo])
                        stem_result = rekordbox_mod.add_stems(
                            todo, {k: v for k, v in stem_meta.items() if v is not None},
                            cues=(cfg.get("stems_rekordbox") or "cues") == "cues",
                            mytags=stem_mytags)
                        _mytag_set_base(cfg, {p: stem_mytags[p]["names"]
                                              for p in stem_result.get("mytags_ok") or [] if p in stem_mytags})
        except rekordbox_mod.RekordboxRunning as exc:
            self._json({"ok": False, "error": f"{exc}{so_far}", "sticky": True}, 500)
            return
        except Exception as exc:                      # noqa: BLE001
            self._fail(f"{exc}{so_far}", 500)
            return
        # Auch 'nicht gefunden' und 'doppelt' gelten als erledigt -- sie stehen
        # danach im Protokoll und tauchen unter "Pfade korrigieren" wieder auf
        # (Rekordbox fuehrt die alte Zeile weiter als fehlend).
        done = (list(result["updated"]) + list(result["not_found"])
                + [d["path"] for d in result.get("duplicates") or []])
        _note_relocate_result(cfg, result, "ueber Abgleich (vorgemerkt)")
        stems_done = (list(stem_result["added"]) + list(stem_result["skipped"])
                      + [i["path"] for i in stem_items
                         if stem_meta.get(i["path"]) is None
                         or not (os.path.isfile(i["path"]) or _drive_missing(i["path"]))])
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                db_mod.rekordbox_pending_clear(conn, done)
                db_mod.rekordbox_stem_pending_clear(conn, stems_done)
                if stem_result["added"]:
                    db_mod.mark_rekordbox_present(conn, list(stem_result["added"]),
                                                  stem_result.get("content_ids"))
                remaining = (db_mod.rekordbox_pending_count(conn)
                             + db_mod.rekordbox_stem_pending_count(conn))
            finally:
                conn.close()
        for p in stem_result["added"]:
            audit_log.log("rekordbox-stem", p, "ueber Abgleich (vorgemerkt)")
        self._json({"ok": True, **result, "pending": remaining, "removed": removed,
                    "replace": replaced_result,
                    "stems_added": stem_result["added"],
                    "stems_errors": stem_result["errors"],
                    "stems_grid": stem_result["grid"]})

    def _post_rekordbox_scan(self) -> None:
        """Erster Schritt der Pfad-Korrektur: findet DjmdContent-Zeilen, deren
        Datei fehlt, und ordnet sie einem heutigen Pfad zu. Schreibt nichts --
        siehe _post_rekordbox_fix_paths() fuer den zweiten, vom Nutzer
        bestaetigten Schritt.

        Zuordnung in dieser Reihenfolge (die ersten beiden sind sicher, der
        dritte eine Schaetzung):
          1. ContentID: TrackTab merkt sich zu jedem Pfad die Rekordbox-ID
             (Tabelle 'rekordbox', wandert mit move_path()) -- zeigt sie auf die
             tote Zeile, ist der heutige Pfad unserer.
          2. Protokoll: die "verschoben"-Eintraege (audit_log.move_chain())
             fuehren vom in Rekordbox stehenden Pfad zum heutigen.
          3. Merkmale (scanner.find_moved_among(loose=True)) gegen 'files'.
        Fuehrt Rekordbox den gefundenen Pfad schon unter einer anderen lebenden
        Zeile, ist es ein Doppelter ('duplicates', zusammenfuehren statt
        umschreiben). Alles Uebrige kommt als 'missing' zurueck -- frueher fiel
        es stillschweigend weg, und TrackTab zeigte "nichts offen", waehrend
        Rekordbox Dutzende fehlende Dateien meldete."""
        try:
            stale = rekordbox_mod.stale_content_entries()
            live = rekordbox_mod.collection_ids() if stale else {}
        except Exception as exc:                     # noqa: BLE001
            self._fail(str(exc), 500)
            return
        if not stale:
            self._json({"ok": True, "moved": [], "ambiguous": [], "duplicates": [],
                        "missing": [], "checked": 0})
            return
        live_by_key = {db_mod.path_norm_key(p): cid for p, cid in live.items()}

        def base(e):
            return {"id": e["id"], "old_path": e["path"], "artist": e["artist"],
                    "title": e["title"]}

        cfg = cfgmod.load()
        conn = db_mod.connect(cfg)
        try:
            id_paths = {str(cid): p for p, cid in db_mod.rekordbox_content_ids(conn).items()}
            candidates, own_gone, own_dur = [], set(), {}
            for r in conn.execute("SELECT path, size, duration_s, artist, title FROM files"):
                own_dur[db_mod.path_norm_key(r["path"])] = float(r["duration_s"] or 0)
                if os.path.isfile(r["path"]):
                    candidates.append(dict(r))
                else:
                    own_gone.add(db_mod.path_norm_key(r["path"]))
        finally:
            conn.close()
        chain = audit_log.move_chain(cfg)

        def ext(p):
            return os.path.splitext(p)[1].lower()

        def same_length(e, target):
            """Rekordbox' Length (ganze Sekunden) gegen unsere Dauer. Unbekannt = nein."""
            want, have = float(e["duration_s"] or 0), own_dur.get(db_mod.path_norm_key(target), 0.0)
            return want > 0 and have > 0 and abs(have - want) <= 2.0

        def sure(e, target, via):
            """'via' nur, wenn das Ziel dieselbe Endung hat -- ein Formatwechsel ist keine
            Verschiebung (Rekordbox' Analyse haengt am Encoding, siehe
            scanner.find_moved_among()), er kommt als 'format' und unangehakt."""
            return via if ext(target) == ext(e["path"]) else "format"

        found: dict[str, tuple[str, str]] = {}      # alter Pfad -> (neuer Pfad, Weg)
        ambiguous: list[dict] = []
        rest = []
        for e in stale:
            if e.get("case_fix"):
                found[e["path"]] = (e["case_fix"], "case")
                continue
            target = id_paths.get(str(e["id"]))
            if target and os.path.isfile(target) and db_mod.path_norm_key(target) != db_mod.path_norm_key(e["path"]):
                found[e["path"]] = (target, sure(e, target, "id"))
                continue
            # Protokoll: die Kette haengt nur am Pfad. Liegt spaeter eine andere Datei
            # unter demselben Namen und wandert weiter, fuehrt sie zu DIESER -- deshalb
            # nur mit passender Laenge als sicher, sonst entscheidet der Merkmalsvergleich.
            target = audit_log.resolve_move(chain, e["path"])
            if db_mod.path_norm_key(target) != db_mod.path_norm_key(e["path"]) \
                    and os.path.isfile(target) and same_length(e, target):
                found[e["path"]] = (target, sure(e, target, "log"))
                continue
            rest.append(e)
        checked = 0
        if rest:
            taken = {db_mod.path_norm_key(t) for t, _ in found.values()}
            pool = [c for c in candidates if db_mod.path_norm_key(c["path"]) not in taken]
            fuzzy = scanner.find_moved_among(rest, pool, loose=True)
            checked = fuzzy["checked"]
            for e in rest:
                if e["path"] in fuzzy["matches"]:
                    found[e["path"]] = (fuzzy["matches"][e["path"]], "match")
                elif e["path"] in fuzzy["ambiguous"]:
                    ambiguous.append({**base(e), "candidates": fuzzy["ambiguous"][e["path"]]})

        moved, duplicates, missing = [], [], []
        claimed: dict[str, str] = {}               # Zielpfad -> erste tote Zeile
        amb_paths = {a["old_path"] for a in ambiguous}
        for e in stale:
            if e["path"] in amb_paths:
                continue
            if e["path"] not in found:
                # Steht der Pfad bei TrackTab selbst als "Datei fehlt", kennt auch
                # TrackTab den neuen Ort noch nicht: erst Auto-Relocate, das zieht
                # Rekordbox danach ueber die ContentID mit.
                missing.append({**base(e), "tracktab_gone": db_mod.path_norm_key(e["path"]) in own_gone})
                continue
            target, via = found[e["path"]]
            key = db_mod.path_norm_key(target)
            live_id = live_by_key.get(key)
            if live_id and str(live_id) != str(e["id"]):
                duplicates.append({**base(e), "new_path": target, "live_id": str(live_id), "via": via})
            elif key in claimed:
                # Zwei tote Zeilen fuer dieselbe Datei: nicht raten.
                ambiguous.append({**base(e), "candidates": [target]})
            else:
                claimed[key] = e["path"]
                moved.append({**base(e), "new_path": target, "via": via})
        self._json({"ok": True, "moved": moved, "ambiguous": ambiguous,
                    "duplicates": duplicates, "missing": missing, "checked": checked})

    def _post_rekordbox_fix_preview(self) -> None:
        """Daten fuer die Wellen-Vorschau im Abgleich-Popup: Cues/Laenge der toten
        Rekordbox-Zeilen ('ids') und der lebenden Zeilen zu den Kandidaten
        ('paths'), dazu je Kandidat unsere Dauer/Bitrate. Nur Pfade mit
        files-Zeile -- die Wellenform holt der Client ueber /api/waveform.
        Schreibt nichts, kein Lock (Rekordbox nur lesend ueber den Cache)."""
        try:
            raw = json.loads(self._body(1_000_000).decode("utf-8") or "{}")
            ids = [str(i) for i in raw.get("ids") or []][:200]
            paths = [str(p) for p in raw.get("paths") or []][:400]
        except (ValueError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        files: dict[str, dict] = {}
        conn = db_mod.connect(cfgmod.load())
        try:
            for p in paths:
                row = db_mod.row_for_path(conn, p)
                if row is not None:
                    files[p] = {"duration_s": float(row["duration_s"] or 0),
                                "kbps": int(row["declared_kbps"] or 0),
                                "size": int(row["size"] or 0)}
        finally:
            conn.close()
        try:
            rb = rekordbox_mod.fix_preview(ids, list(files))
        except Exception as exc:                     # noqa: BLE001
            self._json({"ok": True, "stale": {}, "live": {}, "files": files,
                        "error": str(exc) or exc.__class__.__name__})
            return
        self._json({"ok": True, **rb, "files": files})

    def _post_rekordbox_fix_paths(self) -> None:
        """Zweiter Schritt: schreibt die im Popup bestaetigten Aenderungen nach
        master.db -- Eintraege ohne Datei entfernen, Doppelte zusammenfuehren,
        Pfade korrigieren (ueber dieselbe rekordbox.update_relocated_tracks(),
        die auch _post_relink() fuer verschobene Music.app-Dateien nutzt).

        Alles in EINER backup_session (eine Sicherung je Nutzeraktion). Scheitert
        ein spaeterer Schritt, bleibt das schon Geschriebene geschrieben -- die
        Antwort nennt es trotzdem ('removed'/'merged'), damit der Client nicht
        "nichts passiert" meldet."""
        try:
            raw = json.loads(self._body(1_000_000).decode("utf-8") or "{}")
            moves = [{"path": str(f["new_path"]), "prior_path": str(f["old_path"]),
                      "content_id": str(f.get("id") or "") or None}
                     for f in raw.get("fixes") or []]
            merges = [{"stale_id": str(m["stale_id"]), "live_id": str(m["live_id"]),
                       "path": str(m.get("path") or ""),
                       "keep_cues": "stale" if m.get("keep_cues") == "stale" else "live"}
                      for m in raw.get("merges") or []]
            # "Ohne Datei" -> aus der Sammlung entfernen (nur ausdruecklich angehakte).
            removes = [str(i) for i in raw.get("removes") or [] if str(i)]
            session = str(raw.get("rb_session") or "") or uuid.uuid4().hex
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        done = {"updated": [], "not_found": [], "errors": {}, "merged": [], "removed": []}
        # Der Pfad geht nach master.db: nur Dateien, die es gibt und die TrackTab kennt.
        done["not_found"] += [m["prior_path"] for m in moves if self._known_file(m["path"]) is None
                              or not os.path.isfile(m["path"])]
        moves = [m for m in moves if m["prior_path"] not in done["not_found"]]
        done["not_found"] += [m["path"] for m in merges if m["path"] and self._known_file(m["path"]) is None]
        merges = [m for m in merges if not m["path"] or m["path"] not in done["not_found"]]
        if not moves and not merges and not removes:
            self._json({"ok": True, **done})
            return
        cfg = cfgmod.load()
        try:
            with rekordbox_mod.backup_session(session):
                self._rekordbox_fix_run(cfg, moves, merges, removes, done)
        except rekordbox_mod.RekordboxRunning as exc:
            self._json({"ok": False, "error": str(exc), "sticky": True, **done}, 500)
            return
        except Exception as exc:                          # noqa: BLE001
            errlog.log("rekordbox-fix-paths", exc)
            self._json({"ok": False, "error": str(exc), **done}, 500)
            return
        self._json({"ok": True, **done})

    def _rekordbox_fix_run(self, cfg: dict, moves: list, merges: list, removes: list,
                           done: dict) -> None:
        """Die drei Schreibschritte von _post_rekordbox_fix_paths(); traegt jedes
        Ergebnis sofort in 'done' ein (Teilerfolg bei einer Ausnahme)."""
        if removes:
            with self._rekordbox_lock:
                rres = rekordbox_mod.remove_from_collection(removes, missing_only=True)
            done["not_found"] += rres.get("skipped") or []
            gone = {str(item["content_id"]): item.get("path") or "" for item in rres.get("removed") or []}
            done["removed"] = list(gone)
            for cid, path in gone.items():
                audit_log.log("rekordbox-entfernt", path,
                              f"Eintrag {cid} ohne Datei ueber Abgleich-Popup")
            self._forget_removed_rekordbox_ids(cfg, gone)
        if merges:
            self._merge_cue_shifts(merges, done)
            with self._rekordbox_lock:
                mres = rekordbox_mod.merge_duplicate_contents(merges)
            merged = mres["merged"]
            done["merged"] = merged
            done["not_found"] += mres.get("skipped") or []
            by_stale = {m["stale_id"]: m for m in merges}
            keep = {by_stale[s]["path"]: by_stale[s]["live_id"] for s in merged if by_stale[s]["path"]}
            if keep:
                with self.lock:
                    conn = db_mod.connect(cfg)
                    try:
                        db_mod.mark_rekordbox_present(conn, list(keep), keep)
                    finally:
                        conn.close()
            taken = set(mres.get("cues_taken") or [])
            for s_id in merged:
                audit_log.log("rekordbox-zusammengefuehrt", by_stale[s_id]["path"],
                              f"tote Zeile {s_id} in {by_stale[s_id]['live_id']}"
                              + (", Cues der toten Zeile uebernommen" if s_id in taken else ""))
        if not moves:
            return
        conn = db_mod.connect(cfg)
        try:
            metadata = {m["path"]: db_mod.row_for_path(conn, m["path"]) for m in moves}
            metadata = {k: v for k, v in metadata.items() if v is not None}
        finally:
            conn.close()
        # Lief bisher ohne jeden Lock -- zwei Rekordbox-Schreibzugriffe
        # konnten sich ueberholen (siehe _rekordbox_lock).
        with self._rekordbox_lock:
            result = rekordbox_mod.update_relocated_tracks(moves, metadata)
        _note_relocate_result(cfg, result, "ueber Abgleich-Popup")
        done["not_found"] += result.pop("not_found", None) or []
        done.update(result)

    @staticmethod
    def _merge_cue_shifts(merges: list, done: dict) -> None:
        """Cues der toten Zeile uebernehmen ("keep_cues": "stale") nur auf der Zeitachse
        der lebenden: Rekordbox' Versatz haengt an der Datei (MP3 je nach Kopf, auch bei
        gleicher Endung). Beide Versaetze werden an ihrer PWV3 gegen dieselbe Dekodierung
        der lebenden Datei gemessen (rekordbox.content_lead(), wie _rekordbox_replace_plan());
        die Verschiebung steht danach in "cue_shift_s". Nicht messbar (Datei fehlt, nicht
        derselbe Ton) -> Cues der lebenden Zeile bleiben, Pfad in done["cues_kept"].
        Dekodiert ohne Lock, vor dem Schreiben."""
        for m in merges:
            if m.get("keep_cues") != "stale":
                continue
            shift = None
            path = m.get("path") or ""
            try:
                if path and os.path.isfile(path):
                    mono, sr, _depth = anlzwrite_mod._decode(path)
                    stale = rekordbox_mod.content_lead(m["stale_id"], mono, sr)
                    live = rekordbox_mod.content_lead(m["live_id"], mono, sr)
                    if stale is not None and live is not None:
                        shift = (live - stale) / sr
            except Exception as exc:                  # noqa: BLE001
                errlog.log("rekordbox-merge-cues", exc)
            if shift is None:
                m["keep_cues"] = "live"
                done.setdefault("cues_kept", []).append(path)
            else:
                m["cue_shift_s"] = shift

    def _forget_removed_rekordbox_ids(self, cfg: dict, gone: dict[str, str]) -> None:
        """Nach dem Entfernen aus der Sammlung TrackTabs Stand zu diesen Eintraegen
        abraeumen (Praesenz, gemerkte ID, Warteschlangen, rb_snapshot), sonst zeigt
        die Oberflaeche sie weiter als "in Rekordbox" und Auto-Relocate sucht ueber
        eine tote ID. Betroffen sind Pfade, deren gemerkte ID entfernt wurde, und
        der alte Rekordbox-Pfad selbst, wenn fuer ihn keine ANDERE ID gemerkt ist."""
        if not gone:
            return
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                ids = db_mod.rekordbox_content_ids(conn)
                paths = {p for p, cid in ids.items() if str(cid) in gone}
                for path in gone.values():
                    if path and str(ids.get(path) or "") in ("", *gone):
                        paths.add(path)
                if paths:
                    db_mod.forget_rekordbox_tracks(conn, sorted(paths))
            finally:
                conn.close()

    def _post_music_added_sync(self) -> None:
        """Voller Abgleich gegen Music.app -- wie _post_rekordbox_sync darf
        ein Fehlschlag den zuletzt bekannten Stand nicht loeschen. Liest ueber
        die Sammelabfrage MUSIC_INDEX (media.music_file_tracks(), ~22 s an
        ~11.000 Tracks) statt frueher eines Apple Events je Track
        (Minuten). reuse_index: der Client hat direkt davor geprueft und
        aufgeraeumt (/api/music-check, /api/music-cleanup) -- der Index ist dann
        frisch und wird nicht ein zweites Mal gelesen."""
        if not self._require_music(cfgmod.load()):
            return
        try:
            payload = json.loads(self._body(10_000).decode("utf-8") or "{}")
        except ValueError:
            payload = {}
        try:
            tracks = MUSIC_INDEX.get(max_age=120 if payload.get("reuse_index") else 0)
            refresh = _music_refresh_paths(cfgmod.load(),
                                           relocate=not payload.get("reuse_index"))
        except Exception as exc:                     # noqa: BLE001
            self._fail(str(exc), 500)
            return
        if refresh["relinked"]:
            # Umbenannte Dateien stehen jetzt unter neuem Pfad -- die Daten von
            # Music.app passen erst dazu, wenn der Index sie so kennt (tut er).
            self._rebuild(cfgmod.load())
        # Mehrere Eintraege derselben Datei: das frueheste Datum gilt.
        dates: dict[str, float] = {}
        for t in tracks:
            if t["path"] and t["added"] > 0:
                p = t["path"]
                dates[p] = min(dates.get(p, t["added"]), t["added"])
        with self.lock:
            conn = db_mod.connect(cfgmod.load())
            try:
                matched = db_mod.sync_music_added(conn, dates)
                total = conn.execute("SELECT COUNT(*) FROM files").fetchone()[0]
            finally:
                conn.close()
        self._json({"ok": True, "matched": matched, "checked": total, "refresh": refresh})

    def _post_music_refresh_paths(self) -> None:
        """Schritt vor dem Rekordbox-Abgleich: Music.app-Bibliothek frisch lesen
        (loest das Umsortieren geaenderter Dateien aus) und alle dabei bzw. vorher
        umbenannten Dateien nachziehen (_music_refresh_paths()), damit Rekordbox
        die richtigen Pfade bekommt bzw. sie vorgemerkt werden."""
        cfg = cfgmod.load()
        if not self._require_music(cfg):
            return
        try:
            tracks = MUSIC_INDEX.get(max_age=0)
            refresh = _music_refresh_paths(cfg)
        except Exception as exc:                     # noqa: BLE001
            self._fail(str(exc), 500)
            return
        if refresh["relinked"]:
            self._rebuild(cfg)
        self._json({"ok": True, "checked": len(tracks), **refresh})

    _music_cleanup_lock = threading.Lock()

    @staticmethod
    def _music_entry(t: dict, playlists: dict[str, list[str]] | None = None) -> dict:
        out = {"pid": t["pid"], "name": t["name"], "artist": t["artist"],
               "added": t["added"], "plays": t["plays"]}
        if playlists is not None:
            out["playlists"] = playlists.get(t["pid"], [])
        return out

    @staticmethod
    def _music_dup_groups(tracks: list[dict]) -> list[list[dict]]:
        groups: dict[str, list[dict]] = {}
        for t in tracks:
            if t["path"] and not _music_on_dup_copy(t["path"]):
                groups.setdefault(db_mod.path_norm_key(t["path"]), []).append(t)
        return [g for g in groups.values() if len(g) > 1]

    def _post_music_check(self) -> None:
        """
        "Music.app abgleichen" mit Schaltern: findet Eintraege ohne Datei
        (Ausrufezeichen in Music.app; auch Reste eines abgebrochenen Entfernens,
        _music_on_dup_copy()) und Eintraege, die zu zweit oder mehr auf
        DIESELBE Datei zeigen. Aendert nichts -- die Vorschau entscheidet, was
        /api/music-cleanup entfernt.

        Duplikate: behalten wird je Datei der Eintrag mit den meisten Playlisten,
        dann den meisten Wiedergaben, dann der aelteste. Ein anderer Eintrag, der
        in einer Playlist steht, in der der behaltene fehlt, ist 'blocked' --
        Entfernen nimmt einen Bibliothekseintrag auch aus allen Playlisten.
        """
        cfg = cfgmod.load()
        if not self._require_music(cfg):
            return
        try:
            raw = json.loads(self._body(10_000).decode("utf-8") or "{}")
            want_dead, want_dups = bool(raw.get("dead")), bool(raw.get("dups"))
        except (ValueError, TypeError, AttributeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        try:
            tracks = MUSIC_INDEX.get(max_age=0)
            _music_dup_sweep(tracks)
            refresh = _music_refresh_paths(cfg)
            if refresh["relinked"]:
                self._rebuild(cfg)
            dead = [self._music_entry(t) for t in tracks
                    if not t["path"] or _music_on_dup_copy(t["path"])] if want_dead else []
            dups: list[dict] = []
            if want_dups:
                groups = self._music_dup_groups(tracks)
                playlists = media.music_playlists_of([t["pid"] for g in groups for t in g])
                for g in groups:
                    g = sorted(g, key=lambda t: (-len(playlists.get(t["pid"], [])),
                                                 -t["plays"], t["added"] or float("inf")))
                    keep, rest = g[0], g[1:]
                    kept_lists = set(playlists.get(keep["pid"], []))
                    remove = []
                    for t in rest:
                        e = self._music_entry(t, playlists)
                        e["blocked"] = sorted(set(e["playlists"]) - kept_lists)
                        remove.append(e)
                    dups.append({"path": keep["path"], "keep": self._music_entry(keep, playlists),
                                 "remove": remove})
        except Exception as exc:                     # noqa: BLE001
            self._fail(str(exc), 500)
            return
        self._json({"ok": True, "dead": dead, "dups": dups, "checked": len(tracks),
                    "refresh": refresh})

    def _post_music_cleanup(self) -> None:
        """
        Entfernt die in der Vorschau angehakten Eintraege aus Music.app
        ({"dead": [pid], "dups": [pid]}). Jede ID wird gegen den Index von
        /api/music-check erneut geprueft: 'dead' nur ohne Datei, 'dups' nur,
        wenn ein anderer, NICHT mit entfernter Eintrag dieselbe Datei behaelt.

        Duplikate nur ueber _music_drop_duplicates(): beim Entfernen eines Eintrags mit
        Datei im Medienordner fragt Music.app nach und legt sie danach in den Papierkorb
        -- auch die, auf die der verbleibende Eintrag zeigt. Kein Lock: nur
        Music.app und Dateien, keine Datenbank.
        """
        cfg = cfgmod.load()
        if not self._require_music(cfg):
            return
        try:
            raw = json.loads(self._body(1_000_000).decode("utf-8") or "{}")
            want_dead = {str(p) for p in raw.get("dead") or []}
            want_dups = {str(p) for p in raw.get("dups") or []}
        except (ValueError, TypeError, AttributeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        if not self._music_cleanup_lock.acquire(blocking=False):
            self._fail("Ein Music.app-Abgleich läuft bereits.", 409)
            return
        try:
            tracks = MUSIC_INDEX.get()
            by_pid = {t["pid"]: t for t in tracks}
            dead = [p for p in want_dead if p in by_pid
                    and (not by_pid[p]["path"] or _music_on_dup_copy(by_pid[p]["path"]))]
            errors: list[str] = []
            waiting = False
            try:
                removed_dead, _ = media.music_delete_tracks(dead)
            except media.MusicNotAnswering as exc:
                removed_dead, waiting = exc.removed, True
                errors.append(str(exc))
            MUSIC_INDEX.drop(removed_dead)
            for pid in removed_dead:
                t = by_pid[pid]
                audit_log.log("music-karteileiche", f"{t['artist']} - {t['name']}", pid)

            removed_dups: list[str] = []
            for group in self._music_dup_groups(tracks):
                drop = [t for t in group if t["pid"] in want_dups]
                keep = [t for t in group if t["pid"] not in want_dups]
                if waiting:
                    break                       # jeder weitere Aufruf haengt auch
                if not drop or not keep:
                    continue                    # nie alle Eintraege einer Datei
                path = keep[0]["path"]
                try:
                    removed_dups += self._music_drop_duplicates(cfg, path, keep[0], drop)
                except Exception as exc:            # noqa: BLE001
                    gone = getattr(exc, "removed", [])
                    removed_dups += gone
                    for pid in gone:
                        audit_log.log("music-duplikat", path, pid)
                    waiting = isinstance(exc, (media.MusicNotAnswering, subprocess.TimeoutExpired))
                    errors.append(f"{Path(path).name}: {media.MusicNotAnswering() if waiting else exc}")
                    errlog.log("music-cleanup", exc)
                    if waiting:
                        MUSIC_INDEX.invalidate()
        finally:
            self._music_cleanup_lock.release()
        self._json({"ok": True, "removed_dead": len(removed_dead),
                    "removed_dups": len(removed_dups), "errors": errors})

    def _music_drop_duplicates(self, cfg: dict, path: str, keep: dict, drop: list[dict]) -> list[str]:
        """Doppelte Eintraege einer Datei entfernen, Datei und behaltenen Eintrag
        dabei erhalten (siehe _post_music_cleanup())."""
        if not os.path.isfile(path):
            raise RuntimeError("Datei nicht gefunden")
        removed = _music_delete_keeping([t["pid"] for t in drop], path)
        for pid in removed:
            audit_log.log("music-duplikat", path, pid)

        def stays() -> bool:
            at = media.music_track_location(keep["pid"])
            return bool(at) and db_mod.path_norm_key(at) == db_mod.path_norm_key(path)

        if not stays():
            media.music_set_location(keep["pid"], path)
            if not stays():
                raise RuntimeError("Der behaltene Eintrag zeigt nicht mehr auf die Datei")
        return removed

    def _post_pick_folder(self) -> None:
        """Nativer Ordnerauswahl-Dialog (mehrfach) fuer die Bibliotheksordner."""
        try:
            chosen = media.choose_folders("Bibliotheksordner wählen")
        except Exception as exc:                     # noqa: BLE001
            self._fail(str(exc), 500)
            return
        self._json({"ok": True, "paths": chosen or []})

    def _post_pick_daw_template(self) -> None:
        """Nativer Dateiauswahl-Dialog fuer die Ableton-Vorlage in den Einstellungen."""
        try:
            chosen = media.choose_single_file("Ableton-Vorlage (.als) wählen")
        except Exception as exc:                     # noqa: BLE001
            self._fail(str(exc), 500)
            return
        self._json({"ok": True, "path": chosen})

    def _post_backup_create(self) -> None:
        """
        Manuelles Backup -- Speicherort per nativem 'Speichern unter'-Dialog,
        zaehlt bewusst nicht zur automatischen Rotation in backup/.
        """
        cfg = cfgmod.load()
        # Nicht "quality-...": so heissen die automatischen, die nach und nach geloescht werden.
        default_name = time.strftime("TrackTab-Backup-%Y%m%d-%H%M%S.db")
        try:
            dest = media.choose_save_path("Backup speichern unter", default_name,
                                           str(backup_mod.backup_dir(cfg)))
        except Exception as exc:                     # noqa: BLE001
            self._fail(str(exc), 500)
            return
        if dest is None:
            self._json({"ok": True, "cancelled": True})
            return
        try:
            with fullbackup.no_quit("backup"), self.lock:
                path = backup_mod.create_backup(cfg, dest=dest)
        except Exception as exc:                     # noqa: BLE001
            self._fail(str(exc), 500)
            return
        self._json({"ok": True, "path": str(path)})

    def _post_backup_restore_pick(self) -> None:
        """
        Native Dateiauswahl, startet automatisch im backup/-Ordner. Der
        bisherige Stand wird vor dem Einspielen selbst weggesichert.
        """
        cfg = cfgmod.load()
        try:
            chosen = media.choose_single_file("Backup zum Wiederherstellen wählen",
                                               str(backup_mod.backup_dir(cfg)))
        except Exception as exc:                     # noqa: BLE001
            self._fail(str(exc), 500)
            return
        if chosen is None:
            self._json({"ok": True, "cancelled": True})
            return
        # Erst hier pruefen: der Dialog kann minutenlang offen stehen.
        if SCAN.is_running() or fullbackup.JOB.is_running():
            self._fail("Es läuft gerade ein Scan oder ein Backup. Bitte warte, bis es fertig ist.", 409)
            return
        try:
            with fullbackup.no_quit("restore"), self.lock:
                safety = backup_mod.restore_backup(chosen, cfg)
                self._rebuild(cfg)
        except (FileNotFoundError, ValueError) as exc:
            self._fail(str(exc))
            return
        except Exception as exc:                     # noqa: BLE001
            self._fail(str(exc), 500)
            return
        self._json({"ok": True, "safety": str(safety) if safety else None})

    def _post_backup_folder(self) -> None:
        """Backup-Ordner im Finder oeffnen -- quality.db oder Rekordbox' master.db."""
        try:
            payload = json.loads(self._body(1_000).decode("utf-8"))
            which = str(payload.get("which", ""))
        except (ValueError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        cfg = cfgmod.load()
        if which == "db":
            folder = backup_mod.backup_dir(cfg)
        elif which == "rekordbox":
            folder = cfgmod.resolve("backup") / "rekordbox"
        else:
            self._fail("Unbekannter Backup-Ordner")
            return
        folder.mkdir(parents=True, exist_ok=True)
        try:
            subprocess.run(["open", str(folder)], check=True, timeout=10)
        except (OSError, subprocess.SubprocessError) as exc:
            self._fail(f"Finder konnte nicht geöffnet werden: {exc}", 500)
            return
        self._json({"ok": True})

    def _post_log_folder(self) -> None:
        """Ordner des Aenderungsprotokolls im Finder oeffnen (siehe audit_log.py)."""
        folder = audit_log.log_dir(cfgmod.load())
        try:
            subprocess.run(["open", str(folder)], check=True, timeout=10)
        except (OSError, subprocess.SubprocessError) as exc:
            self._fail(f"Finder konnte nicht geöffnet werden: {exc}", 500)
            return
        self._json({"ok": True})

    def _post_open_music(self) -> None:
        """Datei in Music.app oeffnen/abspielen. Fest auf Music.app verdrahtet
        (kein Programmpfad zum Starten wie beim Audio-Editor) -- cfg["external_music"]
        entscheidet nur, ob dieser Weg ueberhaupt erlaubt ist (siehe _require_music())."""
        try:
            payload = json.loads(self._body(1_000_000).decode("utf-8"))
            path = str(payload["path"])
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        if self._known_file(path) is None:
            self._reject_missing(path)
            return
        if not self._require_music(cfgmod.load()):
            return
        try:
            media.open_in_music(path)
        except Exception as exc:                     # noqa: BLE001
            self._fail(str(exc), 500)
            return
        self._json({"ok": True, "editor": Path(media.MUSIC_APP).stem})

    def _post_open_store(self) -> None:
        """Suche im iTunes Store öffnen — dort lassen sich Titel kaufen.

        Der eigentliche Suchtreffer kommt zwar per Web-API (siehe
        media.itunes_lookup()), das Oeffnen selbst laeuft aber immer ueber
        'open itmss://...' und aktiviert Music.app -- deshalb wie die
        anderen direkten Music.app-Aktionen hinter _require_music()."""
        if not self._require_music(cfgmod.load()):
            return
        try:
            payload = json.loads(self._body(100_000).decode("utf-8"))
            query = str(payload["query"]).strip()
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        if not query:
            self._fail("Leere Suchanfrage")
            return
        try:
            found = media.open_itunes_store(query)
        except Exception as exc:                     # noqa: BLE001
            self._fail(str(exc), 500)
            return
        self._json({"ok": True, **found})

    def _post_trash(self) -> None:
        """
        Verschiebt eine Datei in den Papierkorb und raeumt ihren Eintrag ab.

        Bewusst der Papierkorb und kein echtes Loeschen: die Entscheidung
        bleibt umkehrbar, solange der Papierkorb nicht geleert wird. Die
        Bestaetigung holt die Oberflaeche vorher ein.
        """
        try:
            payload = json.loads(self._body(1_000_000).decode("utf-8"))
            path = str(payload["path"])
            # Eine Sicherung der master.db je Nutzeraktion, auch bei vielen Dateien.
            rb_session = str(payload.get("rb_session") or "")[:64]
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        # Nicht _known_file(): das verlangt eine vorhandene Datei. Liegt sie
        # schon im Papierkorb (Music.app/Rekordbox/Finder waren schneller,
        # oder ein frueherer Aufruf hier scheiterte nach dem Music.app-
        # Entfernen, siehe unten), bliebe die Zeile sonst fuer immer stehen.
        # Freigabe weiterhin nur fuer Pfade mit DB-Zeile; ohne Datei wird
        # unten nichts angefasst ausser der eigenen DB.
        conn = db_mod.connect(cfgmod.load())
        try:
            row = db_mod.row_for_path(conn, path)
            in_music = conn.execute("SELECT 1 FROM music_added WHERE path = ?",
                                    (path,)).fetchone() is not None
        finally:
            conn.close()
        if row is None or (os.path.lexists(path) and not os.path.isfile(path)):
            self._reject_missing(path)
            return

        cfg = cfgmod.load()

        # Reihenfolge (am echten Music.app bestaetigt, 12/2026):
        # 1. Eintraege in Music.app suchen, solange die Datei da ist -- danach ist ihr
        #    'location' nicht mehr lesbar und die Karteileiche bliebe stehen.
        # 2. Datei in den Papierkorb.
        # 3. Eintraege loeschen. Laege die Datei noch im Medienordner, oeffnete Music.app
        #    einen Dialog und hinge, bis ihn jemand beantwortet.
        # Laeuft bei eingestellter Music App IMMER, nicht nur fuer Pfade in
        # 'music_added': der Track kann auch ausserhalb von TrackTab (oder
        # vor dem ersten Abgleich) in Music.app gelandet sein. Sicher, weil
        # nur ein Treffer mit exakt gleichem Dateipfad geloescht wird.
        library_error = None
        music_waiting = cloud_note = removed_from_music = music_missed = False
        entries: list[tuple[str, str]] = []
        try:
            st = os.stat(path)
            ino = (st.st_dev, st.st_ino)
        except OSError:
            ino = None

        def music_failed(exc: Exception) -> None:
            nonlocal library_error, music_waiting
            errlog.log("papierkorb-music", exc)
            MUSIC_INDEX.invalidate()                     # wird evtl. spaeter doch geloescht
            music_waiting = isinstance(exc, (media.MusicNotAnswering, subprocess.TimeoutExpired))
            library_error = str(media.MusicNotAnswering()) if music_waiting else str(exc)

        if cfg.get("external_music"):
            try:
                entries = _music_find_entries(path, _music_titles(path, row["title"]), in_music)
            except Exception as exc:                     # noqa: BLE001
                music_failed(exc)

        # Fehlt die Datei schon, gibt es nichts mehr in den Papierkorb zu legen
        # -- 'POSIX file ... as alias' scheitert dann mit -1700. Die DB-Zeile und die
        # Merkmale raeumen wir trotzdem ab, sonst bliebe die Zeile nicht entfernbar.
        # Zweiter Versuch, falls Music.app die Datei gerade umsortiert hat.
        for attempt in (1, 2):
            at = _music_follow(path, ino, entries)
            already_gone = not os.path.lexists(at)
            if already_gone:
                break
            try:
                media.move_to_trash(at)
                break
            except Exception as exc:                     # noqa: BLE001
                if attempt == 2 or os.path.lexists(at):
                    self._fail(f"Papierkorb: {exc}", 500)
                    return
        audit_log.log("datei-fehlt-entfernt" if already_gone else "papierkorb", at)

        MUSIC_TAGS.forget(path)
        if entries:
            try:
                removed, cloud_note = media.music_delete_tracks([pid for pid, _ in entries])
                MUSIC_INDEX.drop(removed)
                removed_from_music = bool(removed)
            except Exception as exc:                     # noqa: BLE001
                removed_from_music = bool(getattr(exc, "removed", None))
                music_failed(exc)
            if removed_from_music:
                audit_log.log("music-entfernt", at)
        if not (removed_from_music or library_error):
            # TrackTab weiss den Track in Music.app, gefunden wurde er weder ueber
            # Titel noch Pfad: dem Nutzer sagen, statt still eine moegliche
            # Karteileiche zu hinterlassen.
            music_missed = in_music and bool(cfg.get("external_music"))

        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                # Alle Caches und Messungen, nicht nur die Zeile selbst --
                # siehe db.forget_file().
                db_mod.forget_file(conn, path)
                total = conn.execute("SELECT COUNT(*) FROM files").fetchone()[0]
            finally:
                conn.close()
            # Ohne Neubacken zeigt tracktab.html die geloeschte Zeile nach dem
            # naechsten Neuladen weiter an, siehe /api/prune.
            self._rebuild(cfg)
        # Erst jetzt und ausserhalb des Locks: die Datei liegt sicher im
        # Papierkorb. Ein Fehler hier nimmt das Loeschen nicht zurueck.
        rekordbox_result = _rekordbox_forget(cfg, [path], rb_session)
        self._json({"ok": True, "total": total, "removed_from_music": removed_from_music,
                     "rekordbox": rekordbox_result,
                     "music_error": library_error, "music_waiting": music_waiting,
                     "music_cloud_note": cloud_note,
                     "music_missed": music_missed, "already_gone": already_gone})

    def _post_convert(self) -> None:
        """
        Wandelt Dateien in ein Zielformat aus convert.TARGETS (MP3 320, AAC 256,
        AIFF, WAV, FLAC, ALAC, siehe app/convert.py) -- der Knopf "Konverter" bei
        Mehrfachauswahl. Anders als /api/rewrite bleibt der Pfad NICHT
        gleich: die neue Datei traegt eine andere Endung, landet also unter
        einem neuen, kollisionsfreien Pfad.

        Autorisierung einheitlich ueber _authorize_path() (Obermenge von
        _known_file(), deckt sowohl Haupttabellen- als auch
        Einzelpruefungs-Pfade aus _unscanned_paths ab) -- fuer beide
        Aufrufer (Haupttabelle, Einzelpruefung) derselbe Endpunkt.

        'trash_original' (Standard True, Knopf im Konverter-Popup) steuert
        zwei grundverschiedene Ablaeufe:
          - True (ersetzen): wie bisher -- Original in den Papierkorb, die
            DB-Zeile zieht per move_path() auf den neuen Pfad um, war der
            alte Pfad in Rekordbox bekannt, wird dort der Pfad korrigiert.
          - False (behalten): das Original bleibt unangetastet liegen (Datei
            UND DB-Zeile UND Rekordbox-Verknuepfung). Die konvertierte Datei
            bekommt stattdessen eine EIGENE, neue DB-Zeile (echte Ergaenzung,
            kein Umzug). Rekordbox wird in diesem Fall bewusst nicht
            angefasst: ohne einen tatsaechlichen Umzug gibt es dort nichts
            zu korrigieren, und ein automatischer Zusatz-Import waere eine
            eigene, hier nicht angefragte Aktion.

        Music.app ist die einzige Ausnahme von "nur anfassen, was vorher
        schon dort war": jede erfolgreich konvertierte Haupttabellen-Zeile
        wird IMMER in Music.app aufgenommen, unabhaengig davon, ob das
        Original dort bereits gefuehrt wurde -- bei 'ersetzen' wird ein
        vorher dort bekannter Track zusaetzlich entfernt (sonst bliebe eine
        Karteileiche auf die jetzt im Papierkorb liegende Datei zurueck),
        bei 'behalten' ist es ein reiner Zusatz-Import. Ausnahmen davon
        wiederum: die Einzelpruefung (kein DB-Row, siehe unten) ruehrt
        Music.app nie an, und FLAC kennt Music.app nicht (media.music_supports())
        -- dort wird nur der Eintrag des ersetzten Originals entfernt.

        Ein Track ohne DB-Zeile (Einzelpruefung) bekommt so oder so keine
        Datenbankbehandlung und keine Music.app-/Rekordbox-Anbindung -- nur
        der Papierkorb-Umzug entfaellt bei 'behalten', das Original bleibt
        als eigene, weiterhin gueltige Einzelpruefungs-Zeile bestehen.

        Antwort: {"ok": true, "results": [...]} positionsgleich zu 'paths',
        je Eintrag {path, status: "converted"|"skip"|"error", reason?,
        new_path?, row?, original_kept?, music_relinked?, music_error?,
        rekordbox?}.
        """
        try:
            payload = json.loads(self._body(1_000_000).decode("utf-8"))
            paths = [str(p) for p in payload["paths"]]
            target = str(payload["target"])
            trash_original = bool(payload.get("trash_original", True))
            session = str(payload.get("rb_session") or "")
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        if not paths:
            self._fail("Keine Datei angegeben")
            return
        if target not in convert_mod.TARGETS:
            self._fail("Unbekanntes Zielformat")
            return

        cfg = cfgmod.load()
        results: list[dict] = []
        any_db_mutated = False

        for path in paths:
            row, ok = self._authorize_path(path)
            if not ok:
                results.append({"path": path, "status": "error", "error": "Unbekannter Pfad"})
                continue

            db_fallback = dict(row) if row is not None else None
            was_music_added = False
            was_rekordbox = False
            if row is not None:
                with self.lock:
                    conn = db_mod.connect(cfg)
                    try:
                        was_music_added = db_mod.is_music_added(conn, path)
                        was_rekordbox = path in db_mod.rekordbox_known_paths(conn)
                    finally:
                        conn.close()

            # Music.app findet den Eintrag nur, solange die Datei noch an ihrem
            # Platz liegt (siehe _post_trash()) -- deshalb vorher merken.
            old_pids: list[str] = []
            music_find_error = ""
            if cfg.get("external_music") and trash_original and was_music_added:
                try:
                    old_pids = _music_find_pids(path, _music_titles(path, row["title"]))
                except Exception as exc:                 # noqa: BLE001
                    music_find_error = str(exc)

            try:
                outcome = convert_mod.convert_format(
                    path, target, cfg, db_fallback, trash_original=trash_original)
            except convert_mod.ConvertSkip as exc:
                results.append({"path": path, "status": "skip", "reason": exc.reason,
                                "error": str(exc)})
                continue
            except Exception as exc:                     # noqa: BLE001
                results.append({"path": path, "status": "error", "error": str(exc)})
                continue

            new_path = outcome["new_path"]
            entry: dict = {"path": path, "status": "converted", "new_path": new_path,
                           "original_kept": not trash_original}
            detail = (f"nach {target}, vorher {os.path.basename(path)}" if trash_original
                      else f"nach {target}, Original behalten ({os.path.basename(path)})")

            if row is None:
                # Einzelpruefung: keine DB-Zeile, nur die Autorisierung
                # nachziehen -- wie bei _post_rename() fuer _unscanned_paths.
                # 'row' hier ist die rohe Analyse-Zeile aus convert_format()
                # (Schluessel 'path', nicht 'p') -- der Client braucht sie,
                # um die Drop-Zeile komplett zu aktualisieren (Codec/Bitrate/
                # Format haben sich geaendert, nicht nur der Pfad). Bleibt
                # das Original erhalten, ist auch sein alter Pfad weiterhin
                # eine gueltige Einzelpruefungs-Zeile -- nur der neue kommt
                # zusaetzlich dazu, statt den alten zu ersetzen.
                if trash_original:
                    self._unscanned_paths.discard(path)
                self._unscanned_paths.add(new_path)
                self._drop_origins[new_path] = ""
                audit_log.log("convert", new_path, detail)
                entry["row"] = outcome["row"]
                results.append(entry)
                continue

            any_db_mutated = True
            with self.lock:
                conn = db_mod.connect(cfg)
                try:
                    if trash_original:
                        db_mod.move_path(conn, path, new_path)
                        # Nutzervorgabe: Herkunft nur fuers unveraenderte Original.
                        db_mod.set_sources(conn, {new_path: ""})
                    db_mod.save(conn, [outcome["row"]])
                    if trash_original:
                        # Der von move_path() mitgezogene Waveform-/Cover-
                        # Cache ist jetzt falsch (anderes Format/andere
                        # Audiodaten), siehe /api/rewrite fuer dasselbe
                        # Vorgehen. Bei 'behalten' gibt es an new_path noch
                        # gar keinen Cache-Eintrag -- nichts zu loeschen.
                        conn.execute("DELETE FROM waveform WHERE path = ?", (new_path,))
                        conn.execute("DELETE FROM cover_cache WHERE path = ?", (new_path,))
                        conn.commit()
                    db_mod.log_event(conn, "converted", new_path, in_music=was_music_added)
                    entry["row"] = self._compact_row(conn, cfg, new_path)
                finally:
                    conn.close()
            audit_log.log("convert", new_path, detail)

            # Music.app: IMMER, unabhaengig davon, ob das Original dort
            # bekannt war -- die einzige Ausnahme von "nur anfassen, was
            # vorher schon dort war" in diesem Endpunkt (siehe Docstring).
            # 'remove' laeuft nur, wenn dort wirklich etwas zu entfernen ist
            # (sonst ein unnoetiger Leerlauf-Apple-Event); 'add' immer --
            # aber nur, wenn ueberhaupt eine Music App ausgewaehlt ist
            # (siehe _require_music()): ohne Auswahl bleibt Music.app hier
            # komplett unangetastet, auch fuer eine vorher schon dort
            # bekannte Zeile.
            if cfg.get("external_music"):
                try:
                    if old_pids:
                        MUSIC_TAGS.forget(path)
                        _music_delete_keeping(old_pids, new_path)
                    in_music, final_path = False, new_path
                    MUSIC_INDEX.invalidate()
                    if media.music_supports(new_path):
                        done = self._music_import(cfg, [new_path], trash=True)[new_path]
                        final_path, in_music = self._music_settle(cfg, new_path, done, trash=True)
                        if not in_music:
                            entry["music_error"] = done["error"] or \
                                "Music.app hat die Datei anders abgelegt als erwartet"
                    if final_path != new_path:
                        audit_log.log("verschoben", final_path, f"vorher {new_path}")
                        with self.lock:
                            conn = db_mod.connect(cfg)
                            try:
                                db_mod.move_path(conn, new_path, final_path)
                            finally:
                                conn.close()
                        new_path = final_path
                        entry["new_path"] = new_path
                    with self.lock:
                        conn = db_mod.connect(cfg)
                        try:
                            if in_music:
                                db_mod.mark_music_added(conn, [new_path])
                            else:
                                # move_path() hat die Markierung des Originals mitgezogen; nach einem
                                # Zeitlimit setzt sie MUSIC_LATE_ADDS, sobald die Datei ankommt.
                                db_mod.set_music_added(conn, new_path, None)
                            # Zeile erst NACH mark_music_added() bauen: rows_to_payload()
                            # liest daraus im/da, nach da sortiert der Client.
                            entry["row"] = self._compact_row(conn, cfg, new_path)
                        finally:
                            conn.close()
                    entry["music_relinked"] = in_music
                except Exception as exc:                     # noqa: BLE001
                    entry["music_error"] = str(exc)
                if music_find_error:
                    entry["music_error"] = music_find_error

            # Rekordbox-Pfadkorrektur nur, wenn tatsaechlich etwas umgezogen
            # ist -- bleibt das Original stehen, gibt es dort nichts zu
            # korrigieren, und ein automatischer Zusatz-Import in Rekordbox
            # ist eine eigene, hier nicht angefragte Aktion.
            if was_rekordbox and trash_original:
                # Laeuft Rekordbox, merkt der Helfer dauerhaft vor.
                with rekordbox_mod.backup_session(session):
                    entry["rekordbox"] = _rekordbox_relocate(
                    cfg, [{"path": new_path, "prior_path": path}])

            if entry.get("row"):
                entry["row"]["pu"] = ""         # siehe _post_rewrite()
            results.append(entry)

        if any_db_mutated:
            self._rebuild(cfg)
        self._json({"ok": True, "results": results})

    def _post_rewrite(self) -> None:
        """
        Kodiert eine Datei auf die angegebene Bitrate neu und ersetzt sie unter
        demselben Namen. Das Original landet vorher im Papierkorb, nie geloescht.
        """
        try:
            payload = json.loads(self._body(100_000).decode("utf-8"))
            path = str(payload["path"])
            kbps = int(payload["kbps"])
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        if self._known_file(path) is None:
            self._reject_missing(path)
            return

        cfg = cfgmod.load()
        try:
            row = rewrite_mod.rewrite_bitrate(path, kbps, cfg)
        except Exception as exc:                     # noqa: BLE001
            self._fail(str(exc), 500)
            return
        audit_log.log("reencode", path, f"auf {kbps} kbps")

        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                db_mod.save(conn, [row])
                db_mod.set_sources(conn, {path: ""})      # Herkunft gilt nur fuers Original
                conn.execute("DELETE FROM waveform WHERE path = ?", (path,))
                conn.commit()
                in_rekordbox = path in db_mod.rekordbox_known_paths(conn)
                ignored = db_mod.ignored_paths(conn)
                corrected = db_mod.corrected_paths(conn)
                rekordbox = db_mod.rekordbox_paths(conn)
                music_added = db_mod.music_added_map(conn)
                dup_dismissed = db_mod.dup_dismissed_paths(conn)
                genremood = db_mod.genremood_map(conn)
            finally:
                conn.close()
            self._rebuild(cfg)

        compact = report_mod.rows_to_payload(
            [row], cfg, ignored, corrected, rekordbox, music_added,
            dup_dismissed, genremood)[0]
        compact["pu"] = ""              # sonst bliebe die Herkunft in der Oberflaeche stehen
        # Neu kodiert = Rekordbox' Analyse passt nicht mehr (Versatz haengt am Encoder):
        # derselbe Pfad, aber ersetzen statt stehen lassen.
        rb_result = None
        if in_rekordbox and cfg.get("external_rekordbox"):
            try:
                rb_result = _rekordbox_replace(cfg, [{"path": path, "prior_path": path}])
            except Exception as exc:                          # noqa: BLE001
                errlog.log("rewrite-rekordbox", exc)
                rb_result = {"errors": {path: str(exc)}}
        self._json({"ok": True, "row": compact, "rekordbox": rb_result})

    def _post_rewrite_drop(self) -> None:
        """Bitrate korrigieren fuer eine Einzelpruefung -- eigener Endpunkt
        statt _post_rewrite() zu erweitern: der dortige Client (Haupttabelle)
        erwartet immer das kompakte Report-Format zurueck, das ohne DB-Zeile
        nicht gebaut werden kann. Autorisierung ueber _authorize_or_relocate()
        statt _known_file() -- wie bei _post_tags() reicht ein ueber
        _authorize_path bekannt gemachter, noch nicht gescannter Pfad
        (siehe _post_open_file_pick). rewrite_bitrate() braucht ohnehin keine
        DB-Zeile, es probt die Datei frisch (siehe app/rewrite.py)."""
        try:
            payload = json.loads(self._body(100_000).decode("utf-8"))
            path = str(payload["path"])
            kbps = int(payload["kbps"])
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        row, ok, path = self._authorize_or_relocate(path)
        if not ok:
            self._reject_missing(path)
            return

        cfg = cfgmod.load()
        try:
            fresh_row = rewrite_mod.rewrite_bitrate(path, kbps, cfg)
        except Exception as exc:                     # noqa: BLE001
            self._fail(str(exc), 500)
            return
        audit_log.log("reencode", path, f"auf {kbps} kbps")
        self._drop_origins[path] = ""

        if row is not None:
            # Der Pfad hat zufaellig doch eine DB-Zeile (z.B. eine bereits
            # gescannte Bibliotheksdatei, ueber "Dateien oeffnen" erneut
            # geladen) -- die haelt sich sonst sowohl bei der Bitrate als
            # auch beim Cutoff einen veralteten Stand.
            with self.lock:
                conn = db_mod.connect(cfg)
                try:
                    db_mod.save(conn, [fresh_row])
                    db_mod.set_sources(conn, {path: ""})
                    conn.execute("DELETE FROM waveform WHERE path = ?", (path,))
                    conn.commit()
                finally:
                    conn.close()
                self._rebuild(cfg)

        self._json({"ok": True, "row": fresh_row})

    def _post_file_writable(self) -> None:
        """Welche Dateien TrackTab nicht beschreiben kann (Finder "Geschuetzt"
        bzw. fehlende Schreibrechte, siehe tags.write_blocker()). Der Tags-
        Dialog sperrt damit seine Felder, bevor ein Speichern scheitert.

        Antwort: {"blocked": {pfad: "locked"|"readonly"}} -- nur blockierte
        Pfade. Unbekannte Pfade fallen still heraus (keine Auskunft ueber
        Dateien ausserhalb der Bibliothek). Nur stat()/access(), ohne Lock.
        """
        try:
            payload = json.loads(self._body(2_000_000).decode("utf-8"))
            paths = [str(p) for p in payload["paths"]][:5000]
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        blocked = {}
        for path in paths:
            if not self._authorize_fast(path):
                continue
            reason = tags_mod.write_blocker(path)
            if reason:
                blocked[path] = reason
        self._json({"ok": True, "blocked": blocked})

    def _post_tags(self) -> None:
        """Titel/Interpret/Album/Albumkuenstler/Komponist/Remixer/Label/Genre/Jahr/BPM/
        Tonart/Kommentar/Tracknummer/-gesamtzahl in die Datei UND die DB schreiben.
        Fuer einen noch nicht
        gescannten, aber ueber _authorize_path autorisierten Pfad (siehe
        _post_open_file_pick) nur in die Datei -- es gibt noch keine
        DB-Zeile."""
        try:
            payload = json.loads(self._body(100_000).decode("utf-8"))
            path = str(payload["path"])
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        row, ok, path = self._authorize_or_relocate(path)
        if not ok:
            self._reject_missing(path)
            return

        fields: dict = {}
        for key in ("artist", "title", "album", "album_artist", "composer",
                    "remixer", "label", "genre", "comment"):
            if key in payload:
                fields[key] = str(payload[key] or "").strip()
        if "bpm" in payload:
            try:
                fields["bpm"] = float(payload["bpm"]) if payload["bpm"] else 0.0
            except (TypeError, ValueError):
                self._fail("Ungültiger BPM-Wert")
                return
        if "compilation" in payload:
            fields["compilation"] = 1 if payload["compilation"] else 0
        # Tonart: in die Datei geht sie in der gewaehlten Schreibweise
        # (Einstellung key_notation), in der DB bleibt sie Camelot.
        key_canon = None
        if "key" in payload:
            key_canon = tags_mod.normalize_key(str(payload["key"] or ""))
            fields["key"] = tags_mod.key_file_value(key_canon, cfgmod.load())
        if "year" in payload:
            try:
                fields["year"] = int(payload["year"]) if payload["year"] else 0
            except (TypeError, ValueError):
                self._fail("Ungültiges Jahr")
                return
        for key, label in (("track_no", "Tracknummer"), ("track_total", "Tracknummer (Gesamt)")):
            if key in payload:
                try:
                    fields[key] = int(payload[key]) if payload[key] else 0
                except (TypeError, ValueError):
                    self._fail(f"Ungültige {label}")
                    return
        if not fields:
            self._fail("Keine Felder angegeben")
            return

        try:
            tags_mod.write_tags(path, fields)
        except tags_mod.TagError as exc:
            self._fail(str(exc), 500)
            return
        audit_log.log("tags", path, ", ".join(sorted(fields)))

        # Auffaelligkeiten frisch bilden (nur mutagen, ms) -- sonst bliebe
        # z.B. "Kuenstler fehlt" nach dem Setzen des Tags stehen.
        new_issues = taganomaly_mod.detect(
            path, (row["codec_family"] if row else "") or "")

        if row is None:
            # Noch nicht gescannt (siehe _authorize_path) -- es gibt keine
            # DB-Zeile zum Aktualisieren, der Client pflegt seine lokale
            # Kopie (drops-Array) selbst nach.
            self._json({"ok": True, "row": None, "issues": new_issues})
            return

        cfg = cfgmod.load()
        old_title = row["title"] or ""
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                if "comment" in fields:          # vor update_tags(), siehe dort
                    commentfield_mod.remember_written(conn, cfg, {path: fields["comment"]})
                db_mod.update_tags(
                    conn, path,
                    {**fields, "key": key_canon, "key_raw": fields["key"]}
                    if key_canon is not None else fields)
                db_mod.update_tag_issues(conn, path, new_issues)
                db_mod.refresh_stat(conn, path)
                row = db_mod.row_for_path(conn, path)
                ignored = db_mod.ignored_paths(conn)
                corrected = db_mod.corrected_paths(conn)
                rekordbox = db_mod.rekordbox_paths(conn)
                music_added = db_mod.music_added_map(conn)
                dup_dismissed = db_mod.dup_dismissed_paths(conn)
                genremood = db_mod.genremood_map(conn)
            finally:
                conn.close()
            self._rebuild(cfg)

        # Music.app nur vormerken -- ausgefuehrt wird gebuendelt (siehe
        # _MusicTagSync), der Client holt das Ergebnis ueber /api/music-tags-flush.
        music_queued = bool(cfg.get("external_music")) and path in music_added and \
            MUSIC_TAGS.add(path, old_title, fields.get("title", old_title), fields)

        compact = report_mod.rows_to_payload(
            [row], cfg, ignored, corrected, rekordbox, music_added,
            dup_dismissed, genremood)[0]
        self._json({"ok": True, "row": compact, "music_queued": music_queued})

    def _post_music_tags_flush(self) -> None:
        """Vorgemerkte Tag-Aenderungen jetzt an Music.app geben ({paths}) und
        das Ergebnis fuer diese Pfade liefern. Die Pfade dienen nur dem
        Nachschlagen im Ergebnis, es wird keine Datei ueber sie geoeffnet.
        Antwort: synced, missing (in Music.app nicht gefunden), error,
        relinked (von Music.app umsortiert, Format wie /api/relink), rekordbox."""
        try:
            payload = json.loads(self._body(1_000_000).decode("utf-8") or "{}")
            paths = [str(p) for p in payload.get("paths") or []]
        except (ValueError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        self._json({"ok": True, **self._music_flush_result(paths)})

    def _get_music_late_moves(self) -> None:
        """Ergebnisse der Nachkontrolle nach einem Music-Tag-Abgleich
        (_MusicLateMoves): ?since=<seq> -> {seq, watching, relinked} (Format von
        /api/relink). Der Client fragt, solange 'watching' > 0."""
        try:
            since = int(self._query().get("since", "0") or 0)
        except ValueError:
            since = 0
        self._json({"ok": True, **MUSIC_LATE.since(since)})

    def _music_flush_result(self, paths: list[str]) -> dict:
        """Kern von /api/music-tags-flush, auch fuer /api/tag-replace-finish:
        Vorgemerktes an Music.app geben, Ergebnis fuer 'paths' zusammenfassen."""
        results = MUSIC_TAGS.run(paths)
        cfg = cfgmod.load()
        moved = [(p, r["new"]) for p, r in results.items() if r.get("new")]
        relinked = []
        if moved:
            conn = db_mod.connect(cfg)
            try:
                rows = self._compact_rows(conn, cfg, [new for _, new in moved])
            finally:
                conn.close()
            relinked = [{"old": old, "new": new, "row": row}
                        for (old, new), row in zip(moved, rows) if row is not None]
        rb_results = [r["rekordbox"] for r in results.values() if r.get("rekordbox")]
        rekordbox = None
        if rb_results:
            running = [rb for rb in rb_results if rb.get("running")]
            rekordbox = running[-1] if running else rb_results[0]
        errors = [r["error"] for r in results.values() if r["status"] == "error"]
        return {"synced": sum(1 for r in results.values() if r["status"] == "ok"),
                "missing": [p for p, r in results.items() if r["status"] == "missing"],
                "error": errors[0] if errors else None,
                "relinked": relinked, "rekordbox": rekordbox,
                "late": MUSIC_LATE.cursor()}

    # Felder, die Suchen & Ersetzen anfassen darf (Textfelder des Tags-Dialogs).
    _REPLACE_FIELDS = ("title", "artist", "album", "album_artist", "composer",
                       "remixer", "label", "genre", "comment")

    def _post_tag_replace(self) -> None:
        """
        Suchen & Ersetzen: mehrere Dateien mit je eigenen neuen Werten
        ({items: [{path, fields: {feld: {old, new}}}]}). Die Treffer-Logik
        steht nur im Client (replaceInValue() in app.js), der Server prueft
        nur, ob 'old' noch dem DB-Stand entspricht -- sonst haette der
        Browser einen veralteten Wert gesehen und die Zeile wird mit Grund
        "changed" uebersprungen. Lock-Regel: lesen unter self.lock, Dateien
        ohne Lock schreiben, DB-Update wieder unter self.lock. Music.app wird
        nur vorgemerkt; abgeschickt (samt Rekordbox) wird mit
        /api/tag-replace-finish einmal fuer den ganzen Lauf.
        """
        try:
            payload = json.loads(self._body(2_000_000).decode("utf-8"))
            items = [(str(it["path"]), dict(it["fields"])) for it in payload["items"]]
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        if len(items) > 200:
            self._fail("Zu viele Einträge auf einmal (höchstens 200)")
            return
        cfg = cfgmod.load()
        skipped: dict[str, str] = {}
        todo: list[tuple[str, dict, dict]] = []      # (pfad, neue Felder, DB-Zeile)
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                for path, changes in items:
                    row = db_mod.row_for_path(conn, path)
                    if row is None:
                        skipped[path] = "unknown"
                        continue
                    fields: dict = {}
                    for field, change in changes.items():
                        if field not in self._REPLACE_FIELDS or not isinstance(change, dict):
                            continue
                        old = str(change.get("old") or "")
                        new = str(change.get("new") or "").strip()
                        if (row[field] or "") != old:
                            skipped[path] = "changed"
                            fields = {}
                            break
                        if new and new != old:
                            fields[field] = new
                    if fields:
                        todo.append((path, fields, dict(row)))
                    elif path not in skipped:
                        skipped[path] = "unchanged"
            finally:
                conn.close()

        written: list[tuple[str, dict, dict, list]] = []
        failed: dict[str, str] = {}
        for path, fields, row in todo:
            if not os.path.isfile(path):
                failed[path] = "missing"
                continue
            try:
                tags_mod.write_tags(path, fields)
            except tags_mod.TagError as exc:
                failed[path] = str(exc)
                continue
            issues = taganomaly_mod.detect(path, row.get("codec_family") or "")
            written.append((path, fields, row, issues))
            audit_log.log("tag-replace", path, "; ".join(
                f"{f}: {row.get(f) or ''} → {v}" for f, v in fields.items()))

        rows: list = []
        music_queued: list[str] = []
        if written:
            with self.lock:
                conn = db_mod.connect(cfg)
                try:
                    commentfield_mod.remember_written(
                        conn, cfg, {p: f["comment"] for p, f, _r, _i in written if "comment" in f})
                    for path, fields, _row, issues in written:
                        db_mod.update_tags(conn, path, fields)
                        db_mod.update_tag_issues(conn, path, issues)
                        db_mod.refresh_stat(conn, path)
                    music_added = db_mod.music_added_map(conn) if cfg.get("external_music") else {}
                    rows = self._compact_rows(conn, cfg, [w[0] for w in written])
                finally:
                    conn.close()
                self._rebuild(cfg)
            for path, fields, row, _issues in written:
                if path in music_added:
                    old_title = row.get("title") or ""
                    if MUSIC_TAGS.add(path, old_title, fields.get("title", old_title), fields):
                        music_queued.append(path)
        self._json({"ok": True,
                    "updated": [{"path": w[0], "row": r} for w, r in zip(written, rows)],
                    "failed": failed, "skipped": skipped, "music_queued": music_queued})

    def _post_tag_replace_finish(self) -> None:
        """
        Abschluss eines Ersetzungs-Laufs (Suchen & Ersetzen, Quick Fix einer
        Ersetzungsregel): vorgemerkte Tag-Aenderungen an Music.app geben und
        die geaenderten Metadaten nach Rekordbox schreiben -- sofort, wenn
        Rekordbox geschlossen ist (eine Sicherung je 'session', Abschnitte
        von 50 unter _rekordbox_lock, wie _post_rekordbox_tags_sync()),
        sonst vormerken fuer "Rekordbox abgleichen". Nur Pfade, die
        Rekordbox kennt (db.rekordbox_paths()).
        """
        try:
            payload = json.loads(self._body(2_000_000).decode("utf-8") or "{}")
            paths = [str(p) for p in payload.get("paths") or []]
            session = str(payload.get("session") or "") or f"tag-replace-{time.time():.0f}"
        except (ValueError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        cfg = cfgmod.load()
        music = self._music_flush_result(paths) if paths and cfg.get("external_music") else None
        rekordbox = None
        if paths and self._rekordbox_available(cfg):
            conn = db_mod.connect(cfg)
            try:
                # Auch Tracks, deren Pfad in Rekordbox noch veraltet ist (nur die
                # ContentID ist gemerkt) -- die Praesenz allein fehlt gerade dort.
                in_rb = db_mod.rekordbox_known_paths(conn)
            finally:
                conn.close()
            # Pfade koennen durch den Music-Abgleich umgezogen sein.
            moved = {m["old"]: m["new"] for m in (music or {}).get("relinked") or []}
            todo = [moved.get(p, p) for p in paths]
            todo = [p for p in dict.fromkeys(todo) if p in in_rb]
            if todo:
                rekordbox = self._rekordbox_write_tags(cfg, todo, session)
        audit_log.log("tag-replace-sync", f"{len(paths)} Tracks",
                      f"music={bool(music)} rekordbox={rekordbox}")
        self._json({"ok": True, "music": music, "rekordbox": rekordbox})

    def _rekordbox_write_tags(self, cfg: dict, paths: list[str], session: str) -> dict:
        """Metadaten aus TrackTabs DB nach Rekordbox schreiben; laeuft Rekordbox
        (auch erst zwischendurch), wird der Rest vorgemerkt. Nie unter self.lock.
        Kern: _rekordbox_push_tags() (ContentID, frischer Stand je Abschnitt)."""
        written: list[str] = []
        errors: dict = {}
        rest: list[str] = []
        failure = ""
        try:
            if rekordbox_mod.is_running() or rekordbox_mod.agent_running():
                raise rekordbox_mod.RekordboxRunning("running")
            with rekordbox_mod.backup_session(session):
                result = _rekordbox_push_tags(cfg, paths, self._rekordbox_lock, "rekordbox-tags")
            written, errors, rest = result["written"], result["errors"], result["rest"]
            failure = result["error"]
        except rekordbox_mod.RekordboxRunning:
            rest = list(paths)
        except Exception as exc:                      # noqa: BLE001
            errlog.quiet("server.rekordbox_write_tags", exc)
            # Vor dem ersten Abschnitt (Sicherung, IDs): noch nichts geschrieben.
            return {"written": 0, "pending": 0, "error": str(exc)[:300]}
        pending = 0
        if rest:
            with self.lock:
                conn = db_mod.connect(cfg)
                try:
                    db_mod.rekordbox_pending_add(conn, rest)
                    pending = db_mod.rekordbox_pending_count(conn)
                finally:
                    conn.close()
        out = {"written": len(written), "queued": len(rest), "pending": pending,
               "errors": errors}
        if failure:
            out["error"] = failure
        return out

    def _post_bpmkey(self) -> None:
        """BPM + Tonart per libsonare messen und nach den Einstellungen
        (bpmkey_*) in die Datei schreiben -- fuer EINEN Pfad (der Client ruft je
        Datei einmal auf, nur so gibt es "x von y"). Wie _post_tags(): DB-Zeile
        optional, Einzelpruefungen haben keine (dann row=None, der Client baut
        seine Zeile aus 'fields'). "parts": nur diese Teile ("bpm", "key").

        Messen (ffmpeg + libsonare, rund 2-4 s) laeuft AUSSERHALB von self.lock,
        der Lock umschliesst nur das DB-Update (siehe CLAUDE.md, Lock-Regel)."""
        try:
            payload = json.loads(self._body(100_000).decode("utf-8"))
            path = str(payload["path"])
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        if not bpmkey_mod.available():
            self._json({"ok": True, "status": "unavailable", "row": None})
            return
        row, ok, path = self._authorize_or_relocate(path)
        if not ok:
            self._reject_missing(path)
            return

        cfg = _only_parts(cfgmod.load(), payload, ("bpm", "key"))
        # Tempowechsel/Rampe im Beatgrid: ins BPM-Feld gehoert das am laengsten
        # vorkommende Tempo (Nutzervorgabe), nicht libsonares Messung ueber den
        # ganzen Track. Es kommt aus dem Grid und gilt deshalb auch bei Grid-Sperre.
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                main = db_mod.grid_change_main(conn, path).get(path)
            finally:
                conn.close()
        if main and not cfg.get("measure_bpm", True):
            main = None
        # BPM haengt am Beatgrid, die Tonart laeuft im selben Messgang mit.
        locked = self._analysis_locks(path, cfg)["grid"]
        if locked and not main:
            self._json({"ok": True, "status": "locked", "row": None})
            return
        want_key = bool(cfg.get("measure_key", True))
        minutes = int(cfg.get("bpmkey_max_minutes") or 10)
        try:
            if main and not want_key:
                result = {"bpm": 0, "camelot": "", "confidence": 0.0}
            else:
                result = bpmkey_mod.analyse(path, minutes * 60,
                                            cfg.get("measure_bpm", True) and not main,
                                            want_key)
            if main:
                result["bpm"] = int(round(main))
        except bpmkey_mod.TooLongError:
            # Kein Fehler: zu lange Dateien (DJ-Mixe) werden bewusst uebersprungen.
            self._json({"ok": True, "status": "skipped", "reason": "too_long",
                        "minutes": minutes, "row": None})
            return
        except Exception as exc:                       # noqa: BLE001
            errlog.log(f"BPM/Tonart {path}", exc)
            self._fail(f"Analyse fehlgeschlagen: {exc}", 500)
            return
        existing = tags_mod.read_extra(path)
        fields = bpmkey_mod.plan_fields(cfg, result, existing)
        # Kommentar nach dem Muster, mit der Energie der Genre-/Stimmungs-Analyse.
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                entry = commentfield_mod.after_analysis(conn, cfg, path, existing, fields,
                                                        result["camelot"], result["bpm"])
            finally:
                conn.close()
        base = {"ok": True, "bpm": result["bpm"],
                "key": tags_mod.key_file_value(result["camelot"], cfg),
                "confidence": round(result["confidence"], 2)}
        if not fields:
            self._json({**base, "status": "unchanged", "fields": {}, "row": None})
            return

        try:
            tags_mod.write_tags(path, fields)
        except tags_mod.TagError as exc:
            self._fail(str(exc), 500)
            return
        audit_log.log("bpmkey", path, ", ".join(sorted(fields)))
        new_issues = taganomaly_mod.detect(
            path, (row["codec_family"] if row else "") or "")

        if row is None:
            self._json({**base, "status": "written", "fields": fields,
                        "row": None, "issues": new_issues})
            return

        db_fields = dict(fields)
        if "key" in fields:
            db_fields["key"] = result["camelot"]
            db_fields["key_raw"] = fields["key"]
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                db_mod.update_tags(conn, path, db_fields)
                db_mod.update_tag_issues(conn, path, new_issues)
                db_mod.refresh_stat(conn, path)
                if "comment" in fields:
                    commentfield_mod.remember(conn, path, entry)
                compact = self._compact_rows(conn, cfg, [path])[0]
            finally:
                conn.close()
            self._rebuild(cfg)
        self._json({**base, "status": "written", "fields": fields, "row": compact,
                    "music_queued": self._queue_music_tags(cfg, path, row, fields)})

    def _queue_music_tags(self, cfg: dict, path: str, row, fields: dict) -> bool:
        """Was eine Analyse in die Datei geschrieben hat (BPM, Kommentar), fuer
        Music.app vormerken -- derselbe Weg wie /api/tags (_MusicTagSync). Ohne das
        behielt Music.app den alten Stand. Nur fuer dort importierte Tracks; nach dem
        DB-Update und ausserhalb von self.lock aufrufen."""
        if row is None or not fields or not cfg.get("external_music"):
            return False
        conn = db_mod.connect(cfg)
        try:
            known = conn.execute("SELECT 1 FROM music_added WHERE path = ?", (path,)).fetchone()
        finally:
            conn.close()
        title = row["title"] or ""
        return bool(known) and MUSIC_TAGS.add(path, title, str(fields.get("title", title)), fields)

    def _get_dj_wave(self) -> None:
        """Wellenform des DJ-Editors nach dj_waveform_source und dj_waveform_style,
        je Spalte vier Bytes (wavedetail.STYLED_RATE). X-Wave-Source sagt, woher sie
        wirklich stammt: rekordbox oder tracktab. X-Wave-Lead = Versatz der Rekordbox-Daten zur eigenen Zeitachse."""
        path = self._query().get("path", "")
        if not path or not self._authorize_fast(path):
            self._reject_missing(path)
            return
        cfg = cfgmod.load()
        wanted = str(cfg.get("dj_waveform_source") or "fallback")
        style = str(cfg.get("dj_waveform_style") or "rgb")
        # Standard ist eine Farbe, die Hoehen stecken in den RGB-Spalten.
        columns = "3band" if style == "3band" else "rgb"
        mtime = os.path.getmtime(path)
        data, source, lead = None, "tracktab", 0.0
        try:
            if wanted != "tracktab":
                data = rekordbox_mod.track_wave_detail(path, columns)
                if data:
                    source = "rekordbox"
                    lead = wavedetail_mod.lead(
                        path, mtime, lambda mono, sr: rekordbox_mod.playback_lead(path, mono, sr),
                        rekordbox_mod.lead_stamp(path))
            if not data:
                data = wavedetail_mod.styled(path, mtime, columns)
        except Exception as exc:                       # noqa: BLE001
            self._fail(f"Wellenform fehlgeschlagen: {exc}", 500)
            return
        self._send(200, data, "application/octet-stream",
                   {"X-Wave-Rate": str(wavedetail_mod.STYLED_RATE), "X-Wave-Lead": f"{lead:.4f}",
                    "X-Wave-Source": source, "X-Wave-Style": style, "X-Wave-Wanted": wanted})

    def _get_wave_phrases(self) -> None:
        """Phrasen fuer die Phrasen-Leiste der kleinen Wellenformen (Playlist-
        Generator, aufgeklappte Zeilen in Bearbeiten -- nicht im Player): nur TrackTabs eigener Stand -- Bearbeitung vor eigener Messung
        bzw. Uebernahme (gridstore.own_inputs(), dieselbe Quelle wie Auto Cue).
        Liest nur, uebernimmt nichts aus Rekordbox und misst nichts nach, darf
        also fuer viele Tracks hintereinander laufen. Zeiten in Sekunden auf der
        eigenen Zeitachse, wie die Cues mit cues_own."""
        path = self._query().get("path", "")
        if not path or not self._authorize_fast(path):
            self._reject_missing(path)
            return
        cfg = cfgmod.load()
        conn = db_mod.connect(cfg)
        try:
            own = gridstore.own_inputs(conn, path)
        finally:
            conn.close()
        self._json({"phrases": own["phrases"] or []})

    def _post_wave_phrases_batch(self) -> None:
        """Phrasen vieler Tracks in einer Anfrage (Set-Spielzeit im Playlist-Generator,
        genPlaytime() in generator.js). Gleiche Quelle wie /api/wave-phrases
        (gridstore.own_inputs()), liest nur. Unbekannte Pfade fallen still heraus
        wie bei /api/file-writable. Antwort: {"ok": true, "phrases": {pfad: [...]}}."""
        try:
            payload = json.loads(self._body(2_000_000).decode("utf-8"))
            paths = [str(p) for p in payload["paths"]][:500]
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        allowed = [p for p in dict.fromkeys(paths) if p and self._authorize_fast(p)]
        out = {}
        if allowed:
            cfg = cfgmod.load()
            conn = db_mod.connect(cfg)
            try:
                for path in allowed:
                    out[path] = gridstore.own_inputs(conn, path)["phrases"] or []
            finally:
                conn.close()
        self._json({"ok": True, "phrases": out})

    def _get_wave_color(self) -> None:
        """Farbige Gesamtansicht fuer Bearbeiten und Player nach waveform_style, immer
        aus TrackTabs eigener Messung, nie aus Rekordbox. Standard = grau, dann null.
        Rechnet ausserhalb von self.lock, das Ergebnis bleibt in der DB."""
        path = self._query().get("path", "")
        if not path or not self._authorize_fast(path):
            self._reject_missing(path)
            return
        cfg = cfgmod.load()
        style = str(cfg.get("waveform_style") or "rgb")
        if style not in ("rgb", "3band"):
            self._json({"waveform": None})
            return
        mtime = os.path.getmtime(path)
        conn = db_mod.connect(cfg)
        try:
            data = db_mod.waveform_color_get(conn, path, mtime, style)
        finally:
            conn.close()
        if data is None:
            try:
                data = wavedetail_mod.overview(path, mtime, style)
            except Exception as exc:                   # noqa: BLE001
                self._fail(f"Waveform fehlgeschlagen: {exc}", 500)
                return
            with self.lock:
                conn = db_mod.connect(cfg)
                try:
                    db_mod.waveform_color_put(conn, path, mtime, style, data)
                finally:
                    conn.close()
        self._json({"waveform": _wave_color_json(data, style)})

    @staticmethod
    def _wave_lead(path: str, cfg: dict) -> float:
        """Versatz zu Rekordbox in s, siehe wavedetail.lead()."""
        lead_fn, stamp = None, ""
        if str(cfg.get("beatgrid_source") or "fallback") != "tracktab":
            lead_fn = lambda mono, sr: rekordbox_mod.playback_lead(path, mono, sr)
            stamp = rekordbox_mod.lead_stamp(path)
        return wavedetail_mod.lead(path, os.path.getmtime(path), lead_fn, stamp)

    def _dj_track_payload(self, path: str, cfg: dict, preview_load: list | None = None) -> dict:
        """Was der DJ-Editor je Track braucht, alles auf der eigenen Zeitachse:
        je Beatgrid, Phrasen und Cues die Bearbeitung oder sonst die Quelle nach
        beatgrid_source. Rekordbox-Werte werden hier um den
        gemessenen Versatz korrigiert, damit der Client nur eine Zeitachse kennt
        und das Speichern nichts doppelt verschiebt. Dazu der Abgleich-Stand:
        'changed' = in Rekordbox geaendert, seit zuletzt abgeglichen wurde,
        'pending' = eigene Bearbeitung noch nicht dorthin geschrieben.
        preview_load: Probelauf fuer "Rekordbox laden" mit diesen Feldern (Vorschau im
        DJ-Editor) -- dieselbe Rechnung wie nach _post_dj_rekordbox() "load" (Bearbeitung
        verworfen, festgehaltener Stand = Live-Stand), schreibt aber nichts. Leere Liste:
        der heutige Stand, ebenfalls ohne zu schreiben (_get_dj_history())."""
        source = str(cfg.get("beatgrid_source") or "fallback")
        state = rekordbox_mod.track_state(path)
        # Festgehaltener Stand mit alter Lesart, Rekordbox unveraendert: still nachlesen.
        reread = None
        if state.get("available") and state.get("present") and preview_load is None:
            conn = db_mod.connect(cfg)
            try:
                snap = db_mod.get_rb_snapshot(conn, path)
            finally:
                conn.close()
            rb_stamp = rekordbox_mod.track_stamp(path)
            reread = _rb_snapshot_reread(snap, state, rb_stamp) if snap else None
            if reread is not None:
                with self.lock:
                    conn = db_mod.connect(cfg)
                    try:
                        # Unter dem Lock frisch: Abgleich-Stand mit der alten Lesart als Bruecke.
                        old = db_mod.get_rb_snapshot(conn, path)
                        base = db_mod.get_dj_base(conn, path)
                        moved = _phrases_follow_reread(conn, path, old, state)
                        if _base_follow_reread(base, old, state, rb_stamp) or moved:
                            db_mod.save_dj_track(conn, path, moved, base, auto_lock=False)
                        db_mod.save_rb_snapshot(conn, path, reread)
                    finally:
                        conn.close()
            else:
                # Hat Rekordbox nur neu gerundet (Nachanalyse, z. B. fuer die RGB-Wellenform
                # eines hinzugefuegten Tracks), still nachziehen -- festgehaltener Stand UND
                # Abgleich-Stand einer Bearbeitung, unabhaengig davon, ob schon "changed"
                # vermerkt ist (nach dem Hinzufuegen steht dort noch nichts).
                with self.lock:
                    conn = db_mod.connect(cfg)
                    try:
                        snap = db_mod.get_rb_snapshot(conn, path)
                        base = db_mod.get_dj_base(conn, path)
                        if _rb_reround_settle(snap, state, base):
                            if snap:
                                db_mod.save_rb_snapshot(conn, path, snap)
                            if base["rb"]:
                                db_mod.save_dj_track(conn, path, {}, base)
                    finally:
                        conn.close()
        # Fehlt der eigene Stand, gilt Rekordbox' Grid ab jetzt als TrackTabs (gridstore);
        # eine fruehere Uebernahme folgt einer neuen Lesart.
        if preview_load is None:
            gridstore.seed_from_rekordbox(cfg, path, self.lock, state,
                                          refresh=bool(reread and reread.get("reread_grid")))
        conn = db_mod.connect(cfg)
        try:
            edits = db_mod.get_dj_track(conn, path)
            base = db_mod.get_dj_base(conn, path)
            locks = db_mod.dj_locks(conn, path)
            own_row = db_mod.get_phrases(conn, path)
            stored = own_row if source != "rekordbox" else None
            snap = db_mod.get_rb_snapshot(conn, path)
            duration = db_mod.duration_of(conn, path)
            # Offener Auto-Cue-Vorschlag; gehoert er zu einem anderen Beatgrid, nur "stale".
            proposal = db_mod.autocue_proposals(conn, path).get(path) if preview_load is None else None
            if proposal and proposal.pop("beats", None) != _dj_hash(gridstore.own_inputs(conn, path)["beats"]):
                proposal = {"stale": True}
        finally:
            conn.close()
        if preview_load:
            # Wie "load": Bearbeitung weg, festgehaltener Stand folgt dem Live-Stand.
            edits = dict(edits)
            snap = dict(snap) if snap else None
            for f in preview_load:
                edits[f] = None
                if snap is not None:
                    snap[f] = None
        use_rb = source != "tracktab"

        # Festgehaltener Stand vor dem Live-Stand: Aenderungen in Rekordbox kommen nur per Knopf.
        def rb_value(field):
            if not use_rb:
                return []
            return snap[field] if snap and snap[field] is not None else state[field]

        rb_grid, rb_phrases, rb_cues = rb_value("grid"), rb_value("phrases"), rb_value("cues")

        lead = 0.0
        if rb_grid or rb_phrases or rb_cues:
            try:
                lead = self._wave_lead(path, cfg)
            except Exception:                          # noqa: BLE001
                lead = 0.0

        # Eigener Stand, der aus Rekordbox uebernommen ist, heisst "tracktab_rb": er muss
        # beim Rekordbox-Update nicht zurueck (dj.js schreibt nur Bearbeitetes und "tracktab").
        def own_source(origin):
            return "tracktab_rb" if origin == gridstore.ORIGIN_REKORDBOX else "tracktab"

        beats, grid_source = [], None
        if rb_grid:
            beats = gridstore.beats_to_own(rb_grid, lead)
            grid_source = "rekordbox"
        elif stored and stored["beats"]:
            beats, grid_source = stored["beats"], own_source(gridstore.grid_origin(stored))
        phrases, phrase_source = [], None
        if rb_phrases:
            phrases = gridstore.phrases_to_own(rb_phrases, lead)
            phrase_source = "rekordbox"
        elif stored and stored["phrases"]:
            phrases, phrase_source = stored["phrases"], own_source(gridstore.phrases_origin(stored))
        cues = gridstore.cues_to_own(rb_cues, lead)

        grid_edit = edits["grid"]
        grid_beats = (grid_edit or {}).get("beats") or [] if grid_edit is not None else beats
        phrase_items = gridstore.phrases_within(edits["phrases"] if edits["phrases"] is not None else phrases,
                                                grid_beats, duration)
        # Herkunft fuer die Anzeige: eine Messung mit apply liegt auch in dj_track ("edited"),
        # ist aber keine Bearbeitung von Hand. Die Sperre zaehlt hier nicht: von Hand oder durch
        # "Rekordbox Update" gesperrt bleibt eine Messung eine Messung.
        def shown_origin(field, by_hand, origin, src):
            if edits[field] is None:
                return src
            return "edited" if by_hand else own_source(origin)

        grid_origin = shown_origin("grid", gridstore.grid_hand_edited(edits, own_row),
                                   gridstore.grid_origin(own_row), grid_source)
        phrases_origin = shown_origin("phrases", gridstore.phrases_hand_edited(edits, own_row, False),
                                      gridstore.phrases_origin(own_row), phrase_source)
        cues_source = "rekordbox" if cues else None
        hashes = _dj_rb_hashes(state)
        tag_diff = rekordbox_mod.tag_diff_map(_tag_rows(cfg, path)).get(path, []) if state["present"] else []
        return {
            "ok": True,
            "locks": locks,
            "grid": {"beats": grid_beats,
                     "segments": (grid_edit or {}).get("segments"),
                     "locked": bool((grid_edit or {}).get("locked")),
                     "edited": grid_edit is not None, "source": grid_source, "origin": grid_origin},
            "phrases": {"items": phrase_items,
                        "edited": edits["phrases"] is not None, "source": phrase_source,
                        "origin": phrases_origin,
                        "uncertain": bool(phrases_origin == "tracktab" and own_row and own_row["uncertain"])},
            "cues": {"items": edits["cues"] if edits["cues"] is not None else cues,
                     "edited": edits["cues"] is not None, "source": cues_source,
                     "origin": "edited" if edits["cues"] is not None else cues_source},
            "rekordbox": {
                "available": state["available"], "present": state["present"], "analysed": state["analysed"],
                "changed": [f for f in db_mod.DJ_TRACK_FIELDS
                            if (edits[f] is not None and f in base["rb"] and base["rb"][f] != hashes[f])
                            or (edits[f] is None and use_rb and state["available"] and snap
                                and snap[f] is not None and snap["seen"].get(f) != hashes[f])],
                "pending": [f for f in db_mod.DJ_TRACK_FIELDS
                            if edits[f] is not None and base["pushed"].get(f) != _dj_hash(edits[f])]
                           + (["tags"] if state["present"] and _tag_update_needed(tag_diff) else [])
                           + (["vocals"] if state["present"] and vocals_mod.pending(cfg, path) else []),
                "notes": ["bpm_half"] if state["present"] and "bpm_half" in tag_diff else [],
                "tag_fields": [f for f in tag_diff if f != "bpm_half"] if state["present"] else [],
            },
            "palettes": rekordbox_mod.cue_palettes(),
            "autocue": proposal,
        }

    def _get_dj_track(self) -> None:
        """Beatgrid, Phrasen und Cues eines Tracks fuer den DJ-Editor. Kein
        self.lock: reine Lesezugriffe, die Wellenform rechnet ausserhalb."""
        path = self._query().get("path", "")
        if not path or not self._authorize_fast(path):
            self._reject_missing(path)
            return
        self._json(self._dj_track_payload(path, cfgmod.load()))

    def _get_dj_rb_preview(self) -> None:
        """Vorschau fuer "Aus Rekordbox uebernehmen" im DJ-Editor: derselbe Payload wie
        /api/dj-track, so wie er nach dem Laden der Felder 'fields' (Komma-Liste) waere.
        Schreibt nichts, kein self.lock."""
        q = self._query()
        path = q.get("path", "")
        if not path or not self._authorize_fast(path):
            self._reject_missing(path)
            return
        fields = [f for f in str(q.get("fields") or "").split(",") if f in db_mod.DJ_TRACK_FIELDS]
        self._json(self._dj_track_payload(path, cfgmod.load(), preview_load=fields or list(db_mod.DJ_TRACK_FIELDS)))

    def _get_dj_history(self) -> None:
        """Historie eines Tracks (djhistory.read()) samt heutigem Stand: woher Beatgrid,
        Phrasen und Cues kommen und von wann sie sind. Kein self.lock, liest nur.
        sources=1 (Zeilenmenue, kein Editor offen): dazu die Quelle je Feld."""
        q = self._query()
        path = q.get("path", "")
        if not path or not self._authorize_fast(path):
            self._reject_missing(path)
            return
        cfg = cfgmod.load()
        conn = db_mod.connect(cfg)
        try:
            state = db_mod.dj_state_times(conn, path)
        finally:
            conn.close()
        out = {"ok": True, "state": state, **djhistory.read(path, cfg)}
        if q.get("sources") == "1":
            # Leere Liste statt None: Stand wie im Editor, aber ohne etwas zu schreiben.
            now = self._dj_track_payload(path, cfg, preview_load=[])
            out["sources"] = {f: now[f]["origin"] for f in db_mod.DJ_TRACK_FIELDS}
        self._json(out)

    def _get_dj_vocals(self) -> None:
        """Vocal-Leiste des DJ-Editors (vocals.payload()). Eigener Endpunkt statt Teil von
        /api/dj-track: nach einer Messung oder einer neuen Einstellung laedt der Editor
        nur sie nach. Liest bei geaendertem Rekordbox-Stand dessen Daten frisch."""
        path = self._query().get("path", "")
        if not path or not self._authorize_fast(path):
            self._reject_missing(path)
            return
        self._json({"ok": True, **vocals_mod.payload(cfgmod.load(), path, self.lock)})

    def _vocals_paths(self, body: dict) -> list[str]:
        """Freigegebene Pfade mit DB-Zeile aus body["paths"], Reihenfolge bleibt."""
        out, seen = [], set()
        for p in body.get("paths") or []:
            if isinstance(p, str) and p not in seen and self._authorize_path(p)[0] is not None \
                    and os.path.isfile(p):
                seen.add(p)
                out.append(p)
        return out

    def _post_vocals(self) -> None:
        """Acapella-Analyse fuer die Vocal-Leiste (vocals.VocalsJob). {paths, force, dry}:
        ohne force bleiben Tracks mit aktueller eigener Messung aussen vor; dry liefert
        nur die Zahlen fuer die Rueckfrage. Gerechnet wird im Stem-Prozess, gespeichert
        unter kurzem self.lock, kein _rebuild() (nicht im Report)."""
        body = self._json_payload()
        if body is None:
            return
        cfg = cfgmod.load()
        if not stems_mod.available():
            self._json({"ok": False, "error": "no_model"}, 409)
            return
        paths = self._vocals_paths(body)
        conn = db_mod.connect(cfg)
        try:
            current = {p for p in paths
                       if vocals_mod.is_current(db_mod.vocals_get(conn, p)
                                                .get(vocals_mod.ORIGIN_TRACKTAB, {}).get("stamp"))}
        finally:
            conn.close()
        todo = paths if body.get("force") else [p for p in paths if p not in current]
        info = {"total": len(paths), "current": len(current), "todo": len(todo),
                "seconds_per_track": vocals_mod.JOB.seconds_per_track()}
        if body.get("dry"):
            self._json({"ok": True, **info, "running": vocals_mod.JOB.status()["running"]})
            return
        if not todo:
            self._json({"ok": True, "started": False, **info})
            return
        started = vocals_mod.JOB.start(cfg, todo, self.lock)
        self._json({"ok": True, "started": started, **info, **vocals_mod.JOB.status()},
                   200 if started else 409)

    def _post_vocals_discard(self) -> None:
        """Eigene Acapella-Analyse verwerfen -- dann gelten wieder Rekordbox' Daten."""
        body = self._json_payload()
        if body is None:
            return
        cfg = cfgmod.load()
        paths = self._vocals_paths(body)
        for p in paths:
            vocals_mod.discard(cfg, p, self.lock)
        self._json({"ok": True, "paths": paths})

    def _get_dj_bpms(self) -> None:
        """Fuer die Spalte BPM der DJ-Liste: das Tempo bearbeiteter Beatgrids und die
        gemerkte Tempo-Spanne je Track, dazu fuer die Spalte Rekordbox die Tracks, deren
        Bearbeitung von Rekordbox abweicht. Unbearbeitete zeigen ohnehin Rekordbox' Daten.
        Der Report kennt nichts davon, deshalb zieht syncMarks() es nach."""
        cfg = cfgmod.load()
        conn = db_mod.connect(cfg)
        try:
            bpms, tempo = db_mod.dj_edited_bpms(conn), db_mod.grid_tempo_map(conn)
            tempo_seq = db_mod.grid_tempo_seq_map(conn)
            tempo_main = db_mod.grid_tempo_main_map(conn)
            grid_bpm = gridstore.fixed_tempos(conn, str(cfg.get("beatgrid_source") or "fallback"))
            rb_changed = db_mod.rb_snapshot_changed_map(conn)
            edited = db_mod.dj_track_edits(conn)
            rb_present = db_mod.rekordbox_paths(conn)
        finally:
            conn.close()
        _dj_rb_compare_load()
        stamps = rekordbox_mod.track_stamps()
        own_diff, reread, settled = {}, False, []
        for p, (e, b) in edited.items():
            d, read = _dj_rb_diff(p, e, b, stamps, settled)
            reread = reread or read
            if d:
                own_diff[p] = d
        if settled:
            # Rekordbox hat nur neu gerundet: Stand still nachziehen (_rb_reround_settle()).
            # Unter dem Lock frisch gelesen und erneut geprueft -- ein "Rekordbox Update",
            # das seit dem Lesen oben fertig wurde, darf nicht ueberschrieben werden.
            with self.lock:
                conn = db_mod.connect(cfg)
                try:
                    for p, state in settled:
                        snap = db_mod.get_rb_snapshot(conn, p)
                        base = db_mod.get_dj_base(conn, p)
                        rb_stamp = stamps.get(p) or rekordbox_mod.track_stamp(p)
                        if not (_base_follow_reread(base, snap, state, rb_stamp)
                                + _rb_reround_settle(snap, state, base)):
                            continue
                        if snap:
                            db_mod.save_rb_snapshot(conn, p, snap)
                            rb_changed[p] = list(snap["changed"])
                        if base["rb"]:
                            db_mod.save_dj_track(conn, p, {}, base)
                finally:
                    conn.close()
        rb_diff = {p: f for p, f in rb_changed.items() if f}
        rb_diff.update(own_diff)
        if reread:
            _dj_rb_compare_save(set(edited))
        # Eigene Acapella-Analyse, die Rekordbox noch nicht hat (nur Tracks in Rekordbox).
        for p in vocals_mod.pending_paths(cfg, rb_present):
            rb_diff[p] = [*rb_diff.get(p, []), "vocals"]
        # Metadaten (Titel, Interpret, ...): TrackTab gegen Rekordbox, ohne eigene Merkung.
        # bpm_half (halbes/doppeltes Tempo) ist nur ein Hinweis, nichts zu uebertragen.
        # rb_tag_fields: welche Metadaten im Einzelnen (Tooltip der Spalte Rekordbox).
        rb_tag_fields = {}
        # Vorher: Sterne, die nur in Rekordbox geaendert wurden, und dessen Play-Zaehler.
        ratings_mod.sync(cfg, self.lock)
        ratings_mod.save_plays(cfg, self.lock)
        for p, fields in rekordbox_mod.tag_diff_map(_tag_rows(cfg)).items():
            extra = (["tags"] if _tag_update_needed(fields) else []) + (["bpm_half"] if "bpm_half" in fields else [])
            rb_diff[p] = [*rb_diff.get(p, []), *extra]
            if _tag_update_needed(fields):
                rb_tag_fields[p] = [f for f in fields if f != "bpm_half"]
        self._json({"bpms": bpms, "tempo": tempo, "tempo_seq": tempo_seq, "tempo_main": tempo_main, "grid_bpm": grid_bpm,
                    "stats": ratings_mod.stats(cfg),
                    "rb_diff": rb_diff, "rb_tag_fields": rb_tag_fields, "cue_counts": {p: list(n) for p, n in _cue_counts(cfg).items()},
                    "rb_compare": str(cfg.get("beatgrid_source") or "fallback") != "tracktab"})

    def _get_dj_pcm(self) -> None:
        """Der ganze Track als 16-Bit-PCM (Stereo, 44,1 kHz) fuer die Wiedergabe im
        DJ-Editor. Nur so laeuft ein Loop lueckenlos (AudioBufferSourceNode, ein
        <audio> muss springen), und der Ton kommt aus derselben ffmpeg-Dekodierung
        wie Wellenform und Analyse: alles liegt auf einer Zeitachse."""
        path = self._query().get("path", "")
        if not path or not self._authorize_fast(path):
            self._reject_missing(path)
            return
        out = subprocess.run(
            [media.ffmpeg_path(), "-v", "error", "-nostdin", "-i", str(path), "-map", "0:a:0",
             "-af", "aformat=channel_layouts=stereo", "-ar", "44100", "-c:a", "pcm_s16le", "-f", "s16le", "-"],
            capture_output=True, timeout=300)
        if out.returncode != 0 and not out.stdout:
            self._fail(out.stderr.decode("utf-8", "replace").strip()[:200] or "Dekodieren fehlgeschlagen", 500)
            return
        self._send(200, out.stdout, "application/octet-stream", {"X-Pcm-Rate": "44100", "X-Pcm-Channels": "2"})

    def _post_dj_tempo(self) -> None:
        """Tempo-Spanne des Beatgrids merken, siehe Tabelle 'grid_tempo'. Nicht im
        Report, syncMarks() zieht sie ueber /api/dj-bpms nach, also kein _rebuild()."""
        try:
            payload = json.loads(self._body(10_000).decode("utf-8"))
            path = str(payload["path"])
            lo = float(payload["lo"]) if payload.get("lo") is not None else None
            hi = float(payload["hi"]) if payload.get("hi") is not None else None
            seq = [round(float(v), 2) for v in payload["seq"]][:64] if payload.get("seq") else None
            main = float(payload["main"]) if payload.get("main") else None
            if any(v is not None and not 0 < v <= 1000 for v in (lo, hi, *(seq or []))) \
                    or (main is not None and not 20 <= main <= 400):       # auch NaN und inf
                raise ValueError("Tempo außerhalb des Bereichs")
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        if not self._authorize_fast(path):
            self._reject_missing(path)
            return
        with self.lock:
            conn = db_mod.connect(cfgmod.load())
            try:
                db_mod.set_grid_tempo(conn, path, lo, hi, seq, main)
            finally:
                conn.close()
        self._json({"ok": True})

    def _post_dj_ramp_fit(self) -> None:
        """Rampen im DJ-Editor zwischen ihren Marken messen (beatgrid.fit_ramps()): {path, segs,
        only: Nummer der Rampe oder null = alle, measure: auch Tempo daneben und Schlagzahl,
        fresh: Schlagzahl bisher nur geschaetzt}.
        Schreibt nichts, der Client uebernimmt. Zeiten auf TrackTabs Achse wie /api/dj-track.
        Dekodieren und Suchen ausserhalb von self.lock."""
        try:
            payload = json.loads(self._body(500_000).decode("utf-8"))
            path = str(payload["path"])
            segs = _clean_dj_grid({"segments": payload["segs"], "beats": []})["segments"]
            only = None if payload.get("only") is None else int(payload["only"])
            if any(b["t"] <= a["t"] for a, b in zip(segs[:-1], segs[1:])):
                raise ValueError("Tempowechsel-Marken nicht in zeitlicher Reihenfolge")
            for a, b in zip(segs[:-1], segs[1:]):
                beats = (a.get("ramp") or {}).get("beats", 0)
                if beats > 4096 or any(not (0 < p[0] < beats and a["t"] < p[1] < b["t"])
                                       for p in (a.get("ramp") or {}).get("anchors", []) if len(p) > 2):
                    raise ValueError("Ungültiger Anker")
            if only is None and sum(bool(s.get("ramp")) for s in segs) > 40:
                raise ValueError("Zu viele Rampen")
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        _row, ok, path = self._authorize_or_relocate(path)
        if not ok:
            self._reject_missing(path)
            return
        try:
            found = beatgrid_mod.fit_ramps(path, segs, only, bool(payload.get("measure")), bool(payload.get("fresh")))
        except Exception as exc:                       # noqa: BLE001
            self._fail(f"Rampe einpassen fehlgeschlagen: {exc}", 500)
            return
        self._json({"ok": True, **found})

    def _post_dj_track(self) -> None:
        """Bearbeitungen aus der DJ-Ansicht speichern. Nur die mitgeschickten
        Felder aendern sich, null setzt eines auf die Quelle zurueck. Liegt nur in
        der Tabelle 'dj_track'; der Report enthaelt die Werte nicht, also kein
        _rebuild(). Beim ersten Bearbeiten eines Felds merkt sich die Zeile den
        Stand von Rekordbox: an ihm erkennt _dj_track_payload() spaetere Aenderungen
        dort. Rekordbox lesen laeuft ausserhalb von self.lock."""
        try:
            payload = json.loads(self._body(2_000_000).decode("utf-8"))
            path = str(payload["path"])
            fields = {}
            if "grid" in payload:
                fields["grid"] = _clean_dj_grid(payload["grid"])
            if "phrases" in payload:
                fields["phrases"] = _clean_dj_phrases(payload["phrases"])
            if "cues" in payload:
                fields["cues"] = _clean_dj_cues(payload["cues"])
            locks = payload.get("locks")
            if locks is not None and not isinstance(locks, dict):
                raise ValueError("locks")
            # Von Auto Cue uebernommen (Editor): was davon in den gespeicherten Cues steht.
            auto = _clean_dj_cues(payload.get("autocue")) or []
            auto = [c for c in auto if any(_same_spot(c, k) for k in fields.get("cues") or [])]
            # Nur beim ersten Speichern nach dem Uebernehmen, fuer den Verlauf (djhistory).
            applied = bool(payload.get("autocue_applied")) and bool(auto)
            # Die Phrasen sind nur mit dem Grid gewandert (dj.js, djTouched()): nicht sperren.
            keep_lock = ("phrases",) if payload.get("phrases_carried") and fields.get("phrases") else ()
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        _row, ok, path = self._authorize_or_relocate(path)
        if not ok:
            self._reject_missing(path)
            return
        cfg = cfgmod.load()
        conn = db_mod.connect(cfg)
        try:
            base = db_mod.get_dj_base(conn, path)
        finally:
            conn.close()
        missing = [f for f, v in fields.items() if v is not None and f not in base["rb"]]
        state = None
        if missing:
            state = rekordbox_mod.track_state(path)
            for f in missing:
                _base_note_rb(base, f, state)
        for f, v in fields.items():
            if v is None:
                _base_drop_rb(base, f)
                base["pushed"].pop(f, None)
        logged = self._autocue_log_new(path, auto, self._own_beats(path, cfg), cfg) if auto else []
        cues_before = None
        if fields.get("cues") is not None:
            cues_before = self._autocue_existing_cues(path, cfg)
            if not cues_before and state and state["cues"]:
                cues_before = None        # nur in Rekordbox, Versatz hier nicht bekannt
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                before, locks_before = db_mod.get_dj_track(conn, path), db_mod.dj_locks(conn, path)
                db_mod.save_dj_track(conn, path, fields, base, keep_lock=keep_lock)
                if auto:
                    db_mod.save_autocue_log(conn, path, logged)
                    db_mod.drop_autocue_proposals(conn, [path])
                if locks is not None:
                    db_mod.set_dj_locks(conn, path, locks)
            finally:
                conn.close()
        changed = djhistory.changes(before, fields, cues_before)
        if changed:
            djhistory.write(path, "autocue_apply" if applied and "cues" in changed else "edit", cfg, changes=changed)
        switched = {f: bool(v) for f, v in (locks or {}).items() if f in locks_before and bool(v) != locks_before[f]}
        if switched:
            djhistory.write(path, "lock", cfg, locks=switched)
        self._json({"ok": True, "path": path})

    @staticmethod
    def _own_beats(path: str, cfg: dict) -> list:
        conn = db_mod.connect(cfg)
        try:
            return gridstore.own_inputs(conn, path)["beats"]
        finally:
            conn.close()

    def _analysis_locks(self, path: str, cfg: dict) -> dict:
        """In der DJ-Ansicht bearbeitet oder von Hand gesperrt, je Beatgrid und Phrasen:
        die Analyse laesst das Gesperrte aus. Genre und Stimmung nicht, die beruehren
        nichts davon. Kein self.lock, reiner Lesezugriff."""
        conn = db_mod.connect(cfg)
        try:
            return db_mod.dj_locks(conn, path)
        finally:
            conn.close()

    def _post_dj_rekordbox(self) -> None:
        """Abgleich mit Rekordbox fuer EINEN Track, ausgeloest ueber die Knoepfe im
        DJ-Editor. action: "load" (Bearbeitungen verwerfen, es gilt wieder Rekordbox),
        "keep" (Abweichung gesehen, eigene Fassung behalten), "update" (eigene Fassung
        nach Rekordbox schreiben), "add" (Track in die Sammlung aufnehmen).
        Schreiben geht ueber _rekordbox_lock, nie unter self.lock."""
        try:
            payload = json.loads(self._body(100_000).decode("utf-8"))
            path, action = str(payload["path"]), str(payload["action"])
            names = [f for f in (payload.get("fields") or db_mod.DJ_TRACK_FIELDS)
                     if f in (*db_mod.DJ_TRACK_FIELDS, "tags", "vocals")]
            session = str(payload.get("session") or "")
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        row, ok, path = self._authorize_or_relocate(path)
        if not ok:
            self._reject_missing(path)
            return
        cfg = cfgmod.load()
        result: dict = {}
        if action == "add" and rekordbox_mod.track_state(path)["present"]:
            # Schon in der Sammlung (Sammelaktion mit gemischter Auswahl): nichts
            # schreiben, auch keine Sicherung der master.db.
            result = {"added": False, "written": [], "skipped": []}
        elif action in ("update", "add"):
            with rekordbox_mod.backup_session(session):
                done = self._dj_write_rekordbox(path, action, names, row, cfg)
            if done is None:
                return                    # Antwort ist schon raus
            result = done
        elif action not in ("load", "keep"):
            self._fail("Unbekannte Aktion")
            return
        self._dj_rb_after(path, action, names, result, cfg)
        if action == "add":
            self._rebuild(cfg)
        if action == "load":
            # Eine fruehere Uebernahme folgt dem neu geladenen Rekordbox-Stand.
            gridstore.seed_from_rekordbox(cfg, path, self.lock, refresh=True)
        audit_log.log(f"rekordbox-dj-{action}", path, ",".join(result.get("written", names)))
        self._json({"ok": True, **result, **self._dj_track_payload(path, cfg)})

    def _dj_rb_after(self, path: str, action: str, names: list, result: dict, cfg: dict) -> None:
        """Nacharbeit nach einem Abgleich (load/keep/update/add): Pruefsummen in rb_base,
        Analyse-Sperren, rb_snapshot, Praesenz-Cache. Gemeinsam fuer DJ-Knoepfe und
        Playlist-Weg. Liest Rekordbox ohne Lock, schreibt unter self.lock."""
        state = rekordbox_mod.track_state(path)
        # Stand direkt nach dem eigenen Schreiben: der festgehaltene Stand gilt danach fuer
        # genau diesen Stempel, sonst zaehlte der Abgleich-Dialog den Track beim naechsten
        # Mal als "in Rekordbox geaendert" (jedes eigene Schreiben aendert Zaehler oder
        # ANLZ-Eintraege). Abweichungen anderer Felder haelt _rb_snapshot_sync() weiter
        # in changed fest, die gehen dadurch nicht verloren.
        rb_stamp = _rb_stamp(rekordbox_mod.track_stamp(path))
        hashes = _dj_rb_hashes(state)
        # Beim Schreiben des Grids mitgenommene Phrasen (rekordbox._carry_pssi()) sind
        # TrackTabs Werk, keine Aenderung in Rekordbox -- ausser dort ist schon eine offen.
        carried = [f for f in result.get("carried", []) if f not in result.get("written", [])]
        if "vocals" in result.get("written", []):
            # Vocal-Daten fuehren ihren Abgleich-Stand selbst (Tabelle vocals, Spalte pushed).
            vocals_mod.after_push(cfg, path, self.lock)
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                base = db_mod.get_dj_base(conn, path)
                edits = db_mod.get_dj_track(conn, path)
                if action == "load":
                    for f in names:
                        if f == "tags":
                            continue
                        _base_drop_rb(base, f)
                        base["pushed"].pop(f, None)
                    db_mod.save_dj_track(conn, path, {f: None for f in names if f != "tags"}, base)
                elif action == "keep":
                    for f in names:
                        if f in hashes and edits[f] is not None:
                            _base_note_rb(base, f, state)
                    db_mod.save_dj_track(conn, path, {}, base)
                else:
                    for f in result.get("written", []):
                        if f not in hashes:
                            continue
                        _base_note_rb(base, f, state)
                        if edits[f] is not None:
                            base["pushed"][f] = _dj_hash(edits[f])
                    if carried:
                        held = db_mod.get_rb_snapshot(conn, path)
                        carried = [f for f in carried if f not in ((held or {}).get("changed") or [])]
                    for f in carried:
                        if f in base["rb"]:
                            _base_note_rb(base, f, state)
                    db_mod.save_dj_track(conn, path, {}, base)
                    # Was in Rekordbox steht, soll keine Analyse mehr ueberschreiben.
                    if [w for w in result.get("written", []) if w not in ("tags", "vocals")] and state["analysed"]:
                        db_mod.set_dj_locks(conn, path, {"grid": True, "phrases": True})
                if state["available"] and state["present"]:
                    snap = db_mod.get_rb_snapshot(conn, path)
                    if snap or action == "load":
                        out = _rb_snapshot_sync(
                            snap, state,
                            take=names if action == "load" else [*result.get("written", []), *carried],
                            seen=names if action == "keep" else [])
                        if rb_stamp is not None and action != "keep":
                            out["stamp"] = rb_stamp
                        db_mod.save_rb_snapshot(conn, path, out)
                if action in ("update", "add") and state["present"]:
                    cid = result.get("content_id")
                    db_mod.mark_rekordbox_present(conn, [path], {path: cid} if cid else None)
            finally:
                conn.close()

    def _tag_row(self, path: str):
        """Metadaten-Zeile fuers Schreiben nach Rekordbox, None = nichts zu schreiben."""
        return _tag_rows(cfgmod.load(), path).get(path)

    def _dj_write_rekordbox(self, path: str, action: str, names: list, row, cfg: dict) -> dict | None:
        """Eigene Fassung auf Rekordbox' Zeitachse bringen und schreiben. None = die
        Fehlerantwort ist schon raus."""
        try:
            prep = self._dj_rb_prepare(path, action, names, row, cfg)
        except Exception as exc:                       # noqa: BLE001
            self._fail(f"Wellenform fehlgeschlagen: {exc}", 500)
            return None
        try:
            mytags = _mytag_items(cfg, [path]).get(path)
            with self._rekordbox_lock:
                if action == "add":
                    res = rekordbox_mod.add_track(path, ratings_mod.with_ratings(cfg, {path: row})[path], prep["cues"], beats=prep["beats"],
                                                  phrases=prep["phrases"], lead=prep["lead"],
                                                  audio_start_ms=prep["audio_start_ms"],
                                                  vocals=prep["vocals"], mytags=mytags)
                else:
                    tag_row = self._tag_row(path) if "tags" in names else None
                    res = rekordbox_mod.update_track(path, cues=prep["cues"], beats=prep["beats"],
                                                     phrases=prep["phrases"], tags=tag_row,
                                                     audio_start_ms=prep["audio_start_ms"],
                                                     lead=prep["lead"], row=row, vocals=prep["vocals"],
                                                     mytags=mytags)
            _mytag_base_from_results(cfg, [{"path": path, "mytags": mytags,
                                            "tags": tag_row if action != "add" else None}], {path: res})
            return res
        except rekordbox_mod.RekordboxRunning as exc:
            self._json({"ok": False, "error": str(exc), "sticky": True}, 409)
        except Exception as exc:                       # noqa: BLE001
            self._fail(str(exc), 500)
        return None

    def _rb_lead(self, path: str, cfg: dict) -> float:
        """Versatz zu Rekordbox fuers Schreiben. Ein falscher Wert fuehrt hier zu
        falschen Daten in Rekordbox. Frueher wurde deshalb vor jedem Schreiben neu
        gemessen (ffmpeg, rund 0,4 s je Track); jetzt haengt der gemerkte Wert an
        Rekordbox' Wellenform (rekordbox.lead_stamp() in _wave_lead()): hat Rekordbox
        inzwischen analysiert, passt er nicht mehr und es wird neu gemessen. Derselbe
        Zwischenspeicher wie beim Oeffnen im DJ-Editor."""
        return self._wave_lead(path, cfg)

    def _dj_update_fields(self, path: str, names: list, state: dict, cfg: dict) -> list:
        """Welche Felder "Rekordbox Update" fuer einen Track schreibt: bearbeitete und
        TrackTabs eigene Analyse, die angezeigt wird (Quelle "tracktab"). Dieselbe Regel
        wie djRekordboxRun() mit /api/dj-track, nur ohne Wellenform/Versatz."""
        source = str(cfg.get("beatgrid_source") or "fallback")
        use_rb = source != "tracktab"
        conn = db_mod.connect(cfg)
        try:
            edits = db_mod.get_dj_track(conn, path)
            stored = db_mod.get_phrases(conn, path) if source != "rekordbox" else None
            snap = db_mod.get_rb_snapshot(conn, path)
        finally:
            conn.close()

        def rb_value(field):
            if not use_rb:
                return []
            return snap[field] if snap and snap[field] is not None else state.get(field) or []

        own = {
            "grid": (not rb_value("grid") and bool(stored and stored["beats"])
                     and gridstore.grid_origin(stored) != gridstore.ORIGIN_REKORDBOX),
            "phrases": (not rb_value("phrases") and bool(stored and stored["phrases"])
                        and gridstore.phrases_origin(stored) != gridstore.ORIGIN_REKORDBOX),
            "cues": False,
        }
        out = [f for f in names if edits[f] is not None or own.get(f)]
        if _tag_update_needed(rekordbox_mod.tag_diff_map(_tag_rows(cfg, path)).get(path, [])):
            out.append("tags")
        # Eigene Acapella-Analyse, die noch nicht (so) in Rekordbox steht.
        if vocals_mod.pending(cfg, path):
            out.append("vocals")
        return out

    def _post_dj_rekordbox_batch(self) -> None:
        """"Rekordbox Update" fuer viele Tracks in einem Aufruf: einmal oeffnen, einmal
        sichern (backup_session), je Track eine Transaktion (rekordbox.update_tracks()).
        Der Client schickt Abschnitte von einigen Tracks und dasselbe "session"-Token
        fuer die ganze Aktion. Messen ohne Lock, Schreiben unter _rekordbox_lock."""
        payload = self._json_payload()
        if payload is None:
            return
        paths = [str(p) for p in (payload.get("paths") or []) if p]
        session = str(payload.get("session") or "")
        if not paths or len(paths) > 200:
            self._fail("Keine oder zu viele Tracks angegeben")
            return
        cfg = cfgmod.load()
        names = list(db_mod.DJ_TRACK_FIELDS)
        # unchanged: Teil von skipped, in Rekordbox vorhanden, aber ohne etwas Eigenes in
        # TrackTab. Der Client nennt damit den Grund statt nur "uebersprungen".
        items, skipped, unchanged, errors = [], [], [], {}
        for p in paths:
            row = self._known_file(p)
            if row is None:
                errors[p] = "Datei unbekannt oder nicht mehr vorhanden"
                continue
            state = rekordbox_mod.track_state(p)
            if not state.get("available"):
                errors[p] = f"Rekordbox nicht lesbar: {state.get('error') or 'unbekannter Grund'}"[:300]
                continue
            fields = self._dj_update_fields(p, names, state, cfg) if state.get("present") else []
            if not fields:
                skipped.append(p)
                if state.get("present"):
                    unchanged.append(p)
                continue
            try:
                prep = self._dj_rb_prepare(p, "update", fields, row, cfg)
            except Exception as exc:                 # noqa: BLE001
                errors[p] = f"Wellenform fehlgeschlagen: {exc}"[:300]
                continue
            items.append({"path": p, **prep, "fields": fields, "row": row,
                          "tags": self._tag_row(p) if "tags" in fields else None})
        mytag_of = _mytag_items(cfg, [it["path"] for it in items])
        for it in items:
            it["mytags"] = mytag_of.get(it["path"])
        result = {"results": {}, "errors": {}, "stopped": ""}
        if items:
            try:
                with rekordbox_mod.backup_session(session), self._rekordbox_lock:
                    result = rekordbox_mod.update_tracks(items)
                _mytag_base_from_results(cfg, items, result["results"])
            except rekordbox_mod.RekordboxRunning as exc:
                self._json({"ok": False, "error": str(exc), "sticky": True}, 409)
                return
            except Exception as exc:                 # noqa: BLE001
                self._fail(str(exc), 500)
                return
        fields_of = {it["path"]: it["fields"] for it in items}
        for p, res in result["results"].items():
            self._dj_rb_after(p, "update", fields_of.get(p, names), res, cfg)
            audit_log.log("rekordbox-dj-update", p, ",".join(res.get("written", [])))
        done = [p for p, res in result["results"].items() if res.get("written")]
        skipped += [p for p, res in result["results"].items() if not res.get("written")]
        # Geschrieben, aber ohne Grid/Phrasen (kein bekannter Versatz, siehe _dj_rb_prepare()).
        partial = {p: res["skipped"] for p, res in result["results"].items()
                   if res.get("written") and res.get("skipped")}
        self._json({"ok": True, "done": done, "skipped": skipped, "unchanged": unchanged, "partial": partial,
                    "errors": {**errors, **result["errors"]}, "stopped": result["stopped"]})

    def _dj_rb_prepare(self, path: str, action: str, names: list, row, cfg: dict,
                       own_cues: list | None = None) -> dict:
        """TrackTabs Fassung (Bearbeitung, sonst eigene Analyse) auf Rekordbox' Zeitachse:
        {cues, beats, phrases, lead (Samples, nur bei "add"), audio_start_ms}. Ohne Lock,
        misst den Versatz (ffmpeg). Gemeinsam fuer DJ-Knoepfe und Playlist-Weg
        (_post_rekordbox_add_playlist()). Wirft bei einem Messfehler."""
        names = [n for n in names if n != "tags"]          # Metadaten brauchen weder Grid noch Versatz
        if action == "update" and not names:
            return {"cues": None, "beats": None, "phrases": None, "lead": None, "audio_start_ms": 0,
                    "vocals": None}
        conn = db_mod.connect(cfg)
        try:
            edits = db_mod.get_dj_track(conn, path)
            stored = db_mod.get_phrases(conn, path)
            length = db_mod.duration_of(conn, path)
        finally:
            conn.close()
        # Beim Neuanlegen gibt es nichts zu messen, dort gilt die Regel aus dem Dateikopf.
        # Ebenso fuer einen Track, den Rekordbox nie analysiert hat (keine PWV3, an der
        # _rb_lead() messen koennte, die Messung lieferte 0): rekordbox.update_track()
        # legt mit diesem lead die Analysedateien selbst an, wie beim Neuanlegen.
        lead_samples = None
        fresh = action == "add"
        if action == "update" and any(n in names for n in ("grid", "phrases")):
            st = rekordbox_mod.track_state(path)
            fresh = bool(st.get("available") and st.get("present") and not st.get("analysed"))
        if fresh:
            info = row if row is not None else vars(probe_mod.probe(path))
            lead_samples = anlzwrite_mod.lead_samples(path, info["codec_family"] or "")
        if lead_samples is not None:
            lead = lead_samples / (info["sample_rate"] or 44100)
        else:
            lead = self._rb_lead(path, cfg)

        def rb_time(t):
            return round(float(t) + lead, 4)

        # Ohne Bearbeitung zaehlt die eigene Analyse. Was aus Rekordbox stammt und
        # unveraendert ist, muss nicht zurueck.
        grid = edits["grid"]
        phrases = edits["phrases"] if edits["phrases"] is not None else (stored or {}).get("phrases") or None
        beats = None
        if "grid" in names:
            if grid is not None:
                beats = _dj_beats_with_tempo(grid.get("beats") or [], grid.get("segments") or [], lead,
                                             float((stored or {}).get("bpm") or 0))
            elif stored and stored["beats"]:
                beats = _dj_beats_with_tempo(stored["beats"], [], lead, float(stored.get("bpm") or 0))
            beats = beats or None
        phrase_items = None
        if "phrases" in names and phrases:
            own_beats = (grid or {}).get("beats") if grid is not None else (stored or {}).get("beats")
            phrases = gridstore.phrases_within(phrases, own_beats or [], length)
            phrase_items = [{**p, "start": rb_time(p["start"]), "end": rb_time(p["end"])} for p in phrases]
        cue_items = None
        # own_cues: Cues auf TrackTabs Achse, wenn es keine Bearbeitung gibt (Ersetzen
        # beim Formatwechsel: die Cues des alten Rekordbox-Eintrags, umgerechnet).
        cue_source = edits["cues"] if edits["cues"] is not None else own_cues
        if "cues" in names and cue_source is not None:
            bpm_at = _dj_tempo_lookup(grid, stored)
            # Rekordbox kennt keine Cues vor dem Ton (68.566 eigene Cues gelesen, keiner
            # negativ): sie landen dort, wo _grid_from_start() den ersten Schlag hinlegt.
            audio_start = round(lead, 4)
            duration = (row["duration_s"] if row is not None else 0) or 0

            def cue_time(t):
                moved = max(audio_start, rb_time(t))
                return min(moved, round(duration + lead, 4)) if duration else moved

            cue_items = [{**c, "position_s": cue_time(c["position_s"]),
                          "loop_s": rb_time(c["loop_s"]) if c.get("loop_s") is not None else None,
                          "bpm": bpm_at(c["position_s"])} for c in cue_source]
        # Eigene Acapella-Analyse (vocals.py): beim Update nur auf Anforderung, beim
        # Neuanlegen immer, wenn es eine gibt.
        vocal_levels = None
        if "vocals" in names or action == "add":
            vocal_levels = vocals_mod.levels_for_rekordbox(cfg, path, lead)
        return {"cues": cue_items, "beats": beats, "phrases": phrase_items,
                "lead": lead_samples, "audio_start_ms": int(round(lead * 1000)),
                "vocals": vocal_levels}

    def _post_phrases(self) -> None:
        """Beatgrid und Phrasen messen (phrases.py) -- fuer EINEN Pfad, je Datei
        ein Aufruf wie /api/genremood. Geht nur in die Tabelle 'phrases', nie in
        die Datei; der Report enthaelt die Werte nicht, also kein _rebuild().

        Messen (ffmpeg + onnxruntime, 2-4 s) laeuft AUSSERHALB von self.lock."""
        try:
            payload = json.loads(self._body(100_000).decode("utf-8"))
            path = str(payload["path"])
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        if not phrases_mod.available():
            self._json({"ok": True, "status": "unavailable"})
            return
        _row, ok, path = self._authorize_or_relocate(path)
        if not ok:
            self._reject_missing(path)
            return
        try:
            result = self._measure_phrases(path, cfgmod.load(), str(payload.get("what") or "both"),
                                           bool(payload.get("apply")), payload.get("mode"))
        except Exception as exc:                       # noqa: BLE001
            errlog.log(f"Beatgrid/Phrasen {path}", exc)
            self._fail(f"Analyse fehlgeschlagen: {exc}", 500)
            return
        self._json(result)

    def _measure_phrases(self, path: str, cfg: dict, what: str, apply: bool, mode=None) -> dict:
        """Kern von /api/phrases, auch fuer /api/autocue (Track ohne jedes Grid).
        Antwort wie der Endpunkt; Messfehler gehen als Ausnahme an den Aufrufer.
        Jeder Lauf steht im Verlauf des Tracks (djhistory), auch einer ohne Ergebnis."""
        try:
            out = self._measure_phrases_run(path, cfg, what, apply, mode)
        except Exception as exc:
            djhistory.write(path, "measure", cfg, what=what, status="error", error=str(exc)[:300])
            raise
        found = out.pop("found", {})
        djhistory.write(path, "measure", cfg, what=what, status=out["status"], **found)
        return out

    def _measure_phrases_run(self, path: str, cfg: dict, what: str, apply: bool, mode) -> dict:
        # what: was gemessen werden soll; Gesperrtes faellt heraus.
        locks = self._analysis_locks(path, cfg)
        wanted = {"grid", "phrases"} if what == "both" else {what} & {"grid", "phrases"}
        wanted = {f for f in wanted if not locks[f]}
        if not wanted:
            return {"ok": True, "status": "locked", "path": path}
        minutes = int(cfg.get("bpmkey_max_minutes") or 10)
        mode = str(mode or cfg.get("phrase_grid_mode") or "auto")
        current = None
        # Nur Phrasen gewuenscht und ein Grid vorhanden: auf genau diesem messen, statt ein
        # eigenes zu suchen und die Phrasen danach einrasten zu lassen. Findet
        # beatgrid.analyse() kein Tempo (Uebergaenge, Tempowechsel), gibt es trotzdem
        # Phrasen, sobald das Grid von Hand gesetzt ist. Ebenso, wenn Grid UND Phrasen
        # gewuenscht waren, aber kein Tempo zu finden ist ("no_tempo" in der Antwort).
        no_tempo = False

        def on_grid(grid):
            tempo = gridstore.beats_with_tempo(grid["beats"], grid.get("segments") or [], 0.0)
            return phrases_mod.analyse_on_grid(path, tempo, minutes * 60)

        try:
            result = None
            if "grid" not in wanted:
                current = self._dj_track_payload(path, cfg)
                if current["grid"]["beats"]:
                    result = on_grid(current["grid"])
            if result is None:
                result = phrases_mod.analyse(path, mode, minutes * 60)
            if result is None and "phrases" in wanted:
                current = current or self._dj_track_payload(path, cfg)
                if current["grid"]["beats"]:
                    result = on_grid(current["grid"])
                    wanted, no_tempo = {"phrases"}, result is not None
        except phrases_mod.TooLongError:
            return {"ok": True, "status": "skipped", "reason": "too_long", "minutes": minutes}
        if not result or ("phrases" in wanted and not result["phrases"]):
            return {"ok": True, "status": "none", "path": path}
        # Grid und Phrasen gehoeren zusammen: neue Phrasen rasten auf dem bestehenden Grid
        # ein, ein neues Grid nimmt bestehende Phrasen mit, auch gesperrte. apply (DJ-Ansicht):
        # das Ergebnis gilt sofort als Stand des Tracks, ohne zu sperren.
        fields: dict = {}
        if apply or wanted != {"grid", "phrases"}:
            current = current or self._dj_track_payload(path, cfg)
            # Neues Grid mit Tempowechseln: bisherige Phrasen passen nicht mehr dazu, mitnehmen
            # verschoebe sie nur. Dann gelten die aus demselben Messgang, ausser sie sind gesperrt.
            if apply and wanted == {"grid"} and not locks["phrases"] and result["changes"] \
                    and result["phrases"] and current["phrases"]["items"]:
                wanted = {"grid", "phrases"}
            if "grid" not in wanted and current["grid"]["beats"]:
                beats, segments = current["grid"]["beats"], current["grid"].get("segments") or []
                # Erst einrasten, dann an die Rampen: deren Rand muss nicht auf Takt 1 liegen.
                snapped = _snap_phrases(result["phrases"], beats, True)
                result = {**result, "phrases": gridstore.phrases_at_ramps(snapped, beats, segments)}
            if apply:
                if "grid" in wanted:
                    fields["grid"] = {"segments": None, "locked": False, "beats": result["beats"]}
                if "phrases" in wanted:
                    fields["phrases"] = result["phrases"]
                elif current["phrases"]["items"]:
                    fields["phrases"] = _snap_phrases(current["phrases"]["items"], result["beats"], False)
        rb_state = rekordbox_mod.track_state(path) if fields else None
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                # Waehrend der Messung von Hand bearbeitet oder gesperrt: das geht vor.
                locks = db_mod.dj_locks(conn, path)
                if any(locks[f] for f in wanted):
                    return {"ok": True, "status": "locked", "path": path}
                db_mod.save_phrases(conn, path, _merge_phrase_result(db_mod.get_phrases(conn, path), result, wanted))
                if fields:
                    base = db_mod.get_dj_base(conn, path)
                    for f in fields:
                        if f not in base["rb"]:
                            _base_note_rb(base, f, rb_state)
                    db_mod.save_dj_track(conn, path, fields, base, auto_lock=False)
            finally:
                conn.close()
        # found: nur fuer den Verlauf, _measure_phrases() nimmt es wieder heraus.
        found: dict = {"fields": sorted(wanted), "applied": bool(fields),
                       "uncertain": bool(result["uncertain"]), "no_tempo": no_tempo}
        if "grid" in wanted:
            found["grid"] = djhistory.grid_info({"beats": result["beats"]})
        if "phrases" in wanted:
            found["phrases"] = len(result["phrases"])
        return {"ok": True, "status": "done", "path": path, "uncertain": result["uncertain"],
                "no_tempo": no_tempo, "found": found}

    def _autocue_inputs(self, path: str, cfg: dict) -> dict:
        """Grid und Phrasen fuer Auto Cue: TrackTabs eigener Stand (Bearbeitung, dann
        Tabelle 'phrases'), unabhaengig von beatgrid_source. Fehlt er, wird Rekordbox'
        Stand vorher als eigener uebernommen (gridstore) -- dasselbe sieht das Training.
        Rueckgabe: beats, segments, phrases, bpm, loaded (aus Rekordbox uebernommene Felder)."""
        loaded = gridstore.seed_from_rekordbox(cfg, path, self.lock)
        conn = db_mod.connect(cfg)
        try:
            own = gridstore.own_inputs(conn, path)
        finally:
            conn.close()
        return {"beats": own["beats"], "segments": own["segments"], "phrases": own["phrases"],
                "phrases_edited": own["phrases_origin"] == "edited", "bpm": own["bpm"], "loaded": loaded}

    def _autocue_existing_cues(self, path: str, cfg: dict) -> list:
        """Cues, die der Track vor einem Auto-Cue-Lauf hat, auf TrackTabs Zeitachse:
        Bearbeitung aus der DJ-Ansicht, sonst Rekordbox-Stand minus Versatz. Ohne
        messbaren Versatz leer (dann wird wie frueher alles protokolliert)."""
        conn = db_mod.connect(cfg)
        try:
            edits = db_mod.get_dj_track(conn, path)["cues"]
            snap = db_mod.get_rb_snapshot(conn, path)
        finally:
            conn.close()
        if edits is not None:
            return list(edits)
        snap_cues = (snap or {}).get("cues") or []
        if not snap_cues:
            return []
        try:
            return gridstore.cues_to_own(snap_cues, gridstore.rekordbox_lead(path))
        except Exception as exc:                              # noqa: BLE001
            errlog.quiet("server.autocue_existing_cues", exc)
            return []

    def _post_autocue(self) -> None:
        """Auto Cue fuer EINEN Pfad (app/autocue/). apply (Sammelaktion): hat der Track noch
        keine Cues, gleich speichern ("saved"), sonst als Vorschlag ablegen ("proposed") --
        vorhandene Cues ersetzt nur der Nutzer selbst. Ohne apply nur zurueckgeben, der
        DJ-Editor zeigt die Vorschau und uebernimmt mit Rueckgaengig (/api/dj-track,
        Feld autocue). "unchanged": der Track hat genau diese Cues schon. Gespeichert wird
        die Cue-Liste komplett, aber nur bei Ergebnissen: eine leere Liste loeschte beim
        naechsten Rekordbox-Update dort alle Cues. Fehlt jedes Grid, misst es vorher
        (wie /api/phrases). dj_track steckt nicht im Report, also kein _rebuild().
        Messen und Analyse laufen AUSSERHALB von self.lock."""
        try:
            payload = json.loads(self._body(100_000).decode("utf-8"))
            path = str(payload["path"])
            apply = bool(payload.get("apply"))
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        if not autocue_mod.available():
            self._json({"ok": True, "status": "unavailable"})
            return
        row, ok, path = self._authorize_or_relocate(path)
        if not ok:
            self._reject_missing(path)
            return
        cfg = cfgmod.load()
        minutes = int(cfg.get("bpmkey_max_minutes") or 10)
        measured = False
        try:
            inputs = self._autocue_inputs(path, cfg)
            if not inputs["beats"] and phrases_mod.available():
                done = self._measure_phrases(path, cfg, "both", True)
                if done["status"] == "skipped":
                    self._json({**done, "path": path})
                    return
                measured = done["status"] == "done"
                inputs = self._autocue_inputs(path, cfg)
            if not inputs["beats"]:
                self._json({"ok": True, "status": "nogrid", "path": path, "measured": measured,
                            "loaded": inputs["loaded"]})
                return
            beats = _dj_beats_with_tempo(inputs["beats"], inputs["segments"] or [], 0.0, inputs["bpm"])
            duration = float((row["duration_s"] if row is not None else 0) or 0)
            result = autocue_mod.analyse(path, beats, inputs["phrases"], duration, cfg, minutes * 60,
                                         phrases_edited=inputs["phrases_edited"])
        except autocue_sources.TooLongError:
            self._json({"ok": True, "status": "skipped", "reason": "too_long", "minutes": minutes, "path": path})
            return
        except Exception as exc:                       # noqa: BLE001
            errlog.log(f"Auto Cue {path}", exc)
            self._fail(f"Auto Cue fehlgeschlagen: {exc}", 500)
            return
        out = {"ok": True, "path": path, "measured": measured, "loaded": inputs["loaded"], **result}
        if result["status"] == "done":
            cues = _clean_dj_cues(result["cues"])
            out["unchanged"] = _same_cues(cues, self._autocue_existing_cues(path, cfg))
            if out["unchanged"]:
                self._autocue_drop_proposals([path], cfg)
            elif not apply:
                # Ein frueher abgelegter Vorschlag ist ueberholt, der neue tritt an seine Stelle.
                self._autocue_propose(path, cues, inputs["beats"], cfg, replace_only=True)
            elif not self._autocue_has_cues(path, cfg) and self._autocue_save(path, cues, inputs["beats"], cfg):
                out["saved"] = True
            else:
                # Vorhandene Cues ueberschreibt die Sammelaktion nie: Vorschlag ablegen.
                self._autocue_propose(path, cues, inputs["beats"], cfg)
                out["proposed"] = True
        elif result["status"] in ("none", "badgrid"):
            # Ein frueherer Vorschlag gilt nicht mehr, auch wenn der Editor gerechnet hat.
            self._autocue_drop_proposals([path], cfg)
        outcome = next((k for k in ("unchanged", "proposed", "saved") if out.get(k)),
                       "preview" if result["status"] == "done" else result["status"])
        autocue_runlog.write(path, outcome, result, autocue_mod.model_dir(cfg), cfg)
        self._json(out)

    def _autocue_has_cues(self, path: str, cfg: dict) -> bool:
        """Hat der Track schon Cues, in TrackTab oder in Rekordbox? Bewusst ohne
        beatgrid_source und ohne den Versatz: im Zweifel gibt es einen Vorschlag statt
        eines Ueberschreibens."""
        conn = db_mod.connect(cfg)
        try:
            edits = db_mod.get_dj_track(conn, path)["cues"]
            snap = db_mod.get_rb_snapshot(conn, path)
            in_rb = conn.execute("SELECT 1 FROM rekordbox WHERE path = ?", (path,)).fetchone() is not None
        finally:
            conn.close()
        if edits is not None:
            return bool(edits)
        if (snap or {}).get("cues"):
            return True
        state = rekordbox_mod.track_state(path)
        return bool(state["cues"]) or (in_rb and not state["available"])

    def _autocue_log_new(self, path: str, cues: list, beats: list, cfg: dict) -> list:
        """Welche der jetzt uebernommenen Auto-Cues ins Protokoll (autocue_log) gehoeren:
        nur Stellen, an denen der Track vorher noch keinen Cue hatte. VOR dem Speichern rufen."""
        from .autocue.training import labels as autocue_labels
        return autocue_labels.new_auto_cues(cues, self._autocue_existing_cues(path, cfg),
                                            autocue_labels.beat_seconds(beats))

    def _autocue_propose(self, path: str, cues: list, beats: list, cfg: dict, replace_only: bool = False) -> None:
        """Ergebnis als Vorschlag ablegen. replace_only: nur, wenn schon einer offen ist."""
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                if not replace_only or db_mod.autocue_proposals(conn, path):
                    db_mod.save_autocue_proposal(conn, path, {"cues": cues, "beats": _dj_hash(beats)})
            finally:
                conn.close()

    def _autocue_save(self, path: str, cues: list, beats: list, cfg: dict) -> bool:
        """Auto-Cue-Ergebnis als Cues des Tracks speichern, samt Herkunftsnachweis fuers
        Training. Ein offener Vorschlag ist damit erledigt. Rekordbox lesen laeuft
        ausserhalb von self.lock -- deshalb unter der Sperre noch einmal nachsehen: hat der
        Nutzer inzwischen im Editor Cues gesetzt, bleibt alles, wie es ist (False)."""
        hashes = _dj_rb_hashes(rekordbox_mod.track_state(path))
        logged = self._autocue_log_new(path, cues, beats, cfg)
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                if db_mod.get_dj_track(conn, path)["cues"]:
                    return False
                base = db_mod.get_dj_base(conn, path)
                base["rb"].setdefault("cues", hashes["cues"])
                db_mod.save_dj_track(conn, path, {"cues": cues}, base, auto_lock=False)
                db_mod.save_autocue_log(conn, path, logged)
                db_mod.drop_autocue_proposals(conn, [path])
                return True
            finally:
                conn.close()

    def _autocue_drop_proposals(self, paths: list, cfg: dict) -> None:
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                db_mod.drop_autocue_proposals(conn, paths)
            finally:
                conn.close()

    def _get_autocue_proposals(self) -> None:
        """Offene Auto-Cue-Vorschlaege aller Tracks, fuer den Zeilen-Hinweis. Ohne
        Pruefung gegen das Beatgrid (die laeuft beim Oeffnen)."""
        conn = db_mod.connect(cfgmod.load())
        try:
            found = db_mod.autocue_proposals(conn)
        finally:
            conn.close()
        self._json({"ok": True, "proposals": [
            {"path": p, "hot": sum(c["kind"] == "hot" for c in d["cues"]),
             "memory": sum(c["kind"] != "hot" for c in d["cues"])} for p, d in found.items()]})

    def _post_autocue_discard(self) -> None:
        """Vorschlag eines Tracks verwerfen, seine Cues bleiben. Uebernommen wird nur im
        DJ-Editor (/api/dj-track, Feld autocue)."""
        try:
            path = str(json.loads(self._body(100_000).decode("utf-8"))["path"])
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        if not self._authorize_fast(path):
            self._reject_missing(path)
            return
        cfg = cfgmod.load()
        self._autocue_drop_proposals([path], cfg)
        djhistory.write(path, "autocue_discard", cfg)
        self._json({"ok": True})

    def _post_genremood(self) -> None:
        """Genre-Vorschlaege, Stimmung und Energie messen (genremood.py) --
        fuer EINEN Pfad (der Client ruft je Datei einmal auf). Ergebnis geht
        immer in die Tabelle 'genremood' (sofern es eine DB-Zeile gibt), in
        die Datei nur nach den Einstellungen genremood_write_*. Einzel-
        pruefungen ohne DB-Zeile bekommen row=None und bauen ihre Zeile aus
        'result'/'fields'. "parts": nur diese Teile ("genre", "mood") uebernehmen
        und in die Datei schreiben; die Tabelle bekommt trotzdem alles Gemessene
        (ein Modelllauf), sonst gaelte der Rest spaeter als schon analysiert.

        Messen (ffmpeg + onnxruntime, mehrere Sekunden) laeuft AUSSERHALB von
        self.lock, wie _post_bpmkey()."""
        try:
            payload = json.loads(self._body(100_000).decode("utf-8"))
            path = str(payload["path"])
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        if not genremood_mod.available():
            self._json({"ok": True, "status": "unavailable", "row": None})
            return
        row, ok, path = self._authorize_or_relocate(path)
        if not ok:
            self._reject_missing(path)
            return

        cfg = cfgmod.load()
        # Gemeinsames Laengenlimit beider Analysen.
        minutes = int(cfg.get("bpmkey_max_minutes") or 10)
        try:
            measured = genremood_mod.restrict(
                genremood_mod.analyse(path, minutes * 60), cfg)
        except genremood_mod.TooLongError:
            self._json({"ok": True, "status": "skipped", "reason": "too_long",
                        "minutes": minutes, "row": None})
            return
        except Exception as exc:                       # noqa: BLE001
            errlog.log(f"Genre/Stimmung {path}", exc)
            self._fail(f"Analyse fehlgeschlagen: {exc}", 500)
            return

        cfg = _only_parts(cfg, payload, ("genre", "mood"))
        result = genremood_mod.restrict(measured, cfg)
        file_mood = tags_mod.read_mood(path)
        # Fremde Woerter im Mood-Feld werden vorher eigene Tags -- die Analyse
        # ueberschreibt sie so nie (db.adopt_mood_field_tags()).
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                edited = db_mod.mood_edit(conn, path)
                own_tags = (db_mod.adopt_mood_field_tags(conn, path, file_mood)
                            if genremood_mod.write_mode(cfg) != "no" else db_mod.user_tags_of(conn, path))
                existing = tags_mod.read_extra(path)
                # Ohne gemessene Stimmung bleibt das Mood-Feld, wie es ist: plan_fields() schriebe
                # sonst nur die eigenen Tags und verwuerfe die Stimmungen daneben.
                fields = {} if not cfg.get("measure_mood", True) else genremood_mod.plan_fields(
                    cfg, result, existing, file_mood, edited, own_tags)
                entry = commentfield_mod.after_analysis(conn, cfg, path, existing, fields,
                                                        energy=result["energy"],
                                                        moods=result["moods"] if cfg.get("measure_mood", True) else None)
            finally:
                conn.close()
        new_issues = None
        if fields:
            try:
                tags_mod.write_tags(path, fields)
            except tags_mod.TagError as exc:
                self._fail(str(exc), 500)
                return
            audit_log.log("genremood", path, ", ".join(sorted(fields)))
            new_issues = taganomaly_mod.detect(
                path, (row["codec_family"] if row else "") or "")
        base = {"ok": True, "status": "written" if fields else "unchanged",
                "result": result, "fields": fields}

        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                # Auch ohne 'files'-Zeile (Einzelpruefung) ablegen: wird die
                # Datei spaeter in die Bibliothek uebernommen, ist das
                # Ergebnis dann schon da, ohne erneut zu messen.
                db_mod.save_genremood(conn, path, measured["genres"], measured["moods"],
                                      measured["energy"], measured["model"])
                compact = None
                if row is not None:
                    if fields:
                        # 'mood' ist keine Spalte in 'files' -- update_tags()
                        # nimmt ohnehin nur bekannte Tag-Spalten.
                        db_mod.update_tags(conn, path, fields)
                        db_mod.update_tag_issues(conn, path, new_issues)
                        db_mod.refresh_stat(conn, path)
                        if "comment" in fields:
                            commentfield_mod.remember(conn, path, entry)
                    compact = self._compact_rows(conn, cfg, [path])[0]
            finally:
                conn.close()
            if row is not None:
                self._rebuild(cfg)
        if row is None:
            self._json({**base, "row": None, "user_tags": own_tags,
                        **({"issues": new_issues} if new_issues is not None else {})})
            return
        self._json({**base, "row": compact, "user_tags": own_tags,
                    "music_queued": self._queue_music_tags(cfg, path, row, fields)})

    def _post_fix_tag_issues(self) -> None:
        """Sicher automatisch behebbare Auffaelligkeiten (Steuerzeichen,
        Leerraum, ID3-Versionsanhebung, Genre-Code, doppelte Frames,
        NFC-Normalisierung) beheben. Wie _post_tags(): DB-Zeile optional --
        Einzelpruefungen (Drops) haben keine."""
        try:
            payload = json.loads(self._body(100_000).decode("utf-8"))
            path = str(payload["path"])
            codes = payload.get("codes")
            codes = [str(c) for c in codes] if isinstance(codes, list) else None
            skip = [str(f) for f in payload.get("skip_fields") or []]
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        row, ok, path = self._authorize_or_relocate(path)
        if not ok:
            self._reject_missing(path)
            return

        try:
            fixed_codes, written_fields = taganomaly_mod.fix_safe(path, codes, skip)
        except tags_mod.TagError as exc:
            self._fail(str(exc), 500)
            return
        if not fixed_codes:
            self._fail("Keine sicher behebbaren Probleme gefunden")
            return
        audit_log.log("auffaelligkeiten-fix", path, ", ".join(fixed_codes))

        cfg = cfgmod.load()
        new_issues = taganomaly_mod.detect(path, (row["codec_family"] if row else "") or "")
        row_before = row

        if row is None:
            # Noch nicht gescannt -- keine DB-Zeile, der Client pflegt seine
            # lokale Kopie (drops-Array) selbst mit 'fields' nach (siehe
            # _post_tags()).
            self._json({"ok": True, "row": None, "fixed": fixed_codes,
                        "fields": written_fields, "issues": new_issues})
            return

        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                if written_fields:
                    db_mod.update_tags(conn, path, written_fields)
                db_mod.update_tag_issues(conn, path, new_issues)
                db_mod.refresh_stat(conn, path)
                row = db_mod.row_for_path(conn, path)
                ignored = db_mod.ignored_paths(conn)
                corrected = db_mod.corrected_paths(conn)
                rekordbox = db_mod.rekordbox_paths(conn)
                music_added = db_mod.music_added_map(conn)
                dup_dismissed = db_mod.dup_dismissed_paths(conn)
                genremood = db_mod.genremood_map(conn)
            finally:
                conn.close()
            self._rebuild(cfg)

        compact = report_mod.rows_to_payload(
            [row], cfg, ignored, corrected, rekordbox, music_added,
            dup_dismissed, genremood)[0]
        self._json({"ok": True, "row": compact, "fixed": fixed_codes,
                    "music_queued": self._queue_music_tags(cfg, path, row_before, written_fields or {})})

    def _post_fix_tag_issues_preview(self) -> None:
        """Vorschau des Quick Fix: was /api/fix-tag-issues je Datei schreiben
        wuerde (taganomaly.plan_safe(), liest nur Tags, schreibt nichts).
        {"items": [{"path", "codes": [...]}]} -> {"plans": {pfad: plan}} --
        'codes' je Pfad, weil der Client je Track ignorierte Auffaelligkeiten
        weglaesst (wie beim Schreiben). Nur Pfade mit etwas zu tun; unbekannte
        fallen still heraus wie bei /api/file-writable. Ohne Lock (reine
        Dateilesezugriffe)."""
        try:
            payload = json.loads(self._body(2_000_000).decode("utf-8"))
            items = [(str(i["path"]), [str(c) for c in i.get("codes") or []])
                     for i in payload["items"]][:500]
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        plans = {}
        for path, codes in items:
            if not self._authorize_fast(path) or not os.path.exists(path):
                continue
            try:
                plan = taganomaly_mod.plan_safe(path, codes)
            except Exception as exc:                      # Datei unlesbar: Vorschau ohne diesen Teil
                plans[path] = {"error": str(exc)}
                continue
            if plan["codes"]:
                plans[path] = plan
        self._json({"ok": True, "plans": plans})

    def _rename_tag_value(self, field: str, old_label: str, paths_fn, new: str,
                           media_setter) -> None:
        """
        Benennt einen Tag-Wert (Genre/Interpret/Album) fuer ALLE betroffenen
        Tracks um: Datei-Tag, DB-Zeile, und -- best-effort -- Music.app
        (falls dort importiert) und Rekordbox (falls dort bekannt). Ein
        bereits vorhandener Zielname fuehrt beide Werte zusammen, das ist
        kein Fehlerfall. 'paths_fn(conn)' ermittelt die betroffenen Pfade
        innerhalb derselben Sperre wie die Schreibvorgaenge (kein Wettlauf
        mit einem gleichzeitigen Scan). Pfade kommen aus der eigenen
        DB-Abfrage (nicht aus dem Request), brauchen deshalb keine
        _authorize_path()-Pruefung -- wie bei _post_relink()/_post_reanalyse().
        Einzelne fehlschlagende Dateien (fehlt/gesperrt) brechen den
        restlichen Vorgang nicht ab.
        """
        cfg = cfgmod.load()
        updated: list[str] = []
        failed: dict[str, str] = {}
        titles: dict[str, str] = {}
        music_map: dict[str, float] = {}
        rb_paths: set[str] = set()
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                paths = paths_fn(conn)
                if not paths:
                    self._fail("Kein Track mit diesem Wert gefunden", 404)
                    return
                for path in paths:
                    row = db_mod.row_for_path(conn, path)
                    titles[path] = (row["title"] or "") if row else ""
                    try:
                        tags_mod.write_tags(path, {field: new})
                    except Exception as exc:               # noqa: BLE001
                        failed[path] = str(exc)
                        continue
                    db_mod.update_tags(conn, path, {field: new})
                    db_mod.refresh_stat(conn, path)
                    updated.append(path)
                if updated:
                    audit_log.log(f"{field}-rename", old_label,
                                  f"{new} ({len(updated)} Tracks)")
                # Ohne ausgewaehlte Music App bleibt music_map leer, auch
                # wenn Zeilen aus aelterer Zeit noch in 'music_added' stehen
                # (siehe _require_music()).
                if cfg.get("external_music"):
                    music_map = db_mod.music_added_map(conn)
                rb_paths = db_mod.rekordbox_paths(conn)
            finally:
                conn.close()
            if updated:
                self._rebuild(cfg)

        # Rekordbox: nur vormerken. Der Schreibzugriff (master.db oeffnen +
        # Backup) laeuft gebuendelt ueber "Rekordbox abgleichen", nicht je
        # Zusammenfuehrung. VOR dem Music-Schritt: sortiert Music.app Dateien
        # um, zieht db.move_path() die Vormerkung mit auf den neuen Pfad.
        to_sync_rb = [p for p in updated if p in rb_paths]
        if to_sync_rb:
            with self.lock:
                conn = db_mod.connect(cfg)
                try:
                    db_mod.rekordbox_pending_add(conn, to_sync_rb)
                finally:
                    conn.close()

        # Music.app: best-effort wie _post_cover()'s Cover-Abgleich -- schlaegt
        # es fehl, bleiben die bereits geschriebenen Dateien/DB-Zeilen gueltig,
        # nur ein weicher Hinweis statt eines Fehlers.
        music_result = {"attempted": 0, "matched": 0, "error": None}
        to_sync_music = [p for p in updated if p in music_map]
        relinked: list[dict] = []
        if to_sync_music:
            music_result["attempted"] = len(to_sync_music)
            moves: list[tuple[str, str]] = []
            try:
                music_result["matched"] = media_setter(
                    [(p, titles.get(p, "")) for p in to_sync_music], new,
                    old_label, moves)
            except Exception as exc:                       # noqa: BLE001
                music_result["error"] = str(exc)
            relinked = self._apply_music_moves(cfg, to_sync_music, moves)

        rekordbox_result = {"pending": 0, "queued": len(to_sync_rb)}
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                rekordbox_result["pending"] = (db_mod.rekordbox_pending_count(conn)
                                               + db_mod.rekordbox_stem_pending_count(conn))
            finally:
                conn.close()

        self._json({"ok": True, "updated": len(updated), "failed": failed,
                     "music": music_result, "rekordbox": rekordbox_result,
                     "relinked": relinked, "late": MUSIC_LATE.cursor()})

    def _apply_music_moves(self, cfg: dict, synced: list[str],
                           moves: list[tuple[str, str]]) -> list[dict]:
        """Nach einem Sammel-Setzen in Music.app (Zusammenfuehren von Interpret/Album/
        Genre): Music.app sortiert die Dateien seines Medienordners dabei um und
        schreibt die Werte in die Datei zurueck. moves = was das Skript gemeldet hat
        (alt, neu). Was danach trotzdem fehlt, wird wie bei Auto-Relocate gesucht
        (scanner.find_moved()) -- vorher standen diese Zeilen als "Datei fehlt", bis
        jemand den Knopf drueckte. Zieht DB und Rekordbox nach, liefert die Zeilen im
        Format von /api/relink ({"old", "new", "row"})."""
        if moves:
            MUSIC_INDEX.invalidate()  # Pfade in Music.app geaendert -> Index veraltet (_music_dates_checked())
        by_key = {db_mod.path_norm_key(p): p for p in synced}
        pairs: dict[str, str] = {}
        for old, new in moves:
            old_db = by_key.get(db_mod.path_norm_key(old))
            new = unicodedata.normalize("NFC", new)
            if old_db and db_mod.path_norm_key(new) != db_mod.path_norm_key(old_db) \
                    and os.path.isfile(new):
                pairs[old_db] = new
        gone = [p for p in synced if p not in pairs and not os.path.isfile(p)]
        if gone:
            conn = db_mod.connect(cfg)
            try:
                known = {r["path"] for r in conn.execute("SELECT path FROM files")}
                missing = [{"path": p, "size": r["size"], "duration_s": r["duration_s"],
                            "artist": r["artist"], "title": r["title"]}
                           for p in gone if (r := db_mod.row_for_path(conn, p)) is not None]
            finally:
                conn.close()
            try:
                pairs.update(scanner.find_moved(cfg, missing, known)["matches"])
            except Exception as exc:                       # noqa: BLE001
                errlog.log("music-moves", exc)
        relinked = _music_relink(cfg, pairs, synced)
        # Music.app sortiert oft erst Sekunden nach dem Setzen um -- was jetzt
        # noch am alten Ort liegt, behaelt die Nachkontrolle im Blick.
        MUSIC_LATE.watch([(p, []) for p in synced if p not in pairs])
        return relinked


    def _post_genre_rename(self) -> None:
        """
        Siehe _rename_tag_value(). old/new sind Genre-Werte. Weder 'old' noch
        'new' werden hier getrimmt -- beide koennen ein exakter, bereits in
        der DB stehender Wert sein (alle Zusammenfuehrungs-Vorschlaege in
        app.js schicken beide Seiten unveraendert, auch 'new': ein reiner
        Leerzeichen-Unterschied ist eine der vier Vorschlagsarten, siehe
        findMergeSuggestions() -- ein Trim wuerde alte/neue Seite hier
        faelschlich gleich machen, wenn ausgerechnet die Leerzeichen-Variante
        als Ziel gewaehlt wird). Der Client trimmt stattdessen selbst, wo
        tatsaechlich frei getippt wird (renameGroupValue()).
        """
        try:
            payload = json.loads(self._body(10_000).decode("utf-8"))
            old = str(payload["old"])
            new = str(payload["new"])
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        if not old.strip() or not new.strip():
            self._fail("Alter und neuer Name dürfen nicht leer sein")
            return
        if old == new:
            self._fail("Neuer Name entspricht dem alten")
            return
        self._rename_tag_value("genre", old, lambda conn: db_mod.paths_by_genre(conn, old),
                               new, media.set_tracks_genre)

    def _post_artist_rename(self) -> None:
        """Siehe _rename_tag_value() und _post_genre_rename() (kein Trim von
        'old'/'new' -- dieselbe Begruendung)."""
        try:
            payload = json.loads(self._body(10_000).decode("utf-8"))
            old = str(payload["old"])
            new = str(payload["new"])
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        if not old.strip() or not new.strip():
            self._fail("Alter und neuer Name dürfen nicht leer sein")
            return
        if old == new:
            self._fail("Neuer Name entspricht dem alten")
            return
        self._rename_tag_value("artist", old, lambda conn: db_mod.paths_by_artist(conn, old),
                               new, media.set_tracks_artist)

    def _post_album_rename(self) -> None:
        """
        Siehe _rename_tag_value() und _post_genre_rename() (kein Trim von
        'album'/'group_artist'/'new' -- dieselbe Begruendung, alle drei
        koennen exakte, bereits vorhandene Werte sein). Anders als Genre/
        Interpret ist ein Albumname allein nicht eindeutig -- 'group_artist'
        (album_artist, ersatzweise artist) grenzt auf genau die angeklickte
        Gruppe ein, siehe db.paths_by_album()/albumGroupKeyExact() in app.js.
        """
        try:
            payload = json.loads(self._body(10_000).decode("utf-8"))
            album = str(payload["album"])
            group_artist = str(payload.get("group_artist", ""))
            new = str(payload["new"])
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        if not album.strip() or not new.strip():
            self._fail("Alter und neuer Name dürfen nicht leer sein")
            return
        if album == new:
            self._fail("Neuer Name entspricht dem alten")
            return
        self._rename_tag_value(
            "album", album,
            lambda conn: db_mod.paths_by_album(conn, album, group_artist),
            new, media.set_tracks_album)

    def _post_merge_dismiss(self) -> None:
        """Blendet einen Zusammenfuehrungs-Vorschlag (Genre/Interpret/Album)
        dauerhaft aus oder wieder ein -- reine Sync-Mark wie
        ignored/corrected/Playlist-Zuordnungen, deshalb keine _rebuild()."""
        try:
            payload = json.loads(self._body(2_000).decode("utf-8"))
            field = str(payload["field"])
            a = str(payload["a"])
            b = str(payload["b"])
            flag = bool(payload.get("flag", True))
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        if field not in ("genre", "artist", "album"):
            self._fail("Unbekanntes Feld")
            return
        with self.lock:
            conn = db_mod.connect(cfgmod.load())
            try:
                db_mod.set_merge_dismissed(conn, field, a, b, flag)
            finally:
                conn.close()
        self._json({"ok": True})

    def _post_cover(self) -> None:
        """Ersetzt das eingebettete Cover. Pfad im Query-String (wie /api/audio),
        Bilddaten roh im Body, MIME-Typ im Content-Type-Header."""
        path = self._query().get("path", "")
        row, ok, path = self._authorize_or_relocate(path)
        if not path or not ok:
            self._reject_missing(path)
            return
        mime = (self.headers.get("Content-Type") or "image/jpeg").split(";")[0].strip().lower()
        if mime not in _COVER_MIMES:
            # Was hier hereinkommt, steht spaeter als MIME-Typ in der Datei und
            # geht ueber /api/cover wieder hinaus (siehe _COVER_MIMES).
            self._fail("Nicht unterstütztes Bildformat: " + (mime or "ohne Angabe"))
            return
        try:
            data = self._body(20_000_000)
        except ValueError as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        # Ab hier zaehlen die Kopfbytes, nicht der Content-Type: der ist nur
        # eine Behauptung des Aufrufers. Im Browser kommt er aus File.type,
        # also aus dessen eigener Vermutung -- bei einer Datei ohne erkennbaren
        # Typ schickt der Client "image/jpeg", auch wenn eine PNG drinsteckt.
        # Deshalb nicht auf Gleichheit pruefen (das wuerde gueltige Bilder
        # abweisen), sondern den erkannten Typ uebernehmen. Zurueckgewiesen
        # wird nur, was ueberhaupt kein bekanntes Bild ist.
        mime = _sniff_image_mime(data)
        if not mime:
            self._fail("Die Daten sind kein Bild in einem unterstützten Format "
                       "(JPEG, PNG, GIF, WebP, AVIF oder BMP).")
            return

        self._apply_cover(path, row, data, mime)

    def _post_cover_copy(self) -> None:
        """Uebertraegt das eingebettete Cover einer Datei auf andere ({from, to: [..]}) --
        Quick Fix der Auffaelligkeit album_cover_mismatch. Je Ziel dieselbe Nachbehandlung
        wie /api/cover (Music.app, DB, Hash). Antwort: {ok, results: {pfad: Antwort}}."""
        try:
            payload = json.loads(self._body(1_000_000).decode("utf-8"))
            src = str(payload["from"])
            targets = [str(x) for x in payload["to"]]
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        _, ok, src = self._authorize_or_relocate(src)
        if not ok:
            self._reject_missing(src)
            return
        cover = tags_mod.read_cover(src)
        mime = _sniff_image_mime(cover[0]) if cover else ""
        if not cover or not mime:
            self._fail("Die Quelldatei hat kein lesbares Cover.")
            return
        results: dict = {}
        for path in targets:
            row, ok, path2 = self._authorize_or_relocate(path)
            if not ok:
                results[path] = {"ok": False, "error": "Datei nicht gefunden"}
                continue
            results[path] = self._apply_cover(path2, row, cover[0], mime, respond=False)
        self._json({"ok": True, "results": results})

    def _apply_cover(self, path: str, row, data: bytes, mime: str, respond: bool = True):
        """Schreibt ein Cover in die Datei und zieht DB, Music.app und Report nach.
        respond=False liefert die Antwort als dict zurueck statt sie zu senden."""
        out = self._apply_cover_inner(path, row, data, mime)
        if respond:
            if out.get("ok"):
                self._json(out)
            else:
                self._fail(out.get("error", "Fehler"), 500)
        return out

    def _apply_cover_inner(self, path: str, row, data: bytes, mime: str) -> dict:
        try:
            tags_mod.write_cover(path, data, mime)
        except tags_mod.TagError as exc:
            return {"ok": False, "error": str(exc)}
        audit_log.log("cover", path)

        if row is None:
            return {"ok": True, "row": None}

        cfg = cfgmod.load()
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                # Ohne ausgewaehlte Music App bleibt der Abgleich unten aus,
                # auch fuer einen Pfad, der noch aus aelterer Zeit in
                # 'music_added' steht (siehe _require_music()).
                in_library = bool(cfg.get("external_music")) and \
                    db_mod.is_music_added(conn, path)
            finally:
                conn.close()

        # Music.app nur vormerken (MUSIC_TAGS), abgeschickt wird gesammelt mit den
        # Tags -- vorher wartete jedes Speichern auf einen eigenen osascript-Lauf.
        # Die Datei ist schon geschrieben; scheitert Music.app spaeter, meldet das
        # der Flush (/api/music-tags-flush) als weichen Hinweis.
        music_queued = False
        if in_library:
            music_queued = MUSIC_TAGS.add_cover(
                path, row["title"] or Path(path).stem, {"op": "set", "data": data, "mime": mime})

        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                db_mod.set_has_cover(conn, path, True)
                db_mod.refresh_stat(conn, path)
                db_mod.delete_cached_cover(conn, path)
                row = db_mod.row_for_path(conn, path)
                ignored = db_mod.ignored_paths(conn)
                corrected = db_mod.corrected_paths(conn)
                rekordbox = db_mod.rekordbox_paths(conn)
                music_added = db_mod.music_added_map(conn)
                dup_dismissed = db_mod.dup_dismissed_paths(conn)
                genremood = db_mod.genremood_map(conn)
            finally:
                conn.close()
            self._rebuild(cfg)

        compact = report_mod.rows_to_payload(
            [row], cfg, ignored, corrected, rekordbox, music_added,
            dup_dismissed, genremood)[0]
        return {"ok": True, "row": compact,
                "music_queued": music_queued}

    def _post_cover_delete(self) -> None:
        """Entfernt das eingebettete Cover. Pfad im Query-String (wie /api/cover)."""
        path = self._query().get("path", "")
        row, ok, path = self._authorize_or_relocate(path)
        if not path or not ok:
            self._reject_missing(path)
            return

        try:
            tags_mod.delete_cover(path)
        except tags_mod.TagError as exc:
            self._fail(str(exc), 500)
            return
        audit_log.log("cover-loeschen", path)

        if row is None:
            self._json({"ok": True, "row": None})
            return

        cfg = cfgmod.load()
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                # Ohne ausgewaehlte Music App bleibt der Abgleich unten aus,
                # auch fuer einen Pfad, der noch aus aelterer Zeit in
                # 'music_added' steht (siehe _require_music()).
                in_library = bool(cfg.get("external_music")) and \
                    db_mod.is_music_added(conn, path)
            finally:
                conn.close()

        # Music.app nur vormerken (MUSIC_TAGS), abgeschickt wird gesammelt mit den
        # Tags -- vorher wartete jedes Speichern auf einen eigenen osascript-Lauf.
        # Die Datei ist schon geschrieben; scheitert Music.app spaeter, meldet das
        # der Flush (/api/music-tags-flush) als weichen Hinweis.
        music_queued = False
        if in_library:
            music_queued = MUSIC_TAGS.add_cover(
                path, row["title"] or Path(path).stem, {"op": "clear"})

        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                db_mod.set_has_cover(conn, path, False)
                db_mod.refresh_stat(conn, path)
                db_mod.delete_cached_cover(conn, path)
                row = db_mod.row_for_path(conn, path)
                ignored = db_mod.ignored_paths(conn)
                corrected = db_mod.corrected_paths(conn)
                rekordbox = db_mod.rekordbox_paths(conn)
                music_added = db_mod.music_added_map(conn)
                dup_dismissed = db_mod.dup_dismissed_paths(conn)
                genremood = db_mod.genremood_map(conn)
            finally:
                conn.close()
            self._rebuild(cfg)

        compact = report_mod.rows_to_payload(
            [row], cfg, ignored, corrected, rekordbox, music_added,
            dup_dismissed, genremood)[0]
        self._json({"ok": True, "row": compact,
                     "music_queued": music_queued})

    def _post_lookup(self) -> None:
        """Online-Metadatenvorschläge -- rein manuell angestossen, nichts wird
        gespeichert. Netzwerkfehler duerfen diesen Endpunkt nie zum Absturz
        bringen, lookup_mod faengt alles selbst ab."""
        try:
            payload = json.loads(self._body(20_000).decode("utf-8"))
            artist = str(payload.get("artist") or "").strip()
            title = str(payload.get("title") or "").strip()
            query = str(payload.get("query") or "").strip()
        except (ValueError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        if not artist and not title and not query:
            self._fail("Interpret, Titel oder Suchbegriff angeben")
            return
        results = lookup_mod.search(artist, title, query)
        self._json({"ok": True, "results": results})

    def _post_lookup_cover(self) -> None:
        """Uebernimmt nur das Cover eines Online-Vorschlags, ohne die
        uebrigen Felder anzufassen -- Pfad und Bild-URL kommen im Body,
        anders als /api/cover (Bilddaten roh im Body) gibt es hier nur die
        URL, das eigentliche Laden passiert serverseitig (lookup_mod)."""
        try:
            payload = json.loads(self._body(4_000).decode("utf-8"))
            path = str(payload.get("path") or "")
            url = str(payload.get("url") or "")
        except (ValueError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        row, ok, path = self._authorize_or_relocate(path)
        if not path or not ok:
            self._reject_missing(path)
            return
        if not url:
            self._fail("Keine Cover-URL angegeben")
            return

        fetched = lookup_mod.fetch_cover(url)
        if fetched is None:
            self._fail("Cover konnte nicht geladen werden", 502)
            return
        data = fetched[0]
        mime = _sniff_image_mime(data)
        if not mime:                     # der Content-Type ist nur eine Behauptung
            self._fail("Cover konnte nicht geladen werden", 502)
            return

        try:
            tags_mod.write_cover(path, data, mime)
        except tags_mod.TagError as exc:
            self._fail(str(exc), 500)
            return
        audit_log.log("cover", path, "aus Online-Vorschlag")

        if row is None:
            self._json({"ok": True, "row": None})
            return

        cfg = cfgmod.load()
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                # Ohne ausgewaehlte Music App bleibt der Abgleich unten aus,
                # auch fuer einen Pfad, der noch aus aelterer Zeit in
                # 'music_added' steht (siehe _require_music()).
                in_library = bool(cfg.get("external_music")) and \
                    db_mod.is_music_added(conn, path)
            finally:
                conn.close()

        # Music.app nur vormerken (MUSIC_TAGS), abgeschickt wird gesammelt mit den
        # Tags -- vorher wartete jedes Speichern auf einen eigenen osascript-Lauf.
        # Die Datei ist schon geschrieben; scheitert Music.app spaeter, meldet das
        # der Flush (/api/music-tags-flush) als weichen Hinweis.
        music_queued = False
        if in_library:
            music_queued = MUSIC_TAGS.add_cover(
                path, row["title"] or Path(path).stem, {"op": "set", "data": data, "mime": mime})

        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                db_mod.set_has_cover(conn, path, True)
                db_mod.refresh_stat(conn, path)
                db_mod.delete_cached_cover(conn, path)
                row = db_mod.row_for_path(conn, path)
                ignored = db_mod.ignored_paths(conn)
                corrected = db_mod.corrected_paths(conn)
                rekordbox = db_mod.rekordbox_paths(conn)
                music_added = db_mod.music_added_map(conn)
                dup_dismissed = db_mod.dup_dismissed_paths(conn)
                genremood = db_mod.genremood_map(conn)
            finally:
                conn.close()
            self._rebuild(cfg)

        compact = report_mod.rows_to_payload(
            [row], cfg, ignored, corrected, rekordbox, music_added,
            dup_dismissed, genremood)[0]
        self._json({"ok": True, "row": compact,
                     "music_queued": music_queued})

    def _external_presence(self, cfg: dict, paths: list[str]
                           ) -> tuple[dict[str, float | None], dict[str, bool], bool]:
        """Music.app-"date added" und Rekordbox-Praesenz fuer einige Pfade mit
        DB-Zeile (neu analysieren, neue Dateien aufnehmen). Liefert
        (added_dates, rekordbox_present, rekordbox_running) zum Schreiben ueber
        db.set_music_added()/set_rekordbox_present().

        Ausserhalb des Locks: beides sind Fremdsysteme (AppleScript startet
        notfalls Music.app, Rekordbox liegt in einer SQLCipher-Datei). Rekordbox
        nur, wenn eingerichtet (_rekordbox_available()) UND nicht laufend
        (laufendes Rekordbox riskiert eine beschaedigte master.db). Laeuft es,
        bleibt der Cache unveraendert und running=True geht an den Client, der
        einen Hinweis zeigt statt den Cache stillschweigend veralten zu lassen."""
        added_dates: dict[str, float | None] = {}
        rekordbox_present: dict[str, bool] = {}
        rekordbox_running = False
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                vorab = [row for row in (db_mod.row_for_path(conn, p) for p in paths)
                         if row is not None]
                marked = {row["path"] for row in vorab
                          if db_mod.is_music_added(conn, row["path"])}
            finally:
                conn.close()
        if cfg.get("external_music"):
            added_dates = _music_dates_checked(vorab, marked)
        if self._rekordbox_available(cfg):
            rekordbox_running = rekordbox_mod.is_running()
            if not rekordbox_running:
                for row in vorab:
                    rekordbox_present[row["path"]] = rekordbox_mod.content_present(
                        row["path"])
        return added_dates, rekordbox_present, rekordbox_running

    def _post_new_files_ingest(self) -> None:
        """Neue Dateien aufnehmen, die der Datei-Beobachter gemeldet hat
        (GET /api/new-files). Schritte kommen vom Dialog (payload "steps"),
        gelten aber nur, soweit _ingest_steps() sie anbietet -- Regeln,
        Umbenennen und Schreiben nach Rekordbox gibt es hier nie. Reihenfolge:

        1. messen wie ein Scan (Cutoff/Qualitaet, Lautheit nach Schalter),
        2. Music.app-"date added" und Rekordbox-Praesenz (_external_presence()),
           VOR der Analyse: sonst merkte _scan_tags_written() die geschriebenen
           Tags eines schon in Music.app stehenden Tracks nicht vor,
        3. BPM/Tonart, Genre/Stimmung (jobs.analyse_paths(), schreibt nach den
           Einstellungen in die Datei),
        4. was Music.app noch nicht kennt, dort hinzufuegen (nach dem
           Tag-Schreiben, damit Music die fertigen Tags liest; Kopie in den
           Medienordner -> move_path() wie _post_add_to_library()).

        Zeilen kompakt zurueck, der Client haengt sie an (adoptLibraryRows()),
        ohne Neuladen und ohne die Ansichten zu sperren. Der Client schickt
        kleine Bloecke nacheinander ("x von y", Abbrechen zwischen Bloecken).

        Freigabe: nur Pfade, die NEW_FILES gerade listet (wie _PickedPaths fuer
        die Dateiauswahl) -- sonst liesse sich jede Datei des Kontos in die
        Datenbank und damit ueber /api/audio lesbar machen. Laeuft ein Scan,
        409 (der Client nimmt die uebrigen danach auf). Alles Externe ohne Lock."""
        try:
            payload = json.loads(self._body(1_000_000).decode("utf-8"))
            wanted = [str(p) for p in payload.get("paths") or []]
            asked = payload.get("steps") or {}
            if not isinstance(asked, dict):
                raise TypeError("steps")
        except (ValueError, TypeError, AttributeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        # "In die Bibliothek aufnehmen" legt Kopien in den beobachteten Ordner "TrackTab",
        # ihre Zeile entsteht erst nach dem Import: nie beide zugleich.
        with self._add_lock:
            self._new_files_ingest(payload, wanted, asked)

    def _new_files_ingest(self, payload: dict, wanted: list[str], asked: dict) -> None:
        """Kern von _post_new_files_ingest(), unter _add_lock."""
        if SCAN.is_running():
            self._json({"ok": False, "error": "scan_running"}, 409)
            return
        cfg = cfgmod.load()
        offered = self._ingest_steps(cfg)
        steps = {k: bool(v and asked.get(k, True)) for k, v in offered.items()}
        listed = NEW_FILES.listed()
        conn = db_mod.connect(cfg)
        try:                                             # waehrend des Wartens aufgenommen
            listed = {p for p in listed if db_mod.row_for_path(conn, p) is None}
        finally:
            conn.close()
        if payload.get("relink_only"):
            pool = [p for p in listed if os.path.isfile(p) and scanner.is_library_file(cfg, p)]
            self._json({"ok": True, "relinked": self._ingest_relink(cfg, pool)})
            return
        paths = [p for p in dict.fromkeys(wanted)
                 if p in listed and os.path.isfile(p) and scanner.is_library_file(cfg, p)]
        skipped = [p for p in wanted if p not in paths]
        empty = {"ok": True, "rows": [], "skipped": skipped, "in_music": 0,
                 "music_added": 0, "in_rekordbox": 0, "trashed": 0,
                 "rekordbox": {"running": False}}
        if not paths:
            self._json(empty)
            return
        # Verschoben/umbenannt statt neu prueft der Client vorher EINMAL ueber
        # alle gelisteten Dateien ({"relink_only": true}, _ingest_relink()):
        # je Block waere ein Treffer nur innerhalb von 4 Dateien "eindeutig".
        try:
            jobs.run_scan(cfg, paths=paths, skip_spectral=not steps["measure"],
                          skip_loudness=not steps["loudness"])
        except Exception as exc:                     # noqa: BLE001
            errlog.log("Neue Dateien aufnehmen", exc)
            self._fail(f"Analyse fehlgeschlagen: {exc}", 500)
            return
        run_cfg = dict(cfg)
        if not steps["music"]:
            run_cfg["external_music"] = ""
        added_dates: dict = {}
        rekordbox_present: dict = {}
        rekordbox_running = False
        if steps["music"] or steps["rekordbox"]:
            added_dates, rekordbox_present, rekordbox_running = \
                self._external_presence(run_cfg, paths)
            if not steps["rekordbox"]:
                rekordbox_present, rekordbox_running = {}, False
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                for pfad, added_ts in added_dates.items():
                    db_mod.set_music_added(conn, pfad, added_ts)
                for pfad, present in rekordbox_present.items():
                    db_mod.set_rekordbox_present(conn, pfad, present)
                known = [p for p in paths if db_mod.row_for_path(conn, p) is not None]
                # Vorher als Einzelpruefung geoeffnet: die dort erkannte oder eingetragene
                # Herkunft zaehlt vor dem heutigen Stand der Datei.
                db_mod.set_sources(conn, {p: self._drop_origins.pop(p) for p in known
                                          if p in self._drop_origins})
            finally:
                conn.close()
        parts = {k for k in ("bpmkey", "genremood") if steps[k]}
        analysis: dict = {}
        if parts and known:
            try:
                analysis = jobs.analyse_paths(
                    cfg, known, parts,
                    on_tags_written=lambda path, fields: _scan_tags_written(cfg, path, fields))
            except Exception as exc:                 # noqa: BLE001
                errlog.log("Neue Dateien: Analyse", exc)
                text = str(exc) or type(exc).__name__
                analysis = {"genremood_failed": len(known),
                            "analysis_errors": [{"path": p, "error": text} for p in known]}
        # Music.app: was dort fehlt, hinzufuegen (Nutzervorgabe: immer, wenn
        # Music.app eingerichtet ist). Gekaufte Tracks stehen schon drin.
        final = {p: p for p in known}
        missing: list[str] = []
        music_new: list[str] = []
        music_error = ""
        if steps["music"]:
            missing = [p for p in known if not added_dates.get(p) and media.music_supports(p)]
            # Gegenprobe ueber den Pfad im Bibliotheks-Index: die Titelsuche
            # kann einen Track verfehlen (anderer Titel in Music.app), ein
            # zweites "add" legte dann einen doppelten Eintrag an. Ist der
            # Index nicht lesbar, wird nichts hinzugefuegt.
            if missing:
                try:
                    index: dict[str, float] = {}
                    for t in MUSIC_INDEX.get():
                        if t["path"]:
                            index[db_mod.path_norm_key(t["path"])] = t["added"] or time.time()
                except Exception as exc:             # noqa: BLE001
                    errlog.log("ingest-music", exc)
                    music_error = str(exc) or "Music.app nicht lesbar"
                    missing = []
                found = {p: index[db_mod.path_norm_key(p)] for p in missing
                         if db_mod.path_norm_key(p) in index}
                if found:
                    added_dates.update(found)
                    with self.lock:
                        conn = db_mod.connect(cfg)
                        try:
                            for pfad, ts in found.items():
                                db_mod.set_music_added(conn, pfad, ts)
                        finally:
                            conn.close()
                missing = [p for p in missing if p not in found]
        # Hat Music.app kopiert, bliebe das Original als ungefuehrte Doppelung liegen.
        # Nutzervorgabe: ohne Rueckfrage in den Papierkorb -- aber nur, wenn die Kopie
        # existiert und nachweislich derselbe Ton ist (_music_settle()). Sonst (oder
        # wenn der Papierkorb scheitert) bleiben Zeile UND Original: eine auf die Kopie
        # umgezogene Zeile liesse das Original ohne Zeile zurueck, es stuende wieder
        # unter "Neue Dateien" und ein zweites Aufnehmen legte es in Music.app doppelt an.
        # Lag die Datei lose im Medienordner, hat Music.app sie verschoben: nur folgen.
        trashed = 0
        marked: list[str] = []
        failures: list[str] = []
        if missing:
            done = self._music_import(cfg, missing, trash=True)
            for old in missing:
                final[old], in_music = self._music_settle(cfg, old, done[old], trash=True)
                if done[old]["error"]:
                    failures.append(done[old]["error"])
                    continue
                audit_log.log("import", old, "Music-Bibliothek (neue Datei)")
                music_new.append(old)
                trashed += done[old]["kind"] == "copied" and final[old] != old
                # Zeigt Music.app weiter auf eine nicht uebernommene Kopie, ist das
                # Original NICHT der Music-Eintrag: markiert, haengte der naechste
                # Tag-Abgleich die Zeile ueber den Titel auf die Kopie um.
                if in_music:
                    marked.append(final[old])
        if failures:
            music_error = failures[0] + (f" ({len(failures)} Dateien)" if len(failures) > 1 else "")
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                for old, new in final.items():
                    if new != old:
                        db_mod.move_path(conn, old, new)
                        audit_log.log("verschoben", new, f"vorher {old}")
                if marked:
                    db_mod.mark_music_added(conn, marked)
            finally:
                conn.close()
        # Cover aus Music.app fuer die gerade hinzugefuegten Tracks: der Cover-
        # Schritt von run_scan() oben lief, bevor Music.app sie kannte. Dieselbe
        # Funktion wie der Scan (jobs._fill_covers(), Einstellung
        # cover_auto_fill), nur diese Pfade; AppleScript ohne self.lock.
        covers_filled = 0
        if music_new:
            cover_result: dict = {}
            conn = db_mod.connect(cfg)
            try:
                jobs._fill_covers(conn, cfg, cover_result,
                                  only=[final[p] for p in music_new])
            finally:
                conn.close()
            covers_filled = cover_result.get("covers_filled", 0)
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                rows = [row for row in (db_mod.row_for_path(conn, final[p]) for p in known)
                        if row is not None]
                for row in rows:
                    db_mod.log_event(conn, "track_added", row["path"],
                                     in_music=db_mod.is_music_added(conn, row["path"]))
                marks = self._mark_sets(conn)
                sources = db_mod.sources_map(conn)
            finally:
                conn.close()
            self._rebuild(cfg)
        # Kannte Rekordbox das Original schon (Praesenz-Schritt), zeigt es nach
        # dem Umzug auf die Music-Kopie sonst ins Leere -- erst recht, wenn das
        # Original im Papierkorb liegt. Gleicher Ton -> umbiegen wie Auto-Relocate.
        rb_moves = [{"path": new, "prior_path": old} for old, new in final.items()
                    if new != old and rekordbox_present.get(old)]
        if rb_moves:
            try:
                _rekordbox_relocate(cfg, rb_moves, [])
            except Exception as exc:                 # noqa: BLE001
                errlog.log("ingest: Rekordbox nach Music-Kopie", exc)
        compact = report_mod.rows_to_payload(rows, cfg, *marks)
        self._add_sources(sources, compact)
        MUSIC_LATE.watch([(final[p], []) for p in missing])
        self._json({"ok": True, "rows": compact, "skipped": skipped, "late": MUSIC_LATE.cursor(),
                    "in_music": sum(1 for p in known if added_dates.get(p)),
                    "music_added": len(music_new), "music_error": music_error,
                    "moved": sum(1 for o, n in final.items() if o != n),
                    "trashed": trashed, "covers_filled": covers_filled,
                    "in_rekordbox": sum(1 for v in rekordbox_present.values() if v),
                    "analysed": analysis.get("tags_written", 0),
                    "analysis_failed": analysis.get("bpmkey_failed", 0)
                    + analysis.get("genremood_failed", 0),
                    "analysis_errors": analysis.get("analysis_errors", []),
                    "rekordbox": {"running": rekordbox_running}})

    @staticmethod
    def _other_track(cfg: dict, path: str, new: str) -> bool:
        """Hat 'new' (auch in anderer Schreibweise) schon eine eigene Zeile?"""
        key = db_mod.path_norm_key(new)
        if key == db_mod.path_norm_key(path):
            return False
        conn = db_mod.connect(cfg)
        try:
            return any(db_mod.path_norm_key(r["path"]) == key
                       for r in conn.execute("SELECT path FROM files"))
        finally:
            conn.close()

    @staticmethod
    def _ingest_drop_music_copy(cfg: dict, old: str, new: str, pids: list[str] = ()) -> bool:
        """Music.app hat beim Aufnehmen nach 'new' kopiert, uebernommen wird die
        Kopie aber nicht (Ton nicht bestaetigt oder Original nicht in den
        Papierkorb). Die Zeile bleibt beim Original -- dann muss auch Music.app
        dorthin zeigen, sonst bliebe die Kopie ohne Zeile, stuende unter "Neue
        Dateien" und ein zweites Aufnehmen legte den Track in Music.app doppelt an.
        Erst den Eintrag umsetzen (music_set_location()), dann die Kopie in den
        Papierkorb. Scheitert das Umsetzen, bleibt die Kopie liegen (Music.app
        spielt sie) und wird nur protokolliert. pids = Eintraege der Kopie, falls bekannt
        (sonst Suche ueber den Titel). True = Music.app zeigt aufs Original."""
        from . import rename as rename_mod

        if _Handler._other_track(cfg, old, new):
            errlog.log("ingest: Music-Kopie", RuntimeError(f"{new} gehoert zu einem anderen Track, bleibt liegen"))
            return False
        audit_log.log("import", old, f"Music-Kopie nicht uebernommen: {new}")
        try:
            conn = db_mod.connect(cfg)
            try:
                row = db_mod.row_for_path(conn, old)
            finally:
                conn.close()
            # Ohne Zeile (gerade erst in den Ordner "TrackTab" kopiert) aus der Datei.
            title = (row["title"] if row is not None else rename_mod.read_meta(old).get("title")) \
                or Path(old).stem
            pids = pids or media.music_track_ids(new, title)
            if not pids:
                raise RuntimeError("Music-Eintrag der Kopie nicht gefunden")
            for pid in pids:
                media.music_set_location(pid, old)
            MUSIC_INDEX.invalidate()
        except Exception as exc:                         # noqa: BLE001
            errlog.log(f"ingest: Music-Eintrag zurueck aufs Original {old}", exc)
            return False
        try:
            media.move_to_trash(new)
            audit_log.log("papierkorb", new, f"Music-Kopie, Eintrag zeigt wieder auf {old}")
        except Exception as exc:                         # noqa: BLE001
            errlog.log(f"ingest: Music-Kopie in den Papierkorb {new}", exc)
        return True

    def _post_reanalyse(self) -> None:
        """
        Misst bereits bekannte Dateien noch einmal, auch wenn sich Groesse und
        Datum seit dem letzten Lauf nicht geaendert haben — der Cache wird
        also bewusst uebergangen. Die Dateien selbst bleiben unangetastet;
        neu geschrieben wird nur das gespeicherte Messergebnis.

        Gleicht ausserdem, je Datei, Cover (unabhaengig von
        cfg["cover_auto_fill"]), Music.app-"date added" und — sofern
        Rekordbox gerade nicht laeuft — die Rekordbox-Praesenz live ab
        (_music_dates_checked() je Block in EINEM osascript/rekordbox.content_present(), beide
        schreiben nur den einen betroffenen Pfad, siehe db.set_music_added()/
        set_rekordbox_present()). Laeuft Rekordbox, wird der Rekordbox-Check
        uebersprungen und "rekordbox.running": true zurueckgegeben, damit der
        Client einen Hinweis zeigt statt den Cache stillschweigend veralten
        zu lassen.
        """
        try:
            payload = json.loads(self._body(4_000_000).decode("utf-8"))
            raw = payload.get("paths")
            if raw is None:
                raw = [payload["path"]]
            paths = [str(p) for p in raw]
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        if not paths:
            self._fail("Keine Datei angegeben")
            return
        # Wie ueberall: nur Pfade, die in der Datenbank stehen.
        for p in paths:
            if self._known_file(p) is None:
                self._reject_missing(p)
                return

        cfg = cfgmod.load()
        # OHNE Lock: run_scan() startet je Datei ffprobe und zwei
        # ffmpeg-Durchgaenge -- an echtem Material rund 2 Sekunden JE DATEI.
        # Unter dem Lock stand solange die gesamte Oberflaeche still, auch
        # fuer alles Lesende; eine Neumessung von 20 Tracks hat sie rund 45
        # Sekunden blockiert. Dass dabei parallel in die Datenbank geschrieben
        # wird, ist kein neuer Fall: der grosse Scan ueber /api/scan laeuft
        # ohnehin in einem eigenen Thread ohne diesen Lock, und WAL plus
        # busy_timeout (siehe db.connect) sind genau dafuer eingestellt.
        try:
            # force=True heisst: nicht aus dem Cache antworten, wirklich messen.
            jobs.run_scan(cfg, paths=paths, force=True)
        except Exception as exc:                     # noqa: BLE001
            errlog.log("Neu analysieren", exc)
            self._fail(f"Analyse fehlgeschlagen: {exc}", 500)
            return

        added_dates, rekordbox_present, rekordbox_running = \
            self._external_presence(cfg, paths)

        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                # Cover: immer neu abgleichen, unabhaengig von
                # cfg["cover_auto_fill"] -- das ist eine bewusste, vom
                # Nutzer ausgeloeste Vollpruefung, kein automatischer
                # Hintergrund-Scan, fuer den die Einstellung gedacht ist.
                try:
                    coverfill.fill_missing_covers(conn, cfg, paths, "Manuelle Analyse")
                    coverfill.refresh_cached_covers(conn, cfg, "Manuelle Analyse",
                                                    only_paths=paths)
                except Exception as exc:                      # noqa: BLE001
                    errlog.quiet("server.post_reanalyse", exc)
                    pass    # Analyse ist schon gelungen, Cover-Abgleich ist best effort

                # Frisch lesen: run_scan() und der Cover-Abgleich oben haben
                # die Zeilen inzwischen geschrieben, 'vorab' ist der Stand
                # davor und taugt nur zum Einsammeln der Pfade.
                rows = [row for row in (db_mod.row_for_path(conn, p) for p in paths)
                        if row is not None]
                # Die oben ausserhalb des Locks eingesammelten Antworten der
                # Fremdsysteme jetzt schreiben -- reine Datenbankarbeit.
                for pfad, added_ts in added_dates.items():
                    db_mod.set_music_added(conn, pfad, added_ts)
                for pfad, present in rekordbox_present.items():
                    db_mod.set_rekordbox_present(conn, pfad, present)

                marks = self._mark_sets(conn)
            finally:
                conn.close()
            self._rebuild(cfg)

        compact = report_mod.rows_to_payload(rows, cfg, *marks)
        # Fehlschlaege je Datei (probe/spectral/Worker) stehen in der Spalte
        # 'error' der frisch gespeicherten Zeile -- fuer die Fehlerliste im Client
        # und das Fehlerprotokoll (ohne Traceback, den gibt es im Worker nicht mehr).
        # Sehr kurze/leise Dateien (spectral.SOFT_ERRORS) sind gemessen, nur ohne
        # Cutoff -- kein Fehlschlag.
        failures = [{"path": row["path"], "error": row["error"]}
                    for row in rows
                    if row["error"] and not spectral_mod.is_soft_error(row["error"])]
        for item in failures:
            errlog.log(f"Neu analysieren {item['path']}: {item['error']}")
        self._json({"ok": True, "rows": compact, "done": len(compact),
                    "failures": failures,
                    "rekordbox": {"running": rekordbox_running}})

    def _post_relink(self) -> None:
        """Sucht Dateien, die nicht mehr am gespeicherten Pfad liegen, an ihrem
        neuen Ort und schreibt die Zeile darauf um.

        Anlass: Music.app raeumt seinen Medienordner nach Tags auf. Wer die
        Tags hier aendert und den Track danach in Music.app abspielt, findet
        ihn anschliessend unter Interpret/Album wieder -- neuer Ordner, neuer
        Dateiname. Der Track ist dann in dieser Liste "Datei fehlt", obwohl er
        noch da ist.

        Ohne 'paths' werden alle Zeilen geprueft, deren Datei fehlt; mit
        'paths' nur diese. Verschoben wird nichts, nur die Datenbank
        nachgezogen (db.move_path()) -- wie nach einem Music-Import.

        'rekordbox_retry' (optional): [{"path", "prior_path"}, ...] aus einer
        vorherigen Antwort, deren Rekordbox-Korrektur an einem laufenden
        Rekordbox gescheitert ist (siehe unten) -- der Client haelt diese
        Liste nur im Speicher und schickt sie beim naechsten Klick auf
        "Auto-Relocate" erneut mit, auch wenn dann keine Datei mehr fehlt
        (der DB-Move war ja schon erfolgreich, nur der Rekordbox-Push nicht).
        """
        try:
            raw = json.loads(self._body(1_000_000).decode("utf-8") or "{}")
            wanted = [str(p) for p in raw.get("paths") or []]
            retry_moves = [
                {"path": str(m["path"]), "prior_path": str(m.get("prior_path") or m["path"])}
                for m in raw.get("rekordbox_retry") or []]
        except (ValueError, TypeError, KeyError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return

        cfg = cfgmod.load()
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                known = {r["path"] for r in conn.execute("SELECT path FROM files")}
                # Vor jeder Verschiebung erfassen: move_path() schreibt diese
                # Cache-Tabelle beim eigentlichen Move bereits auf den neuen
                # Pfad um, danach liesse sich "war der ALTE Pfad schon in
                # Rekordbox bekannt" nicht mehr abfragen.
                rekordbox_before = db_mod.rekordbox_known_paths(conn)
                sought = wanted or sorted(known)
                missing = []
                for path in sought:
                    if path in known and not os.path.isfile(path):
                        row = db_mod.row_for_path(conn, path)
                        if row is not None:
                            missing.append({
                                "path": path, "size": row["size"],
                                "duration_s": row["duration_s"],
                                "artist": row["artist"], "title": row["title"],
                                "audio_hash": row["audio_hash"] or "",
                            })
            finally:
                conn.close()

        # Kein fruehes Zurueckkehren mehr, wenn nichts fehlt: ein
        # 'rekordbox_retry' muss auch dann verarbeitet werden (siehe
        # Docstring oben).
        found = {"matches": {}, "ambiguous": {}, "checked": 0, "truncated": False}
        relinked: list[dict] = []
        replaced: list[str] = []
        if missing:
            try:
                found = scanner.find_moved(cfg, missing, known)
            except Exception as exc:                     # noqa: BLE001
                self._fail(f"Suche fehlgeschlagen: {exc}", 500)
                return

            if found["matches"]:
                hashes = {m["path"]: m["audio_hash"] for m in missing}
                verschoben = []
                with self.lock:
                    conn = db_mod.connect(cfg)
                    try:
                        for old_path, new_path in found["matches"].items():
                            if db_mod.move_path(conn, old_path, new_path):
                                audit_log.log("verschoben", new_path, f"vorher {old_path}")
                                verschoben.append((old_path, new_path))
                    finally:
                        conn.close()
                if verschoben:
                    # Andere Aufnahme am neuen Ort: vor dem Bauen der Zeilen neu
                    # messen, ausserhalb des Locks (siehe _remeasure_replaced()).
                    replaced = _remeasure_replaced(
                        cfg, [(neu, hashes.get(alt, "")) for alt, neu in verschoben])
                    with self.lock:
                        conn = db_mod.connect(cfg)
                        try:
                            # Alle Zeilen in EINEM Aufruf (siehe _compact_rows()).
                            gebaut = self._compact_rows(
                                conn, cfg, [neu for _, neu in verschoben])
                            relinked.extend(
                                {"old": alt_p, "new": neu_p, "row": row}
                                for (alt_p, neu_p), row in zip(verschoben, gebaut))
                        finally:
                            conn.close()
                        self._rebuild(cfg)

        matched = set(found["matches"])
        unmatched = [m["path"] for m in missing
                     if m["path"] not in matched and m["path"] not in found["ambiguous"]]

        # Tracks, die schon in Rekordbox bekannt waren (vor dem Move) UND
        # gerade verschoben wurden, plus ein Retry aus einem frueheren
        # Fehlschlag -- fuer beide muss Rekordbox' eigene DjmdContent-Zeile
        # (FolderPath + Tags) nachgezogen werden, siehe rekordbox.py.
        rekordbox_moves = [
            {"path": r["new"], "prior_path": r["old"]}
            for r in relinked if r["old"] in rekordbox_before
        ] + [m for m in retry_moves
             if os.path.isfile(m["path"]) and self._authorize_path(m["path"])[1]]

        # Neu gemessen = andere Aufnahme: Rekordbox nicht umbiegen (die Zeile traegt
        # nach run_scan() schon die neue Kennung, deshalb ausdruecklich uebergeben).
        rekordbox_result = (_rekordbox_relocate(cfg, rekordbox_moves, replaced)
                            if rekordbox_moves else None)

        self._json({"ok": True, "relinked": relinked,
                    "ambiguous": [{"old": k, "candidates": v}
                                  for k, v in found["ambiguous"].items()],
                    "unmatched": unmatched, "checked": found["checked"],
                    "truncated": found["truncated"], "missing": len(missing),
                    "rekordbox": rekordbox_result})

    def _post_prune(self) -> None:
        """
        Entfernt Datenbankeintraege zu geloeschten Dateien. Loescht selbst
        nichts auf der Platte — die Dateien sind bereits weg.

        Sieht es nach einer nicht angeschlossenen Platte oder einem falschen Ordner
        aus (jobs.prune_risk()), kommt erst eine Rueckfrage: 409 mit "confirm",
        der Client wiederholt den Aufruf mit {"force": true}.
        """
        cfg = cfgmod.load()
        if not self._args(1_000).get("force"):
            conn = db_mod.connect(cfg)
            try:
                risk = jobs.prune_risk(conn, cfg)
            finally:
                conn.close()
            if risk["risky"]:
                self._json({"ok": False, "confirm": True, "count": len(risk["gone"]),
                            "total": risk["total"], "offline": risk["offline"],
                            "error": f"{len(risk['gone'])} von {risk['total']} Dateien fehlen."}, 409)
                return
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                existing = {r["path"] for r in conn.execute("SELECT path FROM files")
                            if os.path.isfile(r["path"])}
                gone = db_mod.prune_missing(conn, existing)
                total = conn.execute("SELECT COUNT(*) FROM files").fetchone()[0]
            finally:
                conn.close()
            # Ohne das liefert /tracktab.html weiter den alten Stand: die gerade
            # entfernten Zeilen staenden nach "Seite neu laden" wieder da,
            # samt gelber Hinweisleiste -- das Aufraeumen sah dann wirkungslos
            # aus, obwohl die DB laengst stimmte. Jeder andere zeilen-
            # aendernde Endpunkt backt ebenfalls neu.
            if gone:
                self._rebuild(cfg)
        self._json({"ok": True, "removed": len(gone), "paths": gone, "total": total})

    def _post_orphan_cleanup(self) -> None:
        """
        Sucht in den konfigurierten Bibliotheksordnern nach leeren
        Unterordnern (leer zaehlt auch mit nichts als .DS_Store darin) und
        verschiebt sie in den Papierkorb -- nur auf Knopfdruck in den
        Einstellungen, keine automatische Aufraeumaktion nach einem Scan.
        Ruehrt keine DB-Zeilen an: ein leerer Ordner enthaelt per Definition
        keine Audiodatei, also auch keinen erfassten Track.
        """
        cfg = cfgmod.load()
        found: list[str] = []
        for root in cfg.get("library_paths") or []:
            found.extend(media.find_empty_folders(root))
        removed: list[str] = []
        errors: list[dict] = []
        for p in found:
            try:
                media.move_to_trash(p)
                removed.append(p)
            except Exception as exc:                     # noqa: BLE001
                errors.append({"path": p, "error": str(exc)})
        self._json({"ok": True, "found": len(found), "removed": removed, "errors": errors})


    def _rebuild(self, cfg: dict) -> None:
        """
        Report als neu zu backen VORMERKEN — die eingebetteten Daten sind
        sonst veraltet.

        Kehrt sofort zurueck. Gebacken wird gebuendelt im Hintergrund (siehe
        _ReportBuilder) und spaetestens beim naechsten Ausliefern der Seite
        (_serve_report -> REPORT.flush()). Der Aufrufer darf sich also NICHT
        darauf verlassen, dass data/tracktab.html nach dieser Zeile bereits
        neu auf der Platte liegt -- wer den Stand wirklich braucht (Test,
        Herunterfahren, CLI), ruft REPORT.flush().

        Jeder Endpunkt, der Zeilen aendert oder loescht, kommt hier durch
        (siehe CLAUDE.md). Das ist damit die eine Stelle, an der die
        gemerkten Pfad-Freigaben (_authorize_fast) verfallen muessen --
        umbenannt, verschoben, in den Papierkorb, aus der DB entfernt. Das
        bleibt synchron: eine veraltete Freigabe waere ein Sicherheits-
        problem, kein Darstellungsfehler, und darf nicht auf einen
        Hintergrund-Thread warten.
        """
        _auth_cache.clear()
        REPORT.mark_dirty(cfg)

    def _reclassify(self, cfg: dict) -> dict:
        conn = db_mod.connect(cfg)
        try:
            return classify_mod.reclassify_all(conn, cfg)
        finally:
            conn.close()

    def _get_new_files(self) -> None:
        """Neue Dateien in den Bibliotheksordnern, die die Datenbank noch nicht
        kennt (Datei-Beobachter, app/newfiles.py). Nur lesen, kein Lock."""
        # Die Liste gilt auch bei abgeschaltetem Beobachter: der Scan merkt neue
        # Dateien dort ebenfalls vor (_after_scan()).
        cfg = cfgmod.load()
        on = bool(cfg.get("watch_library", True))
        # since: Zuordnungen des Hintergrundlaufs seit dieser Nummer mitliefern
        # (_NewFilesRelinker), ohne since nur die aktuelle Nummer.
        since = self._query().get("since")
        try:
            since_n = int(since) if since is not None else None
        except ValueError:
            since_n = None
        relink = NEW_FILES_RELINK.since(since_n)
        if since_n is None and NEW_FILES_RELINK.remeasured:
            # Die Seite kann geladen worden sein, bevor diese Dateien gemessen waren.
            # Zeilen frisch lesen: seither kann sich dort etwas geaendert haben.
            paths = list(NEW_FILES_RELINK.remeasured)
            conn = db_mod.connect(cfg)
            try:
                rows = self._compact_rows(conn, cfg, paths)
            finally:
                conn.close()
            relink["relinked"] = [{"old": p, "new": p, "row": r} for p, r in zip(paths, rows) if r]
        self._json({"ok": True, "enabled": on, "watcher": FSWATCH.status(),
                    "tags_filled": _TAGS_FILLED, **NEW_FILES.snapshot(), **relink})

    def _ingest_relink(self, cfg: dict, pool: list[str]) -> list[dict]:
        """Neue Dateien, die in Wahrheit verschoben/umbenannt sind (eine Zeile
        mit fehlender Datei passt eindeutig, jobs.find_relinks()): Zeile zieht
        um statt eines zweiten Tracks. Pool = ALLE gelisteten neuen Dateien,
        sonst waere die Eindeutigkeit nur je Block geprueft. Suchen (Tags
        lesen, stat) ohne Lock, Umschreiben unter Lock, Audio-Kennung und
        Neumessung einer anderen Aufnahme wieder ohne. Liefert kompakte
        Zeilen [{old, new, row}] fuer applyMovedPaths()."""
        with _NEW_RELINK_LOCK:
            return self._ingest_relink_locked(cfg, pool)

    def _ingest_relink_locked(self, cfg: dict, pool: list[str]) -> list[dict]:
        files = []
        for p in pool:
            try:
                files.append((p, os.stat(p).st_size, 0))
            except OSError:
                continue
        if not files:
            return []
        conn = db_mod.connect(cfg)
        try:
            matches, hashes, _new = jobs.find_relinks(conn, cfg, files, whole=True)
        finally:
            conn.close()
        if not matches:
            return []
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                relinked = jobs.apply_relinks(conn, matches, hashes, check_audio=False)
            finally:
                conn.close()
            if relinked:
                self._rebuild(cfg)
        if not relinked:
            return []
        for r in relinked:
            if r["audio_hash"]:
                fresh = media.audio_fingerprint(r["new"])
                r["replaced"] = bool(fresh and fresh != r["audio_hash"])
        replaced = [r["new"] for r in relinked if r["replaced"]]
        if replaced:
            try:
                jobs.run_scan(cfg, paths=replaced, force=True)
            except Exception as exc:                 # noqa: BLE001
                errlog.log("ingest: andere Aufnahme neu messen", exc)
        self._relink_followup(cfg, relinked, "neue Datei")
        with self.lock:
            conn = db_mod.connect(cfg)
            try:
                gebaut = self._compact_rows(conn, cfg, [r["new"] for r in relinked])
            finally:
                conn.close()
            self._rebuild(cfg)
        return [{"old": r["old"], "new": r["new"], "row": row}
                for r, row in zip(relinked, gebaut)]

    def _relink_followup(self, cfg: dict, relinked: list[dict], why: str) -> None:
        """Nacharbeit nach jobs.apply_relinks() (Scan und Aufnehmen): Protokoll,
        Music-Vormerkungen und -Index (CLAUDE.md: wer Pfade von Music-Tracks
        umschreibt, ruft MUSIC_TAGS.moved()), Rekordbox-Pfad fuer Tracks, die
        Rekordbox kennt (andere Aufnahme = ersetzen statt umbiegen)."""
        for r in relinked:
            audit_log.log("verschoben", r["new"], f"vorher {r['old']} ({why})")
        conn = db_mod.connect(cfg)
        try:
            rb_known = db_mod.rekordbox_known_paths(conn)
            in_music = set(db_mod.music_added_map(conn))
        finally:
            conn.close()
        music_pairs = {r["old"]: r["new"] for r in relinked if r["new"] in in_music}
        if music_pairs:
            MUSIC_TAGS.moved(music_pairs)
            MUSIC_INDEX.invalidate()
        moves = [{"path": r["new"], "prior_path": r["old"]}
                 for r in relinked if r["new"] in rb_known]
        if moves and self._rekordbox_available(cfg):
            try:
                _rekordbox_relocate(cfg, moves,
                                    [r["new"] for r in relinked if r.get("replaced")])
            except Exception as exc:                 # noqa: BLE001
                errlog.log(f"Rekordbox nach Verschiebung ({why})", exc)

    def _ingest_steps(self, cfg: dict) -> dict[str, bool]:
        """Welche Schritte das Aufnehmen neuer Dateien anbietet -- allein aus den
        Einstellungen (Nutzervorgabe: kein eigener Einstellungsblock, was dort
        aus ist, erscheint im Dialog gar nicht). Messen (Cutoff/Qualitaet) und
        Lautheit immer; Regeln, Umbenennen und Schreiben nach Rekordbox nie."""
        parts = jobs.analysis_parts(cfg)
        return {
            "measure": True,
            "loudness": True,
            "bpmkey": parts["bpmkey"],
            "genremood": parts["genremood"],
            "music": bool(cfg.get("external_music")),
            "rekordbox": self._rekordbox_available(cfg),
        }

    @staticmethod
    def _music_media_root(cfg: dict) -> str | None:
        """Medienordner von Music.app, abgeleitet aus den Pfaden, die dort schon
        liegen (music_added): der haeufigste Vorfahr namens "Media.localized",
        "Media" oder "iTunes Media". Sonst die Vorgabeorte, falls vorhanden.
        Music.app selbst gibt den Ort per AppleScript nicht heraus."""
        names = {"Media.localized", "Media", "iTunes Media"}
        counts: dict[str, int] = {}
        conn = db_mod.connect(cfg)
        try:
            added = list(db_mod.music_added_map(conn))
        finally:
            conn.close()
        for path in added[:5000]:
            parts = path.split(os.sep)
            for i in range(len(parts) - 1, 0, -1):
                if parts[i] in names:
                    root = os.sep.join(parts[:i + 1])
                    counts[root] = counts.get(root, 0) + 1
                    break
        if counts:
            return max(counts, key=counts.get)
        home = os.path.expanduser("~/Music")
        for cand in ("Music/Media.localized", "Music/Media", "iTunes/iTunes Media"):
            full = os.path.join(home, cand)
            if os.path.isdir(full):
                return full
        return None

    def _get_new_files_plan(self) -> None:
        """Daten fuer den Aufnehmen-Dialog: alle fertigen neuen Dateien (nicht
        nur die ersten 200), die angebotenen Schritte (_ingest_steps()), die Zahl
        der Worker fuer die Zeitschaetzung und -- nur mit Music.app -- welche
        Dateien ausserhalb des Music-Medienordners liegen (Hinweis "Dateien beim
        Hinzufuegen kopieren"). Nur lesen."""
        cfg = cfgmod.load()
        snap = NEW_FILES.snapshot(limit=newfiles_mod.MAX_PENDING)
        steps = self._ingest_steps(cfg)
        outside: list[str] = []
        media_root = None
        if steps["music"]:
            media_root = self._music_media_root(cfg)
            if media_root:
                prefix = os.path.realpath(media_root) + os.sep
                outside = [p for p in snap["paths"] if media.music_supports(p)
                           and not os.path.realpath(p).startswith(prefix)]
        self._json({"ok": True, "paths": snap["paths"], "steps": steps,
                    "workers": cfgmod.worker_count(), "media_root": media_root,
                    "outside_media": outside, "scan_running": SCAN.is_running()})

    def _post_settings(self) -> None:
        try:
            payload = json.loads(self._body(1_000_000).decode("utf-8"))
            old_cfg = dict(cfgmod.load())
            cfg = settings_mod.save(payload)
        except ValueError as exc:
            self._fail(str(exc))
            return
        except (KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return

        with self.lock:
            stats = self._reclassify(cfg)
            self._rebuild(cfg)
        # Ordner oder Schalter geaendert: Strom nur bei anderen Ordnern neu
        # (neue Ordner gleicht der Beobachter selbst ab), Endungen/
        # ausgeschlossene Ordner gleicht NEW_FILES ab.
        def _fswatch_settings() -> None:
            FSWATCH.refresh()
            NEW_FILES.settings_changed(old_cfg, cfg)
        threading.Thread(target=_fswatch_settings, name="fswatch-refresh",
                         daemon=True).start()
        # Regeln/Wortlisten der Auffaelligkeiten geaendert: im Hintergrund neu pruefen.
        threading.Thread(target=_recheck_tags_if_new, args=(cfg, 2),
                         name="tagcheck", daemon=True).start()
        self._json({"ok": True, "values": settings_mod.current(cfg),
                    "extensions": cfgmod.allowed_extensions(cfg), **stats})

    def _post_shops(self) -> None:
        try:
            payload = json.loads(self._body(200_000).decode("utf-8"))
            shops = settings_mod.save_shops(payload.get("shops") or [])
        except ValueError as exc:
            self._fail(str(exc))
            return
        except (KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        self._json({"ok": True, "shops": shops})

    def _post_autocue_slots(self) -> None:
        """Slot-Belegung von Auto Cue speichern (Einstellungsseite, eigener Knopf)."""
        try:
            payload = json.loads(self._body(100_000).decode("utf-8"))
            slots = settings_mod.save_autocue_slots(payload["slots"])
        except ValueError as exc:
            self._fail(str(exc))
            return
        except (KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        self._json({"ok": True, "slots": slots})

    def _autocue_models_reply(self, **extra) -> None:
        self._json({"ok": True, "models": settings_mod.autocue_models_info(), **extra})

    def _post_autocue_model_import(self) -> None:
        """Auto-Cue-Modell als ZIP in die Modellbibliothek laden (autocue/package.py).
        Koerper = die ZIP-Datei, Name optional per ?name=. Gilt erst nach Auswahl
        (ausser es ist das erste Modell)."""
        name = self._query().get("name", "")
        try:
            data = self._body(160 * 1024 * 1024)
            model_id, manifest = autocue_package.install(data, name)
        except ValueError as exc:                      # auch autocue_package.PackageError
            self._fail(str(exc))
            return
        except OSError as exc:
            self._fail(f"Modell konnte nicht gespeichert werden: {exc}", 500)
            return
        audit_log.log("autocue-model-import", model_id, str(manifest.get("trained_at")))
        self._autocue_models_reply(id=model_id)

    def _autocue_model_payload(self) -> dict:
        payload = json.loads(self._body(10_000).decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("Ungültige Anfrage")
        return payload

    def _post_autocue_model_select(self) -> None:
        """Geltendes Modell waehlen (id der Bibliothek)."""
        try:
            model_id = settings_mod.save_autocue_model(self._autocue_model_payload().get("id"))
        except ValueError as exc:
            self._fail(str(exc))
            return
        self._autocue_models_reply(active=model_id)

    def _post_autocue_model_rename(self) -> None:
        from .autocue import library as autocue_library
        try:
            payload = self._autocue_model_payload()
            autocue_library.rename(str(payload.get("id") or ""), payload.get("name"))
        except ValueError as exc:
            self._fail(str(exc))
            return
        except OSError as exc:
            self._fail(f"Modell konnte nicht umbenannt werden: {exc}", 500)
            return
        self._autocue_models_reply()

    def _post_autocue_model_delete(self) -> None:
        """Eigenes Modell in die Sicherung verschieben; galt es, gilt danach der juengste verbliebene."""
        from .autocue import library as autocue_library
        try:
            model_id = str(self._autocue_model_payload().get("id") or "")
            autocue_library.delete(model_id, str(cfgmod.resolve("backup") / "autocue-models" / "deleted"))
        except ValueError as exc:
            self._fail(str(exc))
            return
        except OSError as exc:
            self._fail(f"Modell konnte nicht gelöscht werden: {exc}", 500)
            return
        audit_log.log("autocue-model-delete", model_id, "")
        self._autocue_models_reply()

    def _post_autocue_train(self, check_only: bool = False) -> None:
        """Training in der App (autocue/training/job.py). check_only: nur zaehlen, wie
        viele Tracks taugen. Koerper {name, training, check (Anzeigenamen),
        training_paths, check_paths}: die Pfade schickt der Client, weil nur er den
        Inhalt smarter Playlisten kennt; genutzt wird davon nur, was als Track mit
        Hand-Cues in der DB steht (dataset.candidates()), fremde Pfade sind wirkungslos.
        Was woraus gelernt wird, kommt aus der gespeicherten Slot-Belegung. Laeuft im
        Hintergrund, ohne self.lock."""
        from .autocue.training import job as autocue_job

        def path_list(raw):
            if raw is None:
                return None
            if not isinstance(raw, list):
                raise ValueError("Ungültige Trackliste")
            return [str(p) for p in raw if isinstance(p, str) and p][:200_000]

        try:
            payload = json.loads(self._body(64 * 1024 * 1024).decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("Ungültige Anfrage")
            params = {"training": str(payload.get("training") or "")[:300],
                      "check": str(payload.get("check") or "")[:300],
                      "training_paths": path_list(payload.get("training_paths")),
                      "check_paths": path_list(payload.get("check_paths")),
                      "name": str(payload.get("name") or "")}
        except ValueError as exc:
            self._fail(str(exc))
            return
        cfg = cfgmod.load()
        if check_only:
            self._json(autocue_job.TrainJob.check(cfg, params))
            return
        try:
            state = autocue_job.JOB.start(cfg, params)
        except (autocue_job.JobError, ValueError) as exc:
            self._fail(str(exc))
            return
        audit_log.log("autocue-train", params["training"], params["name"])
        self._json({"ok": True, **state})

    def _get_autocue_model_export(self) -> None:
        """Ein Modell als ZIP herunterladen (zum Weitergeben, Import auf einem anderen Rechner)."""
        from .autocue import library as autocue_library
        model_id = self._query().get("id", "")
        entry = next((e for e in autocue_library.entries() if e["id"] == model_id), None)
        if entry is None:
            self._send(404, "Modell nicht gefunden".encode("utf-8"), "text/plain; charset=utf-8")
            return
        label = entry["name"] or "TrackTab"
        stamp = (entry["trained_at"] or "")[:10]
        safe = "".join(c for c in f"Auto-Cue-Modell {label} {stamp}".strip()
                       if c not in ('\r', '\n', '"', "/", "\\", ":"))[:120] + ".zip"
        ascii_name = safe.encode("ascii", "replace").decode("ascii").replace("?", "_")
        fd, tmp_path = tempfile.mkstemp(suffix=".zip")
        os.close(fd)
        try:
            autocue_package.export(model_id, tmp_path)
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Length", str(os.path.getsize(tmp_path)))
            self.send_header("Content-Disposition",
                             f'attachment; filename="{ascii_name}"; '
                             f"filename*=UTF-8''{quote(safe, safe='')}")
            self._security_headers()
            self.end_headers()
            with open(tmp_path, "rb") as fh:
                try:
                    shutil.copyfileobj(fh, self.wfile, _CHUNK)
                except (BrokenPipeError, ConnectionResetError):
                    return
        except (ValueError, OSError) as exc:
            self._send(500, str(exc).encode("utf-8"), "text/plain; charset=utf-8")
        finally:
            try:
                os.remove(tmp_path)
            except OSError:
                pass

    def _post_playlist(self) -> None:
        """Einen Baumknoten anlegen, aendern, verschieben oder loeschen.

        Bewusst OHNE _rebuild(): der Client zieht den Baum live ueber
        /api/playlists nach (siehe _get_playlists()).
        """
        try:
            payload = json.loads(self._body(200_000).decode("utf-8"))
            op = str(payload.get("op") or "")
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        if op not in ("create", "update", "move", "delete", "reorder", "lock", "duplicate"):
            self._fail("Unbekannte Aktion")
            return

        with self.lock:
            conn = db_mod.connect(cfgmod.load())
            try:
                node = self._playlist_apply(conn, op, payload)
            except ValueError as exc:
                self._fail(str(exc))
                return
            finally:
                conn.close()
        self._json({"ok": True, **node})

    # Erlaubte Farbtoken. Bewusst KEIN freier Hex-Wert: nur so bleibt der
    # Kontrast in beiden Themes garantiert, ohne dass die Oberflaeche etwas
    # ueber das Theme wissen muesste. Zwei Gruppen, beide als CSS-Variablen
    # in app.css hinterlegt: die 12 Playlist-Farben (--fl1..--fl12, auch fuer
    # als Merkliste markierte Playlisten) und die 5 Statusfarben, die im
    # Tool ohnehin schon fuer die Verdikt-Abzeichen benutzt werden (--ok
    # gruen, --susp orange, --fake rot, --unk grau, --accent blau). Letztere
    # tragen die festen Status-Listen (db._SYSTEM_PLAYLISTS), damit Baum und
    # Abzeichen in der Tabelle dieselbe Farbe zeigen.
    _PLAYLIST_COLORS = ({f"fl{i}" for i in range(1, 13)}
                        | {"ok", "susp", "fake", "unk", "accent"})

    # Nachfolger der frueheren 3 fest benannten Merklisten-Slots -- jetzt
    # eine beliebige normale Playlist, aber weiterhin gedeckelt, damit
    # Schnell-Filter-Tabs und Zeilen-Knoepfe nicht unbegrenzt wachsen.
    _MAX_FAV_SLOTS = 4

    @classmethod
    def _resolve_fav_slot(cls, conn, node_id: str, current_slot, merkliste: bool):
        """Naechsten freien Merklisten-Slot (1..4) vergeben bzw. wieder
        freigeben. Wirft ValueError, wenn bereits alle Slots belegt sind."""
        if not merkliste:
            return None
        if current_slot:
            return current_slot
        used = {r["fav_slot"] for r in conn.execute(
            "SELECT fav_slot FROM playlists WHERE fav_slot IS NOT NULL AND id != ?",
            (node_id,))}
        for slot in range(1, cls._MAX_FAV_SLOTS + 1):
            if slot not in used:
                return slot
        raise ValueError(f"Es sind bereits {cls._MAX_FAV_SLOTS} Merklisten markiert.")

    @staticmethod
    def _clean_generator_config(raw):
        """Einstellungen eines Playlist-Generators pruefen (Kurve, Slots,
        Filter, Gates, Regler). Wie bei Smart Playlists wertet ausschliesslich
        der Client aus (app/webui/generator.js) -- hier zaehlt nur die Form.
        Pfade stehen bewusst NICHT darin, die Belegung liegt in
        'playlist_items' (siehe db.PLAYLIST_KINDS)."""
        if raw in (None, ""):
            return None
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except ValueError as exc:
                raise ValueError(f"Generator-Einstellungen nicht lesbar: {exc}") from exc
        if not isinstance(raw, dict):
            raise ValueError("Generator-Einstellungen müssen ein Objekt sein.")
        slots = raw.get("slots")
        if not isinstance(slots, list) or len(slots) > 200:
            raise ValueError("Ein Generator hat bis zu 200 Slots.")
        if not all(isinstance(s, dict) for s in slots):
            raise ValueError("Slots müssen Objekte sein.")
        text = json.dumps(raw, ensure_ascii=False)
        if len(text) > 50_000:
            raise ValueError("Generator-Einstellungen sind zu gross.")
        return text

    @classmethod
    def _clean_rules_for(cls, kind: str, raw):
        """'rules' je Listenart: Generator-Einstellungen oder Regelwerk."""
        if kind == "generator":
            return cls._clean_generator_config(raw)
        return cls._clean_playlist_rules(raw)

    @staticmethod
    def _clean_playlist_rules(raw):
        """Regelwerk einer Smart Playlist pruefen. Gespeichert wird JSON-Text,
        ausgewertet wird ausschliesslich im Client (die Zeilen liegen dort
        ohnehin vollstaendig vor). Hier wird deshalb nur die Form geprueft --
        kein Feld- oder Operatornamen-Abgleich, der sonst bei jeder neuen
        Regelart an zwei Stellen gepflegt werden muesste."""
        if raw in (None, ""):
            return None
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except ValueError as exc:
                raise ValueError(f"Regelwerk nicht lesbar: {exc}") from exc
        if not isinstance(raw, dict):
            raise ValueError("Regelwerk muss ein Objekt sein.")
        rules = raw.get("rules")
        if not isinstance(rules, list) or len(rules) > 50:
            raise ValueError("Regelwerk braucht bis zu 50 Regeln.")
        text = json.dumps(raw, ensure_ascii=False)
        if len(text) > 20_000:
            raise ValueError("Regelwerk ist zu gross.")
        return text

    @staticmethod
    def _clean_playlist_style(value: dict, key: str):
        """Symbol bzw. Farbe aus einer Anfrage saeubern. Leer heisst
        ausdruecklich 'keine Angabe' (Vorgabe), nicht 'ungueltig'."""
        raw = value.get(key)
        if raw in (None, ""):
            return None
        text = str(raw)
        if key == "color":
            # Palette oder eigene Farbe aus dem Farbwaehler.
            if re.fullmatch(r"#[0-9a-fA-F]{6}", text):
                return text.lower()
            return text if text in _Handler._PLAYLIST_COLORS else None
        # "sym:<lucide-name>" (laengster bekannter Name ca. 30 Zeichen) oder
        # "emoji:<zeichen>" -- 4 Zeichen (Stand der fruehren Einzelzeichen-
        # Icons) haette hier "sym:bot" zu "sym:" verstuemmelt und jedes
        # Lucide-Icon unbemerkt verworfen. Nie Markup: die Oberflaeche setzt
        # einen Wert mit "<" als fertiges HTML ein (eigene Icons), ein
        # gespeichertes "<img onerror=...>" liefe dort als Skript
        # (siehe userIconValue() in app.js).
        text = text[:48]
        if any(c in text for c in '<>"&'):
            return None
        if text.startswith("sym:") and not re.fullmatch(r"sym:[a-z0-9-]{1,44}", text):
            return None
        return text

    @staticmethod
    def _check_parent_unlocked(conn, parent_id) -> None:
        """Ein gesperrter Ordner nimmt nichts auf und gibt nichts her."""
        if not parent_id:
            return
        parent = db_mod.playlist_by_id(conn, parent_id)
        if parent and parent.get("locked"):
            raise ValueError(f"Der Ordner „{parent['name']}“ ist gesperrt.")

    def _playlist_apply(self, conn, op: str, payload: dict) -> dict:
        """Der eigentliche Schreibvorgang -- ausgelagert, damit _post_playlist()
        nur noch Transport und Fehlerbehandlung macht. Wirft ValueError mit
        einem fuer den Nutzer lesbaren Text."""
        if op == "create":
            name = str(payload.get("name") or "").strip()[:80]
            if not name:
                raise ValueError("Die Liste braucht einen Namen.")
            kind = str(payload.get("kind") or "playlist")
            if kind not in db_mod.PLAYLIST_KINDS:
                raise ValueError("Unbekannte Listenart")
            parent = payload.get("parent_id") or None
            if parent and db_mod.playlist_by_id(conn, parent) is None:
                raise ValueError("Der Zielordner existiert nicht mehr.")
            self._check_parent_unlocked(conn, parent)
            # Undurchsichtige, zufaellige id statt eines aus dem Namen
            # abgeleiteten Slugs (wie bei den Shops): Playlisten werden oft
            # umbenannt, und eine id, die dann nicht mehr zum Namen passt,
            # waere in Datenbank und Protokollen irrefuehrend.
            pid = "pl" + uuid.uuid4().hex[:10]
            fav_slot = None
            if "merkliste" in payload:
                if kind != "playlist":
                    raise ValueError("Nur normale Playlisten lassen sich als Merkliste markieren.")
                fav_slot = self._resolve_fav_slot(conn, pid, None, bool(payload["merkliste"]))
            node = db_mod.save_playlist(conn, {
                "id": pid,
                "parent_id": parent, "kind": kind, "name": name,
                "icon": self._clean_playlist_style(payload, "icon"),
                "color": self._clean_playlist_style(payload, "color"),
                "rules": self._clean_rules_for(kind, payload.get("rules")),
                "seq": int(payload.get("seq") or 0),
                "fav_slot": fav_slot,
            })
            return {"node": node}

        if op == "reorder":
            # Geschwister einer Ebene komplett neu durchnummerieren. Einzelne
            # seq-Werte zu setzen waere fehleranfaellig (Luecken, Dubletten);
            # der Client kennt die gewuenschte Reihenfolge ohnehin vollstaendig.
            parent = payload.get("parent_id") or None
            self._check_parent_unlocked(conn, parent)
            ids = [str(x) for x in (payload.get("ids") or [])]
            for seq, pid in enumerate(ids):
                node = db_mod.playlist_by_id(conn, pid)
                if node is None or (node.get("parent_id") or None) != parent:
                    continue          # zwischenzeitlich verschoben oder weg
                node["seq"] = seq
                db_mod.save_playlist(conn, node)
            return {"reordered": len(ids)}

        node_id = str(payload.get("id") or "")
        current = db_mod.playlist_by_id(conn, node_id)
        if current is None:
            raise ValueError("Diese Liste existiert nicht mehr.")
        # Feste Listen: Symbol, Regelwerk, Name und Farbe der Status-Listen
        # gehoeren uns (bei jedem Start aus db._SYSTEM_PLAYLISTS neu gesetzt);
        # geloescht werden koennen sie nicht. Dem Nutzer gehoeren Position
        # ('move'/'reorder'), Sperre und beim Ordner Name und Farbe.
        if current.get("system"):
            if op == "delete":
                raise ValueError("Feste Listen lassen sich nicht löschen.")
            if op == "update":
                erlaubt = {"color", "name"} if current["kind"] == "folder" else set()
                gesperrt = [k for k in ("name", "icon", "color", "rules", "merkliste")
                            if k in payload and k not in erlaubt]
                if gesperrt:
                    raise ValueError("Symbol, Name und Farbe fester Listen sind gesperrt.")

        if op == "lock":
            current["locked"] = 1 if payload.get("locked") else 0
            return {"node": db_mod.save_playlist(conn, current)}

        # Gesperrt heisst: weder umbenennen noch verschieben noch loeschen
        # (und bei Ordnern: nichts hinein, nichts heraus). Aufheben geht nur
        # ueber op 'lock'.
        if current.get("locked"):
            raise ValueError("Diese Liste ist gesperrt. Zum Ändern zuerst entsperren.")
        self._check_parent_unlocked(conn, current.get("parent_id"))

        if op == "duplicate":
            # Ordner samt Unterordnern und Listen; einzelne Listen kopiert der
            # Client ueber 'create' (duplicateNodeItem()).
            if current["kind"] != "folder":
                raise ValueError("Nur Ordner lassen sich so duplizieren.")
            name = str(payload.get("name") or "").strip()[:80]
            if not name:
                raise ValueError("Die Liste braucht einen Namen.")
            raw = payload.get("names")
            names = {str(k): str(v).strip()[:80] for k, v in raw.items()} if isinstance(raw, dict) else {}
            ids = db_mod.duplicate_playlist_tree(
                conn, node_id, name, lambda: "pl" + uuid.uuid4().hex[:10], names)
            return {"node": db_mod.playlist_by_id(conn, ids[node_id]), "ids": ids}

        if op == "delete":
            for nid in db_mod.playlist_descendants(conn, node_id):
                sub = db_mod.playlist_by_id(conn, nid)
                if sub and sub.get("locked"):
                    raise ValueError(f"„{sub['name']}“ ist gesperrt und liegt in dieser Auswahl.")
            return {"deleted": db_mod.delete_playlist(conn, node_id)}

        if op == "move":
            parent = payload.get("parent_id") or None
            self._check_parent_unlocked(conn, parent)
            if parent and db_mod.playlist_by_id(conn, parent) is None:
                raise ValueError("Der Zielordner existiert nicht mehr.")
            if not db_mod.playlist_can_reparent(conn, node_id, parent):
                raise ValueError("Ein Ordner kann nicht in sich selbst liegen.")
            current["parent_id"] = parent
            current["seq"] = int(payload.get("seq") or 0)
            return {"node": db_mod.save_playlist(conn, current)}

        # op == "update": nur die mitgeschickten Felder anfassen, damit ein
        # reines Umbenennen Farbe/Symbol/Regeln nicht stillschweigend leert.
        for key in ("name", "icon", "color", "rules"):
            if key not in payload:
                continue
            if key in ("icon", "color"):
                current[key] = self._clean_playlist_style(payload, key)
            elif key == "rules":
                current[key] = self._clean_rules_for(current["kind"], payload[key])
            else:
                current[key] = payload[key]
        if "merkliste" in payload:
            if current["kind"] != "playlist":
                raise ValueError("Nur normale Playlisten lassen sich als Merkliste markieren.")
            current["fav_slot"] = self._resolve_fav_slot(
                conn, node_id, current.get("fav_slot"), bool(payload["merkliste"]))
        current["name"] = str(current.get("name") or "").strip()[:80]
        if not current["name"]:
            raise ValueError("Die Liste braucht einen Namen.")
        return {"node": db_mod.save_playlist(conn, current)}

    def _post_playlist_import(self) -> None:
        """M3U/M3U8-Pfade als neue Playlist anlegen. Der Client liest und
        zerlegt die Datei, hier werden die Pfade nur der Datenbank zugeordnet:
        erst exakt, sonst ueber einen EINDEUTIGEN Dateinamen (M3U-Dateien von
        anderen Rechnern haben andere Ordner). Nicht Gefundenes wird gemeldet."""
        try:
            payload = json.loads(self._body(5_000_000).decode("utf-8"))
            name = str(payload.get("name") or "").strip()[:80]
            paths = [str(x) for x in (payload.get("paths") or [])][:50_000]
            parent = payload.get("parent_id") or None
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        if not name:
            self._fail("Die Liste braucht einen Namen.")
            return
        with self.lock:
            conn = db_mod.connect(cfgmod.load())
            try:
                if parent and db_mod.playlist_by_id(conn, parent) is None:
                    self._fail("Der Zielordner existiert nicht mehr.")
                    return
                try:
                    self._check_parent_unlocked(conn, parent)
                except ValueError as exc:
                    self._fail(str(exc))
                    return
                by_name: dict[str, list[str]] = {}
                for r in conn.execute("SELECT path FROM files"):
                    by_name.setdefault(os.path.basename(r["path"]).lower(), []).append(r["path"])
                found: list[str] = []
                missing = 0
                for p in paths:
                    if db_mod.row_for_path(conn, p) is not None:
                        found.append(p)
                        continue
                    cand = by_name.get(os.path.basename(p).lower(), [])
                    if len(cand) == 1:
                        found.append(cand[0])
                    else:
                        missing += 1
                pid = "pl" + uuid.uuid4().hex[:10]
                node = db_mod.save_playlist(conn, {
                    "id": pid, "parent_id": parent, "kind": "playlist", "name": name})
                db_mod.add_playlist_items(conn, pid, found)
            finally:
                conn.close()
        self._json({"ok": True, "node": node, "added": len(found), "missing": missing})

    def _post_playlist_items(self) -> None:
        """Tracks einer Playlist zuordnen, entfernen oder komplett neu setzen.

        'set' traegt die ganze Reihenfolge -- das ist der Weg fuer Umsortieren
        und fuer das Zuruecknehmen einer Aenderung. Pfade werden wie ueberall
        gegen die Datenbank geprueft; unbekannte werden gemeldet statt still
        uebergangen, sonst bliebe ein Fehlgriff im Client unsichtbar.
        """
        try:
            payload = json.loads(self._body(5_000_000).decode("utf-8"))
            op = str(payload.get("op") or "")
            node_id = str(payload.get("id") or "")
            paths = [str(x) for x in (payload.get("paths") or [])]
        except (ValueError, KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        if op not in ("add", "remove", "set"):
            self._fail("Unbekannte Aktion")
            return

        with self.lock:
            conn = db_mod.connect(cfgmod.load())
            try:
                node = db_mod.playlist_by_id(conn, node_id)
                if node is None:
                    self._fail("Diese Liste existiert nicht mehr.")
                    return
                # Ein Generator speichert seine Belegung wie eine normale
                # Playlist (siehe db.PLAYLIST_KINDS).
                if node["kind"] not in ("playlist", "generator"):
                    self._fail("Nur reguläre Playlisten nehmen Tracks auf.")
                    return
                if node.get("locked"):
                    self._fail("Diese Playlist ist gesperrt. Zum Ändern zuerst entsperren.")
                    return
                # Beim Entfernen nicht gegen 'files' pruefen: ein Eintrag darf
                # auch dann heraus, wenn die Datei inzwischen weg ist.
                unknown: list[str] = []
                if op in ("add", "set"):
                    known = []
                    for path in paths:
                        if db_mod.row_for_path(conn, path) is None:
                            unknown.append(path)
                        else:
                            known.append(path)
                    paths = known
                if op == "add":
                    changed = db_mod.add_playlist_items(conn, node_id, paths)
                elif op == "remove":
                    changed = db_mod.remove_playlist_items(conn, node_id, paths)
                else:
                    changed = db_mod.set_playlist_items(conn, node_id, paths)
                items = db_mod.playlist_items_map(conn).get(node_id, [])
            finally:
                conn.close()
        self._json({"ok": True, "id": node_id, "changed": changed,
                    "items": items, "unknown": unknown})

    def _post_columns(self) -> None:
        """Standard-Spalten einer Ansicht (Bearbeiten/Player) speichern --
        Reihenfolge, ausgeblendete Spalten und Breiten. Sie gelten fuer jede
        Liste ohne eigene Zuordnung (siehe _post_column_assign())."""
        try:
            payload = json.loads(self._body(20_000).decode("utf-8"))
            layout = payload.get("layout") or "edit"
            # Anders als die uebrigen Einstellungen kommen Spalten-Speicherungen
            # unbeaufsichtigt und schnell hintereinander (jedes Loslassen des
            # Ziehgriffs, jedes Haekchen) -- ohne Schloss koennten sich zwei
            # Lese-Aendere-Schreibe-Folgen auf config.local.yaml ueberholen.
            with self.lock:
                saved = settings_mod.save_columns(
                    layout, payload.get("order") or [], payload.get("hidden") or [],
                    payload.get("widths") or {})
        except ValueError as exc:
            self._fail(str(exc))
            return
        except (KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        self._json({"ok": True, "layout": layout, **saved})

    def _post_drop_columns(self) -> None:
        """Spalten der Einzelpruefungen speichern -- unabhaengig von
        _post_columns()/den Ansichten der Haupttabelle, siehe
        settings.save_drop_columns()."""
        try:
            payload = json.loads(self._body(20_000).decode("utf-8"))
            with self.lock:
                saved = settings_mod.save_drop_columns(
                    payload.get("order") or [], payload.get("hidden") or [],
                    payload.get("widths") or {})
        except (KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        self._json({"ok": True, **saved})

    def _post_column_views(self) -> None:
        """Die gespeicherten Spaltenansichten am Stueck ersetzen -- anlegen,
        umbenennen, loeschen und jede Aenderung an einer aktiven Ansicht laufen
        ueber denselben Weg. Der Client haelt die vollstaendige Liste ohnehin
        im Speicher; ein Einzelsatz-Protokoll braeuchte hier nur mehr
        Zustaende, die auseinanderlaufen koennen."""
        try:
            payload = json.loads(self._body(200_000).decode("utf-8"))
            if isinstance(payload.get("view"), dict):
                # Einzelne Ansicht (Spalten-Menue): ersetzt nur diese, eine
                # geloeschte kommt dadurch nicht zurueck (save_column_view()).
                with self.lock:
                    saved = settings_mod.save_column_view(payload["view"], bool(payload.get("create")))
                self._json({"ok": True, **saved})
                return
            with self.lock:
                saved = settings_mod.save_column_views(
                    payload.get("column_views") or [],
                    # Nicht mitgeschickt = unveraendert lassen (Spalten-Menue),
                    # mitgeschickt = setzen (Einstellungs-Dialog).
                    payload.get("drop_view") if "drop_view" in payload else None,
                    payload.get("edit_view") if "edit_view" in payload else None,
                    payload.get("player_view") if "player_view" in payload else None)
        except ValueError as exc:
            self._fail(str(exc))
            return
        except (KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        self._json({"ok": True, **saved})

    def _post_default_search_filter(self) -> None:
        """Standard-Suchfilter aus dem Suchfeld speichern/entfernen/ersetzen
        ({add}, {remove} bzw. {replace: {old, new}}, je eine Zeile). Reine Einstellung, filtert nur im Client
        -- deshalb kein _rebuild() und kein self.lock (settings._LOCAL_LOCK
        reicht fuer die Lese-Aendere-Schreibe-Folge)."""
        try:
            payload = json.loads(self._body(20_000).decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("Ungültige Anfrage")
            lines = settings_mod.save_default_search_filter(payload.get("add"), payload.get("remove"),
                                                            payload.get("replace"))
        except settings_mod.StaleSearchFilterError as exc:
            self._json({"ok": False, "stale": True, "error": str(exc), "filters": exc.lines}, 409)
            return
        except ValueError as exc:
            self._fail(str(exc))
            return
        except (KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        self._json({"ok": True, "filters": lines})

    def _post_replace_rules(self) -> None:
        """Gespeicherte Ersetzungsregeln (Suchen & Ersetzen) am Stueck ersetzen.
        Unter self.lock wie _post_generator_curves(). Ignorierungen geloeschter
        oder inhaltlich geaenderter Regeln (settings.stale_rule_codes()) fallen
        mit weg, die Antwort nennt deren Codes ('ignored_cleared')."""
        try:
            payload = json.loads(self._body(200_000).decode("utf-8"))
            with self.lock:
                old = list(cfgmod.load().get("replace_rules") or [])
                rules = settings_mod.save_replace_rules(payload.get("rules") or [])
                cleared = settings_mod.stale_rule_codes(old, rules)
                if cleared:
                    conn = db_mod.connect(cfgmod.load())
                    try:
                        db_mod.clear_ignored_issue_codes(conn, cleared)
                    finally:
                        conn.close()
        except ValueError as exc:
            self._fail(str(exc))
            return
        except (KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        self._json({"ok": True, "replace_rules": rules, "ignored_cleared": cleared})

    def _post_generator_curves(self) -> None:
        """Eigene Energiekurven des Generators am Stueck ersetzen (anlegen,
        ueberschreiben, loeschen). Unter self.lock wie die Spalten-Endpunkte:
        Lese-Aendere-Schreibe auf config.local.yaml."""
        try:
            payload = json.loads(self._body(200_000).decode("utf-8"))
            with self.lock:
                curves = settings_mod.save_generator_curves(payload.get("curves") or [])
        except ValueError as exc:
            self._fail(str(exc))
            return
        except (KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        self._json({"ok": True, "generator_curves": curves})

    def _post_column_assign(self) -> None:
        """Einer Liste eine gespeicherte Spaltenansicht zuordnen (leere 'id' =
        zurueck auf die Standard-Spalten)."""
        try:
            payload = json.loads(self._body(20_000).decode("utf-8"))
            with self.lock:
                assign = settings_mod.save_column_assign(
                    payload.get("view") or "", payload.get("id") or "")
        except ValueError as exc:
            self._fail(str(exc))
            return
        except (KeyError, TypeError) as exc:
            self._fail(f"Ungültige Anfrage: {exc}")
            return
        self._json({"ok": True, "column_view_assign": assign})

    def _post_settings_reset(self) -> None:
        try:
            payload = json.loads(self._body(100_000).decode("utf-8") or "{}")
            cfg = settings_mod.reset(payload.get("group"))
        except ValueError as exc:
            self._fail(str(exc))
            return
        with self.lock:
            stats = self._reclassify(cfg)
            self._rebuild(cfg)
        self._json({"ok": True, "values": settings_mod.current(cfg),
                    "shops": cfg.get("shops", []), **stats})

    def _post_quit(self) -> None:
        """
        Server sauber beenden -- der einzige Weg dorthin, wenn die App per
        Doppelklick statt aus dem Terminal gestartet wurde (kein Strg+C).

        Ein laufender Scan wird nicht stillschweigend abgeschnitten: dann
        erst nach ausdruecklicher Bestaetigung (force), sonst 409, damit der
        Client nachfragen kann. Backup und Wiederherstellung halten das Beenden
        ganz auf, auch mit force (Nutzervorgabe): erst fertig oder abgebrochen.
        """
        try:
            payload = json.loads(self._body(10_000).decode("utf-8"))
        except ValueError:
            payload = {}                       # leerer Body ist erlaubt
        force = bool(payload.get("force")) if isinstance(payload, dict) else False

        blocker = fullbackup.quit_blocker()              # vor dem Scan: der liefe sonst schon aus
        if blocker:
            self._json({"ok": False, "blocked": blocker["kind"], "cancellable": blocker["cancellable"],
                        "error": QUIT_BLOCKED[blocker["kind"]]}, 409)
            return
        if SCAN.is_running():
            if not force:
                self._json({"ok": False, "scan_running": True,
                            "error": "Es läuft noch ein Scan."}, 409)
                return
            SCAN.cancel()
        from .autocue.training import job as autocue_job
        if autocue_job.JOB.is_running():
            if not force:
                self._json({"ok": False, "training_running": True,
                            "error": "Es läuft noch ein Auto-Cue-Training."}, 409)
                return
            autocue_job.JOB.cancel()

        if not request_stop(delay=0.4):
            self._fail("Der Server läuft nicht über serve() und kann sich "
                       "nicht selbst beenden.", 500)
            return
        self._json({"ok": True})

    def _post_reclassify(self) -> None:
        cfg = cfgmod.load()
        with self.lock:
            stats = self._reclassify(cfg)
            self._rebuild(cfg)
        self._json({"ok": True, **stats})

    def _post_scan(self) -> None:
        try:
            payload = json.loads(self._body(100_000).decode("utf-8") or "{}")
        except ValueError:
            payload = {}
        if SCAN.is_running():
            self._fail("Es läuft bereits ein Scan", 409)
            return
        if fullbackup.JOB.is_running() and fullbackup.JOB.state.get("kind") in ("backup", "once", "migrate"):
            # "migrate": der Umzugsmodus gilt erst, wenn das Backup ausgepackt ist. Ein bis
            # dahin gestarteter Scan schriebe spaeter in die ausgetauschte Datenbank.
            self._fail("Es läuft gerade ein komplettes Backup. Bitte danach scannen."
                       if fullbackup.JOB.state["kind"] != "migrate" else
                       "Es wird gerade ein Backup eingelesen. Bitte danach scannen.", 409)
            return

        cfg = cfgmod.load()
        roots = payload.get("paths") or None
        if roots and not self._roots_in_library(roots, cfg):
            self._fail("Pfad liegt außerhalb der Bibliotheksordner", 403)
            return
        started = SCAN.start(
            cfg,
            paths=roots,
            force=bool(payload.get("force")),
            limit=int(payload.get("limit") or 0),
            prune=bool(payload.get("prune", True)),
            skip_spectral=bool(payload.get("skip_spectral")),
            skip_loudness=bool(payload.get("skip_loudness")),
            recheck_tag_issues=bool(payload.get("recheck_tags")),
            genremood=bool(payload.get("genremood")),
            genremood_parts=({k for k in ("bpmkey", "genremood") if payload.get("parts", {}).get(k)}
                             if isinstance(payload.get("parts"), dict) else None),
            on_tags_written=lambda path, fields: _scan_tags_written(cfg, path, fields),
            # Neue Dateien nimmt nur "Neue Dateien" auf (/api/new-files/ingest),
            # der Scan merkt sie vor (_after_scan()) -- eine Kette fuer alle Wege.
            defer_new=True,
            followup=True,
        )
        if not started:
            self._fail("Scan konnte nicht gestartet werden", 409)
            return
        threading.Thread(target=self._after_scan, args=(cfg,), daemon=True).start()
        self._json({"ok": True})

    @staticmethod
    def _roots_in_library(roots, cfg: dict) -> bool:
        """
        Ein angeforderter Scan-Ordner muss innerhalb der eingestellten
        Bibliothek liegen. Der Client schickt hier ohnehin nur Teilmengen
        davon; frei waehlbar waere es ein Weg, beliebige Ordner in die
        Datenbank zu bekommen -- und damit fuer Dateizugriffe freizugeben
        (siehe _authorize_path()).
        """
        allowed = []
        for entry in (cfg.get("library_paths") or []):
            try:
                allowed.append(Path(os.path.expanduser(str(entry))).resolve())
            except OSError:
                continue
        if not allowed:
            return False
        for entry in roots:
            try:
                target = Path(os.path.expanduser(str(entry))).resolve()
            except OSError:
                return False
            if not any(target == base or base in target.parents for base in allowed):
                return False
        return True

    def _after_scan(self, cfg: dict) -> None:
        """Wartet auf das Ende des Scans und backt den Report neu. Bis dahin steht
        state["followup"], damit die Oberflaeche weiter nachfragt und einen
        Fehler hier noch anzeigt."""
        state = SCAN.state                    # ein naechster Scan bekommt ein neues dict
        while state["running"] or (state is SCAN.state and SCAN.is_running()):
            time.sleep(0.4)
        try:
            if not state["error"]:
                state["phase"] = "ansicht aktualisieren"
            self._scan_followup(cfg, state)
        except Exception as exc:                     # noqa: BLE001
            errlog.log("scan: Nacharbeit", exc)
            state["error"] = state["error"] or str(exc) or type(exc).__name__
        finally:
            state["followup"] = False

    def _scan_followup(self, cfg: dict, state: dict) -> None:
        result = state.get("finished") or {}
        try:
            NEW_FILES.add_found(result.get("deferred_new") or [])
        except Exception as exc:                     # noqa: BLE001
            errlog.log("scan: neue Dateien vormerken", exc)
        # Immer neu anstossen: waehrend des Scans wartet der Wiederfinden-Lauf
        # und gibt nach IDLE_EXIT_S auf; add_found() meldet schon gelistete
        # Pfade nicht erneut -- sonst blieben sie ungeprueft und unsichtbar.
        NEW_FILES_RELINK.kick()
        relinked = result.get("relinked") or []
        if relinked:
            try:
                self._relink_followup(cfg, relinked, "Scan")
            except Exception as exc:                 # noqa: BLE001
                errlog.log("scan: Nacharbeit nach Verschiebung", exc)
        if not state["error"]:
            # Laeuft ohnehin schon im Hintergrund-Thread: hier wird der
            # vorgemerkte Bau gleich zu Ende gefuehrt, damit ein Fehler im
            # Scan-Status sichtbar wird statt nur auf stderr.
            self._rebuild(cfg)
            if not REPORT.flush():
                state["error"] = ("Report konnte nicht erzeugt werden: "
                                  f"{REPORT.last_error}")

    def _post_analyse(self) -> None:
        """
        Prueft eine per Drag & Drop abgelegte Datei. Der Browser liefert nur
        Inhalt und Name, keinen Pfad — deshalb wird der Inhalt zwischenge-
        speichert, gemessen und sofort wieder geloescht. Das Ergebnis landet
        bewusst NICHT in der Datenbank: es soll die Bibliotheks-Statistik
        nicht verfaelschen.
        """
        from .analyzer import analyse_file

        name = self._query().get("name", "unbekannt")
        suffix = Path(name).suffix.lower()
        if suffix not in _AUDIO_TYPES:
            self._fail(f"Kein unterstütztes Audioformat: {suffix or 'ohne Endung'}")
            return
        tmp = None
        try:
            # Eigener try-Block nur fuer das Einlesen: analyse_file() kann
            # selbst einen ValueError werfen (mutagen ueber tags.read_extra),
            # der sonst faelschlich als "Datei zu gross" mit 413 herausginge.
            try:
                # Direkt in die Temp-Datei streamen statt erst vollstaendig in
                # den Arbeitsspeicher (siehe _body_to_file). tmp wird VOR dem
                # Lesen gesetzt, damit das finally unten die halb geschriebene
                # Datei auch dann wegraeumt, wenn die Uebertragung abbricht.
                with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as fh:
                    tmp = fh.name
                    self._body_to_file(fh, MAX_UPLOAD)
            except ValueError as exc:
                self._fail(f"Datei zu groß oder leer ({exc})", 413)
                return
            st = os.stat(tmp)
            row = analyse_file((tmp, st.st_size, st.st_mtime, cfgmod.load()))
        except Exception as exc:                 # noqa: BLE001
            errlog.log("Analyse (Upload)", exc)
            self._fail(f"Analyse fehlgeschlagen: {exc}", 500)
            return
        finally:
            if tmp:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass

        row["path"] = name                       # Temp-Pfad nie nach aussen geben
        row["dropped"] = True
        self._json({"ok": True, "row": row})


def _backfill_cover_hashes_bg(cfg: dict, chunk: int = 200) -> None:
    """Cover-Fingerabdruecke ohne Scan nachtragen (NULL oder altes MD5-Format,
    siehe coverhash.py) -- sonst vergleicht die Oberflaeche bis zum naechsten
    Scan neue mit alten Werten und meldet gleiche Cover als verschieden.
    Lock-Regel: Dateien ohne Lock lesen, je Abschnitt kurz unter Lock
    schreiben. Danach einmal Report-Neubau. Best effort, stumm bei Fehlern."""
    try:
        conn = db_mod.connect(cfg)
        try:
            paths = db_mod.paths_without_cover_hash(conn)
        finally:
            conn.close()
        if not paths:
            return
        for start in range(0, len(paths), chunk):
            hashes = {p: tags_mod.read_cover_hash(p) for p in paths[start:start + chunk]}
            with _Handler.lock:
                conn = db_mod.connect(cfg)
                try:
                    db_mod.set_cover_hashes(conn, hashes)
                finally:
                    conn.close()
        _auth_cache.clear()
        REPORT.mark_dirty(cfg)
    except Exception as exc:                              # noqa: BLE001
        errlog.log("cover-hash-backfill", exc)


def serve(console, port: int = 8756, open_browser: bool = True) -> int:
    global _HTTPD
    cfg = cfgmod.load()
    report = cfgmod.resolve(cfg["report_path"])
    if not report.exists():
        console.print("[red]Report fehlt.[/red] Zuerst './run.command report' ausführen.")
        return 1

    ok, message = media.available()
    if not ok:
        console.print(f"[yellow]Hinweis:[/yellow] {message}")

    _Handler.report_path = report

    try:
        httpd = _Server(("127.0.0.1", port), _Handler)
    except OSError as exc:
        console.print(f"[red]Port {port} ist belegt[/red] ({exc}). "
                      f"Anderen Port wählen: --port {port + 1}")
        return 1

    # Der Report-Worker laeuft, solange der Server laeuft (siehe
    # _ReportBuilder). Erst NACH dem erfolgreichen Binden starten -- bei
    # belegtem Port kehrt serve() oben zurueck, ohne durch das finally unten
    # zu kommen, das ihn sonst wieder anhalten muesste.
    REPORT.start()
    # Vorschau-Dateien eines frueheren Laufs, die niemand freigegeben hat.
    stemjob_mod.cleanup_all()
    threading.Thread(target=_recover_tag_writes, name="tag-journal", daemon=True).start()
    threading.Thread(target=_backfill_cover_hashes_bg, args=(cfg,),
                     name="cover-hash-backfill", daemon=True).start()
    threading.Thread(target=_recheck_tags_if_new, args=(cfg,),
                     name="tagcheck", daemon=True).start()
    threading.Thread(target=_pack_old_grids, args=(cfg,),
                     name="grid-pack", daemon=True).start()
    threading.Thread(target=_fill_labels, args=(cfg,),
                     name="label-backfill", daemon=True).start()
    threading.Thread(target=_start_fswatch, args=(cfg,),
                     name="fswatch-start", daemon=True).start()

    fullbackup.SCHEDULER.start(lambda: SCAN.is_running() or migrate.active())

    url = f"http://127.0.0.1:{port}/tracktab.html"
    console.print(f"[bold green]Report läuft:[/bold green] {url}")
    console.print("[dim]Ausgeblendete Tracks werden in der Datenbank gespeichert "
                  "und bleiben beim nächsten Aufruf ausgeblendet.[/dim]")
    console.print("[dim]Beenden mit Strg+C oder über „Beenden“ in der "
                  "Oberfläche.[/dim]")
    if open_browser:
        access_mod.open_browser(url, media.browser_path(cfg))

    _HTTPD = httpd
    warned = None                    # Lauf, vor dessen Abbruch schon gewarnt wurde
    try:
        while True:
            try:
                httpd.serve_forever()
                break
            except KeyboardInterrupt:
                blocker = fullbackup.quit_blocker()
                if blocker and not (blocker["cancellable"] and blocker["run"] == warned):
                    warned = blocker["run"]
                    console.print(f"\n[yellow]{QUIT_BLOCKED[blocker['kind']]}[/yellow] " + (
                        "TrackTab läuft weiter, bis es fertig ist. Noch einmal Strg+C bricht es ab "
                        "und beendet TrackTab." if blocker["cancellable"] else
                        "Bitte warten, dann noch einmal Strg+C."))
                    continue
                console.print("\n[yellow]Server beendet.[/yellow]")
                break
    finally:
        _HTTPD = None
        httpd.server_close()
        # Was hier noch laeuft, wird abgebrochen: Pruefen und Vergleichen, ein Backup nur nach
        # zweimal Strg+C. Halbfertiges raeumt der naechste Lauf weg, die Musik macht dort weiter.
        fullbackup.SCHEDULER.stop()
        # Beobachter zuerst: er schreibt beim Anhalten die Nummer der letzten
        # weitergegebenen Meldung, der naechste Start holt ab dort nach.
        try:
            FSWATCH.stop()
        except Exception as exc:                       # noqa: BLE001
            console.print(f"[dim]Datei-Beobachter beim Beenden: {exc}[/dim]")
        # Vorgemerkte Tag-Aenderungen fuer Music.app jetzt abschicken: die
        # Vormerkung liegt nur im Speicher und waere mit dem Prozess weg
        # (Beenden innerhalb des Sammelfensters von _MusicTagSync).
        try:
            MUSIC_TAGS.run(None)
        except Exception as exc:                       # noqa: BLE001
            console.print(f"[dim]Music-Abgleich beim Beenden uebersprungen: {exc}[/dim]")
        # Zuerst: einen noch offenen Report-Neubau wegschreiben. Sonst
        # startet die naechste Sitzung mit einem Stand, dem die letzten
        # Aenderungen dieser Sitzung fehlen -- und das Backup unten wuerde
        # eine DB sichern, die nicht zum Report daneben passt.
        try:
            REPORT.stop()
        except Exception as exc:                       # noqa: BLE001
            console.print(f"[dim]Report-Neubau beim Beenden uebersprungen: {exc}[/dim]")
        # Einziger Backup-Zeitpunkt der gepackten App: sie durchlaeuft nie
        # cli.main() (siehe dort), das das Backup sonst bei jedem CLI-Aufruf
        # prueft. Hier statt (nur) beim Start, weil ein spaeterer Stand im
        # laufenden Betrieb den aktuelleren Stand sichert -- und der Weg gilt
        # gleich fuer Terminal (Strg+C/'./run.command serve') und gepackte App
        # (Cmd+Q/Dock/'/api/quit'), weil beide ueber genau dieses serve()
        # laufen. backup_on_close() ist bewusst NICHT auf eins pro Tag
        # begrenzt (anders als maybe_auto_backup() beim CLI-Start) -- jedes
        # Schliessen soll den aktuellen Stand sichern, auch bei mehreren
        # Sitzungen am selben Tag.
        try:
            backup_mod.backup_on_close(cfg)
        except Exception as exc:                       # noqa: BLE001
            console.print(f"[dim]Automatisches Backup uebersprungen: {exc}[/dim]")
        # Ganz zum Schluss: VACUUM sperrt die Datenbank fuer Sekunden, im Betrieb
        # scheiterten daran Speichervorgaenge. Laeuft schon die naechste Instanz oder
        # ein Scan im Terminal, laesst shrink() es aus. Wird es abgebrochen, bleibt der alte
        # Stand, das naechste Beenden versucht es wieder.
        try:
            conn = db_mod.connect(cfg)
            try:
                db_mod.shrink(conn)
            finally:
                conn.close()
        except Exception as exc:                       # noqa: BLE001
            errlog.quiet("Datenbank verkleinern", exc)
    return 0
