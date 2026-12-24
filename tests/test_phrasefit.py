"""Phrasen aus Rekordbox, deren Schlagnummern zu einem frueheren Grid gehoeren."""
import json
import unittest
from types import SimpleNamespace

import numpy as np

from app import config, db, gridstore, phrasefit, rekordbox, server
from tests.test_store import add_track

DURATION = 200.0
# Hoerbare Wechsel des Testtracks, bei 100 BPM alle auf Taktanfaengen.
CUTS = [19.2, 57.6, 96.0, 134.4, 172.8]


def grid(*parts):
    """[(Beginn s, BPM), ...] bis DURATION -> [[ms, Nummer, BPM]]."""
    out, n = [], 0
    for i, (start, bpm) in enumerate(parts):
        end = parts[i + 1][0] if i + 1 < len(parts) else DURATION
        k = 0
        while start + k * 60 / bpm < end - 0.05:
            out.append([round((start + k * 60 / bpm) * 1000), n % 4 + 1, bpm])
            n, k = n + 1, k + 1
    return out


def wave():
    """Laut/leise im Wechsel an CUTS, wie PWV5 (16 Bit je Spalte)."""
    t = np.arange(int(DURATION * 150)) / 150
    loud = np.searchsorted(CUTS, t, side="right") % 2
    noise = np.random.default_rng(1).integers(0, 3, len(t))
    return [int(h) << 2 | 0b0100100100000000 for h in np.where(loud, 26, 8) + noise]


def numbers(bpm):
    return [1] + [round(c * bpm / 60) + 1 for c in CUTS], round(DURATION * bpm / 60) - 4


class Fit(unittest.TestCase):
    def times(self, beats, bpm, row_bpm=0.0, levels=True):
        starts, end = numbers(bpm)
        at = phrasefit.old_grid(beats, starts, end, DURATION, row_bpm,
                                phrasefit.wave_levels(wave()) if levels else None)
        if at is None:
            return None
        kept, new_end = phrasefit.recount(beats, at, starts, end, True)
        self.assertEqual(len(kept), len(starts))
        self.assertTrue(all(beats[n - 1][1] == 1 for _k, n in kept))
        return [beats[n - 1][0] / 1000 for _k, n in kept][1:], beats[new_end - 1][0] / 1000

    def check(self, found, bpm):
        self.assertIsNotNone(found)
        for got, want in zip(found[0], CUTS):
            self.assertLess(abs(got - want), 1.3)
        self.assertLess(abs(found[1] - (DURATION - 5 * 60 / bpm)), 0.6)

    def test_transition_up_was_too_short(self):
        self.check(self.times(grid((0, 100.0), (96, 128.0)), 100.0), 100.0)

    def test_transition_down_ran_past_the_track(self):
        self.check(self.times(grid((0, 125.0), (96, 100.0)), 125.0), 125.0)

    def test_clear_cases_need_no_wave(self):
        self.check(self.times(grid((0, 100.0), (96, 128.0)), 100.0, levels=False), 100.0)
        self.check(self.times(grid((0, 125.0), (96, 100.0)), 125.0, levels=False), 125.0)

    def test_half_tempo(self):
        self.check(self.times(grid((0, 160.0)), 80.0, 80.0), 80.0)

    def test_matching_phrases_stay(self):
        self.assertIsNone(self.times(grid((0, 125.0)), 125.0))

    def test_long_fade_out_is_no_error(self):
        beats = grid((0, 128.0))
        starts, _end = numbers(128.0)
        for levels in (None, phrasefit.wave_levels(wave())):
            self.assertIsNone(phrasefit.old_grid(beats, starts, len(beats) - 45, DURATION, 128.0, levels))


class CarryIntoRekordbox(unittest.TestCase):
    """Nur das Grid geschrieben: Rekordbox' Phrasen behalten ihre Zeit."""

    def ext(self, beats, starts, end):
        class Ext(dict):
            tags = property(lambda s: SimpleNamespace(append=lambda tag: s.__setitem__("PSSI", tag)))
            get_tag = dict.__getitem__
        ext = Ext()
        edges = [beats[n - 1][0] / 1000 for n in starts] + [beats[end - 1][0] / 1000]
        kinds = ["intro", "up", "chorus", "down", "chorus", "outro"]
        rekordbox._set_pssi(ext, [{"start": a, "end": b, "kind": k, "num": 1}
                                  for a, b, k in zip(edges, edges[1:], kinds)], [b[0] for b in beats])
        return ext

    def test_phrases_keep_their_time(self):
        old, new = grid((0, 100.0)), grid((0, 100.0), (96, 128.0))
        starts, end = numbers(100.0)
        ext = self.ext(old, starts, end)
        kinds = [e.kind for e in ext["PSSI"].struct.content.entries]
        ext["PSSI"].struct.content.entries[4].beat_fill = starts[5] - 4
        self.assertTrue(rekordbox._carry_pssi(ext, old, new, SimpleNamespace(Length=200, BPM=10000)))
        content = ext["PSSI"].struct.content
        self.assertEqual([e.kind for e in content.entries], kinds)
        for e, want in zip(content.entries, [0.0] + CUTS):
            self.assertLess(abs(new[e.beat - 1][0] / 1000 - want), 0.35)
        self.assertLess(abs(new[content.entries[4].beat_fill - 1][0] / 1000 - (CUTS[4] - 2.4)), 0.35)
        self.assertLess(abs(new[content.end_beat - 1][0] / 1000 - old[end - 1][0] / 1000), 0.35)
        ext["PSSI"].build()                       # bleibt schreibbar
        # Ein zweites Mal gleich: nichts mehr zu tun.
        self.assertFalse(rekordbox._carry_pssi(ext, new, new, SimpleNamespace(Length=200, BPM=10000)))


