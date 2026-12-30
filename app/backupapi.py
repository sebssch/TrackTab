"""
Endpunkte fuer das komplette Backup (/api/fullbackup/*, fullbackup.py) und das
Einlesen bzw. den Umzug (/api/migrate/*, migrate.py). Mixin fuer server._Handler;
Herkunft und Zugriff prueft der Verteiler dort, bevor hier etwas laeuft.

Ordner und Dateien kommen ausschliesslich aus der nativen Auswahl, nie als Pfad vom
Client: er bekommt fuer einen gewaehlten Ordner nur eine Nummer (_PICKED). Einen Stand
waehlt er ueber Plan und Namen (fullbackup.list_sets()).
"""
from __future__ import annotations

import contextlib
import json
import os
import subprocess
import threading
import uuid
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import config as cfgmod
from . import errlog
from . import fullbackup as fb
from . import media
from . import migrate
from . import settings as settings_mod

# So viele Zeilen je Liste gehen an die Oberflaeche, die Zahl daneben stimmt immer.
_SHOWN = 200
_BODY_BYTES = 5_000_000
# Haelt die Schritte eines Umzugs auseinander (neu geladene Seite, zweites Fenster),
# siehe _move_step(). So lange wartet ein Schritt auf den vorigen (schnelle Klicks).
_MOVE_LOCK = threading.Lock()
_MOVE_WAIT = 2.0
# In der nativen Auswahl gewaehlte Sicherungsordner: {Nummer: Ordner}, nur die letzten.
_PICKED: dict[str, str] = {}
_PICKED_MAX = 20


def _short(result: dict) -> dict:
    """Listen kuerzen und ihre volle Laenge danebenstellen ({name: {"count", "items"}})."""
    return {k: {"count": len(v), "items": v[:_SHOWN]} if isinstance(v, list) else v
            for k, v in result.items()}


def _short_diff(diff: dict) -> dict:
    return {**diff, "tracks": _short(diff["tracks"]), "playlists": _short(diff["playlists"])}


@contextlib.contextmanager
def _move_step():
    """Um jeden Schritt, der die Umzugssitzung schreibt: Schritte innerhalb einer Anfrage
    ganz, Jobs nur beim Start -- solange einer laeuft, kommt kein anderer Schritt herein.
    Nie um ein Auswahlfenster."""
    if not _MOVE_LOCK.acquire(timeout=_MOVE_WAIT):
        raise fb.BackupError("move_busy", "Bitte warten, bis der laufende Schritt fertig ist.")
    try:
        if fb.JOB.is_running() and fb.JOB.state.get("kind") == "migrate":
            raise fb.BackupError("move_busy", "Bitte warten, bis der laufende Schritt fertig ist.")
        yield
    finally:
        _MOVE_LOCK.release()


