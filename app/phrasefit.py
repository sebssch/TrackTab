"""
Rekordbox' Phrasen auf das richtige Raster bringen.

Rekordbox speichert Phrasengrenzen (PSSI) als Schlagnummern des Beatgrids, auf dem die
Phrasen gemessen wurden. Wird das Grid danach geaendert (Tempowechsel gesetzt, halbes/
doppeltes Tempo, neu analysiert, nur das Grid geschrieben), bleiben die Nummern stehen
und zeigen auf falsche Zeiten: bei "100 -> 128" enden die Phrasen weit vor dem Trackende
(zu kurz), bei "126 -> 94" laufen sie darueber hinaus.

Erkannt wird das an end_beat (Schlagnummer des Phrasenendes) gegen die Schlaege im Grid.
Das alte Grid steht nirgends mehr. Es war fast immer ein festes Tempo, naemlich eines der
Tempi des heutigen Grids, das Tempo der Track-Zeile oder deren Haelfte/Doppeltes. Ob ein
Kandidat stimmt, entscheidet Rekordbox' eigene Wellenform (PWV5): richtige Grenzen liegen
auf hoerbaren Wechseln. Gemessen an 5.960 Tracks (2026-12-22): Trefferwert unauffaelliger
Tracks 0,76, veralteter 0,62, dieselben umgerechnet 0,73.

Ein frueh endender Phrasenteil allein ist KEIN Fehler: bei langem Ausklang hoert Rekordbox
frueher auf (rund 100 Tracks mit festem Tempo). Ohne Beleg bleibt deshalb alles, wie es ist.
"""
from __future__ import annotations

import bisect
from collections import Counter

import numpy as np

# Rekordbox laesst die Phrasen normal 0-16 Schlaege vor dem letzten Schlag enden.
_TAIL_MAX = 16
_OVER_MAX = 4
# So weit darf die mit einem Kandidaten gerechnete Schlagzahl vor dem Phrasenende liegen.
_FIT_MIN = -4
_BPM_RANGE = (40.0, 220.0)
# Noetiger Vorsprung im Trefferwert: bekanntes Tempo / nur aus der Schlagzahl geschaetztes.
_GAIN_KNOWN = 0.02
_GAIN_GUESSED = 0.1
# Tempowechsel im Grid, Phrasen enden mehr als so viele Schlaege zu frueh und ein bekanntes
# Tempo erklaert die Schlagzahl: dann reicht es, wenn der Klang nicht dagegen spricht.
_TAIL_CLEAR = 24
_GAIN_CLEAR = -0.03
# So frueh endet kein Ausklang: auch bei festem Tempo nach einem unbekannten frueheren suchen.
_TAIL_WRONG = 60
_WAVE_RATE = 150                 # PWV5: Werte je Sekunde
_STEP = 15                       # Trefferwert alle 0,1 s


def wave_levels(entries: list) -> np.ndarray:
    """PWV5-Eintraege (je eine 16-Bit-Zahl) -> [n, 4]: Hoehe und drei Farbanteile."""
    a = np.asarray(entries, dtype=np.int32)
    h = ((a >> 2) & 31).astype(np.float64)
    return np.stack([h] + [((a >> s) & 7) * h / 7 for s in (13, 10, 7)], axis=1)


def _change_ranks(levels: np.ndarray) -> np.ndarray | None:
    """Je 0,1 s: wie stark sich der Klang hier aendert (4 s davor gegen 4 s danach),
    als Rang 0..1 innerhalb des Tracks."""
    side, near = 4 * _WAVE_RATE, 45
    n = len(levels)
    if n < 4 * side:
        return None
    c = np.vstack([np.zeros(levels.shape[1]), np.cumsum(levels, axis=0)])
    i = np.arange(side, n - side)
    change = np.zeros(n)
    change[side:n - side] = np.abs((c[i + side] - c[i]) - (c[i] - c[i - side])).sum(axis=1) / side
    peak = np.array([change[max(0, j - near):j + near + 1].max() for j in range(0, n, _STEP)])
    return peak.argsort().argsort() / len(peak)


def _score(ranks: np.ndarray, times: list) -> float:
    at = [int(t * _WAVE_RATE / _STEP) for t in times]
    return float(np.mean([ranks[i] if 0 <= i < len(ranks) else 0.0 for i in at])) if at else 0.0


def _tempos(grid: list) -> Counter:
    return Counter(round(float(b[2]), 1) for b in grid)


def on_grid(grid: list):
    """Schlagnummer (ab 1) -> Sekunde auf dem heutigen Grid, darueber hinaus mit dem
    letzten Tempo weiter. grid: [[ms, Nummer, BPM], ...]."""
    times = [b[0] / 1000 for b in grid]
    gap = 60.0 / grid[-1][2] if grid[-1][2] else 0.5

    def at(n: int) -> float:
        if n < 1:
            return times[0]
        return times[n - 1] if n <= len(times) else times[-1] + (n - len(times)) * gap
    return at


