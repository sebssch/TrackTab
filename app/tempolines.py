"""
Tempowechsel und Rampen ohne Hinweis im Dateinamen -- eigene Ergaenzung zu
beatgrid.py (nicht aus rbxport), genutzt von beatgrid.analyse() in Flex/Auto.

Flex vergleicht 16-s-Fenster mit EINEM Grundtempo und uebersieht dadurch kurze
Abschnitte, Wechsel unter 2 % (128 -> 126) und die Rampe zwischen zwei Tempi.
Hier wird stattdessen
  1. in 8-s-Fenstern nach Geraden gesucht (Phase + Periode), jede so weit
     verlaengert, wie die Anschlaege auf ihr liegen (_find_lines()),
  2. per Viterbi gewaehlt, welche Gerade wann traegt; dazwischen "keine"
     (_choose(), _runs()),
  3. zwischen zwei Geraden der Uebergang gesucht (_joint()): harter Wechsel oder
     Rampe, deren Schlagabstand sich nur wenig und nur in eine Richtung aendert.
     Beginn, Ende und Schlagzahl ergeben sich daraus,
  4. die Rampe auf den Teil gekuerzt, der wirklich von den Geraden abweicht, und auf
     ganze Takte gelegt (_trim()). Die Schlaege darin legt beatgrid._ramp_core() auf
     die Anschlaege, dieselbe Funktion wie "An Audio anpassen".

Geraden sind (Phase, Periode) in Schritten der Onset-Huellkurve wie in beatgrid.py,
alle anderen Zeiten Sekunden. Liest nur, schreibt weder Datei noch DB.
"""
from __future__ import annotations

import math
from functools import lru_cache

import numpy as np

from . import beatgrid as bg

_WINDOW, _STEP = 8.0, 2.0          # Suchfenster und Schritt (s)
_HIT_TOL, _HIT_OK = 0.012, 0.3     # Anschlag auf der Geraden: Abstand (s), Mindesthoehe
_MISS = 0.35                       # Abzug je Schlag, wo Musik laeuft; darunter lohnt keine Gerade
_ENV_FLOOR = 0.12                  # leiser als das gilt eine Stelle nicht als eigener Pegel
_MIN_LINE = 12                     # Schlaege, ab denen eine Gerade zaehlt
_MIN_RUN, _MIN_BETWEEN = 16, 44    # kuerzere Laeufe entfallen; zwischen zwei Tempi = Teil der Rampe
_MIN_SPREAD = 1.005                # kleinerer Unterschied ist kein Tempowechsel
_SAME = 0.003                      # gleiches Tempo
_BACK = 14                         # Schlaege, die der Uebergang in beide Geraden hineinreichen darf
_UP = 3                            # Zeitraster der Rampensuche: Schritte je Huellkurven-Schritt
_STEP_MAX = 0.06                   # groesste Aenderung des Schlagabstands je Schlag
_COST_CHANGE, _COST_BEAT = 1.0, 0.06            # je Uebergang, je Rampenschlag
_COST_JUMP, _COST_JUMP_MAX = 8.0, 1.6           # Tempo passt an der Nahtstelle nicht
_COST_SMOOTH, _COST_BACKWARDS = 100.0, 150.0    # Rampe: Aenderung^2, falsche Richtung
_OCTAVE_KEEP = 0.9                 # so viel der Treffer muss die doppelte Zaehlung mindestens halten
_MAX_JOINT = 150.0                 # laengerer Bereich ohne Gerade (s): kein Uebergang bestimmbar


