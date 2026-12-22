"""Auto Cue: Loops je Slot (Pruefung der Belegung, Loop-Ende am Beatgrid, Ausgabe)."""
import unittest

import numpy as np

from app import autocue, rekordbox, server
from app.autocue import placement, slots
from app.autocue.anchors import Anchor, AnchorSet
from app.autocue.lattice import build_lattice, grid_from_beats
from app.autocue.types import BarFeatures, CuePoint

PALETTES = rekordbox.cue_palettes()


def lattice(*sections):
    """Beatgrid aus (Schlaege, BPM)-Abschnitten, erster Schlag bei 0 s."""
    beats, t, n = [], 0.0, 0
    for count, bpm in sections:
        for _ in range(count):
            beats.append([int(round(t * 1000)), n % 4 + 1, bpm])
            t += 60.0 / bpm
            n += 1
    return build_lattice(grid_from_beats(beats), t, enforce=False)


def layout(hot=(), memory=()):
    out = {"hot": [slots.off() for _ in range(8)], "memory": [slots.off() for _ in range(10)]}
    for i, s in hot:
        out["hot"][i] = s
    for i, s in memory:
        out["memory"][i] = s
    return out


def role(name, group="memory", **extra):
    return {"mode": "role", "role": name, "name": name, "color": PALETTES[group][0], **extra}


class SlotValidation(unittest.TestCase):
    def check(self, **kw):
        return slots.validate(layout(**kw), PALETTES)

    def test_layout_without_loops_is_unchanged(self):
        clean = slots.validate(slots.defaults(), PALETTES)
        self.assertEqual(clean, slots.defaults())
        off = self.check(memory=[(0, role("drop1", loop=0, active=True))])["memory"][0]
        self.assertNotIn("loop", off)
        self.assertNotIn("active", off)

    def test_loop_on_hot_and_memory(self):
        out = self.check(hot=[(2, role("drop2", "hot", loop=32))], memory=[(0, role("drop1", loop=16, active=True))])
        self.assertEqual(out["hot"][2]["loop"], 32)
        self.assertEqual((out["memory"][0]["loop"], out["memory"][0]["active"]), (16, True))

    def test_rejected(self):
        auto = {"mode": "rule", "anchor": "drop1", "offset": "auto", "direction": "after", "name": "",
                "color": PALETTES["memory"][0], "loop": 8}
        self.assertEqual(self.check(memory=[(0, auto)])["memory"][0]["loop"], 8)
        for bad in ({"memory": [(0, role("drop1", loop=5))]},
                    {"memory": [(0, role("drop1", loop=True))]},
                    {"hot": [(0, role("drop2", "hot", loop=8, active=True))]},
                    {"memory": [(0, {**auto, "active": True})]},
                    {"memory": [(0, role("drop1", loop=8, active=True)), (1, role("break2", loop=8, active=True))]}):
            with self.assertRaises(ValueError, msg=str(bad)):
                self.check(**bad)


class LoopEnd(unittest.TestCase):
    def test_counts_beats(self):
        lat = lattice((256, 120))
        self.assertAlmostEqual(placement.loop_end(lat, 16.0, 32, 128.0), 32.0, places=2)

    def test_halved_until_it_fits(self):
        lat = lattice((256, 120))                       # 128 s
        self.assertAlmostEqual(placement.loop_end(lat, 120.0, 64, 128.0), 128.0, places=2)   # 64 -> 16
        self.assertAlmostEqual(placement.loop_end(lat, 124.0, 32, 127.0), 126.0, places=2)   # 32 -> 4
        self.assertIsNone(placement.loop_end(lat, 127.0, 32, 128.0))

    def test_follows_tempo_change(self):
        lat = lattice((128, 120), (128, 150))           # Wechsel bei 64 s
        self.assertAlmostEqual(placement.loop_end(lat, 60.0, 16, 999.0), 64.0 + 8 * 0.4, places=2)

    def test_grid_ends_before_the_track(self):
        lat = lattice((256, 120))
        self.assertAlmostEqual(placement.loop_end(lat, 126.0, 16, 140.0), 134.0, places=2)


class BuildCues(unittest.TestCase):
    def build(self, slot_layout, bars, music_end=None):
        lat = lattice((256, 120))
        anchors = AnchorSet()
        for name, bar in bars.items():
            anchors.add(Anchor(name=name, bar=bar, time_sec=lat.time_of_bar(bar), confidence=1.0, reason="Test"))
        res = placement.build_cues(anchors, BarFeatures(np.zeros((lat.n_bars, 0)), [], 22050), lat, min_confidence=0.0,
                                   slots=slots.SlotPlan(slot_layout), music_end=music_end, duration=128.0)
        return [autocue._tracktab_cue(c) for c in res.cues]

    def test_output(self):
        cues = self.build(layout(hot=[(2, role("drop2", "hot", loop=32))],
                                 memory=[(0, role("drop1", loop=16, active=True)), (1, role("break2"))]),
                          {"drop1": 16, "break2": 24, "drop2": 32})
        by = {c["name"]: c for c in cues}
        self.assertAlmostEqual(by["drop2"]["loop_s"] - by["drop2"]["position_s"], 16.0, places=2)
        self.assertAlmostEqual(by["drop1"]["loop_s"] - by["drop1"]["position_s"], 8.0, places=2)
        self.assertTrue(by["drop1"]["active"])
        self.assertNotIn("active", by["drop2"])
        self.assertIsNone(by["break2"]["loop_s"])
        # Der Speicherweg des Servers und Rekordbox' Spalten nehmen genau das an.
        self.assertEqual(len(server._clean_dj_cues(cues)), len(cues))
        self.assertEqual(rekordbox._cue_fields(by["drop1"])["Kind"], rekordbox._MEMORY_LOOP_KIND)

    def test_never_into_the_fade_out(self):
        plan = layout(memory=[(0, role("drop1", loop=64, active=True))])
        cue = self.build(plan, {"drop1": 40}, music_end=50)[0]     # 10 Takte Platz -> 32 Schlaege
        self.assertAlmostEqual(cue["loop_s"] - cue["position_s"], 16.0, places=2)

    def test_cue_and_loop_share_a_spot(self):
        cues = self.build(layout(memory=[(0, role("drop1")), (1, role("break2", loop=16))]),
                          {"drop1": 16, "break2": 16})
        self.assertEqual(sorted(c["loop_s"] is not None for c in cues), [False, True])
        cues = self.build(layout(memory=[(0, role("drop1")), (1, role("break2"))]), {"drop1": 16, "break2": 16})
        self.assertEqual(len(cues), 1)

    def test_active_loop_wins_over_a_normal_one(self):
        cues = self.build(layout(memory=[(0, role("drop1", loop=16)), (1, role("break2", loop=16, active=True))]),
                          {"drop1": 16, "break2": 16})
        self.assertEqual([bool(c.get("active")) for c in cues], [True])

    def test_dropped_loop_is_a_plain_cue(self):
        cue = CuePoint(127.0, 0, "x", "x", role="drop1")
        placement._apply_loops([cue], lattice((256, 120)), {"drop1": (32, True)}, 128.0, placement.PlacementResult())
        self.assertEqual((cue.loop_end, cue.loop_active), (None, False))


if __name__ == "__main__":
    unittest.main()
