"""
Backup einlesen und Umzug auf einen anderen Mac: Pfade der alten Datenbank den
Dateien am neuen Ort zuordnen, Datenbank und Einstellungen einsetzen, danach die
Pfade in Rekordbox korrigieren. Das Paket dafuer schreibt fullbackup.py; auch die
bisherigen Datenbank-Backups (.db, .db.zst, .db.gz) lassen sich so einlesen.

Ablauf (Sitzung in data/migrate/session.json, uebersteht einen Absturz):

    inspect() -> prepare() -> [copy_music()] -> match() -> resolve() -> apply()
              -> rekordbox_plan() -> rekordbox_apply() -> finish()

Regeln:
  - Gearbeitet wird an einer Kopie in data/migrate/. Die laufende Datenbank wird
    erst in apply() ersetzt, der bisherige Stand vorher gesichert.
  - Solange eine Sitzung offen ist (active()), ruht alles, was Pfade oder fremde
    Bibliotheken anfasst: Scan, Aufnehmen, Aufraeumen, Abgleiche (server._MOVE_ROUTES).
  - Tracks ohne Treffer bleiben mit allen Daten stehen, nie wird eine Zeile
    verworfen (apply() vergleicht die Zeilenzahl jeder Tabelle).
  - Musik wird nur ergaenzt, eine vorhandene Datei nie ueberschrieben.
"""
from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import sqlite3
import threading
import time
import zipfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import __version__
from . import audit_log
from . import backup as backup_mod
from . import config as cfgmod
from . import db as db_mod
from . import errlog
from . import fullbackup as fb
from . import media
from . import rblibrary
from . import scanner
from . import settings as settings_mod

MoveError = fb.BackupError
_norm = db_mod.path_norm_key
_LOCK = threading.RLock()


# ── Sitzung ───────────────────────────────────────────────────────────────

def folder(cfg: dict | None = None) -> Path:
    return cfgmod.resolve((cfg or cfgmod.load())["db_path"]).parent / "migrate"


def active(cfg: dict | None = None) -> bool:
    """Laeuft ein Umzug? Ein Dateitest, wird bei jedem POST gefragt."""
    return (folder(cfg) / "session.json").exists()


def session(cfg: dict) -> dict | None:
    try:
        data = json.loads((folder(cfg) / "session.json").read_text("utf-8"))
        return data if isinstance(data, dict) else {}
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        errlog.quiet("Umzug: Sitzung lesen", exc)
        return {}


def _save(cfg: dict, **values) -> dict:
    """Werte in die Sitzung schreiben. Neu angelegt wird sie nur von prepare() ("started"):
    ein Schritt, der eine beendete ueberlebt, darf den Umzugsmodus nicht wieder einschalten."""
    with _LOCK:
        known = session(cfg)
        if known is None and "started" not in values:
            raise MoveError("wrong_step", "Dieser Umzug ist schon beendet.")
        data = {**(known or {}), **values}
        cfgmod.atomic_write_text(folder(cfg) / "session.json", json.dumps(data, ensure_ascii=False))
        return data


def _need(cfg: dict, *phases: str) -> dict:
    data = session(cfg)
    if not data or data.get("phase") not in phases:
        raise MoveError("wrong_step", "Dieser Schritt passt gerade nicht. Bitte den Umzug neu öffnen.")
    return data


def finish(cfg: dict) -> None:
    """Sitzung beenden (fertig oder abgebrochen) und die Arbeitskopie entfernen."""
    base = folder(cfg)
    data = session(cfg) or {}
    if data.get("phase") == "swapped":
        # Die neue Datenbank gilt schon: ohne ihre Musikordner hielte der naechste Scan alles fuer fehlend.
        _take_settings(cfg, data)
    (base / "session.json").unlink(missing_ok=True)      # zuerst: sie haelt den Umzugsmodus
    shutil.rmtree(base, ignore_errors=True)


def _read_json(path: Path, default):
    try:
        return json.loads(path.read_text("utf-8"))
    except FileNotFoundError:
        return default
    except (OSError, ValueError) as exc:
        errlog.quiet(f"Umzug: {path.name} lesen", exc)
        return default


# ── 1. Quelle ansehen ─────────────────────────────────────────────────────

def inspect(source: str) -> dict:
    """Was steckt in der gewaehlten Datei oder dem Ordner? Nimmt einen Stand, den Ordner
    eines Macs oder TrackTab-Backup (dann der juengste Stand), eine der ZIP-Dateien und
    die bisherigen Datenbank-Backups."""
    path = Path(source)
    out = {"source": str(path), "set": None, "tracktab": None, "rekordbox": None, "db": None,
           "music": None, "manifest": None}
    if path.is_dir():
        found = _find_set(path)
        if found is None:
            raise MoveError("no_backup", "In diesem Ordner liegt kein TrackTab-Backup.")
        path = found
    elif path.name.endswith((".db", ".db.zst", ".db.gz")):
        return {**out, "db": str(path)}
    elif path.suffix.lower() == ".zip":
        try:
            with zipfile.ZipFile(path) as zf:
                names = set(zf.namelist())
        except (OSError, zipfile.BadZipFile) as exc:
            raise MoveError("damaged", f"Die ZIP-Datei ist beschädigt: {exc}") from exc
        if "quality.db" not in names:
            raise MoveError("no_backup", "Diese ZIP-Datei enthält keine TrackTab-Daten."
                            if "master.db" not in names else
                            "Das ist der Rekordbox-Teil. Bitte den Ordner des Backups wählen.")
        out["tracktab"] = str(path)
        path = path.parent
        if fb.read_manifest(path) is None:
            return out
    else:
        raise MoveError("no_backup", "Das ist kein TrackTab-Backup.")

    manifest = fb.read_manifest(path)
    if int(manifest.get("format") or 0) > fb.FORMAT or \
            db_mod.version_key((manifest.get("versions") or {}).get("tracktab", "")) > db_mod.version_key(__version__):
        raise MoveError("newer", "Das Backup stammt aus einer neueren TrackTab-Version "
                        f"({(manifest.get('versions') or {}).get('tracktab')}). Bitte zuerst TrackTab aktualisieren.")
    out.update(set=str(path), manifest=manifest)
    for key, name in (("tracktab", fb.TRACKTAB_ZIP), ("rekordbox", fb.REKORDBOX_ZIP)):
        if (path / name).is_file():
            out[key] = str(path / name)
    if out["tracktab"] is None:
        raise MoveError("no_backup", "TrackTab.zip fehlt in diesem Backup.")
    if fb.music_dir(path.parent).is_dir() and fb.load_music_index(path.parent):
        out["music"] = str(fb.music_dir(path.parent))
    return out


