"""
Der Scan-Lauf — einmal geschrieben, von Kommandozeile und Oberflaeche genutzt.

`run_scan` meldet Fortschritt ueber einen Callback und laesst sich abbrechen.
`ScanJob` haengt das an einen Hintergrund-Thread, damit der Server waehrend
des Laufs weiter antworten kann.
"""
from __future__ import annotations

import itertools
import json
import os
import threading
import time
import unicodedata
from concurrent.futures import (FIRST_COMPLETED, ProcessPoolExecutor,
                                ThreadPoolExecutor, as_completed, wait)
from concurrent.futures.process import BrokenProcessPool

from . import audit_log
from . import config as cfgmod
from . import db as db_mod
from . import errlog
from . import scanner
from . import tags as tags_mod
from .analyzer import REUSE_COLUMNS, SPECTRAL_SKIPPED_REASON, analyse_file, blank_row

_BATCH = 200


def prune_risk(conn, cfg: dict) -> dict:
    """Was /api/prune entfernen wuerde und ob das nach einem Versehen aussieht:
    {"gone": [Pfade], "total": n, "offline": [nicht erreichbare Bibliotheksordner],
    "risky": bool}. Dieselben Schwellen wie _safe_prune(), nur fragt der Knopf nach,
    statt still stehen zu lassen."""
    known = [r["path"] for r in conn.execute("SELECT path FROM files")]
    gone = [p for p in known if not os.path.isfile(p)]
    offline = [d.rstrip(os.sep) for d in _dead_roots(cfg) if any(p.startswith(d) for p in gone)]
    return {"gone": gone, "total": len(known), "offline": offline,
            "risky": bool(offline) or db_mod.mass_loss(len(gone), len(known))}


def _dead_roots(cfg: dict, existing: set[str] | None = None) -> list[str]:
    """Bibliotheksordner, die gerade nicht erreichbar sind (externe Platte nicht
    eingehaengt, Zugriff entzogen) -- bzw. mit 'existing' (Scan): in denen der
    Scan keine einzige Datei gefunden hat. Dieselbe Regel wie _safe_prune().
    Liefert Praefixe mit abschliessendem Trenner."""
    dead: list[str] = []
    for root in cfg.get("library_paths") or []:
        base = os.path.expanduser(str(root))
        prefix = base.rstrip(os.sep) + os.sep
        if not os.path.isdir(base) or (
                existing is not None and not any(p.startswith(prefix) for p in existing)):
            dead.append(prefix)
    return dead


def find_relinks(conn, cfg: dict, all_files: list, whole: bool,
                 existing: set[str] | None = None) -> tuple[dict, dict, list[str]]:
    """Dateien ohne DB-Zeile gegen Zeilen, deren Datei fehlt, abgleichen
    (scanner.find_moved_among(): mindestens zwei Merkmale, eindeutig, gleiche
    Endung). Schreibt NICHTS (liest Tags, darf ausserhalb des Server-Locks
    laufen); umgeschrieben wird mit apply_relinks(). Gesucht wird nur bei
    whole (ganze Bibliothek bzw. alle neuen Dateien als Kandidaten), ein
    Teil-Scan sieht nicht alle Kandidaten -- die Eindeutigkeit gilt nur ueber
    den ganzen Pool. Zeilen unter nicht erreichbaren Bibliotheksordnern
    (_dead_roots()) gelten nicht als fehlend: dort schuetzt _safe_prune() sie,
    hier duerfen sie ebenso wenig auf eine Kopie anderswo umziehen.
    Liefert ({alt: neu}, {alt: audio_hash}, [neue Pfade ohne Zeile])."""
    from . import tags as tags_mod
    known = {r["path"]: r for r in conn.execute(
        "SELECT path, size, duration_s, artist, title, audio_hash FROM files")}
    new = [(p, s) for p, s, _m in all_files if p not in known]
    if not new or not whole:
        return {}, {}, [p for p, _s in new]
    on_disk = {p for p, _s, _m in all_files}
    dead = _dead_roots(cfg, existing)
    missing = [{"path": p, "size": r["size"], "duration_s": r["duration_s"],
                "artist": r["artist"], "title": r["title"],
                "audio_hash": r["audio_hash"] or ""}
               for p, r in known.items()
               if p not in on_disk and not any(p.startswith(d) for d in dead)
               and not os.path.isfile(p)]
    if not missing:
        return {}, {}, [p for p, _s in new]
    candidates = []
    for p, size in new:
        try:
            candidates.append({"path": p, "size": size, **tags_mod.read_identity(p)})
        except Exception:                                  # noqa: BLE001
            continue
    found = scanner.find_moved_among(missing, candidates)
    hashes = {m["path"]: m["audio_hash"] for m in missing}
    return dict(found["matches"]), hashes, [p for p, _s in new]


def apply_relinks(conn, matches: dict, hashes: dict,
                  check_audio: bool = True) -> list[dict]:
    """Treffer aus find_relinks() umschreiben (db.move_path(): Playlisten,
    Merklisten, Cues, Rekordbox-Zuordnung ziehen mit). check_audio: am neuen
    Ort die Audio-Kennung vergleichen (ffmpeg -- der Server laesst das unter
    seinem Lock aus und prueft danach selbst). Liefert [{old, new, audio_hash,
    replaced}]; replaced = andere Aufnahme am neuen Ort."""
    from . import media
    relinked: list[dict] = []
    for old, new_path in matches.items():
        if not os.path.isfile(new_path) or os.path.isfile(old):
            continue                                       # inzwischen anders
        if db_mod.row_for_path(conn, new_path) is not None:
            continue
        if db_mod.move_path(conn, old, new_path):
            old_hash = hashes.get(old, "")
            fresh = media.audio_fingerprint(new_path) if old_hash and check_audio else ""
            relinked.append({"old": old, "new": new_path, "audio_hash": old_hash,
                             "replaced": bool(fresh and fresh != old_hash)})
    return relinked


