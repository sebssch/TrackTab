"""
Stem-Trennung in einem eigenen Prozess, der nach Leerlauf endet.

Grund ist der Speicher: die Demucs-Sitzungen (stems._sessions()) belegen mit
CPU rund 760 MB (4 Sitzungen, gemessen), und onnxruntime gibt den Grossteil
davon auch nach stems._drop_sessions() nicht ans System zurueck (gemessen:
nur ~355 MB). Im Serverprozess blieb das bis zum Beenden der App liegen.
Endet der Unterprozess, ist alles wieder frei.

Der Prozess bleibt IDLE_S nach dem letzten Auftrag bestehen, damit mehrere
Trennungen hintereinander nicht jedes Mal neu vorbereiten (CoreML aus dem
Cache ~11 s). Beendet wird er nur vom Elternprozess (Timer unter _lock),
nie von sich aus -- sonst koennte er genau in dem Moment gehen, in dem ein
neuer Auftrag geschickt wird.

Protokoll (Pipe, pickle):
  Eltern -> Kind  ("job", auftrag) | ("quit",)
  (auftrag["kind"] == "vocals" -> stemjob.vocal_activity(), sonst render_previews())
  Kind -> Eltern  ("phase", "prepare") | ("backend", name) |
                  ("progress", 0..1) | ("done", previews, cpu_forced) |
                  ("cancelled",) | ("error", text)
Abbruch ueber ein gemeinsames Event (stems.separate_array() fragt es je
Abschnitt aus mehreren Threads ab -- eine Pipe waere dafuer nicht sicher).

Laesst sich kein Prozess starten, rechnet run() wie frueher im eigenen
Prozess (_run_inline()).
"""
from __future__ import annotations

import multiprocessing as mp
import threading

IDLE_S = 300.0                 # Sekunden ohne Auftrag, dann endet der Prozess
_POLL_S = 0.2                  # so oft wird beim Warten der Abbruch geprueft


def _child_main(conn, cancel, base_override, cpu_forced: bool) -> None:
    """Einstieg des Unterprozesses (module-level, sonst nicht per spawn
    startbar). Laeuft, bis "quit" kommt oder die Pipe zugeht."""
    from . import config as cfgmod
    if base_override is not None:
        # Eigene Instanz (config.use_base_dir()): ein gespawnter Prozess erbt
        # die Umstellung nicht, das Modell laege sonst im falschen Ordner.
        cfgmod.use_base_dir(base_override)
    from . import stemjob, stems
    if cpu_forced:
        stems._drop_sessions(cpu_forced=True)
    while True:
        try:
            msg = conn.recv()
        except (EOFError, OSError):
            return
        if not msg or msg[0] != "job":
            return
        job = msg[1]
        try:
            if not stems.is_prepared():
                conn.send(("phase", "prepare"))
            conn.send(("backend", stems.prepare()))
            # Auftragsart: Stem-Vorschau (Vorgabe) oder Vocal-Leiste (vocals.measure()).
            run = stemjob.vocal_activity if job.get("kind") == "vocals" else stemjob.render_previews
            previews = run(job, progress=lambda f: conn.send(("progress", f)),
                           cancel=cancel.is_set)
            conn.send(("done", previews, bool(stems._POOL["cpu_forced"])))
        except stems.Cancelled:
            conn.send(("cancelled",))
        except Exception as exc:                       # noqa: BLE001
            # Der Traceback gibt es nur hier im Unterprozess -- zum Elternprozess geht
            # nur der Text. Deshalb hier ins Fehlerprotokoll.
            try:
                from . import errlog
                errlog.log(f"Stem-Prozess ({job.get('kind') or 'preview'})", exc)
            except Exception:                          # noqa: BLE001
                pass
            conn.send(("error", str(exc)[:300] or exc.__class__.__name__))
        finally:
            job = None


