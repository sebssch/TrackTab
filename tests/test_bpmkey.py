"""Tonart-Erkennung: Aufruf von libsonare in beiden Fassungen (app/bpmkey.py)."""
import unittest
from types import SimpleNamespace
from unittest import mock

import numpy as np

from app import bpmkey


class _New:
    """libsonare ab 2.0: nimmt genre_hint, nennt das Tongeschlecht beim Namen."""
    hints: list = []

    def detect_bpm(self):
        return 127.6

    def detect_key(self, genre_hint=None):
        self.hints.append(genre_hint)
        return SimpleNamespace(root=9, mode="minor", confidence=0.8)


class _Old:
    """libsonare 1.x: ohne genre_hint, Tongeschlecht als Zahl."""
    def detect_bpm(self):
        return 127.6

    def detect_key(self):
        return SimpleNamespace(root=9, mode=1, confidence=0.8)


class KeyDetection(unittest.TestCase):
    def _run(self, audio, **kw):
        lib = SimpleNamespace(Audio=SimpleNamespace(from_buffer=lambda s, r: audio))
        with mock.patch.object(bpmkey, "_lib", lambda: lib), \
                mock.patch.object(bpmkey, "_info", lambda p: (2, 60.0)), \
                mock.patch.object(bpmkey, "_decode", lambda *a: np.zeros(22050 * 10, "<f4")):
            return bpmkey.analyse("x.mp3", **kw)

    def test_new_library_gets_the_hint(self):
        _New.hints = []
        self.assertEqual(self._run(_New()), {"bpm": 128, "camelot": "8A", "confidence": 0.8})
        self.assertEqual(_New.hints, ["edm"])

    def test_old_library_still_works(self):
        self.assertEqual(self._run(_Old())["camelot"], "8A")

    def test_key_is_not_measured_when_not_wanted(self):
        _New.hints = []
        self.assertEqual(self._run(_New(), want_key=False)["camelot"], "")
        self.assertEqual(_New.hints, [])


if __name__ == "__main__":
    unittest.main()