def _safe_prune(conn, cfg: dict, all_files: list, result: dict) -> None:
    """Raeumt Zeilen verschwundener Dateien ab -- aber nicht, wenn die Dateien
    wahrscheinlich nur gerade nicht erreichbar sind.

    Anlass: iter_files() ueberspringt einen fehlenden Bibliotheksordner still
    (externe Platte nicht eingehaengt, Ordnerzugriff entzogen). Ohne diesen
    Schutz galten dann alle Dateien darunter als geloescht, und prune_missing()
    entfernte ihre Zeilen samt allem, was Stunden an Messung gekostet hat
    (Genre/Stimmung, Phrasen/Beatgrid, Rekordbox-Snapshot).

    Zwei Regeln:
    - Liegt eine fehlende Datei unter einem Bibliotheksordner, der nicht da
      ist oder in dem der Scan keine einzige Datei gefunden hat, bleibt ihre
      Zeile stehen.
    - Fehlen ausserhalb davon mehr als db.mass_loss() erlaubt (max(25, 25 %)) der
      bekannten Dateien wirklich auf der Platte, bleibt auch das stehen.
    Stehengebliebene Zeilen zeigt die Oberflaeche als "Datei fehlt"; dort
    raeumt der Knopf der Hinweisleiste (/api/prune) sie ausdruecklich ab.
    Zeilen, deren Datei noch existiert, aber nicht mehr zum Scan gehoert
    (Ordner aus den Einstellungen genommen), fallen wie bisher heraus.
    """
    existing = {p for p, _, _ in all_files}
    known = [r["path"] for r in conn.execute("SELECT path FROM files")]
    gone = [p for p in known if p not in existing]
    result["prune_kept"] = 0
    if not gone:
        return

    dead: list[str] = []
    for root in cfg.get("library_paths") or []:
        base = os.path.expanduser(str(root))
        prefix = base.rstrip(os.sep) + os.sep
        if not os.path.isdir(base) or not any(p.startswith(prefix) for p in existing):
            dead.append(prefix)
    keep = {p for p in gone if any(p.startswith(d) for d in dead)}

    missing = [p for p in gone if p not in keep and not os.path.exists(p)]
    if db_mod.mass_loss(len(missing), len(known)):
        keep.update(missing)

    result["removed"] = len(db_mod.prune_missing(conn, existing | keep))
    result["prune_kept"] = len(keep)