def _find_set(path: Path) -> Path | None:
    if fb.read_manifest(path) is not None:
        return path
    machines = [path]
    for base in (path, path / fb.ROOT_NAME):
        if base.is_dir():
            machines += [p for p in base.iterdir() if p.is_dir()]
    found = {m: sets for m in machines if (sets := fb.list_sets(m))}
    # Backup-Plan und einmalige Backups desselben Macs liegen oft nebeneinander.
    if len({fb.owner_of(m) or str(m) for m in found}) > 1:
        # Der neue Mac kann hier schon selbst gesichert haben: nie raten, welcher gemeint ist.
        names = ", ".join(sorted(m.name for m in found))
        raise MoveError("several_macs", f"Hier liegen Backups mehrerer Macs: {names}. "
                        "Bitte den Ordner des alten Macs wählen.", macs=names)
    sets = [s for group in found.values() for s in group]
    # Vollstaendige zuerst, darunter der juengste.
    sets.sort(key=lambda s: (s["complete"], s["created"]), reverse=True)
    return Path(sets[0]["path"]) if sets else None


# ── 2. Vorbereiten ────────────────────────────────────────────────────────

def _safe_extract(zf: zipfile.ZipFile, name: str, base: Path) -> None:
    """Eine Datei entpacken, nie ausserhalb von base (Pfade im ZIP sind nur Text)."""
    goal = (base / name).resolve()
    if not goal.is_relative_to(base.resolve()):
        raise MoveError("damaged", f"Ungültiger Pfad im Backup: {name}")
    goal.parent.mkdir(parents=True, exist_ok=True)
    room = shutil.disk_usage(goal.parent).free - fb._RESERVE
    with zf.open(name) as src, open(goal, "wb") as dst:
        while block := src.read(1 << 20):
            room -= len(block)
            if room < 0:                                 # die Groesse im ZIP ist nur eine Angabe
                raise MoveError("space", "Auf diesem Mac ist zu wenig Platz zum Entpacken.")
            dst.write(block)


def prepare(cfg: dict, info: dict, progress=None, cancelled=None) -> dict:
    """Pruefen, in die Arbeitskopie entpacken, Umzugsmodus an, Ordner vorschlagen."""
    progress = progress or (lambda *a: None)
    cancelled = cancelled or (lambda: False)
    if active(cfg):
        raise MoveError("running", "Es läuft schon ein Umzug.")
    if info["set"]:
        progress("verify", 0, 0)
        manifest = info["manifest"]
        part = (manifest.get("parts") or {}).get("tracktab") or {}
        if part.get("sha256") and fb._digest(Path(info["tracktab"]), cancelled) != part["sha256"]:
            raise MoveError("damaged", "TrackTab.zip ist beschädigt (Prüfsumme stimmt nicht).")
    base = folder(cfg)
    shutil.rmtree(base, ignore_errors=True)
    work = base / "daten"
    work.mkdir(parents=True)
    try:
        progress("unpack", 0, 0)
        if info["db"]:
            backup_mod._unpack_to(Path(info["db"]), work / "quality.db")
        else:
            with zipfile.ZipFile(info["tracktab"]) as zf:
                for entry in zf.infolist():
                    if cancelled():
                        raise fb.Cancelled
                    if not entry.is_dir():
                        _safe_extract(zf, entry.filename, work)
        backup_mod._validate(work / "quality.db")
        db_mod.forget_setup(work / "quality.db")        # gleicher Pfad wie beim letzten Umzug
        conn = db_mod.connect(cfg, str(work / "quality.db"))   # bringt das Schema auf Stand
        try:
            progress("folders", 0, 0)
            roots = _old_roots(conn, info["manifest"])
            for root in roots:
                root.update(_suggest(cfg, conn, root["old"], info["manifest"]))
        finally:
            conn.close()
        parts = {"settings": (work / "config.local.yaml").is_file(), "logs": (work / "logs").is_dir(),
                 "models": (work / "models").is_dir(), "browser": (work / "browser.json").is_file(),
                 "music": bool(info["music"]), "rekordbox": bool(info["rekordbox"])}
        return _save(cfg, phase="prepared", started=time.time(), info=info, roots=roots, parts=parts,
                     home=[(info["manifest"] or {}).get("home") or _guess_home(roots), str(Path.home())])
    except BaseException as exc:
        shutil.rmtree(base, ignore_errors=True)
        if isinstance(exc, backup_mod.NewerBackup):      # Datei ohne manifest.json daneben
            raise MoveError("newer", str(exc)) from exc
        if isinstance(exc, (sqlite3.Error, zipfile.BadZipFile, ValueError)):
            raise MoveError("damaged", f"Das Backup ist beschädigt: {exc}") from exc
        raise


def _paths_of(conn) -> list[str]:
    return [r[0] for r in conn.execute("SELECT path FROM files ORDER BY path")]


def _old_roots(conn, manifest: dict | None) -> list[dict]:
    """Musikordner des alten Macs mit der Zahl ihrer Tracks: aus dem Manifest, sonst
    (altes .db-Backup) der gemeinsame Ordner je Benutzer bzw. Laufwerk."""
    paths = _paths_of(conn)
    names = {r["path"]: r.get("music_dir", "") for r in (manifest or {}).get("library") or []}
    roots = list(names)
    groups: dict[tuple, list[str]] = defaultdict(list)
    for path in paths:
        if not any(fb._inside_fast(path, r) for r in roots):
            groups[Path(path).parts[1:3]].append(os.path.dirname(path))
    roots += [os.path.commonpath(g) for g in groups.values() if g]
    out = []
    for root in dict.fromkeys(roots):
        count = sum(1 for p in paths if fb._inside_fast(p, root))
        if count or root in names:
            out.append({"old": root, "count": count, "music_dir": names.get(root, "")})
    return out


def _guess_home(roots: list[dict]) -> str:
    for root in roots:
        parts = Path(root["old"]).parts
        if len(parts) > 2 and parts[1] == "Users" and parts[2] != "Shared":
            return str(Path(*parts[:3]))
    return ""


