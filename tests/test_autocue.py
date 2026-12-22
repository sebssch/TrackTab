"""Auto Cue: was gesetzt wird, was wegfaellt (Hinweise), und Vorschlaege statt Ueberschreiben."""
import http.client
import json
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest import mock

from app import access, audit_log, autocue, config, db, server
from app.autocue import placement, runlog, slots
from app.autocue.anchors import Anchor, AnchorSet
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
        plan = layout(hot=[(1, rule("drop2", 8)), (2, role("drop2", "hot")), (3, role("setup", "hot"))])
        res = self.build(plan, {"setup": (32, 0.9), "drop2": (40, 0.9)})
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
        self.assertEqual((bars, notes), ([8, 16, 24, 56], [("weak", None)]))
        # Nicht erkannt statt unsicher: dasselbe Ergebnis.
        self.assertEqual(self.wide(), ([8, 16, 24, 56], [("zone", None)]))

    def test_safe_anchors_keep_their_zones(self):
        """Auf dem Anker selbst liegt kein automatischer Cue, und Break 1 bis Drop 1 will hier niemand."""
        bars, notes = self.wide(break1=(16, 0.9), drop1=(24, 0.9))
        self.assertEqual((bars, notes), ([8, 56], []))

    def test_auto_zones_follow_their_own_setting(self):
        """Welcher Anker eine Zone begrenzt, sagt die Schwelle "Uebrige Cues" (0,25)."""
        self.assertEqual(self.wide(break1=(16, 0.26))[0], [8, 24, 56])
        self.assertEqual(self.wide(break1=(16, 0.24))[0], [8, 16, 24, 56])

    def test_few_free_cues_take_the_middle(self):
        """128 Schlaege mit nur zwei freien Plaetzen: ein Cue bei 64 statt vorn bei 32,
        im Intro wie im Outro. Mit genug Plaetzen jeder 32er-Punkt."""
        lat = lattice((512, 120))
        for anchor, start, others in (("intro_1", 0, {"break1": (32, 0.9)}),
                                      ("outro_start", 64, {"intro_1": (0, 1.0), "drop2": (40, 0.9)})):
            found = AnchorSet()
            for name, (bar, conf) in {anchor: (start, 1.0), **others}.items():
                found.add(Anchor(name=name, bar=bar, time_sec=lat.time_of_bar(bar), confidence=conf, reason="Test"))
            plan = slots.SlotPlan(layout(memory=[(0, rule(anchor, "auto", "after", "memory"))]))
            for free, want in ((3, [8, 16, 24]), (2, [16]), (1, [16])):
                with self.subTest(anchor, free=free):
                    res = placement.build_cues(found, None, lat, max_memory_cues=free, slots=plan,
                                               min_confidence=autocue.min_confidence({}), music_end=start + 32)
                    self.assertEqual([round(c.time_sec / 2) - start for c in res.cues], want)

    def test_freed_cues_fill_another_zone(self):
        """Zwei Zonen mit je drei Punkten, vier Plaetze: eine wird voll, die andere nimmt die Mitte."""
        plan = layout(memory=[(0, rule("drop1", "auto", "after", "memory")),
                              (1, rule("drop2", "auto", "after", "memory"))])
        lat, found = lattice((512, 120)), AnchorSet()
        for name, bar in (("drop1", 0), ("break2", 32), ("drop2", 40), ("outro_start", 72)):
            found.add(Anchor(name=name, bar=bar, time_sec=lat.time_of_bar(bar), confidence=1.0, reason="Test"))
        res = placement.build_cues(found, None, lat, max_memory_cues=4, slots=slots.SlotPlan(plan),
                                   min_confidence=autocue.min_confidence({}))
        self.assertEqual([round(c.time_sec / 2) for c in res.cues], [8, 16, 24, 56])

    def test_auto_does_not_fill_an_unknown_track(self):
        """Nur das Intro sicher: "nach Intro" laeuft nicht bis zum Trackende."""
        self.assertEqual(self.wide(break2=(32, 0.1), drop2=(40, 0.1), outro_start=(48, 0.1))[0], [])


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

    def test_hand_cue_at_the_same_spot_is_not_logged(self):
        self.own_cues(cue(3, 80.1), cue(1, 5.0))
        self.autocue()
        self.accept(self.RESULT)
        self.assertEqual(self.logged(), [32.0])


if __name__ == "__main__":
    unittest.main()