def run_scan(cfg: dict, paths: list[str] | None = None, force: bool = False,
             limit: int = 0, prune: bool = False,
             on_progress=None, should_cancel=None, cover_scan: bool = False,
             skip_spectral: bool = False, skip_loudness: bool = False,
             recheck_tag_issues: bool = False,
             genremood: bool = False, on_tags_written=None,
             defer_new: bool = False, genremood_parts: set[str] | None = None) -> dict:
    """
    Analysiert die Bibliothek inkrementell.

    on_progress(done, total, phase) wird waehrend des Laufs aufgerufen,
    should_cancel() bricht nach dem naechsten Ergebnis ab.

    cover_scan=True ueberspringt die eigentliche Audio-Analyse komplett --
    der normale Scan-Lauf unten prueft laengst JEDE bekannte Datei ohne
    Cover (nicht nur neu gefundene) gegen Music.app, cover_scan=True ist der
    schnelle Weg dahin, wenn nur der Cover-Abgleich interessiert und keine
    Audiodateien neu vermessen werden sollen (kein Dateisystem-Durchlauf,
    arbeitet rein aus der DB, siehe app/coverfill.py). Uebergeht dabei
    zusaetzlich die 'cover_auto_fill'-Einstellung, da explizit angefordert.

    genremood=True haengt als letzten Schritt die Genre-/Stimmungs-Analyse
    fuer alle Dateien ohne Ergebnis an, mit force fuer alle Dateien (siehe
    _analyse_genremood()). on_tags_written(pfad, felder) meldet jede Datei, in die
    dieser Schritt Tags geschrieben hat -- der Server merkt sie fuer Music.app vor.
    genremood_parts: Teilmenge von {"bpmkey", "genremood"} (None = beide).

    defer_new=True (Scan aus der Oberflaeche, "Update"/"Vollstaendig"): Dateien
    ohne DB-Zeile werden NICHT aufgenommen, sondern in result["deferred_new"]
    zurueckgegeben -- der Server merkt sie als neue Dateien vor, aufgenommen
    wird nur ueber "Neue Dateien" (eine Kette fuer alle Wege). Vorher werden
    Zeilen, deren Datei fehlt, unter diesen Dateien wiedergefunden
    (find_relinks()/apply_relinks(), verschoben/umbenannt): die Zeile zieht um statt
    geloescht zu werden (result["relinked"]). Die Kommandozeile nimmt neue
    Dateien weiter direkt auf (kein Server, keine Liste).
    """
    report = on_progress or (lambda *a: None)
    cancelled = should_cancel or (lambda: False)

    if cover_scan:
        report(0, 0, "cover")
        conn = db_mod.connect(cfg)
        try:
            result = {"found": 0, "todo": 0, "done": 0, "cancelled": False, "removed": 0}
            _fill_covers(conn, cfg, result, force=True)
            return result
        finally:
            conn.close()

    report(0, 0, "suchen")
    all_files = list(scanner.iter_files(cfg, paths))
    # Teil-Scan (einzelne Tracks/Ordner, z. B. "neu analysieren"): der Cover-
    # Abgleich mit Music.app bleibt auf diese Dateien beschraenkt, sonst fragte
    # jede Einzel-Neuanalyse die ganze Bibliothek ab.
    scanned = [p for p, _, _ in all_files] if paths else None
    conn = db_mod.connect(cfg)
    try:
        # Vor dem Cache-Abgleich: reine Gross-/Kleinschreibungs- oder
        # Unicode-Umbenennungen (Music.app raeumt seinen Medienordner nach
        # einem Tag-Edit selbststaendig um) auf die bestehende Zeile
        # umschreiben -- sonst legt der folgende, exakte String-Vergleich
        # dafuer eine zweite Zeile an, waehrend die alte liegen bleibt und
        # die Gesamtzahl bis zum naechsten --prune verfaelscht.
        renamed = db_mod.reconcile_case_renames(conn, all_files)
        relinked: list[dict] = []
        deferred: list[str] = []
        if defer_new:
            matches, hashes, new_paths = find_relinks(
                conn, cfg, all_files, whole=not paths,
                existing={p for p, _s, _m in all_files})
            relinked = apply_relinks(conn, matches, hashes)
            moved_to = {r["new"] for r in relinked}
            deferred = [p for p in new_paths if p not in moved_to]
            if deferred:
                skip = set(deferred)
                all_files = [f for f in all_files if f[0] not in skip]
        cache = {} if force else db_mod.cached_keys(conn)
        # Wiedergefunden, aber andere Aufnahme (Treffer ueber Tags + Dauer):
        # move_path() hat Groesse/mtime der neuen Datei festgeschrieben, der
        # Cache hielte sie fuer aktuell -> neu messen (db.save(drop_replaced)
        # verwirft dann die Messungen der alten Aufnahme).
        for r in relinked:
            if r.get("replaced"):
                cache.pop(r["new"], None)
        job_cfg = cfg
        if skip_spectral or skip_loudness:
            job_cfg = {**cfg, "_skip_spectral": skip_spectral,
                       "_skip_loudness": skip_loudness}
        # Nachholen: unveraenderte Dateien, denen eine Messung fehlt, weil sie
        # in einem frueheren Scan abgewaehlt war (Cutoff) bzw. fehlt (Lautheit),
        # werden mitgemessen, sobald dieser Scan die Messung macht -- sonst
        # blieben sie fuer immer "unbekannt" bzw. ohne LUFS, der Cache-
        # Schluessel (Groesse, mtime) aendert sich ja nicht. Eine vorhandene
        # Messung wird dabei nie verworfen: was die Zeile schon hat, wird auch
        # bei abgewaehltem Schalter mitgemessen (analyse_file() ersetzt die
        # ganze Zeile).
        gaps = {} if force else db_mod.measurement_gaps(
            conn, float(cfg["min_duration_s"]), SPECTRAL_SKIPPED_REASON)
        todo = []
        catchup = 0
        changed = [p for p, s, m in all_files if not db_mod.is_current(cache, p, s, m)]
        # Groesse/mtime anders, Ton vielleicht nicht (fremder Tag-Edit): die
        # bisherige Zeile mitgeben, der Worker vergleicht die Audio-Kennung und
        # uebernimmt dann die Messung. Mit force wird immer neu gemessen.
        previous = {} if force else db_mod.measured_rows(conn, changed, REUSE_COLUMNS)
        changed = set(changed)
        for p, s, m in all_files:
            if p in changed:
                old = previous.get(p)
                todo.append((p, s, m, {**job_cfg, "_previous": old} if old else job_cfg))
                continue
            gap = gaps.get(p)
            if not gap:
                continue
            cut_missing, loud_missing = gap
            if not ((cut_missing and not skip_spectral) or (loud_missing and not skip_loudness)):
                continue
            todo.append((p, s, m, {**cfg, "_skip_spectral": skip_spectral and cut_missing,
                                   "_skip_loudness": skip_loudness and loud_missing}))
            catchup += 1
        if limit:
            todo = todo[:limit]

        total = len(todo)
        result = {"found": len(all_files), "todo": total, "done": 0,
                  "cancelled": False, "removed": 0, "renamed": len(renamed),
                  "catchup": catchup, "reused": 0, "relinked": relinked, "deferred_new": deferred}
        report(0, total, "analysieren")
        if not total:
            if prune and not limit and not paths:
                _safe_prune(conn, cfg, all_files, result)
            if not paths and not limit:
                _backfill_audio_hashes(conn, result, report, cancelled)
            _backfill_keys(conn, result)
            _fill_covers(conn, cfg, result, only=scanned)
            _backfill_cover_hashes(conn, result)
            _backfill_compilations(conn)
            backfill_labels(conn)
            backfill_origins(conn)
            _recheck_tag_issues(conn, cfg, result, enabled=recheck_tag_issues)
            _analyse_genremood(conn, cfg, result, genremood, report, cancelled, force,
                               on_tags_written, parts=genremood_parts)
            return result

        batch: list[dict] = []
        done = 0
        replaced = 0
        own: set[str] | None = None

        def store() -> int:
            # Von TrackTab neu kodierte Dateien tragen den Kaufvermerk des Originals noch
            # im Kommentar (neue Datenbank, bekannte Dateien): keine Herkunft.
            nonlocal own
            hits = [r for r in batch if r.get("file_origin")]
            if hits and own is None:
                own = audit_log.reencoded_paths(cfg, audit_log.NOT_ORIGINAL)
            for r in hits:
                if unicodedata.normalize("NFC", r["path"]) in own:
                    r["file_origin"] = ""
            return len(db_mod.save(conn, batch, drop_replaced=True))

        # Bewusst as_completed statt map: der Fortschritt soll mit jedem
        # fertigen Track weiterzaehlen und nicht blockweise springen, und ein
        # Abbruch soll sofort greifen statt erst am Ende eines Blocks.
        # Auftrag je Future merken: scheitert ein Worker, gehoert der Fehler
        # an den Pfad der Datei. Frueher landete dafuer eine Zeile mit dem
        # Pfad "?" in der Datenbank.
        broken = False
        with ProcessPoolExecutor(max_workers=cfgmod.worker_count()) as pool:
            futures = {pool.submit(analyse_file, job): job for job in todo}
            for future in as_completed(futures):
                job = futures[future]
                try:
                    batch.append(future.result())
                except BrokenProcessPool:
                    # Ein Worker-Prozess ist gestorben (Speichermangel,
                    # Absturz in einer nativen Bibliothek). Der Pool ist damit
                    # unbrauchbar, ALLE offenen Auftraege scheitern sofort --
                    # sie als Fehlerzeilen zu speichern hiesse, die halbe
                    # Bibliothek als kaputt zu melden.
                    broken = True
                    break
                except Exception as exc:            # noqa: BLE001
                    row = blank_row(job[0], job[1], job[2])
                    row["error"] = f"Worker: {exc}"
                    row["reasons"] = [row["error"]]
                    batch.append(row)
                result["reused"] += bool(batch[-1].get("reused"))
                done += 1
                if len(batch) >= _BATCH:
                    replaced += store()
                    batch = []
                report(done, total, "analysieren")
                if cancelled():
                    result["cancelled"] = True
                    break
            if result["cancelled"]:
                for future in futures:
                    future.cancel()
                pool.shutdown(wait=False, cancel_futures=True)
        replaced += store()
        result["done"] = done
        # Dateien, unter deren Pfad jetzt eine andere Aufnahme liegt: ihre
        # Messungen sind verworfen (db.drop_replaced_measurements()).
        result["replaced"] = replaced
        if broken:
            raise RuntimeError(
                "Ein Analyse-Prozess wurde unerwartet beendet (z. B. durch "
                f"Speichermangel). {done} von {total} Dateien sind gespeichert, "
                "ein erneuter Scan macht beim Rest weiter.")

        if prune and not limit and not paths and not result["cancelled"]:
            _safe_prune(conn, cfg, all_files, result)
        # Nur beim vollen Scan: eine Neu-Analyse einzelner Tracks (paths) soll
        # nicht bis zu 45 s auf das Nachtragen fuer den Rest warten.
        if not result["cancelled"] and not paths and not limit:
            _backfill_audio_hashes(conn, result, report, cancelled)
        _backfill_keys(conn, result)
        _fill_covers(conn, cfg, result, only=scanned)
        _backfill_cover_hashes(conn, result)
        _backfill_compilations(conn)
        backfill_labels(conn)
        backfill_origins(conn)
        _recheck_tag_issues(conn, cfg, result, enabled=recheck_tag_issues)
        if not result["cancelled"]:
            _analyse_genremood(conn, cfg, result, genremood, report, cancelled, force,
                               on_tags_written, parts=genremood_parts)
            # Kommentar ergaenzen, wo ein Wert dazukam -- nur geaenderte Dateien.
            if not force:
                from . import commentfield
                result["comments_completed"] = commentfield.complete_paths(
                    conn, cfg, [job[0] for job in todo], on_tags_written)
        return result
    finally:
        conn.close()