def _sample(conn, root: str, count: int = 150) -> list[str]:
    """Gleichmaessig verteilte Unterpfade eines alten Musikordners."""
    rest = [p for p in _paths_of(conn) if fb._inside_fast(p, root)]
    step = max(1, len(rest) // count)
    depth = len(Path(root).parts)
    return ["/".join(Path(p).parts[depth:]) for p in rest[::step]]


def align(sample: list[str], old: str, chosen: str) -> dict:
    """Welcher alte Ordner entspricht dem gewaehlten? Gewaehlt wird oft eine Ebene zu
    hoch oder zu tief; probiert werden beide Richtungen, der beste Treffer gilt.
    {"old", "new", "hits", "sample"}: old/new sind die Ordner, die sich entsprechen."""
    tail = Path(old).parts[1:]
    best = {"old": old, "new": chosen, "hits": 0, "sample": len(sample)}
    options = [("", chosen)]
    options += [("", os.path.join(chosen, *tail[-n:])) for n in range(1, min(4, len(tail)) + 1)]
    heads = Counter()
    for rel in sample:
        parts = rel.split("/")
        for n in range(1, min(3, len(parts) - 1) + 1):
            heads["/".join(parts[:n])] += 1
    options += [(head, chosen) for head, _n in heads.most_common(12)]
    for head, new in options:
        if not os.path.isdir(new):
            continue
        hits = sum(1 for rel in sample
                   if (not head or rel.startswith(head + "/"))
                   and os.path.isfile(os.path.join(new, rel[len(head) + 1:] if head else rel)))
        if hits > best["hits"]:
            best = {"old": os.path.join(old, head) if head else old, "new": new, "hits": hits,
                    "sample": len(sample)}
    return best


def _suggest(cfg: dict, conn, old: str, manifest: dict | None) -> dict:
    """Vorschlag fuer den neuen Ort: gleicher Pfad, gleicher Platz im neuen
    Benutzerordner, eingestellte Musikordner, uebliche Orte."""
    sample = _sample(conn, old)
    home = str(Path.home())
    before = (manifest or {}).get("home") or _guess_home([{"old": old}])
    candidates = [old]
    if before and fb._inside_fast(old, before):
        candidates.append(os.path.join(home, *Path(old).parts[len(Path(before).parts):]))
    candidates += fb.library_roots(cfg) + [os.path.join(home, "Music"), os.path.join(home, "Music", "Music")]
    best = {"old": old, "new": "", "hits": 0, "sample": len(sample)}
    for candidate in dict.fromkeys(candidates):
        if os.path.isdir(candidate):
            hit = align(sample, old, candidate)
            if hit["hits"] > best["hits"]:
                best = hit
            if best["hits"] == len(sample):
                break
    return {"match": best, "new": best["new"]}


def set_root(cfg: dict, index: int, chosen: str) -> dict:
    """Neuen Ordner zu einem alten waehlen; prueft gleich an einer Stichprobe."""
    data = _need(cfg, "prepared", "matched")
    root = data["roots"][index]
    conn = db_mod.connect(cfg, str(folder(cfg) / "daten" / "quality.db"))
    try:
        match_ = align(_sample(conn, root["old"]), root["old"], chosen.rstrip("/"))
    finally:
        conn.close()
    root.update(match=match_, new=match_["new"])
    return _save(cfg, phase="prepared", roots=data["roots"], result=None)


# ── 3. Musik aus dem Backup kopieren ──────────────────────────────────────

def copy_music(cfg: dict, index: int, target: str, progress=None, cancelled=None) -> dict:
    """Die Musikkopie eines alten Musikordners nach target/<Ordnername> bringen. Nur
    ergaenzen: gibt es dort schon eine Datei, bleibt sie. Was sich im Backup nicht lesen
    laesst (auch ganze Ordner), steht in "failed"."""
    progress = progress or (lambda *a: None)
    cancelled = cancelled or (lambda: False)
    data = _need(cfg, "prepared", "matched")
    root = data["roots"][index]
    source = Path(data["info"]["music"] or "")
    name = root.get("music_dir") or ""
    if not fb.inner_name(name) or not (source / name).is_dir():     # die Kopie kann seither umgezogen sein
        name = (fb.load_music_index(source.parent).get("roots") or {}).get(root["old"], "")
    if not data["info"]["music"] or not name or not (source / name).is_dir():
        raise MoveError("no_music", "Zu diesem Ordner liegt keine Musik im Backup.")
    if fb._inside(target, str(source.parent.parent)):
        raise MoveError("in_backup", "Bitte einen Ordner außerhalb des Backups wählen.")
    if not fb.inner_name(os.path.basename(root["old"])):
        raise MoveError("damaged", f"Ungültiger Pfad im Backup: {root['old']}")
    goal = Path(target) / os.path.basename(root["old"])
    if Path(target).name.casefold() == goal.name.casefold() and not goal.exists():
        goal = Path(target)                             # "Music" gewaehlt, "Music" gemeint
    unread: list[OSError] = []
    todo = [(p, goal / p.relative_to(source / name)) for p in fb._walk(source / name, unread)
            if not p.name.endswith(fb._PART_SUFFIXES)]
    # TrackTab legt im Backup keine Verweise an: ihr Ziel gehoert nicht zur Musik.
    links = [src for src, _dst in todo if src.is_symlink()]
    pairs = [(src, dst, src.stat().st_size) for src, dst in todo if not dst.exists()]
    extra = _extra_files(data, source, unread)
    # Was aus dem Backup kommt, bestimmt nie allein, wo es landet.
    refused = [src for src, dst in todo + extra if not _may_write(dst, data["home"][1])]
    refused += [src for src, _dst in extra if src.is_symlink() or
                src.suffix.lower() not in cfgmod.AUDIO_EXTENSIONS]
    refused += links
    blocked = set(refused)
    todo, extra = ([p for p in part if p[0] not in blocked] for part in (todo, extra))
    pairs = [p for p in pairs if p[0] not in blocked]
    if unread and not source.is_dir():                  # Sicherungsplatte weg
        raise unread[0]
    pairs += [(src, dst, src.stat().st_size) for src, dst in extra if not dst.exists()]
    need = sum(size for _s, _d, size in pairs)
    free = shutil.disk_usage(target).free
    if need + fb._RESERVE > free:
        raise MoveError("space", "Auf dem Ziel ist zu wenig Platz für die Musik.",
                        need=need + fb._RESERVE, free=free)
    failed = [{"path": str(exc.filename or source), "error": str(exc)} for exc in unread]
    failed += [{"path": str(path), "error": "gehört nicht zur Musik, nicht kopiert"}
               for path in dict.fromkeys(refused)]
    for exc in unread[:200]:
        errlog.log(f"Umzug: {exc.filename} lesen", exc)
    done = copied = 0
    progress("music", 0, need, (0, len(pairs)))
    for n, (src, dst, size) in enumerate(pairs, 1):
        if cancelled():
            raise fb.Cancelled
        try:
            fb._copy(src, dst)
            copied += 1
        except OSError as exc:
            if exc.errno == 28 or not source.is_dir():
                raise
            if not Path(target).is_dir():               # Zielplatte weg: nicht auf die Teilkopie zeigen
                raise MoveError("target_gone", "Der Zielordner ist nicht mehr erreichbar "
                                "(Laufwerk angeschlossen?).") from exc
            if len(failed) < 200:                       # so viele zeigt die Oberflaeche
                errlog.log(f"Umzug: {src} kopieren", exc)
            failed.append({"path": str(src), "error": str(exc)})
        done += size
        progress("music", done, need, (n, len(pairs)))
    set_root(cfg, index, str(goal))
    return {"copied": copied, "kept": len(todo) + len(extra) - len(pairs),
            "failed": failed[:200], "failed_count": len(failed), "target": str(goal)}


def _may_write(goal: Path, home: str) -> bool:
    """Darf copy_music() dorthin schreiben? Im Benutzerordner nicht in versteckte Ordner und
    nicht nach Library: dort legte ein manipuliertes Backup Dateien ab, die macOS oder das
    Terminal ausfuehrt (LaunchAgents, .zshenv). Cloud-Ordner liegen auch dort, die duerfen."""
    full, base = os.path.realpath(goal), os.path.realpath(home)
    if not fb._inside_fast(full, base):
        return True
    inner = [_norm(p) for p in Path(full).parts[len(Path(base).parts):]]
    if inner[0] == "library":
        return len(inner) > 2 and inner[1] in ("mobile documents", "cloudstorage")
    return not inner[0].startswith(".")


def _extra_files(data: dict, source: Path, errors: list) -> list[tuple[Path, Path]]:
    """Rekordbox-Tracks ausserhalb der Musikordner: an denselben Platz im neuen
    Benutzerordner. Was nicht im Benutzerordner lag, bleibt im Backup."""
    base, (before, home) = source / fb.EXTRA_DIR, data["home"]
    if not base.is_dir() or not before:
        return []
    out = []
    for path in fb._walk(base, errors):
        old = "/" + path.relative_to(base).as_posix()
        if fb._inside_fast(old, before):
            out.append((path, Path(home, *Path(old).parts[len(Path(before).parts):])))
    return out


# ── 4. Zuordnen ───────────────────────────────────────────────────────────

class _Places:
    """Alte Pfade an den neuen Ort uebersetzen, gegen die Dateien auf der Platte."""

    def __init__(self, roots: list[dict], home: list[str]) -> None:
        self.pairs = []
        for root in roots:
            hit = root.get("match") or {}
            if root.get("new"):
                self.pairs.append((hit.get("old") or root["old"], root["new"]))
        self.pairs.sort(key=lambda p: -len(p[0]))
        self.home = home
        self.disk: dict[str, list[tuple[str, int, float]]] = defaultdict(list)
        seen: set[tuple[str, int, int]] = set()
        for new in dict.fromkeys(n for _o, n in self.pairs):
            for dirpath, dirs, files in os.walk(new):
                dirs[:] = [d for d in dirs if not d.startswith(".")]
                for name in files:
                    full = os.path.join(dirpath, name)
                    try:
                        st = os.stat(full)
                    except OSError:
                        continue
                    # Liegt ein Musikordner in einem anderen, kommt jede Datei zweimal vorbei.
                    if (_norm(full), st.st_dev, st.st_ino) in seen:
                        continue
                    seen.add((_norm(full), st.st_dev, st.st_ino))
                    self.disk[_norm(full)].append((full, st.st_size, st.st_mtime))

    def text(self, path: str) -> str | None:
        """Neuer Pfad nur dem Namen nach; None ausserhalb der zugeordneten Ordner."""
        for old, new in self.pairs:
            if fb._inside_fast(path, old):
                return os.path.join(new, *Path(path).parts[len(Path(old).parts):])
        return None

    def files(self, path: str) -> list[tuple[str, int, float]]:
        goal = self.text(path)
        return self.disk.get(_norm(goal), []) if goal else []

    def existing(self, path: str) -> str | None:
        """Vorhandene Datei zu einem alten Pfad, auch im neuen Benutzerordner."""
        found = self.files(path)
        if len(found) == 1:
            return found[0][0]
        before, home = self.home
        if before and fb._inside_fast(path, before):
            goal = os.path.join(home, *Path(path).parts[len(Path(before).parts):])
            if os.path.isfile(goal):
                return goal
        return None


def match(cfg: dict, progress=None, cancelled=None) -> dict:
    """Jeden Track der Arbeitskopie seiner Datei am neuen Ort zuordnen. Schreibt nur
    match.json. Reihenfolge: gleicher Unterpfad und gleiche Groesse; gleicher
    Unterpfad, andere Groesse, gleiche Audio-Kennung; Audio-Kennung irgendwo in den
    neuen Ordnern, wenn eindeutig. Alles Weitere (mehrere Kandidaten, nur Name/Tags/
    Dauer passen) kommt nach "review" und gilt erst nach resolve()."""
    progress = progress or (lambda *a: None)
    cancelled = cancelled or (lambda: False)
    data = _need(cfg, "prepared", "matched")
    progress("list", 0, 0)
    places = _Places(data["roots"], data["home"])
    conn = db_mod.connect(cfg, str(folder(cfg) / "daten" / "quality.db"))
    try:
        rows = [dict(r) for r in conn.execute(
            "SELECT path, size, mtime, duration_s, artist, title, audio_hash FROM files ORDER BY path")]
        everything = db_mod.all_paths(conn)
    finally:
        conn.close()

    moves: dict[str, str] = {}
    stats: dict[str, list] = {}
    changed: list[str] = []                             # Tags anders: Zeile neu einlesen
    counts = Counter()
    open_rows: list[dict] = []
    by_key = Counter(_norm(r["path"]) for r in rows)
    check: list[tuple[dict, tuple]] = []
    review: list[dict] = []
    claims: dict[str, list[tuple[dict, tuple]]] = defaultdict(list)    # Datei -> Tracks

    def accept(row: dict, found: tuple, how: str) -> None:
        moves[row["path"]] = found[0]
        counts[how] += 1
        if found[1] == row["size"]:
            stats[found[0]] = [found[1], found[2]]
        else:
            changed.append(found[0])

    for row in rows:
        found = places.files(row["path"])
        if len(found) > 1:                              # Volume unterscheidet Gross/Klein
            exact = [f for f in found if os.path.basename(f[0]) == os.path.basename(row["path"])]
            found = exact if len(exact) == 1 else found
        if len(found) == 1 and by_key[_norm(row["path"])] == 1:
            claims[_norm(found[0][0])].append((row, found[0]))
        elif not found and places.text(row["path"]) is None and os.path.isfile(row["path"]):
            st = os.stat(row["path"])                   # liegt ausserhalb, ist aber da
            claims[_norm(row["path"])].append((row, (row["path"], st.st_size, st.st_mtime)))
        else:
            open_rows.append(row)
    for group in claims.values():
        fitting = [(r, f) for r, f in group if f[1] == r["size"] or f[0] == r["path"]]
        if len(fitting) == 1:
            accept(*fitting[0], "same")
        elif len(group) == 1:
            check.append(group[0])
        else:
            # Zwei alte Ordner liegen jetzt auf einem: welcher Track die Datei bekommt,
            # entscheidet der Nutzer.
            fitting = fitting or group
            review += [{"path": r["path"], "why": "shared", "candidates": [f[0]]} for r, f in fitting]
        if len(group) > 1:
            left = {r["path"] for r, _f in fitting}
            open_rows += [r for r, _f in group if r["path"] not in left]

    with ThreadPoolExecutor(max_workers=max(2, cfgmod.worker_count())) as pool:
        def hashes(paths: list[str], phase: str) -> dict[str, str]:
            out = {}
            for n, (path, digest) in enumerate(zip(paths, pool.map(media.audio_fingerprint, paths)), 1):
                if cancelled():
                    pool.shutdown(wait=False, cancel_futures=True)
                    raise fb.Cancelled
                out[path] = digest
                progress(phase, n, len(paths))
            return out

        found_hash = hashes([f[0] for _r, f in check], "audio")
        for row, found in check:
            digest = found_hash[found[0]]
            if digest and digest == row["audio_hash"]:
                accept(row, found, "retagged")
            else:
                review.append({"path": row["path"], "why": "changed", "candidates": [found[0]]})

        # Verschoben oder umbenannt: ueber die Audio-Kennung unter den Dateien, die
        # noch niemand beansprucht. Gleich grosse zuerst, das spart fast immer den Rest.
        wanted = defaultdict(list)
        for row in open_rows:
            if row["audio_hash"]:
                wanted[row["audio_hash"]].append(row)
        exts = {e.lower() for e in cfg["extensions"]} | cfgmod.AUDIO_EXTENSIONS
        taken = set(moves.values()) | {c for r in review for c in r["candidates"]}
        spare = {f[0]: f for hits in places.disk.values() for f in hits
                 if f[0] not in taken and os.path.splitext(f[0])[1].lower() in exts}
        by_hash: dict[str, list[tuple]] = defaultdict(list)
        if wanted and spare:
            sizes = {r["size"] for r in open_rows}
            first = [p for p, f in spare.items() if f[1] in sizes]
            for path, digest in hashes(first, "audio").items():
                by_hash[digest].append(spare[path])
            if any(h not in by_hash for h in wanted):
                later = [p for p in spare if spare[p][1] not in sizes]
                for path, digest in hashes(later, "audio").items():
                    by_hash[digest].append(spare[path])
    by_hash.pop("", None)
    still = []
    for row in open_rows:
        found = by_hash.get(row["audio_hash"] or "-", [])
        if len(found) == 1 and len(wanted[row["audio_hash"]]) == 1:
            accept(row, found[0], "moved")
            spare.pop(found[0][0], None)
        elif found:
            review.append({"path": row["path"], "why": "several", "candidates": [f[0] for f in found][:10]})
        else:
            still.append(row)

    missing = [r["path"] for r in still]
    if still and spare:
        progress("tags", 0, 0)
        from . import tags as tags_mod
        candidates = []
        for path, found in spare.items():
            if cancelled():
                raise fb.Cancelled
            try:
                candidates.append({"path": path, "size": found[1], **tags_mod.read_identity(path)})
            except Exception as exc:                     # noqa: BLE001
                errlog.quiet("Umzug: Tags lesen", exc)
        guess = scanner.find_moved_among(
            [{k: r[k] for k in ("path", "size", "duration_s", "artist", "title")} for r in still],
            candidates)["matches"]
        review += [{"path": a, "why": "tags", "candidates": [b]} for a, b in dict(guess).items()]
        missing = [p for p in missing if p not in guess]

    # Pfade ohne eigene Track-Zeile (Playlist-Reste, Verlauf, Vormerkungen): der
    # Ordner entscheidet, sofern am Ziel nicht schon ein anderer Eintrag steht.
    used = {_norm(p) for p in moves.values()} | {_norm(r["path"]) for r in rows}
    for path in sorted(everything - {r["path"] for r in rows}):
        goal = places.existing(path) or places.text(path)
        if goal and _norm(goal) not in used:
            used.add(_norm(goal))
            moves[path] = goal

    result = {"total": len(rows), "found": sum(counts.values()), **{k: counts[k] for k in
              ("same", "retagged", "moved")}, "review": len(review), "missing": len(missing)}
    cfgmod.atomic_write_text(folder(cfg) / "match.json", json.dumps(
        {"moves": moves, "stats": stats, "changed": changed, "review": review, "missing": missing},
        ensure_ascii=False))
    _save(cfg, phase="matched", result=result, decided={})
    return result


def details(cfg: dict, limit: int = 200) -> dict:
    """Offene und fehlende Tracks fuer die Anzeige."""
    data = session(cfg) or {}
    found = _read_json(folder(cfg) / "match.json", {})
    decided = data.get("decided") or {}
    return {"review": [{**r, "choice": decided.get(r["path"])} for r in found.get("review", [])[:limit]],
            "missing": found.get("missing", [])[:limit]}


def resolve_single(cfg: dict) -> dict:
    """Alle offenen Tracks mit genau einem Vorschlag uebernehmen. Wird eine Datei
    mehreren vorgeschlagen oder ist sie schon vergeben, bleibt der Track offen."""
    entries = details(cfg, 10 ** 9)["review"]
    single = [r for r in entries if len(r["candidates"]) == 1 and not r["choice"]]
    offered = Counter(r["candidates"][0] for r in single)
    used = {r["choice"] for r in entries if r["choice"]}
    return resolve(cfg, {r["path"]: r["candidates"][0] for r in single
                         if offered[r["candidates"][0]] == 1 and r["candidates"][0] not in used})


def resolve(cfg: dict, choices: dict[str, str | None]) -> dict:
    """Entscheidungen zu "review": {alter Pfad: Kandidat oder None = bleibt fehlend}.
    Nur angebotene Kandidaten gelten."""
    data = _need(cfg, "matched")
    offered = {r["path"]: r["candidates"] for r in
               _read_json(folder(cfg) / "match.json", {}).get("review", [])}
    decided = dict(data.get("decided") or {})
    for path, choice in choices.items():
        if path in offered and (choice is None or choice in offered[path]):
            decided[path] = choice
    chosen = [c for c in decided.values() if c]
    if len(chosen) != len(set(chosen)):
        raise MoveError("twice", "Eine Datei ist zwei Tracks zugeordnet.")
    return _save(cfg, decided=decided)


# ── 5. Einsetzen ──────────────────────────────────────────────────────────

def _table_counts(conn) -> dict[str, int]:
    return {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            for t in dict.fromkeys(t for t, _c in db_mod.PATH_COLUMNS)}


def _pairs(roots: list[dict]) -> list[tuple[str, str]]:
    """(alter Ordner, neuer Ordner) der zugeordneten Musikordner, der genaueste zuerst."""
    pairs = [((r.get("match") or {}).get("old") or r["old"], r["new"]) for r in roots if r.get("new")]
    return sorted(pairs, key=lambda p: -len(p[0]))


def _rule_path(value: str, pairs: list[tuple[str, str]], home: list[str], moves: dict[str, str]) -> str | None:
    """Pfad aus einer Listenregel am neuen Ort, None = laesst sich nicht sicher sagen."""
    if value in moves:
        return moves[value]
    full = value.rstrip("/")
    tail = value[len(full):]
    parts = Path(full).parts
    for old, new in pairs:
        if _norm(full) == _norm(old) or fb._inside_fast(full, old):
            return os.path.join(new, *parts[len(Path(old).parts):]) + tail
    # Ein Ordner darueber: nur, wenn darunter alles gleich geblieben ist.
    above = set()
    for old, new in pairs:
        if fb._inside_fast(old, full):
            rest = Path(old).parts[len(parts):]
            kept = [_norm(p) for p in Path(new).parts[-len(rest):]] == [_norm(p) for p in rest]
            above.add(str(Path(*Path(new).parts[:-len(rest)])) if kept else None)
    if above:
        goal = above.pop() if len(above) == 1 else None
        return goal + tail if goal else None
    if home[0] and fb._inside_fast(full, home[0]):
        goal = os.path.join(home[1], *parts[len(Path(home[0]).parts):])
        if os.path.exists(goal):
            return goal + tail
    return value if os.path.exists(full) else None


def _move_rules(conn, roots: list[dict], home: list[str], moves: dict[str, str]) -> list[str]:
    """Regeln auf den Dateipfad (Feld "p") in Smart Playlists nachziehen: sie stehen als JSON
    in playlists.rules, nicht in einer Pfadspalte. Liefert die Namen der Listen, deren Regel
    sich nicht sicher umschreiben laesst (auch Suchtexte des Playlist-Generators)."""
    pairs = _pairs(roots)
    open_: list[str] = []

    def only_old(text: str) -> bool:
        """Textstueck, das im alten Ordner vorkommt und im neuen nicht mehr."""
        return bool(text) and any(_norm(text) in _norm(a + "/") and _norm(text) not in _norm(b + "/")
                                  for a, b in pairs)

    for row in conn.execute("SELECT id, name, kind, rules FROM playlists WHERE rules IS NOT NULL").fetchall():
        try:
            spec = json.loads(row["rules"])
        except ValueError:
            continue
        if not isinstance(spec, dict):
            continue
        unsure, dirty = False, False
        if row["kind"] == "generator":
            query = _norm(str(spec.get("query") or ""))
            unsure = any(_norm(a) in query and _norm(a) != _norm(b) for a, b in pairs)
        for rule in spec.get("rules") or []:
            if not isinstance(rule, dict) or rule.get("field") != "p":
                continue
            value = str(rule.get("value") or "")
            if not value.startswith("/"):
                unsure |= only_old(value)
                continue
            goal = _rule_path(value, pairs, home, moves)
            if goal is None:
                unsure = True
            elif goal != value:
                rule["value"] = goal
                dirty = True
        if dirty:
            conn.execute("UPDATE playlists SET rules = ? WHERE id = ?",
                         (json.dumps(spec, ensure_ascii=False), row["id"]))
        if unsure:
            open_.append(row["name"])
    conn.commit()
    return open_


def chosen_hashes(cfg: dict) -> dict[str, str]:
    """Audio-Kennung der Dateien, die der Nutzer bestaetigt hat ("" = nicht lesbar). Mit
    ffmpeg, also ohne Server-Lock aufrufen."""
    paths = [new for new in (_need(cfg, "matched").get("decided") or {}).values() if new]
    with ThreadPoolExecutor(max_workers=max(2, cfgmod.worker_count())) as pool:
        return dict(zip(paths, pool.map(media.audio_fingerprint, paths)))


def build(cfg: dict, hashes: dict[str, str]) -> tuple[Path, dict[str, str], list[str], list[str]]:
    """Fertige Datenbank aus der Arbeitskopie: immer frisch, damit ein zweiter Versuch
    nach einem Absturz nicht doppelt umschreibt. hashes = chosen_hashes(). Liefert (Datei,
    {alt: neu}, [Listen mit offener Pfadregel, siehe _move_rules()], [neu zu messende Dateien])."""
    base = folder(cfg)
    data = _need(cfg, "matched")
    found = _read_json(base / "match.json", None)
    if found is None:
        raise MoveError("wrong_step", "Die Zuordnung fehlt. Bitte noch einmal zuordnen.")
    moves, stats, changed = found["moves"], found["stats"], list(found["changed"])
    decided = data.get("decided") or {}
    # Ein Pfad ohne eigenen Track (Verlauf, Playlist-Rest) weicht der Entscheidung.
    chosen = {_norm(new) for new in decided.values() if new}
    moves = {a: b for a, b in moves.items() if _norm(b) not in chosen}
    for old, new in decided.items():
        if new:
            moves[old] = new
            changed.append(new)
    ready = base / "neu.db"
    for suffix in ("", "-wal", "-shm"):
        ready.with_name(ready.name + suffix).unlink(missing_ok=True)
    backup_mod._vacuum_into(base / "daten" / "quality.db", ready)
    db_mod.forget_setup(ready)
    conn = db_mod.connect(cfg, str(ready))
    try:
        before = _table_counts(conn)
        # Karteileichen am neuen Ort (Zeile ohne Track) weichen dem Track, der dorthin
        # zieht. Das ist gewollt; ein Track selbst (files) darf nie verschwinden.
        replaced: dict[str, int] = {}
        db_mod.move_paths(conn, moves, {p: tuple(v) for p, v in stats.items()}, replaced)
        replaced.pop("files", None)
        after = _table_counts(conn)
        lost = {t: n for t in before if (n := before[t] - after[t] - replaced.get(t, 0))}
        if lost:
            raise MoveError("count", f"Kontrolle fehlgeschlagen, es wurde nichts geändert: {lost}")
        for path in changed:
            db_mod.refresh_external(conn, path)
        # Bestaetigt, aber nicht nachweislich dieselbe Aufnahme: die alten Messwerte gelten nicht.
        remeasure = [new for new in dict.fromkeys(decided.values()) if new
                     and db_mod.expire_measurements(conn, new, hashes.get(new, ""))]
        rules_open = _move_rules(conn, data["roots"], data["home"], moves)
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        conn.close()
    return ready, {a: b for a, b in moves.items() if a != b}, rules_open, remeasure


def _merge_log(src: Path, dst: Path) -> None:
    """Protokolldatei uebernehmen. Gibt es sie schon, kommen nur fehlende Zeilen dazu."""
    if not dst.exists():
        shutil.copyfile(src, dst)
        return
    have = dst.read_text("utf-8", "replace").splitlines()
    known = set(have)
    old = [line for line in src.read_text("utf-8", "replace").splitlines() if line not in known]
    if old:
        cfgmod.atomic_write_text(dst, "\n".join(old + have) + "\n")


def _known_file(name: str, rel: Path) -> bool:
    """Legt TrackTab so eine Datei in diesem Ordner selbst an? Alles andere im Backup bleibt dort."""
    if name == "favicons":
        return len(rel.parts) == 1 and rel.suffix == ".ico"
    if name == "models":                                # die Stimmentrennung laedt ihr Modell geprueft selbst
        from .autocue import library, package
        return len(rel.parts) == 3 and rel.parts[0] == "autocue-library" and library.valid_id(rel.parts[1]) \
            and rel.name in package.ALLOWED
    return rel.suffix in (".npz", ".json", ".log")


def _add_tree(src: Path, dst: Path) -> None:
    """Nur fehlende Dateien kopieren."""
    for path in fb._walk(src) if src.is_dir() else ():
        if path.is_symlink() or not _known_file(src.name, path.relative_to(src)):
            continue
        goal = dst / path.relative_to(src)
        if not goal.exists():
            goal.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, goal)


