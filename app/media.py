"""
Zugriff auf die externen Medienwerkzeuge und abgeleitete Audiodaten.

Zwei Aufgaben:
  1. ffmpeg/ffprobe finden — im gepackten App-Bundle liegen sie mit, aus dem
     Quellbaum heraus kommen sie aus dem PATH oder von Homebrew.
  2. Huellkurven fuer die Waveform-Darstellung berechnen.
"""
from __future__ import annotations

import io
import json
import mmap
import os
import re
import shutil
import subprocess
import tempfile
import threading
import unicodedata
import webbrowser
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import ableton as ableton_mod
from . import config as cfgmod
from . import errlog

# Homebrew liegt je nach Architektur woanders; beide Orte pruefen.
_FALLBACK_DIRS = ("/opt/homebrew/bin", "/usr/local/bin", "/usr/bin")


class MediaToolMissing(RuntimeError):
    """ffmpeg oder ffprobe ist nirgends auffindbar."""


@lru_cache(maxsize=4)
def tool_path(name: str) -> str:
    """
    Sucht ein Werkzeug in dieser Reihenfolge:
      1. MP3QC_FFMPEG_DIR (manuell gesetzter Ordner)
      2. mitgeliefert in vendor/ (gepackte App)
      3. PATH
      4. bekannte Homebrew-Verzeichnisse
    """
    override = os.environ.get("MP3QC_FFMPEG_DIR", "").strip()
    if override:
        candidate = Path(override).expanduser() / name
        if candidate.is_file():
            return str(candidate)

    vendored = cfgmod.vendor_dir() / name
    if vendored.is_file():
        return str(vendored)

    found = shutil.which(name)
    if found:
        return found

    for directory in _FALLBACK_DIRS:
        candidate = Path(directory) / name
        if candidate.is_file():
            return str(candidate)

    raise MediaToolMissing(
        f"{name} wurde nicht gefunden. Entweder 'brew install ffmpeg' ausführen "
        f"oder eine statisch gelinkte Version nach {cfgmod.vendor_dir()} legen."
    )


def ffmpeg_path() -> str:
    return tool_path("ffmpeg")


def ffprobe_path() -> str:
    return tool_path("ffprobe")


def audio_fingerprint(path: str) -> str:
    """Kennung des Audioinhalts einer Datei, unabhaengig von ihren Tags.

    ffmpeg bildet eine Pruefsumme ueber die Audio-Pakete der ersten Tonspur,
    ohne zu dekodieren ('-c copy -f md5'). Tags, Cover und Kommentare gehen
    nicht ein -- ein Tag-Edit (auch von aussen, z. B. Mixed In Key) laesst
    die Kennung gleich, eine andere Kodierung desselben Stuecks aendert sie.
    Kostet rund 0,1 s je Datei (nur Lesen). Anders als files.file_hash, der
    die ganze Datei samt Tags erfasst und Duplikate findet.

    Leerer Text, wenn ffmpeg scheitert -- der Aufrufer behandelt das wie
    "unbekannt" und verwirft dann nichts.
    """
    try:
        proc = subprocess.run(
            [ffmpeg_path(), "-nostdin", "-v", "error", "-i", path, "-map", "0:a:0",
             "-c", "copy", "-f", "md5", "-"],
            # Eigene Gruppe: Strg+C im Terminal beendet den Server nicht immer
            # (server.serve()), traefe aber sonst dieses ffmpeg, und die Kennung fehlte.
            # Dann nie mit der Tastatur als Eingabe: macOS haelt eine Hintergrundgruppe
            # an, sobald sie das Terminal anfasst.
            stdin=subprocess.DEVNULL, capture_output=True, timeout=120, process_group=0)
    except (OSError, subprocess.SubprocessError, MediaToolMissing):
        return ""
    out = proc.stdout.decode("ascii", "replace").strip()
    if proc.returncode != 0 or not out.startswith("MD5="):
        return ""
    return out[4:]


def lame_path() -> str | None:
    """Pfad zum eigenstaendigen lame-Programm oder None. Optional: fehlt es,
    kodiert der Converter ueber ffmpeg (libmp3lame) weiter -- dann allerdings
    mit LAMEs festem Lowpass von ~20 kHz bei CBR 320."""
    try:
        return tool_path("lame")
    except MediaToolMissing:
        return None


_ENCODER_LINE = re.compile(r"^\s*[VASFXBDTL.]{6}\s+(\S+)\s+\S")


@lru_cache(maxsize=1)
def _encoder_names() -> frozenset[str]:
    try:
        out = subprocess.run(
            [ffmpeg_path(), "-hide_banner", "-encoders"],
            capture_output=True, timeout=15,
        )
    except (MediaToolMissing, OSError, subprocess.TimeoutExpired):
        return frozenset()
    names = set()
    for line in out.stdout.decode("utf-8", "replace").splitlines():
        m = _ENCODER_LINE.match(line)
        if m:
            names.add(m.group(1))
    return frozenset(names)


def encoder_available(name: str) -> bool:
    return bool(name) and name in _encoder_names()


class EncodeError(RuntimeError):
    """Neukodierung fehlgeschlagen; Text ist die Meldung des Werkzeugs."""


def afconvert_path() -> str | None:
    """Apples Kommandozeilen-Konverter (Teil von macOS, /usr/bin/afconvert)."""
    found = shutil.which("afconvert")
    if found:
        return found
    return "/usr/bin/afconvert" if Path("/usr/bin/afconvert").is_file() else None


def resolved_aac_encoder() -> str:
    """AAC-Encoder fuer Neukodierungen (Bitrate korrigieren, Format wechseln,
    calibrate): 'aac_at' = Apples AudioToolbox-Encoder (derselbe wie in
    Music.app, klingt bei gleicher Bitrate besser), sonst ffmpegs eigener 'aac'.
    Keine Einstellung: 'libfdk_aac' ist nonfree und darf nicht ins Bundle (GPL).

    'aac_at' laeuft bewusst ueber afconvert und NICHT ueber ffmpegs gleichnamigen
    Encoder: der nimmt nur s16 an ('ffmpeg -h encoder=aac_at'), ffmpeg muss die
    dekodierte Float-Quelle also nach 16 Bit wandeln und schneidet dabei alles
    ueber 0 dBFS hart ab. Laute Master ueberschwingen nach einer verlustbehafteten
    Dekodierung deutlich (gemessen: +5,5 dBFS, 0,8 % der Samples ueber 1,0) --
    hoerbare Verzerrung und ein breitbandiger Rauschsockel, der die Tiefpasskante
    einer frueheren Kodierung verdeckt. afconvert nimmt Float wie Music.app."""
    return "aac_at" if afconvert_path() else "aac"


def _apple_aac_rate(src: Path) -> list[str]:
    """Apples AAC-Encoder kann hoechstens 48 kHz: 88,2/176,4 kHz auf 44,1,
    alles andere darueber auf 48 kHz (ffmpeg-Argumente, leer wenn passend)."""
    try:
        out = subprocess.run(
            [ffprobe_path(), "-v", "error", "-select_streams", "a:0",
             "-show_entries", "stream=sample_rate", "-of", "csv=p=0", str(src)],
            capture_output=True, text=True, timeout=30)
        rate = int(out.stdout.strip().splitlines()[0])
    except (ValueError, IndexError, OSError, subprocess.TimeoutExpired):
        return []
    if rate <= 48000:
        return []
    return ["-ar", "44100" if rate % 44100 == 0 else "48000"]