def phrase(start, end, kind="up"):
    return {"start": start, "end": end, "kind": kind, "num": 1}


class Stored(unittest.TestCase):
    PATH = "/m/uebergang.mp3"
    BEFORE = [phrase(0.1, 20.1, "intro"), phrase(20.1, 60.1), phrase(60.1, 150.1, "chorus")]
    AFTER = [phrase(0.1, 25.7, "intro"), phrase(25.7, 77.0), phrase(77.0, 190.1, "chorus")]

    def shifted(self, items, by=-0.05):
        return [{**p, "start": round(p["start"] + by, 4), "end": round(p["end"] + by, 4)} for p in items]

    def test_nothing_past_the_end(self):
        items = [phrase(0, 100), phrase(100, 230), phrase(230, 290)]
        beats = [[i * 500, i % 4 + 1] for i in range(400)]
        self.assertEqual(gridstore.phrases_within(items, beats, 200.0), [phrase(0, 100), phrase(100, 200.0)])
        self.assertEqual(gridstore.phrases_within(items, beats, 0), items)
        self.assertEqual(gridstore.phrases_within(items[:1], beats, 200.0), items[:1])

    def test_copies_follow_edits_stay(self):
        copy = self.shifted(self.BEFORE)
        self.assertEqual(gridstore.follow_phrases(copy, self.BEFORE, self.AFTER), self.shifted(self.AFTER))
        renamed = [copy[0], {**copy[1], "kind": "down"}, copy[2]]
        self.assertEqual([p["kind"] for p in gridstore.follow_phrases(renamed, self.BEFORE, self.AFTER)],
                         ["intro", "down", "chorus"])
        moved = [{**copy[0], "end": 22.0}, {**copy[1], "start": 22.0}, copy[2]]
        for edited in (moved, copy[:2], None, []):
            self.assertIsNone(gridstore.follow_phrases(edited, self.BEFORE, self.AFTER))
        self.assertIsNone(gridstore.follow_phrases(copy, self.BEFORE, self.BEFORE))

    def test_measured_is_not_edited(self):
        beats = [[i * 500, i % 4 + 1] for i in range(400)]
        stored = {"beats": beats, "phrases": self.BEFORE}
        measured = {"grid": {"segments": None, "beats": beats}, "phrases": self.BEFORE}
        self.assertFalse(gridstore.grid_hand_edited(measured, stored))
        self.assertFalse(gridstore.phrases_hand_edited(measured, stored, False))
        self.assertFalse(gridstore.grid_hand_edited({"grid": None, "phrases": None}, stored))
        # Eigene Abschnitte, andere Schlaege oder nichts zum Vergleichen: von Hand.
        for grid, row in ((measured["grid"], None), ({"segments": None, "beats": beats[1:]}, stored),
                          ({"segments": [{"t": 0, "bpm": 120, "n": 1}], "beats": beats}, stored)):
            self.assertTrue(gridstore.grid_hand_edited({"grid": grid, "phrases": None}, row))

    def test_server_follows_a_new_reading(self):
        conn = db.connect(config.load())
        self.addCleanup(conn.close)
        for table in ("files", "phrases", "dj_track", "rb_snapshot"):
            conn.execute(f"DELETE FROM {table}")
        add_track(conn, self.PATH, duration_s=195.0)
        db.save_dj_track(conn, self.PATH, {"phrases": self.shifted(self.BEFORE)})
        snap = {"grid": None, "phrases": self.BEFORE, "cues": None, "seen": {}, "changed": [], "stamp": "x#r3"}
        fields = server._phrases_follow_reread(conn, self.PATH, snap, {"phrases": self.AFTER})
        self.assertEqual(fields, {"phrases": self.shifted(self.AFTER)})
        self.assertEqual(server._phrases_follow_reread(
            conn, self.PATH, {**snap, "changed": ["phrases"]}, {"phrases": self.AFTER}), {})
        json.dumps(fields)


if __name__ == "__main__":
    unittest.main()
