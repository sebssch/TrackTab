"""Auto Cue: was gesetzt wird, was wegfaellt (Hinweise), und Vorschlaege statt Ueberschreiben."""
import http.client
import json
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest import mock

import numpy as np

from app import access, audit_log, autocue, config, db, djhistory, server
from app.autocue import learned, placement, runlog, slots
from app.autocue.anchors import Anchor, AnchorSet, extract_anchors
from app.autocue.structure import StructureModel
from app.autocue.types import BarFeatures
from tests import make_audio
from tests.test_autocue_loops import PALETTES, lattice, layout, role
from tests.test_store import add_track

BEATS = [[i * 500, i % 4 + 1] for i in range(256)]
HOT, MEMORY = PALETTES["hot"][0], PALETTES["memory"][0]


def rule(anchor, offset, direction="before", group="hot", **extra):
    return {"mode": "rule", "anchor": anchor, "offset": offset, "direction": direction, "name": f"{direction} {anchor}",
            "color": PALETTES[group][0], **extra}


class Placement(unittest.TestCase):
    def build(self, slot_layout, anchors, music_end=None):
        lat = lattice((256, 120))
        found = AnchorSet()
        for name, (bar, conf) in anchors.items():
            found.add(Anchor(name=name, bar=bar, time_sec=lat.time_of_bar(bar), confidence=conf, reason="Test"))
        return placement.build_cues(found, None, lat, min_confidence=autocue.min_confidence({}),
                                    slots=slots.SlotPlan(slot_layout), music_end=music_end, duration=128.0)

    def codes(self, res):
        return sorted((n["code"], n["slot"]) for n in res.notes)

    def test_rule_follows_its_anchor(self):
        """Hot B (32 Schlaege vor Drop 2) steht genau dann, wenn Hot C steht."""
        plan = layout(hot=[(1, rule("drop2", 8)), (2, role("drop2", "hot"))])
        for conf, kinds in ((0.9, [2, 3]), (0.19, [2, 3]), (0.17, [])):
            with self.subTest(conf):
                res = self.build(plan, {"drop2": (40, conf)})
                self.assertEqual([c.kind for c in res.cues], kinds)
        self.assertEqual(self.codes(res), [("weak", 2), ("weak", 3)])
        res = self.build(plan, {"drop2": (4, 0.9)})
        self.assertEqual(([c.kind for c in res.cues], self.codes(res)), ([3], [("outside", 2)]))

    def test_two_hot_cues_on_one_spot(self):
        plan = layout(hot=[(1, rule("drop2", 8)), (2, role("drop2", "hot")), (3, role("break2", "hot"))])
        res = self.build(plan, {"break2": (32, 0.9), "drop2": (40, 0.9)})
        self.assertEqual((sorted(c.kind for c in res.cues), res.notes), ([2, 3, 4], []))

    def test_only_the_intro_is_no_result(self):
        plan = layout(hot=[(2, role("drop2", "hot"))], memory=[(0, role("intro_1"))])
        res = self.build(plan, {"intro_1": (0, 1.0)})
        self.assertEqual((res.cues, self.codes(res)), ([], [("missing", 3), ("only_intro", None)]))
        # Wer nur das Intro belegt, will genau das.
        self.assertEqual(len(self.build(layout(memory=[(0, role("intro_1"))]), {"intro_1": (0, 1.0)}).cues), 1)

    def test_notes(self):
        plan = layout(memory=[(0, role("drop1")), (1, role("break2")), (2, role("outro_start", loop=64))])
        res = self.build(plan, {"drop1": (16, 0.9), "break2": (16, 0.9), "outro_start": (54, 0.9)})
        by = {n["code"]: n for n in res.notes}
        self.assertEqual(sorted(by), ["loop_short", "same_spot"])
        self.assertEqual((by["same_spot"]["name"], by["same_spot"]["other"]), ("break2", "drop1"))
        self.assertEqual((by["loop_short"]["wanted"], by["loop_short"]["beats"]), (64, 32))
        res = self.build(plan, {"drop1": (16, 0.9), "break2": (24, 0.9), "outro_start": (54, 0.9)}, music_end=50)
        self.assertEqual(self.codes(res), [("tail", None)])

    def test_checks(self):
        plan = layout(hot=[(0, role("break1", "hot")), (2, role("drop2", "hot"))],
                      memory=[(0, role("intro_1")), (1, role("drop1")), (2, role("break2"))])
        res = self.build(plan, {"intro_1": (0, 1.0), "break1": (8, 0.2), "drop1": (16, 0.4), "drop2": (40, 0.9)})
        self.assertEqual([(c["role"], c["level"]) for c in res.checks],
                         [("break1", "weak"), ("drop1", "unsure"), ("drop2", "ok"), ("break2", "missing")])

    # --- Automatische Memory Cues ---

    def wide(self, **anchors):
        """Takte der automatischen Cues und Hinweise; anchors ergaenzt oder ersetzt Anker."""
        base = {"intro_1": (0, 1.0), "break2": (32, 0.9), "drop2": (40, 0.9), "outro_start": (48, 0.9), **anchors}
        plan = layout(memory=[(0, rule("intro_1", "auto", "after", "memory")),
                              (1, rule("drop1", "auto", "after", "memory")),
                              (2, rule("break2", "auto", "before", "memory")),
                              (3, rule("outro_start", "auto", "after", "memory"))])
        res = self.build(plan, base, music_end=60)
        return [round(c.time_sec / 2) for c in res.cues], self.codes(res)

    def test_weak_anchor_does_not_empty_the_front(self):
        """Break 1 und Drop 1 unsicher: der Teil vor Break 2 wird trotzdem gefuellt."""
        bars, notes = self.wide(break1=(16, 0.1), drop1=(24, 0.0))
        self.assertEqual((bars, notes), ([8, 16, 24], [("weak", None)]))
        # Nicht erkannt statt unsicher: dasselbe Ergebnis.
        self.assertEqual(self.wide(), ([8, 16, 24], [("zone", None)]))

    def test_safe_anchors_keep_their_zones(self):
        """Auf dem Anker selbst liegt kein automatischer Cue, und Break 1 bis Drop 1 will hier niemand."""
        bars, notes = self.wide(break1=(16, 0.9), drop1=(24, 0.9))
        self.assertEqual((bars, notes), ([8], []))

    def test_auto_zones_follow_their_own_setting(self):
        """Welcher Anker eine Zone begrenzt, sagt die Schwelle "Uebrige Cues" (0,25)."""
        self.assertEqual(self.wide(break1=(16, 0.26))[0], [8, 24])
        self.assertEqual(self.wide(break1=(16, 0.24))[0], [8, 16, 24])

    def zone_cues(self, free, change=(), phrases=(), start=0):
        """Automatische Cues einer Zone von 32 Takten ab start; change = Takte, an denen der Bass wechselt."""
        lat, found = lattice((512, 120)), AnchorSet()
        for name, bar in (("intro_1", start), ("break1", start + 32)):
            found.add(Anchor(name=name, bar=bar, time_sec=lat.time_of_bar(bar), confidence=1.0, reason="Test"))
        level = np.zeros(lat.n_bars)
        for bar in change:
            level[bar:] = 1.0 - level[bar:]
        features = BarFeatures(np.stack([level, level], axis=1), ["sub_rms", "bass_rms"], 22050)
        res = placement.build_cues(found, features, lat, max_memory_cues=free, phrase_bars=phrases,
                                   slots=slots.SlotPlan(layout(memory=[(0, rule("intro_1", "auto", "after", "memory"))])),
                                   min_confidence=autocue.min_confidence({}))
        return [round(c.time_sec / 2) - start for c in res.cues]

    def test_few_free_cues_take_the_change(self):
        """Der Bass setzt bei 24 ein: dort steht der Cue, nicht stumpf in der Mitte bei 16."""
        self.assertEqual(self.zone_cues(1, change=[24]), [24])
        self.assertEqual(self.zone_cues(1, change=[8]), [8])
        self.assertEqual(self.zone_cues(2, change=[8, 24]), [8, 24])
        # Neben dem 32er-Raster entsteht nie ein Cue.
        self.assertEqual(self.zone_cues(3, change=[13]), [8, 16, 24])

    def test_without_a_change_the_middle(self):
        """Nichts aendert sich: Mitte statt vorn auffuellen, ein Phrasenanfang entscheidet mit."""
        self.assertEqual(self.zone_cues(1), [16])
        self.assertEqual(self.zone_cues(2, phrases=[24]), [16, 24])
        self.assertEqual(self.zone_cues(3), [8, 16, 24])

    def test_free_cues_are_shared_between_zones(self):
        """Zwei gleich schwere Zonen mit je drei Punkten, vier Plaetze: je zwei, keine bleibt leer."""
        plan = layout(memory=[(0, rule("drop1", "auto", "after", "memory")),
                              (1, rule("drop2", "auto", "after", "memory"))])
        lat, found = lattice((512, 120)), AnchorSet()
        for name, bar in (("drop1", 0), ("break2", 32), ("drop2", 40), ("outro_start", 72)):
            found.add(Anchor(name=name, bar=bar, time_sec=lat.time_of_bar(bar), confidence=1.0, reason="Test"))
        res = placement.build_cues(found, None, lat, max_memory_cues=4, slots=slots.SlotPlan(plan),
                                   min_confidence=autocue.min_confidence({}))
        bars = [round(c.time_sec / 2) for c in res.cues]
        self.assertEqual((len(bars), sum(b < 32 for b in bars)), (4, 2))

    def end_cues(self, free, outro, music_end, change=()):
        """Automatische Cues nach dem Outro in einem Track von 128 Takten."""
        lat, found = lattice((512, 120)), AnchorSet()
        if outro is not None:
            found.add(Anchor(name="outro_start", bar=outro, time_sec=lat.time_of_bar(outro), confidence=1.0, reason="Test"))
        level = np.zeros(lat.n_bars)
        for bar in change:
            level[bar:] = 1.0 - level[bar:]
        res = placement.build_cues(found, BarFeatures(np.stack([level, level], axis=1), ["sub_rms", "bass_rms"], 22050), lat,
                                   max_memory_cues=free, music_end=music_end, min_confidence=autocue.min_confidence({}),
                                   slots=slots.SlotPlan(layout(memory=[(0, rule("outro_start", "auto", "after", "memory"))])))
        return [round(c.time_sec / 2) for c in res.cues], self.codes(res)

    def test_last_32_beats_stay_free(self):
        """Der Track endet fuer die Verteilung 32 Schlaege vor Schluss, ob der Ausklang erkannt ist oder
        nicht. Der Abbruch am Ende (Wechsel bei 127) zieht keinen Cue an."""
        self.assertEqual(self.end_cues(10, 86, 127, [127]), ([94, 102, 110, 118], []))
        self.assertEqual(self.end_cues(10, 88, None), ([96, 104, 112], []))
        self.assertEqual(self.end_cues(10, 88, 120), ([96, 104], []))

    def test_room_before_the_end_is_shared(self):
        """Ein Platz: Mitte zwischen Outro und dem Punkt 32 Schlaege vor Schluss, nicht hinten."""
        self.assertEqual(self.end_cues(1, 88, None, [127])[0], [104])
        self.assertEqual(self.end_cues(1, 88, None, [112])[0], [112])

    def test_short_rest_stays_empty(self):
        for outro in (112, 120, 124):
            with self.subTest(outro):
                self.assertEqual(self.end_cues(10, outro, None), ([], []))

    def test_auto_does_not_fill_an_unknown_track(self):
        """Nur das Intro sicher: "nach Intro" laeuft nicht bis zum Trackende."""
        self.assertEqual(self.wide(break2=(32, 0.1), drop2=(40, 0.1), outro_start=(48, 0.1))[0], [])


