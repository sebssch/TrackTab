"""
Neue Dateien in den Bibliotheksordnern -- erster Abnehmer des Datei-
Beobachters (app/fswatch.py).

Sammelt Audiodateien unterhalb von 'library_paths', die die Datenbank noch
nicht kennt (iTunes-Kauf, von Hand in den Ordner gelegt, waehrend die App zu
war). Misst nichts und schreibt nichts in die Datenbank: die Liste ist nur ein
Vorschlag, was ein Scan aufnehmen wuerde (Stufe "nur melden").

Regeln:
  - Kandidat = scanner.is_library_file() (dieselbe Regel wie der Scan).
  - "Fertig" erst, wenn Groesse und Aenderungszeit STABLE_S unveraendert sind
    und die Datei nicht leer ist -- ein Download oder Kopiervorgang meldet
    viele Aenderungen hintereinander und darf nicht halb gelesen werden.
  - Ob die Datenbank die Datei kennt, entscheidet snapshot() beim Abfragen
    (genauer Pfad, sonst db.path_norm_key()). Was ein Scan, ein Import oder
    eine Umbenennung inzwischen aufgenommen hat, faellt dort von selbst heraus;
    niemand muss die Liste aktiv leeren.
  - Die Liste liegt in 'newfiles.json' neben der Datenbank und wird
    geschrieben, BEVOR der Beobachter die Meldungsnummer weiterzaehlt -- sonst
    ginge eine gemeldete, noch nicht aufgenommene Datei beim Beenden verloren.
  - Wiederfinden vor "neu": ist ein Abnehmer fuer verschobene/umbenannte
    Dateien angemeldet (relink_gate, server._NewFilesRelinker), gilt eine
    fertige Datei erst als neu, wenn dieser Lauf sie gesehen hat
    (mark_checked()). Bis dahin zaehlt snapshot() sie unter "waiting" --
    sonst erschiene eine umbenannte Datei kurz als neu und verschwaende nach
    dem Zuordnen wieder. Jede Aenderung der Liste meldet on_change().
  - Ordner zum Abgleichen (erster Start, verlorene Meldungen, neuer
    Bibliotheksordner) laufen ueber iter_files() in einem eigenen Thread
    gegen die Datenbank, ohne Server-Lock (WAL erlaubt paralleles Lesen).
"""
from __future__ import annotations

import json
import os
import threading
import time

from . import config as cfgmod
from . import db as db_mod
from . import errlog
from . import fswatch
from . import scanner

STABLE_S = 4.0
# Obergrenze der Liste -- schuetzt vor einem versehentlich eingehaengten
# Riesenordner; die Liste ist ohnehin nur eine Anzeige.
MAX_PENDING = 20_000


