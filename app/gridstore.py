"""
Eigenes Beatgrid und eigene Phrasen eines Tracks -- und deren erste Fuellung aus Rekordbox.

TrackTab fuehrt je Track einen eigenen Stand (Tabelle 'phrases'). Fehlt er, wird
Rekordbox' Grid samt Phrasen dort initial gespeichert (Nutzervorgabe): so koennen
in TrackTab mehr Tracks ein Grid haben als in Rekordbox, und Auto Cue rechnet --
zur Laufzeit wie im Training -- immer mit TrackTabs Stand.

Herkunft je Feld in phrases.grid_origin/phrases_origin: "tracktab" (eigene Messung,
auch alte Zeilen ohne Eintrag) oder "rekordbox" (uebernommen). Eine Uebernahme
sperrt nichts und zaehlt nicht als Bearbeitung; eine eigene Messung ersetzt sie.
Bearbeitungen aus der DJ-Ansicht (dj_track) gehen allem vor und werden nie
angefasst.

Zeiten liegen hier immer auf der eigenen Zeitachse (ffmpeg). Rekordbox spielt
manche Dateien spaeter ab (rekordbox.playback_lead()), die Uebernahme zieht den
gemessenen Versatz ab -- genau wie server._dj_track_payload() beim Anzeigen.

Wird vom Server (mit dessen Lock) und vom Training (app/autocue/training/, ohne
Server) benutzt, deshalb ohne Abhaengigkeit von server.py.
"""
from __future__ import annotations

import bisect
import contextlib
import hashlib
import json
import os
import threading
import time

from app import db as db_mod
from app import errlog
from app import rekordbox as rekordbox_mod
from app import wavedetail as wavedetail_mod

ORIGIN_TRACKTAB = "tracktab"
ORIGIN_REKORDBOX = "rekordbox"
SEED_VERSION = "rekordbox"


def dj_hash(value) -> str:
    return hashlib.md5(json.dumps(value, sort_keys=True).encode("utf-8")).hexdigest()


def phrases_from_first_beat(phrases: list, beats: list) -> list:
    """Keine Phrase vor dem ersten Schlag (wie in Rekordbox, davor liegt meist Stille):
    fruehere Grenzen ruecken auf ihn, was dabei zu kurz wird, faellt weg. Gilt auch fuer
    alte Messungen und Bearbeitungen, die noch beim Trackanfang beginnen."""
    if not phrases or not beats:
        return phrases
    first = beats[0][0] / 1000
    if phrases[0]["start"] >= first:
        return phrases
    out = []
    for p in phrases:
        start, end = max(p["start"], first), max(p["end"], first)
        if end - start >= 0.05:
            out.append({**p, "start": round(start, 4), "end": round(end, 4)})
    return out


def phrases_within(phrases: list, beats: list, duration: float) -> list:
    """Keine Phrase vor dem ersten Schlag (phrases_from_first_beat()) und keine hinter dem
    Trackende: Ende = Trackende oder letzter Schlag, was spaeter liegt (Rekordbox' Grid
    reicht manchmal etwas weiter). Aeltere Staende koennen darueber hinausgehen."""
    phrases = phrases_from_first_beat(phrases, beats)
    if not phrases or not duration:
        return phrases
    limit = max(float(duration), beats[-1][0] / 1000 if beats else 0.0)
    if phrases[-1]["end"] <= limit:
        return phrases
    return [{**p, "end": round(min(p["end"], limit), 4)} for p in phrases if limit - p["start"] >= 0.05]


# Bis hierher gilt eine Phrasengrenze als unveraendert uebernommen (s).
_FOLLOW_TOL_S = 0.06