class LaterDrops(unittest.TestCase):
    """Drops nach Drop 2 (Takt 16) und das Outro dahinter."""

    @staticmethod
    def level(*parts):
        return np.concatenate([np.full(n, v, dtype=float) for n, v in parts])

    def test_found_after_a_real_break(self):
        rms = self.level((16, 0.4), (16, 1.0), (8, 0.2), (16, 0.95), (4, 0.0))
        self.assertEqual(learned.later_drops(rms, 60, 16, 56), [40])
        self.assertEqual(learned.outro_after(rms, 60, 16, 40, 56), 48)

    def test_every_return_counts(self):
        rms = self.level((16, 0.4), (16, 1.0), (8, 0.1), (15, 1.0), (3, 0.1), (16, 1.0))
        self.assertEqual(learned.later_drops(rms, len(rms), 16), [40, 58])

    def test_no_drop(self):
        for name, tail in (("ein leiser Takt", ((1, 0.1), (24, 1.0))), ("bleibt leiser", ((8, 0.2), (16, 0.6))),
                           ("zu kurz", ((8, 0.2), (6, 1.0), (8, 0.0))), ("nur Ausklang", ((16, 0.1),))):
            with self.subTest(name):
                rms = self.level((16, 0.4), (16, 1.0), *tail)
                self.assertEqual(learned.later_drops(rms, len(rms), 16), [])

    def test_short_rest_and_no_room_for_the_outro(self):
        rms = np.ones(64)
        self.assertEqual(learned.outro_after(rms, 64, 16, 40, 54), 48)     # 6 Takte Rest
        self.assertIsNone(learned.outro_after(rms, 64, 16, 40, 50))

    def test_outro_behind_the_later_drop(self):
        """Das Outro der Regel (16 Takte nach Drop 2) laege vor dem weiteren Drop."""
        rms = self.level((16, 0.4), (16, 1.0), (8, 0.2), (16, 0.95), (8, 0.0))
        lat = lattice((64 * 4, 120))
        feats = BarFeatures(rms[:, None], ["rms"], 22050)
        drop2 = learned.Decoded(role="drop2", bar=16, prob=0.9, margin=0.5, confidence=0.9)
        found = extract_anchors(StructureModel([], rms, quality=0.5), feats, lat, {"drop2": drop2}, 56)
        self.assertEqual(found.get("outro_start").bar, 48)
        self.assertIsNone(found.get("drop3"))


