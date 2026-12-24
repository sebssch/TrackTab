"""
Historie eines Tracks (DJ-Ansicht, Reiter Info, und Zeilenmenue in Bearbeiten): wann was gemessen,
bearbeitet, von Auto Cue vorgeschlagen, uebernommen oder mit Rekordbox abgeglichen wurde.

Gelesen wird aus drei Protokollen im selben Ordner (audit_log.log_dir()):
  dj.log          Bearbeitungen und Messungen von Beatgrid, Phrasen und Cues (dieses Modul)
  autocue.log     Auto-Cue-Laeufe mit Sicherheit und Hinweisen (autocue/runlog.py)
  JJJJ-MM-TT.json Aenderungen an Dateien, Music.app und Rekordbox (audit_log.py)

dj.log haelt je Zeile nur, was sich geaendert hat, und wird bei _MAX_BYTES einmal nach
'dj.log.1' weggeschoben. Eintraege sind Daten, keine Texte: die bildet djHistory*() in dj.js.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
import unicodedata
from pathlib import Path

from . import audit_log, errlog, gridstore

NAME = "dj.log"
_AUTOCUE_NAME = "autocue.log"
_MAX_BYTES = 10 * 1024 * 1024
_LOCK = threading.Lock()

# Der Editor speichert nach jeder Aenderung (djQueueSave()). Aufeinanderfolgende
# Bearbeitungen mit hoechstens diesem Abstand zeigt der Verlauf als eine.
MERGE_GAP_S = 300
MAX_ENTRIES = 500

_TIME_FMT = "%Y-%m-%d %H:%M:%S"
_DAY_FILE = re.compile(r"^\d{4}-\d{2}-\d{2}\.json$")
# Pfadwechsel im Aenderungsprotokoll: detail "vorher <alt>", dahinter evtl. der Anlass.
_MOVES = ("verschoben", "automatisch verschoben", "music-umsortiert", "umbenannt")
_MOVE_NOTE = re.compile(r"(\.[A-Za-z0-9]{2,5}) \([^()/]*\)$")


# --- Schreiben ---

def write(path: str, event: str, cfg: dict | None = None, **data) -> None:
    """event: edit | autocue_apply | autocue_discard | lock | measure. Scheitert nie nach aussen."""
    try:
        line = json.dumps({"time": time.strftime(_TIME_FMT), "path": path, "event": event, **data},
                          ensure_ascii=False) + "\n"
        target = audit_log.log_dir(cfg) / NAME
        with _LOCK:
            if target.exists() and target.stat().st_size > _MAX_BYTES:
                os.replace(target, target.with_name(NAME + ".1"))
            with open(target, "a", encoding="utf-8") as fh:
                fh.write(line)
    except (OSError, TypeError, ValueError) as exc:
        errlog.quiet("DJ-Verlauf", exc)


def grid_info(grid: dict | None) -> dict | None:
    """Kurzfassung eines Beatgrids: Tempi der festen Abschnitte, Rampen, erster Schlag (s)."""
    if not grid:
        return None
    segs, beats = grid.get("segments") or [], grid.get("beats") or []
    if segs:
        fixed = [s for s in segs if not s.get("ramp")]
        return {"bpm": [round(float(s["bpm"]), 2) for s in fixed][:20],
                "ramps": len(segs) - len(fixed), "start": round(float(segs[0]["t"]), 3)}
    if not beats:
        return None
    return {"bpm": [gridstore._bpm_of(beats)], "ramps": 0, "start": round(beats[0][0] / 1000, 3)}


def _cue(c: dict) -> dict:
    out = {"slot": c.get("slot") or 0, "name": c.get("name") or "", "at": round(float(c["position_s"]), 3)}
    if c.get("loop_s") is not None:
        out["loop"] = round(float(c["loop_s"]), 3)
    if c.get("active"):
        out["active"] = True
    if c.get("color"):
        out["color"] = [int(v) for v in c["color"]]
    return out


def cue_delta(before: list, after: list) -> dict:
    """{"added": [...], "removed": [...]}: ein geaenderter Cue steht in beiden."""
    old, new = [_cue(c) for c in before], [_cue(c) for c in after]
    added = []
    for c in new:
        if c in old:
            old.remove(c)
        else:
            added.append(c)
    return {"added": added, "removed": old}


def changes(before: dict, after: dict, cues_before: list | None) -> dict:
    """Was ein Speichern geaendert hat, je Feld. before = Stand in dj_track davor, after = die
    geschickten Felder (None = zurueckgesetzt), cues_before = geltende Cues davor, None =
    unbekannt (dann ohne Einzelheiten). Unveraendertes fehlt."""
    out: dict = {}
    for field, value in after.items():
        if value is None:
            if before.get(field) is not None:
                out[field] = {"reset": True}
        elif value == before.get(field):
            continue
        elif field == "cues":
            counts = {"hot": sum(c["kind"] == "hot" for c in value)}
            counts["memory"] = len(value) - counts["hot"]
            if cues_before is None:
                out[field] = counts
                continue
            delta = cue_delta(cues_before, value)
            if delta["added"] or delta["removed"]:
                out[field] = {**counts, **delta}
        elif field == "grid":
            out[field] = {"before": grid_info(before.get("grid")), "after": grid_info(value)}
        elif field == "phrases":
            old = before.get("phrases")
            out[field] = {"before": None if old is None else len(old), "after": len(value)}
    return out


# --- Lesen ---

def _merge_cues(a: dict, b: dict) -> dict:
    """Zwei Cue-Aenderungen nacheinander als eine: Hin und Her hebt sich auf."""
    if "added" not in a or "added" not in b:
        return {"hot": b["hot"], "memory": b["memory"]}
    added, removed = list(a["added"]), list(a["removed"])
    for c in b["removed"]:
        if c in added:
            added.remove(c)
        else:
            removed.append(c)
    for c in b["added"]:
        if c in removed:
            removed.remove(c)
        else:
            added.append(c)
    return {"hot": b["hot"], "memory": b["memory"], "added": added, "removed": removed}


def _merge_changes(a: dict, b: dict) -> dict:
    out = dict(a)
    for field, new in b.items():
        old = out.get(field)
        if old is None or old.get("reset") or new.get("reset"):
            out[field] = new
        elif field == "cues":
            out[field] = _merge_cues(old, new)
        else:
            out[field] = {"before": old["before"], "after": new["after"]}
    return out


def _seconds(stamp: str) -> float:
    try:
        return time.mktime(time.strptime(stamp, _TIME_FMT))
    except ValueError:
        return 0.0


def merge_edits(entries: list) -> list:
    """Bearbeitungen kurz nacheinander zusammenfassen (aelteste zuerst). "since" = Beginn,
    "saves" = wie oft gespeichert wurde."""
    out: list = []
    for e in entries:
        last = out[-1] if out else None
        if (e.get("event") == "edit" and last is not None and last.get("event") == "edit"
                and _seconds(e["time"]) - _seconds(last["time"]) <= MERGE_GAP_S):
            out[-1] = {**last, "time": e["time"], "since": last.get("since") or last["time"],
                       "saves": last.get("saves", 1) + 1,
                       "changes": _merge_changes(last["changes"], e["changes"])}
        else:
            out.append(e)
    return out


def _nfc(path: str) -> str:
    return unicodedata.normalize("NFC", path)


def _needles(path: str) -> tuple[str, ...]:
    """So steht der Pfad in einer Protokollzeile. Vorfilter vor json.loads()."""
    return tuple({json.dumps(unicodedata.normalize(form, path), ensure_ascii=False)
                  for form in ("NFC", "NFD")} | {json.dumps(path, ensure_ascii=False)})


def _old_path(entry: dict) -> str:
    """Vorheriger Pfad aus einem Pfadwechsel-Eintrag, sonst ""."""
    detail = str(entry.get("detail") or "")
    if entry.get("action") == "convert" and ", vorher " in detail:
        # Original ersetzt (Papierkorb): Bearbeitungen und Verlauf gehoeren zur neuen Datei.
        detail = "vorher " + detail.split(", vorher ", 1)[1]
        return os.path.join(os.path.dirname(str(entry["path"])), detail[len("vorher "):])
    if entry.get("action") not in _MOVES or not detail.startswith("vorher "):
        return ""
    old = _MOVE_NOTE.sub(r"\1", detail[len("vorher "):])
    return old if old.startswith("/") else os.path.join(os.path.dirname(str(entry["path"])), old)


def _lines(target: Path) -> list[str]:
    try:
        return target.read_text(encoding="utf-8", errors="replace").splitlines()
    except FileNotFoundError:
        return []
    except OSError as exc:
        errlog.quiet("DJ-Verlauf lesen", exc)
        return []


def _entry(line: str, path: str) -> dict | None:
    try:
        entry = json.loads(line)
    except ValueError:
        return None
    return entry if isinstance(entry, dict) and _nfc(str(entry.get("path") or "")) == path else None


def _file_changes(folder: Path, path: str) -> tuple[list, list]:
    """Aenderungsprotokoll rueckwaerts lesen und dabei Pfadwechseln folgen.
    Rueckgabe: Eintraege (neueste zuerst) und [(Pfad, gueltig ab, gueltig bis)] -- unter
    demselben Pfad kann vorher oder spaeter eine andere Datei liegen, deren Eintraege nicht
    hierher gehoeren."""
    current = _nfc(path)
    names, found, needles = [(current, "", "9999")], [], _needles(path)
    try:
        days = sorted((f for f in folder.iterdir() if _DAY_FILE.match(f.name)), reverse=True)
    except OSError as exc:
        errlog.quiet("DJ-Verlauf lesen", exc)
        return [], names
    for day in days:
        for line in reversed(_lines(day)):
            if not any(n in line for n in needles):
                continue
            entry = _entry(line, current)
            if entry is None:
                continue
            stamp = f"{day.stem} {entry.get('time') or '00:00:00'}"
            found.append({"time": stamp, "event": "file", "action": str(entry.get("action") or ""),
                          "detail": str(entry.get("detail") or "")})
            old = _old_path(entry)
            if old and _nfc(old) != current:
                names[-1] = (current, stamp, names[-1][2])
                current = _nfc(old)
                names.append((current, "", stamp))
                needles = _needles(old)
    return found, names


def _own_entries(folder: Path, name: str, names: list) -> list:
    out, needles = [], {n: _needles(n) for n, _, _ in names}
    for target in (folder / (name + ".1"), folder / name):
        for line in _lines(target):
            for path, since, until in names:
                if not any(n in line for n in needles[path]):
                    continue
                entry = _entry(line, path)
                if entry is not None and entry.get("time") and since <= str(entry["time"]) <= until:
                    out.append(entry)
                    break
    return out


def read(path: str, cfg: dict | None = None) -> dict:
    """Verlauf eines Tracks, neueste zuerst: {"entries": [...], "more": Zahl der weggelassenen}."""
    folder = audit_log.log_dir(cfg)
    files, names = _file_changes(folder, path)
    entries = files[::-1] + _own_entries(folder, NAME, names)
    for e in _own_entries(folder, _AUTOCUE_NAME, names):
        entries.append({**e, "event": "autocue"})
    # In derselben Sekunde: erst messen, dann Auto Cue, dann uebernehmen oder bearbeiten.
    entries.sort(key=lambda e: (e["time"], {"measure": 0, "autocue": 1}.get(e["event"], 2)))
    entries = merge_edits(entries)[::-1]
    for e in entries:
        e.pop("path", None)
    return {"entries": entries[:MAX_ENTRIES], "more": max(0, len(entries) - MAX_ENTRIES)}