class _Env:
    """Onset-Huellkurve, am oertlichen Pegel ausgerichtet (leise Breaks zaehlen mit),
    und die Dichte der Anschlaege: in der Stille kostet ein fehlender Schlag nichts."""

    def __init__(self, rd):
        self.rd, self.rate, self.origin, v = rd, rd.rate, rd.origin, rd.v
        self.n = len(v)
        self.end = self.origin + self.n / self.rate
        half = int(0.5 * self.rate)
        peaks = np.array([v[i:i + half].max() for i in range(0, self.n, half)])
        level = np.array([np.percentile(peaks[max(0, i - 8):i + 9], 75) for i in range(len(peaks))])
        level = np.interp(np.arange(self.n), (np.arange(len(peaks)) + 0.5) * half, level)
        self.e = np.minimum(v / np.maximum(level, _ENV_FLOOR), 1.0)
        has = np.zeros(int(self.n / self.rate / 0.25) + 2)
        has[(np.flatnonzero(self.e >= _HIT_OK) / self.rate / 0.25).astype(int)] = 1.0
        # Anteil der Viertelsekunden mit Anschlag in +-2 s, ab der Haelfte voll.
        self.dens = np.clip(np.convolve(has, np.ones(17) / 17, "same") / 0.5, 0.0, 1.0)

    def x(self, t):
        return (t - self.origin) * self.rate

    def density(self, t):
        return np.interp(t - self.origin, (np.arange(len(self.dens)) + 0.5) * 0.25, self.dens)

    def hits(self, f: tuple) -> tuple:
        """(Zeiten, Hoehen) aller Schlaege der Geraden f; Hoehe = Maximum in +-_HIT_TOL."""
        ph, per = f
        x = ph + np.arange(math.ceil(-ph / per), math.floor((self.n - 1 - ph) / per) + 1) * per
        i, tol, h = np.round(x).astype(int), _HIT_TOL * self.rate, np.zeros(len(x))
        for d in range(-math.ceil(tol), math.ceil(tol) + 1):
            j = np.clip(i + d, 0, self.n - 1)
            h = np.maximum(h, np.where(np.abs(j - x) <= tol + 0.5, self.e[j], 0.0))
        return self.origin + x / self.rate, h


# ---------------------------------------------------------------- Geraden suchen

@lru_cache(maxsize=2)
def _tempo_waves(n: int, rate: float) -> tuple:
    """(Tempi, Prior, Schwingungen je Tempo auf Schlag, 1/8, 1/16) fuer n Schritte."""
    bpm = np.arange(bg.MIN_BPM, bg.MAX_BPM + 0.01, 0.5)
    t = np.arange(n) / rate
    return (bpm, np.exp(-0.5 * (np.log(bpm / 120) / 0.6) ** 2),
            [np.exp(2j * np.pi * np.outer(bpm / 60 * h, t)) for h in (1, 2, 4)])


def _tempo_peaks(v, rate: float) -> list:
    """Die ein, zwei staerksten Tempi eines Fensters (Fourier auf Schlag, 1/8, 1/16)."""
    s = v - v.mean()
    if float((s * s).sum()) <= 1e-9:
        return []
    s = s * np.hanning(len(s))
    bpm, prior, waves = _tempo_waves(len(s), rate)
    p = sum(np.abs(w @ s) for w in waves) * prior
    top = sorted((j for j in range(1, len(bpm) - 1) if p[j] > p[j - 1] and p[j] >= p[j + 1]),
                 key=lambda j: -p[j])[:2]
    return [float(bpm[j]) for j in top if p[j] >= 0.6 * p[top[0]]]


def _grow(env: _Env, f: tuple, lo: float, hi: float) -> tuple | None:
    """Gerade aus lo..hi (Schritte) verlaengern, solange sie traegt, und dort nachmessen."""
    for _ in range(3):
        t, h = env.hits(f)
        x, good = env.x(t), h >= _HIT_OK
        bad = ~good & (env.density(t) >= 0.5)
        if not len(x):
            return None
        mid = int(np.searchsorted(x, lo) + np.searchsorted(x, hi) - 1) // 2

        def walk(step: int) -> int:
            i = last = mid
            miss = run = 0
            while 0 <= i < len(x):
                if good[i]:
                    miss, run = max(miss - 1, 0), run + 1
                    if run >= 2:
                        last = i
                elif bad[i]:
                    miss, run = miss + 1, 0
                    if miss >= 4:
                        break
                i += step
            return last

        a, b = walk(-1), walk(1)
        if b - a < 8:
            return None
        lo, hi = int(max(x[a] - 2, 0)), int(min(x[b] + 2, env.n))
        fitted = bg._snap_and_fit(env.rd, lo, hi, f)
        if fitted is None:
            break
        done = abs(fitted[0][0] - f[0]) < 0.05 and abs(fitted[0][1] - f[1]) < 1e-4
        f = fitted[0]
        if done:
            break
    return bg._whole_bpm(env.rd, lo, hi, f), lo, hi


def _offset(f: tuple, g: tuple, x: float) -> float:
    """Versatz zweier Geraden an der Stelle x in Schlaegen, -0,5..0,5."""
    d = (x - f[0]) / f[1] - (x - g[0]) / g[1]
    return d - round(d)


