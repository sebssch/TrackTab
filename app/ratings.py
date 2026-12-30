"""
Bewertung (0 bis 5 Sterne) und Play-Zaehler.

Nutzervorgaben:
  - Die Bewertung steht NUR in der Datenbank (Tabelle track_rating), nie in der Datei.
  - Plays aus TrackTab (events, ab 30 Sekunden gehoert) und aus Rekordbox (im Set
    gespielt) werden getrennt gefuehrt. Rekordbox' Zaehler wird nur gelesen.

Abgleich der Bewertung mit Rekordbox in beide Richtungen. rating_base haelt je Track den
Wert, auf dem beide Seiten zuletzt gleich standen. Daran entscheidet plan():
  nur TrackTab geaendert   -> geht mit den uebrigen Metadaten nach Rekordbox
                              (server._tag_rows(), Feld "rating"), nie von selbst
  nur Rekordbox geaendert  -> TrackTab uebernimmt den Wert
  beide geaendert, Sterne in Rekordbox geloescht, oder erster Abgleich mit Sternen
  nur in Rekordbox         -> der Nutzer entscheidet im Dialog
Geloeschte Sterne werden nie still uebernommen: nach einer neu aufgebauten
Rekordbox-Sammlung stuende sonst auch in TrackTab alles auf null.
"""
from __future__ import annotations

import math

from . import db as db_mod, rekordbox

MAX_STARS = 5
KINDS = ("import", "removed", "conflict")


def stars(value) -> int:
    """0 bis 5, sonst ValueError."""
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("Die Bewertung geht von 0 bis 5 Sternen.")
    if isinstance(value, bool) or int(value) != float(value) or not 0 <= int(value) <= MAX_STARS:
        raise ValueError("Die Bewertung geht von 0 bis 5 Sternen.")
    return int(value)


def plan(mine: dict, base: dict, theirs: dict) -> dict:
    """Was beim Abgleich zu tun ist. mine = {pfad: Sterne} (0 = bewusst geleert, fehlt =
    in TrackTab nie bewertet), base = letzter gemeinsamer Wert, theirs = Rekordbox (alle
    Tracks der Sammlung, 0 = keine). Rechnet nur, schreibt nichts.
      settle {pfad: Wert}  beide gleich, nur base nachziehen
      take   {pfad: Wert}  Rekordbox' Wert uebernehmen
      write  {pfad: Wert}  TrackTabs Wert nach Rekordbox
      ask    {pfad: Art}   Rueckfrage, Art aus KINDS"""
    out: dict = {"settle": {}, "take": {}, "write": {}, "ask": {}}
    for path, rb in theirs.items():
        own, last = mine.get(path), base.get(path)
        if (own or 0) == rb:
            # Nie bewertete Tracks brauchen keinen Stand.
            if last != rb and (own is not None or rb or last is not None):
                out["settle"][path] = rb
        elif own is None:
            if last is None:
                out["ask"][path] = "import"
            elif rb != last:
                out["take"][path] = rb
        elif last is not None and rb == last:
            out["write"][path] = own
        elif last is None and not rb:
            out["write"][path] = own
        elif last is not None and own == last:
            if rb:
                out["take"][path] = rb
            else:
                out["ask"][path] = "removed"
        else:
            out["ask"][path] = "conflict"
    return out


def _load(cfg: dict, paths=None) -> tuple[dict, dict, dict] | None:
    """(mine, base, theirs) der bekannten Tracks. None = Rekordbox nicht lesbar."""
    theirs = rekordbox.ratings()
    if theirs is None:
        return None
    conn = db_mod.connect(cfg)
    try:
        mine, base = db_mod.ratings_map(conn), db_mod.rating_base_map(conn)
        if paths is None:
            known = {r["path"] for r in conn.execute("SELECT path FROM files")}
            theirs = {p: v for p, v in theirs.items() if p in known}
        else:
            theirs = {p: theirs[p] for p in paths if p in theirs}
    finally:
        conn.close()
    return mine, base, theirs


def outgoing(cfg: dict, paths=None) -> dict:
    """{pfad: Sterne}, die nach Rekordbox gehoeren."""
    loaded = _load(cfg, paths)
    return plan(*loaded)["write"] if loaded else {}


def sync(cfg: dict, lock) -> dict:
    """Einseitige Aenderungen aus Rekordbox uebernehmen und gleiche Staende festhalten.
    lock = Datenbank-Sperre des Servers. Liefert die uebernommenen Werte."""
    loaded = _load(cfg)
    if not loaded:
        return {}
    first = plan(*loaded)
    if not first["take"] and not first["settle"]:
        return {}
    with lock:
        conn = db_mod.connect(cfg)
        try:
            # Unter der Sperre neu rechnen: der Nutzer kann inzwischen bewertet haben.
            todo = plan(db_mod.ratings_map(conn), db_mod.rating_base_map(conn), loaded[2])
            db_mod.set_ratings(conn, todo["take"])
            db_mod.set_rating_base(conn, {**todo["settle"], **todo["take"]})
        finally:
            conn.close()
    return todo["take"]