class NewFiles:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._pending: dict[str, dict] = {}
        self._path = None
        self._rev = 0
        self._reconciling = 0
        self._reconcile_lock = threading.Lock()
        self._last_reconcile = 0.0
        # Abnehmer fuer "verschoben statt neu" (server._NewFilesRelinker):
        # on_change() nach jeder Aenderung der Liste, relink_gate haelt nicht
        # gepruefte Dateien aus "fertig" heraus.
        self.on_change = None
        self.relink_gate = False

    # Anbindung --------------------------------------------------------------

    def attach(self, watcher: fswatch.Watcher, cfg: dict) -> None:
        self._path = cfgmod.resolve(cfg["db_path"]).parent / "newfiles.json"
        self._load()
        watcher.subscribe("newfiles", self._roots, self._on_batch)

    @staticmethod
    def _roots() -> list[str]:
        cfg = cfgmod.load()
        if not cfg.get("watch_library", True):
            return []
        return [str(r) for r in (cfg.get("library_paths") or [])]

    # Meldungen --------------------------------------------------------------

    def _on_batch(self, batch: fswatch.Batch) -> None:
        cfg = cfgmod.load()
        changed = False
        with self._lock:
            for p in batch.gone:
                p = _library_form(cfg, p)
                if self._pending.pop(p, None) is not None:
                    changed = True
            for p in batch.paths:
                p = _library_form(cfg, p)
                if scanner.is_library_file(cfg, p) and self._note(p):
                    changed = True
            if changed:
                self._rev += 1
        if changed:
            self._save()
            self._notify()
        if batch.rescan:
            self.reconcile(sorted(batch.rescan))

    def _notify(self) -> None:
        cb = self.on_change
        if cb is not None:
            try:
                cb()
            except Exception as exc:                 # noqa: BLE001
                errlog.log("newfiles: on_change", exc)

    def _note(self, path: str) -> bool:
        """Unter self._lock. True, wenn sich die Liste geaendert hat."""
        try:
            st = os.stat(path)
        except OSError:
            return self._pending.pop(path, None) is not None
        old = self._pending.get(path)
        sig = [st.st_size, st.st_mtime]
        if old is not None and old["sig"] == sig:
            return False
        if old is None and len(self._pending) >= MAX_PENDING:
            return False
        now = time.time()
        self._pending[path] = {"seen": old["seen"] if old else now,
                               "sig": sig, "changed": now}
        return True

    def add_found(self, paths: list[str]) -> int:
        """Vom Scan gefundene Dateien ohne DB-Zeile vormerken (jobs.run_scan()
        mit defer_new): sie erscheinen unter "Neue Dateien", auch bei
        abgeschaltetem Beobachter. Gelten als fertig geschrieben (der Scan hat
        sie gerade gelesen), warten also nicht STABLE_S. Liefert die Zahl."""
        if not paths:
            return 0
        cfg = cfgmod.load()
        added = 0
        with self._lock:
            for p in paths:
                p = _library_form(cfg, p)
                if self._note(p):
                    added += 1
                    entry = self._pending.get(p)
                    if entry:
                        entry["changed"] = min(entry["changed"], entry["sig"][1])
            if added:
                self._rev += 1
        if added:
            self._save()
            self._notify()
        return added

    def settings_changed(self, old: dict, new: dict) -> None:
        """Nach dem Speichern der Einstellungen. Neue Ordner bekommt der
        Beobachter selbst mit (Batch.rescan nach refresh()); geaenderte
        Endungen oder ausgeschlossene Ordner erzeugen dagegen keine einzige
        FSEvents-Meldung -- die Dateien lagen ja schon da. Dann alles abgleichen."""
        keys = ("extensions", "exclude_dirs")
        if not new.get("watch_library", True):
            return
        if any(sorted(map(str.lower, old.get(k) or [])) != sorted(map(str.lower, new.get(k) or []))
               for k in keys) or (new.get("watch_library", True) and not old.get("watch_library", True)):
            self.reconcile()

    # Abgleich ---------------------------------------------------------------

    def reconcile(self, dirs: list[str] | None = None) -> None:
        """Ordner im Hintergrund gegen die Datenbank abgleichen (None = alle
        Bibliotheksordner). Laeuft hoechstens einmal gleichzeitig."""
        threading.Thread(target=self._reconcile, args=(dirs,),
                         name="newfiles-reconcile", daemon=True).start()

    def _reconcile(self, dirs: list[str] | None) -> None:
        with self._reconcile_lock:
            with self._lock:
                self._reconciling += 1
            try:
                cfg = cfgmod.load()
                roots = [_library_form(cfg, d) for d in dirs] if dirs else None
                found = {p for p, _s, _m in scanner.iter_files(cfg, roots)}
                known = _known(cfg, found)
                missing = [p for p in found if p not in known]
                scope = roots or [os.path.expanduser(str(r))
                                  for r in cfg.get("library_paths") or []]
                with self._lock:
                    changed = False
                    for p in list(self._pending):
                        if any(p == r or p.startswith(r.rstrip("/") + "/")
                               for r in scope) and p not in found:
                            del self._pending[p]
                            changed = True
                    for p in missing:
                        changed |= self._note(p)
                    if changed:
                        self._rev += 1
                    self._last_reconcile = time.time()
                if changed:
                    self._save()
                    self._notify()
            except Exception as exc:                 # noqa: BLE001
                errlog.log("newfiles: Abgleich", exc)
            finally:
                with self._lock:
                    self._reconciling -= 1

    # Abfrage ----------------------------------------------------------------

    def listed(self) -> set[str]:
        """Alle gerade gelisteten Pfade (auch noch nicht stabile) -- Freigabe
        fuer /api/new-files/ingest."""
        with self._lock:
            return set(self._pending)

    def _states(self) -> tuple[list[tuple[float, str, bool]], int]:
        """Fertige Dateien [(seen, pfad, geprueft)] und Zahl der noch nicht
        stabilen. Raeumt dabei auf, was es nicht mehr gibt oder die Datenbank
        kennt."""
        cfg = cfgmod.load()
        with self._lock:
            items = dict(self._pending)
        if not items:
            return [], 0
        known = _known(cfg, set(items))
        now = time.time()
        ready: list[tuple[float, str, bool]] = []
        waiting = 0
        drop: list[str] = []
        restat: dict[str, list] = {}
        for p, e in items.items():
            # Bekannt, oder nach geaenderten Einstellungen kein Kandidat mehr
            # (Ordner entfernt, Endung/Ordner ausgeschlossen).
            if p in known or not scanner.is_library_file(cfg, p):
                drop.append(p)
                continue
            try:
                st = os.stat(p)
            except OSError:
                drop.append(p)
                continue
            sig = [st.st_size, st.st_mtime]
            if sig != e["sig"]:
                restat[p] = sig
                waiting += 1
            elif st.st_size == 0 or now - e["changed"] < STABLE_S:
                waiting += 1
            else:
                ready.append((e["seen"], p, bool(e.get("checked"))))
        if drop or restat:
            with self._lock:
                for p in drop:
                    self._pending.pop(p, None)
                for p, sig in restat.items():
                    if p in self._pending:
                        # Geaendert: neu pruefen (eine andere Datei als vorher).
                        self._pending[p].update(sig=sig, changed=now, checked=False)
                if drop:
                    self._rev += 1
            self._save()
        return ready, waiting

    def snapshot(self, limit: int = 200) -> dict:
        """Aktueller Stand fuer die Oberflaeche: fertige neue Dateien (neueste
        zuerst, hoechstens limit Pfade), Zahl der noch nicht stabilen bzw. noch
        nicht auf "verschoben" gepruefte (waiting), Revision."""
        ready, waiting = self._states()
        if self.relink_gate:
            shown = [(t, p) for t, p, checked in ready if checked]
            waiting += len(ready) - len(shown)
        else:
            shown = [(t, p) for t, p, _c in ready]
        shown.sort(reverse=True)
        return self._result([p for _t, p in shown[:limit]], waiting, total=len(shown))

    def relink_pool(self) -> tuple[list[str], list[str], int]:
        """Fuer server._NewFilesRelinker: (alle fertigen Pfade, davon noch nicht
        gepruefte, Zahl der noch nicht stabilen)."""
        ready, waiting = self._states()
        return ([p for _t, p, _c in ready], [p for _t, p, c in ready if not c], waiting)

    def unchecked(self) -> int:
        """Gelistete Dateien, die der Wiederfinden-Lauf noch nicht gesehen hat."""
        with self._lock:
            return sum(1 for e in self._pending.values() if not e.get("checked"))

    def mark_checked(self, paths: list[str]) -> None:
        if not paths:
            return
        with self._lock:
            for p in paths:
                e = self._pending.get(p)
                if e is not None:
                    e["checked"] = True
            self._rev += 1
        self._save()

    def mark_all_checked(self) -> None:
        """Rueckfall, wenn die Pruefung selbst scheitert (ohne Datenbank)."""
        with self._lock:
            for e in self._pending.values():
                e["checked"] = True
            self._rev += 1
        self._save()

    def _result(self, paths: list[str], waiting: int, total: int = 0) -> dict:
        with self._lock:
            return {"count": total, "paths": paths, "waiting": waiting,
                    "rev": self._rev, "reconciling": self._reconciling > 0,
                    "last_reconcile": self._last_reconcile}

    # Zustand ----------------------------------------------------------------

    def _load(self) -> None:
        try:
            data = json.loads(self._path.read_text("utf-8"))
        except (OSError, ValueError):
            return
        pend = data.get("pending") if isinstance(data, dict) else None
        if isinstance(pend, dict):
            with self._lock:
                self._pending = {p: e for p, e in pend.items()
                                 if isinstance(e, dict) and "sig" in e}

    def _save(self) -> None:
        if self._path is None:
            return
        with self._lock:
            text = json.dumps({"pending": self._pending})
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            cfgmod.atomic_write_text(self._path, text, fsync=False)
        except OSError as exc:
            errlog.log("newfiles: speichern", exc)


