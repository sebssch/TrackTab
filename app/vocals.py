"""
Vocal-Leiste der DJ-Ansicht: wo im Track Gesang liegt, als Stufe 0-4 je Abschnitt.

Zwei Quellen, beide in Tabelle 'vocals' (db.py):
  - 'rekordbox': Rekordbox' eigene Erkennung (PVDI in ANLZ0000.2EX, gelesen von
    rekordbox.track_vocals()/tracks_vocals()). Gespeichert auf REKORDBOX' Zeitachse;
    den Versatz zieht erst payload() ab -- ihn fuer tausende Tracks beim Abgleich zu
    messen kostete je Track eine Dekodierung.
  - 'tracktab': eigene Acapella-Analyse (stemjob.vocal_activity() im Stem-Prozess,
    Regel levels_from_audio()), auf TrackTabs Zeitachse.

Beide werden im Raster von PVDI gespeichert (RATE, ~21,5 Werte/s) -- dann geht eine
eigene Messung ohne Umrechnen nach Rekordbox (nur um den Versatz verschoben).

Welche Quelle gilt, entscheidet allein source(cfg) (Client-Gegenstueck:
djVocalsSource() in dj.js).
"""
from __future__ import annotations

import base64
import hashlib
import threading
import time

from . import db as db_mod
from . import rekordbox as rekordbox_mod

ORIGIN_REKORDBOX = "rekordbox"
ORIGIN_TRACKTAB = "tracktab"

RATE = rekordbox_mod.PVDI_RATE
# ERHOEHEN, sobald sich die Regel in levels_from_audio() aendert: eigene Messungen
# gelten dann als veraltet (Sammelanalyse misst sie neu, angezeigt werden sie weiter).
VERSION = 2
# Lesart der Rekordbox-Daten (pvdi_parse()) bzw. Format des Stempels; erhoehen liest
# beim naechsten Abgleich neu. 2 = Stempel aus rekordbox.track_vocal_stamps(); Zeilen
# mit v1 (voller Track-Stand) uebernimmt _rb_stamp_state() ohne Neulesen.
RB_READER = 2

# Regel (an 20 Tracks gegen Rekordbox' PVDI kalibriert, 2026-12-08: 72 % gleiche Stufen,
# 83 % gleich an/aus; die erste Fassung -24/6/11/95. Perzentil kam auf 63 % / 75 %):
# Pegel der Acapella-Spur je Abschnitt in dB unter ihrem 99. Perzentil -- mindestens
# unter FLOOR_DBFS, sonst wuerden in einem Track ohne Gesang die Reste der Trennung zur
# "Stimme" --, Median ueber 21 Abschnitte (~1 s); unter GATE_DB kein Gesang, darueber in
# STEP_DB-Schritten Stufe 1-4. Ein Trennmodell kann in seiner JSON 'vocal_gate_db'
# mitbringen (stems.vocal_gate_db()); bei einem neuen Modell neu kalibrieren.
GATE_DB = -16.0
STEP_DB = 3.0
FLOOR_DBFS = -27.0
_PERCENTILE = 99
_SMOOTH = 21
# Dauer je Track fuer die Rueckfrage, bis ein Lauf eine echte Zahl gemessen hat.
DEFAULT_SECONDS = 23.0


def rekordbox_configured(cfg: dict) -> bool:
    return bool(str(cfg.get("external_rekordbox") or "").strip())


def stems_ready() -> bool:
    from . import stems
    return stems.available()


def source(cfg: dict) -> str:
    """Geltende Quelle: 'rekordbox' (Rekordbox' Daten, eigene Messung hat Vorrang),
    'tracktab' (nur eigene Messung) oder 'off'. Ist die gewaehlte nicht verfuegbar,
    gilt 'tracktab', wenn das Stem-Modell da ist, sonst 'off'."""
    want = str(cfg.get("dj_vocals_source") or "rekordbox")
    if want == "off":
        return "off"
    if want == "rekordbox" and rekordbox_configured(cfg):
        return "rekordbox"
    return "tracktab" if stems_ready() else "off"


def stamp() -> str:
    """Stempel einer eigenen Messung: Regel + Trennmodell."""
    from . import stems
    return f"v{VERSION}|{stems.model_id()}"


def rb_stamp(vocal_stamp: str | None) -> str:
    """Stempel der Rekordbox-Zeile: rekordbox.track_vocal_stamps() ("ID|Analyse-Zaehler|
    PVDI-Bit") + Lesart. Frueher stand hier der volle Track-Stand samt updated_at -- der
    aendert sich bei jedem Tag-, Cue- oder My-Tag-Update und beim Abspielen, jeder
    Abgleich las die Vocals all dieser Tracks erneut und zaehlte sie im Dialog."""
    return f"{vocal_stamp or ''}#v{RB_READER}"


