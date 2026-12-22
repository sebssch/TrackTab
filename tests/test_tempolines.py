"""Tempowechsel und Rampen: kuenstliche Tracks, deren Schlaege genau bekannt sind."""
import unittest
import wave
from bisect import bisect

import numpy as np

from app import beatgrid, server, tempolines
from tests import BASE

SR = 22050


def _track(name: str, times: list, seconds: float, quiet: tuple = (0, 0)) -> str:
    """Kick auf jedem Schlag, leiser Offbeat dazwischen; in quiet nur jeder achte Schlag."""
    rng = np.random.default_rng(1)
    t = np.arange(int(0.12 * SR)) / SR
    kick = np.sin(2 * np.pi * 55 * t) * np.exp(-t * 30) + 0.5 * rng.standard_normal(len(t)) * np.exp(-t * 400)
    hat = 0.15 * rng.standard_normal(len(t)) * np.exp(-t * 200)
    x = 0.0005 * rng.standard_normal(int(seconds * SR) + SR)
    for k, (a, b) in enumerate(zip(times, times[1:] + [2 * times[-1] - times[-2]])):
        still = quiet[0] <= a < quiet[1]
        if still and k % 8:
            continue
        for at, sound in ((a, kick * (0.3 if still else 1.0)), ((a + b) / 2, hat * (not still))):
            i = int(round(at * SR))
            x[i:i + len(sound)] += sound
    out = BASE / name
    with wave.open(str(out), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(SR)
        f.writeframes((np.clip(x[:int(seconds * SR)] * 0.6, -1, 1) * 32767).astype("<i2").tobytes())
    return str(out)


def _grid(*parts, start: float = 0.2) -> list:
    """Schlaege aus (Anzahl, BPM) bzw. (Anzahl, von, bis) = Rampe."""
    out, t = [], start
    for n, a, *b in parts:
        for k in range(n):
            out.append(t)
            t += 60 / (a + (b[0] - a) * (k + 0.5) / n) if b else 60 / a
    return out


class TempoLines(unittest.TestCase):
    def assertGrid(self, times, found, share=0.97):
        beats = [b[0] for b in found["beats"]]

        def near(t):
            i = bisect(beats, t)
            return any(abs(b - t) <= 0.02 for b in beats[max(i - 1, 0):i + 1])
        self.assertGreaterEqual(sum(map(near, times)) / len(times), share)
        self.assertLessEqual(abs(len(beats) - len(times)), 3)

    def test_ramp_without_tempo_in_name(self):
        times = _grid((96, 128), (16, 128, 110), (96, 110))
        found = beatgrid.analyse(_track("Ohne Hinweis.wav", times, times[-1] + 0.5))
        self.assertEqual(found["used"], "transition")
        self.assertGrid(times, found)
        # Zaehlung laeuft durch: jeder vierte Schlag ist eine 1.
        ones = [i % 4 for i, b in enumerate(found["beats"]) if b[1] == 1]
        self.assertEqual(len(set(ones)), 1)

    def test_change_in_quiet_break_and_below_two_percent(self):
        times = _grid((96, 110), (64, 128), (96, 126))
        quiet = (times[96], times[96 + 32])
        found = beatgrid.analyse(_track("Stiller Break.wav", times, times[-1] + 0.5, quiet))
        self.assertGrid(times, found)
        self.assertEqual([round(b[2]) for b in found["beats"][::64]][-1], 126)

    def test_steady_track_stays_steady(self):
        times = _grid((300, 125))
        path = _track("Festes Tempo.wav", times, times[-1] + 0.5, (times[100], times[164]))
        self.assertIsNone(tempolines.segments(beatgrid._reader(path)[0], 125.0))
        self.assertEqual(beatgrid.analyse(path)["used"], "normal")

    def test_fit_ramp_with_marks_too_far_out(self):
        """Rampe Start 16 Schlaege zu frueh: die Schlaege davor bleiben im alten Tempo."""
        times = _grid((64, 128), (16, 128, 110), (64, 110))
        path = _track("Marke zu frueh.wav", times, times[-1] + 0.5)
        fitted = beatgrid.fit_ramp(path, times[48], times[80], 128, 110, 32)
        self.assertLessEqual(max(abs(t - times[48 + k]) for k, t, _ in fitted), 0.02)

    def test_fit_ramp_hard_change_keeps_quiet_beats(self):
        """Harter Wechsel an beiden Marken: auch Schlaege ohne Anschlag liegen im Editor richtig."""
        times = _grid((64, 110), (64, 128), (64, 126))
        path = _track("Harter Wechsel.wav", times, times[-1] + 0.5, (times[64], times[96]))
        args = (times[64], times[128], 110, 126, 64)
        fitted = beatgrid.fit_ramp(path, *args)
        pins = [(k, t) for k, t, h in fitted if h > 0] + beatgrid.ramp_supports(*args, fitted)
        curve = beatgrid.ramp_prior(args[0], args[1], 64, 60 / 110, 60 / 126, pins)
        self.assertLessEqual(max(abs(curve[k] - times[64 + k]) for k in range(65)), 0.02)

    def test_fixed_anchor_stays(self):
        times = _grid((64, 128), (16, 128, 110), (64, 110))
        path = _track("Eigener Anker.wav", times, times[-1] + 0.5)
        fitted = beatgrid.fit_ramp(path, times[48], times[80], 128, 110, 32, fixed={20: times[68] + 0.01})
        self.assertAlmostEqual(dict((k, t) for k, t, _ in fitted)[20], times[68] + 0.01, places=3)

    def test_ramp_across_octave(self):
        """Trap in 70, danach 140 -> 128: 64 Schlaege statt der 44 aus dem Mittel von 70 und 128."""
        times = _grid((32, 70), (64, 140, 128), (64, 128))
        path = _track("Oktave.wav", times, times[-1] + 0.5)
        args = (times[32], times[96], 70, 128)
        self.assertEqual(beatgrid.ramp_count(path, *args, 44, 64), 64)
        fitted = beatgrid.fit_ramp(path, *args, 64)
        self.assertLessEqual(max(abs(t - times[32 + k]) for k, t, _ in fitted), 0.02)
        # Ohne Oktave bleibt die Schlagzahl, wie sie ist.
        self.assertEqual(beatgrid.ramp_count(path, args[0], args[1], 100, 128, 52, 104), 52)

    def test_ramp_periods_follow_beat_count(self):
        """Dieselben Werte prueft tests/frontend.js an djRampPeriods()."""
        for bpm0, bpm1, span, beats, want in ((70, 128, 28.632, 64, (140, 128)), (70, 128, 28.632, 44, (70, 128)),
                                              (70, 128, 28.632, 32, (70, 64)), (128, 70, 28.709, 64, (128, 140)),
                                              (100, 128, 16.94, 32, (100, 128))):
            found = beatgrid.ramp_periods(0.0, span, beats, 60 / bpm0, 60 / bpm1)
            self.assertEqual(tuple(round(60 / p) for p in found), want)

    def test_ramp_keeps_its_counting(self):
        """Fehlt die Angabe (vor der Regel gespeichert), darf sie nicht dazukommen."""
        old = {"beats": 16, "anchors": [[8, 104.1]], "tempos": []}
        self.assertEqual(server._clean_dj_ramp(old), old)
        self.assertEqual(server._clean_dj_ramp({**old, "octave": True}), {**old, "octave": True})


if __name__ == "__main__":
    unittest.main()
