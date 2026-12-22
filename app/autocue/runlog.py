"""
Protokoll der Auto-Cue-Laeufe: wie sicher jede Stelle war und was warum fehlt.

Die Vorschau im DJ-Editor zeigt das bewusst nicht (Nutzervorgabe), zum spaeteren
Auswerten bleibt es hier. Eine JSON-Zeile je Lauf in 'autocue.log', im selben Ordner
wie das Aenderungsprotokoll, bei _MAX_BYTES einmal nach 'autocue.log.1' weggeschoben.
Nicht verwechseln mit der Tabelle autocue_log (Herkunftsnachweis fuers Training).
"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

from .. import audit_log, errlog

NAME = "autocue.log"
_MAX_BYTES = 5 * 1024 * 1024
_LOCK = threading.Lock()


def write(path: str, outcome: str, result: dict, model: str, cfg: dict | None = None) -> None:
    """outcome: saved | proposed | unchanged | preview | none | badgrid. Scheitert nie nach aussen."""
    entry = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "path": path, "outcome": outcome,
             "model": Path(model).name, "cues": len(result.get("cues") or []),
             "checks": result.get("checks") or [], "notes": result.get("notes") or []}
    if result.get("reasons"):
        entry["reasons"] = result["reasons"]
    try:
        line = json.dumps(entry, ensure_ascii=False) + "\n"
        target = audit_log.log_dir(cfg) / NAME
        with _LOCK:
            if target.exists() and target.stat().st_size > _MAX_BYTES:
                os.replace(target, target.with_name(NAME + ".1"))
            with open(target, "a", encoding="utf-8") as fh:
                fh.write(line)
    except (OSError, TypeError, ValueError) as exc:
        errlog.quiet("Auto-Cue-Protokoll", exc)
