"""
Komplettes Backup in einen frei waehlbaren Ordner (auch externe Platte): TrackTab,
auf Wunsch Rekordbox und die Musikordner. Zugleich das Paket fuer den Umzug auf
einen anderen Mac (Einlesen: migrate.py).

    <Sicherungsordner>/TrackTab-Backup/<Name des Macs>/
      2026-12-26-1130/   TrackTab.zip  Rekordbox.zip  manifest.json
      Musik/             Kopie der Musikordner, eine fuer alle Staende
      Musik-Archiv/      ersetzte und geloeschte Dateien, 30 Tage
      musik.json         welcher Musikordner in welchem Unterordner liegt
      mac.json           Kennung des Macs, dem dieser Ordner gehoert

Kommt zu den lokalen Sicherungen (backup.py, backup/rekordbox/) dazu und ruehrt
sie nicht an.

Regelmaessige Backups laufen nach Plaenen (fullbackup_plans: Ordner, Umfang, Rhythmus,
Anzahl), jeder mit eigenem Ordner und eigenem Merkzettel. for_plan() legt die Werte eines
Plans als fullbackup_folder, fullbackup_keep usw. in cfg ab; alles ab run() kennt nur
diesen einen Plan. Ein einmaliges Backup (run_once()) entsteht immer neu in einem
eigenen Ordner "TrackTab-Backup einmalig <Zeit>" und beruehrt keinen Plan.

Regeln:
  - Ein Stand entsteht unter vorlaeufigem Namen, wird zurueckgelesen und erst dann
    umbenannt. Alte Staende verschwinden erst danach; ein unvollstaendiger Stand
    verdraengt nie einen vollstaendigen (_prune_sets()).
  - Immer nur ein Lauf, auch ueber Prozesse hinweg (App und Terminal, _run_lock()).
  - Der Sicherungsordner selbst wird nie angelegt: fehlt die Platte, entstuende
    sonst ein Ordner unter /Volumes auf der internen (target_status()).
  - Musikdateien werden nur gelesen. In der Kopie wird nichts ueberschrieben oder
    geloescht, sondern ins Archiv verschoben (_sync_music()).
  - Fehlen in der Quelle auf einmal viele Dateien, stoppt die Musiksicherung und
    fragt nach, statt die Kopie leer zu raeumen (db.mass_loss()).
"""
from __future__ import annotations

import calendar
import collections
import contextlib
import datetime
import errno
import fcntl
import hashlib
import json
import os
import platform
import plistlib
import re
import shutil
import sqlite3
import stat
import subprocess
import threading
import time
import uuid
import zipfile
from pathlib import Path

from . import __version__, activity
from . import audit_log
from . import backup as backup_mod
from . import config as cfgmod
from . import db as db_mod
from . import errlog
from . import media
from . import rblibrary
from . import rekordbox

FORMAT = 1
ROOT_NAME = "TrackTab-Backup"
MUSIC_DIR = "Musik"
ARCHIVE_DIR = "Musik-Archiv"
EXTRA_DIR = "_Rekordbox"               # Rekordbox-Tracks ausserhalb der Musikordner
MANIFEST = "manifest.json"
MUSIC_INDEX = "musik.json"
OWNER = "mac.json"                     # welchem Mac der Ordner gehoert
TRACKTAB_ZIP = "TrackTab.zip"
REKORDBOX_ZIP = "Rekordbox.zip"

ONCE_NAME = "TrackTab-Backup einmalig"
_UNFINISHED = " (unfertig)"
_INCOMPLETE = " (unvollständig)"
# weekday: 0 = Montag, -1 = egal; time: "HH:MM" = fruehestens ab dann, "" = egal.
PLAN_DEFAULTS = {"name": "", "folder": "", "interval": "weekly", "weekday": -1, "time": "", "keep": 3,
                 "rekordbox": True, "music": False, "training": False}
_PARTS = ("rekordbox", "music", "training")
ARCHIVE_DAYS = 30

_SET_NAME = re.compile(r"^\d{4}-\d{2}-\d{2}-\d{4}(-\d+)?$")
_TMP_PREFIX = ".unfertig-"
_PART_SUFFIX = ".tracktab-teil"
_SKIP_NAMES = {".DS_Store", ".localized", ".Spotlight-V100", ".Trashes", ".fseventsd"}
_RESERVE = 500 * 1024 * 1024           # so viel bleibt auf dem Ziel immer frei
_FAT_LIMIT = 4 * 1024 ** 3 - 1
_CHUNK = 1 << 20
_RETRY_S = 3600.0                      # nach einem Fehler (nicht: Platte fehlt); nach einem
                                       # Teil-Backup erst am naechsten Tag (_remember())


class BackupError(RuntimeError):
    """Fehler mit Kennung fuer die Oberflaeche (i18n: fullbackup.err_<code>)."""

    def __init__(self, code: str, message: str, **info) -> None:
        super().__init__(message)
        self.code, self.info = code, info


class Cancelled(Exception):
    pass


# ── Merkzettel (data/fullbackup.json) ─────────────────────────────────────

# Je Plan ein Eintrag unter "plans"; fuer den ganzen Mac gelten nur diese beiden.
_GLOBAL_STATE = ("machine_id", "once")
_STATE_LOCK = threading.RLock()


def _state_path(cfg: dict) -> Path:
    return cfgmod.resolve(cfg["db_path"]).parent / "fullbackup.json"


def _plan_key(cfg: dict) -> str:
    return str(cfg.get("fullbackup_plan") or "")


def _state_copy(cfg: dict) -> Path:
    """Zweite Fassung des Merkzettels. Ohne die Kennung darin faende TrackTab seinen
    Ordner auf der Platte nicht wieder und kopierte die ganze Musik noch einmal."""
    return _state_path(cfg).with_name("fullbackup.kopie.json")


def _read_state(cfg: dict) -> dict:
    for path in (_state_path(cfg), _state_copy(cfg)):
        try:
            data = json.loads(path.read_text("utf-8"))
            if not isinstance(data, dict):
                raise ValueError(f"{path.name}: kein Merkzettel")
        except (FileNotFoundError, NotADirectoryError):
            return {}                                    # noch kein Backup (oder bewusst geloescht)
        except (OSError, ValueError) as exc:
            errlog.quiet("fullbackup.load_state", exc)
            continue                                     # beschaedigt: die Kopie gilt
        if "plans" not in data:                          # vor den Plaenen: ein Ordner, ein Merkzettel
            old = {k: data.pop(k) for k in list(data) if k not in _GLOBAL_STATE}
            data["plans"] = {cfgmod.LEGACY_BACKUP_PLAN: old} if old else {}
        return data
    return {}


def _write_state(cfg: dict, data: dict) -> None:
    text = json.dumps(data, ensure_ascii=False)
    for path in (_state_path(cfg), _state_copy(cfg)):
        cfgmod.atomic_write_text(path, text)


def load_state(cfg: dict) -> dict:
    """Merkzettel des Plans in cfg (for_plan()), dazu die Werte aus _GLOBAL_STATE."""
    data = _read_state(cfg)
    return {**((data.get("plans") or {}).get(_plan_key(cfg)) or {}),
            **{k: data[k] for k in _GLOBAL_STATE if k in data}}


def update_state(cfg: dict, **values) -> dict:
    with _STATE_LOCK:
        data = _read_state(cfg)
        data.setdefault("plans", {})
        for key, value in values.items():
            goal = data if key in _GLOBAL_STATE else data["plans"].setdefault(_plan_key(cfg), {})
            goal[key] = value
        _write_state(cfg, data)
        return load_state(cfg)


def forget_plan(cfg: dict, plan_id: str) -> None:
    """Merkzettel eines geloeschten Plans. Seine Backups bleiben, wo sie sind."""
    with _STATE_LOCK:
        data = _read_state(cfg)
        if (data.get("plans") or {}).pop(plan_id, None) is not None:
            _write_state(cfg, data)


# ── Was nur im Browser liegt (Theme, Filter, Duplikat-Regeln) ─────────────

_BROWSER_DAYS = 14                     # so viele Nutzungstage je Browser zaehlen
_BROWSER_MAX = 8


def browser_path(cfg: dict) -> Path:
    """Je Browser ein Eintrag: {kennung: {"days", "ts", "items"}}; der Client schickt ihn."""
    return cfgmod.resolve(cfg["db_path"]).parent / "browser.json"


def _read_browsers(cfg: dict) -> dict:
    try:
        data = json.loads(browser_path(cfg).read_text("utf-8"))
        return {k: v for k, v in data.items() if isinstance(v, dict) and isinstance(v.get("items"), dict)}
    except (FileNotFoundError, NotADirectoryError):
        return {}
    except (OSError, ValueError, AttributeError) as exc:
        errlog.quiet("fullbackup.browsers", exc)
        return {}


def remember_browser(cfg: dict, browser: str, items: dict) -> None:
    with _STATE_LOCK:
        data = _read_browsers(cfg)
        days = set((data.get(browser) or {}).get("days") or []) | {time.strftime("%Y-%m-%d")}
        data[browser] = {"days": sorted(days)[-_BROWSER_DAYS:], "ts": time.time(), "items": items}
        for old in sorted(data, key=lambda k: data[k].get("ts") or 0)[:-_BROWSER_MAX]:
            del data[old]
        cfgmod.atomic_write_text(browser_path(cfg), json.dumps(data, ensure_ascii=False))


def browser_items(cfg: dict) -> dict:
    """Oberflaechen-Einstellungen fuers Backup: aus dem Browser, der in den letzten zwei
    Wochen an den meisten Tagen lief. Einmal kurz in Safari nachgesehen, verdraengt nicht
    den Stand der App; bei Gleichstand gilt der mit mehr Inhalt."""
    data = _read_browsers(cfg)
    since = time.strftime("%Y-%m-%d", time.localtime(time.time() - _BROWSER_DAYS * 86400))

    def rank(entry: dict) -> tuple:
        return (sum(day > since for day in entry.get("days") or []),
                sum(map(len, entry["items"].values())), entry.get("ts") or 0)
    return max(data.values(), key=rank)["items"] if data else {}


# ── Plaene ────────────────────────────────────────────────────────────────

def plans(cfg: dict) -> list[dict]:
    return [{**PLAN_DEFAULTS, **p} for p in cfg.get("fullbackup_plans") or []
            if isinstance(p, dict) and p.get("id")]


def for_plan(cfg: dict, plan: dict) -> dict:
    """cfg mit den Werten eines Plans (siehe Kopf der Datei)."""
    plan = {**PLAN_DEFAULTS, **plan}
    return {**cfg, "fullbackup_plan": plan["id"],
            **{f"fullbackup_{k}": plan[k] for k in PLAN_DEFAULTS if k != "name"}}


