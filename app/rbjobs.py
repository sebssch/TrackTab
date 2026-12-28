"""
Vorgemerkte Aenderungen am Playlisten-Baum von Rekordbox.

Solange Rekordbox laeuft, darf niemand sonst in seine master.db schreiben. Was der
Nutzer in dieser Zeit am Baum aendert (Tracks hinzufuegen, Playlisten anlegen,
umbenennen, duplizieren, verschieben, Regeln smarter Listen aendern), steht in 'rekordbox_jobs' und wird NUR auf
Knopfdruck uebertragen (Nutzervorgabe: nie von selbst nach dem Schliessen, Rekordbox
koennte gerade wieder gestartet werden). Loeschen, Entfernen und Umsortieren werden
nicht vorgemerkt: sie beziehen sich auf einen Stand, der sich dort gerade aendern kann.

Jeder Auftrag wird beim Uebertragen neu gegen Rekordbox' jetzigen Stand geprueft. Ist
sein Ziel weg, faellt er mit Meldung weg; bei jedem anderen Fehler bleibt er stehen.
"""
from __future__ import annotations

import json
import os
import time

from . import db as db_mod, errlog, rbsmart, rekordbox

OPS = ("add", "create", "rename", "duplicate", "move", "rules")
TMP = "tmp-"
# Ein Schritt uebertraegt hoechstens so viele Tracks (davon neue: Beatgrid und Cover
# vorbereiten kostet Sekunden je Track). Danach steht der Stand fest, und vor dem
# naechsten Schritt wird wieder geprueft, ob Rekordbox laeuft.
STEP_TRACKS = 100
STEP_NEW = 10


def is_tmp(node_id) -> bool:
    return str(node_id or "").startswith(TMP)


def clean(payload: dict, jobs: list[dict]) -> dict:
    """Auftrag aus einer Anfrage, geprueft gegen die schon wartenden. ValueError mit
    lesbarem Text, wenn er so nie ausfuehrbar waere."""
    def text(key: str) -> str | None:
        return str(payload.get(key) or "").strip() or None

    op = text("op")
    if op not in OPS:
        raise ValueError("Diese Änderung lässt sich nicht vormerken.")
    job = {"op": op, "node_id": text("id"), "parent_id": text("parent_id"), "before_id": text("before_id"),
           "name": text("name"), "node_name": text("node_name"), "folder": bool(payload.get("folder")),
           "tmp_id": text("tmp_id"), "paths": [], "rules": None, "base": None}
    if op != "create" and not job["node_id"]:
        raise ValueError("Keine Playlist angegeben.")
    if op in ("create", "rename", "duplicate") and not job["name"]:
        raise ValueError("Kein Name angegeben.")
    if op == "rules":
        job["base"] = rbsmart.shape(payload.get("base"))
        job["rules"] = rbsmart.clean(payload.get("rules"), job["base"])
    elif op == "create" and payload.get("rules") is not None and not job["folder"]:
        job["rules"] = rbsmart.clean(payload["rules"])
    tmps = {j["tmp_id"] for j in jobs if j["tmp_id"]}
    if op in ("create", "duplicate"):
        if not is_tmp(job["tmp_id"]) or job["tmp_id"] in tmps:
            raise ValueError("Ungültige Kennung.")
    else:
        job["tmp_id"] = None
    # Vorlaeufige Kennung ohne wartenden Auftrag: verworfen oder in einem anderen Fenster uebertragen.
    if any(is_tmp(job[k]) and job[k] not in tmps for k in ("node_id", "parent_id")):
        raise ValueError("Die Playlist wartet nicht mehr. Playlisten neu laden und erneut versuchen.")
    if is_tmp(job["before_id"]) and job["before_id"] not in tmps:
        job["before_id"] = None
    return job


def smart_rules(node_id: str, jobs: list[dict]) -> dict:
    """Regelwerk einer Smart Playlist samt dem, was dafuer vorgemerkt ist: davon geht die
    naechste Aenderung aus."""
    later = [j for j in jobs if j["op"] == "rules" and j["node_id"] == node_id]
    if later:
        return later[-1]["rules"]
    if not is_tmp(node_id):
        return rekordbox.smart_rules(node_id)
    at, job = next(((i, j) for i, j in enumerate(jobs) if j["tmp_id"] == node_id), (0, None))
    if job and job["op"] == "duplicate":
        # Die Kopie bekommt, was das Original an dieser Stelle der Reihenfolge hat.
        return smart_rules(job["node_id"], jobs[:at])
    if not job or not job["rules"]:
        raise rekordbox.PlaylistNotFound("Die Playlist wartet nicht mehr. Playlisten neu laden und erneut versuchen.")
    return job["rules"]