def changes(cfg: dict) -> list[dict] | None:
    """Offene Rueckfragen, nach Art und Werten zusammengefasst. None = Rekordbox nicht
    lesbar."""
    loaded = _load(cfg)
    if loaded is None:
        return None
    mine, _base, theirs = loaded
    groups: dict = {}
    for path, kind in plan(*loaded)["ask"].items():
        key = (kind, mine.get(path, 0), theirs[path])
        groups.setdefault(key, []).append(path)
    order = sorted(groups, key=lambda k: (KINDS.index(k[0]), -k[2], -k[1]))
    return [{"id": i, "kind": k[0], "mine": k[1], "rb": k[2], "paths": sorted(groups[k])}
            for i, k in enumerate(order)]


def resolve(cfg: dict, decisions: list, lock) -> int:
    """Entscheidungen aus dem Dialog: [{action: "take"|"keep", mine, rb, paths}].
    take = Rekordbox' Wert gilt, keep = TrackTabs Wert gilt (geht mit dem naechsten
    Update nach Rekordbox; nie bewertete Tracks bleiben dort, wie sie sind).
    Nur Tracks, bei denen beide Werte noch die angezeigten sind."""
    loaded = _load(cfg)
    if loaded is None:
        raise ValueError("Rekordbox ist nicht lesbar.")
    theirs = loaded[2]
    done = 0
    with lock:
        conn = db_mod.connect(cfg)
        try:
            mine = db_mod.ratings_map(conn)
            still = plan(mine, db_mod.rating_base_map(conn), theirs)["ask"]
            take: dict = {}
            base: dict = {}
            for d in decisions:
                if not isinstance(d, dict) or d.get("action") not in ("take", "keep"):
                    continue
                for path in (str(p) for p in d.get("paths") or []):
                    if path not in still or theirs[path] != d.get("rb") or mine.get(path, 0) != d.get("mine"):
                        continue
                    base[path] = theirs[path]
                    if d["action"] == "take":
                        take[path] = theirs[path]
                    done += 1
            db_mod.set_ratings(conn, take)
            db_mod.set_rating_base(conn, base)
        finally:
            conn.close()
    return done


def written(cfg: dict, items: list[dict], results: dict, lock) -> None:
    """Nach dem Schreiben der Metadaten: gemeinsamen Stand festhalten, wo die Bewertung
    dabei war und angekommen ist."""
    done = {}
    for it in items:
        tags = it.get("tags")
        value = tags.get("rating") if isinstance(tags, dict) else None
        if value is not None and "tags" in ((results.get(it["path"]) or {}).get("written") or []):
            done[it["path"]] = value
    if done:
        with lock:
            conn = db_mod.connect(cfg)
            try:
                db_mod.set_rating_base(conn, done)
            finally:
                conn.close()


def with_ratings(cfg: dict, rows: dict) -> dict:
    """Zeilen neuer Rekordbox-Tracks um TrackTabs Sterne ergaenzen ({pfad: Zeile})."""
    conn = db_mod.connect(cfg)
    try:
        mine = db_mod.ratings_map(conn)
    finally:
        conn.close()
    return {p: {**dict(r), "rating": mine[p]} if r is not None and mine.get(p) else r for p, r in rows.items()}


def save_plays(cfg: dict, lock) -> None:
    """Rekordbox' Play-Zaehler und letztes Datum in die Datenbank uebernehmen, einmal je
    Stand der master.db. Ist Rekordbox nicht lesbar, bleibt der letzte Stand."""
    stamp, plays = rekordbox.play_info()
    if plays is None:
        return
    with lock:
        conn = db_mod.connect(cfg)
        try:
            if db_mod.rb_plays_stamp(conn) != str(stamp):
                db_mod.replace_rb_plays(conn, plays, str(stamp))
        finally:
            conn.close()


def stats(cfg: dict, labels: bool = False) -> dict:
    """Bewertung und Plays aller Tracks fuer die Oberflaeche, nur aus der Datenbank:
    ratings {pfad: Sterne}, rb_plays {pfad: [Anzahl, zuletzt (Unix-Zeit)]},
    plays {pfad: Anzahl in TrackTab}, plays_last {pfad: zuletzt in TrackTab},
    sources {pfad: Herkunft}. Was fehlt, ist 0 bzw. leer. Neue Angaben als eigener Schluessel: eine noch nicht neu gebackene Oberflaeche
    (data/tracktab.html) liest dieselbe Antwort. labels: dazu labels {pfad: [Label, Remixer]}
    nach dem einmaligen Nachtrag (server._fill_labels()), sonst stehen sie in den Zeilen."""
    conn = db_mod.connect(cfg)
    try:
        own = db_mod.play_counts(conn)
        extra = {"labels": db_mod.labels_map(conn)} if labels else {}
        return {**extra, "ratings": {p: v for p, v in db_mod.ratings_map(conn).items() if v},
                "rb_plays": db_mod.rb_plays_map(conn), "plays": {p: n for p, (n, _) in own.items()},
                "plays_last": {p: last for p, (_, last) in own.items()}, "sources": db_mod.sources_map(conn)}
    finally:
        conn.close()
