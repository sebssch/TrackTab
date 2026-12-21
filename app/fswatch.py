"""
Zentraler Datei-Beobachter ueber macOS' FSEvents.

FSEvents ist der Dienst, ueber den macOS Aenderungen im Dateisystem meldet
(Spotlight und Time Machine nutzen ihn ebenfalls). Statt Ordner regelmaessig
abzulaufen, meldet sich das System, sobald unter einem beobachteten Ordner eine
Datei angelegt, geaendert, umbenannt oder geloescht wird. Kostet nichts, solange
sich nichts aendert.

Angesprochen wird die C-Schnittstelle direkt per ctypes aus
CoreServices.framework (Teil von macOS) -- keine zusaetzliche Python-
Abhaengigkeit, nichts zu buendeln, keine weitere Lizenz.

Aufbau:
  - EIN Strom fuer die Vereinigung aller Ordner, die Abnehmer anmelden
    (subscribe()). Ein neuer Abnehmer braucht keinen eigenen Beobachter.
  - Meldungen kommen auf einem GCD-Thread an und werden nur gesammelt; ein
    eigener Thread wartet eine kurze Ruhezeit ab (QUIET_S, hoechstens
    MAX_WAIT_S) und gibt sie gebuendelt als Batch weiter.
  - Was eine Meldung bedeutet, entscheidet der Zustand der Datei beim
    Weitergeben (existiert -> 'paths', fehlt -> 'gone'), nicht die Flags:
    FSEvents fasst Flags zusammen (angelegt + umbenannt + geaendert in einer
    Meldung), eine Umbenennung meldet alten UND neuen Pfad mit demselben Flag.
  - Gedaechtnis ueber den Neustart: die Nummer der letzten weitergegebenen
    Meldung liegt in 'fswatch.json' neben der Datenbank. Beim Start fragt der
    Strom ab dieser Nummer nach (sinceWhen) -- Dateien, die bei geschlossener
    App gespeichert wurden, kommen so auch an. Die Nummer wird erst NACH den
    Abnehmern gespeichert; was ein Abnehmer festhalten muss, schreibt er
    selbst weg, bevor er zurueckkehrt.
  - Kann FSEvents nichts Verlaessliches sagen (Historie verworfen, Meldungen
    verloren, Volume-Kennung geaendert, Ordner neu angemeldet, erster Start),
    bekommt der Abnehmer den Ordner in 'rescan' und gleicht selbst ab.

Grenzen: Netzlaufwerke (SMB/NAS) melden Aenderungen anderer Rechner nicht;
eine externe Platte meldet nur, solange sie eingehaengt ist. Eigene
Schreibzugriffe dieses Prozesses filtert der Strom heraus
(kFSEventStreamCreateFlagIgnoreSelf) -- die kennt der Server ohnehin.
"""
from __future__ import annotations

import ctypes
import json
import os
import threading
import time
from ctypes import (CFUNCTYPE, POINTER, c_bool, c_char_p, c_double, c_long,
                    c_size_t, c_uint32, c_uint64, c_void_p)
from dataclasses import dataclass, field
from typing import Callable

from . import config as cfgmod
from . import errlog

# Ruhezeit nach der letzten Meldung, bevor ein Batch rausgeht, und
# Hoechstwartezeit bei Dauerfeuer (z. B. ein Ordner mit 500 Dateien wird kopiert).
QUIET_S = 1.0
MAX_WAIT_S = 5.0
# Latenz, die FSEvents selbst zum Buendeln nutzt.
_LATENCY_S = 0.5

_SINCE_NOW = 0xFFFFFFFFFFFFFFFF

# Stream-Flags
_CREATE_IGNORE_SELF = 0x00000008
_CREATE_FILE_EVENTS = 0x00000010
_CREATE_WATCH_ROOT = 0x00000004

# Event-Flags
_EV_MUST_SCAN_SUBDIRS = 0x00000001
_EV_USER_DROPPED = 0x00000002
_EV_KERNEL_DROPPED = 0x00000004
_EV_IDS_WRAPPED = 0x00000008
_EV_HISTORY_DONE = 0x00000010
_EV_ROOT_CHANGED = 0x00000020
_EV_MOUNT = 0x00000040
_EV_UNMOUNT = 0x00000080
_EV_IS_DIR = 0x00020000
_RESCAN_FLAGS = (_EV_MUST_SCAN_SUBDIRS | _EV_USER_DROPPED | _EV_KERNEL_DROPPED
                 | _EV_IDS_WRAPPED | _EV_ROOT_CHANGED | _EV_MOUNT)