def _norm(path: str) -> str:
    import unicodedata
    return unicodedata.normalize("NFC", path or "").casefold()


def already_there(node_id: str, paths: list[str], jobs: list[dict]) -> list[str]:
    """Pfade, die schon in der Playlist stehen oder dafuer schon vorgemerkt sind."""
    have = {_norm(p) for j in jobs if j["op"] == "add" and j["node_id"] == node_id for p in j["paths"]}
    if not is_tmp(node_id):
        have |= {_norm(tr.get("path") or "") for tr in rekordbox.playlist_tracks(node_id)}
    return [p for p in paths if _norm(p) in have]


def copy_waits(node_id: str, jobs: list[dict]) -> bool:
    """Wartet eine Kopie dieser Playlist oder eines Ordners, in dem sie liegt? Kopiert wird
    erst beim Uebertragen: was bis dahin direkt an der Playlist geaendert wuerde, fehlte der
    Kopie. Vorgemerktes Verschieben zaehlt mit, es geht der Kopie evtl. voraus."""
    copied = {j["node_id"] for j in jobs if j["op"] == "duplicate"}
    if not copied:
        return False
    up: dict[str, set] = {}
    for n in rekordbox.playlists():
        up.setdefault(str(n["id"]), set()).add(n["parent"])
    for j in jobs:
        if j["op"] == "move":
            up.setdefault(j["node_id"], set()).add(j["parent_id"])
    seen, todo = set(), [str(node_id)]
    while todo:
        node = todo.pop()
        if node in copied:
            return True
        if node not in seen:
            seen.add(node)
            todo += [str(p) for p in up.get(node, ()) if p]
    return False


def namesakes(job: dict) -> list[str]:
    """IDs der Playlisten, die heissen und liegen wie die, die dieser Auftrag anlegt, und von
    derselben Art sind: eine gewoehnliche Playlist ist nie die vorgemerkte Smart Playlist."""
    nodes = rekordbox.playlists()
    if job["op"] == "duplicate":
        src = next((n for n in nodes if str(n["id"]) == job["node_id"]), None)
        parent, kind = (src["parent"], src["kind"]) if src else (None, "folder" if job["folder"] else "playlist")
    else:
        parent, kind = job["parent_id"], "folder" if job["folder"] else "smart" if job["rules"] else "playlist"
    return [str(n["id"]) for n in nodes if n["name"] == job["name"] and (n["parent"] or None) == parent
            and str(n["id"]) != job["node_id"] and n["kind"] == kind]


def adopt(job: dict, there: list[str]) -> str | None:
    """Ein Anlegen oder Duplizieren, das schon einmal begonnen wurde und dessen Ausgang
    unbekannt ist (TrackTab wurde dazwischen beendet): steht die Playlist schon in
    Rekordbox, ihre ID uebernehmen statt sie ein zweites Mal anzulegen. there = namesakes();
    eine, die es beim Beginn schon gab (known_ids), gehoert dem Nutzer und bleibt aussen vor."""
    if not job["started_ts"]:
        return None
    known = set(json.loads(job["known_ids"] or "[]"))
    new = [i for i in there if i not in known]
    return new[-1] if new else None


def written(job: dict, before: list[str]) -> bool:
    """Steht nach einem Fehler beim Anlegen eine neue gleichnamige Playlist in Rekordbox?
    Laesst sich das nicht lesen, im Zweifel ja: dann prueft adopt() beim naechsten Mal."""
    try:
        return bool(set(namesakes(job)) - set(before))
    except Exception as exc:                             # noqa: BLE001
        errlog.quiet("rbjobs.written", exc)
        return True


def next_paths(job: dict) -> list[str]:
    """Tracks des naechsten Schritts, siehe STEP_TRACKS/STEP_NEW."""
    paths = job["paths"][:STEP_TRACKS]
    known = rekordbox.resolve_content_ids(paths)
    out, new = [], 0
    for p in paths:
        if p not in known:
            if new >= STEP_NEW:
                break
            new += 1
        out.append(p)
    return out


