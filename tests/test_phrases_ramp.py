"""Phrasen und Rampen: Ausrichten, Sperre und Neumessung nach einem Tempowechsel."""
import threading
import unittest
from unittest import mock

from app import config, db, gridstore, server
from tests.test_store import add_track


def ramp_grid(ramp_beats=32, n_ramp=1):
    """100 BPM, Rampe ab 19,2 s, danach 128 BPM -> (beats [[ms, Nummer]], segments)."""
    beats, t, num = [], 0.0, 1

    def add(count, bpm):
        nonlocal t, num
        for k in range(count):
            beats.append([round(t * 1000), num])
            t += 60 / bpm(k)
            num = num % 4 + 1
    add(32, lambda k: 100)
    start = t
    add(ramp_beats, lambda k: 100 + 28 * (k + 0.5) / ramp_beats)
    end = t
    add(128, lambda k: 128)
    return beats, [{"t": 0.0, "bpm": 100.0, "n": 1}, {"t": round(start, 4), "bpm": 100.0, "n": 1, "ramp": {"beats": ramp_beats}},
                   {"t": round(end, 4), "bpm": 128.0, "n": 1}]


def phrases(*starts, end=90.0):
    kinds = ["intro", "up", "chorus", "down", "up", "outro"]
    return [{"start": a, "end": b, "kind": kinds[i], "num": 1} for i, (a, b) in enumerate(zip(starts, [*starts[1:], end]))]


class AtRamps(unittest.TestCase):
    def starts(self, found):
        self.assertTrue(all(a["end"] == b["start"] for a, b in zip(found, found[1:])), found)
        return [p["start"] for p in found]

    def test_ramp_is_one_phrase(self):
        beats, segs = ramp_grid()
        at = [b[0] / 1000 for b in beats]
        a, b = at[32], at[64]
        # Beide Raender einen Takt daneben, dazu eine Grenze mitten in der Rampe.
        got = gridstore.phrases_at_ramps(phrases(0.0, at[28], at[48], at[68], at[96]), beats, segs)
        self.assertEqual(self.starts(got), [0.0, a, b, at[96]])
        # Nichts in der Naehe: die Raender kommen dazu, die Art bleibt.
        got = gridstore.phrases_at_ramps(phrases(0.0, at[8], at[96]), beats, segs)
        self.assertEqual(self.starts(got), [0.0, at[8], a, b, at[96]])
        self.assertEqual([p["kind"] for p in got], ["intro", "up", "up", "up", "chorus"])
        self.assertEqual(gridstore.phrases_at_ramps(got, beats, segs), got)

    def test_short_long_and_missing_ramps(self):
        beats, segs = ramp_grid(8)
        items = phrases(0.0, beats[44][0] / 1000)
        self.assertEqual(gridstore.phrases_at_ramps(items, beats, segs), items)
        self.assertEqual(gridstore.phrases_at_ramps(items, beats, []), items)
        self.assertEqual(gridstore.phrases_at_ramps([], beats, segs), [])
        beats, segs = ramp_grid(96)
        at = [b[0] / 1000 for b in beats]
        self.assertEqual(self.starts(gridstore.phrases_at_ramps(phrases(0.0, at[80]), beats, segs)),
                         [0.0, at[32], at[80], at[128]])


class Measure(unittest.TestCase):
    PATH = "/rampe.mp3"

    def setUp(self):
        self.cfg = config.load()
        self.conn = db.connect(self.cfg)
        self.addCleanup(self.conn.close)
        for table in ("files", "phrases", "dj_track", "rb_snapshot"):
            self.conn.execute(f"DELETE FROM {table}")
        add_track(self.conn, self.PATH, duration_s=90.0)
        self.beats, self.segs = ramp_grid()
        self.handler = server._Handler.__new__(server._Handler)
        self.handler.lock = threading.Lock()
        for target, name, value in ((server.rekordbox_mod, "track_state", {"grid": None, "phrases": None, "cues": None}), (server.djhistory, "write", None)):
            p = mock.patch.object(target, name, return_value=value)
            p.start()
            self.addCleanup(p.stop)

    def result(self, items, changes=(), beats=()):
        return {"mode": "auto", "used": "flex", "bpm": 128.0, "confidence": 1.0, "first_beat": 0.0, "downbeat": 0.0,
                "changes": list(changes), "phrases": items, "mood": 0, "uncertain": True, "version": "1", "beats": list(beats)}

    def run_measure(self, what, found, meanwhile=lambda: None):
        def measured(*_args):
            meanwhile()
            return found
        track = {"grid": {"beats": self.beats, "segments": self.segs}, "phrases": {"items": phrases(0.0, 40.0)}}
        with mock.patch.object(server._Handler, "_dj_track_payload", return_value=track), \
                mock.patch.object(server.phrases_mod, "analyse", side_effect=measured), \
                mock.patch.object(server.phrases_mod, "analyse_on_grid", side_effect=measured):
            return self.handler._measure_phrases(self.PATH, self.cfg, what, True)

    def saved(self):
        return db.get_dj_track(self.conn, self.PATH)["phrases"]

    def test_moved_phrases_stay_unlocked_and_are_measured_again(self):
        grid = {"segments": self.segs, "beats": self.beats}
        db.save_dj_track(self.conn, self.PATH, {"grid": grid, "phrases": phrases(0.0, 40.0)}, keep_lock=("phrases",))
        self.assertEqual(db.dj_locks(self.conn, self.PATH), {"grid": True, "phrases": False})
        at = [b[0] / 1000 for b in self.beats]
        self.assertEqual(self.run_measure("phrases", self.result(phrases(0.0, at[36], at[96])))["status"], "done")
        self.assertEqual([p["start"] for p in self.saved()], [0.0, at[32], at[64], at[96]])
        self.assertEqual(gridstore.own_inputs(self.conn, self.PATH)["phrases_origin"], "tracktab")

    def test_moved_phrases_keep_an_existing_lock(self):
        db.save_dj_track(self.conn, self.PATH, {"phrases": phrases(0.0, 40.0)})
        db.save_dj_track(self.conn, self.PATH, {"phrases": phrases(0.0, 41.0)}, keep_lock=("phrases",))
        self.assertTrue(db.dj_locks(self.conn, self.PATH)["phrases"])

    def test_edit_during_the_measurement_wins(self):
        own = phrases(0.0, 50.0)
        out = self.run_measure("phrases", self.result(phrases(0.0, 30.0)),
                               lambda: db.save_dj_track(self.conn, self.PATH, {"phrases": own}))
        self.assertEqual((out["status"], self.saved()), ("locked", own))

    def test_new_grid_with_tempo_changes_brings_its_phrases(self):
        new = phrases(0.0, 30.0)
        self.run_measure("grid", self.result(new, [[19.2, 128.0]], self.beats))
        self.assertEqual(self.saved(), new)
        # Ein Tempo: die vorhandenen Phrasen wandern wie bisher mit. Gesperrte immer.
        self.run_measure("grid", self.result(new, [], self.beats))
        self.assertAlmostEqual(self.saved()[1]["start"], 40.0, delta=0.3)
        db.set_dj_locks(self.conn, self.PATH, {"phrases": True})
        self.run_measure("grid", self.result(new, [[19.2, 128.0]], self.beats))
        self.assertAlmostEqual(self.saved()[1]["start"], 40.0, delta=0.3)


if __name__ == "__main__":
    unittest.main()