_UTF8 = 0x08000100      # kCFStringEncodingUTF8

_CALLBACK = CFUNCTYPE(None, c_void_p, c_void_p, c_size_t,
                      POINTER(c_char_p), POINTER(c_uint32), POINTER(c_uint64))


# ── C-Schnittstelle ───────────────────────────────────────────────────────

class _Api:
    """Laedt die drei Systembibliotheken und setzt die Signaturen. Einmal je
    Prozess; scheitert das (kein macOS), ist available() False."""

    def __init__(self) -> None:
        self.cs = ctypes.cdll.LoadLibrary(
            "/System/Library/Frameworks/CoreServices.framework/CoreServices")
        self.cf = ctypes.cdll.LoadLibrary(
            "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        self.sys = ctypes.cdll.LoadLibrary("/usr/lib/libSystem.B.dylib")
        cs, cf, sysl = self.cs, self.cf, self.sys

        cf.CFStringCreateWithCString.restype = c_void_p
        cf.CFStringCreateWithCString.argtypes = [c_void_p, c_char_p, c_uint32]
        cf.CFArrayCreate.restype = c_void_p
        cf.CFArrayCreate.argtypes = [c_void_p, POINTER(c_void_p), c_long, c_void_p]
        cf.CFRelease.argtypes = [c_void_p]
        cf.CFUUIDCreateString.restype = c_void_p
        cf.CFUUIDCreateString.argtypes = [c_void_p, c_void_p]
        cf.CFStringGetCString.restype = c_bool
        cf.CFStringGetCString.argtypes = [c_void_p, c_char_p, c_long, c_uint32]
        self.array_callbacks = ctypes.addressof(
            c_void_p.in_dll(cf, "kCFTypeArrayCallBacks"))

        cs.FSEventsGetCurrentEventId.restype = c_uint64
        cs.FSEventsCopyUUIDForDevice.restype = c_void_p
        cs.FSEventsCopyUUIDForDevice.argtypes = [c_uint32]
        cs.FSEventStreamCreate.restype = c_void_p
        cs.FSEventStreamCreate.argtypes = [c_void_p, _CALLBACK, c_void_p, c_void_p,
                                           c_uint64, c_double, c_uint32]
        cs.FSEventStreamSetDispatchQueue.argtypes = [c_void_p, c_void_p]
        cs.FSEventStreamStart.restype = c_bool
        cs.FSEventStreamStart.argtypes = [c_void_p]
        for name in ("FSEventStreamStop", "FSEventStreamInvalidate",
                     "FSEventStreamRelease", "FSEventStreamFlushSync"):
            getattr(cs, name).argtypes = [c_void_p]

        sysl.dispatch_queue_create.restype = c_void_p
        sysl.dispatch_queue_create.argtypes = [c_char_p, c_void_p]
        sysl.dispatch_release.argtypes = [c_void_p]

    def cfstr(self, text: str) -> c_void_p:
        return self.cf.CFStringCreateWithCString(None, text.encode("utf-8"), _UTF8)

    def volume_uuid(self, path: str) -> str:
        """Kennung der FSEvents-Datenbank des Volumes, auf dem path liegt.
        Aendert sie sich, sind gemerkte Meldungsnummern dort wertlos (Datenbank
        neu angelegt, Platte formatiert, anderes Volume unter demselben Pfad)."""
        try:
            dev = os.stat(path).st_dev
        except OSError:
            return ""
        ref = self.cs.FSEventsCopyUUIDForDevice(dev & 0xFFFFFFFF)
        if not ref:
            return ""
        try:
            sref = self.cf.CFUUIDCreateString(None, ref)
            if not sref:
                return ""
            try:
                buf = ctypes.create_string_buffer(64)
                ok = self.cf.CFStringGetCString(sref, buf, 64, _UTF8)
                return buf.value.decode("ascii") if ok else ""
            finally:
                self.cf.CFRelease(sref)
        finally:
            self.cf.CFRelease(ref)


_API: _Api | None = None
_API_ERROR = ""


def _api() -> _Api | None:
    global _API, _API_ERROR
    if _API is None and not _API_ERROR:
        try:
            _API = _Api()
        except (OSError, AttributeError, ValueError) as exc:
            _API_ERROR = str(exc) or exc.__class__.__name__
    return _API


def available() -> bool:
    return _api() is not None


# ── Batch und Abnehmer ────────────────────────────────────────────────────

@dataclass
class Batch:
    """Gebuendelte Meldungen fuer EINEN Abnehmer, nur Pfade unter seinen Ordnern.

    paths:   Dateien, die jetzt existieren (neu, geaendert, umbenannt -- Ziel)
    gone:    Dateien, die es nicht mehr gibt (geloescht, umbenannt -- Quelle)
    rescan:  Ordner, die der Abnehmer selbst abgleichen muss (siehe Moduldoku)
    replay:  True, solange die Meldungen aus der Historie stammen (App war zu)
    """
    paths: set[str] = field(default_factory=set)
    gone: set[str] = field(default_factory=set)
    rescan: set[str] = field(default_factory=set)
    replay: bool = False

    def __bool__(self) -> bool:
        return bool(self.paths or self.gone or self.rescan)


@dataclass
class _Subscriber:
    name: str
    roots: Callable[[], list[str]]
    handler: Callable[[Batch], None]


def _norm_root(path: str) -> str:
    """Absoluter, aufgeloester Ordnerpfad ohne Schraegstrich am Ende -- FSEvents
    meldet aufgeloeste Pfade (/private/tmp statt /tmp, Ziel eines Symlinks)."""
    p = os.path.realpath(os.path.expanduser(str(path)))
    return p.rstrip("/") or "/"


def _under(path: str, root: str) -> bool:
    return path == root or path.startswith(root + "/") or root == "/"


# ── Beobachter ────────────────────────────────────────────────────────────

class Watcher:
    """Ein FSEvents-Strom fuer alle angemeldeten Ordner. Lebenszyklus:
    subscribe() beliebig oft, dann start(); refresh() nach geaenderten Ordnern
    (Einstellungen); stop() beim Beenden."""

    def __init__(self) -> None:
        self._subs: list[_Subscriber] = []
        self._lock = threading.Lock()           # Puffer + Zustand
        self._wake = threading.Condition(self._lock)
        self._buf: list[tuple[str, int, int]] = []
        self._last_event = 0.0
        self._first_event = 0.0
        self._history_done = True
        self._stream: c_void_p | None = None
        self._queue: c_void_p | None = None
        self._cb = None                          # ctypes-Callback festhalten
        self._roots: list[str] = []
        self._state_path = None
        self._state: dict = {}
        self._worker: threading.Thread | None = None
        self._running = False
        self._delivered_id = 0
        self._batches = 0
        self._error = ""

    # Abnehmer ---------------------------------------------------------------

    def subscribe(self, name: str, roots: Callable[[], list[str]],
                  handler: Callable[[Batch], None]) -> None:
        """roots() liefert die Ordner des Abnehmers (wird bei start()/refresh()
        neu gelesen), handler(batch) laeuft auf dem Worker-Thread des
        Beobachters -- kurz halten, teure Arbeit in einen eigenen Thread."""
        self._subs.append(_Subscriber(name, roots, handler))

    # Steuerung --------------------------------------------------------------

    def start(self, cfg: dict) -> bool:
        """Startet den Strom; False, wenn FSEvents nicht verfuegbar ist."""
        api = _api()
        if api is None:
            self._error = _API_ERROR
            return False
        self._state_path = cfgmod.resolve(cfg["db_path"]).parent / "fswatch.json"
        self._state = self._load_state()
        with self._lock:
            self._running = True
        if self._worker is None:
            self._worker = threading.Thread(target=self._pump, name="fswatch",
                                            daemon=True)
            self._worker.start()
        self._restart(api)
        return True

    def refresh(self) -> None:
        """Ordner der Abnehmer neu lesen; startet den Strom nur neu, wenn sie
        sich geaendert haben."""
        api = _api()
        if api is None or not self._running:
            return
        if self._wanted_roots() != self._roots:
            self._restart(api)

    def stop(self) -> None:
        api = _api()
        with self._lock:
            self._running = False
            self._wake.notify_all()
        if api is not None:
            self._close_stream(api)
        if self._worker is not None:
            self._worker.join(timeout=MAX_WAIT_S + 2)
            self._worker = None
        self._save_state()

    def status(self) -> dict:
        with self._lock:
            return {"available": available(), "running": self._stream is not None,
                    "roots": list(self._roots), "batches": self._batches,
                    "replaying": not self._history_done,
                    "error": self._error or _API_ERROR}

    # Strom ------------------------------------------------------------------

    def _wanted_roots(self) -> list[str]:
        roots: set[str] = set()
        for sub in self._subs:
            try:
                for r in sub.roots() or []:
                    nr = _norm_root(r)
                    if os.path.isdir(nr):
                        roots.add(nr)
            except Exception as exc:                 # noqa: BLE001
                errlog.log(f"fswatch: Ordner von {sub.name}", exc)
        # Unterordner eines anderen angemeldeten Ordners fallen weg (FSEvents
        # beobachtet rekursiv, doppelte Pfade lieferten doppelte Meldungen).
        out = sorted(roots)
        return [r for r in out if not any(o != r and _under(r, o) for o in out)]

    def _restart(self, api: _Api) -> None:
        self._close_stream(api)
        roots = self._wanted_roots()
        prev = self._state.get("roots") or {}
        since = int(self._state.get("event_id") or 0)
        current = int(api.cs.FSEventsGetCurrentEventId())
        if since > current:          # Nummern neu begonnen: Historie wertlos
            since = 0
        # Was nicht ueber die Historie nachgeholt werden kann, gleicht der
        # Abnehmer ab: erster Start, neuer Ordner, andere Volume-Kennung.
        rescan: set[str] = set()
        uuids: dict[str, str] = {}
        for r in roots:
            uuids[r] = api.volume_uuid(r)
            if not since or r not in prev or (prev.get(r) and uuids[r] != prev.get(r)):
                rescan.add(r)
        with self._lock:
            self._roots = roots
            self._state["roots"] = uuids
            self._history_done = not since
            if not roots:
                return
        if rescan:
            self._deliver([], rescan, replay=bool(since))
        if not roots:
            return

        cb = _CALLBACK(self._on_events)
        cfpaths = [api.cfstr(r) for r in roots]
        arr = api.cf.CFArrayCreate(None, (c_void_p * len(cfpaths))(*cfpaths),
                                   len(cfpaths), api.array_callbacks)
        for p in cfpaths:
            api.cf.CFRelease(p)
        flags = _CREATE_FILE_EVENTS | _CREATE_IGNORE_SELF | _CREATE_WATCH_ROOT
        stream = api.cs.FSEventStreamCreate(None, cb, None, arr,
                                            since or _SINCE_NOW, _LATENCY_S, flags)
        api.cf.CFRelease(arr)
        if not stream:
            self._error = "FSEventStreamCreate fehlgeschlagen"
            return
        queue = api.sys.dispatch_queue_create(b"tracktab.fswatch", None)
        api.cs.FSEventStreamSetDispatchQueue(stream, queue)
        if not api.cs.FSEventStreamStart(stream):
            api.cs.FSEventStreamInvalidate(stream)
            api.cs.FSEventStreamRelease(stream)
            api.sys.dispatch_release(queue)
            self._error = "FSEventStreamStart fehlgeschlagen"
            return
        with self._lock:
            self._stream, self._queue, self._cb = stream, queue, cb
            self._error = ""
        if not since:
            # Ohne Historie gilt ab jetzt; sonst bliebe die Nummer bis zur
            # ersten Meldung auf 0 und der naechste Start holte nichts nach.
            self._delivered_id = current
            self._state["event_id"] = current
        self._save_state()

    def _close_stream(self, api: _Api) -> None:
        with self._lock:
            stream, queue = self._stream, self._queue
            self._stream = self._queue = None
        if stream:
            api.cs.FSEventStreamFlushSync(stream)
            api.cs.FSEventStreamStop(stream)
            api.cs.FSEventStreamInvalidate(stream)
            api.cs.FSEventStreamRelease(stream)
        if queue:
            api.sys.dispatch_release(queue)
        # self._cb bleibt bis zum naechsten Start stehen: eine letzte Meldung
        # kann noch auf dem GCD-Thread laufen, der Funktionszeiger muss leben.

    def _on_events(self, _stream, _info, n, paths, flags, ids) -> None:
        """GCD-Thread: nur einsammeln, nichts tun, was blockieren kann."""
        try:
            items = [(paths[i].decode("utf-8", "surrogateescape"), int(flags[i]),
                      int(ids[i])) for i in range(n)]
        except Exception as exc:                            # noqa: BLE001
            errlog.quiet("fswatch.on_events", exc)
            return
        now = time.monotonic()
        with self._lock:
            if not self._buf:
                self._first_event = now
            self._buf.extend(items)
            self._last_event = now
            self._wake.notify_all()

    # Weitergabe -------------------------------------------------------------

    def _pump(self) -> None:
        while True:
            with self._lock:
                while self._running and not self._buf:
                    self._wake.wait()
                if not self._running and not self._buf:
                    return
                # Ruhe abwarten, bei Dauerfeuer hoechstens MAX_WAIT_S.
                while self._running:
                    now = time.monotonic()
                    quiet = self._last_event + QUIET_S - now
                    cap = self._first_event + MAX_WAIT_S - now
                    wait = min(quiet, cap)
                    if wait <= 0:
                        break
                    self._wake.wait(wait)
                items, self._buf = self._buf, []
                replay = not self._history_done
            files: list[str] = []
            rescan: set[str] = set()
            max_id = 0
            for path, fl, eid in items:
                max_id = max(max_id, eid)
                if fl & _EV_HISTORY_DONE:
                    with self._lock:
                        self._history_done = True
                    continue
                if fl & _RESCAN_FLAGS:
                    rescan.add(path.rstrip("/") or "/")
                    continue
                if fl & _EV_UNMOUNT or fl & _EV_IS_DIR:
                    # Ordner selbst interessieren nicht; ein umbenannter Ordner
                    # meldet seine Dateien nicht einzeln -> abgleichen.
                    if fl & _EV_IS_DIR and fl & 0x00000800:     # ItemRenamed
                        rescan.add(path.rstrip("/") or "/")
                    continue
                files.append(path)
            self._deliver(files, rescan, replay)
            if max_id:
                self._delivered_id = max(self._delivered_id, max_id)
                self._state["event_id"] = self._delivered_id
                self._save_state()

    def _deliver(self, files: list[str], rescan: set[str], replay: bool) -> None:
        exists: dict[str, bool] = {}
        for p in files:
            if p not in exists:
                exists[p] = os.path.isfile(p)
        for sub in self._subs:
            try:
                roots = [_norm_root(r) for r in (sub.roots() or [])]
            except Exception:                        # noqa: BLE001
                roots = []
            if not roots:
                continue
            batch = Batch(replay=replay)
            for p, ok in exists.items():
                if any(_under(p, r) for r in roots):
                    (batch.paths if ok else batch.gone).add(p)
            for d in rescan:
                # Ein Ordner oberhalb des Abnehmer-Ordners trifft dessen ganzen Ordner.
                for r in roots:
                    if _under(d, r):
                        batch.rescan.add(d)
                    elif _under(r, d):
                        batch.rescan.add(r)
            if not batch:
                continue
            try:
                sub.handler(batch)
            except Exception as exc:                 # noqa: BLE001
                errlog.log(f"fswatch: Abnehmer {sub.name}", exc)
        with self._lock:
            self._batches += 1

    # Zustand ----------------------------------------------------------------

    def _load_state(self) -> dict:
        try:
            data = json.loads(self._state_path.read_text("utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save_state(self) -> None:
        if self._state_path is None:
            return
        try:
            self._state_path.parent.mkdir(parents=True, exist_ok=True)
            cfgmod.atomic_write_text(self._state_path,
                                     json.dumps(self._state, indent=1), fsync=False)
        except OSError as exc:
            errlog.log("fswatch: Zustand speichern", exc)