def _find_lines(env: _Env) -> list:
    """[(Gerade, von, bis)] (von/bis in Schritten), ohne Doppelte."""
    rate, out = env.rate, []
    window = int(_WINDOW * rate)
    for s in range(0, max(env.n - window // 2, 1), int(_STEP * rate)):
        e = min(s + window, env.n)
        known = False
        for f, lo, hi in out:
            if lo <= s and hi >= e:
                known = True
            elif min(hi, e) > max(lo, s):
                t, h = env.hits(f)
                x = env.x(t)
                parts = [h[(x >= a) & (x < b)] for a, b in
                         ((s, e), (s, s + window // 3), (e - window // 3, e))]
                known = all(len(p) and (p >= _HIT_OK).mean() >= 0.8 for p in parts)
            if known:
                break
        if known:
            continue
        for bpm in _tempo_peaks(env.rd.v[s:e], rate):
            f = bg._fit(env.rd, bpm, s, e)
            line = _grow(env, f, s, e) if f else None
            if line is None:
                continue
            f, lo, hi = line
            t, h = env.hits(f)
            x = env.x(t)
            live = (x >= lo) & (x < hi) & (env.density(t) >= 0.5)
            if live.sum() < _MIN_LINE or (h[live] >= _HIT_OK).mean() < 0.5:
                continue
            for i, (g, glo, ghi) in enumerate(out):
                if (abs(f[1] / g[1] - 1) < 0.002
                        and abs(_offset(f, g, (max(lo, glo) + min(hi, ghi)) / 2)) < 0.05):
                    if hi - lo > ghi - glo:
                        out[i] = line
                    break
            else:
                out.append(line)
    return out


# ---------------------------------------------------------------- Welche Gerade wann

def _choose(env: _Env, lines: list, switch: float = 3.0, cell: float = 0.25) -> list:
    """Viterbi ueber Viertelsekunden: [(Gerade, von s, bis s)], Strecken ohne Gerade fehlen."""
    count = int(env.end / cell) + 1
    centre = (np.arange(count) + 0.5) * cell
    gain = np.zeros((len(lines) + 1, count))        # letzte Zeile: keine Gerade
    for i, (f, _, _) in enumerate(lines):
        t, h = env.hits(f)
        g = np.convolve(h - _MISS * env.density(t), np.ones(4) / 4, "same")
        gain[i] = np.interp(centre, t, g) * cell / 0.47
    total = gain[:, 0].copy()
    back = np.zeros((count, len(gain)), dtype=int)
    for c in range(1, count):
        j = int(total.argmax())
        jump = total[j] - switch
        back[c] = np.where(total >= jump, np.arange(len(gain)), j)
        total = np.maximum(total, jump) + gain[:, c]
    path = [int(total.argmax())]
    for c in range(count - 1, 0, -1):
        path.append(int(back[c][path[-1]]))
    path.reverse()
    out, i = [], 0
    while i < count:
        j = i
        while j < count and path[j] == path[i]:
            j += 1
        if path[i] < len(lines):
            out.append((lines[path[i]][0], i * cell, j * cell))
        i = j
    return out


def _carried(env: _Env, f: tuple, a: float, b: float) -> tuple | None:
    """Erster und letzter Schlag in a..b, den die Gerade traegt (3 von 4 Schlaegen)."""
    t, h = env.hits(f)
    inside = (t >= a) & (t <= b)
    t, ok = t[inside], h[inside] >= _HIT_OK
    runs = [i for i in range(len(ok) - 3) if ok[i:i + 4].sum() >= 3]
    if not runs:
        return None
    first, last = runs[0], runs[-1] + 3
    return float(t[first if ok[first] else first + 1]), float(t[last if ok[last] else last - 1])


def _octave(env: _Env, run: list, base: float, hint: tuple | None) -> None:
    """Doppeltes/halbes Tempo auf das aus dem Dateinamen bzw. das Grundtempo des Tracks."""
    bpm = 60 * env.rate / run[0][1]
    if hint:
        near = lambda b: min(abs(b / h - 1) for h in hint) < 0.03
        k = 1 if near(bpm) else next((k for k in (2, 0.5) if near(bpm / k)), 1)
    else:
        k = min((1, 2, 0.5), key=lambda k: abs(math.log(bpm / k / base)))
        if not bg.MIN_BPM <= bpm / k <= bg.MAX_BPM:
            k = 1
    if k == 1:
        return
    ph, per = run[0][0], run[0][1] * k
    options = [(ph, per), (ph + per / 2, per)] if k == 2 else [(ph, per)]
    run[0] = max(options, key=lambda f: bg._kick_support(env.rd, f, env.x(run[1]), env.x(run[2])))


def _runs(env: _Env, base: float, hint: tuple | None) -> list:
    """Die Abschnitte festen Tempos: [[Gerade, erster, letzter getragener Schlag (s)]]."""
    runs = []
    for f, a, b in _choose(env, _find_lines(env)):
        hit = _carried(env, f, a - 1, b + 1)
        if hit:
            runs.append([f, *hit])
    for run in runs:
        _octave(env, run, base, hint)
        run[0] = bg._on_the_kicks(env.rd, run[0], env.x(run[1]), env.x(run[2])) or run[0]
    beats = lambda run: (run[2] - run[1]) * env.rate / run[0][1]

    def drop_short() -> bool:
        for i in sorted(range(len(runs)), key=lambda i: beats(runs[i])):
            need = 8
            if 0 < i < len(runs) - 1:
                a, per, b = runs[i - 1][0][1], runs[i][0][1], runs[i + 1][0][1]
                # Ueber die Oktave (70 -> 128 = 140 -> 128) liegt auch 135 dazwischen.
                between = any(min(p) * (1 + _SAME) < per < max(p) * (1 - _SAME)
                              for p in bg._octave_periods(a, b))
                need = _MIN_BETWEEN if between else _MIN_RUN
                # Davor und danach dasselbe Tempo, dazwischen 3/4 oder 4/3 davon: eine
                # punktierte Figur, kein Wechsel.
                if abs(a / b - 1) < 0.03 and bg._rhythmic(per / b):
                    need = math.inf
            if beats(runs[i]) < need:
                del runs[i]
                return True
        return False

    def merge_same() -> bool:
        for i in range(len(runs) - 1):
            a, b = runs[i], runs[i + 1]
            if abs(a[0][1] / b[0][1] - 1) >= _SAME:
                continue
            big, small = (a, b) if beats(a) >= beats(b) else (b, a)

            def support(f):
                t, h = env.hits(f)
                h = h[(t >= small[1]) & (t <= small[2])]
                return float(h.mean()) if len(h) else 0.0

            d = abs(_offset(a[0], b[0], env.x((a[2] + b[1]) / 2)))
            if d < 0.05 or d > 0.45 or beats(small) < 32 or support(big[0]) >= 0.6 * support(small[0]):
                fitted = bg._snap_and_fit(env.rd, int(max(env.x(a[1]), 0)), int(env.x(b[2])) + 2, big[0])
                runs[i:i + 2] = [[fitted[0] if fitted else big[0], a[1], b[2]]]
                return True
        return False

    while drop_short() or merge_same():
        pass
    for run in runs[:-1]:
        # Kicks setzen erst zum Uebergang ein und liegen dazwischen: das Intro lief auf den Off-Beats.
        moved = bg._kicks_begin_between(env.rd, run[0], env.x(run[1]), env.x(run[2]))
        if moved:
            run[0], run[2] = moved[0], env.origin + moved[1] / env.rate
            run[1] -= run[0][1] / env.rate / 2
    return runs


# ---------------------------------------------------------------- Uebergang

def _joint(env: _Env, a: list, b: list, start: float) -> list | None:
    """Schlagzeiten vom letzten Schlag auf der Geraden A bis zum ersten auf B; zwei
    Zeiten = harter Wechsel. start: Schlag, ab dem die Takte zaehlen."""
    rate, fa, fb = env.rate, a[0], b[0]
    pa, pb = fa[1] / rate, fb[1] / rate
    ref = (pa + pb) / 2
    lo = max(a[2] - _BACK * pa, start + 2 * pa)
    hi = min(b[1] + _BACK * pb, b[2] - 2 * pb)
    if hi <= lo + 2 * max(pa, pb) or hi - lo > _MAX_JOINT:
        return None
    fs = rate * _UP
    n = int((hi - lo) * fs) + 2
    times = lo + np.arange(n) / fs
    w = int(round(0.008 * fs))
    e = np.interp(env.x(times), np.arange(env.n), env.e)
    e = np.lib.stride_tricks.sliding_window_view(np.pad(e, (w, w)), 2 * w + 1).max(axis=1)
    gain = e - _MISS * env.density(times)

    def beats(f):
        k = np.arange(math.ceil((env.x(lo) - f[0]) / f[1]), math.floor((env.x(hi) - f[0]) / f[1]) + 1)
        t = env.origin + (f[0] + k * f[1]) / rate
        return t, np.clip(np.round((t - lo) * fs).astype(int), 0, n - 1)

    (ta, ia), (tb, ib) = beats(fa), beats(fb)
    if not len(ta) or not len(tb):
        return None
    sum_a = np.cumsum(gain[ia] * pa / ref)
    sum_b = np.cumsum((gain[ib] * pb / ref)[::-1])[::-1]
    # Wechsel liegen meist auf Phrasengrenzen: kleiner Vorzug, der nur bei Gleichstand
    # entscheidet (etwa in einem stillen Break).
    phrase = np.array([next((v for m, v in ((32, 0.3), (16, 0.2), (8, 0.1)) if round((t - start) / pa) % m == 0), 0.0)
                       for t in ta])
    jump = lambda ratio: np.minimum(_COST_JUMP * np.abs(ratio - 1), _COST_JUMP_MAX)

    best, path = -math.inf, None
    for i, t in enumerate(ta):
        d = tb - t
        for j in np.flatnonzero((d > 0.6 * min(pa, pb)) & (d < 1.5 * max(pa, pb))):
            score = (sum_a[i] + sum_b[j] + phrase[i] - _COST_CHANGE - min(jump(d[j] / pa), jump(d[j] / pb)))
            if score > best:
                best, path = score, [float(t), float(tb[j])]
    if abs(pa / pb - 1) < _SAME:
        return path

    # Rampe: Zustand (Zeitpunkt des Schlags, Abstand zum vorigen).
    first = int(min(pa, pb) * 0.97 * fs)
    steps = np.arange(first, int(max(pa, pb) * 1.03 * fs) + 2)
    per, m = steps / fs, len(steps)
    entry = np.full((n, m), -1e9, dtype=np.float32)
    for i in range(len(ta)):
        entry[ia[i]] = np.maximum(entry[ia[i]], sum_a[i] + phrase[i] - _COST_CHANGE - jump(per / pa))
    shift = np.arange(-int(_STEP_MAX * steps[-1]), int(_STEP_MAX * steps[-1]) + 1)
    old = np.arange(m)[:, None] - shift[None, :]
    change = shift[None, :] / steps[:, None]
    cost = (_COST_SMOOTH * change ** 2
            + _COST_BACKWARDS * np.maximum((-1 if pb > pa else 1) * change - 0.006, 0))
    cost = np.where((old >= 0) & (old < m) & (np.abs(change) <= _STEP_MAX), cost, 1e6).astype(np.float32)
    old = np.clip(old, 0, m - 1)
    value = np.full((n, m), -1e9, dtype=np.float32)
    origin = np.zeros((n, m), dtype=np.int16)
    for s in range(0, n, first):                     # ein Block haengt nur von frueheren ab
        block = np.arange(s, min(s + first, n))
        src = block[:, None] - steps[None, :]
        at = np.maximum(src, 0)[:, :, None]
        prev = np.maximum(value[at, old[None]], entry[at, old[None]]) - cost[None]
        j = prev.argmax(axis=2)
        val = np.take_along_axis(prev, j[:, :, None], 2)[:, :, 0]
        value[block] = np.where(src >= 0, val + gain[block][:, None] * (per / ref)[None] - _COST_BEAT, -1e9)
        origin[block] = old[np.arange(m)[None, :], j]
    after, leave = np.append(sum_b[1:], 0.0), jump(per / pb)
    found = None
    for j in range(len(tb)):
        for q in range(max(ib[j] - w, 0), min(ib[j] + w + 1, n)):
            z = value[q] - leave
            k = int(z.argmax())
            score = float(z[k]) + after[j] - abs(q - ib[j]) * 0.02
            if score > best:
                best, found = score, (q, k, j)
    if found is None:
        return path
    q, k, j = found
    path = [float(tb[j])]
    while True:
        before, q = int(origin[q, k]), q - int(steps[k])
        if entry[q, before] >= value[q, before]:
            path.append(float(ta[int(np.argmin(np.abs(ia - q)))]))
            return path[::-1]
        path.append(float(times[q]))
        k = before


def _trim(env: _Env, path: list, pa: float, pb: float, start: float) -> list:
    """Rampe auf den Teil kuerzen, der von beiden Geraden abweicht, und nach aussen auf
    ganze Takte (gezaehlt ab start) legen."""
    n = len(path) - 1
    if n < 2:
        return path
    at = list(path)
    for k in range(1, n):
        peak = bg._local_peak(env.rd.v, env.x(path[k]), _HIT_TOL * env.rate)
        if peak and peak[1] >= bg._FIT_FLOOR:
            sec = env.origin + peak[0] / env.rate
            hit = env.rd.attacks.within(sec, bg._ATT_REACH)
            sec = hit[0] if hit else sec
            if abs(sec - path[k]) <= 0.015:
                at[k] = sec

    def on_line(dev: list) -> int:
        far = good = away = 0
        for k in range(1, n + 1):
            away = away + 1 if dev[k] > 0.02 else 0
            if away >= 3:
                break
            good += dev[k] <= 0.009
            if dev[k] <= 0.006 and good >= 0.8 * k:
                far = k
        return far

    i = on_line([abs(at[k] - at[0] - k * pa) for k in range(n + 1)])
    j = n - on_line([abs(at[n] - at[n - k] - k * pb) for k in range(n + 1)])
    if j <= i:
        i = min(i, n - 1)
        j = max(j, i + 1)
    if j - i > 1:
        count = round((path[0] - start) / pa)
        i -= min((count + i) % 4, i) if (count + i) % 4 <= i else 0
        up = -(count + j) % 4
        j += up if j + up <= n else 0
    return [path[0] + i * pa, *path[i + 1:j], path[n] - (n - j) * pb]


def _hit_share(env: _Env, path: list) -> float:
    """Mittlere Hoehe der Anschlaege auf den Schlaegen, stille Stellen zaehlen nicht."""
    t = np.array(path)
    i = np.round(env.x(t)).astype(int)
    h = np.max([env.e[np.clip(i + d, 0, env.n - 1)] for d in (-2, -1, 0, 1, 2)], axis=0)
    weight = env.density(t)
    return float((h * weight).sum() / weight.sum()) if weight.sum() > 0 else 0.0


def _grow_back(env: _Env, run: list) -> list:
    """Abschnitt im halben Tempo nach vorn verlaengern: eine punktierte Figur (3/4 des doppelten
    Tempos) verdeckt oft seinen Anfang, und die Gerade ist dann aus zu wenig Schlaegen gemessen."""
    grown = _grow(env, run[0], env.x(run[1]), env.x(run[2]))
    if not grown or abs(grown[0][1] / run[0][1] - 1) >= _SAME:
        return run
    return [grown[0], min(run[1], env.origin + grown[1] / env.rate), run[2]]


def _octave_joint(env: _Env, a: list, b: list, start: float, one: float) -> tuple:
    """Uebergang zwischen Tempi, die in verschiedenen Oktaven gezaehlt sind. 70 -> 128 ist
    meist Trap in 140 -> 128: gesucht wird dann im doppelten langsameren Tempo, sonst
    spraenge die Zaehlung mitten in der Rampe um. Es gibt aber auch echte Rampen 126 -> 80;
    dort liegt die doppelte Zaehlung neben den Anschlaegen (_OCTAVE_KEEP).
    one: Takt 1 der Geraden A. Beginn und Ende liegen auf Taktgrenzen, die Schlaege bis
    dahin laufen auf den Geraden weiter. (Schlagzeiten wie _joint(), doppelt gezaehlt?);
    bei doppelter Zaehlung traegt b danach die nachgemessene Gerade (_grow_back())."""
    rate = env.rate
    pa, pb = a[0][1] / rate, b[0][1] / rate
    plain = _joint(env, a, b, start)
    plain = plain and _trim(env, plain, pa, pb, start)
    slow_a = pa > pb
    double = lambda run: [(run[0][0], run[0][1] / 2), run[1], run[2]]
    behind, measured = b, b if slow_a else _grow_back(env, b)
    a, b = (double(a), b) if slow_a else (a, double(measured))
    pa, pb = a[0][1] / rate, b[0][1] / rate
    path = _joint(env, a, b, one)
    if path is None or len(path) < 3:
        return plain, False
    path = _trim(env, path, pa, pb, one)
    if len(path) < 3 or (plain and _hit_share(env, path) < _OCTAVE_KEEP * _hit_share(env, plain)):
        return plain, False
    behind[:] = measured
    # Ein Takt der im halben Tempo gezaehlten Seite sind 8 Schlaege der Rampe.
    early = round((path[0] - one) / pa) % (8 if slow_a else 4)
    path = [path[0] - k * pa for k in range(early, 0, -1)] + path
    late = -(len(path) - 1) % 4
    path += [path[-1] + k * pb for k in range(1, late + 1)]
    return path, True


def support(rd, segs: list) -> float:
    """Wie gut ein Grid die Anschlaege trifft, 0..1: mittlere Hoehe am oertlichen Pegel,
    stille Stellen zaehlen nicht. Zum Vergleich zweier Grids desselben Tracks."""
    env = _Env(rd)
    beats = [b[0] for b in bg.beats_of(segs, 0)]
    return _hit_share(env, beats) if beats else 0.0


def segments(rd, base: float, hint: tuple | None = None, downbeat=None) -> tuple | None:
    """(Abschnitte, Takt 1 oder None, Rampe ueber die Oktave?) eines Tracks mit mehreren Tempi
    (beatgrid.Segment) oder None, wenn nur ein Tempo traegt. base: Grundtempo des Tracks (Oktave), hint: Tempi aus dem Dateinamen,
    downbeat: Funktion (Schlagzeiten) -> Zeit von Takt 1. Gebraucht und zurueckgegeben nur,
    wenn der erste Uebergang eine Rampe ueber die Oktave ist: ihr Beginn liegt auf dieser 1.
    Das dritte Feld gilt fuer jeden Uebergang, nicht nur den ersten."""
    env = _Env(rd)
    runs = _runs(env, base, hint)
    periods = [run[0][1] for run in runs]
    if len(runs) < 2 or max(periods) / min(periods) < _MIN_SPREAD:
        return None
    rate = env.rate
    # Gezaehlt wird ab dem ersten Schlag der Datei, wenn die erste Gerade dort beginnt.
    per = periods[0] / rate
    phase = env.origin + runs[0][0][0] / rate
    first = phase + math.ceil((-bg._ATT_REACH - phase) / per) * per
    start = first if runs[0][1] - first < 4.5 * per else runs[0][1]
    out: list = []
    frm, one, octave = 0.0, None, False
    if first < 0:                                    # Schlag knapp vor 0:00 = Dateianfang
        out.append(bg.Segment(0.0, first + per, per, 0.0))
        frm = first + per
    for i, (a, b) in enumerate(zip(runs[:-1], runs[1:])):
        pa, pb = a[0][1] / rate, b[0][1] / rate
        if len(bg._octave_periods(pa, pb)) > 1:
            line = [t for t in env.hits(a[0])[0].tolist() if -0.01 <= t <= a[2]]
            bar = start
            if downbeat and i == 0 and len(line) >= 8:
                bar = min(line, key=lambda t, at=downbeat(line): abs(t - at))
            path, doubled = _octave_joint(env, a, b, start, bar)
            octave = octave or doubled
            if doubled and i == 0:
                one = bar
        else:
            path = _joint(env, a, b, start)
            path = path and _trim(env, path, pa, pb, start)
        if path is None:
            return None
        phase = env.origin + a[0][0] / rate
        if len(path) == 2:
            # Liegt ein Schlag auf beiden Geraden, wechselt das Tempo schon dort.
            shared = path[1] - pb
            cut = shared if abs(shared - path[0]) <= 0.02 * pb else path[1]
            out.append(bg.Segment(frm, cut - 0.5 * pa if cut == shared else path[0] + 0.5 * pa, pa, phase))
            frm = start = cut
        else:
            beats = len(path) - 1
            fitted = bg._ramp_core(rd, path[0], path[-1], pa, pb, beats, prior=path)[0]
            at = [path[0], *(t for _, t, _ in fitted), path[-1]]
            out.append(bg.Segment(frm, path[0] - 0.5 * pa, pa, phase))
            out += [bg.Segment(s, e, e - s, s) for s, e in zip(at[:-1], at[1:])]
            frm = start = path[-1]
    out.append(bg.Segment(frm, env.end, runs[-1][0][1] / rate, env.origin + runs[-1][0][0] / rate))
    return out, one, octave