class SlotChoices(unittest.TestCase):
    def test_old_spots_become_the_same_rule(self):
        color = PALETTES["hot"][0]
        for old, want in (
                (role("setup", "hot", loop=16), {**rule("drop2", 8), "name": "setup", "loop": 16}),
                (rule("setup", 32), rule("drop2", 40)), (rule("setup", 4, "after"), rule("drop2", 4)),
                (rule("pre_drop1", 0, "after"), rule("drop1", 8)), (rule("pre_drop1", 8, "after"), rule("drop1", 0)),
                (rule("setup", 64, "after"), rule("drop2", 56, "after")),
                (rule("first_beat", 16, "after"), rule("intro_1", 16, "after")),
                (rule("build2", 0), rule("drop2", 8)), (rule("build1", 8, "after"), rule("drop1", 0)),
                (rule("beat_in", 8), rule("beat_in", 8))):
            with self.subTest(old):
                new = slots.upgrade(layout(hot=[(1, {**old, "color": color})]))
                self.assertEqual(new["hot"][1], {**want, "color": color, "name": old["name"]})
                self.assertEqual(slots.validate(new, PALETTES), new)
        auto = [(0, rule("setup", "auto", "after", "memory")), (1, rule("first_beat", "auto", "after", "memory"))]
        self.assertEqual(slots.upgrade(layout(memory=auto))["memory"][:2],
                         [slots.off(), {**auto[1][1], "anchor": "intro_1"}])
        self.assertEqual(slots.upgrade(slots.defaults()), slots.defaults())

    def test_every_converted_offset_is_valid(self):
        for offset in slots.OFFSETS + (64, 128):
            for direction in slots.DIRECTIONS:
                new = slots.upgrade(layout(hot=[(1, rule("setup", offset, direction))]))
                self.assertEqual(slots.validate(new, PALETTES), new)

    def test_broken_offset_does_not_stop_the_start(self):
        """upgrade() laeuft in config.load(): ein verschriebener Wert schaltet nur seine Zeile ab."""
        good = rule("drop2", 8)
        for offset in ("abc", [8], {"a": 1}, float("inf"), float("nan")):
            with self.subTest(offset):
                new = slots.upgrade(layout(hot=[(1, rule("setup", offset)), (2, good)]))
                self.assertEqual(new["hot"][1:3], [slots.off(), good])
        odd = layout(hot=[(1, {**good, "anchor": ["setup"]})])
        self.assertEqual(slots.upgrade(odd), odd)

    def test_long_offsets_only_in_old_layouts(self):
        self.assertEqual(max(slots.OFFSETS) * 4, 128)
        old = layout(memory=[(0, rule("drop2", 64, "after", "memory"))])
        self.assertEqual(slots.validate(old, PALETTES), old)