def plan_cfg(cfg: dict, plan_id: str) -> dict:
    plan = next((p for p in plans(cfg) if p["id"] == plan_id), None)
    if plan is None:
        raise BackupError("no_plan", "Diesen Backup-Plan gibt es nicht mehr.")
    return for_plan(cfg, plan)


def _for_once(cfg: dict, folder: str) -> dict:
    return {**cfg, "fullbackup_plan": "", "fullbackup_folder": folder}


# ── Ziel ──────────────────────────────────────────────────────────────────

def machine_name() -> str:
    try:
        name = subprocess.run(["scutil", "--get", "ComputerName"], capture_output=True,
                              timeout=5).stdout.decode("utf-8", "replace").strip()
    except (OSError, subprocess.SubprocessError):
        name = ""
    name = re.sub(r'[/:\\?*"<>|\x00-\x1f]', "-", name or platform.node() or "Mac").strip(" .")
    return name[:80] or "Mac"


def _mount_point(path: str) -> str:
    path = os.path.realpath(path)
    while not os.path.ismount(path):
        path = os.path.dirname(path)
    return path


def volume_info(path: str) -> dict:
    """{"uuid", "name", "fs"} des Laufwerks. Leere Werte, wo diskutil nichts weiss
    (Netzlaufwerk). Bewusst nicht fswatch.volume_uuid(): das ist die Kennung der
    FSEvents-Datenbank und aendert sich, wenn macOS diese neu anlegt."""
    mount = _mount_point(path)
    try:
        out = subprocess.run(["diskutil", "info", "-plist", mount],
                             capture_output=True, timeout=20)
        info = plistlib.loads(out.stdout) if out.returncode == 0 else {}
    except (OSError, subprocess.SubprocessError, plistlib.InvalidFileException, ValueError):
        info = {}
    return {"uuid": str(info.get("VolumeUUID") or info.get("DiskUUID") or ""),
            "name": str(info.get("VolumeName") or os.path.basename(mount)),
            "fs": str(info.get("FilesystemType") or "").lower()}


def _volume_of(folder: str) -> str:
    """Name des Laufwerks aus einem Pfad unter /Volumes, sonst ""."""
    parts = Path(folder).parts
    return parts[2] if len(parts) > 2 and parts[1] == "Volumes" else ""


def library_roots(cfg: dict) -> list[str]:
    return list(dict.fromkeys(
        os.path.expanduser(str(p)).rstrip("/") for p in cfg.get("library_paths") or [] if p))


def covered_roots(roots: list[str]) -> dict[str, tuple[str, str]]:
    """Musikordner, die _walk() schon in einem anderen eingestellten Ordner mitnimmt:
    {Ordner: (dieser andere, Unterpfad darin)}. Ueber einen verlinkten oder
    uebersprungenen Ordner kommt _walk() nicht hin, dann zaehlt er selbst."""
    out: dict[str, tuple[str, str]] = {}
    own: list[str] = []
    for root in sorted(roots, key=len):
        for other in own:
            if db_mod.path_norm_key(root) != db_mod.path_norm_key(other) and not _inside_fast(root, other):
                continue
            rel = Path(root).parts[len(Path(other).parts):]
            steps = [os.path.join(other, *rel[:n]) for n in range(1, len(rel) + 1)]
            try:
                same = os.path.samefile(root, os.path.join(other, *rel))
            except OSError:
                same = False
            if same and not any(p in _SKIP_NAMES for p in rel) and not any(os.path.islink(p) for p in steps):
                out[root] = (other, "/".join(rel))
                break
        else:
            own.append(root)
    return out


def _inside(path: str, base: str) -> bool:
    a, b = (db_mod.path_norm_key(os.path.realpath(p)) for p in (path, base))
    return a == b or a.startswith(b.rstrip("/") + "/")


def check_folder(cfg: dict, folder: str) -> None:
    """Darf dieser Ordner Sicherungsordner sein? BackupError, wenn nicht."""
    for root in library_roots(cfg):
        if _inside(folder, root) or _inside(root, folder):
            raise BackupError("in_library", "Der Sicherungsordner darf nicht im Musikordner liegen "
                              "und ihn nicht enthalten.")
    if _inside(folder, str(cfgmod.base_dir())):
        raise BackupError("in_library", "Der Sicherungsordner darf nicht im Datenordner von TrackTab liegen.")


def check_new_folder(cfg: dict, folder: str, plan_id: str | None = None, once: bool = False) -> None:
    """check_folder() fuer einen neu gewaehlten Ordner, dazu die Regeln zwischen Plaenen:
    nie in die Backups eines Plans (der naechste Abgleich raeumte dort auf), und je Ordner
    nur ein Plan, sonst teilten sich zwei die Musikkopie und duennten gemeinsam aus."""
    check_folder(cfg, folder)
    for plan in plans(cfg):
        base = os.path.expanduser(str(plan["folder"]))
        if not base:
            continue
        if _inside(folder, os.path.join(base, ROOT_NAME)):
            raise BackupError("in_backup", "Bitte einen Ordner außerhalb des Backups wählen.")
        if once or plan["id"] == plan_id or not (_inside(folder, base) and _inside(base, folder)):
            continue
        # Zwei Platten duerfen gleich heissen (abwechselnd angesteckt), dann entscheidet die Kennung.
        known = str((load_state(for_plan(cfg, plan)).get("volume") or {}).get("uuid") or "")
        here = volume_info(folder)["uuid"]
        if not known or not here or known == here:
            raise BackupError("plan_folder", f"In diesen Ordner sichert schon der Plan „{plan['name']}“.",
                              plan=plan["name"])


def target_status(cfg: dict, probe: bool = True) -> dict:
    """Ist der Sicherungsordner bereit? {"state", "folder", "volume", "free",
    "same_disk"}; state: unset | missing (Platte oder Ordner fehlt) | wrong_volume
    (andere Platte gleichen Namens) | denied (macOS laesst nicht zu) | readonly |
    in_library | ok. probe=False laesst den Schreibversuch aus."""
    folder = str(cfg.get("fullbackup_folder") or "").strip()
    out = {"state": "unset", "folder": folder, "volume": _volume_of(folder), "free": None,
           "same_disk": False}
    if not folder:
        return out
    folder = os.path.expanduser(folder)
    volume = _volume_of(folder)
    if (volume and not os.path.ismount(f"/Volumes/{volume}")
            and not os.path.islink(f"/Volumes/{volume}")) or not os.path.isdir(folder):
        _VOLUME_CACHE.pop(folder, None)
        return {**out, "state": "missing"}
    known = load_state(cfg).get("volume") or {}
    if known.get("folder") == folder and known.get("uuid"):
        now = _cached_volume(folder)
        if now["uuid"] and now["uuid"] != known["uuid"]:
            return {**out, "state": "wrong_volume"}
    try:
        check_folder(cfg, folder)
    except BackupError:
        return {**out, "state": "in_library"}
    try:
        out["free"] = shutil.disk_usage(folder).free
        dev = os.stat(folder).st_dev
        out["same_disk"] = any(os.path.isdir(r) and os.stat(r).st_dev == dev
                               for r in library_roots(cfg))
        if probe:
            test = Path(folder) / f".tracktab-test-{os.getpid()}"
            test.write_bytes(b"x")
            test.unlink()
    except OSError as exc:
        state = {errno.EROFS: "readonly", errno.EACCES: "denied", errno.EPERM: "denied",
                 errno.ENOSPC: "ok"}.get(exc.errno, "missing")
        return {**out, "state": state}
    return {**out, "state": "ok"}


_VOLUME_CACHE: dict[str, tuple[int, dict]] = {}


def _cached_volume(folder: str) -> dict:
    """volume_info(), nur neu gefragt, wenn dort ein anderes Geraet haengt."""
    try:
        dev = os.stat(folder).st_dev
    except OSError:
        return {"uuid": "", "name": "", "fs": ""}
    hit = _VOLUME_CACHE.get(folder)
    if hit is None or hit[0] != dev:
        hit = (dev, volume_info(folder))
        _VOLUME_CACHE[folder] = hit
    return hit[1]


def remember_folder(cfg: dict, folder: str) -> dict:
    """Neu gewaehlter Ordner: Kennung des Laufwerks festhalten. Als letztes Backup zaehlt
    ab jetzt, was dort liegt, sonst wartete der Zeitplan auf der neuen Platte weiter ab dem
    Backup auf der alten. cfg nennt schon den neuen Ordner."""
    _VOLUME_CACHE.pop(folder, None)
    try:
        last = _last_complete(machine_dir(cfg))
    except BackupError:                      # der Plan zeigt den Grund selbst (plan_status())
        last = {"last_ok": None, "last_name": None}
    return update_state(cfg, volume={"folder": folder, **volume_info(folder)},
                        last_error=None, retry_at=0, **last)


_MESSAGES = {
    "unset": "Es ist kein Sicherungsordner gewählt.",
    "wrong_volume": "Unter diesem Namen ist eine andere Platte angeschlossen als beim letzten Backup.",
    "denied": "macOS lässt TrackTab nicht in den Sicherungsordner schreiben "
              "(Systemeinstellungen → Datenschutz & Sicherheit → Dateien und Ordner).",
    "readonly": "Das Laufwerk ist nur lesbar.",
    "in_library": "Der Sicherungsordner darf nicht im Musikordner liegen.",
}


def _require_target(cfg: dict) -> Path:
    # Kennung frisch lesen: macOS vergibt Geraetenummern nach dem Abziehen neu.
    _VOLUME_CACHE.pop(os.path.expanduser(str(cfg.get("fullbackup_folder") or "").strip()), None)
    status = target_status(cfg)
    if status["state"] != "ok":
        text = _MESSAGES.get(status["state"]) or (
            f"„{status['volume']}“ ist nicht angeschlossen." if status["volume"]
            else f"Der Sicherungsordner ist nicht da: {status['folder']}")
        raise BackupError(status["state"], text, volume=status["volume"], folder=status["folder"])
    return Path(os.path.expanduser(status["folder"]))


