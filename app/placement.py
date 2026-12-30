"""
Neue Musik im Unterordner "TrackTab" des Bibliotheksordners ablegen und erkennen,
was Music.app beim Hinzufuegen mit einer Datei gemacht hat.

Nutzervorgaben: Neue Musik kommt zuerst in diesen Ordner. Ist Music.app eingerichtet,
uebernimmt und sortiert es die Formate, die es kann; alles andere (FLAC) bleibt liegen
und wird in TrackTab und Rekordbox benutzt. Umgewandelt wird nie, Unterordner legt
TrackTab darin nicht an.

place() legt eine Kopie an und fasst das Original nie an. Kopiert wird unter einem
versteckten Zwischennamen; sichtbar wird nur eine vollstaendige Datei.
"""
from __future__ import annotations

import errno
import filecmp
import os
import re
import shutil
import stat
import time
import unicodedata
import uuid
from pathlib import Path

from . import media, safewrite, scanner

FOLDER = "TrackTab"
_PART = re.compile(r"\.tracktab-[0-9a-f]{32}\.part")
# Reste eines abgebrochenen Kopierens: juenger kann noch ein laufendes sein.
_PART_AGE_S = 3600.0


class PlacementError(RuntimeError):
    """Text ist fuer die Oberflaeche bestimmt."""


def _root(cfg: dict) -> str:
    roots = [str(r) for r in cfg.get("library_paths") or [] if str(r).strip()]
    if not roots:
        raise PlacementError("Es ist kein Bibliotheksordner eingestellt.")
    # Nur ~ aufloesen, keine Symlinks: so fuehrt auch der Scan die Pfade.
    return os.path.expanduser(roots[0]).rstrip("/") or "/"


def folder(cfg: dict, create: bool = False) -> str:
    """Der Ordner "TrackTab" im ersten Bibliotheksordner. Wirft PlacementError, wenn er
    nicht benutzbar ist -- nie still woanders ablegen. Ein nicht erreichbarer
    Bibliotheksordner (externe Platte) wird nicht angelegt."""
    root = _root(cfg)
    if not os.path.isdir(root):
        raise PlacementError(f"Der Bibliotheksordner „{root}“ ist nicht erreichbar.")
    # Vorhandene Schreibweise uebernehmen ("tracktab"): der Scan liefert sie so.
    name = next((n for n in os.listdir(root) if n.casefold() == FOLDER.casefold()), FOLDER)
    path = os.path.join(root, name)
    if os.path.islink(path) or (os.path.lexists(path) and not os.path.isdir(path)):
        # Einem Verweis folgt der Scan nicht, die Tracks waeren nicht in der Bibliothek.
        raise PlacementError(f"„{path}“ ist kein normaler Ordner.")
    ext = next(iter(cfg.get("extensions") or [".mp3"]))
    if not scanner.is_library_file(cfg, os.path.join(path, f"x{ext}")):
        raise PlacementError(f"Der Ordner „{name}“ steht in den Einstellungen unter „Ordner überspringen“.")
    if create:
        try:
            os.makedirs(path, exist_ok=True)
        except OSError as exc:
            raise PlacementError(f"Der Ordner „{path}“ lässt sich nicht anlegen: {exc.strerror}") from exc
    return path


def is_placed(cfg: dict, path: str) -> bool:
    """Liegt die Datei direkt im Ordner "TrackTab"?"""
    try:
        return os.path.dirname(path) == folder(cfg)
    except (PlacementError, OSError):
        return False


def _copy(src: str, tmp: str) -> None:
    code = safewrite.clone_file(src, tmp)
    if code:
        # Anderes Volume oder kein APFS.
        shutil.copyfile(src, tmp)
        st = os.stat(src)
        os.utime(tmp, ns=(st.st_atime_ns, st.st_mtime_ns))
        with open(tmp, "rb") as fh:
            os.fsync(fh.fileno())
        if not filecmp.cmp(src, tmp, shallow=False):
            raise OSError(errno.EIO, "Die Kopie stimmt nicht mit dem Original überein")
    elif os.path.getsize(src) != os.path.getsize(tmp):
        raise OSError(errno.EIO, "Die Kopie stimmt nicht mit dem Original überein")
    # Ein Klon uebernimmt auch den Schreibschutz des Originals; die eigene Kopie muss
    # sich taggen und in den Papierkorb legen lassen.
    st = os.stat(tmp)
    if getattr(st, "st_flags", 0) & stat.UF_IMMUTABLE:
        os.chflags(tmp, st.st_flags & ~stat.UF_IMMUTABLE)
    os.chmod(tmp, stat.S_IMODE(st.st_mode) | stat.S_IRUSR | stat.S_IWUSR)