def follow_phrases(edited: list | None, before: list | None, after: list | None) -> list | None:
    """Bearbeitete Phrasen, die nur eine Kopie der frueher gelesenen Rekordbox-Phrasen sind
    (beim Bearbeiten des Grids mitgespeichert), auf eine neue Lesart nachziehen. before/
    after: Rekordbox' Phrasen in alter und neuer Lesart, seine Zeitachse; der Versatz kommt
    aus dem Vergleich. None = nichts zu tun, auch sobald eine Grenze von Hand bewegt ist.
    Von Hand geaenderte Arten bleiben, wenn die Anzahl gleich ist."""
    if not edited or not before or not after or before == after or len(edited) != len(before) or len(before) < 2:
        return None
    # Der erste Anfang rueckt auf den ersten Schlag, das Ende ggf. aufs Trackende.
    shift = [float(e["start"]) - float(b["start"]) for e, b in zip(edited[1:], before[1:])]
    offset = _median(shift)
    if max(abs(s - offset) for s in shift) > _FOLLOW_TOL_S or abs(offset) > 1.0:
        return None
    if len(after) != len(edited) and [p["kind"] for p in edited] != [p["kind"] for p in before]:
        return None
    kinds = edited if len(after) == len(edited) else after
    out = [{**k, "start": max(0.0, round(float(a["start"]) + offset, 4)),
            "end": max(0.0, round(float(a["end"]) + offset, 4))} for k, a in zip(kinds, after)]
    return None if out == edited else out


def snap_phrases(phrases: list, beats: list, bars_only: bool) -> list:
    """Phrasengrenzen auf den naechsten Schlag bzw. Taktanfang. Der Anfang rueckt auf den
    ersten Schlag, das Trackende bleibt, so kurz geratene Phrasen fallen weg und der
    Nachbar schliesst an."""
    times = [b[0] / 1000 for b in beats if not bars_only or b[1] == 1] or [b[0] / 1000 for b in beats]
    if not times or not phrases:
        return phrases

    def nearest(sec: float) -> float:
        i = bisect.bisect_left(times, sec)
        if i == 0:
            return times[0]
        if i == len(times):
            return times[-1]
        return times[i - 1] if sec - times[i - 1] <= times[i] - sec else times[i]

    out: list = []
    start = phrases[0]["start"]
    for i, p in enumerate(phrases):
        last = i == len(phrases) - 1
        end = p["end"] if last else round(nearest(p["end"]), 4)
        if end - start < 0.05:
            if last and out:
                out[-1]["end"] = end
            continue
        out.append({**p, "start": start, "end": end})
        start = end
    return phrases_from_first_beat(out, beats)


# Rampen ab so vielen Schlaegen beginnen und enden mit einer Phrase; bis zu so vielen sind
# sie eine einzige. Eine gemessene Grenze hoechstens so weit daneben rueckt auf den Rand.
# Alle drei an den von Hand fertig bearbeiteten Rampen-Tracks abgelesen (2026-12-24).
_RAMP_EDGE_BEATS = 16
_RAMP_ONE_PHRASE_BEATS = 64
_RAMP_PULL_BEATS = 8


def phrases_at_ramps(phrases: list, beats: list, segments: list) -> list:
    """Gemessene Phrasen an den Rampen eines Grids ausrichten: Anfang und Ende einer Rampe
    sind Phrasengrenzen, dazwischen liegt (ausser in sehr langen) keine weitere. Das Modell
    kennt nur ein festes Raster und setzt sie dort oft einen Takt daneben."""
    out = [dict(p) for p in phrases]
    times = [b[0] / 1000 for b in beats]
    if not out or not times:
        return out

    def beat_of(sec: float) -> int:
        i = bisect.bisect_left(times, sec)
        return i - 1 if i == len(times) or (i and sec - times[i - 1] <= times[i] - sec) else i

    segs = sorted(segments, key=lambda s: s["t"])
    for ramp, after in zip(segs[1:], segs[2:]):
        n = (ramp.get("ramp") or {}).get("beats") or 0
        a, b = (round(times[beat_of(s["t"])], 4) for s in (ramp, after))
        if n < _RAMP_EDGE_BEATS or a <= out[0]["start"] + 0.05 or b >= out[-1]["end"] - 0.05:
            continue
        for edge in (a, b):
            at = beat_of(edge)
            near = [k for k in range(1, len(out)) if abs(beat_of(out[k]["start"]) - at) <= _RAMP_PULL_BEATS
                    and out[k - 1]["start"] < edge - 0.05 and out[k]["end"] > edge + 0.05]
            if near:
                k = min(near, key=lambda k: abs(out[k]["start"] - edge))
                out[k - 1]["end"] = out[k]["start"] = edge
                continue
            k = next(k for k in range(len(out) - 1, -1, -1) if out[k]["start"] <= edge + 0.05)
            if edge - out[k]["start"] > 0.05:
                out.insert(k + 1, {**out[k], "start": edge})
                out[k]["end"] = edge
        inside = [k for k, p in enumerate(out) if p["start"] >= a - 0.05 and p["end"] <= b + 0.05]
        if n <= _RAMP_ONE_PHRASE_BEATS and len(inside) > 1:
            longest = max((out[k] for k in inside), key=lambda p: p["end"] - p["start"])
            out[inside[0]:inside[-1] + 1] = [{**longest, "start": out[inside[0]]["start"], "end": out[inside[-1]]["end"]}]
    return out


