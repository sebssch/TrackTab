"""Auto-Cue-Training: keine Stelle ist Pflicht (Lernplan, freies Modell, Modellformat)."""
import io
import json
import os
import tempfile
import unittest
import zipfile
from unittest import mock

import numpy as np

from app import autocue
from app.autocue import learned, package
from app.autocue.anchors import extract_anchors
from app.autocue.structure import StructureModel
from app.autocue.training import base, labels
from app.autocue.types import BarFeatures
from tests.test_autocue import rule
from tests.test_autocue_loops import lattice, layout, role


def hot(slot, position=10.0):
    return {"kind": "hot", "slot": slot, "position_s": position, "name": ""}


def curve(n, *peaks):
    out = np.full(n, 0.001)
    for bar, p in peaks:
        out[bar] = p
    return out


class LearnPlan(unittest.TestCase):
    MEMORY = [(0, role("intro_1")), (1, role("drop1")), (2, role("break2")), (3, role("outro_start"))]

    def plan(self, hot_rows, memory=()):
        return labels.learn_plan(layout(hot=[(i, role(r, "hot")) for i, r in hot_rows], memory=list(memory)))

    def test_default_layout_learns_as_before(self):
        plan = labels.learn_plan(None)
        self.assertEqual((plan["hot"], plan["memory"], plan["lost"], plan["error"]),
                         ({"break1": 1, "drop2": 3}, ["drop1", "break2", "outro_start"], [], ""))
        self.assertEqual(labels.required_slots(plan["hot"]), (3, 1))
        self.assertFalse(labels.is_free(plan["hot"]))
        self.assertFalse(labels.is_free(None))

    def test_no_spot_is_required(self):
        """Hot A Intro, B Break 1, C Drop 1: trainierbar, ohne letzten Drop."""
        plan = self.plan([(0, "intro_1"), (1, "break1"), (2, "drop1")])
        self.assertEqual((plan["hot"], plan["error"]), ({"break1": 2, "drop1": 3}, ""))
        self.assertTrue(labels.is_free(plan["hot"]))
        for only in labels.LABEL_ROLES:
            self.assertEqual(self.plan([(4, only)])["error"], "", only)

    def test_nothing_to_learn(self):
        self.assertTrue(self.plan([(0, "intro_1")], self.MEMORY)["error"])
        self.assertTrue(labels.learn_plan(layout(hot=[(1, rule("drop2", 8))]))["error"])
        with self.assertRaises(ValueError):
            labels.clean_label_slots({})
        self.assertEqual(labels.clean_label_slots({"drop1": "C"}), {"drop1": 3})

    def test_memory_cues_need_their_reference(self):
        """Welcher Memory Cue Drop 1 ist, laesst sich nur ab Break 1 und vor dem letzten Drop sagen."""
        plan = self.plan([(2, "drop2")], self.MEMORY)
        self.assertEqual((plan["memory"], plan["lost"]), (["outro_start"], ["drop1", "break2"]))
        plan = self.plan([(0, "break1")], self.MEMORY)
        self.assertEqual((plan["memory"], plan["lost"]), ([], ["drop1", "break2", "outro_start"]))

    def test_which_tracks_qualify(self):
        both, last, free = {"break1": 1, "drop2": 3}, {"drop2": 3}, {"break1": 2, "drop1": 3}
        for ls, slots, want in ((both, {1, 3}, True), (both, {3}, False), (last, {3}, True), (last, {1}, False),
                                (free, {2}, True), (free, {3}, True), (free, {1}, False)):
            self.assertEqual(labels.usable(slots, True, ls, False), want, (ls, slots))
        items = [{"edit_cues": [hot(2)], "snap_cues": None}, {"edit_cues": None, "snap_cues": [hot(3)]}]
        self.assertEqual((labels.count_role(items, 2), labels.count_role(items, 4)), (1, 0))