def new_settings(cfg: dict, text: str, roots: list[dict], home: list[str]) -> tuple[dict, list[str]]:
    """Einstellungen des alten Macs mit den Pfaden des neuen: ({schluessel: wert},
    [Pfade, die es hier nicht gibt, und unzulaessige Werte: beide entfallen])."""
    stored = cfgmod.yaml_load(text) or {}
    if not isinstance(stored, dict):
        return {}, []
    places = _pairs(roots)                              # der genaueste zuerst
    dropped: list[str] = []

    def move(value: str) -> str | None:
        """Neuer Pfad oder None, wenn es ihn nicht gibt."""
        full = os.path.expanduser(value)
        for old, new in places:
            if _norm(full) == _norm(old):
                return new
            if fb._inside_fast(full, old):
                goal = os.path.join(new, *Path(full).parts[len(Path(old).parts):])
                return goal if os.path.exists(goal) else None
        if home[0] and fb._inside_fast(full, home[0]):
            full = os.path.join(home[1], *Path(full).parts[len(Path(home[0]).parts):])
        return full if os.path.exists(full) else None

    out: dict = {}
    for key, value in stored.items():
        if key in settings_mod.MACHINE_KEYS or key == "library_paths":
            continue                                    # gehoeren zum Mac, nicht zum Bestand
        if key == "exclude_dirs" and isinstance(value, list):
            kept = []
            for entry in map(str, value):
                goal = move(entry) if "/" in entry else entry     # Namen bleiben
                (kept if goal else dropped).append(goal or entry)
            value = kept
        if isinstance(value, str) and value.startswith(("/", "~/")):
            goal = move(value)
            if goal is None:
                dropped.append(value)
                goal = ""
            value = goal
        out[key] = value
    # Zugeordnete Ordner; ein nicht zugeordneter bleibt stehen, dann gelten seine
    # Tracks als "nicht erreichbar" und niemand raeumt sie weg.
    out["library_paths"] = list(dict.fromkeys(_new_root(r) for r in roots)) or \
        list(cfg.get("library_paths") or [])
    out, refused = settings_mod.clean_imported(out)
    return out, dropped + refused