# Ein auf ms gerundeter Schlag darf bis zu einer halben ms vor dem Beginn seines Abschnitts
# liegen (Abschnitte stehen auf 0,1 ms genau), er gehoert trotzdem schon dazu.
_SEGMENT_EDGE_S = 0.0015


def segment_index(segments: list, sec: float) -> int:
    idx = 0
    for i, seg in enumerate(segments):
        if seg["t"] <= sec + _SEGMENT_EDGE_S:
            idx = i
    return idx


def segment_tempo(segments: list, sec: float) -> float:
    return segments[segment_index(segments, sec)]["bpm"]


def beats_with_tempo(beats: list, segments: list, lead: float, bpm: float = 0) -> list:
    """[[ms, Nummer]] auf eigener Achse -> [[ms, Nummer, BPM]] auf Rekordbox' Achse.
    Ohne Abschnitte (reine Analyse) kommt das Tempo aus dem Abstand ueber je 8 Schlaege;
    bei gleichmaessigem Raster ein festes Tempo, die Rundung auf ms schwankte sonst je
    Schlag. bpm: gemessenes Tempo, gilt, wenn es zum Abstand passt.
    In einer Rampe (Abschnitt mit "ramp", dj.js) hat jeder Schlag sein eigenes Tempo,
    der Client rechnet es aus den ungerundeten Zeiten (ramp.tempos, k-ter Schlag der Rampe)."""
    out = []
    n = len(beats)
    if not segments and n > 1:
        gaps = [b[0] - a[0] for a, b in zip(beats, beats[1:])]
        if max(gaps) - min(gaps) <= 5:
            step = (beats[-1][0] - beats[0][0]) / (n - 1)
            fixed = bpm if bpm and step > 0 and abs(60000 / step - bpm) < 0.5 else (round(60000 / step, 2) if step > 0 else 120.0)
            return [[int(round(ms + lead * 1000)), num, fixed] for ms, num in beats]
    ramp_seg, ramp_k = -1, 0
    for i, (ms, num) in enumerate(beats):
        if segments:
            si = segment_index(segments, ms / 1000)
            tempos = (segments[si].get("ramp") or {}).get("tempos") or []
            ramp_k = ramp_k + 1 if si == ramp_seg else 0
            ramp_seg = si
            bpm = tempos[ramp_k] if ramp_k < len(tempos) else segments[si]["bpm"]
        else:
            a, b = max(0, i - 4), min(n - 1, i + 4)
            span = beats[b][0] - beats[a][0]
            bpm = round(60000 * (b - a) / span, 2) if span > 0 else 120.0
        out.append([int(round(ms + lead * 1000)), num, bpm])
    return out


# Rekordbox rundet Grid und Phrasen beim Nachanalysieren neu (z. B. fuer die RGB-
# Wellenform eines von TrackTab angelegten Tracks): Schlaege um +-1 ms, der erste
# bis zu 3 ms, am Ende manchmal ein Schlag mehr. Nachbauen laesst sich die Rundung
# nicht (an 283 Grids getestet, keine Formel trifft mehr als ~40 %), deshalb gilt so
# etwas beim Abgleich als unveraendert. Echte Aenderungen in Rekordbox lagen ab 9 ms
# bzw. aendern Taktnummern oder Phrasen. Verglichen wird immer Rekordbox gegen
# Rekordbox (festgehaltener Stand, gleiche Achse) -- TrackTabs Bearbeitung zaehlt
# Phrasen anders und endet am Trackende, taugt dafuer nicht. Cues rundet Rekordbox
# nicht neu, die bleiben exakt verglichen.
REROUND_FIELDS = ("grid", "phrases")
REROUND_TOL_MS = 3


