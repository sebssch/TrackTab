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

Ob ein Vermerk zu einem noch laufenden Schreiben gehoert, sagt eine Dateisperre
(flock) auf dem Vermerk: der Schreibende haelt sie, das System gibt sie mit
seinem Ende frei. Eine Prozess-Nummer taugt dafuer nicht -- nach einem Neustart
gehoert sie womoeglich einem fremden Programm, und der Vermerk bliebe liegen.
Innerhalb des Prozesses sorgt _path_lock() dafuer, dass recover() und ein neues
Schreiben derselben Datei einander abwarten.
"""
from __future__ import annotations

import contextlib
import ctypes
import errno
import fcntl
import json
import os
import shutil
import threading
import time
import unicodedata
import uuid
from pathlib import Path

from . import config as cfgmod

_DIR = "tag-journal"
_SUFFIX = ".tracktab-journal"      # keine Audio-Endung: kein Scanner nimmt sie auf
_LIBC = None
_LOCKS: dict[str, list] = {}       # echter Pfad -> [RLock, Anzahl Nutzer]
_LOCKS_GUARD = threading.Lock()


def _libc():
    global _LIBC
    if _LIBC is None:
        lib = ctypes.CDLL(None, use_errno=True)
        lib.clonefile.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint32]
        lib.renamex_np.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint]
        lib.clonefile.restype = lib.renamex_np.restype = ctypes.c_int
        _LIBC = lib
    return _LIBC


def _rename_excl(src: str, dst: str) -> None:
    """renamex_np(RENAME_EXCL): umbenennen, nie ueberschreiben. Kennt das Dateisystem
    das nicht (ExFAT, Netzlaufwerk), bleibt die Pruefung unmittelbar davor."""
    if _libc().renamex_np(os.fsencode(src), os.fsencode(dst), 4) == 0:       # RENAME_EXCL
        return
    err = ctypes.get_errno()
    if err not in (errno.ENOTSUP, errno.EINVAL, errno.ENOSYS):
        raise OSError(err, os.strerror(err), src, None, dst)
    if os.path.lexists(dst):
        raise FileExistsError(errno.EEXIST, os.strerror(errno.EEXIST), src, None, dst)
    os.rename(src, dst)


def move_new(src, dst) -> None:
    """Verschiebt eine Datei auf einen freien Namen. Liegt dort inzwischen eine andere,
    kommt FileExistsError und nichts wird angefasst (os.rename() ersetzte sie still).
    Nur andere Gross-/Kleinschreibung oder Unicode-Form derselben Datei ist erlaubt."""
    src, dst = str(src), str(dst)
    same = lambda p: unicodedata.normalize("NFC", p).casefold()      # noqa: E731
    if same(src) == same(dst) and os.path.lexists(dst) and os.path.samefile(src, dst):
        os.rename(src, dst)
        return
    try:
        _rename_excl(src, dst)
        return
    except OSError as exc:
        if exc.errno != errno.EXDEV:
            raise
    # Andere Platte: neben das Ziel kopieren, erst dann den Namen vergeben.
    part = os.path.join(os.path.dirname(dst), f".{uuid.uuid4().hex[:12]}.part")
    try:
        shutil.copy2(src, part)
        _rename_excl(part, dst)
    except BaseException:
        _unlink(part)
        raise
    _unlink(src)


@contextlib.contextmanager
def _path_lock(path: str):
    key = os.path.realpath(path)
    with _LOCKS_GUARD:
        slot = _LOCKS.setdefault(key, [threading.RLock(), 0])
        slot[1] += 1
    try:
        with slot[0]:
            yield
    finally:
        with _LOCKS_GUARD:
            slot[1] -= 1
            if not slot[1]:
                _LOCKS.pop(key, None)


def clone_file(src: str, dst: str) -> int:
    """APFS-Klon, 0 oder errno. Auch fuer placement.place()."""
    if _libc().clonefile(os.fsencode(src), os.fsencode(dst), 0) == 0:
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
        code = clone_file(path, clone)
        if code == errno.EXDEV:                     # anderes Volume: daneben ablegen
            clone = os.path.join(os.path.dirname(path), f".{name}{_SUFFIX}")
            code = clone_file(path, clone)
        if code:
            return None
        st = os.stat(path)
        note = d / (name + ".json")
        entry = {"path": path, "clone": clone, "ts": time.time(),
                 "size": st.st_size, "mtime_ns": st.st_mtime_ns}
        # Erst sperren, dann unter dem gueltigen Namen zeigen: recover() sieht
        # nie einen halben oder ungesperrten Vermerk.
        part = str(d / (name + ".part"))
        fd = -1
        try:
            fd = os.open(part, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            os.write(fd, json.dumps(entry).encode("utf-8"))
            os.rename(part, note)
        except OSError:
            if fd >= 0:
                os.close(fd)
            _unlink(part)
            _unlink(clone)
            return None
        return {**entry, "note": str(note), "fd": fd}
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


def _release(entry: dict) -> None:
    """Sperre des Vermerks loesen. Liegt er dann noch da, ist er Sache von recover()."""
    with contextlib.suppress(OSError):
        os.close(entry["fd"])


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
    path = str(path)
    with _path_lock(path):
        _settle(path)
        entry = _begin(path)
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
        else:
            if entry is not None:
                _drop(entry)
        finally:
            if entry is not None:
                _release(entry)


def _read(note: Path) -> dict | None:
    try:
        entry = {**json.loads(note.read_text("utf-8")), "note": str(note)}
        return entry if isinstance(entry["path"], str) and isinstance(entry["clone"], str) else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _settle(path: str) -> None:
    """Offene Vermerke DIESER Datei vor einem neuen Schreiben abarbeiten. Sonst hielte
    recover() das neue Ergebnis fuer den abgebrochenen Stand und spielte den alten zurueck."""
    try:
        d = journal_dir()
        if not d.is_dir():
            return
        real = os.path.realpath(path)
        for note in sorted(d.glob("*.json")):
            entry = _read(note)
            if entry and os.path.realpath(entry["path"]) == real:
                _recover_note(note)
    except Exception as exc:                           # noqa: BLE001
        from . import errlog
        errlog.quiet("Abgebrochenes Tag-Schreiben pruefen", exc)


def recover() -> dict:
    """Vermerke abgebrochener Schreibvorgaenge abarbeiten (Serverstart).
    {"restored": [Pfad], "intact": n, "kept": n}. "kept" = nicht entscheidbar
    (Platte nicht angeschlossen, ffmpeg fehlt), naechster Start versucht es wieder."""
    out: dict = {"restored": [], "intact": 0, "kept": 0}
    d = journal_dir()
    if not d.is_dir():
        return out
    for note in sorted(d.glob("*.json")):
        entry = _read(note)
        if entry is None:
            _unlink(str(note))
            continue
        with _path_lock(entry["path"]):
            result = _recover_note(note)
        if result == "restored":
            out["restored"].append(entry["path"])
        elif result:
            out[result] += 1
    return out


def _recover_note(note: Path) -> str:
    """Einen Vermerk abarbeiten: "restored", "intact", "kept" oder "" (nichts zu tun:
    schon erledigt, oder das Schreiben laeuft noch). Nur unter _path_lock() rufen."""
    try:
        fd = os.open(note, os.O_RDWR)
    except OSError:
        return ""
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return ""                      # ein anderer Prozess schreibt gerade
        if not os.fstat(fd).st_nlink:
            return ""                      # inzwischen fertig geworden
        entry = _read(note)
        return _recover_entry(entry) if entry else ""
    finally:
        os.close(fd)


def _recover_entry(entry: dict) -> str:
    from . import audit_log, errlog, media
    path, clone = entry["path"], entry["clone"]
    if not os.path.exists(clone):
        # Kopie schon weg = Schreiben war fertig; Platte abgezogen = spaeter.
        if os.path.isdir(os.path.dirname(clone)):
            _unlink(entry["note"])
            return ""
        return "kept"
    if not os.path.exists(path):
        return "kept"
    if not _changed(entry):
        _drop(entry)
        return "intact"
    want = media.audio_fingerprint(clone)
    if not want:
        return "kept"
    if media.audio_fingerprint(path) == want:
        _drop(entry)
        return "intact"
    try:
        # Den beschaedigten Stand aufheben, falls doch jemand anders die
        # Datei inzwischen absichtlich ersetzt hat.
        keep = cfgmod.resolve("backup") / _DIR
        keep.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, keep / f"{time.strftime('%Y%m%d-%H%M%S')}-{os.path.basename(path)}")
        _restore(entry)
    except OSError as exc:
        errlog.log(f"Wiederherstellen nach Abbruch gescheitert: {path}", exc)
        return "kept"
    _drop(entry)
    audit_log.log("wiederhergestellt", path, "nach abgebrochenem Tag-Schreiben")
    return "restored"