def encode_aac(src, dst, kbps: int, *, timeout: float = 600) -> str:
    """AAC-LC mit fester Bitrate (CBR) nach 'dst', ohne Tags und Cover (die
    uebertraegt der Aufrufer). '.aac' wird ADTS, alles andere MP4 (.m4a).
    Rueckgabe: verwendeter Encoder. Fehler -> EncodeError.

    aac_at: ffmpeg dekodiert nach 32-Bit-Float-CAF (behaelt Ueberschwinger
    ueber 0 dBFS), afconvert kodiert (-s 0 = CBR, -q 127 = hoechste Qualitaet).
    Ohne CBR trifft die deklarierte Bitrate das Ziel nicht."""
    src, dst = Path(src), Path(dst)
    codec = resolved_aac_encoder()
    ffmpeg = ffmpeg_path()

    def run(cmd: list[str], what: str) -> None:
        try:
            result = subprocess.run(cmd, capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            raise EncodeError(f"{what}: Zeitlimit überschritten") from exc
        if result.returncode != 0:
            raise EncodeError(
                result.stderr.decode("utf-8", "replace").strip()[:300] or what)

    if codec == "aac":
        run([ffmpeg, "-v", "error", "-y", "-nostdin", "-i", str(src),
             "-map", "0:a:0", "-map_metadata", "-1", "-vn",
             "-c:a", "aac", "-b:a", f"{int(kbps)}k", str(dst)],
            "ffmpeg konnte die Datei nicht kodieren")
    else:
        with tempfile.TemporaryDirectory(prefix="tracktab-aac-") as tmp:
            caf = Path(tmp) / "pcm.caf"
            run([ffmpeg, "-v", "error", "-y", "-nostdin", "-i", str(src),
                 "-map", "0:a:0", "-map_metadata", "-1", "-vn",
                 *_apple_aac_rate(src), "-c:a", "pcm_f32le", "-f", "caf", str(caf)],
                "ffmpeg konnte die Datei nicht dekodieren")
            run([afconvert_path() or "afconvert",
                 "-f", "adts" if dst.suffix.lower() == ".aac" else "m4af",
                 "-d", "aac", "-s", "0", "-q", "127", "-b", str(int(kbps) * 1000),
                 str(caf), str(dst)],
                "afconvert konnte die Datei nicht kodieren")
    if not dst.is_file():
        raise EncodeError("Kodierte Datei fehlt")
    return codec


def lossless_args(fmt: str, depth: int) -> list[str]:
    """ffmpeg-Argumente fuer 'aiff', 'wav', 'flac' oder 'alac' (.m4a) mit 16 oder
    24 Bit. AIFF ist Big-Endian: mit pcm_s16le schreibt ffmpeg eine kaputte Datei."""
    deep = depth >= 24
    if fmt == "aiff":
        return ["-c:a", "pcm_s24be" if deep else "pcm_s16be", "-f", "aiff"]
    if fmt == "wav":
        return ["-c:a", "pcm_s24le" if deep else "pcm_s16le", "-f", "wav"]
    if fmt == "flac":
        return ["-c:a", "flac", "-compression_level", "8",
                *(["-sample_fmt", "s32", "-bits_per_raw_sample", "24"] if deep
                  else ["-sample_fmt", "s16"]), "-f", "flac"]
    if fmt == "alac":
        return ["-c:a", "alac",
                *(["-sample_fmt", "s32p", "-bits_per_raw_sample", "24"] if deep
                  else ["-sample_fmt", "s16p"]), "-f", "ipod"]
    raise ValueError(f"unbekanntes Format: {fmt}")


def plain_wav_header(path: str | Path) -> None:
    """WAV-Kopf auf schlichtes PCM setzen. Ab 24 Bit oder ueber 48 kHz schreibt ffmpeg
    WAVE_FORMAT_EXTENSIBLE (0xFFFE), das viele CDJs ablehnen (E-8305). Bei Mono und Stereo
    sagt der lange Kopf nichts Zusaetzliches: der fmt-Block schrumpft auf die ueblichen 16
    Bytes, die uebrigen 24 werden ein leerer JUNK-Block, die Audiodaten bleiben liegen.
    Nur fuer frisch kodierte Dateien, nie fuer Dateien des Nutzers."""
    with open(path, "r+b") as fh:
        head = fh.read(12)
        if head[:4] != b"RIFF" or head[8:12] != b"WAVE":
            return
        while len(chunk := fh.read(8)) == 8:
            size = int.from_bytes(chunk[4:], "little")
            if chunk[:4] != b"fmt ":
                fh.seek(size + (size & 1), os.SEEK_CUR)
                continue
            start = fh.tell()
            fmt = fh.read(size)
            # Unterformat PCM = GUID, die mit 01 00 beginnt.
            if size == 40 and fmt[:2] == b"\xfe\xff" and fmt[24:26] == b"\x01\x00" \
                    and int.from_bytes(fmt[2:4], "little") <= 2:
                fh.seek(start - 4)
                fh.write((16).to_bytes(4, "little") + b"\x01\x00" + fmt[2:16]
                         + b"JUNK" + (16).to_bytes(4, "little") + bytes(16))
            return


def music_supports(path: str) -> bool:
    """Ob Music.app die Datei aufnehmen kann -- FLAC kennt es nicht."""
    return Path(path).suffix.lower() != ".flac"


def available() -> tuple[bool, str]:
    """Fuer Startpruefungen: (vorhanden, Meldung)."""
    try:
        ffmpeg_path()
        ffprobe_path()
    except MediaToolMissing as exc:
        return False, str(exc)
    return True, ""


def brew_path() -> str | None:
    """Homebrew finden — es steht nicht immer im PATH der App."""
    found = shutil.which("brew")
    if found:
        return found
    for candidate in ("/opt/homebrew/bin/brew", "/usr/local/bin/brew"):
        if Path(candidate).is_file():
            return candidate
    return None


def forget() -> None:
    """Suchergebnis verwerfen — nach einer Installation neu nachsehen."""
    tool_path.cache_clear()


# ── Waveform ──────────────────────────────────────────────────────────────

# 8 kHz Mono reicht fuer eine Huellkurve voellig aus und dekodiert rund
# zehnmal schneller als die volle Analyse-Aufloesung.
_WAVE_RATE = 8000


# Reservierter Adressraum je Dekodierung; belegt wird nur, was ffmpeg liefert.
_PCM_RESERVE = 8 << 30                 # 8 GB = 27 Stunden bei 22050 Hz


def pipe_pcm(cmd: list, timeout: float) -> np.ndarray:
    """Ausgabe eines ffmpeg-Laufs (f32le) als Array, das beim Freigeben sofort ans System
    zurueckgeht. Mit subprocess.run(capture_output=True) lagen die Daten doppelt im
    Speicher, und macOS hob die grossen Bloecke nach dem Freigeben fuer den Prozess auf:
    nach 60 aufgeklappten Tracks blieben rund 500 MB liegen, nach 14 langen Mixen 1,8 GB.
    Bricht ffmpeg mittendrin ab, gilt, was bis dahin kam."""
    buf = mmap.mmap(-1, _PCM_RESERVE)
    view, size = memoryview(buf), 0
    with tempfile.TemporaryFile() as err:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=err, bufsize=0)
        late = threading.Event()
        timer = threading.Timer(timeout, lambda: (late.set(), proc.kill()))
        timer.daemon = True
        timer.start()
        try:
            while size < _PCM_RESERVE and (got := proc.stdout.readinto(view[size:size + (1 << 20)])):
                size += got
            if size >= _PCM_RESERVE:
                raise RuntimeError("Datei ist zu lang")
            proc.wait()
        finally:
            timer.cancel()
            proc.stdout.close()
            if proc.poll() is None:
                proc.kill()
                proc.wait()
        if late.is_set():
            raise subprocess.TimeoutExpired(cmd, timeout)
        if proc.returncode != 0 and not size:
            err.seek(0)
            raise RuntimeError(err.read().decode("utf-8", "replace").strip()[:200])
    return np.frombuffer(buf, dtype="<f4", count=size // 4)


def map_pcm(path) -> np.ndarray:
    """f32le-Datei als Array, nur eingeblendet statt gelesen: das System darf die Seiten
    jederzeit wieder freigeben. Die Datei darf danach geloescht werden; Aenderungen am
    Array bleiben im Speicher."""
    if Path(path).stat().st_size < 4:
        return np.zeros(0, dtype=np.float32)
    return np.asarray(np.memmap(path, dtype="<f4", mode="c"))


def row_power(x: np.ndarray, width: int, block: int = 1 << 18) -> np.ndarray:
    """Mittel der Quadrate (float64) je width Werte, der Rest am Ende entfaellt.
    Blockweise, damit nicht der ganze Track als float64 im Speicher steht."""
    rows = len(x) // width
    step = max(1, block // width)
    out = np.empty(rows)
    for a in range(0, rows, step):
        z = min(rows, a + step)
        out[a:z] = (x[a * width:z * width].astype(np.float64) ** 2).reshape(z - a, width).mean(axis=1)
    return out


def waveform_peaks(path: str, buckets: int = 1000) -> list[float]:
    """
    Huellkurve als Liste von Werten zwischen 0 und 1 — ein Wert je Bucket,
    jeweils der Spitzenwert in diesem Zeitabschnitt.
    """
    cmd = [
        ffmpeg_path(), "-v", "error", "-nostdin",
        "-i", str(path),
        "-map", "0:a:0",
        "-ac", "1", "-ar", str(_WAVE_RATE),
        "-f", "f32le", "-",
    ]
    signal = pipe_pcm(cmd, 300)
    if signal.size == 0:
        return []

    buckets = max(1, min(int(buckets), signal.size))
    # Auf ein Vielfaches der Bucket-Zahl kuerzen, dann blockweise das Maximum
    usable = (signal.size // buckets) * buckets
    if usable < buckets:
        return [float(np.max(np.abs(signal)))]
    frames = signal[:usable].reshape(buckets, -1)
    peaks = np.maximum(frames.max(axis=1), -frames.min(axis=1))      # = |x|, ohne Kopie

    top = float(peaks.max())
    if top > 0:
        peaks = peaks / top          # auf volle Hoehe normalisieren
    return [round(float(v), 4) for v in peaks]


# ── Externer Audio-Editor ─────────────────────────────────────────────────
# Zum Gegenpruefen im Spektrogramm — iZotope RX wird automatisch gefunden,
# laesst sich in den Einstellungen aber auf jedes andere Programm umstellen.

_EDITOR_PATTERNS = (
    "iZotope RX * Audio Editor.app",
    "iZotope RX*.app",
    "*RX * Audio Editor.app",
)
_APP_DIRS = ("/Applications", str(Path.home() / "Applications"))


def _version_key(name: str) -> tuple:
    """Aus 'iZotope RX 11 Audio Editor' die 11 ziehen, fuer 'neueste zuerst'."""
    digits = [int(part) for part in re.findall(r"\d+", name)]
    return (max(digits) if digits else 0, name)


def _bundle_version(app_path: str) -> str:
    """CFBundleShortVersionString eines App-Bundles, sonst leer -- fuer
    Programme, die ihre Version nicht im Dateinamen tragen (Logic Pro,
    Audacity, GarageBand, siehe list_daw_apps()/list_audio_editor_apps())."""
    plist = Path(app_path) / "Contents" / "Info.plist"
    if not plist.is_file():
        return ""
    out = subprocess.run(
        ["/usr/libexec/PlistBuddy", "-c", "Print :CFBundleShortVersionString", str(plist)],
        capture_output=True, timeout=15)
    if out.returncode != 0:
        return ""
    return out.stdout.decode("utf-8", "replace").strip()


def find_audio_editor() -> str | None:
    """Neueste installierte RX-Version, sonst None."""
    found: list[str] = []
    for directory in _APP_DIRS:
        base = Path(directory)
        if not base.is_dir():
            continue
        for pattern in _EDITOR_PATTERNS:
            found.extend(str(p) for p in base.glob(pattern) if p.is_dir())
    if not found:
        return None
    return sorted(set(found), key=lambda p: _version_key(Path(p).stem), reverse=True)[0]


def editor_path(cfg: dict | None = None) -> str | None:
    """Eingestellter Audio-Editor, sonst automatisch gefundener (iZotope RX)."""
    cfg = cfg or cfgmod.load()
    configured = str(cfg.get("external_editor") or "").strip()
    if configured:
        expanded = Path(configured).expanduser()
        return str(expanded) if expanded.exists() else configured
    return find_audio_editor()


_AUDACITY_PATTERNS = ("Audacity.app",)
_AUDITION_PATTERNS = ("Adobe Audition*/Adobe Audition*.app", "Adobe Audition*.app")
_GARAGEBAND_PATTERNS = ("GarageBand.app",)


def list_audio_editor_apps() -> list[dict]:
    """Installierte Audio-Editoren (iZotope RX, Audacity, Adobe Audition,
    GarageBand) als [{name, path}] fuer die appList der Einstellungen-Auswahl
    -- anders als list_apps() nur diese vier, gleiches Prinzip wie bei
    list_rekordbox_apps(). Audacity und GarageBand tragen die Version nicht
    im Dateinamen (immer "Audacity.app"/"GarageBand.app"), sie kommt deshalb
    aus der Info.plist (_bundle_version()); RX und Adobe Audition haben sie
    schon im Datei- bzw. Ordnernamen."""
    apps: dict[str, dict] = {}
    for directory in _APP_DIRS:
        base = Path(directory)
        if not base.is_dir():
            continue
        for pattern in _EDITOR_PATTERNS + _AUDITION_PATTERNS:
            for p in base.glob(pattern):
                if p.is_dir():
                    apps[str(p)] = {"name": p.stem, "path": str(p)}
        for pattern in _AUDACITY_PATTERNS + _GARAGEBAND_PATTERNS:
            for p in base.glob(pattern):
                if not p.is_dir():
                    continue
                version = _bundle_version(str(p))
                name = f"{p.stem} {version}".strip() if version else p.stem
                apps[str(p)] = {"name": name, "path": str(p)}
    return sorted(apps.values(), key=lambda a: a["name"].lower())


# ── DAW ───────────────────────────────────────────────────────────────────
# Anders als RX/MIK/Rekordbox gibt es hier keinen einheitlichen Namen zum
# Erraten (Logic, Ableton, Cubase, FL Studio, Bitwig, ...) -- deshalb keine
# automatische Suche wie find_audio_editor()/find_mixed_in_key(). Der Knopf
# in der Oberflaeche bleibt komplett ausgeblendet, solange hier nichts
# eingestellt ist (siehe app.js DAW_NAME).

def daw_path(cfg: dict | None = None) -> str | None:
    """Eingestellte DAW, oder None ohne Eintrag in den Einstellungen."""
    cfg = cfg or cfgmod.load()
    configured = str(cfg.get("external_daw") or "").strip()
    if not configured:
        return None
    expanded = Path(configured).expanduser()
    return str(expanded) if expanded.exists() else configured


_LOGIC_PATTERNS = ("Logic Pro.app", "Logic Pro X.app")
_ABLETON_PATTERNS = ("Ableton Live *.app",)


def list_daw_apps() -> list[dict]:
    """Installierte DAWs (Logic Pro, Ableton Live) als [{name, path}] fuer die
    appList der Einstellungen-Auswahl -- anders als find_audio_editor() gibt
    es hier keinen einheitlichen Namen zum automatischen Vorschlagen (siehe
    Kommentar oben), aber sehr wohl eine feste Liste erkennbarer Programme.
    Logic traegt die Version nicht im Dateinamen (immer "Logic Pro.app") --
    sie kommt deshalb aus der Info.plist (_bundle_version()), Ableton hat sie
    schon im Namen ("Ableton Live 12.app")."""
    apps: dict[str, dict] = {}
    for directory in _APP_DIRS:
        base = Path(directory)
        if not base.is_dir():
            continue
        for pattern in _LOGIC_PATTERNS:
            for p in base.glob(pattern):
                if not p.is_dir():
                    continue
                version = _bundle_version(str(p))
                name = f"{p.stem} {version}".strip() if version else p.stem
                apps[str(p)] = {"name": name, "path": str(p)}
        for pattern in _ABLETON_PATTERNS:
            for p in base.glob(pattern):
                if p.is_dir():
                    apps[str(p)] = {"name": p.stem, "path": str(p)}
    return sorted(apps.values(), key=lambda a: a["name"].lower())


def open_in_daw(path: str, cfg: dict | None = None) -> str:
    """
    Datei in der eingestellten DAW oeffnen.

    Ableton importiert eine per open -a uebergebene Datei nicht in ein
    offenes Set (siehe Kommentar oben) -- ist eine Vorlage konfiguriert,
    wird stattdessen ein frisches Projekt mit der Datei auf Spur 1 erzeugt
    und dieses geoeffnet (siehe app/ableton.py). Ohne eigene Vorlage in den
    Einstellungen greift die mitgelieferte Standard-Vorlage.
    """
    cfg = cfg or cfgmod.load()
    app_path = daw_path(cfg)
    template = str(cfg.get("external_daw_template") or "").strip()
    if not template:
        default_template = cfgmod.default_daw_template_path()
        if default_template.is_file():
            template = str(default_template)
    if app_path and template and ableton_mod.is_ableton(app_path):
        target = ableton_mod.build_temp_project(path, template)
        return open_in_app(target, app_path,
            "Keine DAW eingestellt. In den Einstellungen unter "
            "'Externe Programme' ein Programm auswählen.")
    return open_in_app(path, app_path,
        "Keine DAW eingestellt. In den Einstellungen unter "
        "'Externe Programme' ein Programm auswählen.")


# ── Mixed In Key ──────────────────────────────────────────────────────────
# Mixed In Key hat weder CLI noch AppleScript-Dictionary (von den Entwicklern
# im eigenen Forum abgelehnt) -- die Engine selbst laesst sich also nicht
# ansteuern. Was funktioniert: Dateien wie beim Finder-Drag per 'open -a'
# uebergeben. MIK importiert sie in seine Bibliothek und analysiert sie dort
# von selbst im Hintergrund -- genau der manuelle Schritt, der entfaellt.

_MIK_PATTERNS = ("Mixed In Key*.app",)


def find_mixed_in_key() -> str | None:
    """Neueste installierte Mixed-In-Key-Version, sonst None."""
    found: list[str] = []
    for directory in _APP_DIRS:
        base = Path(directory)
        if not base.is_dir():
            continue
        for pattern in _MIK_PATTERNS:
            found.extend(str(p) for p in base.glob(pattern) if p.is_dir())
    if not found:
        return None
    return sorted(set(found), key=lambda p: _version_key(Path(p).stem), reverse=True)[0]


def list_mixed_in_key_apps() -> list[dict]:
    """Installierte Mixed-In-Key-Versionen als [{name, path}] fuer die
    appList der Einstellungen-Auswahl -- anders als list_apps() nur Mixed In
    Key, gleiches Prinzip wie bei list_rekordbox_apps(). Die Version steckt
    schon im Dateinamen (z.B. "Mixed In Key 11.app")."""
    found: list[str] = []
    for directory in _APP_DIRS:
        base = Path(directory)
        if not base.is_dir():
            continue
        for pattern in _MIK_PATTERNS:
            found.extend(str(p) for p in base.glob(pattern) if p.is_dir())
    apps = [{"name": Path(p).stem, "path": p} for p in sorted(set(found))]
    return sorted(apps, key=lambda a: a["name"].lower())


def mik_path(cfg: dict | None = None) -> str | None:
    """Eingestellte Mixed-In-Key-Version, sonst automatisch gefundene."""
    cfg = cfg or cfgmod.load()
    configured = str(cfg.get("external_mik") or "").strip()
    if configured:
        expanded = Path(configured).expanduser()
        return str(expanded) if expanded.exists() else configured
    return find_mixed_in_key()


# ── Rekordbox ─────────────────────────────────────────────────────────────
# Nur fuers Programm-Symbol (appicon) -- die eigentliche Datenbank-Anbindung
# laeuft komplett getrennt ueber app/rekordbox.py/pyrekordbox. Rekordbox
# liegt anders als die meisten Apps nicht direkt in /Applications, sondern
# in einem versionierten Ordner (z.B. "rekordbox 7/rekordbox.app").
_REKORDBOX_PATTERNS = ("rekordbox*/rekordbox.app", "rekordbox*/*.app")


def find_rekordbox() -> str | None:
    """Neueste installierte Rekordbox-Version, sonst None."""
    found: list[str] = []
    for directory in _APP_DIRS:
        base = Path(directory)
        if not base.is_dir():
            continue
        for pattern in _REKORDBOX_PATTERNS:
            found.extend(str(p) for p in base.glob(pattern) if p.is_dir())
    if not found:
        return None
    return sorted(set(found), key=lambda p: _version_key(Path(p).parent.name), reverse=True)[0]


def list_rekordbox_apps() -> list[dict]:
    """Installierte Rekordbox-Versionen als [{name, path}] -- anders als
    list_apps() nur Rekordbox, fuer die appList der Einstellungen-Auswahl
    (siehe browser_apps() fuer dasselbe Prinzip bei Browsern). Die
    Versionsnummer steckt im Ordnernamen ("rekordbox 7"), nicht im
    Bundle-Namen (immer "rekordbox.app") -- der Name kommt deshalb vom
    Elternordner, nicht von Path(p).stem wie bei find_rekordbox()."""
    found: list[str] = []
    for directory in _APP_DIRS:
        base = Path(directory)
        if not base.is_dir():
            continue
        for pattern in _REKORDBOX_PATTERNS:
            found.extend(str(p) for p in base.glob(pattern) if p.is_dir())
    apps = []
    for p in sorted(set(found)):
        folder = Path(p).parent.name
        name = (folder[:1].upper() + folder[1:]) if folder else Path(p).stem
        apps.append({"name": name, "path": p})
    return sorted(apps, key=lambda a: _version_key(a["name"]), reverse=True)


def rekordbox_path(cfg: dict | None = None) -> str | None:
    """
    Eingestellte Rekordbox-Version, sonst automatisch gefundene (neueste).
    Stehen mehrere Versionen auf dem System (z.B. "rekordbox 6" und
    "rekordbox 7"), legt dieser Pfad auch fest, welche Version fuer
    master.db herangezogen wird (siehe rekordbox._resolve_master_db_path()).
    """
    cfg = cfg or cfgmod.load()
    configured = str(cfg.get("external_rekordbox") or "").strip()
    if configured:
        expanded = Path(configured).expanduser()
        return str(expanded) if expanded.exists() else configured
    return find_rekordbox()


def open_in_mik(paths: list[str], cfg: dict | None = None) -> str:
    """
    Dateien in Mixed In Key oeffnen -- importiert sie dort, MIK analysiert sie
    danach selbst im Hintergrund. Mehrere Pfade in einem Aufruf oeffnen alle
    Tracks in einem einzigen MIK-Fenster, wie ein Mehrfach-Drag aus dem Finder.
    """
    app_path = mik_path(cfg)
    if not app_path:
        raise MediaToolMissing(
            "Mixed In Key wurde nicht gefunden. In den Einstellungen unter "
            "'Externe Programme' den Pfad angeben, falls es nicht in "
            "/Applications liegt.")
    result = subprocess.run(["open", "-a", app_path, *[str(p) for p in paths]],
                            capture_output=True, timeout=30)
    if result.returncode != 0:
        raise MediaToolMissing(
            result.stderr.decode("utf-8", "replace").strip()[:200]
            or "Mixed In Key konnte nicht geöffnet werden")
    return app_path


# NSOpenPanel per JXA statt "choose file": AppleScript kann im selben Dialog
# nur Dateien ODER nur Ordner anbieten. Reihenfolge ist Pflicht --
# allowedFileTypes setzt canChooseDirectories still auf false zurueck.
_OPEN_PANEL_JS = """
ObjC.import('AppKit');
function run(argv) {
  const app = $.NSApplication.sharedApplication;
  app.setActivationPolicy($.NSApplicationActivationPolicyAccessory);
  const panel = $.NSOpenPanel.openPanel;
  if (argv.length > 1) panel.setAllowedFileTypes($(argv.slice(1)));
  panel.setCanChooseFiles(true);
  panel.setCanChooseDirectories(true);
  panel.setAllowsMultipleSelection(true);
  panel.setMessage($(argv[0]));
  app.activateIgnoringOtherApps(true);
  if (Number(panel.runModal) !== 1) return 'null';
  return JSON.stringify(ObjC.unwrap(panel.URLs).map(u => ObjC.unwrap(u.path)));
}
"""


def choose_audio_files_or_folders(prompt: str = "Tracks oder Ordner wählen",
                                  extensions: list[str] | None = None) -> list[str] | None:
    """
    Native macOS-Auswahl fuer Dateien UND Ordner, auch gemischt und mehrfach.
    Ordner kommen als Ordnerpfad zurueck, aufgeloest werden sie im Server
    (scanner.expand_picked()).

    'extensions' (z. B. [".mp3", ".aiff"]): nur Dateien mit diesen Endungen
    sind im Dialog waehlbar. Leer/None = keine Einschraenkung. Der Server
    prueft das Ergebnis trotzdem noch einmal selbst
    (server._post_open_file_pick).

    Der einzige Weg an echte POSIX-Pfade fuer neue (nicht gescannte) Dateien
    zu kommen: ein Browser-Dateidialog oder Drag&Drop auf die Seite gibt aus
    Sicherheitsgruenden nie den echten Pfad preis, nur den Dateinamen (siehe
    server.py:_post_analyse) -- fuer eine Kopie in einem Temp-Ordner wuerde
    Mixed In Key aber Tags an der falschen Datei schreiben.

    Liefert None, wenn der Dialog abgebrochen wurde.
    """
    types = [e.lstrip(".") for e in (extensions or []) if e.lstrip(".")]
    result = subprocess.run(["osascript", "-l", "JavaScript", "-e", _OPEN_PANEL_JS,
                             prompt, *types], capture_output=True, timeout=300)
    if result.returncode != 0:
        stderr = result.stderr.decode("utf-8", "replace")
        raise RuntimeError(stderr.strip()[:200] or "Dateiauswahl fehlgeschlagen")
    return json.loads(result.stdout.decode("utf-8"))


def choose_folders(prompt: str = "Ordner wählen") -> list[str] | None:
    """
    Native macOS-Ordnerauswahl (mehrfach) per AppleScript -- fuer die
    Bibliotheksordner in den Einstellungen. Liefert None, wenn der Dialog
    abgebrochen wurde.
    """
    script = (
        'on run argv\n'
        '  set thePrompt to item 1 of argv\n'
        '  set theFolders to choose folder with prompt thePrompt '
        'with multiple selections allowed\n'
        '  set thePaths to {}\n'
        '  repeat with f in theFolders\n'
        '    set end of thePaths to POSIX path of f\n'
        '  end repeat\n'
        '  set AppleScript\'s text item delimiters to linefeed\n'
        '  return thePaths as text\n'
        'end run'
    )
    result = subprocess.run(["osascript", "-e", script, prompt],
                            capture_output=True, timeout=300)
    if result.returncode != 0:
        stderr = result.stderr.decode("utf-8", "replace")
        if "-128" in stderr or "User canceled" in stderr:
            return None
        raise RuntimeError(stderr.strip()[:200] or "Ordnerauswahl fehlgeschlagen")
    out = result.stdout.decode("utf-8", "replace").strip()
    return [line.rstrip("/") for line in out.splitlines() if line]


def choose_single_file(prompt: str, default_dir: str | None = None) -> str | None:
    """
    Nativer Dateiauswahl-Dialog fuer genau eine Datei, optional mit
    Startordner (fuer die Backup-Wiederherstellung: startet direkt im
    backup/-Ordner). Liefert None, wenn abgebrochen.
    """
    script = (
        'on run argv\n'
        '  set thePrompt to item 1 of argv\n'
        '  set theDir to item 2 of argv\n'
        '  if theDir is "" then\n'
        '    set theFile to choose file with prompt thePrompt\n'
        '  else\n'
        '    set theFile to choose file with prompt thePrompt default location (POSIX file theDir)\n'
        '  end if\n'
        '  return POSIX path of theFile\n'
        'end run'
    )
    result = subprocess.run(["osascript", "-e", script, prompt, default_dir or ""],
                            capture_output=True, timeout=300)
    if result.returncode != 0:
        stderr = result.stderr.decode("utf-8", "replace")
        if "-128" in stderr or "User canceled" in stderr:
            return None
        raise RuntimeError(stderr.strip()[:200] or "Dateiauswahl fehlgeschlagen")
    return result.stdout.decode("utf-8", "replace").strip()


def choose_save_path(prompt: str, default_name: str, default_dir: str | None = None) -> str | None:
    """
    Nativer 'Speichern unter'-Dialog -- fuer den manuellen Backup-Export an
    einen beliebigen Ort. Liefert None, wenn abgebrochen.
    """
    script = (
        'on run argv\n'
        '  set thePrompt to item 1 of argv\n'
        '  set theName to item 2 of argv\n'
        '  set theDir to item 3 of argv\n'
        '  if theDir is "" then\n'
        '    set theFile to choose file name with prompt thePrompt default name theName\n'
        '  else\n'
        '    set theFile to choose file name with prompt thePrompt default name theName ' +
        'default location (POSIX file theDir)\n'
        '  end if\n'
        '  return POSIX path of theFile\n'
        'end run'
    )
    result = subprocess.run(["osascript", "-e", script, prompt, default_name, default_dir or ""],
                            capture_output=True, timeout=300)
    if result.returncode != 0:
        stderr = result.stderr.decode("utf-8", "replace")
        if "-128" in stderr or "User canceled" in stderr:
            return None
        raise RuntimeError(stderr.strip()[:200] or "Speichern-Dialog fehlgeschlagen")
    return result.stdout.decode("utf-8", "replace").strip()


def open_in_app(path: str, app_path: str | None, missing_hint: str) -> str:
    """Datei in einem externen Programm oeffnen. Liefert den benutzten Programmpfad."""
    if not app_path:
        raise MediaToolMissing(missing_hint)
    result = subprocess.run(["open", "-a", app_path, str(path)],
                            capture_output=True, timeout=30)
    if result.returncode != 0:
        raise MediaToolMissing(
            result.stderr.decode("utf-8", "replace").strip()[:200]
            or f"{Path(app_path).stem} konnte nicht geöffnet werden")
    return app_path


def open_in_editor(path: str, cfg: dict | None = None) -> str:
    """Datei im eingestellten Audio-Editor oeffnen. Liefert den benutzten Editor."""
    return open_in_app(path, editor_path(cfg),
        "Kein Audio-Editor gefunden. In den Einstellungen unter "
        "'Externe Programme' ein Programm auswählen.")


# ── Programme fuer die Auswahl in den Einstellungen ──────────────────────
# mdfind fragt Spotlight — das findet Programme systemweit, nicht nur in
# /Applications, genau wie der "Öffnen mit"-Dialog des Finders.

def list_apps() -> list[dict]:
    """Alle installierten Programme als [{name, path}], nach Name sortiert."""
    try:
        result = subprocess.run(
            ["mdfind", "kMDItemContentType == 'com.apple.application-bundle'"],
            capture_output=True, timeout=15, text=True)
    except (OSError, subprocess.SubprocessError):
        return []
    if result.returncode != 0:
        return []
    apps = []
    for line in result.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        apps.append({"name": Path(line).stem, "path": line})
    return sorted(apps, key=lambda a: a["name"].lower())


# ── Browser fuer die Web-UI ───────────────────────────────────────────────
# Kein separates Feld dafuer in list_apps() -- eine feste Bundle-ID-Liste
# reicht, Spotlight indiziert LSApplicationCategoryType (Info.plist-Schluessel
# fuer "das ist ein Browser") nicht als abfragbares kMDItem.

_BROWSER_BUNDLE_IDS = (
    "com.apple.Safari", "com.apple.SafariTechnologyPreview",
    "com.google.Chrome", "com.google.Chrome.beta", "com.google.Chrome.dev",
    "com.google.Chrome.canary", "org.mozilla.firefox",
    "org.mozilla.firefoxdeveloperedition", "org.mozilla.nightly",
    "com.microsoft.edgemac", "com.microsoft.edgemac.Dev",
    "com.microsoft.edgemac.Beta", "com.microsoft.edgemac.canary",
    "com.brave.Browser", "com.brave.Browser.beta", "com.brave.Browser.nightly",
    "company.thebrowser.Browser", "com.operasoftware.Opera",
    "com.operasoftware.OperaGX", "com.vivaldi.Vivaldi",
    "org.chromium.Chromium", "com.duckduckgo.macos.browser",
)


def browser_apps() -> list[dict]:
    """Installierte Browser als [{name, path}], nach Name sortiert."""
    query = " || ".join(f"kMDItemCFBundleIdentifier == '{bid}'"
                         for bid in _BROWSER_BUNDLE_IDS)
    try:
        result = subprocess.run(["mdfind", query], capture_output=True,
                                timeout=15, text=True)
    except (OSError, subprocess.SubprocessError):
        return []
    if result.returncode != 0:
        return []
    apps = []
    for line in result.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        apps.append({"name": Path(line).stem, "path": line})
    return sorted(apps, key=lambda a: a["name"].lower())


def browser_path(cfg: dict | None = None) -> str | None:
    """Eingestellter Browser fuer die Web-UI, sonst None (= Systemstandard)."""
    cfg = cfg or cfgmod.load()
    configured = str(cfg.get("external_browser") or "").strip()
    if not configured:
        return None
    expanded = Path(configured).expanduser()
    return str(expanded) if expanded.exists() else configured


def open_url(url: str, app_path: str | None = None) -> None:
    """Oeffnet eine URL im angegebenen Programm, sonst im Systemstandard."""
    if app_path:
        try:
            result = subprocess.run(["open", "-a", app_path, url],
                                    capture_output=True, timeout=10)
            if result.returncode == 0:
                return
        except (OSError, subprocess.SubprocessError):
            pass
    webbrowser.open(url)


# ── Papierkorb ────────────────────────────────────────────────────────────

def move_to_trash(path: str) -> None:
    """
    Verschiebt die Datei in den Papierkorb — bewusst nicht loeschen.
    Ein Fehlgriff bleibt damit umkehrbar.

    Der Pfad geht als Argument an osascript und nicht in den Skripttext,
    damit Anfuehrungszeichen und Umlaute in Dateinamen nichts anrichten.
    """
    script = (
        'on run argv\n'
        '  set p to POSIX file (item 1 of argv) as alias\n'
        '  tell application "Finder" to delete p\n'
        'end run'
    )
    result = subprocess.run(["osascript", "-e", script, str(path)],
                            capture_output=True, timeout=60)
    if result.returncode != 0:
        raise RuntimeError(
            result.stderr.decode("utf-8", "replace").strip()[:250]
            or "Der Finder konnte die Datei nicht in den Papierkorb legen.")


# ── Verwaiste Ordner ──────────────────────────────────────────────────────
# Music.app/Rekordbox hinterlassen nach dem Verschieben/Loeschen von Tracks
# gern leere Ordner (Album-/Interpret-Verzeichnisse) zurueck, die nur noch
# eine vom Finder angelegte .DS_Store enthalten -- "leer" zaehlt das hier
# also mit. Nie automatisch, nur per Knopf in den Einstellungen.

def _scan_empty(p: Path, hits: list[Path]) -> bool:
    """
    Traegt in `hits` alle aeussersten leeren Ordner unterhalb von `p` ein und
    gibt zurueck, ob `p` selbst (rekursiv, .DS_Store ignoriert) komplett leer
    ist -- der Aufrufer wertet `p` dann selbst als Treffer, statt seine
    (dann bereits eingetragenen) Unterordner einzeln zu zaehlen.

    Symlinks werden nie angefasst -- weder als Treffer noch zum Absteigen --
    ein leerer Ordner an einem symlink-Ziel soll das dortige Original nicht
    beruehren.
    """
    try:
        children = sorted(p.iterdir())
    except OSError:
        return False
    empty = True
    # Eigene, frische Liste: ein Unterordner, der fuer sich leer ist, wird
    # hier nur VORLAEUFIG gesammelt. Stellt sich am Ende heraus, dass p
    # selbst komplett leer ist, faellt die Liste weg -- p wird dann als
    # Ganzes an den Aufrufer gemeldet (return True), statt seine bereits
    # leeren Unterordner einzeln aufzufuehren.
    pending: list[Path] = []
    for c in children:
        if c.is_symlink():
            empty = False
            continue
        if c.name == ".DS_Store":
            continue
        if c.is_dir():
            if _scan_empty(c, pending):
                pending.append(c)          # c selbst leer -- vorlaeufiger Treffer
            else:
                empty = False
        else:
            empty = False
    if empty:
        return True
    hits.extend(pending)
    return False


def find_empty_folders(root: str) -> list[str]:
    """
    Aeusserste Ordner unter `root`, deren gesamter Inhalt (rekursiv) aus
    nichts als .DS_Store-Dateien besteht. `root` selbst wird nie als Treffer
    gemeldet, auch wenn er komplett leer waere -- ein konfigurierter
    Bibliotheksordner soll nicht selbst im Papierkorb landen.
    """
    root_path = Path(root).expanduser()
    if not root_path.is_dir():
        return []
    hits: list[Path] = []
    for entry in sorted(root_path.iterdir()):
        if entry.is_symlink() or not entry.is_dir():
            continue
        if _scan_empty(entry, hits):
            hits.append(entry)
    return [str(p) for p in hits]


# ── Programm-Symbole ──────────────────────────────────────────────────────
# Fuer die Knopfleiste werden die echten Icons der installierten Programme
# benutzt statt nachgezeichneter Nachahmungen. Sie liegen ohnehin auf dem
# Rechner; macOS zeigt sie im Finder genauso an.

FINDER_APP = "/System/Library/CoreServices/Finder.app"
MUSIC_APP = "/System/Applications/Music.app"
_ICON_CACHE: dict[str, bytes] = {}


def list_music_apps() -> list[dict]:
    """Music.app als [{name, path}] fuer die appList der Einstellungen-
    Auswahl, falls vorhanden -- anders als bei den anderen Programmen hier
    gibt es nur genau eine moegliche Wahl (siehe Kommentar bei
    external_music/open_in_music())."""
    return [{"name": "Music", "path": MUSIC_APP}] if Path(MUSIC_APP).is_dir() else []


def open_in_music(path: str) -> str:
    """
    Datei in Music.app oeffnen und abspielen -- fest verdrahtet wie der
    Finder-Reveal-Knopf, keine Einstellung noetig (Music.app ist immer da).

    'reveal current track' danach ist ein offizieller AppleScript-Befehl aus
    dem Music.app-Dictionary (kein UI-Scripting): markiert und scrollt zum
    Track in der aktuellen Ansicht, damit er nicht nur unsichtbar im
    Hintergrund abspielt.
    """
    # 'open POSIX file thePath' schlaegt bei Music.app mit einem
    # Koerzierungsfehler fehl (-1728) -- 'open' erwartet einen echten
    # Datei-Specifier, keine rohe POSIX-Referenz. Der Umweg ueber 'as alias'
    # behebt das zuverlaessig (an echten Dateien getestet).
    script = (
        'on run argv\n'
        '  set thePath to item 1 of argv\n'
        '  set theAlias to (POSIX file thePath) as alias\n'
        '  tell application "Music"\n'
        '    activate\n'
        '    open theAlias\n'
        '    delay 0.3\n'
        '    reveal current track\n'
        '  end tell\n'
        'end run'
    )
    result = subprocess.run(["osascript", "-e", script, str(path)],
                            capture_output=True, timeout=30)
    if result.returncode != 0:
        raise MediaToolMissing(
            result.stderr.decode("utf-8", "replace").strip()[:200]
            or "Music.app konnte nicht geöffnet werden")
    return MUSIC_APP


def add_to_music_library(paths: list[str]) -> list[str]:
    """
    Importiert Dateien richtig in die Music.app-Bibliothek (AppleScript
    'add', nicht 'open' -- 'open' spielt nur ab/reveal't wie open_in_music()
    oben, importiert aber nicht dauerhaft). Liefert je Datei den POSIX-Pfad,
    den Music.app dem importierten Track zuweist ('location'-Eigenschaft).

    Steht in Music.app unter Einstellungen -> Dateien 'Dateien beim
    Hinzufuegen zur Mediathek in den Musik-Media-Ordner kopieren' auf AN (der
    Normalfall, und vom Code nicht setzbar), legt Music.app eine Kopie in
    seinem Medienordner an und benennt sie nach den Tags -- der Track der
    Bibliothek ist ab dann diese Kopie, nicht mehr die uebergebene Datei.
    'location' ist genau dieser neue Ort; server._post_add_to_library()
    schreibt die DB-Zeile darauf um. Das Original bleibt liegen (kopiert,
    nicht verschoben).

    Liefert je Datei den 'location'-Pfad, oder einen leeren String, wenn
    Music.app dafuer keinen lokalen Pfad hat ('location' ist 'missing value',
    z.B. bei einem nur ueber Apple-Music-Abgleich verknuepften Track). Der
    Import selbst (der 'add'-Befehl) gelingt in dem Fall trotzdem.
    """
    # ZWEI Koerzierungen muessen ausserhalb von 'tell application "Music"'
    # stehen, beide aus demselben Grund: innerhalb des tell-Blocks wird eine
    # Koerzierung als Apple-Event an Music.app geschickt, und Music.app kann
    # sie nicht ausfuehren.
    #   1. 'POSIX file p as alias' -> sonst Fehler -1700.
    #   2. 'POSIX path of <location>' -> sonst Fehler -1728, an echtem
    #      Material bestaetigt: "POSIX path of location of file track id ...
    #      kann nicht gelesen werden". Das traf JEDEN Track, nicht nur
    #      Cloud-Tracks ohne lokale Datei -- der frueher hier vermutete
    #      Zusammenhang mit Apple-Music-Abgleich war falsch. Weil der Fehler
    #      im 'try' verschwand und als leerer Pfad zurueckkam, blieb die
    #      Pfadkorrektur in _post_add_to_library() wirkungslos und die
    #      DB-Zeile zeigte weiter auf die Quelldatei.
    # Deshalb holt der tell-Block nur noch die 'location' selbst (ein
    # Datei-Objekt) und die Umwandlung in einen POSIX-Pfad passiert draussen.
    #
    # Ausserdem in zwei Durchgaengen: erst alle Dateien hinzufuegen, dann die
    # Orte lesen. Music.app kopiert beim Import in seinen Medienordner, und
    # gelesen werden soll der Ort NACH dem Kopieren.
    script = (
        'on run argv\n'
        '  set theAliases to {}\n'
        '  repeat with p in argv\n'
        '    set end of theAliases to (POSIX file p) as alias\n'
        '  end repeat\n'
        '  set theTracks to {}\n'
        '  tell application "Music"\n'
        '    repeat with a in theAliases\n'
        '      set end of theTracks to (add a)\n'
        '    end repeat\n'
        '  end tell\n'
        '  set theLocations to {}\n'
        '  repeat with t in theTracks\n'
        '    set theLoc to missing value\n'
        '    tell application "Music"\n'
        '      try\n'
        '        set theLoc to location of t\n'
        '      on error\n'
        '        set theLoc to missing value\n'
        '      end try\n'
        '    end tell\n'
        '    if theLoc is missing value then\n'
        '      set end of theLocations to ""\n'
        '    else\n'
        '      try\n'
        '        set end of theLocations to POSIX path of theLoc\n'
        '      on error\n'
        '        set end of theLocations to ""\n'
        '      end try\n'
        '    end if\n'
        '  end repeat\n'
        '  set AppleScript\'s text item delimiters to linefeed\n'
        '  return theLocations as text\n'
        'end run'
    )
    # Zeitlimit mit der Menge wachsen lassen: Music.app kopiert jede Datei in
    # seinen Medienordner, ein fester Wert brach grosse Importe mittendrin ab
    # (Tracks schon in Music.app, aber ohne DB-Zeile in TrackTab).
    result = subprocess.run(["osascript", "-e", script, *[str(p) for p in paths]],
                            capture_output=True, timeout=120 + 5 * len(paths))
    if result.returncode != 0:
        raise MediaToolMissing(
            result.stderr.decode("utf-8", "replace").strip()[:300]
            or "Music.app konnte die Dateien nicht importieren")
    # Leerzeilen NICHT herausfiltern: das Ergebnis wird Position fuer Position
    # den uebergebenen Pfaden zugeordnet (siehe _post_add_to_library, das
    # daraus den neuen Pfad je Datei ableitet). Eine Datei ohne lesbare
    # 'location' muss deshalb als leerer Eintrag an ihrer Stelle stehen
    # bleiben, sonst rutschen alle folgenden Pfade um eins nach vorn und die
    # Datenbank bekaeme den Pfad einer fremden Datei.
    lines = result.stdout.decode("utf-8", "replace").split("\n")
    if lines and lines[-1] == "":
        lines.pop()                  # abschliessender Zeilenumbruch von osascript
    locations = [line.strip() for line in lines]
    locations += [""] * (len(paths) - len(locations))
    return locations[:len(paths)]


# cloud status-Werte (Music.app-Dictionary, eClS), bei denen der Track auch
# in Apples iCloud-Mediathek/Katalog gefuehrt wird bzw. dort erneut auftauchen
# koennte -- 'delete' ist in AppleScript der einzige Loesch-Befehl (identisch
# mit einer manuellen Loeschung in Music.app, keine gesonderte "nur lokal"-
# Variante), ob die Loeschung dauerhaft aus der iCloud-Mediathek verschwindet,
# entscheidet Apples eigener Abgleich -- das laesst sich von hier aus weder
# erzwingen noch pruefen. remove_from_music_library() gibt deshalb nur einen
# Hinweis zurueck, keine Garantie.
_CLOUD_LIBRARY_STATUSES = {"matched", "uploaded", "purchased", "subscription", "prerelease"}


def music_track_ids(path: str, title: str | None) -> list[str]:
    """
    Persistente IDs der Music.app-Tracks, deren 'location' genau 'path' ist --
    Vorstufe zu music_set_location(): nach dem Umbenennen der Datei ist der
    alte Ort nicht mehr lesbar (der Track gilt als fehlend), die ID dagegen
    bleibt gueltig. Matching und Fallstricke wie in remove_from_music_library()
    (Titel-Vorfilter, 'location' je Kandidat einzeln, Koerzierung ausserhalb
    des tell-Blocks). Ohne Titel (0 Treffer) statt einer Vollsuche.
    """
    if not title:
        return []
    script = (
        'on run argv\n'
        '  set thePath to item 1 of argv\n'
        '  set theTitle to item 2 of argv\n'
        '  set candidates to {}\n'
        '  tell application "Music"\n'
        '    try\n'
        '      set candidates to (every track of library playlist 1 whose name is theTitle)\n'
        '    end try\n'
        '  end tell\n'
        '  set theIds to {}\n'
        '  repeat with c in candidates\n'
        '    set theLoc to missing value\n'
        '    set theId to ""\n'
        '    tell application "Music"\n'
        '      try\n'
        '        set theLoc to location of c\n'
        '        set theId to persistent ID of c\n'
        '      end try\n'
        '    end tell\n'
        '    if theLoc is not missing value and theId is not "" then\n'
        '      try\n'
        '        if (POSIX path of theLoc) is thePath then set end of theIds to theId\n'
        '      end try\n'
        '    end if\n'
        '  end repeat\n'
        '  set AppleScript\'s text item delimiters to ","\n'
        '  set outText to theIds as text\n'
        '  set AppleScript\'s text item delimiters to ""\n'
        '  return outText\n'
        'end run'
    )
    result = subprocess.run(["osascript", "-e", script, str(path), str(title)],
                            capture_output=True, timeout=30)
    if result.returncode != 0:
        raise MediaToolMissing(
            result.stderr.decode("utf-8", "replace").strip()[:250]
            or "Music.app konnte den Track nicht suchen")
    out = result.stdout.decode("utf-8", "replace").strip()
    return [i for i in out.split(",") if i]


def remove_from_music_library(path: str, title: str | list[str] | None = None) -> tuple[int, bool]:
    """
    'title' darf eine Liste sein (aktueller Titel, Dateiname, zuletzt an Music.app
    gegebener Titel): Music.app kennt den Track unter dem Titel, den es zuletzt
    gesehen hat -- hat TrackTab ihn danach geaendert und Music.app das nie
    erfahren, findet der aktuelle Titel nichts (so entstanden 14 Karteileichen,
    siehe server._post_trash(), Rueckfall dort ueber music_file_tracks()).

    Entfernt den Track mit dieser 'location' aus der Music.app-Bibliothek --
    Gegenstueck zu add_to_music_library(), aufgerufen wenn eine Datei in den
    Papierkorb wandert und eine Music App eingestellt ist (server._post_trash(),
    unabhaengig davon, ob der Pfad in music_added steht).
    Ohne das bliebe in Music.app eine Karteileiche zurueck, die auf die
    geloeschte Datei zeigt.

    Matching wie in track_artwork()/add_to_music_library() dokumentiert: ein
    Bulk-/whose-Filter auf 'location' bricht mit Fehler -1728 fuer die
    GESAMTE Abfrage ab, sobald irgendein Track der Bibliothek keine lokale
    'location' hat (Cloud-/Streaming-Tracks, an echter Mediathek bestaetigt)
    -- die urspruengliche Fassung ('every track whose location is theAlias')
    lief deshalb bei JEDEM Aufruf auf diesen Fehler, nicht nur nach dem
    Papierkorb. Deshalb zuerst per Titel vorfiltern ('name' ist immer
    lesbar, ein Filter darauf unproblematisch), dann je Kandidat 'location'
    einzeln mit 'try' lesen und AUSSERHALB von 'tell application "Music"' zu
    einem POSIX-Pfad koerzieren (sonst -1728 "POSIX path of location ...
    kann nicht gelesen werden" fuer jeden Track, nicht koerzierbar als
    Apple-Event) -- erst der exakte Pfadvergleich entscheidet, welcher der
    (moeglicherweise mehreren gleichnamigen) Titel-Treffer gemeint ist.

    Ohne Titel (leerer/unbekannter Tag) muesste die GESAMTE Bibliothek
    einzeln durchsucht werden -- fuer einen einzelnen Papierkorb-Klick zu
    langsam, remove_from_music_library() gibt dann (0, False) zurueck statt
    zu haengen. server._post_trash() reicht dafuer row["title"] (mit dem
    Dateinamen als Rueckfallebene, Music.apps eigener Vorgabe fuer taglose
    Importe) durch.

    Liefert (Anzahl geloeschter Tracks, cloud_flag). cloud_flag ist True,
    wenn mindestens einer der geloeschten Tracks laut 'cloud status' in
    Apples iCloud-Mediathek/Katalog gefuehrt wurde (siehe
    _CLOUD_LIBRARY_STATUSES) -- server._post_trash() gibt das als Hinweis an
    die Oberflaeche weiter, NICHT als Fehler.
    """
    titles = [title] if isinstance(title, str) else list(title or [])
    titles = list(dict.fromkeys(t for t in titles if t))
    if not titles:
        return 0, False
    # Suche ueber music_find_tracks(): erkennt auch einen Track, den Music.app
    # beim Lesen seines Orts gerade umsortiert hat (Tags kurz vorher geaendert).
    hits = music_find_tracks([{"path": path, "titles": titles}])[0]
    if not hits:
        return 0, False
    script = (
        'on run argv\n'
        '  set out to {}\n'
        '  repeat with pid in argv\n'
        '    tell application "Music"\n'
        '      try\n'
        '        set m to (first track of library playlist 1 whose persistent ID is (pid as text))\n'
        '        set theStatus to "unknown"\n'
        '        try\n'
        '          set theStatus to (cloud status of m) as string\n'
        '        end try\n'
        '        delete m\n'
        '        set end of out to theStatus\n'
        '      end try\n'
        '    end tell\n'
        '  end repeat\n'
        '  set AppleScript\'s text item delimiters to ","\n'
        '  return out as text\n'
        'end run'
    )
    result = subprocess.run(["osascript", "-e", script, *[pid for pid, _ in hits]],
                            capture_output=True, timeout=30)
    if result.returncode != 0:
        raise MediaToolMissing(
            result.stderr.decode("utf-8", "replace").strip()[:250]
            or "Music.app konnte den Track nicht entfernen")
    statuses = [s.strip().lower() for s in result.stdout.decode("utf-8", "replace").split(",")
                if s.strip()]
    cloud_flag = bool(set(statuses) & _CLOUD_LIBRARY_STATUSES)
    return len(statuses), cloud_flag


def music_file_tracks() -> list[dict]:
    """
    Alle Datei-Tracks der Music.app-Bibliothek in EINEM Durchgang: je Track
    {"pid", "path" ('' = Datei fehlt, in Music.app das Ausrufezeichen), "name",
    "artist", "added" (Unix-Zeit), "plays"}.

    Einziger Weg, die ganze Bibliothek zu lesen ("Music.app abgleichen",
    Duplikat-Pruefung, Papierkorb-Rueckfall ueber server.MUSIC_INDEX). Vorher gab
    es dafuer music_added_dates() mit einem Apple Event je Track (an ~11.000
    Tracks Minuten statt Sekunden), entfernt. Die Fallen von damals, alle an
    echtem Material bestaetigt und hier weiter gueltig:

    1. 'location of every track' und ein 'whose location is not missing
       value'-Filter brechen mit Fehler -1728 fuer die GESAMTE Liste ab, sobald
       ein Eintrag keine lokale Datei hat. Der Fehler kommt von den
       Cloud-Eintraegen ('shared track' ohne Eigenschaft 'location') -- die
       sind keine 'file track' und fallen ueber 'every FILE track' heraus. Ein
       Track mit verschwundener Datei liefert in der Liste 'missing value'.
    2. Die Epoch-Konstruktion ('set year/month/day/time of epoch to ...') MUSS
       ausserhalb jedes 'tell application "Music"' passieren -- drinnen geht
       sie als Apple Event an Music.app, das diese Eigenschaften eines
       AppleScript-Datums nicht kennt: Fehler -1731. Ebenso 'POSIX path of'
       (siehe add_to_music_library()). Datumsdifferenz statt Datumstext, weil
       'date added as string' lokalisiert ist.
    3. Wer Track fuer Track auf Music-Objekte zugreift, muss das in einem
       eigenen 'tell application "Music"' tun -- ausserhalb verliert
       'item i of trackList' den Bezug (-10001). Hier nicht noetig, die Listen
       sind schon gelesen.
    4. osascript gibt die Sekundenzahl lokalisiert zurueck (Komma als
       Dezimaltrenner, ab einer gewissen Groesse Exponentialschreibweise wie
       "1,566064242E+9") -- das Komma wird vor float() durch einen Punkt
       ersetzt.

    Gemessen an 10.857 Tracks: ~22 s.
    """
    script = (
        'tell application "Music"\n'
        '  set locList to location of every file track of library playlist 1\n'
        '  set pidList to persistent ID of every file track of library playlist 1\n'
        '  set nameList to name of every file track of library playlist 1\n'
        '  set artistList to artist of every file track of library playlist 1\n'
        '  set dateList to date added of every file track of library playlist 1\n'
        '  set countList to played count of every file track of library playlist 1\n'
        'end tell\n'
        'set epoch to (current date)\n'
        'set year of epoch to 1970\n'
        'set month of epoch to 1\n'
        'set day of epoch to 1\n'
        'set time of epoch to 0\n'
        'set out to {}\n'
        'repeat with i from 1 to (count of pidList)\n'
        '  set x to item i of locList\n'
        '  set thePath to ""\n'
        '  if x is not missing value then\n'
        '    try\n'
        '      set thePath to POSIX path of x\n'
        '    end try\n'
        '  end if\n'
        '  set secs to 0\n'
        '  try\n'
        '    set secs to ((item i of dateList) - epoch) div 1\n'
        '  end try\n'
        '  set end of out to (item i of pidList) & tab & thePath & tab & (secs as text) & tab & '
        '((item i of countList) as text) & tab & (item i of artistList) & tab & (item i of nameList)\n'
        'end repeat\n'
        'set AppleScript\'s text item delimiters to linefeed\n'
        'return out as text\n'
    )
    result = subprocess.run(["osascript", "-e", script], capture_output=True, timeout=600)
    if result.returncode != 0:
        raise MediaToolMissing(
            result.stderr.decode("utf-8", "replace").strip()[:300]
            or "Music.app-Bibliothek konnte nicht gelesen werden")
    tracks: list[dict] = []
    for line in result.stdout.decode("utf-8", "replace").split("\n"):
        parts = line.split("\t", 5)
        if len(parts) < 6 or not parts[0]:
            continue
        try:
            added = float(parts[2].replace(",", "."))
            plays = int(parts[3] or 0)
        except ValueError:
            added, plays = 0.0, 0
        tracks.append({"pid": parts[0], "path": parts[1], "added": added, "plays": plays,
                       "artist": parts[4], "name": parts[5]})
    return tracks


def music_playlists_of(pids: list[str]) -> dict[str, list[str]]:
    """Normale Playlisten (keine smarten, keine Sonderlisten), in denen diese
    Tracks stehen: {pid: [Playlist-Name, ...]}. Fuer die Duplikat-Pruefung --
    entfernt man einen Bibliothekseintrag, verschwindet er auch aus allen
    Playlisten. Eine Abfrage je Playlist und Track (an 13 Playlisten < 1 s)."""
    if not pids:
        return {}
    script = (
        'on run argv\n'
        '  set out to {}\n'
        '  tell application "Music"\n'
        '    set ps to every user playlist whose smart is false\n'
        '    repeat with p in ps\n'
        '      try\n'
        '        if special kind of p is none then\n'
        '          repeat with pid in argv\n'
        '            if (count of (every track of p whose persistent ID is (pid as text))) > 0 then '
        'set end of out to (pid as text) & tab & (name of p)\n'
        '          end repeat\n'
        '        end if\n'
        '      end try\n'
        '    end repeat\n'
        '  end tell\n'
        '  set AppleScript\'s text item delimiters to linefeed\n'
        '  return out as text\n'
        'end run'
    )
    result = subprocess.run(["osascript", "-e", script, *pids], capture_output=True, timeout=300)
    if result.returncode != 0:
        raise MediaToolMissing(
            result.stderr.decode("utf-8", "replace").strip()[:300]
            or "Music.app-Playlisten konnten nicht gelesen werden")
    found: dict[str, list[str]] = {}
    for line in result.stdout.decode("utf-8", "replace").split("\n"):
        pid, sep, name = line.partition("\t")
        if sep:
            found.setdefault(pid, []).append(name)
    return found


def music_delete_tracks(pids: list[str]) -> list[str]:
    """Entfernt Bibliothekseintraege ueber ihre persistent ID und liefert die
    tatsaechlich entfernten IDs. Achtung: liegt die Datei im Medienordner von
    Music.app, legt Music.app sie dabei SELBST in den Papierkorb und raeumt den
    leeren Ordner weg (an einer Testdatei bestaetigt) -- wer nur einen von zwei
    Eintraegen derselben Datei entfernen will, muss die Datei vorher sichern
    (siehe server._post_music_cleanup())."""
    if not pids:
        return []
    script = (
        'on run argv\n'
        '  set out to {}\n'
        '  repeat with pid in argv\n'
        '    tell application "Music"\n'
        '      try\n'
        '        set ts to (every track of library playlist 1 whose persistent ID is (pid as text))\n'
        '        if (count of ts) > 0 then\n'
        '          delete item 1 of ts\n'
        '          set end of out to (pid as text)\n'
        '        end if\n'
        '      end try\n'
        '    end tell\n'
        '  end repeat\n'
        '  set AppleScript\'s text item delimiters to linefeed\n'
        '  return out as text\n'
        'end run'
    )
    result = subprocess.run(["osascript", "-e", script, *pids], capture_output=True, timeout=600)
    if result.returncode != 0:
        raise MediaToolMissing(
            result.stderr.decode("utf-8", "replace").strip()[:300]
            or "Music.app konnte die Einträge nicht entfernen")
    return [p for p in result.stdout.decode("utf-8", "replace").split("\n") if p]


def music_track_location(pid: str) -> str | None:
    """POSIX-Pfad eines Bibliothekseintrags ('' = Datei fehlt, None = Eintrag
    unbekannt). Kontrolle nach dem Entfernen eines Duplikats."""
    script = (
        'on run argv\n'
        '  set x to missing value\n'
        '  tell application "Music"\n'
        '    set ts to (every track of library playlist 1 whose persistent ID is (item 1 of argv))\n'
        '    if (count of ts) = 0 then return "-"\n'
        '    try\n'
        '      set x to location of item 1 of ts\n'
        '    end try\n'
        '  end tell\n'
        '  if x is missing value then return ""\n'
        '  return "/" & (POSIX path of x)\n'
        'end run'
    )
    result = subprocess.run(["osascript", "-e", script, pid], capture_output=True, timeout=60)
    if result.returncode != 0:
        raise MediaToolMissing(result.stderr.decode("utf-8", "replace").strip()[:300])
    out = result.stdout.decode("utf-8", "replace").strip()
    if out == "-":
        return None
    return out[1:] if out.startswith("/") else ""


def music_set_location(pid: str, path: str) -> None:
    """Ort eines Bibliothekseintrags fest auf diese Datei setzen -- Playlisten,
    Wiedergabezaehler und Bewertung bleiben erhalten. Die Datei muss unter
    'path' schon existieren. Aufgerufen nach dem Umbenennen einer
    Bibliotheksdatei (server._post_rename_library(), Vorstufe
    music_track_ids()) und nach dem Entfernen eines Duplikats
    (server._music_drop_duplicates()). Die alias-Koerzierung steht ausserhalb
    des tell-Blocks (sonst -1700, siehe add_to_music_library()). Wirft
    MediaToolMissing, wenn Music.app die Aenderung ablehnt.

    Stand frueher zweimal in dieser Datei; die erste Fassung war durch die
    zweite ueberdeckt und nie aktiv."""
    script = (
        'on run argv\n'
        '  set f to (POSIX file (item 2 of argv)) as alias\n'
        '  tell application "Music"\n'
        '    set t to item 1 of (every track of library playlist 1 whose persistent ID is (item 1 of argv))\n'
        '    set location of t to f\n'
        '  end tell\n'
        'end run'
    )
    result = subprocess.run(["osascript", "-e", script, pid, path], capture_output=True, timeout=60)
    if result.returncode != 0:
        raise MediaToolMissing(result.stderr.decode("utf-8", "replace").strip()[:300]
                               or "Ort in Music.app konnte nicht gesetzt werden")


def music_added_dates_for(items: list[tuple[str, list[str]]]) -> dict[str, float]:
    """
    'date added' fuer einige Tracks in EINEM osascript -- fuer "neu analysieren"
    (server._post_reanalyse(), Bloecke zu 25) und die Einzelpruefung
    (server._post_analyse_path()). Frueher music_added_date_for(): ein osascript
    je Track. Fuer die ganze Bibliothek gibt es music_file_tracks().

    items: (Pfad, Titel) -- alle Titel, unter denen Music.app den Track kennen
    kann (aktueller Titel, Dateiname, noch nicht abgeschickter alter Titel).
    Gesucht wird je Titel ('whose name is', schnell und ohne den -1728-Abbruch,
    siehe music_file_tracks()), der Pfadvergleich passiert in Python ueber
    db.path_norm_key() -- AppleScripts 'is' unterscheidet NFC/NFD, ein Umlaut im
    Dateinamen fand den Track sonst nicht.

    Liefert {Pfad: Unix-Zeit} nur fuer Treffer. Kein Treffer heisst NICHT
    sicher "nicht in Music.app" (Music.app kann den Track unter einem weiteren
    Titel fuehren) -- der Aufrufer entscheidet. Wirft MediaToolMissing, wenn
    der Lauf scheitert; dann ist ueber KEINEN Track etwas bekannt.
    """
    def path_norm_key(p: str) -> str:              # wie db.path_norm_key()
        return unicodedata.normalize("NFC", p).casefold()

    titles: list[str] = []
    seen: set[str] = set()
    for _path, names in items:
        for name in names:
            if name and name.casefold() not in seen:   # AppleScript vergleicht ohne Gross/Klein
                seen.add(name.casefold())
                titles.append(name)
    if not titles:
        return {}
    # Datumsrechnung und POSIX path ausserhalb des tell-Blocks (siehe
    # music_file_tracks(), Fallen 2 und 3).
    script = (
        'on run argv\n'
        '  set epoch to (current date)\n'
        '  set year of epoch to 1970\n'
        '  set month of epoch to 1\n'
        '  set day of epoch to 1\n'
        '  set time of epoch to 0\n'
        '  set out to {}\n'
        '  repeat with i from 1 to (count of argv)\n'
        '    set theTitle to item i of argv\n'
        '    set cands to {}\n'
        '    tell application "Music"\n'
        '      try\n'
        '        set cands to (every file track of library playlist 1 whose name is theTitle)\n'
        '      end try\n'
        '    end tell\n'
        '    repeat with c in cands\n'
        '      set theLoc to missing value\n'
        '      set theAdded to missing value\n'
        '      tell application "Music"\n'
        '        try\n'
        '          set theLoc to location of c\n'
        '          set theAdded to date added of c\n'
        '        end try\n'
        '      end tell\n'
        '      if theLoc is not missing value and theAdded is not missing value then\n'
        '        try\n'
        '          set thePath to POSIX path of theLoc\n'
        '          set secs to (theAdded - epoch) div 1\n'
        '          set end of out to thePath & tab & (secs as text)\n'
        '        end try\n'
        '      end if\n'
        '    end repeat\n'
        '  end repeat\n'
        '  set AppleScript\'s text item delimiters to linefeed\n'
        '  return out as text\n'
        'end run'
    )
    result = subprocess.run(["osascript", "-e", script, *titles],
                            capture_output=True, timeout=120)
    if result.returncode != 0:
        raise MediaToolMissing(
            result.stderr.decode("utf-8", "replace").strip()[:300]
            or "Music.app konnte nicht befragt werden")
    found: dict[str, float] = {}
    for line in result.stdout.decode("utf-8", "replace").split("\n"):
        loc, _, secs = line.partition("\t")
        if not loc or not secs:
            continue
        try:
            ts = float(secs.replace(",", "."))
        except ValueError:
            continue
        if ts > 0:
            key = path_norm_key(loc)
            found[key] = min(found.get(key, ts), ts)
    out: dict[str, float] = {}
    for path, _names in items:
        ts = found.get(path_norm_key(path))
        if ts is not None:
            out[path] = ts
    return out


def music_playlists() -> list[dict]:
    """
    Liest den Playlisten-Baum aus Music.app (nur lesend, nichts wird
    geaendert). Liefert eine flache Liste von Knoten:
    {id, parent, kind, count, name} mit kind aus playlist/smart/folder.

    Drei Eigenheiten des Music.app-Dictionarys, an echtem Material bestaetigt:

    1. 'every user playlist' enthaelt die ORDNER NICHT, obwohl 'folder
       playlist' laut Dictionary von 'user playlist' erbt. Sie muessen ueber
       'every folder playlist' getrennt geholt und ueber die persistent ID
       mit dem 'parent' der Playlisten verknuepft werden.
    2. 'class of p is folder playlist' bricht mit Fehler -1731 ab ("Unbekannter
       Objekttyp") -- deshalb die getrennte Abfrage statt einer Fallunter-
       scheidung in einer Schleife.
    3. 'special kind' unterscheidet die eingebaute Mediathek ("Music") von
       eigenen Listen ("none"). Die Mediathek selbst bleibt aussen vor -- sie
       entspricht dem eigenen Knoten "Alle" und wuerde beim Anklicken die
       ganze Bibliothek nachladen.

    4. Die Seitenleisten-Reihenfolge liefert nur die generische Sammlung
       'playlists' (Ordner und Listen gemischt, Tiefensuche) -- 'user
       playlists' und 'folder playlists' getrennt haben sie nicht. Ihre
       Position wird als 'seq' mitgegeben; der Client sortiert danach.

    Die persistent ID ist ein stabiler Hex-Text und aendert sich laut
    Dictionary nie -- der richtige Schluessel fuer die Baumstruktur, anders
    als 'id' (eine je Sitzung vergebene Zahl) oder der Name (mehrfach
    vergeben, aenderbar).
    """
    script = (
        'tell application "Music"\n'
        '  set out to {}\n'
        '  repeat with p in user playlists\n'
        '    if (special kind of p as text) is "none" then\n'
        '      set par to ""\n'
        '      try\n'
        '        set par to persistent ID of (get parent of p)\n'
        '      end try\n'
        '      set kindTxt to "playlist"\n'
        '      if smart of p then set kindTxt to "smart"\n'
        '      set end of out to ((persistent ID of p) & tab & par & tab & kindTxt '
        '& tab & (count of tracks of p) & tab & (name of p))\n'
        '    end if\n'
        '  end repeat\n'
        '  repeat with f in folder playlists\n'
        '    set par2 to ""\n'
        '    try\n'
        '      set par2 to persistent ID of (get parent of f)\n'
        '    end try\n'
        '    set end of out to ((persistent ID of f) & tab & par2 & tab & "folder" '
        '& tab & "0" & tab & (name of f))\n'
        '  end repeat\n'
        '  repeat with q in playlists\n'
        '    try\n'
        '      set end of out to ("#ORDER" & tab & (persistent ID of q))\n'
        '    end try\n'
        '  end repeat\n'
        '  set AppleScript\'s text item delimiters to linefeed\n'
        '  return out as text\n'
        'end tell\n'
    )
    result = subprocess.run(["osascript", "-e", script], capture_output=True, timeout=120)
    if result.returncode != 0:
        raise MediaToolMissing(
            result.stderr.decode("utf-8", "replace").strip()[:300]
            or "Music.app-Playlisten konnten nicht gelesen werden")
    nodes: list[dict] = []
    order: dict[str, int] = {}
    for line in result.stdout.decode("utf-8", "replace").splitlines():
        parts = line.split("\t")
        if parts[0] == "#ORDER":
            if len(parts) > 1 and parts[1]:
                order.setdefault(parts[1], len(order))
            continue
        if len(parts) < 5:
            continue
        pid, parent, kind, count, name = parts[0], parts[1], parts[2], parts[3], "\t".join(parts[4:])
        if not pid:
            continue
        try:
            n = int(count)
        except ValueError:
            n = 0
        nodes.append({"id": pid, "parent": parent or None, "kind": kind,
                      "count": n, "name": name})
    for node in nodes:
        node["seq"] = order.get(node["id"], 0)
    return nodes


def _run_music_script(script: str, args: list[str], what: str, timeout: int = 120) -> str:
    """osascript mit Argumenten; Fehler als MediaToolMissing mit Music.apps Meldung."""
    result = subprocess.run(["osascript", "-e", script, *[str(a) for a in args]],
                            capture_output=True, timeout=timeout)
    if result.returncode != 0:
        raise MediaToolMissing(
            result.stderr.decode("utf-8", "replace").strip()[:300] or what)
    return result.stdout.decode("utf-8", "replace")


def music_create_playlist(name: str, parent_pid: str = "", folder: bool = False) -> str:
    """
    Legt in Music.app eine normale Playlist oder einen Ordner an, bei 'parent_pid'
    in diesem Ordner. Liefert die persistent ID. Smart Playlists lassen sich per
    AppleScript nicht anlegen.

    Erst oben anlegen, dann per 'move' in den Ordner: 'make new ... at <Ordner>'
    lehnt Music.app je nach Version ab.
    """
    script = (
        'on run argv\n'
        '  set theName to item 1 of argv\n'
        '  set parentId to item 2 of argv\n'
        '  set isFolder to item 3 of argv\n'
        '  tell application "Music"\n'
        '    if isFolder is "1" then\n'
        '      set p to make new folder playlist with properties {name:theName}\n'
        '    else\n'
        '      set p to make new user playlist with properties {name:theName}\n'
        '    end if\n'
        '    if parentId is not "" then\n'
        '      set par to (first folder playlist whose persistent ID is parentId)\n'
        '      move p to par\n'
        '    end if\n'
        '    return persistent ID of p\n'
        '  end tell\n'
        'end run'
    )
    out = _run_music_script(script, [name, parent_pid or "", "1" if folder else "0"],
                            "Music.app konnte die Playlist nicht anlegen", 60)
    return out.strip()


def music_duplicate_playlist(persistent_id: str, name: str) -> str:
    """Kopie einer normalen Playlist im selben Ordner, mit allen Eintraegen in derselben
    Folge (auch reine Cloud-Titel, deshalb nicht ueber Pfade). Smart Playlists lassen sich
    per AppleScript nicht anlegen. Liefert die persistent ID der Kopie.

    Erst die leere Playlist, dann ihr Inhalt: scheitert der zweite Schritt oder dauert er
    zu lange, ist die ID der halben Kopie bekannt und sie wird wieder geloescht."""
    create = (
        'on run argv\n'
        '  tell application "Music"\n'
        '    set src to (first user playlist whose persistent ID is (item 1 of argv))\n'
        '    if smart of src then error "Smart Playlists lassen sich in Music.app nicht per Fernsteuerung duplizieren."\n'
        '    set par to missing value\n'
        '    try\n'
        '      set par to (get parent of src)\n'
        '    end try\n'
        '    set dst to make new user playlist with properties {name:(item 2 of argv)}\n'
        '    try\n'
        '      if par is not missing value then move dst to par\n'
        '    on error msg\n'
        '      delete dst\n'
        '      error msg\n'
        '    end try\n'
        '    return persistent ID of dst\n'
        '  end tell\n'
        'end run'
    )
    fill = (
        'on run argv\n'
        '  tell application "Music"\n'
        '    set src to (first user playlist whose persistent ID is (item 1 of argv))\n'
        '    set dst to (first user playlist whose persistent ID is (item 2 of argv))\n'
        '    repeat with i from 1 to (count of tracks of src)\n'
        '      duplicate (track i of src) to dst\n'
        '    end repeat\n'
        '  end tell\n'
        'end run'
    )
    what = "Music.app konnte die Playlist nicht duplizieren"
    copy = _run_music_script(create, [persistent_id, name], what, 60).strip()
    if not copy:
        raise MediaToolMissing(what)
    try:
        _run_music_script(fill, [persistent_id, copy], what, 300)
    except (MediaToolMissing, subprocess.TimeoutExpired) as exc:
        try:
            music_delete_playlist(copy)
        except (MediaToolMissing, subprocess.TimeoutExpired) as failed:
            errlog.quiet("Music.app: halbe Kopie entfernen", failed)
            raise MediaToolMissing(f"{what}. Eine unvollständige Kopie „{name}“ steht noch in Music.app.") from exc
        if isinstance(exc, subprocess.TimeoutExpired):
            raise MediaToolMissing(f"{what}: Das Kopieren hat zu lange gedauert.") from exc
        raise
    return copy


def music_rename_playlist(persistent_id: str, name: str) -> None:
    """Benennt eine Playlist, einen Ordner oder eine Smart Playlist in Music.app um."""
    script = (
        'on run argv\n'
        '  tell application "Music"\n'
        '    set name of (first playlist whose persistent ID is (item 1 of argv)) to (item 2 of argv)\n'
        '  end tell\n'
        'end run'
    )
    _run_music_script(script, [persistent_id, name], "Music.app konnte die Playlist nicht umbenennen", 60)


def music_move_playlist(persistent_id: str, folder_pid: str) -> None:
    """Verschiebt eine Playlist oder einen Ordner in den Ordner 'folder_pid'. Zurueck
    auf die oberste Ebene geht per AppleScript nicht: 'move ... to source 1' meldet
    Erfolg und laesst die Liste im Ordner (an echtem Material geprueft). Eine
    Reihenfolge innerhalb einer Ebene gibt es in Music.app nicht (sortiert selbst
    alphabetisch)."""
    if not folder_pid:
        raise MediaToolMissing("Music.app kann Playlisten per Fernsteuerung nicht auf die oberste Ebene verschieben.")
    script = (
        'on run argv\n'
        '  tell application "Music"\n'
        '    set pl to (first playlist whose persistent ID is (item 1 of argv))\n'
        '    set par to (first folder playlist whose persistent ID is (item 2 of argv))\n'
        '    move pl to par\n'
        '  end tell\n'
        'end run'
    )
    _run_music_script(script, [persistent_id, folder_pid], "Music.app konnte die Playlist nicht verschieben", 60)


def music_delete_playlist(persistent_id: str) -> None:
    """Loescht eine Playlist oder einen Ordner (samt Inhalt) in Music.app. Die Tracks
    bleiben in der Mediathek."""
    script = (
        'on run argv\n'
        '  tell application "Music"\n'
        '    delete (first playlist whose persistent ID is (item 1 of argv))\n'
        '  end tell\n'
        'end run'
    )
    _run_music_script(script, [persistent_id], "Music.app konnte die Playlist nicht löschen", 60)


def music_add_to_playlist(persistent_id: str, items: list[tuple]) -> list[bool]:
    """
    Fuegt Mediathek-Tracks einer normalen Playlist hinzu ('duplicate'). Je
    (Pfad, Titel[, Interpret, Groesse, Dauer]) wird der Track wie in
    music_track_ids() gesucht: Titel-Vorfilter, dann 'location' je Kandidat,
    Umwandlung in einen POSIX-Pfad ausserhalb des tell-Blocks (sonst -1728).
    Passt kein Speicherort, zaehlt ein Kandidat OHNE Speicherort (Cloud-Eintrag,
    z. B. nach einer Aenderung am iPhone) mit gleichem Interpreten und gleicher
    Groesse bzw. Dauer auf 1 s -- nur wenn es genau einer ist (wie
    playlistsync.cloud_matcher()). Ein Aufruf fuer alle Tracks. Liefert
    positionsgleich True (hinzugefuegt) oder False (nicht in der Mediathek
    gefunden). Dateien ausserhalb der Mediathek importiert der Aufrufer vorher
    (add_to_music_library()).
    """
    script = (
        'on run argv\n'
        '  set pid to item 1 of argv\n'
        '  tell application "Music" to set pl to (first user playlist whose persistent ID is pid)\n'
        '  set out to {}\n'
        '  set i to 2\n'
        '  repeat while i < (count of argv)\n'
        '    set thePath to item i of argv\n'
        '    set theTitle to item (i + 1) of argv\n'
        '    set theArtist to item (i + 2) of argv\n'
        '    set theSize to item (i + 3) of argv\n'
        # Dauer in ms als Ganzzahl: Text -> real haengt am Dezimaltrenner der Systemsprache.
        '    set theDur to (item (i + 4) of argv) as integer\n'
        '    set i to i + 5\n'
        '    set cloudHits to {}\n'
        '    set candidates to {}\n'
        '    tell application "Music"\n'
        '      try\n'
        '        set candidates to (every track of library playlist 1 whose name is theTitle)\n'
        '      end try\n'
        '    end tell\n'
        '    set hit to missing value\n'
        '    repeat with c in candidates\n'
        '      set theLoc to missing value\n'
        '      tell application "Music"\n'
        '        try\n'
        '          set theLoc to location of c\n'
        '        end try\n'
        '      end tell\n'
        '      if theLoc is not missing value then\n'
        '        try\n'
        '          if (POSIX path of theLoc) is thePath then set hit to (contents of c)\n'
        '        end try\n'
        '      else if theSize is not "" then\n'
        '        set cSize to ""\n'
        '        set cDur to -100000\n'
        '        set cArtist to ""\n'
        '        tell application "Music"\n'
        '          try\n'
        '            set cSize to ((size of c) as text)\n'
        '          end try\n'
        '          try\n'
        '            set cDur to round ((duration of c) * 1000)\n'
        '          end try\n'
        '          try\n'
        '            set cArtist to (artist of c)\n'
        '          end try\n'
        '        end tell\n'
        '        if cArtist is theArtist and (cSize is theSize or (theDur > 0 and '
        '((cDur - theDur) ^ 2) <= 1000000)) then set end of cloudHits to (contents of c)\n'
        '      end if\n'
        '      if hit is not missing value then exit repeat\n'
        '    end repeat\n'
        '    if hit is missing value and (count of cloudHits) is 1 then set hit to item 1 of cloudHits\n'
        '    if hit is missing value then\n'
        '      set end of out to "0"\n'
        '    else\n'
        '      tell application "Music" to duplicate hit to pl\n'
        '      set end of out to "1"\n'
        '    end if\n'
        '  end repeat\n'
        '  set AppleScript\'s text item delimiters to linefeed\n'
        '  return out as text\n'
        'end run'
    )
    args: list[str] = [persistent_id]
    for item in items:
        path, title = item[0], item[1]
        artist = item[2] if len(item) > 2 else ""
        size = item[3] if len(item) > 3 else 0
        dur = item[4] if len(item) > 4 else 0
        # Ohne Interpret und Groesse keine Cloud-Zuordnung (leere Groesse = aus).
        args += [str(path), str(title or Path(path).stem), str(artist or ""),
                 str(int(size)) if size and artist else "", str(int(round(float(dur or 0) * 1000)))]
    out = _run_music_script(script, args, "Music.app konnte die Tracks nicht hinzufügen",
                            60 + 5 * len(items))
    flags = [line.strip() == "1" for line in out.split("\n") if line.strip() in ("0", "1")]
    flags += [False] * (len(items) - len(flags))
    return flags[:len(items)]


def music_remove_from_playlist(persistent_id: str, track_ids: list[str]) -> int:
    """Entfernt Tracks (persistent IDs) aus einer normalen Playlist, nicht aus der
    Mediathek. Steht ein Track mehrfach in der Liste, gehen alle seine Eintraege.
    Liefert die Zahl der entfernten Eintraege."""
    script = (
        'on run argv\n'
        '  set pid to item 1 of argv\n'
        '  set n to 0\n'
        '  tell application "Music"\n'
        '    set pl to (first user playlist whose persistent ID is pid)\n'
        '    repeat with i from 2 to (count of argv)\n'
        '      set tid to item i of argv\n'
        '      set hits to (every track of pl whose persistent ID is tid)\n'
        '      set n to n + (count of hits)\n'
        '      delete (every track of pl whose persistent ID is tid)\n'
        '    end repeat\n'
        '  end tell\n'
        '  return n as text\n'
        'end run'
    )
    out = _run_music_script(script, [persistent_id, *track_ids],
                            "Music.app konnte die Tracks nicht entfernen", 60 + 2 * len(track_ids))
    try:
        return int(out.strip() or 0)
    except ValueError:
        return 0


def music_playlist_tracks(persistent_id: str) -> list[dict]:
    """
    Tracks einer Music.app-Playlist in ihrer Reihenfolge. Liefert je Track
    {id, name, artist, size, duration, path} -- 'path' ist leer, wenn Music
    keine lokale Datei fuehrt (Apple-Music-/Cloud-Track; auch ein eigener Track,
    der z. B. nach dem Hinzufuegen zu einer Playlist am iPhone nur noch als
    Cloud-Eintrag dasteht -- 'size'/'duration' ordnen ihn dann zu).

    Warum drei parallele Listen statt einer Schleife: 'location of every
    track' bricht mit Fehler -1728 fuer die GANZE Liste ab, sobald ein Track
    keine lokale Datei hat (an echtem Material bestaetigt: 116 Tracks, davon
    10 aus der Cloud). 'location of every file track' funktioniert, liefert
    aber nur die Datei-Tracks -- die Liste ist damit NICHT positionsgleich zu
    'every track'. Deshalb wird zusaetzlich die persistent ID beider Mengen
    geholt und in Python ueber sie verbunden: das erhaelt die Reihenfolge UND
    markiert die Tracks ohne lokale Datei, ohne ein Apple Event je Track
    (eine 728er-Playlist braucht so 1,6 s statt Minuten).

    Die Umwandlung des 'location'-Dateiobjekts in einen POSIX-Pfad passiert
    im selben tell-Block -- 'POSIX path of' auf einem Datei-Objekt ist eine
    reine AppleScript-Operation und laeuft dort ohne den -1728, der beim
    Lesen der Eigenschaft eines Cloud-Tracks entsteht.
    """
    script = (
        'on run argv\n'
        '  set pid to item 1 of argv\n'
        '  tell application "Music"\n'
        '    set pl to (first user playlist whose persistent ID is pid)\n'
        # Leere Playlist: 'every track of pl' liefert keine leere Liste, sondern
        # -1728 (an echtem Material, z.B. eine gerade in TrackTab angelegte Liste).
        # Dasselbe bei 'every file track' einer Liste nur aus Cloud-Tracks.
        '    if (count of tracks of pl) is 0 then return linefeed & "---" & linefeed\n'
        '    set allIDs to (get persistent ID of every track of pl)\n'
        '    set allNames to (get name of every track of pl)\n'
        '    set allArtists to (get artist of every track of pl)\n'
        # Groesse/Dauer auch fuer Cloud-Eintraege ohne Speicherort (dort ordnet
        # sie der Aufrufer der lokalen Datei zu, playlistsync.cloud_matcher()).
        '    set allSizes to {}\n'
        '    set allDurations to {}\n'
        '    try\n'
        '      set allSizes to (get size of every track of pl)\n'
        '    end try\n'
        '    try\n'
        '      set allDurations to (get duration of every track of pl)\n'
        '    end try\n'
        '    set fileIDs to {}\n'
        '    set fileLocs to {}\n'
        '    if (count of file tracks of pl) > 0 then\n'
        '      set fileIDs to (get persistent ID of every file track of pl)\n'
        '      set fileLocs to (get location of every file track of pl)\n'
        '    end if\n'
        '    set out to {}\n'
        '    repeat with i from 1 to (count of allIDs)\n'
        '      set sz to ""\n'
        '      set du to ""\n'
        '      try\n'
        '        set sz to ((item i of allSizes) as text)\n'
        '      end try\n'
        '      try\n'
        '        set du to ((item i of allDurations) as text)\n'
        '      end try\n'
        '      set end of out to ((item i of allIDs) & tab & (item i of allNames) '
        '& tab & (item i of allArtists) & tab & sz & tab & du)\n'
        '    end repeat\n'
        '    set out2 to {}\n'
        '    repeat with i from 1 to (count of fileIDs)\n'
        '      try\n'
        '        set end of out2 to ((item i of fileIDs) & tab & (POSIX path of (item i of fileLocs)))\n'
        '      end try\n'
        '    end repeat\n'
        '    set AppleScript\'s text item delimiters to linefeed\n'
        '    return (out as text) & linefeed & "---" & linefeed & (out2 as text)\n'
        '  end tell\n'
        'end run\n'
    )
    result = subprocess.run(["osascript", "-e", script, persistent_id],
                            capture_output=True, timeout=300)
    if result.returncode != 0:
        raise MediaToolMissing(
            result.stderr.decode("utf-8", "replace").strip()[:300]
            or "Music.app-Playlist konnte nicht gelesen werden")
    text = result.stdout.decode("utf-8", "replace")
    head, _, tail = text.partition("\n---\n")
    paths: dict[str, str] = {}
    for line in tail.splitlines():
        tid, _, path = line.partition("\t")
        if tid and path:
            paths[tid] = path
    tracks: list[dict] = []
    for line in head.splitlines():
        parts = line.split("\t")
        if not parts or not parts[0]:
            continue
        tid = parts[0]
        tracks.append({
            "id": tid,
            "name": parts[1] if len(parts) > 1 else "",
            "artist": parts[2] if len(parts) > 2 else "",
            "size": int(_as_number(parts[3])) if len(parts) > 3 else 0,
            "duration": _as_number(parts[4]) if len(parts) > 4 else 0.0,
            "path": paths.get(tid, ""),
        })
    return tracks


def _as_number(text: str) -> float:
    """Zahl aus AppleScripts Textform: Dezimalkomma je nach Systemsprache, grosse
    Werte als Gleitkomma ('8,400962E+6'). Unlesbares -> 0."""
    try:
        return float((text or "").strip().replace(",", "."))
    except ValueError:
        return 0.0


def track_artwork(items: list[tuple[str, str]]) -> dict[str, tuple[bytes, str] | None]:
    """
    Liest das in Music.app hinterlegte Artwork fuer eine Liste von
    (Pfad, Titel)-Paaren -- fuer Tracks (v.a. WAV/AIFF), bei denen Music.app
    das Cover nicht in der Datei selbst speichert, sondern nur intern
    zuordnet. Liefert je Pfad (Bilddaten, Mime) oder None (kein passender
    Track gefunden oder kein Artwork vorhanden).

    Matching in zwei Schritten, beide aus denselben Gruenden wie in
    add_to_music_library()/music_file_tracks() dokumentiert:
      1. Vorfilter ueber den Titel ('whose name is theTitle') -- ein
         Bulk-Filter auf 'location' waere hier NICHT sicher: er bricht mit
         Fehler -1728 fuer die GESAMTE Abfrage ab, sobald irgendein Track der
         Bibliothek keine lokale 'location' hat (an echtem Material
         bestaetigt, siehe add_to_music_library()). 'name' ist dagegen immer
         lesbar, ein Filter darauf also unproblematisch.
      2. Je Namens-Treffer 'location' einzeln mit 'try' lesen (derselbe
         Grund) UND ausserhalb von 'tell application "Music"' zu einem
         POSIX-Pfad koerzieren (sonst Fehler -1728 'POSIX path of location
         ... kann nicht gelesen werden' fuer JEDEN Track, nicht koerzierbar
         als Apple-Event) -- erst dieser exakte Pfadvergleich entscheidet,
         welcher der (moeglicherweise mehreren) Namens-Treffer gemeint ist.
         Kein Titel-Treffer oder keine passende 'location' -> Pfad wird
         uebersprungen, es wird nicht geraten.

    Bilddaten lassen sich nicht sauber ueber osascripts Text-Stdout
    zurueckgeben -- werden deshalb je Kandidat in eine eigene Datei in einem
    temporaeren Ordner geschrieben, das Manifest (Tab-getrennt: Index,
    Status, ggf. Format) kommt ueber Stdout zurueck.
    """
    if not items:
        return {}
    script = (
        'on run argv\n'
        '  set outDir to item 1 of argv\n'
        '  set n to ((count of argv) - 1) / 2\n'
        '  set results to {}\n'
        '  repeat with i from 1 to n\n'
        '    set thePath to item (2 + (i - 1) * 2) of argv\n'
        '    set theTitle to item (3 + (i - 1) * 2) of argv\n'
        '    set foundTrack to missing value\n'
        '    set candidates to {}\n'
        '    tell application "Music"\n'
        '      try\n'
        '        set candidates to (every track of library playlist 1 whose name is theTitle)\n'
        '      end try\n'
        '    end tell\n'
        '    repeat with c in candidates\n'
        '      if foundTrack is missing value then\n'
        '        set theLoc to missing value\n'
        '        tell application "Music"\n'
        '          try\n'
        '            set theLoc to location of c\n'
        '          end try\n'
        '        end tell\n'
        '        if theLoc is not missing value then\n'
        '          try\n'
        '            set locPath to POSIX path of theLoc\n'
        '            if locPath is thePath then set foundTrack to c\n'
        '          end try\n'
        '        end if\n'
        '      end if\n'
        '    end repeat\n'
        '    if foundTrack is missing value then\n'
        '      set end of results to ((i as text) & tab & "NOTFOUND")\n'
        '    else\n'
        '      set artCount to 0\n'
        '      tell application "Music"\n'
        '        try\n'
        '          set artCount to count of artworks of foundTrack\n'
        '        end try\n'
        '      end tell\n'
        '      if artCount is 0 then\n'
        '        set end of results to ((i as text) & tab & "NOARTWORK")\n'
        '      else\n'
        '        set gotData to false\n'
        '        set theFormat to ""\n'
        '        tell application "Music"\n'
        '          try\n'
        '            set theArt to artwork 1 of foundTrack\n'
        '            set theFormat to (format of theArt) as text\n'
        '            set theData to data of theArt\n'
        '            set gotData to true\n'
        '          end try\n'
        '        end tell\n'
        '        if gotData then\n'
        '          set outPath to outDir & "/" & i & ".bin"\n'
        '          set theFile to (open for access POSIX file outPath with write permission)\n'
        '          set eof theFile to 0\n'
        '          write theData to theFile\n'
        '          close access theFile\n'
        '          set end of results to ((i as text) & tab & "OK" & tab & theFormat)\n'
        '        else\n'
        '          set end of results to ((i as text) & tab & "NOARTWORK")\n'
        '        end if\n'
        '      end if\n'
        '    end if\n'
        '  end repeat\n'
        '  set AppleScript\'s text item delimiters to linefeed\n'
        '  return results as text\n'
        'end run'
    )
    out: dict[str, tuple[bytes, str] | None] = {}
    with tempfile.TemporaryDirectory() as out_dir:
        argv = [out_dir]
        for path, title in items:
            argv += [str(path), str(title)]
        result = subprocess.run(["osascript", "-e", script, *argv],
                                capture_output=True, timeout=30 + 5 * len(items))
        if result.returncode != 0:
            raise MediaToolMissing(
                result.stderr.decode("utf-8", "replace").strip()[:300]
                or "Music.app-Artwork konnte nicht gelesen werden")
        for line in result.stdout.decode("utf-8", "replace").splitlines():
            parts = line.split("\t")
            if not parts or not parts[0]:
                continue
            try:
                idx = int(parts[0]) - 1
            except ValueError:
                continue
            if idx < 0 or idx >= len(items):
                continue
            path = items[idx][0]
            if len(parts) < 2 or parts[1] != "OK":
                out[path] = None
                continue
            fmt = parts[2] if len(parts) > 2 else ""
            mime = "image/png" if "PNG" in fmt.upper() else "image/jpeg"
            bin_path = Path(out_dir) / f"{idx + 1}.bin"
            out[path] = (bin_path.read_bytes(), mime) if bin_path.is_file() else None
    return out


def _parse_set_result(stdout: bytes, moves: list | None, done: list | None = None) -> int:
    """Ausgabe der Setz-Skripte: erste Zeile die Zahl gesetzter Tracks, danach je
    Zeile "alter Pfad<TAB>neuer Pfad" fuer Dateien, die Music.app dabei umsortiert
    hat (Interpret/Album bestimmen den Ordner in seinem Medienordner). Zeilen
    "=Pfad" (nur der Schnellweg) nennen die gesetzten Tracks -> 'done'."""
    lines = stdout.decode("utf-8", "replace").split("\n")
    if done is not None:
        done.extend(line.rstrip("\r")[1:] for line in lines[1:] if line.startswith("="))
    if moves is not None:
        for line in lines[1:]:
            old, sep, new = line.rstrip("\r").partition("\t")
            if sep and old and new:
                moves.append((old, new))
    try:
        return int(lines[0].strip())
    except ValueError:
        return 0


def _set_tracks_field_by_old(items: list[tuple[str, str]], value: str, prop: str,
                             old_value: str, moves: list | None = None,
                             done: list | None = None) -> int:
    """
    Schneller Weg fuer _set_tracks_field(): EINE Abfrage "alle Tracks, deren
    <prop> noch der alte Wert ist" statt einer 'whose name is'-Abfrage ueber
    die ganze Bibliothek je Track (O(Bibliothek) mal Trackzahl -- bei grossen
    Bibliotheken der Hauptgrund fuer minutenlanges Warten nach dem Klick auf
    "Zusammenfuehren"). Pfad-Abgleich ueber 'location' bleibt, die Koerzierung
    nach POSIX path liegt ausserhalb des tell-Blocks (siehe
    add_to_music_library()). Liefert die Zahl gesetzter Tracks; 'done' (optional)
    bekommt deren Pfade, damit der Aufrufer die uebrigen nachziehen kann.
    """
    paths_text = "\n".join(p for p, _ in items)
    script = (
        'on run argv\n'
        '  set theValue to item 1 of argv\n'
        '  set theOld to item 2 of argv\n'
        '  set thePathsText to item 3 of argv\n'
        '  set AppleScript\'s text item delimiters to linefeed\n'
        '  set thePaths to text items of thePathsText\n'
        '  set AppleScript\'s text item delimiters to ""\n'
        '  set cands to {}\n'
        '  set locs to {}\n'
        '  tell application "Music"\n'
        '    try\n'
        f'      set cands to (every track of library playlist 1 whose {prop} is theOld)\n'
        f'      set locs to (location of every track of library playlist 1 whose {prop} is theOld)\n'
        '    end try\n'
        '  end tell\n'
        '  set matchedCount to 0\n'
        '  set moved to ""\n'
        '  repeat with i from 1 to (count of locs)\n'
        '    set locPath to ""\n'
        '    try\n'
        '      set locPath to POSIX path of (item i of locs)\n'
        '    end try\n'
        '    if locPath is in thePaths then\n'
        '      set newLoc to missing value\n'
        '      tell application "Music"\n'
        '        try\n'
        f'          set {prop} of (item i of cands) to theValue\n'
        '          set matchedCount to matchedCount + 1\n'
        '          set moved to moved & "=" & locPath & linefeed\n'
        '          set newLoc to location of (item i of cands)\n'
        '        end try\n'
        '      end tell\n'
        '      try\n'
        '        set newPath to POSIX path of newLoc\n'
        '        if newPath is not locPath then set moved to moved & locPath & tab & newPath & linefeed\n'
        '      end try\n'
        '    end if\n'
        '  end repeat\n'
        '  return (matchedCount as text) & linefeed & moved\n'
        'end run'
    )
    result = subprocess.run(
        ["osascript", "-e", script, str(value), str(old_value), paths_text],
        capture_output=True, timeout=120)
    if result.returncode != 0:
        return 0
    return _parse_set_result(result.stdout, moves, done)


def _set_tracks_field(items: list[tuple[str, str]], value: str, prop: str,
                      old_value: str | None = None, moves: list | None = None) -> int:
    """
    Setzt eine Music.app-Track-Eigenschaft (genre/album/artist) bereits
    importierter Tracks direkt -- gemeinsame Grundlage fuer
    set_tracks_genre()/set_tracks_album()/set_tracks_artist(), aufgerufen von
    server._rename_tag_value() fuer alle Pfade, die laut music_added bereits
    in der Bibliothek stehen. Titel-dann-Pfad-Matching (Titel als Vorfilter, 'name' ist immer lesbar,
    dann 'location' je Kandidat einzeln mit 'try'), aber fuer BELIEBIG VIELE
    Tracks in einem einzigen osascript-Aufruf statt eines Prozesses je Track
    (ein Umbenennen kann hunderte Tracks treffen) -- Pfade und Titel werden
    dafuer analog zum Rueckgabemuster von add_to_music_library() mit
    Zeilenumbruch verbunden uebergeben statt als einzelne argv-Eintraege.

    Tracks ohne Titel werden uebersprungen (kein Vorfilter moeglich -- ohne
    Titel sofort 0 statt Voll-Scan).

    Liefert die Gesamtzahl getroffener Tracks ueber alle Paare. moves (optional):
    Liste, an die (alter Pfad, neuer Pfad) der dabei von Music.app umsortierten
    Dateien angehaengt wird -- der Ort wird direkt nach dem Setzen gelesen, wie in
    music_update_tracks().
    """
    items = [(p, t) for p, t in items if t]
    if not items:
        return 0
    fast = 0
    if old_value:
        # Schnellweg zuerst. Was er nicht trifft (Music.app fuehrt den Wert
        # anders als die Datei), geht unten ueber den Titel-Abgleich -- auch
        # wenn er nur einen Teil getroffen hat, sonst blieben die uebrigen
        # Tracks in Music.app still auf dem alten Wert.
        done: list[str] = []
        fast = _set_tracks_field_by_old(items, value, prop, old_value, moves, done)
        if fast:
            def norm(p: str) -> str:
                return unicodedata.normalize("NFC", p).casefold()
            got = {norm(p) for p in done}
            items = [(p, t) for p, t in items if norm(p) not in got]
            if not items:
                return fast
    paths_text = "\n".join(p for p, _ in items)
    titles_text = "\n".join(t for _, t in items)
    script = (
        'on run argv\n'
        '  set theValue to item 1 of argv\n'
        '  set thePathsText to item 2 of argv\n'
        '  set theTitlesText to item 3 of argv\n'
        '  set AppleScript\'s text item delimiters to linefeed\n'
        '  set thePaths to text items of thePathsText\n'
        '  set theTitles to text items of theTitlesText\n'
        '  set AppleScript\'s text item delimiters to ""\n'
        '  set matchedCount to 0\n'
        '  set moved to ""\n'
        '  repeat with i from 1 to (count of thePaths)\n'
        '    set thePath to item i of thePaths\n'
        '    set theTitle to item i of theTitles\n'
        '    set candidates to {}\n'
        '    tell application "Music"\n'
        '      try\n'
        '        set candidates to (every track of library playlist 1 whose name is theTitle)\n'
        '      end try\n'
        '    end tell\n'
        '    repeat with c in candidates\n'
        '      set theLoc to missing value\n'
        '      tell application "Music"\n'
        '        try\n'
        '          set theLoc to location of c\n'
        '        end try\n'
        '      end tell\n'
        '      if theLoc is not missing value then\n'
        '        try\n'
        '          set locPath to POSIX path of theLoc\n'
        '          if locPath is thePath then\n'
        '            set newLoc to missing value\n'
        '            tell application "Music"\n'
        '              try\n'
        f'                set {prop} of c to theValue\n'
        '                set matchedCount to matchedCount + 1\n'
        '                set newLoc to location of c\n'
        '              end try\n'
        '            end tell\n'
        '            try\n'
        '              set newPath to POSIX path of newLoc\n'
        '              if newPath is not locPath then set moved to moved & locPath & tab & newPath & linefeed\n'
        '            end try\n'
        '          end if\n'
        '        end try\n'
        '      end if\n'
        '    end repeat\n'
        '  end repeat\n'
        '  return (matchedCount as text) & linefeed & moved\n'
        'end run'
    )
    result = subprocess.run(
        ["osascript", "-e", script, str(value), paths_text, titles_text],
        capture_output=True, timeout=120)
    if result.returncode != 0:
        raise MediaToolMissing(
            result.stderr.decode("utf-8", "replace").strip()[:300]
            or f"Music.app-{prop.capitalize()} konnte nicht gesetzt werden")
    return fast + _parse_set_result(result.stdout, moves)


def set_tracks_genre(items: list[tuple[str, str]], genre: str,
                      old: str | None = None, moves: list | None = None) -> int:
    return _set_tracks_field(items, genre, "genre", old, moves)


def set_tracks_album(items: list[tuple[str, str]], album: str,
                      old: str | None = None, moves: list | None = None) -> int:
    return _set_tracks_field(items, album, "album", old, moves)


def set_tracks_artist(items: list[tuple[str, str]], artist: str,
                      old: str | None = None, moves: list | None = None) -> int:
    return _set_tracks_field(items, artist, "artist", old, moves)


# Tag-Feld (wie /api/tags) -> (Music.app-Eigenschaft, Art). Tonart, Stimmung
# kennt Music.app hier nicht; das Cover laeuft als eigener Eintrag "cover" im
# selben Lauf (music_update_tracks()).
MUSIC_TAG_PROPS = {
    "title": ("name", "text"), "artist": ("artist", "text"), "album": ("album", "text"),
    "album_artist": ("album artist", "text"), "composer": ("composer", "text"),
    "genre": ("genre", "text"), "comment": ("comment", "text"),
    "year": ("year", "int"), "bpm": ("bpm", "int"),
    "track_no": ("track number", "int"), "track_total": ("track count", "int"),
    "compilation": ("compilation", "bool"),
}


def music_tag_values(fields: dict) -> dict:
    """Die Felder eines Tag-Speicherns, die nach Music.app gehen. BPM nur als
    ganze Zahl: Music.app fuehrt BPM ganzzahlig und schreibt sie beim Setzen
    in die Datei zurueck -- 127,5 wuerde dort zu 128."""
    out = {}
    for key, value in fields.items():
        if key not in MUSIC_TAG_PROPS:
            continue
        if key == "bpm" and value and float(value) != int(float(value)):
            continue
        out[key] = value
    return out


def music_find_tracks(items: list[dict], fallback=None) -> list[list[tuple[str, str]]]:
    """
    Sucht zu jedem Eintrag ({"path", "titles": [...]}) die Music.app-Tracks
    dieser Datei und liefert positionsgleich [(persistent ID, aktueller Pfad)].
    Titel-Vorfilter ('whose name is'), dann Pfadvergleich in Python.

    'fallback(pfad, (dev, inode) | None)' -> [(pid, pfad)] wird fuer Eintraege
    gerufen, die ueber den Titel nichts finden. Music.app fuehrt einen Track unter
    dem Namen, den es zuletzt aus der Datei gelesen hat; hat TrackTab den Titel
    geaendert, ohne dass Music.app es erfuhr (vor dem Tag-Abgleich, verlorener
    Lauf), lief die Titelsuche ins Leere. Der Track bekam dann nie die neuen Tags
    und wurde erst beim naechsten Aufruf irgendwann umsortiert -- an echter
    Bibliothek 12 Dateien, die einen Tag spaeter TrackTab und Rekordbox fehlten.
    server._music_index_fallback() sucht im Bibliotheks-Index ueber Pfad/Inode.

    Falle (an Testdatei bestaetigt): Liest man 'location' eines Tracks, dessen
    Datei sich seit dem letzten Lesen geaendert hat (TrackTab hat gerade die
    Tags geschrieben), liest Music.app die Tags neu aus der Datei, sortiert sie
    im Medienordner um und liefert schon den NEUEN Pfad. Ein reiner
    Pfadvergleich gegen den alten Pfad scheitert dann -- so meldete der
    Tag-Abgleich "nicht gefunden", obwohl Music.app die neuen Tags hatte, und
    die Datenbank blieb auf dem alten, nicht mehr vorhandenen Pfad stehen.
    Deshalb wird vorher die Inode jeder Datei gemerkt: Umsortieren ist ein
    Umbenennen auf demselben Volume, die Inode bleibt gleich.
    """
    if not items:
        return []
    inodes: list[int | None] = []
    devs: list[int | None] = []
    for it in items:
        try:
            st = os.stat(it["path"])
            inodes.append(st.st_ino)
            devs.append(st.st_dev)
        except OSError:
            inodes.append(None)
            devs.append(None)
    argv: list[str] = []
    for it in items:
        titles = [t for t in dict.fromkeys(it.get("titles") or []) if t]
        argv.append(str(len(titles)))
        argv.extend(titles)
    script = (
        'on run argv\n'
        '  set out to {}\n'
        '  set k to 1\n'
        '  repeat while k <= (count of argv)\n'
        '    set n to (item k of argv) as integer\n'
        '    set end of out to "#"\n'
        '    repeat with j from 1 to n\n'
        '      set tt to item (k + j) of argv\n'
        '      set cands to {}\n'
        '      tell application "Music"\n'
        '        try\n'
        '          set cands to (every track of library playlist 1 whose name is tt)\n'
        '        end try\n'
        '      end tell\n'
        '      repeat with c in cands\n'
        '        set theLoc to missing value\n'
        '        set thePid to ""\n'
        '        tell application "Music"\n'
        '          try\n'
        '            set thePid to persistent ID of c\n'
        '            set theLoc to location of c\n'
        '          end try\n'
        '        end tell\n'
        '        if theLoc is not missing value then\n'
        '          try\n'
        '            set end of out to thePid & tab & (POSIX path of theLoc)\n'
        '          end try\n'
        '        end if\n'
        '      end repeat\n'
        '    end repeat\n'
        '    set k to k + n + 1\n'
        '  end repeat\n'
        '  set AppleScript\'s text item delimiters to linefeed\n'
        '  return out as text\n'
        'end run'
    )
    result = subprocess.run(["osascript", "-e", script, *argv],
                            capture_output=True, timeout=60 + 3 * len(items))
    if result.returncode != 0:
        raise MediaToolMissing(
            result.stderr.decode("utf-8", "replace").strip()[:300]
            or "Music.app-Tracks konnten nicht gesucht werden")
    groups: list[list[tuple[str, str]]] = []
    for line in result.stdout.decode("utf-8", "replace").split("\n"):
        if line == "#":
            groups.append([])
        elif groups and "\t" in line:
            pid, _, path = line.partition("\t")
            groups[-1].append((pid, path))
    groups += [[] for _ in range(len(items) - len(groups))]
    found: list[list[tuple[str, str]]] = []
    for it, ino, cands in zip(items, inodes, groups):
        want = unicodedata.normalize("NFC", it["path"]).casefold()
        seen: dict[str, str] = {}
        for pid, path in cands:
            seen.setdefault(pid, path)
        hits = [(pid, path) for pid, path in seen.items()
                if unicodedata.normalize("NFC", path).casefold() == want]
        if not hits and ino is not None:
            for pid, path in seen.items():
                try:
                    if os.stat(path).st_ino == ino:
                        hits.append((pid, path))
                except OSError:
                    pass
        found.append(hits)
    if fallback is not None:
        for i, it in enumerate(items):
            if found[i]:
                continue
            key = (devs[i], inodes[i]) if inodes[i] is not None else None
            try:
                found[i] = list(fallback(it["path"], key) or [])
            except Exception as exc:                     # noqa: BLE001
                from . import errlog
                errlog.log("music-find-fallback", exc)
    return found


def music_update_tracks(items: list[dict],
                        pids_out: list | None = None, fallback=None) -> list[str | None]:
    """
    Setzt Tags bereits importierter Music.app-Tracks -- beliebig viele Tracks in
    ZWEI osascript-Aufrufen (Start von osascript + Music-Abfrage kostet je Aufruf
    spuerbar, ein Sammel-Speichern im Tags-Dialog schickt viele Tracks).

    items: [{"path", "titles": [alt, neu], "fields": {feld: wert}}], Felder
    wie MUSIC_TAG_PROPS. Erst music_find_tracks() (Titel + Pfad, bei von Music.app
    gerade umsortierten Dateien ueber die Inode), dann Setzen ueber die persistent
    ID. Liefert positionsgleich je Eintrag den Pfad, unter dem Music.app die Datei
    NACH dem Setzen fuehrt (Music.app sortiert ihren Medienordner nach Interpret/
    Album um, der Pfad kann sich also aendern), oder None = nicht gefunden.
    Eigenschaftsnamen stehen fest im Skript (nur aus MUSIC_TAG_PROPS), alle
    Werte kommen als argv -- nie in den Skripttext.

    Optional je Eintrag "cover": {"op": "set", "data", "mime"} oder {"op":
    "clear"} -- das Cover kommt so im selben Lauf mit (frueher
    set_track_artwork()/clear_track_artwork(), ein osascript je Datei und
    Speichern). Bewusst das Artwork des bestehenden Tracks setzen statt
    Entfernen + Neu-Hinzufuegen (Playlisten, Bewertung, Wiedergaben blieben
    sonst nicht erhalten). Die Bilddaten gehen immer erst per sips nach JPEG:
    AppleScripts 'read ... as picture' kennt nur wenige Bildklassen
    zuverlaessig (WebP/HEIC/GIF/TIFF fraglich), danach gibt es genau einen
    Weg ('as JPEG picture', ausserhalb des tell-Blocks gelesen). Scheitert die
    Umwandlung eines Bildes, faellt nur dessen Cover weg (errlog), der Rest
    des Laufs nicht.

    fallback: Rueckfall-Suche fuer ueber den Titel nicht gefundene Tracks, siehe
    music_find_tracks().

    pids_out (optional, Liste): wird positionsgleich mit den persistent IDs der
    gefundenen Music.app-Tracks gefuellt ([] = nicht gefunden) -- fuer die
    Nachkontrolle (server._MusicLateMoves), die spaeter per music_locations()
    nachfragt, wohin Music.app die Datei verschoben hat.
    """
    if not items:
        return []
    with tempfile.TemporaryDirectory() as tmp_dir:
        images = _cover_jpegs(items, Path(tmp_dir))
        return _music_update_tracks(items, images, pids_out, fallback)


def _cover_jpegs(items: list[dict], tmp: Path) -> dict[int, str]:
    """JPEG-Kopien der zu setzenden Cover fuer music_update_tracks(): {Index: Pfad}."""
    import mimetypes
    from . import errlog
    images: dict[int, str] = {}
    sips = shutil.which("sips") or "/usr/bin/sips"
    for i, it in enumerate(items):
        cover = it.get("cover") or {}
        if cover.get("op") != "set" or not cover.get("data"):
            continue
        ext = mimetypes.guess_extension(cover.get("mime") or "", strict=False) or ".img"
        src = tmp / f"src{i}{'.jpg' if ext == '.jpe' else ext}"
        src.write_bytes(cover["data"])
        dst = tmp / f"cover{i}.jpg"
        conv = subprocess.run([sips, "-s", "format", "jpeg", str(src), "--out", str(dst)],
                              capture_output=True, timeout=30)
        if conv.returncode != 0 or not dst.is_file():
            errlog.log("music-cover", MediaToolMissing(
                f"{it['path']}: " + (conv.stderr.decode("utf-8", "replace").strip()[:200]
                                     or "Cover konnte nicht fuer Music.app konvertiert werden")))
            continue
        images[i] = str(dst)
    return images


def _music_update_tracks(items: list[dict], images: dict[int, str],
                         pids_out: list | None = None, fallback=None) -> list[str | None]:
    found = music_find_tracks(items, fallback)
    if pids_out is not None:
        pids_out[:] = [[pid for pid, _ in hits] for hits in found]
    argv: list[str] = []
    blocks: list[str] = []

    def arg(value) -> int:
        argv.append(str(value))
        return len(argv)

    for idx, (it, hits) in enumerate(zip(items, found)):
        if not hits:
            blocks.append('  set out to out & "-" & linefeed\n')
            continue
        sets = []
        read_cover = ""
        for key, value in it["fields"].items():
            prop, kind = MUSIC_TAG_PROPS[key]
            if kind == "int":
                n = arg(int(float(value or 0)))
                expr = f"((item {n} of argv) as integer)"
            elif kind == "bool":
                n = arg(1 if value else 0)
                expr = f"((item {n} of argv) is \"1\")"
            else:
                n = arg(value or "")
                expr = f"(item {n} of argv)"
            sets.append(f'        try\n          set {prop} of m to {expr}\n        end try\n')
        cover_op = (it.get("cover") or {}).get("op")
        if cover_op == "set" and idx in images:
            n = arg(images[idx])
            # Lesen ausserhalb des tell-Blocks (Koerzierung, siehe add_to_music_library()).
            read_cover = (f'  set theData to missing value\n'
                          f'  try\n    set theData to (read (POSIX file (item {n} of argv)) as JPEG picture)\n'
                          f'  end try\n')
            sets.append('        if theData is not missing value then\n'
                        '          try\n            set data of artwork 1 of m to theData\n'
                        '          on error\n            try\n'
                        '              make new artwork at end of artworks of m with properties {data:theData}\n'
                        '            end try\n          end try\n        end if\n')
        elif cover_op == "clear":
            sets.append('        try\n          delete every artwork of m\n        end try\n')
        pids = [arg(pid) for pid, _ in hits]
        pid_list = "{" + ", ".join(f"item {n} of argv" for n in pids) + "}"
        blocks.append(
            read_cover +
            f'  set found to {{}}\n'
            f'  repeat with thePid in {pid_list}\n'
            '    tell application "Music"\n'
            '      try\n'
            '        set end of found to (first track of library playlist 1 whose persistent ID is (thePid as text))\n'
            '      end try\n'
            '    end tell\n'
            '  end repeat\n'
            '  if found is {} then\n'
            '    set out to out & "-" & linefeed\n'
            '  else\n'
            '    repeat with m in found\n'
            '      tell application "Music"\n'
            + "".join(sets) +
            '      end tell\n'
            '    end repeat\n'
            '    set newLoc to missing value\n'
            '    tell application "Music"\n'
            '      try\n'
            '        set newLoc to location of (item 1 of found)\n'
            '      end try\n'
            '    end tell\n'
            '    set newPath to ""\n'
            '    try\n'
            '      set newPath to POSIX path of newLoc\n'
            '    end try\n'
            '    set out to out & "+" & newPath & linefeed\n'
            '  end if\n')
    script = (
        'on run argv\n'
        '  set out to ""\n'
        + "".join(blocks) +
        '  return out\n'
        'end run'
    )
    result = subprocess.run(["osascript", "-e", script, *argv],
                            capture_output=True, timeout=60 + 3 * len(items))
    if result.returncode != 0:
        raise MediaToolMissing(
            result.stderr.decode("utf-8", "replace").strip()[:300]
            or "Music.app-Tags konnten nicht gesetzt werden")
    lines = result.stdout.decode("utf-8", "replace").split("\n")
    out: list[str | None] = []
    for i, (it, hits) in enumerate(zip(items, found)):
        line = lines[i] if i < len(lines) else "-"
        fallback = hits[0][1] if hits else it["path"]
        out.append(None if not line.startswith("+") else (line[1:] or fallback))
    return out


def music_locations(pids: list[str]) -> dict[str, str]:
    """
    Aktueller Dateipfad je persistent ID ({pid: pfad}, unbekannte/Cloud-Tracks
    fehlen) -- ein osascript fuer alle. Gebraucht von der Nachkontrolle nach
    einem Tag-Abgleich (server._MusicLateMoves): Music.app sortiert eine Datei
    nach dem Setzen der Tags oft erst Sekunden SPAETER um, das 'location' am
    Ende von music_update_tracks() nennt dann noch den alten Pfad.
    'location' wird im tell-Block gelesen, nach POSIX umgewandelt wird draussen
    (Koerzierung, siehe add_to_music_library()). Die IDs kommen als argv.
    """
    pids = [p for p in dict.fromkeys(pids) if p]
    if not pids:
        return {}
    script = (
        'on run argv\n'
        '  set out to {}\n'
        '  repeat with thePid in argv\n'
        '    set theLoc to missing value\n'
        '    tell application "Music"\n'
        '      try\n'
        '        set theLoc to location of (first track of library playlist 1 '
        'whose persistent ID is (thePid as text))\n'
        '      end try\n'
        '    end tell\n'
        '    set thePath to ""\n'
        '    if theLoc is not missing value then\n'
        '      try\n'
        '        set thePath to POSIX path of theLoc\n'
        '      end try\n'
        '    end if\n'
        '    set end of out to (thePid as text) & tab & thePath\n'
        '  end repeat\n'
        '  set AppleScript\'s text item delimiters to linefeed\n'
        '  return out as text\n'
        'end run'
    )
    result = subprocess.run(["osascript", "-e", script, *pids],
                            capture_output=True, timeout=30 + 2 * len(pids))
    if result.returncode != 0:
        raise MediaToolMissing(
            result.stderr.decode("utf-8", "replace").strip()[:300]
            or "Music.app-Pfade konnten nicht gelesen werden")
    out: dict[str, str] = {}
    for line in result.stdout.decode("utf-8", "replace").split("\n"):
        pid, _, path = line.partition("\t")
        if pid and path:
            out[pid] = unicodedata.normalize("NFC", path)
    return out


def _icns_of(app_path: str) -> Path | None:
    """Icon-Datei eines App-Bundles ueber dessen Info.plist finden."""
    resources = Path(app_path) / "Contents" / "Resources"
    plist = Path(app_path) / "Contents" / "Info.plist"
    name = ""
    if plist.is_file():
        out = subprocess.run(
            ["/usr/libexec/PlistBuddy", "-c", "Print :CFBundleIconFile", str(plist)],
            capture_output=True, timeout=15)
        name = out.stdout.decode("utf-8", "replace").strip()
    for candidate in ([resources / name, resources / f"{name}.icns"] if name else []):
        if candidate.is_file():
            return candidate
    icons = sorted(resources.glob("*.icns")) if resources.is_dir() else []
    return icons[0] if icons else None


def _trim_icon(png: bytes, size: int) -> bytes:
    """
    Transparenten Rand eines Symbols abschneiden und auf size x size bringen.

    Apples Symbole fuellen ihre Flaeche nur zu rund 78 %, Rekordbox und Mixed In
    Key ganz -- bei gleicher Anzeigegroesse wirkten sie deshalb unterschiedlich
    gross. Die Schwelle laesst den weichen Schatten der Apple-Symbole aussen vor.
    Ohne Pillow bleibt das Symbol, wie es ist.
    """
    try:
        from PIL import Image
    except ImportError:
        return png
    img = Image.open(io.BytesIO(png)).convert("RGBA")
    box = img.getchannel("A").point(lambda v: 255 if v > 128 else 0).getbbox()
    if not box:
        return png
    tile = img.crop(box)
    # Nicht quadratische Symbole mittig setzen statt verzerren
    tile.thumbnail((size, size), Image.Resampling.LANCZOS)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(tile, ((size - tile.width) // 2, (size - tile.height) // 2))
    buf = io.BytesIO()
    out.save(buf, "PNG")
    return buf.getvalue()


def app_icon_png(app_path: str, size: int = 64) -> bytes:
    """Icon eines Programms als PNG. Ergebnis wird zwischengespeichert."""
    key = f"{app_path}:{size}"
    if key in _ICON_CACHE:
        return _ICON_CACHE[key]

    icns = _icns_of(app_path)
    if icns is None:
        raise FileNotFoundError(f"Kein Symbol in {app_path}")

    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as fh:
        out_path = fh.name
    try:
        result = subprocess.run(
            # Groesser als noetig: _trim_icon() verkleinert erst nach dem Zuschnitt
            ["sips", "-s", "format", "png", "-Z", str(size * 4), str(icns),
             "--out", out_path],
            capture_output=True, timeout=30)
        if result.returncode != 0:
            raise RuntimeError("sips konnte das Symbol nicht umwandeln")
        data = _trim_icon(Path(out_path).read_bytes(), size)
    finally:
        try:
            os.unlink(out_path)
        except OSError:
            pass

    _ICON_CACHE[key] = data
    return data


# ── iTunes Store ──────────────────────────────────────────────────────────
# Zum Kaufen, nicht zum Streamen: itmss: oeffnet den Store in der Music-App.
# Ueber den Server aufgerufen statt als Link, damit der Browser nicht bei
# jedem Klick nachfragt, ob er das Schema oeffnen darf.

def itunes_lookup(query: str, country: str = "DE", limit: int = 8) -> dict | None:
    """
    Den Titel ueber Apples oeffentliche Such-API nachschlagen.

    Der Umweg lohnt sich: ein Such-Deeplink laesst die Music-App selbst suchen
    und landet unzuverlaessig, waehrend die direkte Adresse eines Titels
    zielsicher aufgeht. Nebenbei kommt der Kaufpreis mit.

    Gesendet wird nur der Suchtext (Artist und Titel), sonst nichts.
    """
    import json as _json
    import urllib.parse
    import urllib.request

    params = urllib.parse.urlencode({
        "term": query, "media": "music", "entity": "song",
        "country": country, "limit": limit,
    })
    req = urllib.request.Request(
        "https://itunes.apple.com/search?" + params,
        headers={"User-Agent": "MP3-Quality-Check/2.0"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = _json.loads(resp.read().decode("utf-8"))
    except Exception as exc:                                # noqa: BLE001
        errlog.quiet("media.itunes_lookup", exc)
        return None

    results = data.get("results") or []
    if not results:
        return None
    # Kaufbare Treffer zuerst — Album-only-Titel haben keinen Einzelpreis
    results.sort(key=lambda r: (r.get("trackPrice") is None,))
    return results[0]


def itunes_search_url(query: str) -> str:
    """Rueckfallebene: die Music-App selbst suchen lassen."""
    from urllib.parse import quote
    return ("itmss://itunes.apple.com/search?term=" + quote(query)
            + "&media=music&entity=song")


def open_itunes_store(query: str) -> dict:
    """
    Oeffnet den Titel im iTunes Store. Liefert zurueck, was gefunden wurde,
    damit die Oberflaeche Titel und Preis anzeigen kann.
    """
    hit = itunes_lookup(query)
    if hit and hit.get("trackViewUrl"):
        # Ohne app=itunes landet der Aufruf auf der Apple-Music-Seite des
        # Titels, von wo aus erst ein Knopf in den Store fuehrt. Der
        # Parameter ueberspringt diesen Zwischenschritt.
        target = hit["trackViewUrl"]
        if "app=itunes" not in target:
            target += ("&" if "?" in target else "?") + "app=itunes"
        url = target.replace("https://", "itmss://", 1)
        found = {
            "artist": hit.get("artistName", ""),
            "track": hit.get("trackName", ""),
            "price": hit.get("trackPrice"),
            "currency": hit.get("currency", ""),
            "web_url": hit.get("trackViewUrl", ""),
        }
    else:
        url = itunes_search_url(query)
        found = {"artist": "", "track": "", "price": None,
                 "currency": "", "web_url": ""}

    result = subprocess.run(["open", url], capture_output=True, timeout=30)
    if result.returncode != 0:
        raise RuntimeError(
            result.stderr.decode("utf-8", "replace").strip()[:200]
            or "Der iTunes Store konnte nicht geöffnet werden")
    # 'open' mit einem Schema startet die App nur im Hintergrund
    subprocess.run(["osascript", "-e", 'tell application "Music" to activate'],
                   capture_output=True, timeout=20)
    found["url"] = url
    found["matched"] = bool(hit)
    return found