class _StemWorker:
    def __init__(self) -> None:
        self._lock = threading.Lock()          # ein Auftrag zur Zeit + Prozessverwaltung
        self._proc = None
        self._conn = None
        self._cancel = None
        self._timer: threading.Timer | None = None
        self._cpu_forced = False               # CoreML lieferte Unbrauchbares: bleibt so
        self._stale = False                    # nach dem laufenden Auftrag beenden

    # -- Prozess ------------------------------------------------------------
    def _ensure(self) -> bool:
        if self._proc is not None and self._proc.is_alive():
            return True
        self._close()
        from . import config as cfgmod
        try:
            ctx = mp.get_context("spawn")
            parent, child = ctx.Pipe()
            cancel = ctx.Event()
            proc = ctx.Process(target=_child_main, name="tracktab-stems", daemon=True,
                               args=(child, cancel, cfgmod._BASE_OVERRIDE, self._cpu_forced))
            proc.start()
            child.close()
        except Exception:                              # noqa: BLE001
            return False
        self._proc, self._conn, self._cancel = proc, parent, cancel
        return True

    def _close(self) -> None:
        conn, proc = self._conn, self._proc
        self._proc = self._conn = self._cancel = None
        if conn is not None:
            try:
                conn.send(("quit",))
            except Exception:                          # noqa: BLE001
                pass
            try:
                conn.close()
            except Exception:                          # noqa: BLE001
                pass
        if proc is not None:
            proc.join(timeout=5)
            if proc.is_alive():
                proc.terminate()
                proc.join(timeout=2)

    def _arm_idle(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
        self._timer = threading.Timer(IDLE_S, self._idle_stop)
        self._timer.daemon = True
        self._timer.start()

    def _idle_stop(self) -> None:
        # Laeuft gerade ein Auftrag, haelt er _lock -- dann nichts tun, sein
        # Ende stellt den Timer neu.
        if not self._lock.acquire(blocking=False):
            return
        try:
            self._close()
        finally:
            self._lock.release()

    def stop(self) -> None:
        """Prozess beenden (Modell entfernt/neu geladen). Laeuft gerade ein
        Auftrag, endet der Prozess direkt danach -- nicht darauf warten, der
        Aufrufer ist ein Server-Thread."""
        if not self._lock.acquire(blocking=False):
            self._stale = True
            return
        try:
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None
            self._close()
        finally:
            self._lock.release()

    def is_running(self) -> bool:
        proc = self._proc
        return proc is not None and proc.is_alive()

    # -- Auftrag ------------------------------------------------------------
    def run(self, job: dict, progress=None, cancel=None, on_phase=None,
            on_backend=None) -> dict:
        """Trennt im Unterprozess und schreibt die Vorschau-Dateien
        (stemjob.render_previews()). Liefert deren Beschreibung. Wirft
        stems.Cancelled oder RuntimeError."""
        from . import stems
        with self._lock:
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None
            try:
                if not self._ensure():
                    return _run_inline(job, progress, cancel, on_phase, on_backend)
                self._cancel.clear()
                try:
                    self._conn.send(("job", job))
                except (OSError, EOFError, BrokenPipeError):
                    self._close()
                    raise RuntimeError("Stem-Prozess nicht erreichbar")
                # Eingangssignal im Elternprozess freigeben (auch beim Aufrufer,
                # der dasselbe dict haelt) -- der Unterprozess hat seine Kopie.
                job.pop("mix", None)
                while True:
                    try:
                        if not self._conn.poll(_POLL_S):
                            if cancel and cancel():
                                self._cancel.set()
                            if not self._proc.is_alive():
                                raise EOFError
                            continue
                        msg = self._conn.recv()
                    except (EOFError, OSError):
                        self._close()
                        raise RuntimeError("Stem-Prozess unerwartet beendet")
                    kind = msg[0]
                    if kind == "progress":
                        if progress:
                            progress(msg[1])
                    elif kind == "phase":
                        if on_phase:
                            on_phase(msg[1])
                    elif kind == "backend":
                        if on_backend:
                            on_backend(msg[1])
                    elif kind == "done":
                        self._cpu_forced = self._cpu_forced or bool(msg[2])
                        return msg[1]
                    elif kind == "cancelled":
                        raise stems.Cancelled()
                    elif kind == "error":
                        raise RuntimeError(msg[1])
            finally:
                if self._stale:
                    self._stale = False
                    self._close()
                elif self._proc is not None:
                    self._arm_idle()


def _run_inline(job: dict, progress, cancel, on_phase, on_backend) -> dict:
    """Rueckfall ohne Unterprozess: wie vor dem Umbau im eigenen Prozess."""
    from . import stemjob, stems
    if not stems.is_prepared() and on_phase:
        on_phase("prepare")
    backend = stems.prepare()
    if on_backend:
        on_backend(backend)
    run = stemjob.vocal_activity if job.get("kind") == "vocals" else stemjob.render_previews
    return run(job, progress=progress, cancel=cancel)


WORKER = _StemWorker()