def _grid_beats(value) -> list:
    if isinstance(value, dict):
        value = value.get("beats")
    return value if isinstance(value, list) else []


# Neurundung streut um 0; eine gewollte Verschiebung in Rekordbox (auch eine kleine)
# verschiebt alle Schlaege gleich. Der Median der Abweichungen trennt beides: an echter
# Bibliothek lag er bei Neurundung bei 0-1 ms, eine ganze Verschiebung ab 2 ms.
REROUND_MEDIAN_MS = 1


def _median(values: list) -> float:
    v = sorted(values)
    n = len(v)
    return 0.0 if not n else (v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2)


def same_grid(a, b, tol_ms: float = REROUND_TOL_MS) -> bool:
    """Gleiches Beatgrid bis auf Rekordbox' Neurundung: gleiche Taktnummern, jede
    Zeit hoechstens tol_ms daneben, im Median hoechstens REROUND_MEDIAN_MS (sonst ist
    es eine Verschiebung), hoechstens ein Schlag mehr am Ende. a/b: [[ms, Nummer], ...]
    oder {"beats": ...}, beide auf derselben Zeitachse."""
    a, b = _grid_beats(a), _grid_beats(b)
    if not a or not b or abs(len(a) - len(b)) > 1:
        return False
    if not all(int(x[1]) == int(y[1]) and abs(float(x[0]) - float(y[0])) <= tol_ms
               for x, y in zip(a, b)):
        return False
    return abs(_median([float(y[0]) - float(x[0]) for x, y in zip(a, b)])) <= REROUND_MEDIAN_MS + 1e-6


def same_phrases(a, b, tol_ms: float = REROUND_TOL_MS, grids: tuple | None = None) -> bool:
    """Gleiche Phrasen bis auf Neurundung: gleiche Anzahl und Art/Nummer, Grenzen
    hoechstens tol_ms daneben (Zeiten in s), Anfaenge im Median hoechstens
    REROUND_MEDIAN_MS. Das Ende der letzten Phrase folgt dem letzten Schlag: es darf
    zusaetzlich so weit wandern wie der letzte Schlag zwischen den beiden Grids
    (grids = (Grid zu a, Grid zu b)); ohne beide Grids gilt auch dort tol_ms."""
    if not isinstance(a, list) or not isinstance(b, list) or len(a) != len(b) or not a:
        return False
    tol = tol_ms / 1000 + 1e-6
    end_extra = 0.0
    if grids:
        ga, gb = _grid_beats(grids[0]), _grid_beats(grids[1])
        if ga and gb:
            end_extra = abs(float(gb[-1][0]) - float(ga[-1][0])) / 1000
    for k, (x, y) in enumerate(zip(a, b)):
        if {key: v for key, v in x.items() if key not in ("start", "end")} != \
                {key: v for key, v in y.items() if key not in ("start", "end")}:
            return False
        if abs(float(x["start"]) - float(y["start"])) > tol:
            return False
        end_tol = tol + end_extra if k == len(a) - 1 else tol
        if abs(float(x["end"]) - float(y["end"])) > end_tol:
            return False
    starts = [(float(y["start"]) - float(x["start"])) * 1000 for x, y in zip(a, b)]
    return abs(_median(starts)) <= REROUND_MEDIAN_MS + 1e-6     # s -> ms rechnet ungenau


def same_after_reround(field: str, a, b, grids: tuple | None = None) -> bool:
    """Unterscheiden sich a und b (Feld grid/phrases, gleiche Zeitachse) nur durch
    Rekordbox' Neurundung? grids: (Grid zu a, Grid zu b), nur fuer Phrasen. Fuer
    andere Felder immer False."""
    if field == "grid":
        return same_grid(a, b)
    if field == "phrases":
        return same_phrases(a, b, grids=grids)
    return False


def rekordbox_lead(path: str) -> float:
    """Versatz zu Rekordbox in s (wavedetail.lead() mit rekordbox.playback_lead())."""
    return wavedetail_mod.lead(path, os.path.getmtime(path),
                               lambda mono, sr: rekordbox_mod.playback_lead(path, mono, sr),
                               rekordbox_mod.lead_stamp(path))


