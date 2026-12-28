"""
Datei-Walk ueber die Bibliothek.
"""
from __future__ import annotations

import os
import re
import unicodedata
from pathlib import Path



def _dir_key(path: str) -> str:
    """Vergleichsform eines Ordnerpfads. NFC: Ordnerauswahl und Dateisystem
    liefern Umlaute nicht zwingend gleich zerlegt."""
    return unicodedata.normalize("NFC", path).rstrip("/").lower()


def _exclusions(cfg: dict) -> tuple[set[str], set[str]]:
    """cfg["exclude_dirs"] in (namen, pfade) teilen: ein Eintrag mit "/" meint
    genau diesen Ordner, jeder andere alle Ordner dieses Namens."""
    names: set[str] = set()
    paths: set[str] = set()
    for entry in cfg["exclude_dirs"] or []:
        entry = str(entry)
        if "/" not in entry:
            names.add(entry.lower())
            continue
        full = os.path.expanduser(entry)
        paths.update((_dir_key(full), _dir_key(os.path.realpath(full))))
    return names, paths


def iter_files(cfg: dict, roots: list[str] | None = None):
    """Liefert (pfad, groesse, mtime) fuer alle passenden Audiodateien."""
    exts = {e.lower() for e in cfg["extensions"]}
    names, skip_paths = _exclusions(cfg)
    paths = roots if roots else cfg["library_paths"]

    seen: set[str] = set()
    for root in paths:
        base = Path(os.path.expanduser(str(root)))
        if not base.exists():
            continue
        if base.is_file():
            if base.suffix.lower() in exts:
                st = base.stat()
                yield str(base), st.st_size, st.st_mtime
            continue

        for dirpath, dirnames, filenames in os.walk(base, followlinks=False):
            dirnames[:] = [
                d for d in dirnames
                if d.lower() not in names and not d.startswith(".")
                and not (skip_paths and _dir_key(os.path.join(dirpath, d)) in skip_paths)
            ]
            for name in filenames:
                if name.startswith("._") or Path(name).suffix.lower() not in exts:
                    continue
                full = os.path.join(dirpath, name)
                if full in seen:
                    continue
                seen.add(full)
                try:
                    st = os.stat(full)
                except OSError:
                    continue
                yield full, st.st_size, st.st_mtime


def expand_picked(exts: list[str], excluded: list[str], picked: list[str],
                  limit: int) -> tuple[list[str], list[str], bool]:
    """Auswahl aus dem Oeffnen-Dialog (Dateien und Ordner gemischt) in
    einzelne Audiodateien aufloesen: Ordner samt Unterordnern nach derselben
    Regel wie der Scan (iter_files()), je Ordner nach Pfad sortiert, jede
    Datei einmal.

    Liefert (dateien, uebersprungen, zu_viele). 'uebersprungen' sind nur
    einzeln gewaehlte Dateien mit fremder Endung -- dass in einem Ordner auch
    Cover und Textdateien liegen, ist keine Meldung wert. Bei mehr als
    'limit' Dateien bricht die Suche ab (zu_viele = True), damit ein
    versehentlich gewaehltes Laufwerk nicht komplett durchlaufen wird."""
    cfg = {"extensions": exts, "exclude_dirs": excluded, "library_paths": []}
    files: dict[str, None] = {}
    skipped: list[str] = []
    for path in picked:
        if not os.path.isdir(path):
            if Path(path).suffix.lower() in exts:
                files[path] = None
            else:
                skipped.append(path)
            if len(files) > limit:
                return [], skipped, True
            continue
        found: list[str] = []
        for full, _size, _mtime in iter_files(cfg, [path]):
            found.append(full)
            if len(files) + len(found) > limit:
                return [], skipped, True
        files.update(dict.fromkeys(sorted(found)))
    return list(files), skipped, False


def is_library_file(cfg: dict, path: str) -> bool:
    """Dieselbe Regel wie iter_files() fuer EINEN Pfad (Datei-Beobachter,
    app/newfiles.py): passende Endung, kein '._'-Begleiter, unterhalb eines
    Bibliotheksordners, kein versteckter oder ausgeschlossener Ordner dazwischen.
    Prueft nicht, ob die Datei existiert."""
    name = os.path.basename(path)
    if name.startswith("._") or Path(name).suffix.lower() not in {
            e.lower() for e in cfg["extensions"]}:
        return False
    names, skip_paths = _exclusions(cfg)
    for root in cfg["library_paths"] or []:
        for base in {os.path.expanduser(str(root)).rstrip("/"),
                     os.path.realpath(os.path.expanduser(str(root))).rstrip("/")}:
            if not base or not path.startswith(base + "/"):
                continue
            dirs = path[len(base) + 1:].split("/")[:-1]
            if any(d.startswith(".") or d.lower() in names for d in dirs):
                continue
            if not any(_dir_key("/".join([base, *dirs[:i + 1]])) in skip_paths
                       for i in range(len(dirs))):
                return True
    return False


def count_files(cfg: dict, roots: list[str] | None = None) -> int:
    return sum(1 for _ in iter_files(cfg, roots))