def _reserve(directory: str, name: str) -> str:
    """Freier Name, sofort belegt (leere Datei): zwei gleichzeitige Laeufe bekommen
    nie denselben, und Vorhandenes wird nie ueberschrieben."""
    stem, suffix = os.path.splitext(name)
    n = 1
    while True:
        target = os.path.join(directory, name if n == 1 else f"{stem} {n}{suffix}")
        try:
            os.close(os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644))
            return target
        except FileExistsError:
            n += 1


def place(src: str, cfg: dict) -> str:
    """Kopie von src im Ordner "TrackTab" anlegen, liefert ihren Pfad. Der Dateiname
    bleibt, bei Gleichheit kommt " 2" dahinter."""
    name = os.path.basename(src)
    suffix = Path(name).suffix.lower()
    if suffix not in {str(e).lower() for e in cfg.get("extensions") or []}:
        raise PlacementError(f"„{suffix or name}“ gehört nicht zu den eingestellten Dateiendungen.")
    directory = folder(cfg, create=True)
    if not scanner.is_library_file(cfg, os.path.join(directory, name)):
        # Etwa "._Titel.mp3" von einer Speicherkarte: der Scan uebergeht sie, sie laege unsichtbar da.
        raise PlacementError(f"„{name}“ ist eine Begleitdatei ohne Musik.")
    tmp = os.path.join(directory, f".tracktab-{uuid.uuid4().hex}.part")
    target = ""
    try:
        _copy(src, tmp)
        target = _reserve(directory, name)
        os.replace(tmp, target)
        return target
    except OSError as exc:
        # Nur die leere eigene Platzhalterdatei, nie eine Musikdatei.
        if target and os.path.isfile(target) and not os.path.getsize(target):
            os.unlink(target)
        raise PlacementError(f"Kopieren fehlgeschlagen: {exc.strerror or exc}") from exc
    finally:
        if os.path.lexists(tmp):
            os.unlink(tmp)


def cleanup(cfg: dict) -> int:
    """Versteckte Reste eines abgebrochenen Kopierens entfernen (Serverstart)."""
    try:
        directory = folder(cfg)
        names = os.listdir(directory)
    except (PlacementError, OSError):
        return 0
    gone = 0
    for name in names:
        path = os.path.join(directory, name)
        if _PART.fullmatch(name) and time.time() - os.lstat(path).st_ctime > _PART_AGE_S:
            os.unlink(path)
            gone += 1
    return gone


# ── Was hat Music.app gemacht? ────────────────────────────────────────────

def identity(path: str) -> dict:
    """Vor dem Hinzufuegen merken: verschiebt Music.app die Datei, ist sie danach weg."""
    try:
        st = os.stat(path)
        ino, state = (st.st_dev, st.st_ino), (st.st_size, st.st_mtime_ns)
    except OSError:
        ino = state = None
    return {"fp": media.audio_fingerprint(path), "ino": ino, "state": state}


def edited(path: str, before: dict) -> bool:
    """Wurde die Datei seit identity() geschrieben (Tags, Cover)? Die Ton-Kennung merkt
    das nicht."""
    try:
        st = os.stat(path)
    except OSError:
        return False
    return (st.st_size, st.st_mtime_ns) != before.get("state")


def outcome(old: str, before: dict, new: str) -> str:
    """Vergleich nach dem Hinzufuegen; before = identity(old) von vorher, new = Ort laut
    Music.app ("" = unbekannt).
      stayed   Music.app verweist auf die Datei am alten Ort
      moved    dieselbe Datei liegt jetzt unter new
      copied   old ist noch da, new hat nachweislich denselben Ton
      unclear  alles andere -- der Aufrufer uebernimmt new dann nicht"""
    here = os.path.isfile(old)
    if not new or not os.path.isfile(new):
        return "stayed" if here else "unclear"
    if here and os.path.samefile(old, new):
        # Gleiche Datei, anderer Name: nur Gross-/Kleinschreibung geaendert.
        same_name = (unicodedata.normalize("NFC", os.path.basename(old))
                     == unicodedata.normalize("NFC", os.path.basename(new)))
        return "stayed" if same_name else "moved"
    st = os.stat(new)
    if not here and before.get("ino") == (st.st_dev, st.st_ino):
        return "moved"
    # Leere Kennung = nicht lesbar: zwei Fehlschlaege waeren sonst "gleich".
    if before.get("fp") and before["fp"] == media.audio_fingerprint(new):
        return "copied" if here else "moved"
    return "unclear"
