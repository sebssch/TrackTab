"""Versatz eines Rekordbox-Eintrags gegen eine andere Datei (rekordbox.content_lead())."""
import unittest
from unittest import mock

import numpy as np

from app import rekordbox

SR = 44100
BEAT = 0.48                 # 125 BPM


def track(seed=1, beats=100, variation=0.5):
    """Loop-Musik: jeder Schlag klingt fast gleich, dazu leise eigene Anschlaege."""
    rng = np.random.default_rng(seed)
    x = np.zeros(int((beats * BEAT + 1) * SR), dtype=np.float32)

    def hit(t, level):
        i, n = int(t * SR), int(0.06 * SR)
        x[i:i + n] += (level * np.exp(-np.arange(n) / (0.012 * SR))
                       * np.sign(np.sin(np.arange(n) * 0.05 + 0.1)))[:len(x) - i]

    for b in range(beats):
        hit(b * BEAT + 0.05, 0.6)
        hit((b + 0.5) * BEAT + 0.05, 0.3)
        for _ in range(3):
            hit(b * BEAT + rng.uniform(0, BEAT), variation * rng.uniform(0.3, 1.0))
    return np.clip(x, -1, 1)


def pwv3(x):
    """Wellenform wie in Rekordbox: 150 Spalten je Sekunde, Hoehe in 5 Bit."""
    hop = SR / 150
    edges = np.round(np.arange(int(len(x) / hop) + 1) * hop).astype(int)
    peaks = np.maximum.reduceat(np.abs(x[:edges[-1]]), edges[:-1])
    return (np.round(peaks * 31).astype(np.uint8) | 0xE0).tobytes()


def later(x, seconds):
    """Dieselbe Aufnahme, 'seconds' spaeter (negativ: frueher) im File."""
    n = int(round(seconds * SR))
    return np.concatenate([np.zeros(n, dtype=x.dtype), x]) if n >= 0 else x[-n:]


class ContentLead(unittest.TestCase):
    def lead_ms(self, entry, mix):
        """Versatz des Eintrags mit Ton 'entry' gegen die Datei mit Ton 'mix'."""
        with mock.patch.object(rekordbox, "_pwv3_heights", return_value=pwv3(entry)):
            lead = rekordbox.content_lead("1", mix, SR)
        return None if lead is None else lead / SR * 1000

    def test_format_offset(self):
        x = track()
        for ms in (0, 26, 48, 53):
            self.assertAlmostEqual(self.lead_ms(later(x, ms / 1000), x), ms, delta=3)

    def test_other_pressing_is_not_off_by_a_beat(self):
        # Fast ein Schlag Versatz: im engen Fenster (-100..+200 ms) liegt nur der
        # Doppelgaenger bei -11 ms, die Cues landeten einen Schlag daneben.
        x = track()
        entry = later(x, 0.469)
        near = rekordbox._lead_from_heights(pwv3(entry), x, SR)
        self.assertIsNotNone(near)
        self.assertAlmostEqual(near / SR * 1000, -11, delta=4)
        self.assertAlmostEqual(self.lead_ms(entry, x), 469, delta=3)

    def test_large_offsets_both_ways(self):
        x = track()
        for s in (-1.9, -0.887, 0.25, 1.08, 3.0):
            self.assertAlmostEqual(self.lead_ms(later(x, s), x), s * 1000, delta=3)

    def test_stereo_mix(self):
        x = track()
        self.assertAlmostEqual(self.lead_ms(later(x, 0.7), np.stack([x, x])), 700, delta=3)

    def test_other_track_same_tempo(self):
        self.assertIsNone(self.lead_ms(track(seed=2, variation=1.0), track(seed=1, variation=1.0)))

    def test_pure_loop_with_offset_is_ambiguous(self):
        x = track(variation=0.0)
        self.assertIsNone(self.lead_ms(later(x, 0.7), x))

    def test_too_far_short_or_silent(self):
        x = track()
        self.assertIsNone(self.lead_ms(later(x, 8.0), x))
        self.assertIsNone(self.lead_ms(x[:5 * SR], x[:5 * SR]))
        self.assertIsNone(self.lead_ms(np.zeros(30 * SR, dtype=np.float32), x))
        self.assertIsNone(self.lead_ms(x, np.zeros(30 * SR, dtype=np.float32)))


if __name__ == "__main__":
    unittest.main()