def _rb_stamp_state(stored: str | None, has_levels: bool, want: str) -> str:
    """'same' = aktuell, 'adopt' = aelterer Stempel (v1: "Analyse|Cue|updated_at"), der
    zum Stand passt -- nur den Stempel umschreiben, nicht neu lesen --, 'read' = neu
    lesen. v1 passt, wenn der Analyse-Zaehler gleich ist und gelesene Stufen zum
    PVDI-Bit passen (Bit gesetzt, aber nichts gelesen = Rekordbox hat seither
    analysiert)."""
    if not stored:
        return "read"
    if stored == want:
        return "same"
    head, _, reader = stored.rpartition("#")
    if reader != "v1":
        return "read"
    parts = want.rpartition("#")[0].split("|")
    if len(parts) != 3:
        return "read"
    _cid, analysis, bit = parts
    if head.split("|")[0] == analysis and (bit == "1") == has_levels:
        return "adopt"
    return "read"


def is_current(stored_stamp: str | None) -> bool:
    try:
        return bool(stored_stamp) and stored_stamp == stamp()
    except Exception:                                   # noqa: BLE001
        return False


# --- Messregel ---------------------------------------------------------------------

def levels_from_audio(audio, sr: int, gate_db: float | None = None) -> bytes:
    """Stufen 0-4 im Raster RATE aus einer Acapella-Spur (kanaele, n) oder (n,)."""
    import numpy as np
    x = np.asarray(audio, dtype=np.float32)
    if x.ndim > 1:
        x = x.mean(axis=0)
    hop = sr / RATE                                      # 2048 bei 44,1 kHz
    count = int(len(x) // hop)
    if count <= 0:
        return b""
    edges = np.round(np.arange(count + 1) * hop).astype(np.int64)
    sq = np.concatenate([[0.0], np.cumsum(x.astype(np.float64) ** 2)])
    sums = sq[edges[1:]] - sq[edges[:-1]]
    rms = np.sqrt(np.maximum(sums / np.maximum(np.diff(edges), 1), 0))
    db = 20 * np.log10(np.maximum(rms, 1e-9))
    db -= max(float(np.percentile(db, _PERCENTILE)), FLOOR_DBFS)
    if count >= _SMOOTH:
        pad = _SMOOTH // 2
        padded = np.pad(db, pad, mode="edge")
        win = np.lib.stride_tricks.sliding_window_view(padded, _SMOOTH)
        db = np.median(win, axis=1)
    gate = float(GATE_DB if gate_db is None else gate_db)
    step = STEP_DB
    lv = np.clip(np.floor((db - gate) / step) + 1, 1, 4)
    lv[db <= gate] = 0
    return lv.astype(np.uint8).tobytes()


# --- Lesen fuer die Oberflaeche ------------------------------------------------------

def _read_rekordbox_one(cfg: dict, path: str, have: dict, lock) -> dict | None:
    """Rekordbox-Zeile eines Tracks, bei geaendertem Stand frisch gelesen."""
    ts = rekordbox_mod.track_vocal_stamp(path)
    if ts is None:
        return have.get(ORIGIN_REKORDBOX)
    want = rb_stamp(ts)
    row = have.get(ORIGIN_REKORDBOX)
    state = _rb_stamp_state(row["stamp"], bool(row["levels"]), want) if row else "read"
    if state == "same":
        return row
    if state == "adopt":
        with lock:
            conn = db_mod.connect(cfg)
            try:
                db_mod.vocals_set_stamp(conn, path, ORIGIN_REKORDBOX, want)
            finally:
                conn.close()
        return {**row, "stamp": want}
    levels = rekordbox_mod.track_vocals(path)
    with lock:
        conn = db_mod.connect(cfg)
        try:
            # Ohne PVDI eine leere Zeile mit Stempel: "gelesen, nichts da" -- sonst liest
            # jeder Abgleich den Track erneut und sein Zaehler faellt nie auf 0.
            db_mod.vocals_put(conn, path, ORIGIN_REKORDBOX, RATE, levels or b"", want)
        finally:
            conn.close()
    return {"rate": RATE, "levels": levels or b"", "stamp": want}


def payload(cfg: dict, path: str, lock) -> dict:
    """Vocal-Daten fuer den DJ-Editor nach geltender Quelle, auf TrackTabs Zeitachse.
    {source, origin, rate, t0, levels (base64), stale, measurable, measured, rb_has,
    pending (eigene Messung steht noch nicht so in Rekordbox)}"""
    src = source(cfg)
    out = {"source": src, "origin": None, "rate": RATE, "t0": 0.0, "levels": "",
           "stale": False, "measurable": stems_ready(), "measured": False,
           "rb_has": False, "pending": False}
    if src == "off":
        return out
    conn = db_mod.connect(cfg)
    try:
        have = db_mod.vocals_get(conn, path)
    finally:
        conn.close()
    own = have.get(ORIGIN_TRACKTAB)
    rb = _read_rekordbox_one(cfg, path, have, lock) if rekordbox_configured(cfg) else None
    out["rb_has"] = bool(rb and rb["levels"])
    out["measured"] = bool(own)
    out["pending"] = bool(own) and rekordbox_configured(cfg) and _is_pending(own, have.get(ORIGIN_REKORDBOX))
    if own:
        out.update(origin=ORIGIN_TRACKTAB, rate=own["rate"] or RATE,
                   levels=base64.b64encode(own["levels"]).decode(),
                   stale=not is_current(own["stamp"]))
        return out
    if src == "rekordbox" and rb and rb["levels"]:
        from . import gridstore
        try:
            lead = gridstore.rekordbox_lead(path)
        except Exception:                               # noqa: BLE001
            lead = 0.0
        out.update(origin=ORIGIN_REKORDBOX, rate=rb["rate"] or RATE, t0=-float(lead),
                   levels=base64.b64encode(rb["levels"]).decode())
    return out


# --- Abgleich mit Rekordbox ----------------------------------------------------------

def _rekordbox_plan(cfg: dict, stamps: dict) -> tuple[list[str], dict]:
    """(neu zu lesen, {pfad: neuer Stempel} fuer nur umzuschreibende v1-Stempel)."""
    conn = db_mod.connect(cfg)
    try:
        have = db_mod.vocals_stamps(conn, ORIGIN_REKORDBOX)
        paths = db_mod.rekordbox_paths(conn)
    finally:
        conn.close()
    todo, adopt = [], {}
    for p in paths:
        if p not in stamps:
            continue
        want = rb_stamp(stamps[p])
        stored, has_levels = have.get(p, ("", False))
        state = _rb_stamp_state(stored, has_levels, want)
        if state == "read":
            todo.append(p)
        elif state == "adopt":
            adopt[p] = want
    return todo, adopt


def rekordbox_todo(cfg: dict, stamps: dict | None = None) -> list[str] | None:
    """Tracks, deren Vocal-Daten der naechste Abgleich aus Rekordbox liest: in Rekordbox,
    mit TrackTab-Zeile, noch nie gelesen oder dort seither neu analysiert (Stempel).
    stamps = rekordbox.track_vocal_stamps(). None = Quelle nicht Rekordbox oder
    Rekordbox nicht lesbar. Dieselbe Auswahl fuer sync_rekordbox() und den Zaehler im
    Abgleich-Dialog (/api/rekordbox-sync-counts)."""
    if source(cfg) != "rekordbox":
        return None
    stamps = rekordbox_mod.track_vocal_stamps() if stamps is None else stamps
    if not stamps:
        return None
    return _rekordbox_plan(cfg, stamps)[0]


def sync_rekordbox(cfg: dict, lock=None, cancel=None) -> int:
    """Rekordbox' Vocal-Daten aller Tracks aus rekordbox_todo() uebernehmen. Liefert die
    Zahl der Tracks mit Vocal-Daten. Laeuft im Hintergrundlauf nach "Rekordbox
    abgleichen" (gridstore.SeedJob), wenn dort "... und Vocals laden" an ist."""
    if source(cfg) != "rekordbox":
        return 0
    stamps = rekordbox_mod.track_vocal_stamps()
    if not stamps:
        return 0
    todo, adopt = _rekordbox_plan(cfg, stamps)
    if (not todo and not adopt) or (cancel and cancel()):
        return 0
    found = rekordbox_mod.tracks_vocals(todo) if todo else {}
    lock = lock or threading.Lock()
    with lock:
        conn = db_mod.connect(cfg)
        try:
            for p, want in adopt.items():
                db_mod.vocals_set_stamp(conn, p, ORIGIN_REKORDBOX, want, commit=False)
            for p in todo:
                # Ohne PVDI (nicht analysiert, andere Kodierung) leer mit Stempel merken.
                db_mod.vocals_put(conn, p, ORIGIN_REKORDBOX, RATE, found.get(p) or b"",
                                  rb_stamp(stamps[p]), commit=False)
            conn.commit()
        finally:
            conn.close()
    return len(found)


# --- Eigene Acapella-Analyse als Hintergrundlauf -------------------------------------

class VocalsJob:
    """Acapella-Analyse fuer eine Liste von Tracks, je Track ein Auftrag an den
    Stem-Prozess (stemproc.WORKER), damit eine Stem-Vorschau dazwischen Platz findet.
    Laeuft im Server weiter, auch wenn die Seite neu geladen wird."""

    def __init__(self):
        self._lock = threading.Lock()
        self._cancel = threading.Event()
        self._seconds: dict[str, float] = {}           # Modell -> zuletzt gemessene Dauer je Track
        self.state = self._fresh(False)

    @staticmethod
    def _fresh(running: bool) -> dict:
        return {"running": running, "done": 0, "total": 0, "measured": 0, "skipped": 0,
                "failed": 0, "current": "", "phase": "", "error": None, "errors": [],
                "finished_paths": [], "started": time.time() if running else None,
                "finished": None}

    def status(self) -> dict:
        with self._lock:
            st = dict(self.state)
            st["errors"] = list(st["errors"])
            st["finished_paths"] = list(st["finished_paths"])
            return st

    def seconds_per_track(self) -> float:
        try:
            from . import stems
            key = stems.model_id()
        except Exception:                               # noqa: BLE001
            key = ""
        return round(self._seconds.get(key, DEFAULT_SECONDS), 1)

    def start(self, cfg: dict, paths: list[str], server_lock=None) -> bool:
        with self._lock:
            if self.state["running"]:
                return False
            self.state = self._fresh(True)
            self.state["total"] = len(paths)
        self._cancel.clear()
        threading.Thread(target=self._run, args=(dict(cfg), list(paths), server_lock),
                         name="vocals-job", daemon=True).start()
        return True

    def cancel(self) -> None:
        self._cancel.set()

    def _set(self, **kw) -> None:
        with self._lock:
            self.state.update(kw)

    def _run(self, cfg: dict, paths: list[str], server_lock) -> None:
        from . import activity, stems
        lock = server_lock or threading.Lock()
        try:
            with activity.keep_awake("Vocal-Analyse"):
                for path in paths:
                    if self._cancel.is_set():
                        break
                    self._set(current=path, phase="split")
                    t_start = time.time()
                    try:
                        result = measure(cfg, path, cancel=self._cancel.is_set,
                                         on_phase=lambda ph: self._set(phase=ph))
                    except stems.Cancelled:
                        break
                    except stems.TooLongError:
                        with self._lock:
                            self.state["skipped"] += 1
                            self.state["done"] += 1
                        continue
                    except Exception as exc:            # noqa: BLE001
                        # Traceback ins Fehlerprotokoll (logs/errors.log), der Grund
                        # in Kurzform an den Client (Liste im Abschluss-Toast).
                        from . import errlog
                        errlog.log(f"Vocal-Analyse {path}", exc)
                        with self._lock:
                            self.state["failed"] += 1
                            self.state["done"] += 1
                            self.state["errors"] = (self.state["errors"] + [
                                {"path": path, "error": str(exc)[:300] or exc.__class__.__name__}])[-50:]
                        continue
                    save(cfg, path, result, lock)
                    if result.get("phase_prepare") is not True:
                        self._seconds[result.get("model") or ""] = time.time() - t_start
                    with self._lock:
                        self.state["measured"] += 1
                        self.state["done"] += 1
                        self.state["finished_paths"] = (self.state["finished_paths"] + [path])[-500:]
        except Exception as exc:                        # noqa: BLE001
            from . import errlog
            errlog.log("Vocal-Analyse", exc)
            self._set(error=str(exc)[:300] or exc.__class__.__name__)
        finally:
            self._set(running=False, current="", phase="", finished=time.time())


def measure(cfg: dict, path: str, cancel=None, on_phase=None) -> dict:
    """Eine Acapella-Analyse im Stem-Prozess. {levels, rate, model, phase_prepare}.
    Wirft stems.TooLongError, stems.Cancelled, RuntimeError."""
    from . import stemproc, stems
    max_s = float(cfg.get("stems_max_minutes") or 15) * 60.0
    mix = stems.load(path, max_s)
    if cancel and cancel():
        raise stems.Cancelled()
    prepared = {"v": False}

    def phase(ph):
        if ph == "prepare":
            prepared["v"] = True
        if on_phase:
            on_phase(ph)
    job = {"kind": "vocals", "mix": mix, "max_s": max_s, "fast": True}
    del mix
    result = stemproc.WORKER.run(job, cancel=cancel, on_phase=phase)
    result["phase_prepare"] = prepared["v"]
    return result


def save(cfg: dict, path: str, result: dict, lock) -> None:
    levels = result.get("levels") or b""
    if not levels:
        return
    with lock:
        conn = db_mod.connect(cfg)
        try:
            db_mod.vocals_put(conn, path, ORIGIN_TRACKTAB, result.get("rate") or RATE,
                              levels, result.get("stamp") or "")
        finally:
            conn.close()


def discard(cfg: dict, path: str, lock) -> None:
    with lock:
        conn = db_mod.connect(cfg)
        try:
            db_mod.vocals_delete(conn, path, ORIGIN_TRACKTAB)
        finally:
            conn.close()


# --- Uebertragen nach Rekordbox ---------------------------------------------------------

def digest(levels: bytes | None) -> str:
    return hashlib.sha1(bytes(levels or b"")).hexdigest()[:16]


def _is_pending(own: dict | None, rb: dict | None) -> bool:
    """Eigene Messung noch nicht (oder nicht mehr) so in Rekordbox: nie geschrieben,
    seither neu gemessen, oder Rekordbox hat inzwischen eigene Daten (neu analysiert)."""
    if not own or not own.get("levels"):
        return False
    pushed_own, _, pushed_rb = (own.get("pushed") or "").partition("|")
    if pushed_own != digest(own["levels"]):
        return True
    return bool(rb and rb.get("levels") and pushed_rb and digest(rb["levels"]) != pushed_rb)


def pending(cfg: dict, path: str) -> bool:
    """Muss "Rekordbox Update" fuer diesen Track die Vocal-Daten schreiben?"""
    if source(cfg) == "off" or not rekordbox_configured(cfg):
        return False
    conn = db_mod.connect(cfg)
    try:
        have = db_mod.vocals_get(conn, path)
    finally:
        conn.close()
    return _is_pending(have.get(ORIGIN_TRACKTAB), have.get(ORIGIN_REKORDBOX))


def pending_paths(cfg: dict, paths) -> set[str]:
    """Wie pending(), fuer viele Pfade in einem Durchlauf (Spalte Rekordbox der DJ-Liste)."""
    if source(cfg) == "off" or not rekordbox_configured(cfg):
        return set()
    conn = db_mod.connect(cfg)
    try:
        own, rb = db_mod.vocals_all(conn, ORIGIN_TRACKTAB), db_mod.vocals_all(conn, ORIGIN_REKORDBOX)
    finally:
        conn.close()
    paths = set(paths)
    return {p for p, row in own.items() if p in paths and _is_pending(row, rb.get(p))}


def levels_for_rekordbox(cfg: dict, path: str, lead: float) -> bytes | None:
    """Eigene Messung auf Rekordbox' Zeitachse (lead in s, wie _dj_rb_prepare()):
    was bei TrackTab bei t liegt, liegt dort bei t + lead. None = keine Messung oder
    Quelle aus."""
    if source(cfg) == "off":
        return None
    levels = own_levels(cfg, path)
    if not levels:
        return None
    shift = int(round(float(lead or 0) * RATE))
    return bytes(shift) + levels if shift >= 0 else levels[-shift:]


def after_push(cfg: dict, path: str, lock) -> None:
    """Nach dem Schreiben: Rekordbox' Stand frisch lesen und festhalten, was dort steht.
    Scheitert das Lesen (rb None), bleibt der Rekordbox-Teil von pushed leer statt der
    Pruefsumme von "nichts" -- sonst stuende "vocals" nach dem naechsten Abgleich wieder
    als offen da, obwohl das Schreiben geklappt hat (_is_pending() uebergeht einen
    leeren Teil)."""
    rb = rekordbox_mod.track_vocals(path)
    ts = rekordbox_mod.track_vocal_stamp(path)
    own = own_levels(cfg, path)
    with lock:
        conn = db_mod.connect(cfg)
        try:
            if rb is not None and ts is not None:
                db_mod.vocals_put(conn, path, ORIGIN_REKORDBOX, RATE, rb, rb_stamp(ts))
            if own:
                db_mod.vocals_set_pushed(conn, path, f"{digest(own)}|{digest(rb) if rb is not None else ''}")
        finally:
            conn.close()


def own_levels(cfg: dict, path: str) -> bytes | None:
    """Eigene Messung eines Tracks (fuer das Schreiben nach Rekordbox)."""
    conn = db_mod.connect(cfg)
    try:
        row = db_mod.vocals_get(conn, path).get(ORIGIN_TRACKTAB)
    finally:
        conn.close()
    return row["levels"] if row and row["levels"] else None


JOB = VocalsJob()
