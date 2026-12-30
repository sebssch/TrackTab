"""
Rekordbox-Bibliothek als Ganzes: Abzug fuer das komplette Backup, Vergleich
zweier Staende und die Pfadkorrektur nach einem Umzug auf einen anderen Mac.

Anders als rekordbox.py (einzelne Tracks, Playlisten, Cues) arbeitet dieses
Modul immer ueber alle Tracks und per SQL statt ueber ORM-Objekte: gelesen wird
in unter einer Sekunde, auch aus einer master.db, die in einem Backup liegt.

Geschrieben wird nur in apply_paths(), und dort nur FolderPath und FileNameL.
"""
from __future__ import annotations

import os
import plistlib
import re
import xml.parsers.expat
from collections import Counter
from pathlib import Path

from . import config as cfgmod
from . import db as db_mod
from . import media
from . import rekordbox

# Rekordbox-Versionen, mit denen Abzug, Vergleich und Pfadkorrektur an einer
# echten Bibliothek geprueft sind. Neue erst nach einem solchen Lauf eintragen.
TESTED_VERSIONS = ("7.3.0.0379",)

# So viele Tracks legt Rekordbox bei einer frischen Installation hoechstens
# selbst an (Demo-Tracks); mehr gilt als eigene Sammlung.
_DEMO_TRACKS = 10

_NODE_KIND = {0: "playlist", 1: "folder", 4: "smart"}


# ── Version ───────────────────────────────────────────────────────────────

def app_version(cfg: dict | None = None) -> str:
    """Version samt Build der eingestellten Rekordbox-App, "" ohne Rekordbox."""
    app = media.rekordbox_path(cfg or cfgmod.load())
    if not app:
        return ""
    try:
        with open(Path(app) / "Contents" / "Info.plist", "rb") as fh:
            info = plistlib.load(fh)
        return str(info.get("CFBundleShortVersionString") or info.get("CFBundleVersion") or "")
    except (OSError, plistlib.InvalidFileException, ValueError, AttributeError, xml.parsers.expat.ExpatError):
        return ""