def beats_to_own(rb_beats: list, lead: float) -> list:
    return [[max(0, int(round(b[0] - lead * 1000))), int(b[1])] for b in rb_beats]


def time_to_own(t: float, lead: float) -> float:
    return max(0.0, round(float(t) - lead, 4))


def phrases_to_own(rb_phrases: list, lead: float) -> list:
    return [{**p, "start": time_to_own(p["start"], lead), "end": time_to_own(p["end"], lead)}
            for p in rb_phrases]


def cues_to_own(rb_cues: list, lead: float) -> list:
    return [{**c, "position_s": time_to_own(c["position_s"], lead),
             "loop_s": time_to_own(c["loop_s"], lead) if c.get("loop_s") is not None else None}
            for c in rb_cues]


def grid_origin(stored: dict | None) -> str | None:
    if not stored or not stored.get("beats"):
        return None
    return stored.get("grid_origin") or ORIGIN_TRACKTAB


def phrases_origin(stored: dict | None) -> str | None:
    if not stored or not stored.get("phrases"):
        return None
    return stored.get("phrases_origin") or ORIGIN_TRACKTAB


def phrases_hand_edited(edits: dict, stored: dict | None, locked: bool) -> bool:
    """Sind die Phrasen in dj_track wirklich von Hand bearbeitet? Eine Messung mit apply
    (DJ-Ansicht, Auto Cue ohne Grid) legt ihr Ergebnis ebenfalls dort ab, sperrt aber
    nicht. Ungesperrt und gleich der Messung -- auch auf ein neu gemessenes Grid
    eingerastet -- ist deshalb keine Bearbeitung. Der Vergleich ist noetig, weil sich
    die Sperre einer echten Bearbeitung von Hand loesen laesst."""
    phrases = edits["phrases"]
    if phrases is None:
        return False
    measured = (stored or {}).get("phrases") or []
    if locked or not measured:
        return True
    if phrases == measured:
        return False
    beats = (edits["grid"] or {}).get("beats") or []
    return not beats or phrases != snap_phrases(measured, beats, False)


def grid_hand_edited(edits: dict, stored: dict | None) -> bool:
    """Wie phrases_hand_edited() fuer das Beatgrid: ohne eigene Abschnitte und gleich der
    Messung ist es das Ergebnis einer Messung mit apply, keine Bearbeitung."""
    grid = edits["grid"]
    if grid is None:
        return False
    measured = (stored or {}).get("beats") or []
    return bool(not measured or grid.get("segments") or (grid.get("beats") or []) != measured)


def own_inputs(conn, path: str) -> dict:
    """Was TrackTab selbst zu einem Track hat, je Feld Bearbeitung vor eigener Zeile:
    {beats [[ms, Nummer]], segments, phrases, bpm, grid_origin, phrases_origin}.
    Origin "edited" = Bearbeitung aus der DJ-Ansicht (Phrasen: phrases_hand_edited()),
    None = nichts da."""
    edits = db_mod.get_dj_track(conn, path)
    stored = db_mod.get_phrases(conn, path)
    grid = edits["grid"]
    if grid is not None:
        beats, segments, g_origin = grid.get("beats") or [], grid.get("segments"), "edited"
    else:
        beats, segments, g_origin = (stored or {}).get("beats") or [], None, grid_origin(stored)
    if edits["phrases"] is not None:
        phrases = edits["phrases"]
        by_hand = phrases_hand_edited(edits, stored, db_mod.dj_locks(conn, path)["phrases"])
        p_origin = "edited" if by_hand else phrases_origin(stored)
    else:
        phrases, p_origin = (stored or {}).get("phrases") or [], phrases_origin(stored)
    return {"beats": beats, "segments": segments, "bpm": float((stored or {}).get("bpm") or 0),
            "phrases": phrases_within(phrases, beats, db_mod.duration_of(conn, path)),
            "grid_origin": g_origin if beats else None,
            "phrases_origin": p_origin if phrases else None}