class BackupApi:
    # Zuletzt in der nativen Auswahl gewaehltes Backup (migrate.inspect()).
    _move_source: dict | None = None

    def _scan_busy(self) -> bool:
        raise NotImplementedError

    def _after_move(self, cfg: dict, remeasure: list[str]) -> None:
        raise NotImplementedError

    # ── Verteiler ─────────────────────────────────────────────────────────
    _GET = {"/api/fullbackup/status": "_get_fullbackup_status",
            "/api/fullbackup/estimate": "_get_fullbackup_estimate",
            "/api/migrate/status": "_get_migrate_status",
            "/api/migrate/browser": "_get_migrate_browser"}
    _POST = {"/api/fullbackup/folder": "_post_fullbackup_folder",
             "/api/fullbackup/plan": "_post_fullbackup_plan",
             "/api/fullbackup/plan-delete": "_post_fullbackup_plan_delete",
             "/api/fullbackup/start": "_post_fullbackup_start",
             "/api/fullbackup/once": "_post_fullbackup_once",
             "/api/fullbackup/answer": "_post_fullbackup_answer",
             "/api/fullbackup/seen": "_post_fullbackup_seen",
             "/api/fullbackup/cancel": "_post_fullbackup_cancel",
             "/api/fullbackup/verify": "_post_fullbackup_verify",
             "/api/fullbackup/compare": "_post_fullbackup_compare",
             "/api/fullbackup/delete": "_post_fullbackup_delete",
             "/api/fullbackup/reveal": "_post_fullbackup_reveal",
             "/api/fullbackup/browser": "_post_fullbackup_browser",
             "/api/migrate/pick": "_post_migrate_pick",
             "/api/migrate/prepare": "_post_migrate_prepare",
             "/api/migrate/root": "_post_migrate_root",
             "/api/migrate/copy": "_post_migrate_copy",
             "/api/migrate/match": "_post_migrate_match",
             "/api/migrate/resolve": "_post_migrate_resolve",
             "/api/migrate/apply": "_post_migrate_apply",
             "/api/migrate/rekordbox-plan": "_post_migrate_rekordbox_plan",
             "/api/migrate/rekordbox-apply": "_post_migrate_rekordbox_apply",
             "/api/migrate/compare": "_post_migrate_compare",
             "/api/migrate/finish": "_post_migrate_finish"}

    def _backup_route(self, table: dict, route: str) -> bool:
        name = table.get(route)
        if name is None:
            return False
        try:
            if table is self._POST:
                # Immer lesen, auch wenn der Endpunkt nichts erwartet: ein liegen
                # gebliebener Koerper verdirbt bei Keep-Alive die naechste Anfrage.
                self._payload = self._args(_BODY_BYTES)
            getattr(self, name)()
        except fb.BackupError as exc:
            self._json({"ok": False, "error": str(exc), "code": exc.code, "info": exc.info}, 409)
        return True

    def _args(self, limit: int) -> dict:
        if not int(self.headers.get("Content-Length") or 0):
            return {}                                    # leerer Koerper ist erlaubt
        try:
            data = json.loads(self._body(limit).decode("utf-8"))
        except ValueError as exc:
            raise fb.BackupError("request", f"Ungültige Anfrage: {exc}") from exc
        return data if isinstance(data, dict) else {}

    def _run_job(self, kind: str, fn, cfg: dict, name: str = "") -> None:
        if not fb.JOB.start(kind, fn, cfg, name=name):
            raise fb.BackupError("busy", "Es läuft schon ein Backup oder eine Prüfung.")
        self._json({"ok": True})

    def _plan(self) -> dict:
        """cfg des Plans, den der Client nennt."""
        return fb.plan_cfg(cfgmod.load(), str(self._payload.get("plan") or ""))

    @staticmethod
    def _set_folder(cfg: dict, name: str) -> Path:
        for item in fb.list_sets(fb.machine_dir(cfg)):
            if item["name"] == name:
                return Path(item["path"])
        raise fb.BackupError("no_set", "Diesen Stand gibt es nicht mehr.")

    def _picked(self) -> str:
        folder = _PICKED.get(str(self._payload.get("folder") or ""))
        if not folder:
            raise fb.BackupError("unset", "Es ist kein Sicherungsordner gewählt.")
        return folder

    @staticmethod
    def _plan_idle(plan_id: str) -> None:
        if fb.JOB.is_running() and fb.JOB.state.get("plan") == plan_id:
            raise fb.BackupError("busy", "Es läuft schon ein Backup oder eine Prüfung.")

    # ── Komplettes Backup ─────────────────────────────────────────────────
    def _get_fullbackup_status(self) -> None:
        cfg = cfgmod.load()
        state = fb.status(cfg)
        result = state["job"].get("result")
        if isinstance(result, dict) and "playlists" in result:      # Vergleich
            state["job"]["result"] = _short_diff(result)
        self._json({"ok": True, **state, "moving": migrate.active(cfg)})

    def _get_fullbackup_estimate(self) -> None:
        self._json({"ok": True, **fb.estimate(cfgmod.load())})

    def _post_fullbackup_folder(self) -> None:
        """Ordner fuer einen Plan oder ein einmaliges Backup waehlen. Gespeichert wird hier nichts."""
        cfg = cfgmod.load()
        chosen = media.choose_folders("Sicherungsordner wählen")
        if not chosen:
            self._json({"ok": True, "cancelled": True})
            return
        folder = chosen[0]
        fb.check_new_folder(cfg, folder, str(self._payload.get("plan") or ""), bool(self._payload.get("once")))
        token = uuid.uuid4().hex
        _PICKED[token] = folder
        while len(_PICKED) > _PICKED_MAX:
            _PICKED.pop(next(iter(_PICKED)))
        self._json({"ok": True, "folder": token, "path": folder,
                    "name": fb._volume_of(folder) or os.path.basename(folder.rstrip("/"))})

    def _post_fullbackup_plan(self) -> None:
        """Plan anlegen (ohne id) oder aendern. Der Ordner bleibt, wenn kein neuer gewaehlt ist."""
        cfg = cfgmod.load()
        plan_id = str(self._payload.get("id") or "")
        old = next((p for p in fb.plans(cfg) if p["id"] == plan_id), None)
        if plan_id and old is None:
            raise fb.BackupError("no_plan", "Diesen Backup-Plan gibt es nicht mehr.")
        if old:
            self._plan_idle(plan_id)
        folder = self._picked() if self._payload.get("folder") or not old else old["folder"]
        plan_id = plan_id or f"bp_{uuid.uuid4().hex[:10]}"
        fresh = not old or folder != old["folder"] or bool(self._payload.get("folder"))
        if fresh:
            fb.check_new_folder(cfg, folder, plan_id)
        try:
            plan = {"id": plan_id, "folder": folder, **settings_mod.validate_backup_plan(self._payload)}
            settings_mod.save_backup_plan(plan)
        except ValueError as exc:
            raise fb.BackupError("plan", str(exc)) from exc
        if fresh:
            fb.remember_folder(fb.for_plan(cfgmod.load(), plan), folder)
        fb.SCHEDULER.drop_ask(plan_id)
        if old and any(plan[k] != old[k] for k in ("interval", "weekday", "time")):
            # Verschoben oder uebersprungen war ein Termin des alten Rhythmus.
            fb.update_state(fb.for_plan(cfgmod.load(), plan), retry_at=0)
        self._json({"ok": True, "id": plan_id})

    def _post_fullbackup_plan_delete(self) -> None:
        """Nur den Plan; seine Backups bleiben auf der Platte (Rueckfrage stellt der Client)."""
        plan_id = str(self._payload.get("plan") or "")
        self._plan()
        self._plan_idle(plan_id)
        settings_mod.delete_backup_plan(plan_id)
        fb.forget_plan(cfgmod.load(), plan_id)
        fb.SCHEDULER.drop_ask(plan_id)
        self._json({"ok": True})

    def _may_start(self, cfg: dict) -> None:
        if self._scan_busy():
            raise fb.BackupError("scan", "Es läuft noch ein Scan. Bitte danach sichern.")
        if migrate.active(cfg):
            raise fb.BackupError("moving", "Während eines Umzugs ist kein Backup möglich.")

    def _post_fullbackup_start(self) -> None:
        """Einen Plan sofort ausfuehren, immer mit seinen gespeicherten Einstellungen."""
        self._may_start(cfgmod.load())
        cfg = self._plan()
        fb._require_target(cfg)
        if not fb.start_backup(cfg, {"allow_missing": bool(self._payload.get("allow_missing"))}):
            raise fb.BackupError("busy", "Es läuft schon ein Backup oder eine Prüfung.")
        self._json({"ok": True})

    def _post_fullbackup_once(self) -> None:
        cfg = cfgmod.load()
        self._may_start(cfg)
        folder = self._picked()
        fb.check_new_folder(cfg, folder, once=True)
        given = {k: bool(self._payload.get(k)) for k in ("rekordbox", "music", "training")}
        if not fb.start_once(cfg, folder, given):
            raise fb.BackupError("busy", "Es läuft schon ein Backup oder eine Prüfung.")
        self._json({"ok": True})

    def _post_fullbackup_answer(self) -> None:
        """Antwort auf die Nachfrage vor einem faelligen Backup (fb.Scheduler.answer())."""
        action = str(self._payload.get("action") or "")
        cfg = self._plan()
        if action == "now":
            self._may_start(cfgmod.load())
            fb._require_target(cfg)
        until = fb.SCHEDULER.answer(cfg, action)
        if action == "now" and not fb.start_backup(cfg, scheduled=True, by_user=True):
            raise fb.BackupError("busy", "Es läuft schon ein Backup oder eine Prüfung.")
        self._json({"ok": True, "next": until})

    def _post_fullbackup_seen(self) -> None:
        """OK unter der Meldung zum letzten gescheiterten Lauf."""
        fb.acknowledge(self._plan())
        self._json({"ok": True})

    def _post_fullbackup_cancel(self) -> None:
        fb.JOB.cancel()
        self._json({"ok": True})

    def _post_fullbackup_verify(self) -> None:
        cfg = self._plan()
        folder = self._set_folder(cfg, str(self._payload.get("name") or ""))
        self._run_job("verify", lambda p, c: fb.verify(folder, p, c), cfg, folder.name)

    def _post_fullbackup_compare(self) -> None:
        cfg = self._plan()
        folder = self._set_folder(cfg, str(self._payload.get("name") or ""))
        self._run_job("compare", lambda p, c: fb.compare_rekordbox(cfg, folder), cfg, folder.name)

    def _post_fullbackup_delete(self) -> None:
        """Einen Stand endgueltig loeschen (Rueckfrage stellt der Client)."""
        if migrate.active(cfgmod.load()):                # der Umzug liest evtl. noch daraus
            raise fb.BackupError("moving_delete", "Während eines Umzugs lässt sich kein Backup löschen.")
        if fb.JOB.is_running():
            raise fb.BackupError("busy", "Es läuft schon ein Backup oder eine Prüfung.")
        fb.delete_set(self._plan(), str(self._payload.get("name") or ""))
        self._json({"ok": True})

    def _post_fullbackup_reveal(self) -> None:
        cfg = self._plan()
        folder = fb._require_target(cfg)
        machine = fb.machine_dir(cfg)
        # -R zeigt den Ordner nur an. Ohne startete ein Ordner "Name.app" als Programm.
        subprocess.run(["open", "-R", str(machine if machine.is_dir() else folder)], check=False, timeout=10)
        self._json({"ok": True})

    def _post_fullbackup_browser(self) -> None:
        """Was nur im Browser liegt (localStorage), fuer das naechste Backup ablegen."""
        items = self._payload.get("items")
        browser = str(self._payload.get("browser") or "")[:64]
        if isinstance(items, dict) and browser:
            clean = migrate.clean_browser(items)
            fb.remember_browser(cfgmod.load(), browser, clean)
        self._json({"ok": True})

    # ── Einlesen und Umzug ────────────────────────────────────────────────
    @staticmethod
    def _shown(value) -> int:
        """Wie viele Zeilen der Client sehen will ("weitere anzeigen")."""
        try:
            return max(_SHOWN, int(value or 0))
        except (TypeError, ValueError):
            return _SHOWN

    def _move_state(self, cfg: dict, shown: int = _SHOWN) -> dict:
        data = migrate.session(cfg)
        if data is None:
            return {"active": False}
        info = data.get("info") or {}
        out = {"active": True, **{k: data.get(k) for k in
               ("phase", "roots", "parts", "result", "report", "rekordbox", "decided", "safety")},
               "source": info.get("source"), "versions": (info.get("manifest") or {}).get("versions")}
        if data.get("phase") == "swapped":       # abgebrochen: derselbe Knopf macht dort weiter
            out["phase"] = "matched"
        if out["phase"] == "matched":
            out.update(migrate.details(cfg, shown))
        return out

    def _get_migrate_status(self) -> None:
        shown = self._shown((parse_qs(urlparse(self.path).query).get("show") or [""])[0])
        self._json({"ok": True, "job": fb.JOB.snapshot(), "ask": fb.SCHEDULER.ask(),
                    "move": self._move_state(cfgmod.load(), shown)})

    def _get_migrate_browser(self) -> None:
        self._json({"ok": True, "items": migrate.browser_state(cfgmod.load())})

    def _post_migrate_pick(self) -> None:
        args = self._payload
        if args.get("name"):
            source = str(self._set_folder(self._plan(), str(args["name"])))
        elif args.get("kind") == "file":
            source = media.choose_single_file("Backup-Datei wählen")
        else:
            source = (media.choose_folders("Ordner des Backups wählen") or [None])[0]
        if not source:
            self._json({"ok": True, "cancelled": True})
            return
        info = migrate.inspect(source)
        BackupApi._move_source = info
        manifest = info["manifest"] or {}
        # Nur ein Hinweis: die TrackTab-Daten lassen sich trotzdem uebernehmen.
        rb = migrate.rekordbox_version(cfgmod.load(), manifest) if info["rekordbox"] else None
        self._json({"ok": True, "source": info["set"] or info["tracktab"] or info["db"],
                    "created": manifest.get("created"), "machine": manifest.get("machine"),
                    "versions": manifest.get("versions"), "parts": manifest.get("parts"), "rb_version": rb,
                    "has": {k: bool(info[k]) for k in ("tracktab", "rekordbox", "music", "db")}})

    def _post_migrate_prepare(self) -> None:
        cfg, info = cfgmod.load(), BackupApi._move_source
        if info is None:
            raise fb.BackupError("wrong_step", "Bitte zuerst ein Backup wählen.")
        if self._scan_busy():
            raise fb.BackupError("scan", "Es läuft noch ein Scan. Bitte erst danach einlesen.")

        def job(progress, cancelled):
            migrate.prepare(cfg, info, progress, cancelled)
            return {}
        self._run_move_job(job, cfg)

    def _run_move_job(self, fn, cfg: dict) -> None:
        with _move_step():
            started = fb.JOB.start("migrate", fn, cfg)
        if not started:
            raise fb.BackupError("busy", "Es läuft schon ein Backup oder eine Prüfung.")
        self._json({"ok": True})

    def _index(self, args: dict, cfg: dict) -> tuple[int, float | None]:
        """Nummer des Ordners und die Sitzung ("started"), zu der sie gehoert."""
        data = migrate.session(cfg) or {}
        index = args.get("index")
        if not isinstance(index, int) or not 0 <= index < len(data.get("roots") or []):
            raise fb.BackupError("request", "Unbekannter Ordner")
        return index, data.get("started")

    @staticmethod
    def _same_move(cfg: dict, started: float | None) -> None:
        """Waehrend das Auswahlfenster offen war, kann ein anderes Fenster den Umzug
        beendet und einen neuen begonnen haben: dann meint die Nummer einen anderen Ordner."""
        if (migrate.session(cfg) or {}).get("started") != started:
            raise fb.BackupError("wrong_step", "Dieser Umzug ist schon beendet.")

    def _post_migrate_root(self) -> None:
        cfg = cfgmod.load()
        index, started = self._index(self._payload, cfg)
        chosen = media.choose_folders("Neuen Musikordner wählen")
        if chosen:
            with _move_step():
                self._same_move(cfg, started)
                migrate.set_root(cfg, index, chosen[0])
        self._json({"ok": True, "cancelled": not chosen, "move": self._move_state(cfg)})

    def _post_migrate_copy(self) -> None:
        cfg = cfgmod.load()
        index, started = self._index(self._payload, cfg)
        chosen = media.choose_folders("Wohin soll die Musik kopiert werden?")
        if not chosen:
            self._json({"ok": True, "cancelled": True})
            return

        def job(progress, cancelled):
            self._same_move(cfg, started)
            return {"copy": migrate.copy_music(cfg, index, chosen[0], progress, cancelled)}
        self._run_move_job(job, cfg)

    def _post_migrate_match(self) -> None:
        cfg = cfgmod.load()
        self._run_move_job(lambda p, c: {"match": migrate.match(cfg, p, c)}, cfg)

    def _post_migrate_resolve(self) -> None:
        cfg = cfgmod.load()
        args = self._payload
        with _move_step():
            if args.get("single"):                       # alle mit genau einem Vorschlag
                migrate.resolve_single(cfg)
            else:
                migrate.resolve(cfg, {str(k): (str(v) if v else None)
                                      for k, v in (args.get("choices") or {}).items()})
        self._json({"ok": True, "move": self._move_state(cfg, self._shown(args.get("show")))})

    def _post_migrate_apply(self) -> None:
        args = self._payload
        cfg = cfgmod.load()
        with _move_step():
            if fb.JOB.is_running():
                raise fb.BackupError("busy", "Bitte warten, bis der laufende Schritt fertig ist.")
            if self._scan_busy():
                raise fb.BackupError("scan", "Es läuft noch ein Scan. Bitte danach noch einmal versuchen.")
            # Die Datenbankdatei wird ausgetauscht: apply() nimmt dafuer den Lock, wie beim
            # Wiederherstellen.
            with fb.no_quit("restore"):
                report = migrate.apply(cfg, confirm_missing=bool(args.get("confirm_missing")),
                                       with_settings=bool(args.get("settings", True)), lock=self.lock)
                with self.lock:
                    cfg = cfgmod.load()
                    self._rebuild(cfg)
        self._json({"ok": True, "report": report, "move": self._move_state(cfg)})

    def _post_migrate_rekordbox_plan(self) -> None:
        cfg = cfgmod.load()
        try:
            plan = migrate.rekordbox_plan(cfg)
        except fb.BackupError:
            raise
        except Exception as exc:                         # noqa: BLE001
            errlog.log("Umzug: Rekordbox lesen", exc)
            raise fb.BackupError("rb_unavailable", str(exc)) from exc
        self._json({"ok": True, "plan": _short(plan)})

    def _post_migrate_rekordbox_apply(self) -> None:
        cfg = cfgmod.load()
        confirm = bool(self._payload.get("confirm_version"))
        try:
            with _move_step(), fb.no_quit("restore"), self._rekordbox_lock:
                result = migrate.rekordbox_apply(cfg, confirm)
        except fb.BackupError:
            raise
        except Exception as exc:                         # noqa: BLE001
            errlog.log("Umzug: Rekordbox-Pfade", exc)
            raise fb.BackupError("rb_write", str(exc)) from exc
        self._json({"ok": True, "result": result})

    def _post_migrate_compare(self) -> None:
        cfg = cfgmod.load()
        try:
            diff = migrate.rekordbox_compare(cfg)
        except fb.BackupError:
            raise
        except Exception as exc:                         # noqa: BLE001
            errlog.log("Umzug: Rekordbox vergleichen", exc)
            raise fb.BackupError("rb_unavailable", str(exc)) from exc
        self._json({"ok": True, "diff": _short_diff(diff)})

    def _post_migrate_finish(self) -> None:
        with _move_step():
            cfg = cfgmod.load()
            remeasure = (migrate.session(cfg) or {}).get("remeasure") or []
            migrate.finish(cfg)
        self._after_move(cfgmod.load(), remeasure)
        self._json({"ok": True})