class FreeModel(unittest.TestCase):
    def test_order_decides_between_equal_peaks(self):
        """Drop 1 sieht zweimal gleich gut aus: es gilt der Drop zwischen Break 1 und Break 2."""
        curves = {"drop1": curve(80, (8, 0.6), (24, 0.5), (56, 0.6)), "break1": curve(80, (16, 0.9)),
                  "break2": curve(80, (40, 0.9))}
        got = {k: d.bar for k, d in learned.decode_free(curves, 80).items()}
        self.assertEqual(got, {"break1": 16, "drop1": 24, "break2": 40})

    def test_weak_role_drops_out(self):
        got = learned.decode_free({"break1": curve(40), "drop1": curve(40, (16, 0.8))}, 40)
        self.assertEqual(list(got), ["drop1"])
        self.assertEqual(learned.decode_free({}, 40), {})

    def test_outro_stays_before_the_tail(self):
        curves = {"outro_start": curve(80, (70, 0.9), (56, 0.4))}
        self.assertEqual(learned.decode_free(curves, 80)["outro_start"].bar, 70)
        self.assertEqual(learned.decode_free(curves, 80, music_end=72)["outro_start"].bar, 56)
        both = {"drop1": curve(80, (16, 0.8)), **curves}
        self.assertEqual(list(learned.decode_free(both, 80, music_end=2)), ["drop1"])

    def test_brute_force(self):
        rng = np.random.default_rng(5)
        for _ in range(20):
            c = {r: rng.uniform(0.05, 1, 12) for r in ("break1", "drop1", "break2")}
            best = max(((a, b, d) for a in range(12) for b in range(a + 1, 12) for d in range(b + 1, 12)),
                       key=lambda t: c["break1"][t[0]] * c["drop1"][t[1]] * c["break2"][t[2]])
            got = learned.decode_free(c, 12)
            self.assertEqual(tuple(got[r].bar for r in ("break1", "drop1", "break2")), best)

    def anchors(self, sections, **bars):
        lat = lattice((320, 120))
        n = lat.n_bars
        feats = BarFeatures(np.ones((n, 1)), ["rms"], 22050)
        found = {r: learned.Decoded(role=r, bar=b, prob=0.9, margin=0.5, confidence=0.9) for r, b in bars.items()}
        return extract_anchors(StructureModel(sections, np.ones(n), quality=0.5), feats, lat, found, free=True)

    def test_learned_spots_win_over_estimates(self):
        """Die Gliederung kennt nur einen frueheren Drop: er verdraengt den gelernten nicht."""
        from app.autocue.structure import Section
        early = Section("drop", 16, 32)
        got = self.anchors([early], break1=24, drop1=40)
        self.assertEqual({r: got.get(r).bar for r in ("break1", "drop1")}, {"break1": 24, "drop1": 40})
        self.assertIsNone(got.get("drop2"))
        got = self.anchors([early, Section("drop", 56, 72)], drop1=16)
        self.assertEqual((got.get("drop1").bar, got.get("drop2").bar), (16, 56))
        self.assertLess(got.get("drop2").confidence, got.get("drop1").confidence)


class FreeTraining(unittest.TestCase):
    def files(self, folder, slots_per_track):
        rng = np.random.default_rng(1)
        out = []
        for i, hot_bars in enumerate(slots_per_track):
            n = 40
            matrix = rng.normal(size=(n, 2)).astype(np.float32)
            for bar in hot_bars.values():
                matrix[bar:, 0] += 3
            kinds = sorted(hot_bars)
            path = os.path.join(folder, f"{i:03d}.npz")
            np.savez(path, matrix=matrix, names=json.dumps(["rms", "low_rms"]), bar_start_beats=np.arange(n) * 4,
                     bpm=120.0, hot_kinds=np.array(kinds), hot_bars=np.array([hot_bars[k] for k in kinds]),
                     **{k: np.zeros(n, np.float32) for k in learned.EVIDENCE_COLS})
            out.append(path)
        return out

    def test_tracks_may_miss_a_spot(self):
        with tempfile.TemporaryDirectory() as tmp:
            files = self.files(tmp, [{2: 8, 3: 20}, {3: 20}, {2: 8}, {5: 4}])
            ls = {"break1": 2, "drop1": 3}
            tracks, _ = base.load_tracks(files, lambda *_: None, ls, None, ["break1", "drop1"], True)
            self.assertEqual([sorted(t.targets) for t in tracks], [["break1", "drop1"], ["drop1"], ["break1"]])
            strict, _ = base.load_tracks(files, lambda *_: None, ls, None, ["break1", "drop1"])
            self.assertEqual(len(strict), 1)
            self.assertEqual(base.stack(tracks, "break1")[1].sum(), 2)


class ModelFormat(unittest.TestCase):
    def zip_of(self, roles, files):
        bar = {"feature_version": learned.FEATURE_VERSION, **({"roles": roles} if roles else {})}
        meta = {"bar": bar, "chain": {"feature_version": learned.CHAIN_FEATURE_VERSION}}
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("features.json", json.dumps(meta))
            zf.writestr("calibration.json", "{}")
            zf.writestr("manifest.json", json.dumps({"trained_at": "2026-12-23"}))
            tree = io.BytesIO()
            np.savez(tree, n_features=np.array(1))
            for name in files:
                zf.writestr(name, tree.getvalue())
        return buf.getvalue()

    def test_import_wants_the_models_it_was_trained_with(self):
        with mock.patch("app.autocue.trees.raw_score"):
            package.check(self.zip_of(["break1", "drop1"], ["break1.npz", "drop1.npz"]))
            package.check(self.zip_of(None, ["break1.npz", "drop2.npz"]))
        for roles, files in ((None, ["break1.npz"]), (["break1", "drop1"], ["break1.npz"]), (["drop2"], [])):
            with self.assertRaisesRegex(package.PackageError, "fehlt"):
                package.check(self.zip_of(roles, files))

    def test_complete(self):
        with tempfile.TemporaryDirectory() as tmp:
            def put(name, text="{}"):
                with open(os.path.join(tmp, name), "w") as fh:
                    fh.write(text)
            put("calibration.json")
            put("features.json", json.dumps({"bar": {"roles": ["drop1"]}}))
            self.assertFalse(autocue.complete(tmp))
            put("drop1.npz")
            self.assertTrue(autocue.complete(tmp))
            put("features.json", json.dumps({"bar": {}}))        # aelteres Modell: beide Pflicht
            self.assertFalse(autocue.complete(tmp))
            put("drop2.npz"), put("break1.npz")
            self.assertTrue(autocue.complete(tmp))


if __name__ == "__main__":
    unittest.main()
