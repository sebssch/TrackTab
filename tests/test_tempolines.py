"""Tempowechsel und Rampen: kuenstliche Tracks, deren Schlaege genau bekannt sind."""
import unittest
import wave
from bisect import bisect
from unittest import mock

import numpy as np

from app import beatgrid, server, tempolines
from tests import BASE

SR = 22050


def _track(name: str, times: list, seconds: float, quiet: tuple = (0, 0), offbeat: int = 0) -> str:
    """Kick auf jedem Schlag, leiser Offbeat dazwischen; in quiet nur jeder achte Schlag.
    Die ersten offbeat Schlaege haben keinen Kick, nur einen Akkord dazwischen."""
    rng = np.random.default_rng(1)
    t = np.arange(int(0.12 * SR)) / SR
    kick = np.sin(2 * np.pi * 55 * t) * np.exp(-t * 30) + 0.5 * rng.standard_normal(len(t)) * np.exp(-t * 400)
    hat = 0.15 * rng.standard_normal(len(t)) * np.exp(-t * 200)
    chord = 0.5 * np.sin(2 * np.pi * 600 * t) * np.exp(-t * 30) + 0.4 * rng.standard_normal(len(t)) * np.exp(-t * 400)
    x = 0.0005 * rng.standard_normal(int(seconds * SR) + SR)
    for k, (a, b) in enumerate(zip(times, times[1:] + [2 * times[-1] - times[-2]])):
        still = quiet[0] <= a < quiet[1]
        if still and k % 8:
            continue
        sounds = ((a, kick * (0.3 if still else 1.0)), ((a + b) / 2, hat * (not still)))
        for at, sound in sounds if k >= offbeat else (((a + b) / 2, chord),):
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

    def test_kicks_after_an_offbeat_intro_set_the_grid(self):
        """Intro nur mit Akkorden zwischen den Schlaegen, die Kicks setzen erst mit der Rampe ein
        ("Love On The Brain" 126 -> 80): das Grid richtet sich nach den Kicks."""
        times = _grid((32, 126), (48, 126, 100), (96, 100))
        for name in ("Intro ohne Kick.wav", "Intro ohne Kick 126-100bpm.wav"):
            path = _track(name, times, times[-1] + 0.5, offbeat=32)
            with self.subTest(name):
                self.assertGrid(times, beatgrid.analyse(path))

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
        fitted = beatgrid.fit_ramp(path, *args, 64)
        self.assertLessEqual(max(abs(t - times[32 + k]) for k, t, _ in fitted), 0.02)
        # Im Editor nur die Marken: das Tempo danach und die Schlagzahl kommen aus dem Audio.
        segs = [{"t": times[0], "bpm": 70, "n": 1}, {"t": times[32], "bpm": 70, "n": 1, "ramp": {"beats": 1, "anchors": []}},
                {"t": times[96], "bpm": 70, "n": 1}]
        found = beatgrid.fit_ramps(path, segs)
        self.assertEqual([(x["i"], round(x["bpm"], 1)) for x in found["tempos"]], [(2, 128.0)])
        self.assertEqual(found["ramps"][0]["count"], 64)

    def test_several_ramps_between_marks(self):
        """128 -> 110 -> 128 -> 100, nur Marken und das Anfangstempo bekannt."""
        times = _grid((64, 128), (16, 128, 110), (48, 110), (32, 110, 128), (48, 128), (24, 128, 100), (48, 100))
        path = _track("Mehrere Rampen.wav", times, times[-1] + 0.5)
        marks, k = [], 0
        for n, ramp in ((64, 0), (16, 1), (48, 0), (32, 1), (48, 0), (24, 1), (48, 0)):
            marks.append({"t": round(times[k], 4), "bpm": 128, "n": 1, **({"ramp": {"beats": 1, "anchors": []}} if ramp else {})})
            k += n
        found = beatgrid.fit_ramps(path, marks)
        self.assertEqual({x["i"]: round(x["bpm"]) for x in found["tempos"]}, {2: 110, 6: 100})
        self.assertEqual([(x["i"], x["count"]) for x in found["ramps"]], [(1, 16), (3, 32), (5, 24)])
        for ramp, start in zip(found["ramps"], (64, 128, 208)):
            self.assertLessEqual(max(abs(t - times[start + k]) for k, t, h in ramp["beats"] if h > 0), 0.02)
        # Nur eine, ohne Neumessung: Schlagzahl und Tempi bleiben.
        marks[2]["bpm"] = 110
        marks[1]["ramp"]["beats"] = 15
        one = beatgrid.fit_ramps(path, marks, only=1, measure=False)
        self.assertEqual((one["tempos"], [(x["i"], x["count"]) for x in one["ramps"]]), ([], [(1, 15)]))

    def test_ramps_keep_halved_tempo_and_own_anchors(self):
        """Im Editor halbiert (70 statt 140) bleibt 70; mit eigenem Anker bleibt auch die Schlagzahl."""
        times = _grid((96, 128), (32, 128, 140), (48, 70), (32, 140, 128), (96, 128))
        path = _track("Mitte halbiert.wav", times, times[-1] + 0.5)
        at = lambda k: round(times[k], 4)
        segs = [{"t": at(0), "bpm": 128, "n": 1}, {"t": at(96), "bpm": 128, "n": 1, "ramp": {"beats": 1, "anchors": []}},
                {"t": at(128), "bpm": 70, "n": 1}, {"t": at(176), "bpm": 70, "n": 1, "ramp": {"beats": 30, "anchors": [[4, at(180), 1]]}},
                {"t": at(208), "bpm": 128, "n": 1}]
        found = beatgrid.fit_ramps(path, segs)
        self.assertEqual(found["tempos"], [])
        self.assertEqual([x["count"] for x in found["ramps"]], [32, 30])
        self.assertAlmostEqual(found["ramps"][1]["beats"][3][1], at(180), places=4)
        # Nach "Rampe Ende" ist 16 nur geschaetzt, bei einer gemessenen Rampe die gewollte Zaehlung.
        segs[3]["ramp"] = {"beats": 16, "anchors": []}
        counts = [beatgrid.fit_ramps(path, segs, 3, fresh=f)["ramps"][0]["count"] for f in (True, False)]
        self.assertEqual(counts, [32, 16])

    def test_counting_stays_at_the_ramp_mark(self):
        """Tempo davor berichtigt (120 -> 122,5): die 1 an der Marke bleibt, der Grid-Anfang zaehlt um."""
        times = _grid((98, 122.5), (16, 122.5, 110), (64, 110), start=0.0)
        path = _track("Zaehlung an der Marke.wav", times, times[-1] + 0.5)
        segs = [{"t": 0.0, "bpm": 120, "n": 1}, {"t": round(times[98], 4), "bpm": 120, "n": 1, "ramp": {"beats": 15, "anchors": []}},
                {"t": round(times[114], 4), "bpm": 110, "n": 4}]
        with mock.patch.object(beatgrid, "_ramp_beats", wraps=beatgrid._ramp_beats) as beats:
            found = beatgrid.fit_ramps(path, segs)
        self.assertEqual([(x["i"], round(x["bpm"], 1)) for x in found["tempos"]], [(0, 122.5)])
        self.assertEqual(beats.call_args.args[5], 1)
        self.assertEqual(found["ramps"][0]["count"], 16)

    def test_ramps_without_a_steady_part_between(self):
        """100 -> 120 -> 140 und 128 -> 100 -> 128: das Tempo an der gemeinsamen Marke kommt aus dem Audio."""
        for name, a, mid, c, counts in (("Hinauf", 100, 120, 140, (16, 32)), ("Tal", 128, 100, 128, (32, 16))):
            with self.subTest(name):
                times = _grid((64, a), (counts[0], a, mid), (counts[1], mid, c), (64, c))
                path = _track(name + ".wav", times, times[-1] + 0.5)
                at = lambda k: round(times[k], 4)
                n = 64 + counts[0]
                segs = [{"t": at(0), "bpm": a, "n": 1}, {"t": at(64), "bpm": a, "n": 1, "ramp": {"beats": 1, "anchors": []}},
                        {"t": at(n), "bpm": a, "n": 1, "ramp": {"beats": 1, "anchors": []}}, {"t": at(n + counts[1]), "bpm": a, "n": 1}]
                found = beatgrid.fit_ramps(path, segs)
                self.assertEqual([x["i"] for x in found["joints"]], [2])
                self.assertLessEqual(abs(found["joints"][0]["bpm"] - mid), 3)
                self.assertEqual(tuple(x["count"] for x in found["ramps"]), counts)
                for ramp, start in zip(found["ramps"], (64, n)):
                    self.assertLessEqual(max(abs(t - times[start + k]) for k, t, _ in ramp["beats"]), 0.02)
                # Nur die zweite gemessen: die erste endet jetzt anders und wird mit ihrer Schlagzahl neu eingepasst.
                segs[1]["ramp"]["beats"] = counts[0]
                one = beatgrid.fit_ramps(path, segs, only=2, fresh=True)
                self.assertEqual([(x["i"], x["count"]) for x in one["ramps"]], [(1, counts[0]), (2, counts[1])])

    def _ramp_segs(self, times: list, parts: list) -> list:
        """parts = (Schlaege, eingestelltes Tempo, Rampe?), dahinter ein festes Stueck mit dem letzten Tempo."""
        segs, k = [], 0
        for n, bpm, ramp in parts:
            segs.append({"t": round(times[k], 4), "bpm": bpm, "n": 1, **({"ramp": {"beats": n, "anchors": []}} if ramp else {})})
            k += n
        return segs

    def test_joint_tempo_is_reported_when_the_steady_part_changes(self):
        """Davor 126 statt 128: die gemeinsame Marke behaelt 128, der Editor naehme sonst 126."""
        times = _grid((64, 126), (32, 126, 128), (32, 128, 100), (64, 100))
        path = _track("Marke gemeldet.wav", times, times[-1] + 0.5)
        segs = self._ramp_segs(times, [(64, 128, False), (32, 128, True), (32, 128, True), (64, 100, False)])
        found = beatgrid.fit_ramps(path, segs)
        self.assertEqual([(x["i"], round(x["bpm"])) for x in found["tempos"]], [(0, 126)])
        self.assertEqual([x["i"] for x in found["joints"]], [2])
        self.assertLessEqual(abs(found["joints"][0]["bpm"] - 128), 2)
        # Steht das Tempo der Marke schon in der Rampe, gibt es beim zweiten Mal nichts zu melden.
        for x in found["tempos"]:
            segs[x["i"]].update(t=x["t"], bpm=x["bpm"])
        segs[1]["bpm"] = segs[2]["bpm"] = segs[0]["bpm"]
        segs[2]["ramp"]["from"] = found["joints"][0]["bpm"]
        again = beatgrid.fit_ramps(path, segs)
        self.assertEqual((again["tempos"], again["joints"]), ([], []))

    def test_other_ramp_at_a_changed_steady_part_is_fitted_again(self):
        """Nur die zweite Rampe gemessen, das feste Stueck davor wird berichtigt: die erste endet dort."""
        times = _grid((64, 100), (32, 100, 122), (64, 122), (32, 122, 140), (64, 140))
        path = _track("Nachbarrampe.wav", times, times[-1] + 0.5)
        segs = self._ramp_segs(times, [(64, 100, False), (32, 100, True), (64, 124, False), (32, 124, True), (64, 140, False)])
        found = beatgrid.fit_ramps(path, segs, only=3, fresh=True)
        self.assertEqual([(x["i"], round(x["bpm"])) for x in found["tempos"]], [(2, 122)])
        self.assertEqual([(x["i"], x["count"]) for x in found["ramps"]], [(1, 32), (3, 32)])
        for ramp, start in zip(found["ramps"], (64, 160)):
            self.assertLessEqual(max(abs(t - times[start + k]) for k, t, _ in ramp["beats"]), 0.02)

    def test_chain_of_ramps_stays_fast(self):
        """Drei Rampen ohne festes Stueck: Tempi richtig, ohne jedes Paar aus Rastertempi zu rechnen."""
        times = _grid((32, 90), (16, 90, 110), (16, 110, 135), (16, 135, 120), (32, 120))
        path = _track("Kette.wav", times, times[-1] + 0.5)
        segs = self._ramp_segs(times, [(32, 90, False), (16, 90, True), (16, 90, True), (16, 90, True), (32, 120, False)])
        rd = beatgrid._reader(path)[0]
        with mock.patch.object(beatgrid, "_ramp_core", wraps=beatgrid._ramp_core) as core:
            found = beatgrid._joint_tempos(rd, segs, [1, 2, 3], {2, 3}, set())
        self.assertLessEqual(abs(found[2] - 110), 3)
        self.assertLessEqual(abs(found[3] - 135), 3)
        self.assertLess(core.call_count, 800)       # volles Raster: rund 60 x 60 Paare

    def test_octave_ramp_found_by_analysis(self):
        """70 -> 128 ohne Zutun: die Zaehlung wechselt am Rampenbeginn, nicht mitten in der Rampe."""
        for name, parts in (("Auf (70-128 BPM)", ((32, 70), (64, 140, 128), (96, 128))),
                            ("Ab (128-70 BPM)", ((96, 128), (64, 128, 140), (48, 70)))):
            with self.subTest(name):
                times = _grid(*parts)
                found = beatgrid.analyse(_track(name + ".wav", times, times[-1] + 0.5))
                self.assertEqual(found["used"], "transition")
                self.assertGrid(times, found, 0.95)
                slow = [round(b[2]) for b in found["beats"] if b[2] < 100]
                self.assertEqual(set(slow), {70})
                self.assertLessEqual(abs(len(slow) - (32 if parts[0][1] == 70 else 48)), 4)

    def test_later_octave_ramp_gets_the_same_allowance(self):
        """95 -> 70 -> 128: die Rampe ueber die Oktave ist erst der zweite Wechsel."""
        times = _grid((128, 95), (64, 70), (64, 140, 128), (48, 128))
        path = _track("Oktave spaeter.wav", times, times[-1] + 0.5)
        lines, one, octave = tempolines.segments(beatgrid._reader(path)[0], 95.0)
        self.assertEqual((one, octave), (None, True))
        for share, used in ((0.95, True), (0.85, False)):      # Treffer gegen das bisherige Grid
            with self.subTest(share), mock.patch.object(tempolines, "support", side_effect=[share, 1.0]):
                self.assertEqual(beatgrid.analyse(path)["used"] == "transition", used)

    def test_real_ramp_is_not_doubled(self):
        """126 -> 80 Schlag fuer Schlag: die doppelte Zaehlung laege neben den Anschlaegen."""
        times = _grid((64, 126), (48, 126, 80), (64, 80))
        found = beatgrid.analyse(_track("Echt (126-80 BPM).wav", times, times[-1] + 0.5))
        self.assertGrid(times, found, 0.95)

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
        self.assertEqual(server._clean_dj_ramp({**old, "from": 120}), {**old, "from": 120.0})
        self.assertRaises(ValueError, server._clean_dj_ramp, {**old, "from": 5})


if __name__ == "__main__":
    unittest.main()