# Zeitbudget je Scan fuer das Nachtragen der Audio-Kennung. Rund 0,1 s je
# Datei bei vier parallelen ffmpeg-Laeufen: eine grosse, vor diesem Feature
# gescannte Bibliothek ist nach wenigen Scans vollstaendig, ohne dass einer
# davon spuerbar laenger dauert.
_AUDIO_HASH_BUDGET_S = 45.0


def _backfill_audio_hashes(conn, result: dict, report, cancelled) -> None:
    """Audio-Kennung fuer Zeilen nachtragen, die vor diesem Feature gescannt
    wurden (audio_hash IS NULL) -- erst mit einer gemerkten Kennung faellt
    spaeter auf, dass die Datei ersetzt wurde (db.drop_replaced_measurements()).
    Liest nur (ffmpeg ohne Dekodieren), schreibt nie in Dateien. Hoert nach
    _AUDIO_HASH_BUDGET_S auf, der naechste Scan macht weiter. Best effort wie
    _backfill_keys(): ein Fehler darf den Scan nicht kippen."""
    from . import media
    result["audio_hashes_filled"] = 0
    try:
        todo = db_mod.paths_without_audio_hash(conn)
        if not todo:
            return
        deadline = time.monotonic() + _AUDIO_HASH_BUDGET_S
        done: dict[str, str] = {}
        pending = iter(todo)
        with ThreadPoolExecutor(max_workers=4) as pool:
            running = {pool.submit(media.audio_fingerprint, p): p
                       for p in itertools.islice(pending, 8)}
            while running:
                finished, _ = wait(running, return_when=FIRST_COMPLETED)
                for fut in finished:
                    path = running.pop(fut)
                    try:
                        done[path] = fut.result()
                    except Exception:                      # noqa: BLE001
                        done[path] = ""
                report(len(done), len(todo), "Audio-Kennung")
                if cancelled() or time.monotonic() > deadline:
                    continue                # laufende noch abholen, nichts Neues
                for p in itertools.islice(pending, len(finished)):
                    running[pool.submit(media.audio_fingerprint, p)] = p
        db_mod.set_audio_hashes(conn, done)
        result["audio_hashes_filled"] = sum(1 for h in done.values() if h)
    except Exception as exc:                                      # noqa: BLE001
        errlog.quiet("jobs.backfill_audio_hashes", exc)
        return


def _backfill_keys(conn, result: dict) -> None:
    """Tonart fuer Zeilen nachtragen, die vor diesem Feature gescannt wurden
    (key_raw IS NULL) -- reiner Tag-Read (mutagen, ~1 ms je Datei), kein
    --force-Rescan mit voller Spektralanalyse noetig. Eine Datei ohne Tonart
    bekommt '' statt NULL und faellt damit beim naechsten Lauf heraus. Best
    effort wie _fill_covers(): ein Fehler darf den Scan nicht kippen."""
    result["keys_filled"] = 0
    try:
        keys = {}
        for p in db_mod.paths_without_key(conn):
            raw = tags_mod.read_key(p).strip()
            keys[p] = (tags_mod.normalize_key(raw), raw)
        db_mod.set_keys(conn, keys)
    except Exception as exc:                                      # noqa: BLE001
        errlog.quiet("jobs.backfill_keys", exc)
        return
    result["keys_filled"] = sum(1 for k, _ in keys.values() if k)


def _backfill_cover_hashes(conn, result: dict) -> None:
    """Bild-Hash des Covers fuer Zeilen nachtragen, die vor diesem Feature
    gescannt wurden (cover_hash IS NULL) -- reiner Tag-Read wie
    _backfill_keys(), kein --force noetig. Best effort."""
    result["cover_hashes_filled"] = 0
    try:
        hashes = {p: tags_mod.read_cover_hash(p) for p in db_mod.paths_without_cover_hash(conn)}
        db_mod.set_cover_hashes(conn, hashes)
    except Exception as exc:                                      # noqa: BLE001
        errlog.quiet("jobs.backfill_cover_hashes", exc)
        return
    result["cover_hashes_filled"] = sum(1 for h in hashes.values() if h)