def _tail(grid: list, end_beat: int, duration: float) -> int:
    """Schlaege zwischen Phrasenende und Trackende, negativ = darueber hinaus."""
    limit = (duration + 1.0) * 1000 if duration else float("inf")
    return sum(1 for b in grid if b[0] <= limit) - end_beat


def looks_stale(grid: list, end_beat: int, duration: float) -> bool:
    """Passt das Phrasenende nicht zur Zahl der Schlaege? Billige Vorpruefung, nur dann
    lohnt es, die Wellenform zu lesen."""
    if not grid:
        return False
    tail = _tail(grid, end_beat, duration)
    return tail > _TAIL_MAX or tail < -_OVER_MAX


def old_grid(grid: list, starts: list, end_beat: int, duration: float, bpm: float = 0.0,
             levels: np.ndarray | None = None):
    """Gehoeren die Phrasen (Schlagnummern starts, end_beat) zu einem frueheren Grid?
    Dann dessen Schlagnummer -> Sekunde, sonst None. bpm: Tempo der Track-Zeile.
    levels: wave_levels(); ohne sie zaehlen nur die eindeutigen Faelle."""
    if not starts or len(grid) < 2 or not looks_stale(grid, end_beat, duration):
        return None
    first, last = grid[0][0] / 1000, grid[-1][0] / 1000
    span = (min(duration, last + 1.0) if duration else last) - first
    if span <= 0:
        return None
    over = end_beat > len(grid) + _OVER_MAX
    early = _tail(grid, end_beat, duration)
    tempos = _tempos(grid)
    main, main_n = tempos.most_common(1)[0]
    changes = sum(n for t, n in tempos.items() if abs(t - main) > 0.02 * main) >= _TAIL_MAX

    clear = changes and early > _TAIL_CLEAR

    def fixed(tempo: float):
        return lambda n: first + (max(1, n) - 1) * 60.0 / tempo

    known = {t for t, n in tempos.items() if n >= _TAIL_MAX} | ({round(bpm, 2)} if bpm else set())
    known = {t * f for t in known for f in (0.5, 1.0, 2.0)}
    # Das heutige feste Tempo ist kein frueheres.
    known = {t for t in known if _BPM_RANGE[0] <= t <= _BPM_RANGE[1] and (changes or abs(t - main) > 0.005 * main)}
    known = [t for t in sorted(known) if _FIT_MIN <= span * t / 60 + 1 - end_beat <= _TAIL_MAX]

    ranks = _change_ranks(levels) if levels is not None and len(levels) else None
    if ranks is None:
        # Ohne Klang kein Beleg: nur wo die heutige Lesart sicher falsch ist, das Tempo mit
        # dem ueblichen Abstand zum Trackende (Mitte des Fensters).
        if not known or not (over or clear):
            return None
        return fixed(min(known, key=lambda t: abs(span * t / 60 + 1 - end_beat - 6)))

    def rate(at) -> float:
        return _score(ranks, [at(n) for n in starts[1:]])

    now = rate(on_grid(grid))
    if known:
        best = max(known, key=lambda t: rate(fixed(t)))
        if over or rate(fixed(best)) >= now + (_GAIN_CLEAR if clear else _GAIN_KNOWN):
            return fixed(best)
    if (changes or early > _TAIL_WRONG) and not over:
        guess = [(end_beat - 1 + tail) * 60.0 / span for tail in range(0, 13, 2)]
        best = max(guess, key=lambda t: rate(fixed(t)))
        if rate(fixed(best)) >= now + _GAIN_GUESSED:
            return fixed(best)
    return None


def nearest_beat(times: list, sec: float) -> int:
    """Index des naechsten Schlags."""
    i = bisect.bisect_left(times, sec)
    if i <= 0:
        return 0
    if i >= len(times):
        return len(times) - 1
    return i - 1 if sec - times[i - 1] <= times[i] - sec else i


def recount(grid: list, at, beats: list, end_beat: int, bars: bool) -> tuple:
    """Schlagnummern der Phrasenanfaenge (beats) und des Endes auf 'grid' neu zaehlen; at
    liefert die Zeit zur alten Nummer. bars: Anfaenge auf Taktanfaenge (umgerechnetes
    frueheres Grid, liegt nur auf ein paar Schlaege genau), sonst auf den Schlag.
    Rueckgabe: ([(Index in beats, neue Nummer)], neues Ende); was zusammenfaellt oder
    hinter dem Grid beginnt, fehlt."""
    times = [b[0] / 1000 for b in grid]
    ones = [i for i, b in enumerate(grid) if int(b[1]) == 1] if bars else []
    one_times = [times[i] for i in ones]
    end = nearest_beat(times, at(end_beat)) + 1
    out: list = []
    for k, n in enumerate(beats):
        sec = at(n)
        if k == 0 and n <= 1:
            new = 1
        elif ones:
            new = ones[nearest_beat(one_times, sec)] + 1
        else:
            new = nearest_beat(times, sec) + 1
        # Von zwei Anfaengen auf demselben Schlag gilt der spaetere, der fruehere ist leer.
        if out and new <= out[-1][1]:
            out.pop()
        if new < end:
            out.append((k, new))
    return out, end