def cue(slot, pos, name="x"):
    return {"kind": "hot", "slot": slot, "name": name, "position_s": pos, "loop_s": None, "color": HOT}


class SameCues(unittest.TestCase):
    def cue(self, pos, loop=None, **extra):
        return {"kind": "memory", "slot": None, "name": "", "position_s": pos, "loop_s": loop, "color": [1, 2, 3], **extra}

    def test_cue_and_loop_on_one_spot(self):
        cue, loop = self.cue(10.0004), self.cue(10.0, 18.0)
        self.assertTrue(server._same_cues([cue, loop], [self.cue(10.0, 18.0), self.cue(10.0)]))
        self.assertTrue(server._same_cues([cue, loop], [self.cue(10.0), self.cue(10.0, 18.0)]))

    def test_differences(self):
        a = [self.cue(10.0), self.cue(20.0, 28.0)]
        self.assertFalse(server._same_cues(a, a[:1]))
        self.assertFalse(server._same_cues([a[0], a[0]], a))
        self.assertFalse(server._same_cues(a, [self.cue(10.0), self.cue(20.0, 28.0, active=True)]))
        self.assertFalse(server._same_cues(a, [self.cue(10.02), self.cue(20.0, 28.0)]))


class Proposals(unittest.TestCase):
    RESULT = [cue(3, 80.0, "C"), {"kind": "memory", "slot": None, "name": "Drop 1", "position_s": 32.0,
                                  "loop_s": None, "color": MEMORY}]

    @classmethod
    def setUpClass(cls):
        report = server.cfgmod.resolve("data/tracktab.html")
        report.parent.mkdir(parents=True, exist_ok=True)
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), type("H", (server._Handler,), {"report_path": report}))
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.path = str(make_audio("library/autocue.mp3"))

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def setUp(self):
        self.conn = db.connect(config.load())
        self.addCleanup(self.conn.close)
        for table in ("files", "phrases", "dj_track", "rb_snapshot", "autocue_log", "autocue_proposal", "rekordbox"):
            self.conn.execute(f"DELETE FROM {table}")
        add_track(self.conn, self.path, duration_s=128.0)
        self.grid(BEATS)
        self.rb_cues = []
        state = lambda path: {"available": True, "present": bool(self.rb_cues), "analysed": False,
                              "grid": [], "phrases": [], "cues": self.rb_cues}
        self.result = {"status": "done", "cues": self.RESULT, "anchors": [], "checks": [], "notes": [],
                       "reasons": [], "quality": 1.0}
        for target, name, value in ((server.rekordbox_mod, "track_state", state),
                                    (server.autocue_mod, "available", lambda *a: True),
                                    (server.autocue_mod, "analyse", lambda *a, **k: self.result),
                                    (server.gridstore, "seed_from_rekordbox", lambda *a, **k: []),
                                    (server.gridstore, "rekordbox_lead", lambda path: 0.0)):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

    def grid(self, beats):
        db.save_phrases(self.conn, self.path, {
            "mode": "auto", "used": "normal", "bpm": 120.0, "confidence": 1.0, "first_beat": 0.0, "downbeat": 0,
            "changes": [], "phrases": [], "mood": "", "uncertain": False, "version": "1", "beats": beats})

    def call(self, path, body=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        own = f"127.0.0.1:{self.port}"
        c.request("POST" if body is not None else "GET", path, body=json.dumps(body) if body is not None else None,
                  headers={"Host": own, "Origin": f"http://{own}", "Cookie": access.cookie_header(self.port).split(";")[0]})
        r = c.getresponse()
        out = json.loads(r.read())
        c.close()
        self.assertEqual(r.status, 200, out)
        return out

    def autocue(self, apply=True):
        return self.call("/api/autocue", {"path": self.path, "apply": apply})

    def discard(self):
        self.call("/api/autocue/discard", {"path": self.path})

    def accept(self, cues):
        self.call("/api/dj-track", {"path": self.path, "cues": cues, "autocue": cues})

    def proposals(self):
        return self.call("/api/autocue/proposals")["proposals"]

    def positions(self):
        return sorted(c["position_s"] for c in db.get_dj_track(self.conn, self.path)["cues"] or [])

    def logged(self):
        return sorted(c["position_s"] for c in db.autocue_log_map(self.conn).get(self.path, []))

    def own_cues(self, *cues):
        db.save_dj_track(self.conn, self.path, {"cues": server._clean_dj_cues(list(cues))})

    def test_track_without_cues(self):
        self.assertTrue(self.autocue()["saved"])
        self.assertEqual((self.positions(), self.logged(), self.proposals()), ([32.0, 80.0], [32.0, 80.0], []))
        self.assertTrue(self.autocue()["unchanged"])
        self.assertEqual(self.proposals(), [])

    def test_existing_cues_stay_until_applied(self):
        self.own_cues(cue(3, 60.0))
        self.assertTrue(self.autocue()["proposed"])
        self.assertEqual((self.positions(), self.logged()), ([60.0], []))
        self.assertEqual([(p["path"], p["hot"], p["memory"]) for p in self.proposals()], [(self.path, 1, 1)])
        self.accept(self.call(f"/api/dj-track?path={self.path}")["autocue"]["cues"])
        self.assertEqual((self.positions(), self.logged(), self.proposals()), ([32.0, 80.0], [32.0, 80.0], []))

    def test_cues_in_rekordbox_count_as_existing(self):
        self.rb_cues = [cue(1, 10.0)]
        self.assertTrue(self.autocue()["proposed"])
        self.assertIsNone(db.get_dj_track(self.conn, self.path)["cues"])
        # In der Sammlung, aber Rekordbox gerade nicht lesbar: lieber ein Vorschlag.
        self.conn.execute("DELETE FROM autocue_proposal")
        self.conn.execute("INSERT INTO rekordbox (path, ts) VALUES (?, 1)", (self.path,))
        self.conn.commit()
        gone = {"available": False, "present": False, "analysed": False, "grid": [], "phrases": [], "cues": []}
        with mock.patch.object(server.rekordbox_mod, "track_state", lambda path: gone):
            self.assertTrue(self.autocue()["proposed"])

    def test_discard(self):
        self.own_cues(cue(3, 60.0))
        self.autocue()
        self.discard()
        self.assertEqual((self.positions(), self.logged(), self.proposals()), ([60.0], [], []))

    def test_new_grid_makes_it_stale(self):
        self.own_cues(cue(3, 60.0))
        self.autocue()
        self.grid([[ms + 100, n] for ms, n in BEATS])
        self.assertEqual(self.call(f"/api/dj-track?path={self.path}")["autocue"], {"stale": True})
        self.discard()                     # macht der Editor in diesem Fall von selbst
        self.assertEqual((self.positions(), self.proposals()), ([60.0], []))

    def test_nothing_found_drops_an_old_proposal(self):
        self.own_cues(cue(3, 60.0))
        self.autocue()
        self.result = {**self.result, "status": "none", "cues": []}
        self.autocue()
        self.assertEqual((self.positions(), self.proposals()), ([60.0], []))

    def test_cue_set_during_the_run_survives(self):
        """Der Nutzer setzt im Editor einen Cue, waehrend die Sammelaktion schon speichern will."""
        real = server._Handler._autocue_log_new

        def meanwhile(handler, *args):
            conn = db.connect(config.load())       # laeuft im Thread des Servers
            db.save_dj_track(conn, self.path, {"cues": server._clean_dj_cues([cue(3, 60.0)])})
            conn.close()
            return real(handler, *args)

        with mock.patch.object(server._Handler, "_autocue_log_new", meanwhile):
            out = self.autocue()
        self.assertEqual((out.get("saved"), out["proposed"]), (None, True))
        self.assertEqual((self.positions(), self.logged(), len(self.proposals())), ([60.0], [], 1))

    def test_run_in_the_editor_replaces_the_old_proposal(self):
        self.own_cues(cue(3, 60.0))
        self.autocue(apply=False)
        self.assertEqual(self.proposals(), [])          # ohne offenen Vorschlag entsteht keiner
        self.autocue()
        self.result = {**self.result, "cues": [cue(3, 90.0, "C")]}
        self.autocue(apply=False)
        stored = self.call(f"/api/dj-track?path={self.path}")["autocue"]["cues"]
        self.assertEqual([c["position_s"] for c in stored], [90.0])
        for result in ({"cues": [cue(3, 60.0)]}, {"status": "none", "cues": []}, {"status": "badgrid", "cues": []}):
            with self.subTest(result.get("status", "unchanged")):
                self.result = {**self.result, "status": "done", "cues": self.RESULT}
                self.autocue()
                self.assertEqual(len(self.proposals()), 1)
                self.result = {**self.result, **result}
                self.autocue(apply=False)
                self.assertEqual((self.positions(), self.proposals()), ([60.0], []))

    def test_preview_in_the_editor(self):
        """Ohne apply bleibt keine Spur; uebernommen wird ueber /api/dj-track."""
        self.own_cues(cue(3, 60.0))
        self.autocue()
        self.assertEqual(len(self.call(f"/api/dj-track?path={self.path}")["autocue"]["cues"]), 2)
        data = self.autocue(apply=False)
        self.assertEqual((self.positions(), self.logged(), len(self.proposals())), ([60.0], [], 1))
        # Nach Rueckgaengig stehen die alten Cues da: nichts protokollieren, Vorschlag bleibt.
        self.call("/api/dj-track", {"path": self.path, "cues": [cue(3, 60.0)], "autocue": data["cues"]})
        self.assertEqual((self.logged(), len(self.proposals())), ([], 1))
        self.call("/api/dj-track", {"path": self.path, "cues": data["cues"], "autocue": data["cues"]})
        self.assertEqual((self.positions(), self.logged(), self.proposals()), ([32.0, 80.0], [32.0, 80.0], []))

    def test_every_run_lands_in_the_run_log(self):
        """Sicherheit und Gruende zeigt die Vorschau nicht, sie stehen in logs/autocue.log."""
        target = audit_log.log_dir() / runlog.NAME
        target.unlink(missing_ok=True)
        self.result = {**self.result, "checks": [{"role": "break1", "confidence": 0.28, "limit": 0.3, "level": "weak"}],
                       "notes": [{"code": "weak", "role": "break1", "slot": 1, "name": "A"}]}
        self.own_cues(cue(3, 60.0))
        self.autocue(apply=False)
        self.autocue()
        self.accept(self.RESULT)
        self.autocue()
        self.result = {**self.result, "status": "none", "cues": []}
        self.autocue()
        runs = [json.loads(line) for line in target.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([r["outcome"] for r in runs], ["preview", "proposed", "unchanged", "none"])
        self.assertEqual((runs[0]["path"], runs[0]["cues"], runs[0]["checks"], runs[0]["notes"]),
                         (self.path, 2, self.result["checks"], self.result["notes"]))

    def test_history_tells_applied_from_edited(self):
        """Der Editor schickt die Auto-Cues bei jedem Speichern mit; "uebernommen" ist nur das erste."""
        (audit_log.log_dir() / djhistory.NAME).unlink(missing_ok=True)
        (audit_log.log_dir() / runlog.NAME).unlink(missing_ok=True)
        self.own_cues(cue(3, 60.0))
        cues = self.autocue(apply=False)["cues"]
        body = {"path": self.path, "autocue": cues}
        self.call("/api/dj-track", {**body, "cues": cues, "autocue_applied": True})
        self.call("/api/dj-track", {**body, "cues": cues})                 # nichts geaendert
        self.call("/api/dj-track", {**body, "cues": cues[:1]})
        self.call("/api/dj-track", {"path": self.path, "locks": {"grid": True}})
        self.call("/api/dj-track", {"path": self.path, "locks": {"grid": True}})
        self.discard()
        data = self.call(f"/api/dj-history?path={self.path}")
        kinds = [e["event"] for e in data["entries"] if e["event"] != "file"]
        self.assertCountEqual(kinds, ["autocue", "autocue_apply", "edit", "lock", "autocue_discard"])
        by = {e["event"]: e for e in data["entries"]}
        self.assertEqual(by["autocue"]["outcome"], "preview")
        self.assertEqual([(c["slot"], c["at"]) for c in by["autocue_apply"]["changes"]["cues"]["removed"]], [(3, 60.0)])
        self.assertEqual([len(by["edit"]["changes"]["cues"][k]) for k in ("added", "removed")], [0, 1])
        self.assertEqual(data["state"]["edited"]["fields"], ["cues"])
        self.assertEqual(data["state"]["analysis"]["grid"], "tracktab")

    def test_hand_cue_at_the_same_spot_is_not_logged(self):
        self.own_cues(cue(3, 80.1), cue(1, 5.0))
        self.autocue()
        self.accept(self.RESULT)
        self.assertEqual(self.logged(), [32.0])


if __name__ == "__main__":
    unittest.main()