def _backfill_compilations(conn) -> None:
    """Sampler-Markierung fuer Zeilen nachtragen, die vor diesem Feature
    gescannt wurden (compilation IS NULL) -- reiner Tag-Read, kein --force."""
    try:
        flags = {p: tags_mod.read_compilation(p)
                 for p in db_mod.paths_without_compilation(conn)}
        db_mod.set_compilations(conn, flags)
    except Exception as exc:                                      # noqa: BLE001
        errlog.quiet("jobs.backfill_compilations", exc)
        return


def backfill_labels(conn) -> int:
    """Label und Remixer fuer Zeilen nachtragen, die vor diesem Feature gescannt
    wurden -- reiner Tag-Read, kein --force. Auch der Serverstart ruft das einmal
    (server._fill_labels()). Liefert die Zahl der Tracks mit Wert."""
    try:
        values = {p: tags_mod.read_label_remixer(p) for p in db_mod.paths_without_label(conn)}
        return db_mod.fill_labels(conn, {p: v for p, v in values.items() if v is not None})
    except Exception as exc:                                      # noqa: BLE001
        errlog.quiet("jobs.backfill_labels", exc)
        return 0


def backfill_origins(conn) -> int:
    """Herkunft (tags.read_origin()) einmalig fuer Dateien nachtragen, die vor diesem Feature
    gescannt wurden -- reiner Tag-Read, vorhandene Angaben bleiben. Von TrackTab neu
    kodierte Dateien tragen ihre Kaufdaten aus aelteren Versionen noch, sind aber kein
    Original mehr und bleiben leer. Aufrufer wie bei backfill_labels(). Liefert die
    Zahl der neuen Eintraege."""
    try:
        paths = db_mod.origins_to_read(conn)
        first = not db_mod.origins_read(conn)
        values = {p: tags_mod.read_origin(p) for p in paths}
        if first or any(values.values()):
            changed = audit_log.reencoded_paths()
            own = audit_log.reencoded_paths(actions=audit_log.NOT_ORIGINAL)

            def original(path: str) -> bool:
                return unicodedata.normalize("NFC", path) not in changed
            values = {p: "" if o and unicodedata.normalize("NFC", p) in own else o
                      for p, o in values.items()}
            if first:                   # auch Angaben von Hand gelten nur fuers Original
                db_mod.set_sources(conn, {p: "" for p in db_mod.sources_map(conn) if not original(p)})
        return db_mod.fill_origins(conn, values)
    except Exception as exc:                                      # noqa: BLE001
        errlog.quiet("jobs.backfill_origins", exc)
        return 0


def _fill_covers(conn, cfg: dict, result: dict, force: bool = False,
                 only: list[str] | None = None) -> None:
    """Cover aus Music.app nachtragen -- fuer JEDE bekannte Datei ohne Cover
    (nicht nur neu gefundene: hat_cover=0 bleibt sonst dauerhaft haengen,
    wenn eine Bibliothek schon vor diesem Feature gescannt wurde oder das
    Cover erst nachtraeglich in Music.app auftaucht) und fuer bereits
    bekannte Dateien, deren Cover nur im DB-Cache liegt (siehe coverfill.py,
    warum das noetig ist). Ein wiederholter Blindgaenger (Datei ohne
    Music.app-Gegenstueck) kostet dabei nur eine erneute, schnelle
    Namens-Anfrage -- keine unbegrenzt wachsende Liste, denn ein Treffer
    setzt has_cover sofort auf 1 und faellt danach aus den Kandidaten heraus.
    Best effort: ein Fehler hier darf den bereits abgeschlossenen Scan nicht
    als fehlgeschlagen melden. force=True uebergeht die
    'cover_auto_fill'-Einstellung -- fuer einen explizit angeforderten Lauf
    (scan --covers), die Einstellung steuert nur den automatischen Trigger
    beim normalen Scan. only: nur diese Pfade (Teil-Scan), None = ganze Bibliothek.
    """
    result["covers_filled"] = 0
    result["covers_updated"] = 0
    if not force and not cfg.get("cover_auto_fill", True):
        return
    from . import coverfill
    try:
        wanted = set(only) if only is not None else None
        candidates = [p for p, _ in db_mod.missing_cover_rows(conn)
                      if wanted is None or p in wanted]
        filled = coverfill.fill_missing_covers(
            conn, cfg, candidates, "Scan") if candidates else \
            {"written": 0, "cached": 0}
        updated = coverfill.refresh_cached_covers(conn, cfg, "Scan", only_paths=only)
    except Exception as exc:                                      # noqa: BLE001
        errlog.quiet("jobs.fill_covers", exc)
        return
    result["covers_filled"] = filled["written"] + filled["cached"]
    result["covers_updated"] = updated["updated"] + updated["removed"]


def _recheck_tag_issues(conn, cfg: dict, result: dict, enabled: bool) -> None:
    """Auffaelligkeiten (Tag-Qualitaet, app/taganomaly.py) fuer ALLE bereits
    bekannten Dateien neu bewerten, nicht nur die in diesem Lauf neu
    analysierten -- derselbe Grund wie bei _fill_covers() oben: eine
    Verbesserung am Detector soll auch fuer laengst gescannte, unveraenderte
    Dateien greifen, ohne dafuer einen teuren --force-Rescan (volle
    Spektralanalyse) zu erzwingen. Reiner Tag-Read (mutagen), kein
    ffprobe/ffmpeg, siehe taganomaly.recheck_all(). Best effort wie
    _fill_covers(): ein Fehler hier darf den bereits abgeschlossenen Scan
    nicht als fehlgeschlagen melden. Nur auf expliziten Wunsch (Schalter
    "Auffaelligkeiten neu pruefen" im Scan-Dialog bzw. 'recheck_tags' im
    /api/scan-Aufruf) -- anders als bei Covern gibt es hier keine impliziten
    Vorgabe-Einstellung, die dafuer spricht, es standardmaessig mitlaufen zu
    lassen.
    """
    result["tag_issues_rechecked"] = 0
    if not enabled:
        return
    from . import taganomaly as taganomaly_mod
    try:
        stats = taganomaly_mod.recheck_all(conn, cfg)
    except Exception as exc:                                      # noqa: BLE001
        errlog.quiet("jobs.recheck_tag_issues", exc)
        return
    result["tag_issues_rechecked"] = stats["total"]