# ── Verschobene Dateien wiederfinden ────────────────────────────────────────
# Music.app raeumt seinen Medienordner nach Tags auf: wer die Tags aendert und
# den Track danach dort abspielt, findet ihn anschliessend unter
# Interpret/Album/Titel wieder -- neuer Ordner UND neuer Dateiname. Der Pfad in
# quality.db zeigt dann ins Leere, obwohl die Datei noch da ist.
#
# Wiedererkannt wird ueber vier Merkmale. Keins davon traegt allein:
#   size      haelt eine Verschiebung aus, aber nicht unseren eigenen
#             Tag-Schreibvorgang (db.update_tags() zieht size/mtime bewusst
#             nicht nach, die Zeile ist danach also veraltet) -- und bei
#             Duplikaten kollidiert sie.
#   basename  haelt den Umzug aus, aber nicht das Umbenennen durch Music.app.
#   tags      genau das, wonach Music.app einsortiert -- aber eine zweite
#             Kopie desselben Tracks traegt dieselben.
#   duration  ueberlebt Tag-Aenderung und Umzug unveraendert, ist aber fuer
#             sich genommen viel zu unspezifisch.
# Deshalb: mindestens ZWEI Merkmale muessen stimmen, und der beste Kandidat
# muss eindeutig besser sein als der zweitbeste. Alles andere wird als
# "nicht gefunden" bzw. "mehrdeutig" gemeldet statt geraten -- ein falsch
# verknuepfter Pfad waere schlimmer als gar keiner.
_DURATION_TOLERANCE_S = 1.0


def _norm(value) -> str:
    # NFC: Rekordbox liefert Titel mit Umlauten zerlegt (NFD), Tags und
    # Dateisystem meist zusammengesetzt -- ohne Angleichen passte kein Titel
    # mit Umlaut.
    return " ".join(unicodedata.normalize("NFC", str(value or "")).strip().lower().split())


def _fold(value) -> str:
    """Wie _norm(), dazu ohne Akzente (e mit Trema = e) -- nur fuer den
    lockeren Vergleich (loose=True in _score_candidates())."""
    text = unicodedata.normalize("NFKD", str(value or ""))
    return _norm("".join(ch for ch in text if not unicodedata.combining(ch)))


# Nur abschneiden, wenn danach noch ein Name vor der Endung steht -- sonst
# wuerden "22.mp3" und "7.mp3" beide zu "mp3" und galten als gleich.
_TRACK_NO = re.compile(r"^\d+(?:-\d+)?[ .]+(?=.+\.[^.]+$)")


def _base_key(path: str, loose: bool) -> str:
    """Dateiname zum Vergleich: NFC; locker zusaetzlich ohne fuehrende
    Tracknummer (Music.app setzt sie je nach Album an oder ab) und Akzente."""
    base = unicodedata.normalize("NFC", os.path.basename(path))
    if not loose:
        return base
    return _fold(_TRACK_NO.sub("", base))