def _new_root(root: dict) -> str:
    """Der ganze Musikordner am neuen Ort. Hat align() eine Ebene tiefer getroffen,
    ist das der gewaehlte Ordner selbst."""
    return root.get("new") or root["old"]


def _take_settings(cfg: dict, data: dict) -> tuple[list[str], list[str]]:
    """Einstellungen und Musikordner zur eingesetzten Datenbank, danach Phase "applied".
    Liefert (entfallene Angaben, Probleme)."""
    problems: list[str] = []
    dropped: list[str] = []
    done = False
    if data.get("with_settings", True) and data["parts"]["settings"]:
        try:
            values, dropped = new_settings(
                cfg, (folder(cfg) / "daten" / "config.local.yaml").read_text("utf-8"), data["roots"], data["home"])
            settings_mod.import_local(values)
            done = True
        except Exception as exc:                             # noqa: BLE001
            errlog.log("Umzug: Einstellungen", exc)
            problems.append(f"Einstellungen: {exc}")
    if not done:                                             # die Ordner gehoeren zur Datenbank, nicht zur Auswahl
        try:
            settings_mod.import_local({"library_paths": [_new_root(r) for r in data["roots"]]}, merge=True)
        except Exception as exc:                             # noqa: BLE001
            errlog.log("Umzug: Ordner eintragen", exc)
            problems.append(f"Einstellungen: {exc}")
    _save(cfg, phase="applied")
    return dropped, problems