def machine_dir(cfg: dict, create: bool = False) -> Path:
    """Ordner dieses Macs unter TrackTab-Backup/. Erkannt wird er an der Kennung in
    mac.json, nicht am Namen: ein neuer Mac heisst nach dem Umzug oft wie der alte und
    wuerde sonst dessen Staende ausduennen. Fremder Ordner gleichen Namens -> "Name-2".
    Ist eine Kennung nicht lesbar und der eigene Ordner sonst nicht zu finden, wird nicht
    geraten (BackupError "owner"): ein neuer Ordner hiesse, die ganze Musik neu zu kopieren."""
    root = Path(os.path.expanduser(str(cfg.get("fullbackup_folder") or ""))) / ROOT_NAME
    own = str(load_state(cfg).get("machine_id") or "")
    if own and root.is_dir():
        unreadable = None
        for folder in sorted(root.iterdir()):
            if not folder.is_dir():
                continue
            try:
                if _read_owner(folder) == own:
                    return folder
            except (OSError, ValueError, AttributeError) as exc:
                errlog.quiet("fullbackup.machine_dir", exc)
                unreadable = unreadable or folder
        if unreadable:
            raise BackupError("owner", f"Im Backup-Ordner „{unreadable.name}“ lässt sich die Datei {OWNER} "
                              "nicht lesen. Damit nicht alles neu kopiert wird, pausiert das Backup.",
                              folder=str(unreadable))
    name = machine_name()
    folder, n = root / name, 1
    while folder.exists():
        n += 1
        folder = root / f"{name}-{n}"
    if create:
        folder.mkdir(parents=True)
        _mark_owner(cfg, folder)
    return folder


def _read_owner(folder: Path) -> str | None:
    """Kennung aus mac.json, None ohne die Datei. Wirft, wenn sie da, aber nicht lesbar ist."""
    try:
        return str(json.loads((folder / OWNER).read_text("utf-8")).get("id") or "")
    except FileNotFoundError:
        return None


def owner_of(folder: Path) -> str | None:
    """Kennung des Macs, dem dieser Backup-Ordner gehoert (mac.json), None = unbekannt."""
    try:
        return _read_owner(folder)
    except (OSError, ValueError, AttributeError) as exc:
        errlog.quiet("fullbackup.owner_of", exc)
        return None


def _machine_id(cfg: dict) -> str:
    own = str(load_state(cfg).get("machine_id") or "")
    if not own:
        own = uuid.uuid4().hex
        update_state(cfg, machine_id=own)
    return own


def _mark_owner(cfg: dict, folder: Path) -> None:
    cfgmod.atomic_write_text(folder / OWNER, json.dumps(
        {"id": _machine_id(cfg), "name": machine_name()}, ensure_ascii=False))


# ── ZIP-Dateien ───────────────────────────────────────────────────────────

def _uncached(fh) -> None:
    """Am Zwischenspeicher von macOS vorbei: das Zuruecklesen soll die Platte pruefen, nicht
    den Speicher, in dem das eben Geschriebene noch steht. Manche Laufwerke koennen es nicht."""
    try:
        fcntl.fcntl(fh, fcntl.F_NOCACHE, 1)
    except OSError:
        pass


class _Unreadable(OSError):
    """Die Quelldatei liess sich nicht lesen. Fehler beim Schreiben ins ZIP sind das nicht."""


def _unreadable(exc: OSError, path: Path) -> _Unreadable:
    return _Unreadable(exc.errno, exc.strerror or str(exc), str(path))


class _Zip:
    """ZIP schreiben, abbrechbar auch mitten in einer grossen Datei."""

    def __init__(self, path: Path, tick, cancelled) -> None:
        self.path, self.tick, self.cancelled = path, tick, cancelled
        self.failed: list[OSError] = []                 # was tree() nicht lesen konnte
        self.raw = open(path, "w+b", buffering=_CHUNK)
        _uncached(self.raw)
        self.zip = zipfile.ZipFile(self.raw, "w", zipfile.ZIP_DEFLATED, allowZip64=True,
                                   compresslevel=1, strict_timestamps=False)

    def file(self, src: Path, name: str) -> bool:
        """False, wenn die Datei inzwischen weg ist (Rekordbox raeumt im Betrieb auf)."""
        try:
            info = zipfile.ZipInfo.from_file(src, name, strict_timestamps=False)
            fh = open(src, "rb")
        except FileNotFoundError:
            return False
        except OSError as exc:
            raise _unreadable(exc, src) from exc
        info.compress_type = zipfile.ZIP_DEFLATED
        try:
            with fh, self.zip.open(info, "w", force_zip64=info.file_size > 1 << 30) as out:
                while True:
                    try:
                        chunk = fh.read(_CHUNK)
                    except OSError as exc:
                        raise _unreadable(exc, src) from exc
                    if not chunk:
                        break
                    if self.cancelled():
                        raise Cancelled
                    out.write(chunk)
                    self.tick(len(chunk))
        except _Unreadable:
            # Halb gelesen: der Eintrag darf nicht als ganze Datei im ZIP stehen.
            self.zip.filelist.remove(info)
            self.zip.NameToInfo.pop(info.filename, None)
            raise
        return True

    def add(self, src: Path, name: str) -> bool:
        """Wie file(), aber eine nicht lesbare Datei macht den Teil nur unvollstaendig."""
        try:
            return self.file(src, name)
        except _Unreadable as exc:
            self.failed.append(exc)
            return False

    def tree(self, base: Path, prefix: str) -> int:
        count = 0
        errors: list[OSError] = []
        for path in _walk(base, errors):
            count += self.add(path, f"{prefix}/{path.relative_to(base).as_posix()}")
        # Unterwegs verschwunden (Rekordbox raeumt auf) ist kein Lesefehler.
        self.failed += [e for e in errors if not isinstance(e, FileNotFoundError)]
        return count

    def problems(self) -> dict:
        """Felder fuer den Teil im Manifest: ein Ordner, der fehlt, macht ihn unvollstaendig."""
        if not self.failed:
            return {}
        failed = [{"path": str(e.filename or ""), "error": str(e)} for e in self.failed]
        return {"ok": False, "code": "files", "failed": failed[:200],
                "error": f"{len(failed)} Ordner oder Dateien ließen sich nicht lesen: {failed[0]['path']}"}

    def text(self, name: str, content: str) -> None:
        self.zip.writestr(name, content)

    def close(self) -> None:
        try:
            self.zip.close()
        finally:
            self.raw.close()


def _walk(base: Path, errors: list | None = None):
    """Alle Dateien unter base ohne Systemdateien. Wie scanner.iter_files(): verlinkte
    Dateien zaehlen (kopiert wird ihr Inhalt), verlinkten Ordnern wird nicht gefolgt.
    errors sammelt OSError zu allem, was da ist, sich aber nicht lesen laesst."""
    failed = errors.append if errors is not None else None
    for folder, dirs, files in os.walk(base, onerror=failed):
        dirs[:] = sorted(d for d in dirs if d not in _SKIP_NAMES)
        for name in sorted(files):
            if name in _SKIP_NAMES or name.startswith("._"):
                continue
            path = Path(folder) / name
            try:
                if stat.S_ISREG(path.stat().st_mode):
                    yield path
            except FileNotFoundError:
                pass                                    # Verweis ins Leere, gerade geloescht
            except OSError as exc:
                if failed:
                    failed(exc)


def _digest(path: Path, cancelled=lambda: False) -> str:
    sha = hashlib.sha256()
    with open(path, "rb") as fh:
        _uncached(fh)
        while chunk := fh.read(_CHUNK):
            if cancelled():
                raise Cancelled
            sha.update(chunk)
    return sha.hexdigest()


def _check_zip(path: Path, cancelled=lambda: False) -> int:
    """Liest jede Datei im ZIP zurueck (Pruefsumme je Datei). Liefert die Anzahl."""
    with open(path, "rb") as raw, zipfile.ZipFile(raw) as zf:
        _uncached(raw)
        for info in zf.infolist():
            with zf.open(info) as fh:
                while fh.read(_CHUNK):
                    if cancelled():
                        raise Cancelled
        return len(zf.infolist())


# ── Die Teile ─────────────────────────────────────────────────────────────

def _tracktab_zip(cfg: dict, work: Path, tick, cancelled, training: bool) -> dict:
    base = cfgmod.base_dir()
    dump = work / "quality.db"
    backup_mod._vacuum_into(cfgmod.resolve(cfg["db_path"]), dump)
    conn = sqlite3.connect(str(dump))
    try:
        def count(sql: str) -> int:
            try:
                return int(conn.execute(sql).fetchone()[0])
            except sqlite3.Error:
                return 0
        info = {"files": count("SELECT COUNT(*) FROM files"),
                "playlists": count("SELECT COUNT(*) FROM playlists"),
                "pending": sum(count(f"SELECT COUNT(*) FROM {t}") for t in (
                    "rekordbox_pending", "rekordbox_replace_pending",
                    "rekordbox_stem_pending", "rekordbox_remove_pending"))}
    finally:
        conn.close()
    out = _Zip(work / TRACKTAB_ZIP, tick, cancelled)
    try:
        out.file(dump, "quality.db")
        for path, name in ((cfgmod.local_config_path(), "config.local.yaml"),
                           (cfgmod.resolve(cfg["stats_path"]), "stats.json")):
            if path.is_file():
                out.add(path, name)
        items = browser_items(cfg)
        if items:
            out.text("browser.json", json.dumps(items, ensure_ascii=False))
        trees = [(audit_log.log_dir(cfg), "logs"), (base / "favicons", "favicons"),
                 (base / "models" / "autocue-library", "models/autocue-library")]
        if training:
            trees.append((base / "autocue-training", "autocue-training"))
        for folder, name in trees:
            if folder.is_dir():
                out.tree(folder, name)
    finally:
        out.close()
        dump.unlink(missing_ok=True)
    return {**info, **out.problems()}


def _rekordbox_zip(work: Path, tick, cancelled) -> tuple[dict, dict]:
    """Liefert (Angaben fuers Manifest, read_library()-Stand)."""
    dump = work / "master.db"
    source = rblibrary.library_dir()
    rblibrary.export_master(dump)
    lib = rblibrary.read_library(dump)
    out = _Zip(work / REKORDBOX_ZIP, tick, cancelled)
    try:
        out.file(dump, "master.db")
        out.text("playlists.json", json.dumps(rblibrary.playlist_export(lib), ensure_ascii=False))
        extra = source / "masterPlaylists6.xml"
        if extra.is_file():
            out.add(extra, extra.name)
        if (source / "share").is_dir():
            out.tree(source / "share", "share")
    finally:
        out.close()
        dump.unlink(missing_ok=True)
    return {"counts": lib["counts"], **out.problems()}, lib


# ── Musik ─────────────────────────────────────────────────────────────────

def inner_name(name) -> bool:
    """Ist das ein Unterordner, der nicht aus seinem Ordner herausfuehrt? Die Namen in
    musik.json und manifest.json sind nur Text von der Sicherungsplatte."""
    return isinstance(name, str) and "\0" not in name and \
        all(part not in ("", ".", "..") for part in name.split("/"))