def _library_form(cfg: dict, path: str) -> str:
    """FSEvents meldet aufgeloeste Pfade (Ziel eines Symlinks, /private/...),
    die Datenbank fuehrt sie so, wie der Scan sie unter 'library_paths' fand.
    Hier auf diese Schreibweise zurueckfuehren."""
    for root in cfg.get("library_paths") or []:
        given = os.path.expanduser(str(root)).rstrip("/")
        real = os.path.realpath(given).rstrip("/")
        if real != given and (path == real or path.startswith(real + "/")):
            return given + path[len(real):]
    return path


def _known(cfg: dict, paths: set[str]) -> set[str]:
    """Teilmenge von paths, die eine files-Zeile hat (genau, sonst ueber
    db.path_norm_key(): Gross/Klein und NFC/NFD)."""
    if not paths:
        return set()
    conn = db_mod.connect(cfg)
    try:
        if len(paths) <= 500:
            hit: set[str] = set()
            plist = list(paths)
            for i in range(0, len(plist), 400):
                chunk = plist[i:i + 400]
                q = "SELECT path FROM files WHERE path IN (%s)" % ",".join("?" * len(chunk))
                hit.update(r[0] for r in conn.execute(q, chunk))
            rest = paths - hit
            if not rest:
                return hit
        else:
            hit, rest = set(), paths
        norm = {db_mod.path_norm_key(r[0]) for r in conn.execute("SELECT path FROM files")}
        return hit | {p for p in rest if db_mod.path_norm_key(p) in norm}
    finally:
        conn.close()