def _genremood_plan(conn, cfg: dict, force: bool = False,
                    paths: set[str] | None = None, parts: set[str] | None = None):
    """Was der Scan-Schritt _analyse_genremood() messen wuerde:
    (gm_order, bk_todo, bk_cfg, max_seconds) oder None, wenn keine der beiden
    Analysen verfuegbar/eingeschaltet ist. gm_order ist eine Liste in
    Abarbeitungsreihenfolge (force: alle Dateien, siehe
    db.paths_needing_genremood()). BPM/Tonart: normal nur leere Felder, mit
    force nach Einstellung bpmkey_write_* ("yes" = alle Dateien, abweichende
    Werte werden ueberschrieben; "if_empty" = weiter nur leere). Eine Stelle fuer den Scan und den
    Zaehler im Scan-Dialog (scan_counts()) -- sonst zeigte der Dialog eine
    andere Zahl, als der Scan dann abarbeitet.

    paths (Aufnehmen neuer Dateien, analyse_paths()): nur diese Dateien, und
    BPM/Tonart nach bpmkey_write_* wie eingestellt (wie force, aber ohne den
    Rest der Bibliothek). parts: Teilmenge von {"genremood", "bpmkey"}, None = beide."""
    from . import bpmkey, genremood
    gm_ok = genremood.available() and (parts is None or "genremood" in parts) and bool(
        cfg.get("measure_genre", True) or cfg.get("measure_mood", True))
    bk_ok = bpmkey.available() and (parts is None or "bpmkey" in parts) and bool(
        cfg.get("measure_bpm", True) or cfg.get("measure_key", True))
    if not (gm_ok or bk_ok):
        return None
    # Gemeinsames Laengenlimit beider Analysen.
    max_seconds = float(cfg.get("bpmkey_max_minutes") or 10) * 60
    gm_order = db_mod.paths_needing_genremood(
        conn, genremood.MIN_SECONDS, max_seconds, genremood.ANALYSIS_VERSION, force) if gm_ok else []
    if paths is not None:
        gm_order = [p for p in gm_order if p in paths]
    as_set = force or paths is not None
    # Normaler Scan: nur ergaenzen ("if_empty" statt der eingestellten
    # Ueberschreib-Variante). Vollstaendig (force): wie eingestellt -- "yes"
    # misst alle Dateien und ueberschreibt abweichende Werte.
    bk_cfg = dict(cfg)
    need = {"bpm": False, "key": False}
    every = {"bpm": False, "key": False}
    if bk_ok:
        for field, flag in (("bpmkey_write_bpm", "bpm"), ("bpmkey_write_key", "key")):
            mode = bpmkey._mode(cfg.get(field, "if_empty"))
            if not cfg.get("measure_" + flag, True):
                mode = "no"
            if mode == "no":
                bk_cfg[field] = "no"
                continue
            bk_cfg[field] = mode if as_set else "if_empty"
            need[flag] = True
            every[flag] = as_set and mode == "yes"
    bk_todo = set(db_mod.paths_needing_bpmkey(
        conn, bpmkey.MIN_SECONDS, max_seconds, need["bpm"], need["key"], every["bpm"], every["key"])) \
        if (need["bpm"] or need["key"]) else set()
    if paths is not None:
        bk_todo &= paths
    return gm_order, bk_todo, bk_cfg, max_seconds


def scan_counts(conn, cfg: dict) -> dict:
    """Zaehler im Scan-Dialog: total = bekannte Dateien (das verarbeitet ein
    vollstaendiger Scan), cutoff/loudness = fertige Zeilen, denen die Messung
    fehlt (dieselbe Auswahl wie das Nachholen in run_scan()), genremood /
    genremood_all = Dateien, die _analyse_genremood() im normalen bzw.
    vollstaendigen Scan messen wuerde (None = nicht verfuegbar).
    Neue/geaenderte Dateien kennt erst der Scan selbst, sie fehlen hier."""
    total = conn.execute("SELECT COUNT(*) FROM files").fetchone()[0]
    gaps = db_mod.measurement_gaps(conn, float(cfg["min_duration_s"]),
                                   SPECTRAL_SKIPPED_REASON)
    plan = _genremood_plan(conn, cfg)
    plan_all = _genremood_plan(conn, cfg, force=True)

    def part(name: str, force: bool):
        """Zaehler je Analyse (Dialog mit getrennten Schaltern)."""
        p = _genremood_plan(conn, cfg, force, parts={name})
        if p is None:
            return None
        return len(p[1]) if name == "bpmkey" else len(p[0])
    return {
        "bpmkey": part("bpmkey", False), "bpmkey_all": part("bpmkey", True),
        "genre": part("genremood", False), "genre_all": part("genremood", True),
        "parts": analysis_parts(cfg),
        "total": total,
        "cutoff": sum(1 for cut, _ in gaps.values() if cut),
        "loudness": sum(1 for _, loud in gaps.values() if loud),
        "genremood": None if plan is None else len(set(plan[0]) | plan[1]),
        "genremood_all": None if plan_all is None else len(set(plan_all[0]) | plan_all[1]),
    }


def _keep_switched_off(conn, cfg: dict, path: str, gm: dict) -> dict:
    """genremood.restrict() leert abgeschaltete Teile. Bei einer Neumessung
    (vollstaendiger Scan, aelterer Analysestand) bleibt fuer diese Teile das
    gespeicherte Ergebnis stehen, statt es zu loeschen."""
    keep_genre = not cfg.get("measure_genre", True)
    keep_mood = not cfg.get("measure_mood", True)
    if not (keep_genre or keep_mood):
        return gm
    old = conn.execute("SELECT genres, moods, energy FROM genremood WHERE path = ?",
                       (path,)).fetchone()
    if not old:
        return gm
    out = dict(gm)
    try:
        if keep_genre:
            out["genres"] = json.loads(old["genres"] or "[]")
        if keep_mood:
            out["moods"] = json.loads(old["moods"] or "{}")
            out["energy"] = float(old["energy"] or 0)
    except (TypeError, ValueError):
        return gm
    return out