def _bpm_of(beats: list) -> float:
    gaps = sorted(b[0] - a[0] for a, b in zip(beats, beats[1:]) if b[0] > a[0])
    if not gaps:
        return 0.0
    return round(60000.0 / gaps[len(gaps) // 2], 2)


def _seed_row(beats: list, phrases: list) -> dict:
    """Zeile fuer db.save_phrases() aus uebernommenen Rekordbox-Daten."""
    downbeat = next((b[0] for b in beats if b[1] == 1), beats[0][0] if beats else 0)
    return {"mode": ORIGIN_REKORDBOX, "used": ORIGIN_REKORDBOX, "bpm": _bpm_of(beats),
            "confidence": None, "first_beat": beats[0][0] / 1000 if beats else None,
            "downbeat": downbeat / 1000 if beats else None, "changes": [],
            "phrases": phrases, "mood": None, "uncertain": False, "version": SEED_VERSION,
            "beats": beats, "grid_origin": ORIGIN_REKORDBOX,
            "phrases_origin": ORIGIN_REKORDBOX if phrases else None}


def seed_from_rekordbox(cfg: dict, path: str, lock=None, state: dict | None = None,
                        refresh: bool = False, lead: float | None = None) -> list:
    """Rekordbox' Grid und Phrasen als TrackTabs eigenen Stand speichern, wo der fehlt.

    Je Feld: nur wenn weder eine Bearbeitung noch ein eigener Wert da ist. refresh:
    auch eine fruehere Uebernahme (origin "rekordbox") durch den aktuellen Rekordbox-
    Stand ersetzen (Rekordbox-Abgleich), eigene Messungen nie. Quelle ist der
    festgehaltene Stand (rb_snapshot), sonst Rekordbox live. lock: Server-Lock um den
    Schreibvorgang (die Arbeit davor laeuft ohne). Rueckgabe: uebernommene Felder.
    Wirft nie: ist Rekordbox oder die Datei nicht lesbar, wird nichts uebernommen.
    lead: Versatz (s) vorgegeben statt an 'path' gemessen -- beim Formatwechsel gehoert
    'state' zum ALTEN Rekordbox-Eintrag (rekordbox.content_state()), dessen Versatz der
    Aufrufer gegen die neue Datei misst (rekordbox.content_lead())."""
    guard = lock if lock is not None else contextlib.nullcontext()
    conn = db_mod.connect(cfg)
    try:
        edits = db_mod.get_dj_track(conn, path)
        stored = db_mod.get_phrases(conn, path)
        snap = db_mod.get_rb_snapshot(conn, path)
    finally:
        conn.close()

    def wants(field: str, origin) -> bool:
        if edits[field] is not None:
            return False
        return origin is None or (refresh and origin == ORIGIN_REKORDBOX)

    want_grid = wants("grid", grid_origin(stored))
    want_phrases = wants("phrases", phrases_origin(stored))
    if not want_grid and not want_phrases:
        return []

    def rb_value(field: str) -> list:
        if snap and snap[field] is not None and not refresh:
            return snap[field] or []
        nonlocal state
        if state is None:
            state = rekordbox_mod.track_state(path)
        if not state.get("available"):
            return (snap or {}).get(field) or []
        return state[field] or []

    try:
        rb_grid = rb_value("grid") if want_grid else []
        rb_phrases = rb_value("phrases") if want_phrases else []
    except Exception as exc:                              # noqa: BLE001
        errlog.quiet("gridstore.seed_from_rekordbox", exc)
        return []
    if not rb_grid and not rb_phrases:
        return []
    try:
        if lead is None:
            lead = rekordbox_lead(path)
    except Exception as exc:                              # noqa: BLE001
        errlog.quiet("gridstore.seed_from_rekordbox", exc)
        return []                                  # falscher Versatz waere schlimmer als nichts

    stored_beats = (edits["grid"] or {}).get("beats") if edits["grid"] is not None else (stored or {}).get("beats")
    beats = beats_to_own(rb_grid, lead) if rb_grid else (stored_beats or [])
    phrases = phrases_to_own(rb_phrases, lead) if rb_phrases else []
    if phrases and not rb_grid and beats:
        # Nur Phrasen aus Rekordbox, das Grid ist eigenes: auf dessen Takte einrasten.
        phrases = snap_phrases(phrases, beats, True)
    elif phrases:
        phrases = phrases_from_first_beat(phrases, beats)

    with guard:
        conn = db_mod.connect(cfg)
        try:
            # Erneut lesen: eine Messung kann inzwischen fertig geworden sein.
            edits = db_mod.get_dj_track(conn, path)
            stored = db_mod.get_phrases(conn, path)
            take = []
            if rb_grid and wants("grid", grid_origin(stored)):
                take.append("grid")
            if phrases and wants("phrases", phrases_origin(stored)):
                take.append("phrases")
            if not take:
                return []
            row = dict(stored) if stored else _seed_row(beats if "grid" in take else [], [])
            if "grid" in take:
                row.update({k: v for k, v in _seed_row(beats, []).items()
                            if k not in ("phrases", "mood", "phrases_origin")})
            if "phrases" in take:
                row.update({"phrases": phrases, "mood": None, "phrases_origin": ORIGIN_REKORDBOX})
            if not row.get("beats"):
                return []                          # Phrasen ohne jedes Grid nuetzen nichts
            if stored and all(stored.get(k) == row.get(k) for k in ("beats", "phrases")):
                return []
            db_mod.save_phrases(conn, path, row)
            return take
        finally:
            conn.close()


def seed_candidates(conn) -> list[str]:
    """Pfade mit festgehaltenem Rekordbox-Grid und ohne eigenes Grid."""
    rows = conn.execute(
        "SELECT s.path FROM rb_snapshot s "
        "LEFT JOIN phrases p ON p.path = s.path "
        "LEFT JOIN dj_track d ON d.path = s.path "
        "WHERE s.grid IS NOT NULL AND s.grid != '[]' "
        "AND (p.path IS NULL OR p.beats IS NULL OR p.beats = '[]') "
        "AND (d.path IS NULL OR d.grid IS NULL)").fetchall()
    return [r["path"] for r in rows]


class SeedJob:
    """Hintergrundlauf nach dem Rekordbox-Abgleich: alle Tracks mit Rekordbox-Grid und
    ohne eigenes uebernehmen. Je Track rund 0,3-0,5 s (der Versatz braucht eine
    Dekodierung), deshalb nicht im Abgleich selbst."""

    def __init__(self):
        self._lock = threading.Lock()
        self._cancel = threading.Event()
        # Pfade, deren fruehere Uebernahme neu aus Rekordbox gelesen werden soll (neue
        # Lesart nach dem Abgleich, server._rb_snapshot_reread()).
        self._refresh: set[str] = set()
        self.state = {"running": False, "done": 0, "total": 0, "seeded": 0, "error": None, "finished": None}

    def status(self) -> dict:
        with self._lock:
            return dict(self.state)

    def start(self, cfg: dict, server_lock=None) -> bool:
        with self._lock:
            if self.state["running"]:
                return False
            self.state = {"running": True, "done": 0, "total": 0, "seeded": 0, "error": None, "finished": None}
        self._cancel.clear()
        threading.Thread(target=self._run, args=(cfg, server_lock), daemon=True).start()
        return True

    def cancel(self) -> None:
        self._cancel.set()

    def refresh_later(self, paths) -> None:
        with self._lock:
            self._refresh.update(paths)

    def _run(self, cfg: dict, server_lock) -> None:
        try:
            # Vocal-Leiste der DJ-Ansicht: Rekordbox' Daten mit abgleichen (ein Durchlauf,
            # rund 2 s fuer ~6.000 Tracks, nur Fehlendes und Geaendertes).
            try:
                from . import vocals as vocals_mod
                vocals_mod.sync_rekordbox(cfg, server_lock, self._cancel.is_set)
            except Exception as exc:                      # noqa: BLE001
                errlog.quiet("gridstore.run", exc)
                pass
            conn = db_mod.connect(cfg)
            try:
                with self._lock:
                    refresh, self._refresh = self._refresh, set()
                # Nur Uebernahmen nachziehen, eigene Messungen bleiben (seed_from_rekordbox).
                refresh = {p for p in refresh
                           if grid_origin(db_mod.get_phrases(conn, p)) == ORIGIN_REKORDBOX}
                todo = [(p, False) for p in seed_candidates(conn) if os.path.exists(p)]
                todo += [(p, True) for p in sorted(refresh) if os.path.exists(p)]
            finally:
                conn.close()
            with self._lock:
                self.state["total"] = len(todo)
            for path, again in todo:
                if self._cancel.is_set():
                    break
                took = seed_from_rekordbox(cfg, path, server_lock, refresh=again)
                # Wellenformen nicht mit tausenden Tracks fuellen, der Versatz bleibt
                # (spaeteres Rekordbox Update misst dann nicht erneut).
                wavedetail_mod.forget(path, keep_lead=True)
                with self._lock:
                    self.state["done"] += 1
                    self.state["seeded"] += bool(took)
        except Exception as exc:                   # noqa: BLE001
            with self._lock:
                self.state["error"] = str(exc) or exc.__class__.__name__
        finally:
            with self._lock:
                self.state["running"] = False
                self.state["finished"] = time.time()


# ── Tempo eines Beatgrids fuer den Vergleich mit den Tags ─────────────────
# Gemessen wird ueber Fenster von TEMPO_WINDOW Schlaegen, nicht je Schlag: Rekordbox
# speichert ganze Millisekunden, ein einzelner Abstand streut dadurch um bis zu 0,3 BPM.
TEMPO_WINDOW = 16
TEMPO_STEADY_BPM = 1.0        # so weit darf ein Fenster vom Median abweichen
TEMPO_ODD_SHARE = 0.05        # Anteil abweichender Fenster (nachgesetzte 1, kurzer Bruch)
_TEMPO_CACHE: dict = {}       # (Tabelle, Pfad) -> (Stand, Tempo oder None)


def fixed_tempo(beats) -> float | None:
    """Tempo eines Beatgrids mit durchgehend gleichem Tempo, sonst None (Tempowechsel,
    schwankend oder zu kurz). beats: [[ms, Nummer], ...]."""
    times = [b[0] for b in beats or []]
    if len(times) <= 2 * TEMPO_WINDOW:
        return None
    tempi = [60000.0 * TEMPO_WINDOW / (b - a)
             for a, b in zip(times[::TEMPO_WINDOW], times[TEMPO_WINDOW::TEMPO_WINDOW]) if b > a]
    if not tempi:
        return None
    mid = _median(tempi)
    odd = sum(abs(v - mid) >= TEMPO_STEADY_BPM for v in tempi)
    if odd > TEMPO_ODD_SHARE * len(tempi):
        return None
    if not odd and times[-1] > times[0]:
        mid = 60000.0 * (len(times) - 1) / (times[-1] - times[0])     # genauer als der Median
    return round(mid, 2)


def fixed_tempos(conn, source: str = "fallback") -> dict:
    """{Pfad: Tempo} aller Tracks, deren geltendes Beatgrid ein festes Tempo hat. Es gilt
    dieselbe Reihenfolge wie in der DJ-Ansicht: Bearbeitung, dann nach beatgrid_source
    Rekordbox (festgehaltener Stand) bzw. TrackTabs eigene Zeile. Bekannte
    Tempowechsel (db.grid_change_main()) fehlen. Je Zeile gemerkt, bis sie sich aendert."""
    tables = [("dj_track", "grid")]
    if source != "tracktab":
        tables.append(("rb_snapshot", "grid"))
    if source != "rekordbox":
        tables.append(("phrases", "beats"))
    out: dict = {}
    for table, col in tables:
        todo = []
        for path, ts, size in conn.execute(
                f"SELECT path, ts, length({col}) FROM {table} WHERE {col} IS NOT NULL").fetchall():
            if path in out:
                continue
            hit = _TEMPO_CACHE.get((table, path))
            if hit and hit[0] == (ts, size):
                out[path] = hit[1]
            else:
                todo.append((path, (ts, size)))
        for path, state in todo:
            row = conn.execute(f"SELECT {col} FROM {table} WHERE path = ?", (path,)).fetchone()
            try:
                value = fixed_tempo(_grid_beats(db_mod._load_json(row[0])))
            except (TypeError, ValueError, IndexError):
                value = None
            _TEMPO_CACHE[(table, path)] = (state, value)
            out[path] = value
    changing = db_mod.grid_change_main(conn)
    return {p: v for p, v in out.items() if v and p not in changing}