def write_tree(job: dict) -> dict:
    """Schreibt einen Auftrag ausser "add"."""
    op = job["op"]
    if op == "create" and job["rules"]:
        return rekordbox.create_smart_playlist(job["name"], job["parent_id"], job["rules"])
    if op == "rules":
        return rekordbox.set_smart_rules(job["node_id"], job["rules"], job["base"])
    if op == "create":
        return rekordbox.create_playlist(job["name"], job["parent_id"], job["folder"])
    if op == "rename":
        return rekordbox.rename_playlist(job["node_id"], job["name"], job["node_name"])
    if op == "duplicate":
        return rekordbox.duplicate_playlist(job["node_id"], job["name"])
    before = None if is_tmp(job["before_id"]) else job["before_id"]
    return rekordbox.move_playlist(job["node_id"], job["parent_id"], before)


def held(jobs: list[dict], skip) -> set[int]:
    """Auftraege, die in diesem Lauf warten muessen: die ohne Fortschritt ('skip') und alles,
    was auf ihnen aufbaut. Hinter einem gescheiterten "add" sind das weitere "add" (Reihenfolge)
    und "duplicate" derselben Playlist (der Kopie fehlten sonst Tracks), hinter jedem anderen
    Auftrag alles zu derselben Playlist. Die Kopie eines Ordners nimmt alles mit, was darin
    liegt: sie wartet hinter jedem haengenden Auftrag, und solange sie wartet, wartet alles
    Spaetere (sonst fehlte der Kopie, was erst danach aus dem Ordner wandert)."""
    out: set[int] = set()
    tmps: set[str] = set()
    adds: set[str] = set()      # Playlisten hinter einem haengenden "add"
    nodes: set[str] = set()     # Playlisten hinter einem anderen haengenden Auftrag
    behind_copy = False         # die Kopie eines Ordners haengt
    for job in jobs:
        node = job["node_id"]
        folder_copy = job["op"] == "duplicate" and job["folder"]
        if not (behind_copy or (folder_copy and out) or job["id"] in skip or node in nodes or (node in adds and job["op"] in ("add", "duplicate"))
                or any(job[k] in tmps for k in ("node_id", "parent_id"))):
            continue
        out.add(job["id"])
        behind_copy = behind_copy or folder_copy
        if job["tmp_id"]:
            tmps.add(job["tmp_id"])
        # Nur der gescheiterte selbst haelt seine Playlist auf, nicht, was seinetwegen wartet.
        if node and job["id"] in skip:
            (adds if job["op"] == "add" else nodes).add(node)
    return out