_MAX_ERRORS = 200


def _analyse_genremood(conn, cfg: dict, result: dict, enabled: bool,
                       report, cancelled, force: bool = False,
                       on_tags_written=None, paths: set[str] | None = None,
                       parts: set[str] | None = None) -> None:
    """Genre, Stimmung, Energie sowie BPM und Tonart fuer alle erfolgreich
    gescannten Dateien nachtragen, denen etwas davon fehlt -- nur auf
    ausdruecklichen Wunsch (Schalter im Scan-Dialog, 'genremood' im
    /api/scan-Aufruf), weil es rund eine Sekunde je Datei kostet.

    - Genre/Stimmung/Energie: Dateien ohne Ergebnis oder mit aelterem
      Analysestand (Tabelle 'genremood', genremood.ANALYSIS_VERSION); mit
      force (vollstaendiger Scan) alle Dateien. Ein abgeschalteter Teil
      (measure_genre/measure_mood) behaelt dabei sein gespeichertes Ergebnis.
    - BPM/Tonart: nur Dateien, bei denen das jeweilige Feld LEER ist ("ergaenzen",
      nie ueberschreiben) und nur, wenn die Einstellung bpmkey_write_bpm bzw.
      bpmkey_write_key es erlaubt -- sonst haette ein Messwert keinen Ort.
    Ob etwas in die DATEI geschrieben wird, entscheiden allein die
    Einstellungen (genremood_write_*, bpmkey_write_*, comment_*), genau
    wie bei den Aktionen in der Tabelle (plan_fields()). Das Ergebnis der
    Genre-/Stimmungs-Analyse geht immer in die Datenbank.

    Ein Abbruch behaelt alles bis dahin Gemessene; der naechste Lauf macht
    beim Rest weiter. Zwei Threads: waehrend einer rechnet (beide Analysen
    halten dafuer ihren eigenen Lock), dekodiert der andere schon die naechste
    Datei. Einzelfehler (kaputte Datei) zaehlen nur mit, wie bei
    _fill_covers() darf hier nichts den Scan kippen.
    """
    result["genremood_done"] = 0
    result["genremood_failed"] = 0
    result["bpmkey_done"] = 0
    result["bpmkey_failed"] = 0
    # [{"path", "error"}] fuer die Fehlerliste der Oberflaeche, hoechstens _MAX_ERRORS.
    result["analysis_errors"] = []
    result["tags_written"] = 0
    if not enabled:
        return
    from . import audit_log, bpmkey, commentfield, genremood, taganomaly
    plan = _genremood_plan(conn, cfg, force, paths, parts)
    if plan is None:
        return
    gm_order, bk_todo, bk_cfg, max_seconds = plan
    gm_todo = set(gm_order)
    grid_locked = db_mod.grid_locked_paths(conn)
    # Tempowechsel/Rampe im Beatgrid: das am laengsten vorkommende Tempo gehoert ins
    # BPM-Feld (Nutzervorgabe), auch bei gesperrtem Grid -- es kommt aus dem Grid selbst.
    grid_main = db_mod.grid_change_main(conn)
    todo = [p for p in gm_order + sorted(bk_todo - gm_todo) if os.path.isfile(p)]
    total = len(todo)
    label = "genre, stimmung, bpm & tonart"
    report(0, total, label)

    def measure(path):
        gm = bk = None
        gm_err = bk_err = None
        if path in gm_todo:
            try:
                gm = genremood.restrict(genremood.analyse(path, max_seconds), cfg)
            except genremood.TooLongError:
                pass
            except Exception as exc:                       # noqa: BLE001
                gm_err = exc
        if path in bk_todo:
            try:
                bk = bpmkey.analyse(path, max_seconds,
                                    cfg.get("measure_bpm", True),
                                    cfg.get("measure_key", True))
            except bpmkey.TooLongError:
                pass
            except Exception as exc:                       # noqa: BLE001
                bk_err = exc
        return path, gm, bk, gm_err, bk_err

    def apply(path, gm, bk):
        """Ergebnis eintragen und, falls die Einstellungen es vorsehen, in die
        Datei schreiben. Fehler beim Schreiben zaehlen nicht als Messfehler."""
        if gm is not None:
            gm = _keep_switched_off(conn, cfg, path, gm)
            db_mod.save_genremood(conn, path, gm["genres"], gm["moods"],
                                  gm["energy"], gm["model"])
        if gm is None and bk is None:
            return
        try:
            existing = tags_mod.read_extra(path)
            fields: dict = {}
            if gm is not None:
                file_mood = tags_mod.read_mood(path)
                own = (db_mod.adopt_mood_field_tags(conn, path, file_mood)
                       if genremood.write_mode(cfg) != "no" else db_mod.user_tags_of(conn, path))
                fields.update(genremood.plan_fields(
                    cfg, gm, existing, file_mood, db_mod.mood_edit(conn, path), own))
            if bk is not None:
                if path in grid_main and bk.get("bpm"):
                    bk = {**bk, "bpm": int(round(grid_main[path]))}
                elif path in grid_locked:
                    # Gesperrtes Beatgrid (DJ-Ansicht): BPM bleibt wie in der
                    # Datei, auch im Kommentar -- nur die Tonart zaehlt.
                    bk = {**bk, "bpm": int(round(float(existing.get("bpm") or 0)))}
                fields.update(bpmkey.plan_fields(bk_cfg, bk, existing))
            # Kommentar nach dem Muster, einmal fuer beide Analysen.
            entry = commentfield.after_analysis(
                conn, cfg, path, existing, fields, *((bk["camelot"], bk["bpm"]) if bk else ("", 0)),
                *((gm["energy"], gm["moods"]) if gm else (0, None)))
            if not fields:
                return
            tags_mod.write_tags(path, fields)
        except Exception as exc:                                  # noqa: BLE001
            errlog.quiet("jobs.apply", exc)
            return
        audit_log.log("scan-analyse", path, ", ".join(sorted(fields)))
        db_fields = dict(fields)
        if "key" in fields and bk is not None:
            db_fields["key"] = bk["camelot"]
            db_fields["key_raw"] = fields["key"]
        row = conn.execute("SELECT codec_family FROM files WHERE path = ?",
                           (path,)).fetchone()
        db_mod.update_tags(conn, path, db_fields)
        db_mod.update_tag_issues(conn, path, taganomaly.detect(
            path, (row["codec_family"] if row else "") or ""))
        db_mod.refresh_stat(conn, path)
        if "comment" in fields:
            commentfield.remember(conn, path, entry)
        result["tags_written"] += 1
        # Music.app behielte sonst den alten Stand (BPM, Tonart, Kommentar, Mood).
        if on_tags_written is not None:
            try:
                on_tags_written(path, dict(fields))
            except Exception as exc:                              # noqa: BLE001
                errlog.quiet("jobs.apply", exc)
                pass

    done = 0
    pending = iter(todo)
    with ThreadPoolExecutor(max_workers=2) as pool:
        running = {pool.submit(measure, p) for p in itertools.islice(pending, 2)}
        while running:
            finished, running = wait(running, return_when=FIRST_COMPLETED)
            for future in finished:
                path, gm, bk, gm_err, bk_err = future.result()
                done += 1
                if gm is not None:
                    result["genremood_done"] += 1
                if bk is not None:
                    result["bpmkey_done"] += 1
                result["genremood_failed"] += int(gm_err is not None)
                result["bpmkey_failed"] += int(bk_err is not None)
                for name, exc in (("Genre & Stimmung", gm_err), ("BPM & Tonart", bk_err)):
                    if exc is None:
                        continue
                    text = f"{name}: {str(exc) or type(exc).__name__}"
                    # Eine Zeile je Datei ohne Traceback: die Liste ist gekappt, das Protokoll nicht.
                    errlog.log(f"Analyse {path}: {text}")
                    if len(result["analysis_errors"]) < _MAX_ERRORS:
                        result["analysis_errors"].append({"path": path, "error": text})
                apply(path, gm, bk)
                report(done, total, label)
            if cancelled():
                result["cancelled"] = True
                for future in running:
                    future.cancel()
                break
            for p in itertools.islice(pending, len(finished)):
                running.add(pool.submit(measure, p))


