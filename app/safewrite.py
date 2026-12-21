"""
Sicherheitsnetz beim Schreiben in Musikdateien (tags.write_tags(),
write_cover(), delete_cover()).

mutagen aendert die Datei an Ort und Stelle. Weil TrackTab ohne Padding
schreibt (siehe tags._id3_tags()), verschiebt fast jede Aenderung den ganzen
Audioteil -- bricht der Prozess dabei ab, ist die Datei beschaedigt.

Der uebliche Ausweg (neue Datei schreiben, dann tauschen) scheidet aus: die
Datei bekaeme eine neue Inode, und daran erkennt der Music-Abgleich
umsortierte Dateien wieder (media.music_find_tracks()). Stattdessen entsteht
vor dem Schreiben eine APFS-Klon-Kopie (clonefile(2): sofort, belegt erst
Platz, wenn sich die Bloecke unterscheiden):

  - Schreiben gelungen      -> Kopie weg.
  - Schreiben mit Fehler    -> alter Inhalt zurueck in DIESELBE Datei.
  - Prozess abgestuerzt     -> recover() beim naechsten Serverstart: ist der
                               Ton der Datei beschaedigt, kommt der alte
                               Inhalt zurueck.

Auf Dateisystemen ohne Klone (ExFAT, Netzlaufwerke) gibt es dieses Netz
nicht -- eine volle Kopie je Tag-Aenderung waere dort zu teuer. Bewusst kein
fsync: das Netz gilt Programmabbruechen, nicht einem Stromausfall.
"""
from __future__ import annotations

import contextlib
import ctypes
import errno
import json
import os
import shutil
import time
import uuid
from pathlib import Path

from . import config as cfgmod

_DIR = "tag-journal"
_SUFFIX = ".tracktab-journal"      # keine Audio-Endung: kein Scanner nimmt sie auf
_LIBC = None


def _clonefile(src: str, dst: str) -> int:
    """0 oder errno."""
    global _LIBC
    if _LIBC is None:
        _LIBC = ctypes.CDLL(None, use_errno=True)
        _LIBC.clonefile.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint32]
        _LIBC.clonefile.restype = ctypes.c_int
    if _LIBC.clonefile(os.fsencode(src), os.fsencode(dst), 0) == 0:
        return 0
    return ctypes.get_errno() or errno.EIO


def journal_dir() -> Path:
    return cfgmod.resolve(cfgmod.load()["db_path"]).parent / _DIR


def _begin(path: str) -> dict | None:
    """Klon + Vermerk anlegen. None, wenn das hier nicht geht -- geschrieben
    wird dann trotzdem, wie frueher ohne Netz."""
    try:
        d = journal_dir()
        d.mkdir(parents=True, exist_ok=True)
        name = uuid.uuid4().hex
        clone = str(d / (name + _SUFFIX))
        code = _clonefile(path, clone)
        if code == errno.EXDEV:                     # anderes Volume: daneben ablegen
            clone = os.path.join(os.path.dirname(path), f".{name}{_SUFFIX}")
            code = _clonefile(path, clone)
        if code:
            return None
        st = os.stat(path)
        note = d / (name + ".json")
        entry = {"path": path, "clone": clone, "pid": os.getpid(), "ts": time.time(),
                 "size": st.st_size, "mtime_ns": st.st_mtime_ns}
        try:
            note.write_text(json.dumps(entry), encoding="utf-8")
        except OSError:
            _unlink(clone)
            return None
        return {**entry, "note": str(note)}
    except (OSError, AttributeError, KeyError):
        return None


def _unlink(path: str) -> None:
    with contextlib.suppress(OSError):
        os.unlink(path)


def _drop(entry: dict) -> None:
    # Ohne Vermerk waere eine liegengebliebene Kopie herrenlos: er faellt erst,
    # wenn sie nachweislich weg ist. Bei abgezogener Platte (samt Ordner) raeumt
    # recover() spaeter auf.
    _unlink(entry["clone"])
    if not os.path.lexists(entry["clone"]) and os.path.isdir(os.path.dirname(entry["clone"])):
        _unlink(entry["note"])