def load_music_index(machine: Path) -> dict:
    """musik.json; Unterordner, die aus der Musikkopie herauszeigen, fallen weg."""
    try:
        data = json.loads((machine / MUSIC_INDEX).read_text("utf-8"))
        if not isinstance(data, dict):
            return {}
        if "roots" in data:
            roots = data["roots"] if isinstance(data["roots"], dict) else {}
            data["roots"] = {root: name for root, name in roots.items() if inner_name(name)}
            if len(data["roots"]) != len(roots):
                errlog.quiet("fullbackup.load_music_index", ValueError(f"ungültiger Ordner in {machine / MUSIC_INDEX}"))
        return data
    except (FileNotFoundError, NotADirectoryError):
        return {}
    except (OSError, ValueError) as exc:
        errlog.quiet("fullbackup.load_music_index", exc)
        return {}


def _music_dirs(roots: list[str], known: dict[str, str]) -> dict[str, str]:
    """Unterordner je Musikordner: der alte bleibt, sonst Ordnername, bei Gleichstand -2.
    Liegt er in einem anderen Musikordner, zeigt er in dessen Kopie ("Music/Techno")."""
    covered = covered_roots(roots)
    out = {r: known[r] for r in roots if r in known and r not in covered}
    taken = {v.casefold() for v in known.values()} | {EXTRA_DIR.casefold()}
    for root in roots:
        if root in out or root in covered:
            continue
        name = base = os.path.basename(root) or "Musik"
        n = 1
        while name.casefold() in taken:
            n += 1
            name = f"{base}-{n}"
        taken.add(name.casefold())
        out[root] = name
    for root, (other, rel) in covered.items():
        out[root] = f"{out[other]}/{rel}".rstrip("/")
    return out


def _move_copies(machine: Path, index: dict, dirs: dict[str, str]) -> dict:
    """Kommt ein uebergeordneter Musikordner dazu, liegt die Kopie des inneren an anderer
    Stelle ("Techno" -> "Music/Techno"). Die vorhandene dorthin umbenennen, statt alles neu
    zu kopieren und die alte liegen zu lassen. Liefert den Index mit den neuen Orten."""
    target, known = machine / MUSIC_DIR, dict(index.get("roots") or {})
    for root, old in sorted(known.items(), key=lambda item: len(item[0])):
        new = dirs.get(root)
        if new is None:                                 # nicht mehr eingestellt, aber jetzt im aeusseren
            inside = covered_roots([*dirs, root]).get(root)
            new = f"{dirs[inside[0]]}/{inside[1]}".rstrip("/") if inside else old
        if new == old:
            continue
        if (target / old).is_dir():
            if (target / new).exists():
                continue
            (target / new).parent.mkdir(parents=True, exist_ok=True)
            os.replace(target / old, target / new)
        known[root] = new
    if known == (index.get("roots") or {}):
        return index
    index = {**index, "format": FORMAT, "roots": known}
    # Sofort festhalten: bricht der Lauf danach ab, stimmt der Index trotzdem.
    cfgmod.atomic_write_text(machine / MUSIC_INDEX, json.dumps(index, ensure_ascii=False, indent=1))
    return index


def _require_inside(cfg: dict, machine: Path, names) -> None:
    """Die Musikkopie muss im Sicherungsordner liegen. Ist einer ihrer Ordner ein Verweis
    nach draussen, raeumte der Abgleich dort auf."""
    base = os.path.expanduser(str(cfg["fullbackup_folder"]))
    for path in (machine / ARCHIVE_DIR, *(machine / MUSIC_DIR / name for name in names)):
        if not _inside(str(path), base):
            raise BackupError("outside", f"„{path}“ verweist auf einen Ordner außerhalb des Backups. "
                              "Bitte den Verweis entfernen.", folder=str(path))


def _twin_name(rel: Path, taken) -> Path:
    """Freier Name fuer eine Datei, die sich von einer anderen nur in Gross-/Kleinschreibung
    unterscheidet: das Ziel kann beide sonst nicht nebeneinander ablegen."""
    n = 2
    while db_mod.path_norm_key((new := rel.with_name(f"{rel.stem} ({n}){rel.suffix}")).as_posix()) in taken:
        n += 1
    return new


def _listing(base: Path, copy: bool = False,
             errors: list | None = None) -> dict[str, tuple[Path, int, float, Path]]:
    """{Schluessel: (Pfad, Groesse, mtime, Unterpfad im Backup)}. copy=True nur fuer die Musikkopie im Backup:
    raeumt halbe Dateien eines abgebrochenen Laufs weg. errors siehe _walk()."""
    out: dict[str, tuple[Path, int, float, Path]] = {}
    twins = []
    for path in _walk(base, errors):
        if copy and path.name.endswith(_PART_SUFFIX):
            path.unlink(missing_ok=True)
            continue
        try:
            st = path.stat()
        except FileNotFoundError:
            continue
        except OSError as exc:
            if errors is not None:
                errors.append(exc)
            continue
        rel = path.relative_to(base)
        entry = (path, st.st_size, st.st_mtime, rel)
        if db_mod.path_norm_key(rel.as_posix()) in out:
            twins.append(entry)
        else:
            out[db_mod.path_norm_key(rel.as_posix())] = entry
    for path, size, mtime, rel in twins:
        rel = _twin_name(rel, out)
        out[db_mod.path_norm_key(rel.as_posix())] = (path, size, mtime, rel)
    return out


def _unchanged(src: tuple, dst: tuple | None) -> bool:
    # exFAT und FAT runden die Zeit auf 2 s; volle Stunden Abstand macht FAT bei Sommerzeit.
    if dst is None or src[1] != dst[1]:
        return False
    gap = abs(src[2] - dst[2])
    return gap <= 2.0 or abs(gap - 3600) <= 2.0


def _to_archive(machine: Path, path: Path) -> None:
    day = machine / ARCHIVE_DIR / time.strftime("%Y-%m-%d")
    goal = day / path.relative_to(machine / MUSIC_DIR)
    goal.parent.mkdir(parents=True, exist_ok=True)
    n = 1
    while goal.exists():
        n += 1
        goal = goal.with_name(f"{path.stem}-{n}{path.suffix}")
    os.replace(path, goal)