def analyse_paths(cfg: dict, paths: list[str], parts: set[str],
                  should_cancel=None, on_tags_written=None, on_progress=None) -> dict:
    """BPM/Tonart und/oder Genre/Stimmung (parts) fuer genau diese Dateien,
    BPM/Tonart nach bpmkey_write_* wie eingestellt -- derselbe Weg wie der
    Scan-Schritt (_analyse_genremood()), nur ohne den Rest der Bibliothek.
    Fuer das Aufnehmen neuer Dateien (server._IngestJob)."""
    result: dict = {}
    if not paths or not parts:
        return result
    conn = db_mod.connect(cfg)
    try:
        _analyse_genremood(conn, cfg, result, True,
                           on_progress or (lambda *_: None),
                           should_cancel or (lambda: False),
                           on_tags_written=on_tags_written,
                           paths=set(paths), parts=set(parts))
    finally:
        conn.close()
    return result


def analysis_parts(cfg: dict) -> dict[str, bool]:
    """Welche Analysen fuer neue Dateien in Frage kommen: verfuegbar UND in den
    Einstellungen eingeschaltet UND mit einem Ort zum Schreiben (BPM/Tonart:
    nicht beide bpmkey_write_* auf "no"). Der Dialog zeigt nur diese."""
    from . import bpmkey, genremood
    bk = bpmkey.available() and any(
        cfg.get("measure_" + f, True) and bpmkey._mode(cfg.get("bpmkey_write_" + f, "if_empty")) != "no"
        for f in ("bpm", "key"))
    gm = genremood.available() and bool(
        cfg.get("measure_genre", True) or cfg.get("measure_mood", True))
    return {"bpmkey": bool(bk), "genremood": bool(gm)}


class ScanJob:
    """Ein laufender Scan im Hintergrund, abfragbar ueber den Server."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._cancel = False
        self.state: dict = {"running": False, "done": 0, "total": 0,
                            "phase": "bereit", "started": 0.0,
                            "finished": None, "error": "", "followup": False}

    def is_running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def start(self, cfg: dict, followup: bool = False, **kwargs) -> bool:
        """followup=True: nach dem Scan arbeitet der Aufrufer noch nach (Report
        bauen, server._after_scan()) und setzt state["followup"] am Ende selbst
        zurueck. Bis dahin fragt die Oberflaeche weiter -- sonst saehe sie
        einen Fehler dabei nie."""
        with self._lock:
            if self.is_running():
                return False
            self._cancel = False
            self.state = {"running": True, "done": 0, "total": 0,
                          "phase": "suchen", "started": time.time(),
                          "finished": None, "error": "", "followup": followup}
            self._thread = threading.Thread(
                target=self._run, args=(cfg,), kwargs=kwargs, daemon=True)
            self._thread.start()
            return True

    def _run(self, cfg: dict, **kwargs) -> None:
        def progress(done, total, phase):
            self.state["done"] = done
            self.state["total"] = total
            self.state["phase"] = phase

        try:
            result = run_scan(cfg, on_progress=progress,
                              should_cancel=lambda: self._cancel, **kwargs)
            self.state["finished"] = result
            self.state["phase"] = "abgebrochen" if result["cancelled"] else "fertig"
        except Exception as exc:                     # noqa: BLE001
            # Nie leer: ein MemoryError hat keinen Text, die Oberflaeche hielte
            # den Scan sonst fuer noch laufend.
            self.state["error"] = str(exc) or type(exc).__name__
            self.state["phase"] = "fehler"
            errlog.log("Scan", exc)
        finally:
            self.state["running"] = False

    def cancel(self) -> None:
        self._cancel = True
        self.state["phase"] = "wird abgebrochen"