def _restore(entry: dict) -> None:
    """Alten Inhalt in dieselbe Datei zurueckschreiben (Inode bleibt)."""
    with open(entry["clone"], "rb") as src, open(entry["path"], "r+b") as dst:
        shutil.copyfileobj(src, dst, 1 << 20)
        dst.truncate()
        dst.flush()
        os.fsync(dst.fileno())
    os.utime(entry["path"], ns=(entry["mtime_ns"], entry["mtime_ns"]))


def _changed(entry: dict) -> bool:
    """Nicht lesbar (Platte mitten im Schreiben abgezogen) zaehlt als geaendert:
    "unveraendert" verwuerfe Kopie und Vermerk, die Datei bliebe beschaedigt."""
    try:
        st = os.stat(entry["path"])
    except OSError:
        return True
    return (st.st_size, st.st_mtime_ns) != (entry["size"], entry["mtime_ns"])


@contextlib.contextmanager
def guarded(path: str):
    """with guarded(pfad): <in-place schreiben> -- siehe Modul-Docstring."""
    entry = _begin(str(path))
    try:
        yield
    except BaseException:
        if entry is not None:
            if not _changed(entry):
                _drop(entry)
            else:
                try:
                    _restore(entry)
                except OSError as exc:
                    # Kopie und Vermerk bleiben liegen, recover() versucht es erneut.
                    from . import errlog
                    errlog.log(f"Alter Stand nicht wiederherstellbar: {path}", exc)
                else:
                    _drop(entry)
        raise
    if entry is not None:
        _drop(entry)


def _alive(pid: int) -> bool:
    if pid == os.getpid():
        return False                # wiederverwendete Nummer: der Eintrag ist alt
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


def recover() -> dict:
    """Vermerke abgebrochener Schreibvorgaenge abarbeiten (Serverstart).
    {"restored": [Pfad], "intact": n, "kept": n}. "kept" = nicht entscheidbar
    (Platte nicht angeschlossen, ffmpeg fehlt), naechster Start versucht es wieder."""
    from . import audit_log, errlog, media
    out: dict = {"restored": [], "intact": 0, "kept": 0}
    d = journal_dir()
    if not d.is_dir():
        return out
    for note in sorted(d.glob("*.json")):
        try:
            entry = {**json.loads(note.read_text("utf-8")), "note": str(note)}
            path, clone = entry["path"], entry["clone"]
        except (OSError, ValueError, KeyError, TypeError):
            _unlink(str(note))
            continue
        if _alive(int(entry.get("pid") or 0)):
            continue
        if not os.path.exists(clone):
            # Kopie schon weg = Schreiben war fertig; Platte abgezogen = spaeter.
            if os.path.isdir(os.path.dirname(clone)):
                _unlink(str(note))
            else:
                out["kept"] += 1
            continue
        if not os.path.exists(path):
            out["kept"] += 1
            continue
        if not _changed(entry):
            _drop(entry)
            out["intact"] += 1
            continue
        want = media.audio_fingerprint(clone)
        if not want:
            out["kept"] += 1
            continue
        if media.audio_fingerprint(path) == want:
            _drop(entry)
            out["intact"] += 1
            continue
        try:
            # Den beschaedigten Stand aufheben, falls doch jemand anders die
            # Datei inzwischen absichtlich ersetzt hat.
            keep = cfgmod.resolve("backup") / _DIR
            keep.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, keep / f"{time.strftime('%Y%m%d-%H%M%S')}-{os.path.basename(path)}")
            _restore(entry)
        except OSError as exc:
            errlog.log(f"Wiederherstellen nach Abbruch gescheitert: {path}", exc)
            out["kept"] += 1
            continue
        _drop(entry)
        audit_log.log("wiederhergestellt", path, "nach abgebrochenem Tag-Schreiben")
        out["restored"].append(path)
    return out