def _copy(src: Path, dst: Path, make_room=None) -> None:
    """Kopie unter vorlaeufigem Namen, Groesse geprueft, dann an ihren Platz.
    make_room() raeumt den bisherigen Stand weg, erst wenn die neue Kopie fertig ist."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    # Fester kurzer Name: der eigene samt Endung kann die 255 Bytes je Name ueberschreiten.
    tmp = dst.with_name(f".{hashlib.sha1(dst.name.encode('utf-8', 'surrogateescape')).hexdigest()[:20]}{_PART_SUFFIX}")
    try:
        for _attempt in range(3):
            before = src.stat()
            shutil.copyfile(src, tmp)
            after = src.stat()
            # Waehrend des Kopierens geaendert (Tags geschrieben): noch einmal.
            if (before.st_size, before.st_mtime) == (after.st_size, after.st_mtime) \
                    and tmp.stat().st_size == after.st_size:
                break
        else:
            raise OSError(errno.EAGAIN, "Datei ändert sich laufend", str(src))
        os.utime(tmp, (after.st_atime, after.st_mtime))
        if make_room:
            make_room()
        os.replace(tmp, dst)
    finally:
        tmp.unlink(missing_ok=True)


def _target_alive(folder: Path) -> bool:
    try:
        test = folder / f".tracktab-test-{os.getpid()}"
        test.write_bytes(b"x")
        test.unlink()
        return True
    except OSError:
        return False


def _sync_music(cfg: dict, machine: Path, lib: dict | None, fs: str, progress, cancelled,
                allow_missing: bool) -> dict:
    """Musikordner nach Musik/ spiegeln: nur Neues und Geaendertes kopieren."""
    roots = library_roots(cfg)
    index = load_music_index(machine)
    dirs = _music_dirs(roots, index.get("roots") or {})
    covered = covered_roots(roots)
    target = machine / MUSIC_DIR
    progress("music_list", 0, 0)

    dead = [r for r in roots if not os.path.isdir(r)]
    if dead:
        raise BackupError("source_missing", f"Musikordner nicht erreichbar: {', '.join(dead)}",
                          folders=dead)
    _require_inside(cfg, machine, {*(index.get("roots") or {}).values(), *dirs.values(), EXTRA_DIR})
    index = _move_copies(machine, index, dirs)
    todo: list[tuple[Path, Path, int, Path | None]] = []
    gone: list[Path] = []
    # dirs: {Unterordner: [Dateien, Bytes]}, damit verify() nur zaehlt, was zu diesem Stand gehoert.
    stats = {"files": 0, "bytes": 0, "copied": 0, "archived": 0, "failed": [], "dirs": {}}

    def plan(source: dict, name: str, unread: set[str]) -> None:
        """unread: Schluessel von Dateien und Ordnern, die da sind oder sein koennten, sich
        aber nicht lesen lassen. Ihre Kopien bleiben liegen."""
        base = target / name
        there = _listing(base, copy=True) if base.is_dir() else {}
        lost = [there[k][0] for k in there if k not in source and
                not any(u in ("", k) or k.startswith(u + "/") for u in unread)]
        # Auch was nur liegen bleibt (Platte nicht da), gehoert zu diesem Stand.
        dropped = set(lost)
        sizes = [src[1] for src in source.values()]
        sizes += [there[k][1] for k in there.keys() - source.keys() if there[k][0] not in dropped]
        stats["dirs"][name] = [len(sizes), sum(sizes)]
        if db_mod.mass_loss(len(lost), len(there)) and not allow_missing:
            raise BackupError("mass_missing", f"In der Quelle fehlen {len(lost)} von {len(there)} "
                              "Dateien, die im Backup liegen.", missing=len(lost), total=len(there))
        gone.extend(lost)
        for key, src in source.items():
            if cancelled():
                raise Cancelled
            stats["files"] += 1
            stats["bytes"] += src[1]
            dst = there.get(key)
            if not _unchanged(src, dst):
                goal = dst[0] if dst else base / src[3]
                todo.append((src[0], goal, src[1], dst[0] if dst else None))

    for root in roots:
        if root in covered:
            continue                                    # steckt in der Kopie des aeusseren
        errors: list[OSError] = []
        found = _listing(Path(root), errors=errors)
        unread = set()
        for exc in errors:
            path = str(exc.filename or root)
            unread.add(db_mod.path_norm_key(os.path.relpath(path, root)) if path != root else "")
            stats["failed"].append({"path": path, "error": str(exc)})
        plan(found, dirs[root], unread)
    if lib is not None:
        extra, unread = {}, set()
        for track in lib["tracks"].values():
            path = track["path"]
            if path.startswith("/") and not any(_inside_fast(path, r) for r in roots):
                rel = path.lstrip("/")
                try:
                    st = os.stat(path)
                except OSError as exc:
                    volume = _volume_of(path)
                    if volume and not os.path.exists(f"/Volumes/{volume}"):
                        unread.add(db_mod.path_norm_key(rel))       # Platte gerade nicht da
                    elif not isinstance(exc, FileNotFoundError):
                        unread.add(db_mod.path_norm_key(rel))
                        stats["failed"].append({"path": path, "error": str(exc)})
                    continue
                goal, twin = Path(rel), extra.get(db_mod.path_norm_key(rel))
                if twin:
                    if os.path.samefile(path, twin[0]):
                        continue
                    goal = _twin_name(goal, extra)
                extra[db_mod.path_norm_key(goal.as_posix())] = (Path(path), st.st_size, st.st_mtime, goal)
        if extra:
            plan(extra, EXTRA_DIR, unread)

    need = sum(size for _s, _d, size, _o in todo)
    free = shutil.disk_usage(machine).free
    if need + _RESERVE > free:
        raise BackupError("space", "Auf dem Ziel ist zu wenig Platz für die Musik.",
                          need=need + _RESERVE, free=free)
    too_big = [str(s) for s, _d, size, _o in todo if fs == "msdos" and size > _FAT_LIMIT]
    if too_big:
        raise BackupError("fat_limit", "Das Laufwerk (FAT32) fasst höchstens 4 GB je Datei.",
                          files=too_big[:20])

    target.mkdir(parents=True, exist_ok=True)
    cfgmod.atomic_write_text(machine / MUSIC_INDEX, json.dumps(
        {**index, "format": FORMAT, "roots": {**(index.get("roots") or {}), **dirs}},
        ensure_ascii=False, indent=1))
    done = 0
    progress("music", 0, need, (0, len(todo)))
    for n, (src, dst, size, old) in enumerate(todo, 1):
        if cancelled():
            raise Cancelled
        try:
            _copy(src, dst, (lambda old=old: _to_archive(machine, old)) if old is not None else None)
            stats["copied"] += 1
            stats["archived"] += old is not None
        except OSError as exc:
            # Ziel weg oder voll: abbrechen. Eine einzelne unlesbare Datei: melden, weiter.
            if exc.errno in (errno.ENOSPC, errno.EROFS) or not _target_alive(machine):
                raise
            stats["failed"].append({"path": str(src), "error": str(exc)})
        done += size
        progress("music", done, need, (n, len(todo)))
    for path in gone:
        if cancelled():
            raise Cancelled
        _to_archive(machine, path)
        stats["archived"] += 1
    _drop_empty(target)
    cfgmod.flush_volume(machine)                        # erst sicher, dann Altes loeschen
    _prune_archive(machine)
    return stats


def _inside_fast(path: str, root: str) -> bool:
    return db_mod.path_norm_key(path).startswith(db_mod.path_norm_key(root) + "/")


def _drop_empty(base: Path) -> None:
    for folder, _dirs, _files in os.walk(base, topdown=False):
        if folder != str(base):
            try:
                os.rmdir(folder)
            except OSError:
                pass                                    # nicht leer


def _prune_archive(machine: Path) -> None:
    limit = time.strftime("%Y-%m-%d", time.localtime(time.time() - ARCHIVE_DAYS * 86400))
    folder = machine / ARCHIVE_DIR
    if not folder.is_dir():
        return
    for day in folder.iterdir():
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", day.name) and day.is_dir() and day.name < limit:
            shutil.rmtree(day, ignore_errors=True)


# ── Staende ───────────────────────────────────────────────────────────────

def read_manifest(folder: Path) -> dict | None:
    try:
        data = json.loads((folder / MANIFEST).read_text("utf-8"))
        return data if isinstance(data, dict) and data.get("format") else None
    except (FileNotFoundError, NotADirectoryError):
        return None
    except (OSError, ValueError) as exc:
        errlog.quiet("fullbackup.read_manifest", exc)
        return None


def list_sets(machine: Path) -> list[dict]:
    """Vorhandene Staende, juengster zuerst: {name, created, size, complete, parts}."""
    out = []
    try:
        folders = [p for p in machine.iterdir() if _SET_NAME.match(p.name) and p.is_dir()]
    except OSError:
        return []
    for folder in folders:
        manifest = read_manifest(folder)
        if manifest is None:
            continue
        size = sum(p.stat().st_size for p in (folder / TRACKTAB_ZIP, folder / REKORDBOX_ZIP)
                   if p.is_file())
        out.append({"name": folder.name, "path": str(folder), "created": manifest.get("created", 0),
                    "size": size, "complete": bool(manifest.get("complete")),
                    "parts": manifest.get("parts") or {}})
    return sorted(out, key=lambda s: (s["created"], s["name"]), reverse=True)


def _last_complete(machine: Path) -> dict:
    """last_ok und last_name nach dem juengsten vollstaendigen Stand, der noch da ist."""
    item = next((s for s in list_sets(machine) if s["complete"]), None)
    return {"last_ok": item["created"] if item else None, "last_name": item["name"] if item else None}


def _prune_sets(machine: Path, keep: int) -> list[str]:
    """Behaelt die juengsten 'keep' vollstaendigen Staende. Unvollstaendige, die juenger
    sind als der letzte vollstaendige, bleiben ebenfalls bis 'keep'; darueber hinaus nur,
    solange ein Teil von ihnen in keinem neueren Stand steckt. Geloescht werden nur die
    eigenen drei Dateien; liegt sonst etwas im Ordner, bleibt er stehen."""
    keep = max(1, keep)
    sets = list_sets(machine)
    complete = [s for s in sets if s["complete"]]
    stay = {s["name"] for s in complete[:keep]}
    newer: set[str] = set()                             # Teile, die ein neuerer Stand hat
    partial = 0
    for item in sets:
        if item["complete"]:
            break
        good = {k for k, p in item["parts"].items() if p.get("ok")}
        partial += 1
        if partial <= keep or good - newer:
            stay.add(item["name"])
        newer |= good
    removed = []
    for item in sets:
        if item["name"] in stay:
            continue
        _remove_set(Path(item["path"]))
        removed.append(item["name"])
    return removed


def _remove_set(folder: Path) -> None:
    """Loescht einen Stand: nur die eigenen Dateien, das Manifest zuletzt -- bricht es
    vorher ab, steht der Stand weiter in der Liste."""
    for name in (TRACKTAB_ZIP, REKORDBOX_ZIP, ".DS_Store", MANIFEST):
        (folder / name).unlink(missing_ok=True)
    try:
        folder.rmdir()
    except OSError as exc:                               # Fremdes liegt darin: Ordner bleibt
        errlog.quiet("fullbackup.remove_set", exc)


def delete_set(cfg: dict, name: str) -> None:
    """Einen Stand von Hand loeschen (endgueltig). Die Musikkopie teilen sich alle
    Staende, sie bleibt. "Letztes vollstaendiges Backup" richtet sich danach nach dem,
    was noch da ist; ist nichts mehr da, holt der Zeitplan es erst am naechsten Tag
    nach, nicht sofort nach dem Loeschen."""
    _require_target(cfg)
    with _run_lock(cfg):
        machine = machine_dir(cfg)
        item = next((s for s in list_sets(machine) if s["name"] == name), None)
        if item is None:
            raise BackupError("no_backup", "Diesen Stand gibt es nicht mehr.")
        _remove_set(Path(item["path"]))
        state = load_state(cfg)
        values: dict = {}
        if (state.get("last_error") or {}).get("name") == name:
            values["last_error"] = None
        if item["complete"] and state.get("last_name") in (name, None):
            values.update(_last_complete(machine))
            if values["last_name"] is None:
                values["retry_at"] = _next(cfg, time.time(), "daily")
        if values:
            update_state(cfg, **values)


def _drop_leftovers(machine: Path) -> None:
    """Halbfertiges aus einem abgebrochenen Lauf."""
    for path in machine.glob(f"{_TMP_PREFIX}*"):
        shutil.rmtree(path, ignore_errors=True)


def options(cfg: dict, given: dict | None = None) -> dict:
    given = given or {}
    has_rekordbox = bool(cfg.get("external_rekordbox"))
    return {"rekordbox": bool(given.get("rekordbox", cfg.get("fullbackup_rekordbox", True))) and has_rekordbox,
            "music": bool(given.get("music", cfg.get("fullbackup_music", False))),
            "training": bool(given.get("training", cfg.get("fullbackup_training", False))),
            "allow_missing": bool(given.get("allow_missing"))}


def _tree_size(base: Path) -> int:
    return sum(p.stat().st_size for p in _walk(base)) if base.is_dir() else 0


def estimate(cfg: dict) -> dict:
    """Grobe Groessen je Teil in Bytes (ungepackt), fuer den Dialog."""
    base = cfgmod.base_dir()
    out = {"tracktab": cfgmod.resolve(cfg["db_path"]).stat().st_size
           if cfgmod.resolve(cfg["db_path"]).is_file() else 0, "rekordbox": 0, "music": 0,
           "training": _tree_size(base / "autocue-training")}
    if cfg.get("external_rekordbox"):
        try:
            folder = rblibrary.library_dir()
            out["rekordbox"] = (folder / "master.db").stat().st_size + _tree_size(folder / "share")
        except Exception as exc:                         # noqa: BLE001
            errlog.quiet("Backup: Rekordbox-Groesse", exc)
    out["music"] = _music_size(cfg)
    return out


def _music_size(cfg: dict) -> int:
    roots = library_roots(cfg)
    covered = covered_roots(roots)
    return sum(_tree_size(Path(r)) for r in roots if r not in covered)


@contextlib.contextmanager
def _run_lock(cfg: dict):
    """Ein Lauf zur Zeit, auch wenn App und Terminal gleichzeitig sichern: der zweite
    raeumte sonst den Arbeitsordner des ersten weg (_drop_leftovers()). Die Sperre
    endet mit dem Prozess, die Datei bleibt liegen."""
    path = _state_path(cfg).with_name("fullbackup.lock")
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as fh:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise BackupError("busy", "Es läuft schon ein Backup.") from exc
        yield


def run(cfg: dict, opts: dict, progress=None, cancelled=None) -> dict:
    """_run() unter der Sperre _run_lock(). "running" im Merkzettel ueberlebt einen Absturz,
    daran erkennt der naechste Start den abgerissenen Lauf (note_interrupted())."""
    with _run_lock(cfg):
        update_state(cfg, running=time.time())
        try:
            return _run(cfg, opts, progress, cancelled)
        finally:
            update_state(cfg, running=None)


def note_interrupted(cfg: dict) -> None:
    """Beim Start: ein Lauf, der weder fertig noch gescheitert ist, wurde durch Absturz,
    Stromausfall oder "Sofort beenden" abgerissen. Als letzten Fehler merken. Faellig ist er
    ohnehin noch, weil last_ok erst nach einem vollstaendigen Backup steht."""
    for plan in plans(cfg):
        own = for_plan(cfg, plan)
        since = load_state(own).get("running")
        if not since:
            continue
        try:
            with _run_lock(own):
                update_state(own, running=None, last_error={
                    "code": "interrupted", "message": "Das Backup wurde unterbrochen.", "info": {}, "ts": since})
        except BackupError:                              # laeuft gerade im Terminal
            return


def run_once(cfg: dict, folder: str, opts: dict, progress=None, cancelled=None) -> dict:
    """Einmaliges Backup: immer ein ganz neuer Ordner, auch neben den Staenden eines Plans.
    Aendert keinen Merkzettel und raeumt nichts auf ausser dem eigenen Rest eines
    abgerissenen Laufs. Solange es laeuft, heisst der Ordner "... (unfertig)"; bricht es
    ab, verschwindet er, fehlt nur ein Teil, bleibt er als "... (unvollständig)"."""
    progress = progress or (lambda *a: None)
    cancelled = cancelled or (lambda: False)
    with _run_lock(cfg):
        cfg = _for_once(cfg, folder)
        base = _require_target(cfg)
        own = _machine_id(cfg)
        for rest in base.glob(f"{ONCE_NAME} *{_UNFINISHED}"):
            if owner_of(rest) == own:
                shutil.rmtree(rest, ignore_errors=True)
        if opts["music"]:
            # Vorher pruefen: hier gibt es keine fruehere Kopie, alles muss Platz haben.
            progress("music_list", 0, 0)
            need, free = _music_size(cfg) + _RESERVE, shutil.disk_usage(base).free
            if need > free:
                raise BackupError("space", "Auf dem Ziel ist zu wenig Platz für die Musik.",
                                  need=need, free=free)
        name = stamp = f"{ONCE_NAME} {time.strftime('%Y-%m-%d %H%M')}"
        n = 1
        while any((base / (name + end)).exists() for end in ("", _UNFINISHED, _INCOMPLETE)):
            n += 1
            name = f"{stamp}-{n}"
        work = base / (name + _UNFINISHED)
        work.mkdir()
        try:
            _mark_owner(cfg, work)
            manifest = _run(cfg, opts, progress, cancelled, work)
            if (manifest["parts"].get("music") or {}).get("code") == "cancelled":
                raise Cancelled
            goal = base / (name + ("" if manifest["complete"] else _INCOMPLETE))
            os.replace(work, goal)
        except BaseException:
            shutil.rmtree(work, ignore_errors=True)
            raise
        manifest["folder"] = str(goal / manifest["name"])
        return manifest


def _run(cfg: dict, opts: dict, progress=None, cancelled=None, once: Path | None = None) -> dict:
    """Ein komplettes Backup. progress(phase, done, total, files), files = (fertig, gesamt)
    nur beim Kopieren der Musik. Liefert das Manifest.
    once = eigener Ordner eines einmaligen Backups: kein Merkzettel, kein Ausduennen.
    Wirft BackupError, wenn gar nichts gesichert werden konnte; scheitert nur ein
    Teil, steht der Grund in manifest["parts"][teil]["error"] und complete ist False."""
    progress = progress or (lambda *a: None)
    cancelled = cancelled or (lambda: False)
    _require_target(cfg)
    started = time.monotonic()
    folder = os.path.expanduser(str(cfg["fullbackup_folder"]))
    fs = _cached_volume(folder)["fs"]
    machine = once or machine_dir(cfg, create=True)
    _drop_leftovers(machine)

    stamp = base = time.strftime("%Y-%m-%d-%H%M")
    n = 1
    while (machine / stamp).exists():
        n += 1
        stamp = f"{base}-{n}"
    work = machine / f"{_TMP_PREFIX}{stamp}"
    work.mkdir()
    parts: dict[str, dict] = {}
    manifest = {
        "format": FORMAT, "created": time.time(), "name": stamp, "machine": machine_name(),
        "versions": {"tracktab": __version__, "macos": platform.mac_ver()[0],
                     "rekordbox": rblibrary.app_version(cfg) if cfg.get("external_rekordbox") else ""},
        "home": str(Path.home()),
        "library": [{"path": r, "music_dir": ""} for r in library_roots(cfg)],
        "parts": parts, "complete": False}

    lib = None
    try:
        state = {"done": 0, "total": 0, "phase": ""}

        def tick(size: int) -> None:
            state["done"] += size
            # Protokolle und Modelle stecken nicht in der Schaetzung: nie "700 von 650 MB".
            state["total"] = max(state["total"], state["done"])
            progress(state["phase"], state["done"], state["total"])

        def finish(name: str) -> dict:
            progress("verify", 0, 0)
            path = work / name
            cfgmod.fsync_file(path)
            size = path.stat().st_size
            if fs == "msdos" and size > _FAT_LIMIT:
                raise BackupError("fat_limit", "Das Laufwerk (FAT32) fasst höchstens 4 GB je Datei.",
                                  files=[name])
            return {"ok": True, "file": name, "size": size, "entries": _check_zip(path, cancelled),
                    "sha256": _digest(path, cancelled)}

        sizes = {"tracktab": cfgmod.resolve(cfg["db_path"]).stat().st_size}
        if opts["rekordbox"]:
            try:
                source = rblibrary.library_dir()
                sizes["rekordbox"] = (source / "master.db").stat().st_size + _tree_size(source / "share")
            except Exception as exc:                     # noqa: BLE001
                parts["rekordbox"] = {"ok": False, "error": str(exc)}
        # Vor dem Packen steht die Datenbank einmal zusaetzlich ungepackt auf dem Ziel.
        need = sum(sizes.values()) + sizes["tracktab"] + _RESERVE
        free = shutil.disk_usage(machine).free
        if need > free:
            raise BackupError("space", "Auf dem Ziel ist zu wenig Platz.", need=need, free=free)

        state.update(phase="tracktab", done=0, total=sizes["tracktab"])
        progress("tracktab", 0, sizes["tracktab"])
        info = _tracktab_zip(cfg, work, tick, cancelled, opts["training"])
        parts["tracktab"] = {**finish(TRACKTAB_ZIP), **info}

        if "rekordbox" in sizes and not parts.get("rekordbox"):
            state.update(phase="rekordbox", done=0, total=sizes["rekordbox"])
            try:
                info, lib = _rekordbox_zip(work, tick, cancelled)
                parts["rekordbox"] = {**finish(REKORDBOX_ZIP), **info}
            except (Cancelled, BackupError):
                raise
            except Exception as exc:                     # noqa: BLE001
                if isinstance(exc, OSError) and not machine.is_dir():
                    raise
                errlog.log("Komplettes Backup: Rekordbox", exc)
                (work / REKORDBOX_ZIP).unlink(missing_ok=True)
                parts["rekordbox"] = {"ok": False, "error": str(exc)}
        if opts["music"]:
            parts["music"] = {"ok": False, "error": "", "running": True}
        manifest["complete"] = all(p.get("ok") for p in parts.values())
        _write_manifest(work, manifest)
        final = machine / stamp
        os.replace(work, final)
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise

    # Ab hier liegt der Stand sicher; scheitert die Musik, bleiben die ZIP-Dateien.
    if opts["music"]:
        try:
            parts["music"] = {"ok": True, **_sync_music(cfg, machine, lib, fs, progress, cancelled,
                                                        opts["allow_missing"])}
            if parts["music"]["failed"]:
                count = len(parts["music"]["failed"])
                parts["music"].update(ok=False, code="files", error=(
                    "1 Datei ließ sich nicht kopieren" if count == 1
                    else f"{count} Dateien ließen sich nicht kopieren"))
                parts["music"]["failed"] = parts["music"]["failed"][:200]
            dirs = load_music_index(machine).get("roots") or {}
            for entry in manifest["library"]:
                entry["music_dir"] = dirs.get(entry["path"], "")
        except Cancelled:
            parts["music"] = {"ok": False, "code": "cancelled", "error": "abgebrochen"}
        except BackupError as exc:
            parts["music"] = {"ok": False, "code": exc.code, "error": str(exc), "info": exc.info}
        except OSError as exc:
            errlog.log("Komplettes Backup: Musik", exc)
            code = "space" if exc.errno == errno.ENOSPC else "missing" if not machine.is_dir() else "music"
            parts["music"] = {"ok": False, "code": code, "error": str(exc)}
        except Exception as exc:                         # noqa: BLE001
            # Sonst bliebe "running" stehen und _remember() saehe keinen Stand: stuendlich neue ZIPs.
            errlog.log("Komplettes Backup: Musik", exc)
            parts["music"] = {"ok": False, "code": "music", "error": str(exc) or type(exc).__name__}
        manifest["complete"] = all(p.get("ok") for p in parts.values())
        if machine.is_dir():
            _write_manifest(final, manifest)
    manifest["folder"] = str(final)
    if machine.is_dir():
        # Vor dem Ausduennen: wird die Platte danach abgezogen, ist der neue Stand vollstaendig
        # drauf. Scheitert es, bleiben die alten Staende (der Fehler geht an den Aufrufer).
        cfgmod.flush_volume(machine)
    if once:
        return manifest
    if manifest["complete"]:
        # Hier statt in Job: gilt so auch fuer Backups aus dem Terminal.
        update_state(cfg, last_ok=time.time(), last_name=manifest["name"], last_error=None, retry_at=0,
                     last_secs=round(time.monotonic() - started))
    if machine.is_dir():
        _prune_sets(machine, int(cfg.get("fullbackup_keep") or 3))
    return manifest


def _write_manifest(folder: Path, manifest: dict) -> None:
    cfgmod.atomic_write_text(folder / MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=1))


def verify(folder: Path, progress=None, cancelled=None) -> dict:
    """Einen Stand pruefen: ZIP-Dateien ganz zuruecklesen, Pruefsummen vergleichen,
    in der Musikkopie Anzahl und Groesse. {"ok", "problems": [{part, error}], "parts"}."""
    progress = progress or (lambda *a: None)
    cancelled = cancelled or (lambda: False)
    manifest = read_manifest(folder)
    if manifest is None:
        raise BackupError("no_backup", "Dieser Ordner enthält kein TrackTab-Backup.")
    problems: list[dict] = []
    for part in ("tracktab", "rekordbox"):
        info = (manifest.get("parts") or {}).get(part)
        if not info:
            continue
        if not info.get("ok"):
            problems.append({"part": part, "error": info.get("error") or "nicht gesichert"})
            continue
        progress("verify", 0, 0)
        path = folder / (TRACKTAB_ZIP if part == "tracktab" else REKORDBOX_ZIP)
        try:
            if _digest(path, cancelled) != info["sha256"]:
                problems.append({"part": part, "error": "Prüfsumme stimmt nicht"})
            else:
                _check_zip(path, cancelled)
        except FileNotFoundError:
            problems.append({"part": part, "error": f"{path.name} fehlt"})
        except (OSError, zipfile.BadZipFile) as exc:
            problems.append({"part": part, "error": str(exc)})
    music = (manifest.get("parts") or {}).get("music")
    if music:
        if not music.get("ok"):
            problems.append({"part": "music", "error": music.get("error") or "nicht vollständig"})
        # Nur der juengste Stand mit Musik passt zur Kopie, die sich alle Staende teilen.
        # Auch ein spaeterer, unvollstaendiger Lauf hat sie schon veraendert.
        newest = next((s["name"] for s in list_sets(folder.parent) if s["parts"].get("music")), None)
        for name, wanted in (music.get("dirs") or {}).items() \
                if music.get("ok") and newest == folder.name else ():
            if not inner_name(name):
                problems.append({"part": "music", "error": f"Ungültiger Ordner: {name}"})
                continue
            # Nur die Ordner dieses Stands: in der Kopie koennen aeltere danebenliegen.
            count = size = 0
            for path in _walk(folder.parent / MUSIC_DIR / name):
                if path.name.endswith(_PART_SUFFIX):
                    continue
                if cancelled():
                    raise Cancelled
                count += 1
                size += path.stat().st_size
            if [count, size] != list(wanted):
                problems.append({"part": "music", "error": f"{name}: " + (
                    f"{count} Dateien statt {wanted[0]}" if count != wanted[0]
                    else "Dateigrößen weichen ab")})
    return {"ok": not problems, "problems": problems, "name": folder.name,
            "versions": manifest.get("versions") or {}}


# ── Vergleich mit Rekordbox ───────────────────────────────────────────────

def compare_rekordbox(cfg: dict, folder: Path, moves: dict[str, str] | None = None) -> dict:
    """Rekordbox.zip eines Stands gegen die heutige Sammlung. Schreibt nichts dort;
    master.db wird dafuer kurz in den Datenordner entpackt."""
    source = folder / REKORDBOX_ZIP
    if not source.is_file():
        raise BackupError("no_rekordbox", "Dieser Stand enthält keine Rekordbox-Daten.")
    work = cfgmod.resolve(cfg["db_path"]).parent / f"rb-vergleich-{os.getpid()}"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    try:
        with zipfile.ZipFile(source) as zf, zf.open("master.db") as src, \
                open(work / "master.db", "wb") as dst:
            shutil.copyfileobj(src, dst, _CHUNK)
        old = rblibrary.read_library(work / "master.db")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return rblibrary.compare(old, rblibrary.read_library(), moves)


# ── Zeitplan ──────────────────────────────────────────────────────────────

INTERVALS = ("daily", "weekly", "biweekly", "monthly")
_TIME = re.compile(r"([01]\d|2[0-3]):([0-5]\d)")
# So lange nach dem Termin des Vorabends zaehlt ein fertiges Backup noch zu ihm.
_LATE = datetime.timedelta(hours=6)


def next_due(interval: str, last_ok: float | None, weekday: int = -1, at: str = "") -> float | None:
    """Zeitpunkt des naechsten Backups; 0 = jetzt faellig, None = Zeitplan aus.
    weekday (0 = Montag, -1 = egal) gilt fuer weekly und biweekly: der naechste solche Tag,
    bei biweekly mindestens 8 Tage spaeter. So findet der Plan nach einem nachgeholten
    Termin zu seinem Wochentag zurueck. at ("HH:MM") = ab dieser Uhrzeit.
    Gerechnet in Kalendertagen: wer TrackTab taeglich etwas frueher oeffnet, bekaeme
    mit "24 Stunden spaeter" sonst nur jeden zweiten Tag ein Backup. Aus demselben Grund
    gehoert ein Ende kurz nach Mitternacht (_LATE) zum Vorabend: ab 23 Uhr mit Nachfrage und
    Kopierdauer fiele sonst jeder zweite Abend aus. Mit Wochentag ist das nicht noetig."""
    if interval not in INTERVALS:
        return None
    if not last_ok:
        return 0.0
    done = datetime.datetime.fromtimestamp(last_ok)
    clock = _TIME.fullmatch(at or "")
    start = datetime.time(int(clock[1]), int(clock[2])) if clock else datetime.time()
    day = done.date()
    eve = day - datetime.timedelta(days=1)
    fixed_day = interval in ("weekly", "biweekly") and 0 <= weekday <= 6
    if clock and not fixed_day and done.time() < start and done - datetime.datetime.combine(eve, start) < _LATE:
        day = eve
    if interval == "daily":
        day += datetime.timedelta(days=1)
    elif interval in ("weekly", "biweekly"):
        if fixed_day:
            day += datetime.timedelta(days=1 if interval == "weekly" else 8)
            day += datetime.timedelta(days=(weekday - day.weekday()) % 7)
        else:
            day += datetime.timedelta(days=7 if interval == "weekly" else 14)
    else:
        year, month = (day.year + 1, 1) if day.month == 12 else (day.year, day.month + 1)
        day = datetime.date(year, month, min(day.day, calendar.monthrange(year, month)[1]))
    return time.mktime(datetime.datetime.combine(day, start).timetuple())


def _next(cfg: dict, since: float | None, interval: str = "") -> float | None:
    """next_due() mit den Werten des Plans in cfg."""
    return next_due(interval or str(cfg.get("fullbackup_interval") or "off"), since,
                    int(cfg.get("fullbackup_weekday", -1)), str(cfg.get("fullbackup_time") or ""))


def _due_at(cfg: dict, state: dict) -> float | None:
    """Wie next_due(), dazu Verschobenes, Uebersprungenes und die Pause nach einem Fehler."""
    due = _next(cfg, state.get("last_ok"))
    return None if due is None else max(due, float(state.get("retry_at") or 0))


class _Pace:
    """Restzeit eines Schritts aus dem Tempo der letzten Minute. Gerechnet wird erst bei der
    Abfrage: haengt eine grosse Datei, waechst die Restzeit mit."""
    WINDOW_S = 60.0
    WARMUP_S = 10.0

    def __init__(self, phase: str, done: int, now: float) -> None:
        self.phase, self.begin = phase, now
        self.marks = collections.deque([(now, done)])

    def add(self, done: int, now: float) -> None:
        self.marks.append((now, done))
        while len(self.marks) > 2 and now - self.marks[1][0] >= self.WINDOW_S:
            self.marks.popleft()

    def rest(self, total: int, now: float) -> int | None:
        """Sekunden, None = noch nicht abzuschaetzen."""
        (since, before), (_last, done) = self.marks[0], self.marks[-1]
        if now - self.begin < self.WARMUP_S or done <= before:
            return None
        return round(max(0, total - done) * (now - since) / (done - before))


class Job:
    """Der eine Hintergrundlauf: Backup, Pruefen oder Vergleichen."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._cancel = threading.Event()
        self._quitting = False
        self._pace: _Pace | None = None
        self.state: dict = {"running": False, "kind": "", "phase": "", "done": 0, "total": 0, "files": None,
                            "result": None, "error": None, "set": "", "plan": "", "seq": 0}

    def is_running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def snapshot(self) -> dict:
        """Stand fuer die Oberflaeche. rest = Restzeit in Sekunden, nur beim Kopieren der
        Musik: nur dort steht die Menge fest und dauert es laenger."""
        state, pace = dict(self.state), self._pace
        state["rest"] = pace.rest(state["total"], time.monotonic()) \
            if state["running"] and pace and pace.phase == state["phase"] else None
        return state

    def start(self, kind: str, fn, cfg: dict, scheduled: bool = False, name: str = "") -> bool:
        """fn(progress, cancelled) im Hintergrund ausfuehren. False, wenn schon etwas laeuft.
        name = Stand, um den es geht (Pruefen, Vergleichen), cfg = der Plan dazu."""
        with self._lock:
            if self.is_running():
                return False
            self._cancel.clear()
            self._quitting = False
            self._pace = None
            self.state = {"running": True, "kind": kind, "phase": "", "done": 0, "total": 0, "files": None,
                          "result": None, "error": None, "scheduled": scheduled, "set": name,
                          "plan": _plan_key(cfg),
                          "seq": self.state["seq"] + 1}
            self._thread = threading.Thread(target=self._run, args=(kind, fn, cfg),
                                            name="fullbackup", daemon=True)
            self._thread.start()
            return True

    def _run(self, kind: str, fn, cfg: dict) -> None:
        state = self.state

        def progress(phase: str, done: int, total: int, files: tuple | None = None) -> None:
            state.update(phase=phase, done=done, total=total, files=files)
            if phase != "music":
                self._pace = None
            elif self._pace is None:
                self._pace = _Pace(phase, done, time.monotonic())
            else:
                self._pace.add(done, time.monotonic())

        try:
            with activity.keep_awake("TrackTab-Backup"):
                state["result"] = fn(progress, self._cancel.is_set)
        except Cancelled:
            state["error"] = {"code": "cancelled", "message": "Abgebrochen."}
        except BackupError as exc:
            state["error"] = {"code": exc.code, "message": str(exc), "info": exc.info}
        except Exception as exc:                         # noqa: BLE001
            errlog.log("Komplettes Backup", exc)
            code = "failed"
            if isinstance(exc, OSError):
                code = {errno.ENOSPC: "space", errno.EROFS: "readonly"}.get(exc.errno, "failed")
                if kind in ("backup", "once") and target_status(cfg, probe=False)["state"] == "missing":
                    code = "unplugged" if kind == "backup" else "once_unplugged"
            state["error"] = {"code": code, "message": str(exc) or type(exc).__name__}
        finally:
            try:
                if kind == "backup":
                    self._remember(cfg)
            except Exception as exc:                     # noqa: BLE001
                errlog.log("Komplettes Backup: Stand merken", exc)
            state["running"] = False

    def _remember(self, cfg: dict) -> None:
        manifest, error = self.state["result"], self.state["error"]
        now = time.time()
        if manifest and manifest["complete"]:
            return                                       # hat _run() schon gemerkt
        codes = ([p.get("code") for p in manifest["parts"].values() if not p.get("ok")] if manifest
                 else [(error or {}).get("code")])
        if "cancelled" in codes:
            # Abgebrochen ist kein Fehler. Von Hand: erst zum naechsten regulaeren Termin.
            # Beim Beenden ohne Stand bleibt der Termin faellig.
            if not self._quitting:
                update_state(cfg, retry_at=_next(cfg, now) or 0)
            elif manifest:
                update_state(cfg, retry_at=_next(cfg, now, "daily"))
            return
        if manifest:
            part = next(p for p in manifest["parts"].values() if not p.get("ok"))
            error = {"code": part.get("code") or "partial", "message": part.get("error") or "",
                     "info": part.get("info") or {}, "name": manifest["name"]}
        # Ein Teil-Backup liegt schon als Stand da: stuendlich wiederholt, liefe die Platte voll.
        retry = _next(cfg, now, "daily") if manifest else now + _RETRY_S
        update_state(cfg, last_error={**error, "ts": now}, retry_at=retry)

    def cancel(self) -> None:
        self._cancel.set()

    def stop(self) -> None:
        """Der Server ist schon aus: abbrechen und nur kurz warten -- Halbfertiges raeumt der
        naechste Lauf weg. Backup und Einlesen kommen hier nur nach zweimal Strg+C an, sonst
        haelt quit_blocker() das Beenden vorher auf."""
        self._quitting = True
        self.cancel()
        if self._thread:
            self._thread.join(3.0)