def _score_candidates(missing: list[dict], candidates: list[dict],
                       require_same_ext: bool = False, loose: bool = False) -> dict:
    """Scoring-Kern von find_moved()/find_moved_among(): 'candidates' sind
    bereits vollstaendig aufgeloeste Dicts mit path/size/artist/title/
    duration_s -- kein Datei-/Tag-Zugriff mehr noetig. Liefert
    {"matches": {alt: neu}, "ambiguous": {alt: [neu, ...]}}.

    require_same_ext  Kandidaten mit abweichender Dateiendung faellen komplett
                       raus, egal wie hoch ihr Score sonst waere -- fuer den
                       Rekordbox-Pfadabgleich (find_moved_among()): eine
                       Formataenderung (z.B. mp3 -> m4a durch Neu-Encoding)
                       ist keine reine Verschiebung, sondern eine andere
                       Datei. Rekordbox' Analyse (Cues/Wellenform) haengt am
                       konkreten Encoding -- ein falscher Format-Relink wuerde
                       sie stillschweigend auf die falsche Datei zeigen
                       lassen. Der bestehende Music.app-Relink (find_moved())
                       bleibt ohne diese Einschraenkung.
    loose              Lockerer Tag-Vergleich fuer den Rekordbox-Pfadabgleich:
                       Titel zaehlt auch ohne passenden Interpreten, beide ohne
                       Akzente, Dateiname ohne Tracknummer. Grund: bis eine
                       Verschiebung in Rekordbox ankommt, hat man die Tags oft
                       schon korrigiert (Akzent ergaenzt, ft. -> feat.), dann
                       blieb nur die Dauer als Merkmal. Die Treffer werden im
                       Abgleich-Popup bestaetigt, nie still uebernommen."""
    matches: dict[str, str] = {}
    ambiguous: dict[str, list[str]] = {}
    taken: set[str] = set()

    # Erst alle Zeilen bewerten, dann nach bester Punktzahl absteigend vergeben:
    # in Eingabereihenfolge nahm eine Zeile mit schwachem Treffer (2 Punkte) der
    # Zeile, zu der die Datei eindeutig gehoert (4 Punkte), den Kandidaten weg.
    rated: list[tuple[str, list[tuple[int, str]]]] = []
    for row in missing:
        old_path = str(row.get("path") or "")
        if not old_path:
            continue
        want_size = int(row.get("size") or 0)
        want_base = _base_key(old_path, loose)
        norm = _fold if loose else _norm
        want_artist, want_title = norm(row.get("artist")), norm(row.get("title"))
        want_dur = float(row.get("duration_s") or 0.0)
        want_ext = os.path.splitext(old_path)[1].lower()

        scored: list[tuple[int, str]] = []
        for cand in candidates:
            path = cand["path"]
            if require_same_ext and os.path.splitext(path)[1].lower() != want_ext:
                continue                 # anderes Dateiformat -- keine Verschiebung
            score = 0
            if want_size and cand["size"] == want_size:
                score += 1
            if _base_key(path, loose) == want_base:
                score += 1
            if loose:
                if want_title and norm(cand["title"]) == want_title:
                    score += 1
            elif want_artist and want_title \
                    and _norm(cand["artist"]) == want_artist \
                    and _norm(cand["title"]) == want_title:
                score += 1
            if want_dur > 0 and (cand["duration_s"] or 0) > 0 \
                    and abs(cand["duration_s"] - want_dur) <= _DURATION_TOLERANCE_S:
                score += 1
            if score >= 2:
                scored.append((score, path))
        if scored:
            scored.sort(key=lambda x: (-x[0], x[1]))
            rated.append((old_path, scored))

    # Stabil: bei gleicher Punktzahl bleibt die Eingabereihenfolge.
    rated.sort(key=lambda item: -item[1][0][0])
    for old_path, scored in rated:
        scored = [(score, path) for score, path in scored if path not in taken]
        if not scored:
            continue                     # schon einer anderen Zeile zugeordnet
        best_score = scored[0][0]
        best = [path for score, path in scored if score == best_score]
        if len(best) == 1:
            matches[old_path] = best[0]
            taken.add(best[0])
        else:
            ambiguous[old_path] = best[:5]

    return {"matches": matches, "ambiguous": ambiguous}


def find_moved(cfg: dict, missing: list[dict], known_paths: set[str],
               roots: list[str] | None = None, max_candidates: int = 50_000) -> dict:
    """Sucht zu Datenbankzeilen, deren Datei nicht mehr am gespeicherten Pfad
    liegt, dieselbe Datei an ihrem neuen Ort -- Kandidatenpool ist ein
    frischer Festplatten-Scan (siehe find_moved_among() fuer den Fall, dass
    der Kandidatenpool schon feststeht, z.B. aus der eigenen files-Tabelle).

    missing      Zeilen als Dicts mit path/size/duration_s/artist/title
    known_paths  alle Pfade, die die Datenbank kennt -- als Kandidat kommt nur
                 in Frage, was auf der Platte liegt und zu keiner Zeile
                 gehoert. Eine Datei mit eigener Zeile ist bereits verknuepft;
                 sie einer zweiten Zeile zuzuschlagen waere falsch.

    Liefert {"matches": {alt: neu}, "ambiguous": {alt: [neu, ...]},
             "checked": Zahl der geprueften Kandidaten, "truncated": bool}.
    """
    from . import tags as tags_mod

    raw: list[tuple[str, int]] = []
    truncated = False
    for path, size, _mtime in iter_files(cfg, roots):
        if path in known_paths:
            continue
        if len(raw) >= max_candidates:
            truncated = True
            break
        raw.append((path, size))

    # Tags und Dauer kosten je Kandidat einen Dateizugriff -- einmal lesen und
    # fuer alle gesuchten Zeilen wiederverwenden.
    identity: dict[str, dict] = {}

    def ident(path: str) -> dict:
        if path not in identity:
            identity[path] = tags_mod.read_identity(path)
        return identity[path]

    candidates = [{"path": p, "size": s, **ident(p)} for p, s in raw]
    result = _score_candidates(missing, candidates)
    return {**result, "checked": len(candidates), "truncated": truncated}


def find_moved_among(missing: list[dict], candidates: list[dict], loose: bool = False) -> dict:
    """Wie find_moved(), aber der Kandidatenpool steht schon fest (z.B. aus
    der eigenen files-Tabelle statt einem frischen iter_files()-Walk) -- fuer
    den Rekordbox-Pfadabgleich (server._post_rekordbox_scan()): dort ist der
    Kandidatenpool bewusst unsere eigene DB, kein Festplatten-Scan.

    candidates  Dicts mit path/size/duration_s/artist/title, bereits
                vollstaendig aufgeloest (kein Datei-/Tag-Zugriff hier).

    Verlangt zusaetzlich dieselbe Dateiendung wie beim urspruenglichen Pfad
    (require_same_ext, siehe _score_candidates()) -- eine Formataenderung
    darf in Rekordbox nicht als Verschiebung durchgehen.
    """
    result = _score_candidates(missing, candidates, require_same_ext=True, loose=loose)
    return {**result, "checked": len(candidates), "truncated": False}
