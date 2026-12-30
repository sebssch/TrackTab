"""
Taegliches Aenderungsprotokoll: was an Dateien geschrieben, neu kodiert,
verschoben oder in den Papierkorb gelegt wurde -- fuer Nachvollziehbarkeit
durch einen Menschen (oder eine KI) im Nachhinein, nicht fuer Debugging der
Anwendung selbst (dafuer gibt es keine eigene Log-Datei). Eine Zeile pro
Aktion (JSON Lines: ein JSON-Objekt je Zeile), eine Datei pro Kalendertag
unter logs_path. Wird nicht automatisch geloescht.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from . import config as cfgmod

_NAME_FMT = "%Y-%m-%d.json"
_LOCK = threading.Lock()


def log_dir(cfg: dict | None = None) -> Path:
    cfg = cfg or cfgmod.load()
    d = cfgmod.resolve(cfg.get("logs_path", "logs"))
    d.mkdir(parents=True, exist_ok=True)
    return d


def log(action: str, path: str, detail: str = "", cfg: dict | None = None) -> None:
    """Haengt eine JSON-Zeile an die Log-Datei des heutigen Tages an.

    Ein Protokollierungsfehler (z.B. Ordner nicht schreibbar) darf die
    eigentliche, bereits erfolgreich abgeschlossene Aktion nicht nachtraeglich
    scheitern lassen -- deshalb wird ein OSError hier verschluckt.
    """
    cfg = cfg or cfgmod.load()
    entry = {"time": time.strftime("%H:%M:%S"), "action": action, "path": path}
    if detail:
        entry["detail"] = detail
    try:
        with _LOCK:
            with open(log_dir(cfg) / time.strftime(_NAME_FMT), "a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except (OSError, UnicodeEncodeError):        # Pfad mit ungueltigen Bytes (lone surrogate)
        pass


_MOVE_SUFFIX = " (Music.app)"
_MOVE_ACTIONS = ("verschoben", "automatisch verschoben")


def move_chain(cfg: dict | None = None) -> dict[str, str]:
    """Alle protokollierten Verschiebungen ("verschoben", detail "vorher <alt>")
    als {alt: neu}, aelteste zuerst eingelesen -- ein spaeterer Eintrag fuer
    denselben alten Pfad gewinnt. Fuer den Rekordbox-Pfadabgleich: verliert
    Rekordbox eine Verschiebung, fuehrt die Kette vom dort stehenden Pfad zum
    heutigen (resolve_move()). Schluessel/Werte in NFC."""
    import unicodedata
    out: dict[str, str] = {}
    try:
        files = sorted(log_dir(cfg).glob("*.json"))
    except OSError:
        return out
    for f in files:
        try:
            lines = f.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for line in lines:
            if 'verschoben"' not in line:
                continue
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            detail = str(entry.get("detail") or "")
            # "automatisch verschoben" = _try_relocate() (Zugriff auf eine fehlende
            # Datei), sonst fehlten diese Schritte in der Kette.
            if entry.get("action") not in _MOVE_ACTIONS or not detail.startswith("vorher "):
                continue
            old = detail[len("vorher "):]
            if old.endswith(_MOVE_SUFFIX):
                old = old[:-len(_MOVE_SUFFIX)]
            new = str(entry.get("path") or "")
            if old and new and old != new:
                out[unicodedata.normalize("NFC", old)] = unicodedata.normalize("NFC", new)
    return out


# Dateien, die TrackTab selbst kodiert hat: kein Original mehr, also keine Herkunft.
NOT_ORIGINAL = ("reencode", "convert", "stems")


def reencoded_paths(cfg: dict | None = None, actions: tuple[str, ...] = ("reencode",)) -> set[str]:
    """Heutige Pfade (NFC) aller Dateien, deren Bitrate TrackTab je korrigiert hat.
    Mit actions=NOT_ORIGINAL auch die Ergebnisse von "Format konvertieren" und Stems."""
    import unicodedata
    found: set[str] = set()
    try:
        files = sorted(log_dir(cfg).glob("*.json"))
    except OSError:
        return found
    for f in files:
        try:
            lines = f.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for line in lines:
            if not any(f'"{a}"' in line for a in actions):
                continue
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if entry.get("action") in actions and entry.get("path"):
                found.add(unicodedata.normalize("NFC", str(entry["path"])))
    chain = move_chain(cfg) if found else {}
    return found | {resolve_move(chain, p) for p in found}


def resolve_move(chain: dict[str, str], path: str) -> str:
    """Folgt der Kette aus move_chain() bis zum letzten bekannten Pfad (oder
    'path' selbst, wenn es keinen Eintrag gibt). Zyklen brechen ab.
    Die Kette haengt nur am Pfad: landet spaeter eine ANDERE Datei unter einem
    alten Pfad und wandert weiter, fuehrt sie zu dieser. Aufrufer pruefen das
    Ergebnis deshalb selbst (server._post_rekordbox_scan(): Laenge)."""
    import unicodedata
    current = unicodedata.normalize("NFC", path)
    seen = {current}
    while current in chain:
        current = chain[current]
        if current in seen:
            break
        seen.add(current)
    return current