JOB = Job()

# Laeufe, die das Beenden aufhalten (Nutzervorgabe). Pruefen und Vergleichen lesen nur.
_BLOCKING_JOBS = {"backup": "backup", "once": "backup", "migrate": "restore"}
# Dasselbe fuer Schritte, die in ihrer Anfrage laufen statt als Job: nicht abbrechbar.
_NO_QUIT: list[str] = []
_NO_QUIT_LOCK = threading.Lock()


@contextlib.contextmanager
def no_quit(kind: str):
    """TrackTab laesst sich so lange nicht beenden. kind: backup | restore."""
    with _NO_QUIT_LOCK:
        _NO_QUIT.append(kind)
    try:
        yield
    finally:
        with _NO_QUIT_LOCK:
            _NO_QUIT.remove(kind)


def quit_blocker() -> dict | None:
    """Was das Beenden gerade verhindert, sonst None. Ein abgebrochener Lauf zaehlt, bis
    er wirklich steht. run unterscheidet Laeufe (Strg+C im Terminal, server.serve())."""
    with _NO_QUIT_LOCK:
        if _NO_QUIT:
            return {"kind": _NO_QUIT[0], "cancellable": False, "run": None}
    kind = _BLOCKING_JOBS.get(JOB.state["kind"]) if JOB.is_running() else None
    return {"kind": kind, "cancellable": True, "run": JOB.state["seq"]} if kind else None