def _swap_database(cfg: dict, confirm_missing: bool, with_settings: bool, hashes: dict[str, str]) -> dict:
    """Datenbank austauschen, Phase "swapped"."""
    data = _need(cfg, "matched")
    result = data["result"]
    open_ = result["missing"] + sum(
        1 for r in details(cfg, 10 ** 9)["review"] if not (data.get("decided") or {}).get(r["path"]))
    if open_ > max(1, 0.01 * result["total"]) and not confirm_missing:
        raise MoveError("many_missing", f"{open_} von {result['total']} Tracks haben keine Datei.",
                        missing=open_, total=result["total"])
    ready, moves, rules_open, remeasure = build(cfg, hashes)
    cfgmod.atomic_write_text(folder(cfg) / "moves.json", json.dumps(moves, ensure_ascii=False))
    try:
        safety = backup_mod.restore_backup(ready, cfg)
    except db_mod.DatabaseInUse as exc:
        raise MoveError("db_in_use", str(exc)) from exc
    return _save(cfg, phase="swapped", safety=str(safety or ""), with_settings=with_settings,
                 remeasure=remeasure, open=open_, rules_open=rules_open)


def apply(cfg: dict, progress=None, cancelled=None, confirm_missing: bool = False,
          with_settings: bool = True, lock=None) -> dict:
    """Arbeitskopie einsetzen. Sichert den bisherigen Stand (backup.restore_backup()).
    lock = Server-Lock: er umschliesst nur den Austausch der Datenbank samt Einstellungen,
    das Kopieren von Protokollen und Modellen laeuft ohne ihn. Brach der letzte Versuch
    zwischen Datenbank und Einstellungen ab ("swapped"), geht es dort weiter."""
    progress = progress or (lambda *a: None)
    resumed = _need(cfg, "matched", "swapped")["phase"] == "swapped"
    hashes = {} if resumed else chosen_hashes(cfg)
    with lock or contextlib.nullcontext():
        progress("database", 0, 0)
        data = _need(cfg, "swapped") if resumed else _swap_database(cfg, confirm_missing, with_settings, hashes)
        # Ab hier gilt der neue Stand; was jetzt noch scheitert, kommt in den Bericht.
        dropped, problems = _take_settings(cfg, data)
    result, open_, work = data["result"], data["open"], folder(cfg) / "daten"
    moves, rules_open = _read_json(folder(cfg) / "moves.json", {}), data["rules_open"]
    progress("logs", 0, 0)
    cfg = cfgmod.load()
    try:
        logs = audit_log.log_dir(cfg)
        if (work / "logs").is_dir():
            for path in sorted((work / "logs").iterdir()):
                if path.is_file() and not path.is_symlink() and re.fullmatch(r"[\w-]+\.(json|log(\.1)?)", path.name):
                    _merge_log(path, logs / path.name)
        for old, new in moves.items():
            audit_log.log("verschoben", new, f"vorher {old}", cfg)
        for name in ("favicons", "models", "autocue-training"):
            _add_tree(work / name, cfgmod.base_dir() / name)
    except OSError as exc:
        errlog.log("Umzug: Protokoll und Modelle", exc)
        problems.append(f"Protokoll und Modelle: {exc}")
    report = {**result, "open": open_, "dropped": dropped, "problems": problems, "moved_paths": len(moves),
              "rules_open": rules_open}
    _save(cfg, report=report)
    return report