def step(connect, lock, push, write, row_for, skip=()) -> dict:
    """Uebertraegt den ersten wartenden Auftrag (bei vielen Tracks einen Teil davon), der
    nicht wegen 'skip' zurueckstehen muss (held()).

    connect() -> DB-Verbindung, lock = Server-Lock (nur um DB-Arbeit), push(paths, rows,
    playlist_id) = Hinzufuegen, write(fn) = fn unter dem Rekordbox-Lock, row_for(path) ->
    DB-Zeile einer vorhandenen Datei oder None.

    Liefert {"job", "done", "left", ...}; "dropped" = Grund, warum er wegfiel, "failed" = Grund,
    warum er stehen bleibt (der Aufrufer nimmt ihn dann in 'skip' auf). Laeuft Rekordbox,
    kommt RekordboxRunning durch und der Auftrag bleibt unveraendert stehen."""
    def with_db(fn, *args):
        with lock:
            conn = connect()
            try:
                return fn(conn, *args)
            finally:
                conn.close()

    jobs = with_db(db_mod.rekordbox_jobs)
    waiting = held(jobs, set(skip))
    job = next((j for j in jobs if j["id"] not in waiting), None)
    if job is None:
        return {"job": None, "done": True, "left": len(jobs)}
    out = {"job": {k: job[k] for k in ("id", "op", "node_id", "name", "node_name", "tmp_id")}, "done": True}
    # Startmarke, die bei einem Fehler stehen bleibt: ist die Playlist schon angelegt
    # und erst das Austragen scheitert, muss adopt() sie beim naechsten Mal erkennen.
    mark = (job["started_ts"], json.loads(job["known_ids"] or "[]"))
    try:
        if job["op"] == "add":
            out.update(_step_add(job, with_db, push, row_for))
        else:
            creates = job["op"] in ("create", "duplicate")
            there = namesakes(job) if creates else []
            real = adopt(job, there) if creates else None
            if real:
                result = {"id": real, "name": job["name"]}
            else:
                if creates:
                    mark = (time.time(), there)
                    with_db(db_mod.rekordbox_job_mark, job["id"], mark[0], None, mark[1])
                try:
                    result = write(lambda: write_tree(job))
                except Exception:
                    # pyrekordbox speichert erst master.db, dann masterPlaylists6.xml: auch
                    # nach einem Fehler kann die Playlist schon da sein. Nur wenn sie
                    # nachweislich fehlt, gilt der Auftrag als nicht begonnen.
                    if creates and not written(job, there):
                        mark = (None, None)
                    raise
            with_db(db_mod.rekordbox_job_done, job["id"], job["tmp_id"], result.get("id"))
            out["result"] = result
    except rekordbox.RekordboxRunning:
        with_db(db_mod.rekordbox_job_mark, job["id"])
        raise
    except (rekordbox.PlaylistNotFound, rekordbox.PlaylistChanged) as exc:
        out["dropped"] = str(exc)
        out["dropped_ids"] = with_db(db_mod.rekordbox_jobs_discard, [job["id"]])
    except Exception as exc:                              # noqa: BLE001
        errlog.quiet("rbjobs.step", exc)
        with_db(db_mod.rekordbox_job_mark, job["id"], mark[0], str(exc)[:300], mark[1])
        out.update(done=False, failed=str(exc)[:300])
    out["left"] = with_db(db_mod.rekordbox_job_count)
    return out


def _step_add(job: dict, with_db, push, row_for) -> dict:
    # Zeile da, Datei nicht erreichbar (Laufwerk nicht angeschlossen): vorgemerkt lassen,
    # hinter den uebrigen, damit sie die erreichbaren nicht aufhaelt.
    rows, near, away = {}, [], []
    for p in job["paths"]:
        rows[p] = row_for(p)
        lost = rows[p] is None and with_db(db_mod.row_for_path, p) is not None
        (away if lost else near).append(p)
        if len(near) >= STEP_TRACKS:
            break
    if away and not near:
        raise RuntimeError(f"{len(away)} Dateien sind nicht erreichbar (Laufwerk angeschlossen?).")
    if away:
        with_db(db_mod.rekordbox_job_postpone, job["id"], away)
    paths = next_paths({**job, "paths": near})
    waiting = with_db(db_mod.rekordbox_unsettled, paths)
    if waiting:
        raise RuntimeError(f"{len(waiting)} Tracks haben in Rekordbox noch ihren alten Pfad. "
                           "Zuerst die vorgemerkten Pfade und Tags übertragen.")
    # Ohne Zeile (geloescht) gibt es nichts mehr hinzuzufuegen.
    ready = [p for p in paths if rows[p] is not None]
    result = {"added": [], "skipped": [], "errors": {}}
    if ready:
        result = push(ready, {p: rows[p] for p in ready}, job["node_id"])
    # Von Rekordbox abgelehnt: bleibt vorgemerkt, hinter den uebrigen. Kam im ganzen Schritt
    # nichts voran, scheitert der Auftrag fuer diesen Lauf, statt sich zu drehen.
    refused = {p: str(e) for p, e in (result.get("errors") or {}).items() if p in ready}
    settled = [p for p in paths if p not in refused]
    if refused:
        with_db(db_mod.rekordbox_job_postpone, job["id"], list(refused))
        path, reason = next(iter(refused.items()))
        reason = f"{os.path.basename(path)}: {reason}"[:300]
        if not settled:
            raise RuntimeError(reason)
        with_db(db_mod.rekordbox_job_mark, job["id"], None, reason)
    errors = {**(result.get("errors") or {}),
              **{p: "Nicht mehr in der Bibliothek" for p in paths if rows[p] is None}}
    done = with_db(db_mod.rekordbox_job_drop_paths, job["id"], settled)
    return {"done": done, "result": {**result, "errors": errors}}