def start_backup(cfg: dict, given: dict | None = None, scheduled: bool = False) -> bool:
    """Backup des Plans in cfg (for_plan())."""
    opts = options(cfg, given)
    return JOB.start("backup", lambda progress, cancelled: run(cfg, opts, progress, cancelled),
                     cfg, scheduled)


def start_once(cfg: dict, folder: str, given: dict) -> bool:
    opts = options(cfg, given)
    if not JOB.start("once", lambda progress, cancelled: run_once(cfg, folder, opts, progress, cancelled),
                     _for_once(cfg, folder)):
        return False
    update_state(cfg, once={k: bool(given.get(k)) for k in _PARTS})
    return True


def once_options(cfg: dict) -> dict:
    """Umfang, mit dem der Dialog vorbelegt ist: wie zuletzt, sonst wie der erste Plan."""
    last = _read_state(cfg).get("once") or next(iter(plans(cfg)), PLAN_DEFAULTS)
    return {k: bool(last.get(k)) for k in _PARTS}


def status(cfg: dict) -> dict:
    """Alles fuer die Oberflaeche, ohne langsame Abfragen."""
    items = []
    for plan in plans(cfg):
        items.append({**plan, **plan_status(for_plan(cfg, plan))})
    for item in items:
        # Zwei Platten gleichen Namens: haengt die andere dran, fehlt diese hier nur.
        if item["target"]["state"] == "wrong_volume" and any(
                o["folder"] == item["folder"] and o["target"]["state"] == "ok" for o in items):
            item["target"]["state"] = "missing"
    return {"job": JOB.snapshot(), "ask": SCHEDULER.ask(), "plans": items, "once": once_options(cfg),
            "has_rekordbox": bool(cfg.get("external_rekordbox")),
            "tested": list(rblibrary.TESTED_VERSIONS)}