def clean_browser(items) -> dict[str, str]:
    """Nur die eigenen Schluessel der Oberflaeche, nur Text."""
    return {k: v for k, v in (items.items() if isinstance(items, dict) else ())
            if isinstance(v, str) and len(v) <= 5_000_000 and (k.startswith("tracktab.") or k == "stemsQuality")}


def browser_state(cfg: dict) -> dict:
    """Oberflaechen-Einstellungen aus dem Backup; leer, wenn der Nutzer die Einstellungen
    dieses Macs behalten wollte."""
    if not (session(cfg) or {}).get("with_settings", True):
        return {}
    return clean_browser(_read_json(folder(cfg) / "daten" / "browser.json", {}))


# ── 6. Rekordbox ──────────────────────────────────────────────────────────

def _rekordbox_inputs(cfg: dict) -> tuple[dict, dict, _Places]:
    data = _need(cfg, "applied")
    moves = _read_json(folder(cfg) / "moves.json", {})
    conn = db_mod.connect(cfg)
    try:
        ids = db_mod.rekordbox_content_ids(conn)
        # Steht eine Umbenennung noch aus, kennt Rekordbox den Track unter dem
        # vorherigen Pfad -- der fuehrt direkt zur heutigen Datei.
        back = {b: a for a, b in moves.items()}
        for path, prior in conn.execute(
                "SELECT path, prior_path FROM rekordbox_pending WHERE prior_path IS NOT NULL"):
            moves[prior] = path
            if prior in back:
                moves[back[prior]] = path
    finally:
        conn.close()
    return moves, ids, _Places(data["roots"], data["home"])