def version_key(text: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", text or ""))


def version_verdict(installed: str, backup: str = "") -> str:
    """"missing" | "older" (als im Backup: nicht schreiben) | "untested" (nachfragen) | "ok"."""
    if not installed:
        return "missing"
    if backup and version_key(installed) < version_key(backup):
        return "older"
    return "ok" if installed in TESTED_VERSIONS else "untested"


# ── Lesen ─────────────────────────────────────────────────────────────────

def _open_file(path: Path):
    mod = rekordbox._import_pyrekordbox()
    rekordbox._stub_pyrekordbox_config(mod)
    try:
        return mod.MasterDatabase(path=path)
    except Exception as exc:                             # noqa: BLE001
        raise rekordbox.RekordboxUnavailable(
            f"Rekordbox-Datenbank konnte nicht geöffnet werden: {exc}") from exc


def _with_cursor(db, fn):
    raw = db.engine.raw_connection()
    try:
        cur = raw.cursor()
        try:
            return fn(cur)
        finally:
            cur.close()
    finally:
        raw.close()


def library_dir() -> Path:
    """Ordner mit master.db und share/ (Analysedateien, Cover)."""
    return rekordbox._resolve_master_db_path().parent


def export_master(dest: Path) -> None:
    """master.db samt WAL-Inhalt als eigenstaendige, weiter verschluesselte Datei
    nach 'dest' (VACUUM INTO). Nur lesend, geht auch bei laufendem Rekordbox, und
    beruehrt die Sicherungen in backup/rekordbox nicht."""
    dest.unlink(missing_ok=True)
    db = _open_file(rekordbox._resolve_master_db_path())
    try:
        _with_cursor(db, lambda cur: cur.execute("VACUUM INTO ?", (str(dest),)))
    finally:
        db.close()


def read_library(path: Path | None = None) -> dict:
    """Lebender Inhalt einer master.db (ohne Angabe: die aktuelle):
    {"tracks": {id: {path, title, artist, cues, grid, tags}}, "playlists": {id: {name,
    parent, kind, seq, smart, tracks: [id]}}, "counts": {...}}. cues/grid sind nur
    Vergleichswerte, keine lesbaren Daten."""
    db = _open_file(Path(path) if path else rekordbox._resolve_master_db_path())
    try:
        return _with_cursor(db, _read)
    finally:
        db.close()


_ALIVE = "COALESCE(rb_local_deleted, 0) = 0"


def _read(cur) -> dict:
    def rows(sql: str) -> list:
        return cur.execute(sql).fetchall()

    artists = {str(i): n or "" for i, n in rows("SELECT ID, Name FROM djmdArtist")}
    tracks: dict[str, dict] = {}
    for cid, folder, title, artist in rows(
            f"SELECT ID, FolderPath, Title, ArtistID FROM djmdContent WHERE {_ALIVE}"):
        tracks[str(cid)] = {"path": folder or "", "title": title or "",
                            "artist": artists.get(str(artist), ""),
                            "cues": [], "grid": [], "tags": []}

    cue_total = 0
    for cid, start, end, kind, comment in rows(
            f"SELECT ContentID, InMsec, OutMsec, Kind, Comment FROM djmdCue WHERE {_ALIVE}"):
        track = tracks.get(str(cid))
        if track is not None:
            track["cues"].append([start or 0, end or 0, kind or 0, comment or ""])
            cue_total += 1
    for cid, name, digest in rows(
            f"SELECT ContentID, Path, Hash FROM contentFile WHERE {_ALIVE}"):
        track = tracks.get(str(cid))
        if track is not None and Path(str(name or "")).name in ("ANLZ0000.DAT", "ANLZ0000.EXT"):
            track["grid"].append(f"{Path(str(name)).name}:{digest or ''}")
    names = {str(i): n or "" for i, n in rows(f"SELECT ID, Name FROM djmdMyTag WHERE {_ALIVE}")}
    tag_total = 0
    for cid, tag in rows(f"SELECT ContentID, MyTagID FROM djmdSongMyTag WHERE {_ALIVE}"):
        track = tracks.get(str(cid))
        if track is not None and str(tag) in names:
            track["tags"].append(names[str(tag)])
            tag_total += 1
    for track in tracks.values():
        for key in ("cues", "grid", "tags"):
            track[key].sort()

    playlists: dict[str, dict] = {}
    for pid, name, parent, attr, seq, smart in rows(
            f"SELECT ID, Name, ParentID, Attribute, Seq, SmartList FROM djmdPlaylist WHERE {_ALIVE}"):
        playlists[str(pid)] = {
            "name": name or "", "parent": None if parent in (None, "", "root") else str(parent),
            "kind": _NODE_KIND.get(attr, "playlist"), "seq": seq or 0, "smart": smart or "",
            "tracks": []}
    songs = rows(f"SELECT PlaylistID, ContentID, TrackNo, ID FROM djmdSongPlaylist WHERE {_ALIVE}")
    entries = 0
    for pid, cid, _no, _id in sorted(songs, key=lambda s: (s[2] or 0, str(s[3]))):
        node = playlists.get(str(pid))
        if node is not None and str(cid) in tracks:
            node["tracks"].append(str(cid))
            entries += 1

    history = rows(f"SELECT COUNT(*) FROM djmdHistory WHERE {_ALIVE} AND Attribute = 0")[0][0]
    kinds = Counter(p["kind"] for p in playlists.values())
    return {"tracks": tracks, "playlists": playlists, "counts": {
        "tracks": len(tracks), "playlists": kinds["playlist"], "folders": kinds["folder"],
        "smart": kinds["smart"], "entries": entries, "cues": cue_total,
        "mytags": tag_total, "history": history}}


def playlist_export(lib: dict) -> dict:
    """Lesbarer Playlistenbaum fuer Rekordbox.zip (playlists.json), mit Pfad und
    Titel statt nur IDs -- brauchbar auch ohne die verschluesselte master.db."""
    tracks = lib["tracks"]
    return {"format": 1, "counts": lib["counts"], "playlists": [
        {"id": pid, **{k: node[k] for k in ("name", "parent", "kind", "seq", "smart")},
         "tracks": [{"id": cid, **{k: tracks[cid][k] for k in ("path", "artist", "title")}}
                    for cid in node["tracks"]]}
        for pid, node in lib["playlists"].items()]}


# ── Vergleichen ───────────────────────────────────────────────────────────

def _names(lib: dict, pid: str) -> str:
    """Voller Name einer Playlist mit ihren Ordnern."""
    parts, seen = [], set()
    node = lib["playlists"].get(pid)
    while node is not None and pid not in seen:
        seen.add(pid)
        parts.append(node["name"])
        pid = node["parent"] or ""
        node = lib["playlists"].get(pid)
    return " / ".join(reversed(parts))


def compare(old: dict, new: dict, moves: dict[str, str] | None = None) -> dict:
    """Unterschiede zwischen zwei Staenden (read_library()). Zugeordnet wird ueber die
    Rekordbox-ID, sonst ueber den Pfad; 'moves' {alter Pfad: neuer Pfad} aus dem Umzug
    macht einen erwarteten Pfadwechsel zu "moved" statt "path".

    Liefert {"counts": {"old", "new"}, "tracks": {missing, added, path, moved, cues,
    grid, tags}, "playlists": {missing, added, renamed, entries, order}, "same": bool}.
    "same" laesst erwartete Pfadwechsel, neue Tracks und neue Playlisten ausser Acht:
    es heisst "vom alten Stand fehlt nichts und nichts ist anders"."""
    norm = db_mod.path_norm_key
    expected = {norm(a): norm(b) for a, b in (moves or {}).items()}
    by_path = {norm(t["path"]): cid for cid, t in new["tracks"].items() if t["path"]}

    out: dict[str, list] = {k: [] for k in
                            ("missing", "added", "path", "moved", "cues", "grid", "tags")}
    partner: dict[str, str] = {}
    for cid, track in old["tracks"].items():
        key = norm(track["path"])
        label = {"id": cid, "path": track["path"], "artist": track["artist"], "title": track["title"]}
        other = cid if cid in new["tracks"] else by_path.get(expected.get(key, key))
        if other is None:
            out["missing"].append(label)
            continue
        partner[cid] = other
        now = new["tracks"][other]
        now_key = norm(now["path"])
        if now_key != key:
            kind = "moved" if expected.get(key) == now_key else "path"
            out[kind].append({**label, "now": now["path"]})
        for field in ("cues", "grid", "tags"):
            if now[field] != track[field]:
                out[field].append(label)
    taken = set(partner.values())
    out["added"] = [{"id": cid, "path": t["path"], "artist": t["artist"], "title": t["title"]}
                    for cid, t in new["tracks"].items() if cid not in taken]

    lists: dict[str, list] = {k: [] for k in ("missing", "added", "renamed", "entries", "order")}
    new_names = {_names(new, pid): pid for pid in new["playlists"]}
    matched = set()
    for pid, node in old["playlists"].items():
        name = _names(old, pid)
        other = pid if pid in new["playlists"] else new_names.get(name)
        if other is None:
            lists["missing"].append({"name": name, "kind": node["kind"], "count": len(node["tracks"])})
            continue
        matched.add(other)
        if _names(new, other) != name:
            lists["renamed"].append({"name": name, "now": _names(new, other)})
        before = [partner.get(c) for c in node["tracks"]]
        after = new["playlists"][other]["tracks"]
        if before == after:
            continue
        lost, extra = Counter(before) - Counter(after), Counter(after) - Counter(before)
        if lost or extra:
            lists["entries"].append({"name": name, "lost": sum(lost.values()),
                                     "extra": sum(extra.values())})
        else:
            lists["order"].append({"name": name})
    lists["added"] = [{"name": _names(new, pid), "kind": n["kind"], "count": len(n["tracks"])}
                      for pid, n in new["playlists"].items() if pid not in matched]

    same = not any(out[k] for k in ("missing", "path", "cues", "grid", "tags")) and \
        not any(lists[k] for k in ("missing", "renamed", "entries", "order"))
    return {"counts": {"old": old["counts"], "new": new["counts"]},
            "tracks": out, "playlists": lists, "same": same}


# ── Pfade korrigieren (Umzug) ─────────────────────────────────────────────

def plan_paths(lib: dict, moves: dict[str, str], ids: dict[str, str], translate) -> dict:
    """Was apply_paths() aendern wuerde. Nur lesend.

    lib        read_library() der aktuellen Rekordbox-Sammlung
    moves      {alter Pfad: neuer Pfad} aus dem Umzug der TrackTab-Datenbank
    ids        {neuer Pfad: gemerkte Rekordbox-ID} aus TrackTab
    translate  Funktion alter Pfad -> vorhandene Datei am neuen Ort oder None, fuer
               Tracks, die TrackTab nicht kennt

    case (siehe technical_functions.de.md, "Umzug"):
      "empty"    Rekordbox ist leer -> erst die Bibliothek zurueckspielen
      "foreign"  andere Sammlung -> nichts schreiben
      "reimport" Musik wurde neu importiert, andere IDs -> nichts zu korrigieren
      "ok"       alle Pfade stimmen
      "paths"    Pfade korrigieren ("fixes")
    """
    norm = db_mod.path_norm_key
    target = {norm(a): b for a, b in moves.items()}
    known = {str(cid): path for path, cid in ids.items()}
    # Unter welchen alten Pfaden darf Rekordbox einen Track noch fuehren?
    came_from: dict[str, set[str]] = {}
    for a, b in moves.items():
        came_from.setdefault(norm(b), set()).add(norm(a))

    fixes: list[dict] = []
    missing: list[dict] = []
    foreign = present = right = 0
    current = {norm(t["path"]) for t in lib["tracks"].values()
               if t["path"] and os.path.isfile(t["path"])}
    claimed: dict[str, str] = {}
    duplicates: list[dict] = []
    for cid, track in lib["tracks"].items():
        path, key = track["path"], norm(track["path"])
        if not path.startswith("/"):
            continue                                    # Streaming-Titel, keine Datei
        own = known.get(cid)
        if own is not None:
            present += 1
            if key != norm(own) and key not in came_from.get(norm(own), ()):
                foreign += 1                            # ID passt, Track ist ein anderer
        new = target.get(key)
        if new is None and key in current:
            right += 1
            continue
        if new is None or not os.path.isfile(new):
            new = translate(path)
        if new is None:
            missing.append({"id": cid, "path": path, "artist": track["artist"], "title": track["title"]})
            continue
        if new == path:
            right += 1
            continue
        goal = norm(new)
        if goal != key and (goal in current or claimed.get(goal, key) != key):
            # Dort steht schon ein lebender Eintrag (neu importiert): zusammenfuehren
            # ist Sache von merge_duplicate_contents(), nie neue doppelte Pfade anlegen.
            # Standen zwei Eintraege schon vorher unter demselben Pfad, ziehen beide um.
            duplicates.append({"id": cid, "path": path, "new": new})
            continue
        claimed[goal] = key
        fixes.append({"id": cid, "old": path, "new": new})

    total = len(lib["tracks"])
    if total <= _DEMO_TRACKS and len(known) > _DEMO_TRACKS and not present:
        case = "empty"
    elif db_mod.mass_loss(foreign, present):
        case = "foreign"
    elif known and not present:
        own_paths = {norm(p) for p in ids}
        here = sum(1 for t in lib["tracks"].values() if norm(t["path"]) in own_paths)
        case = "reimport" if here * 2 > total else "foreign"
    else:
        case = "paths" if fixes else "ok"
    if case not in ("paths", "ok"):
        fixes = []
    return {"case": case, "total": total, "known": len(known), "present": present,
            "lost": len(known) - present if present else 0,
            "foreign": foreign, "right": right, "fixes": fixes, "missing": missing,
            "duplicates": duplicates}


_COUNTED = ("djmdContent", "djmdCue", "djmdPlaylist", "djmdSongPlaylist", "djmdSongMyTag",
            "djmdSongHistory", "contentFile")


def apply_paths(fixes: list[dict]) -> dict:
    """Pfade korrigieren: [{"id", "old", "new"}]. Schreibt nur FolderPath und
    FileNameL, keine Tags (anders als rekordbox.update_relocated_tracks()). Ein
    Eintrag gilt nur, wenn ID UND alter Pfad noch passen. Eine Sicherung und eine
    Transaktion fuer alles; stimmen danach die Anzahlen nicht oder gaebe es
    doppelte Pfade, wird nichts gespeichert.
    Liefert {"updated": [id], "skipped": [id]}."""
    rekordbox._check_writable()
    mod = rekordbox._import_pyrekordbox()

    def _run(db):
        from pyrekordbox.masterdb import models as tables
        from sqlalchemy import text

        def counts() -> dict:
            return {t: db.session.execute(text(f"SELECT COUNT(*) FROM {t}")).scalar()
                    for t in _COUNTED}

        def doubles() -> int:
            seen = Counter(db_mod.path_norm_key(c.FolderPath) for c in rows.values() if c.FolderPath)
            return sum(1 for n in seen.values() if n > 1)

        before = counts()
        rows = {str(c.ID): c for c in db.query(tables.DjmdContent) if rekordbox._live(c)}
        doubles_before = doubles()
        updated, skipped = [], []
        for fix in fixes:
            row = rows.get(str(fix["id"]))
            if row is None or db_mod.path_norm_key(row.FolderPath or "") != \
                    db_mod.path_norm_key(fix["old"]) or not os.path.isfile(fix["new"]):
                skipped.append(str(fix["id"]))
                continue
            row.FolderPath = fix["new"]
            row.FileNameL = Path(fix["new"]).name
            updated.append(str(fix["id"]))
        db.flush()
        if counts() != before or doubles() > doubles_before:
            db.session.rollback()
            raise RuntimeError("Kontrolle nach der Pfadkorrektur fehlgeschlagen, "
                               "es wurde nichts gespeichert.")
        db.commit()
        return {"updated": updated, "skipped": skipped}

    return rekordbox._with_malformed_retry(mod, _run)