def plan_status(cfg: dict) -> dict:
    """Stand des Plans in cfg."""
    state = load_state(cfg)
    target = target_status(cfg, probe=False)
    due = _due_at(cfg, state)
    sets = []
    if target["state"] == "ok":
        try:
            sets = list_sets(machine_dir(cfg))
        except BackupError as exc:
            target = {**target, "state": exc.code, "folder": exc.info.get("folder") or target["folder"]}
    return {"target": target, "next_due": due, "last_secs": state.get("last_secs"),
            "due": due is not None and due <= time.time(), "last_ok": state.get("last_ok"),
            "last_error": state.get("last_error"), "sets": sets}


class Scheduler:
    """Startet faellige Backups, solange TrackTab laeuft, eines nach dem anderen. Fehlt
    eine Platte, bleibt dieser Plan faellig und haelt die anderen nicht auf; sobald sie
    wieder da ist, geht es weiter.

    Vor jedem Start fragt die Oberflaeche nach (Nutzervorgabe): sichern, verschieben oder
    ueberspringen. Ohne Antwort laeuft das Backup nach ASK_S von selbst los, sonst kaeme ohne
    offenes Fenster nie eines zustande. Gezaehlt wird mit time.monotonic(): die Uhr steht,
    waehrend der Mac schlaeft, nach dem Aufklappen startet also nichts ungefragt."""
    START_DELAY_S = 90.0
    EVERY_S = 60.0
    ASK_S = 300.0

    def __init__(self) -> None:
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._ask: dict | None = None                    # {plan, name, until, ...}
        self._ask_lock = threading.Lock()

    def start(self, blocked) -> None:
        """blocked() -> True, solange kein Backup starten darf (Scan, Umzug)."""
        self._stop.clear()
        try:
            note_interrupted(cfgmod.load())
        except Exception as exc:                         # noqa: BLE001
            errlog.quiet("Backup: abgerissener Lauf", exc)
        self._thread = threading.Thread(target=self._run, args=(blocked,),
                                        name="fullbackup-plan", daemon=True)
        self._thread.start()

    def _run(self, blocked) -> None:
        wait = self.START_DELAY_S
        while not self._stop.wait(wait):
            try:
                self.tick(cfgmod.load(), blocked)
            except Exception as exc:                     # noqa: BLE001
                errlog.quiet("Backup-Zeitplan", exc)
            ask = self.ask()
            wait = min(self.EVERY_S, max(1.0, ask["seconds"])) if ask else self.EVERY_S

    def tick(self, cfg: dict, blocked) -> bool:
        for plan in plans(cfg):
            own = for_plan(cfg, plan)
            due = _due_at(own, load_state(own))
            if due is None or due > time.time():
                continue
            if blocked() or JOB.is_running():
                self.drop_ask()                          # danach neu fragen
                return False
            try:
                # Frisch lesen: nach einem Plattentausch kann die Geraetenummer dieselbe sein.
                _VOLUME_CACHE.pop(os.path.expanduser(str(plan["folder"])), None)
                if target_status(own)["state"] == "ok":
                    return self._may_go(own, plan["name"]) and start_backup(own, scheduled=True)
            except Exception as exc:                     # noqa: BLE001
                errlog.quiet(f"Backup-Plan {plan['name']}", exc)
        self.drop_ask()
        return False

    # ── Nachfrage vor dem Start ───────────────────────────────────────────
    def _may_go(self, cfg: dict, name: str) -> bool:
        """False, solange gefragt wird; True, wenn die Frist ohne Antwort abgelaufen ist."""
        with self._ask_lock:
            state = load_state(cfg)
            if _due_at(cfg, state) > time.time():        # gerade eben beantwortet
                return False
            now = time.monotonic()
            if self._ask is None or self._ask["plan"] != _plan_key(cfg):
                self._ask = {"plan": _plan_key(cfg), "name": name, "until": now + self.ASK_S,
                             "last_ok": state.get("last_ok"), "last_secs": state.get("last_secs"),
                             "interrupted": (state.get("last_error") or {}).get("code") == "interrupted"}
                return False
            if now < self._ask["until"]:
                return False
            self._ask = None
            return True

    def ask(self) -> dict | None:
        """Offene Nachfrage fuer die Oberflaeche, seconds = bis zum Start ohne Antwort."""
        with self._ask_lock:
            if self._ask is None:
                return None
            out = {k: v for k, v in self._ask.items() if k != "until"}
            return {**out, "seconds": max(0, round(self._ask["until"] - time.monotonic()))}

    def drop_ask(self, plan_id: str | None = None) -> None:
        with self._ask_lock:
            if self._ask and plan_id in (None, self._ask["plan"]):
                self._ask = None

    def answer(self, cfg: dict, action: str) -> float | None:
        """Antwort zum Plan in cfg: "now" (starten muss der Aufrufer), "skip" = bis zum
        naechsten regulaeren Termin, "tomorrow" oder Minuten. Liefert den neuen Termin. Er
        steht im Merkzettel und gilt auch nach einem Neustart."""
        now = time.time()
        with self._ask_lock:
            if self._ask is None or self._ask["plan"] != _plan_key(cfg):
                raise BackupError("ask_gone", "Diese Nachfrage ist schon erledigt.")
            if action == "now":
                until = None
            elif action == "skip":
                until = _next(cfg, now)
            elif action == "tomorrow":
                until = _next(cfg, now, "daily")
            elif action in ("60", "180"):
                until = now + int(action) * 60
            else:
                raise BackupError("request", "Ungültige Anfrage.")
            if until is not None:
                update_state(cfg, retry_at=until)
            self._ask = None
            return until

    def stop(self) -> None:
        self._stop.set()
        JOB.stop()


SCHEDULER = Scheduler()