def rekordbox_version(cfg: dict, manifest: dict | None) -> dict:
    """Installiertes Rekordbox gegen das im Backup (rblibrary.version_verdict())."""
    backup = ((manifest or {}).get("versions") or {}).get("rekordbox") or ""
    installed = rblibrary.app_version(cfg)
    return {"installed": installed, "backup": backup,
            "verdict": rblibrary.version_verdict(installed, backup)}


def rekordbox_plan(cfg: dict) -> dict:
    """Welcher Fall liegt vor, und was wuerde geaendert? Liest nur."""
    moves, ids, places = _rekordbox_inputs(cfg)
    plan = rblibrary.plan_paths(rblibrary.read_library(), moves, ids, places.existing)
    plan["version"] = rekordbox_version(cfg, (session(cfg) or {})["info"]["manifest"])
    return plan


def rekordbox_apply(cfg: dict, confirm_version: bool = False) -> dict:
    """Pfade in Rekordbox korrigieren (rblibrary.apply_paths()), mit frischem Plan."""
    plan = rekordbox_plan(cfg)
    if plan["version"]["verdict"] == "missing":
        raise MoveError("rb_missing", "Die installierte Rekordbox-Version ist nicht erkennbar. "
                        "Bitte Rekordbox in den Einstellungen auswählen.", **plan["version"])
    if plan["version"]["verdict"] == "older":
        raise MoveError("rb_older", "Das installierte Rekordbox ist älter als das im Backup. "
                        "Bitte zuerst Rekordbox aktualisieren.", **plan["version"])
    if plan["version"]["verdict"] == "untested" and not confirm_version:
        raise MoveError("rb_untested", "Mit dieser Rekordbox-Version ist das nicht getestet.",
                        **plan["version"])
    if plan["case"] != "paths":
        return {"updated": 0, "skipped": 0, "case": plan["case"]}
    done = rblibrary.apply_paths(plan["fixes"])
    out = {"updated": len(done["updated"]), "skipped": len(done["skipped"]), "case": "paths"}
    _save(cfg, rekordbox=out)
    return out


def rekordbox_compare(cfg: dict) -> dict:
    """Beleg nach dem Umzug: Rekordbox.zip gegen die heutige Sammlung."""
    data = _need(cfg, "applied")
    if not data["info"]["set"] or not data["info"]["rekordbox"]:
        raise MoveError("no_rekordbox", "Dieses Backup enthält keine Rekordbox-Daten.")
    moves, _ids, places = _rekordbox_inputs(cfg)
    out = fb.compare_rekordbox(cfg, Path(data["info"]["set"]), moves)
    # Auch Tracks, die nur Rekordbox kennt, sind erwartet verschoben.
    for entry in list(out["tracks"]["path"]):
        if _norm(places.existing(entry["path"]) or "") == _norm(entry["now"]):
            out["tracks"]["path"].remove(entry)
            out["tracks"]["moved"].append(entry)
    t, p = out["tracks"], out["playlists"]
    out["same"] = not any(t[k] for k in ("missing", "path", "cues", "grid", "tags")) and \
        not any(p[k] for k in ("missing", "renamed", "entries", "order"))
    return out
