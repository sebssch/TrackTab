"""Historie eines Tracks in der DJ-Ansicht (app/djhistory.py)."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import audit_log, djhistory, server


def cue(at, slot=0, name="", **extra):
    return {"kind": "hot" if slot else "memory", "slot": slot or None, "name": name, "position_s": at,
            "loop_s": None, "color": [1, 2, 3], **extra}


class History(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="tracktab-history-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        p = mock.patch.object(audit_log, "log_dir", lambda cfg=None: self.dir)
        p.start()
        self.addCleanup(p.stop)

    def put(self, name, *entries):
        with open(self.dir / name, "a", encoding="utf-8") as fh:
            fh.writelines(json.dumps(e, ensure_ascii=False) + "\n" for e in entries)

    def edit(self, stamp, path, before, after):
        return {"time": stamp, "path": path, "event": "edit",
                "changes": djhistory.changes({"cues": before}, {"cues": after}, before)}

    def test_edits_in_a_row_are_one_entry(self):
        a, b, c = [cue(10.0, 1)], [cue(11.0, 1)], [cue(12.0, 1), cue(50.0)]
        self.put(djhistory.NAME, self.edit("2026-12-23 10:00:00", "/m/a.mp3", a, b),
                 self.edit("2026-12-23 10:00:20", "/m/a.mp3", b, c),
                 self.edit("2026-12-23 10:30:00", "/m/a.mp3", c, a))
        late, early = djhistory.read("/m/a.mp3")["entries"]
        self.assertEqual((early["since"], early["time"], early["saves"]),
                         ("2026-12-23 10:00:00", "2026-12-23 10:00:20", 2))
        got = early["changes"]["cues"]
        self.assertEqual([x["at"] for x in got["removed"]], [10.0])       # Zwischenstand 11.0 faellt weg
        self.assertEqual([x["at"] for x in got["added"]], [12.0, 50.0])
        self.assertNotIn("saves", late)

    def test_history_follows_a_moved_file_but_not_its_successor(self):
        old, mid, new = "/m/Künstler \"A\"/01 a.mp3", "/m/b/01 a.mp3", "/m/b/02 a.mp3"
        self.put("2026-12-20.json", {"time": "09:00:00", "action": "tags", "path": old, "detail": "title"},
                 {"time": "10:00:00", "action": "verschoben", "path": mid, "detail": f"vorher {old} (Music.app)"},
                 {"time": "11:00:00", "action": "tags", "path": old, "detail": "fremd"})
        self.put("2026-12-21.json", {"time": "08:00:00", "action": "tags", "path": new, "detail": "fremd"},
                 {"time": "10:00:00", "action": "umbenannt", "path": new, "detail": "vorher 01 a.mp3"},
                 {"time": "11:00:00", "action": "bpmkey", "path": new, "detail": "bpm"})
        measured = {"path": old, "event": "measure", "what": "grid", "status": "done"}
        self.put(djhistory.NAME, {**measured, "time": "2026-12-20 09:30:00"}, {**measured, "time": "2026-12-22 09:30:00"})
        self.put("autocue.log", {"time": "2026-12-20 12:00:00", "path": mid, "outcome": "saved", "cues": 3})
        found = djhistory.read(new)["entries"]
        self.assertEqual([(e["time"], e.get("action") or e["event"]) for e in found], [
            ("2026-12-21 11:00:00", "bpmkey"), ("2026-12-21 10:00:00", "umbenannt"), ("2026-12-20 12:00:00", "autocue"),
            ("2026-12-20 10:00:00", "verschoben"), ("2026-12-20 09:30:00", "measure"), ("2026-12-20 09:00:00", "tags")])
        self.assertNotIn("fremd", json.dumps(found))

    def test_run_comes_before_its_result_in_the_same_second(self):
        at = {"time": "2026-12-23 10:00:00", "path": "/m/a.mp3"}
        self.put(djhistory.NAME, {**at, "event": "autocue_apply", "changes": {}}, {**at, "event": "measure"})
        self.put("autocue.log", {**at, "outcome": "preview"})
        self.assertEqual([e["event"] for e in djhistory.read("/m/a.mp3")["entries"]],
                         ["autocue_apply", "autocue", "measure"])

    def test_old_paths_from_the_log(self):
        for action, detail, want in (("verschoben", "vorher /x/a (Live) (neue Datei)", "/x/a (Live) (neue Datei)"),
                                     ("verschoben", "vorher /x/a (Live).mp3 (neue Datei)", "/x/a (Live).mp3"),
                                     ("music-umsortiert", "vorher /x/a.m4a (beim Lesen der Bibliothek)", "/x/a.m4a"),
                                     ("convert", "nach aiff, vorher a.wav", "/m/a.wav"),
                                     ("convert", "nach aiff, Original behalten (a.wav)", ""), ("tags", "vorher /x", "")):
            with self.subTest(detail):
                self.assertEqual(djhistory._old_path({"action": action, "path": "/m/n.mp3", "detail": detail}), want)

    def test_only_real_changes(self):
        grid = {"segments": [{"t": 0.5, "bpm": 128.0, "n": 1}], "beats": [[500, 1]], "locked": False}
        before = {"grid": grid, "phrases": None, "cues": [cue(1.0)]}
        self.assertEqual(djhistory.changes(before, {"grid": dict(grid), "phrases": None, "cues": [cue(1.0)]}, [cue(1.0)]), {})
        got = djhistory.changes(before, {"grid": None, "cues": [cue(2.0, 1)]}, None)
        self.assertEqual(got, {"grid": {"reset": True}, "cues": {"hot": 1, "memory": 0}})   # Stand davor unbekannt

    def test_broken_lines_and_failing_writes(self):
        (self.dir / djhistory.NAME).write_text('{"path": "/m/a.mp3", "ti\n[1]\n', encoding="utf-8")
        self.assertEqual(djhistory.read("/m/a.mp3"), {"entries": [], "more": 0})
        with mock.patch.object(djhistory.errlog, "quiet") as quiet:
            djhistory.write("/m/a.mp3", "lock", locks={"grid": object()})     # nicht speicherbar
        quiet.assert_called_once()

    def test_row_menu_gets_the_sources_without_writing(self):
        handler = server._Handler.__new__(server._Handler)
        handler._authorize_fast = lambda path: True
        handler._json = mock.Mock()
        now = {f: {"origin": "edited" if f == "cues" else "tracktab"} for f in server.db_mod.DJ_TRACK_FIELDS}
        with mock.patch.object(server._Handler, "_dj_track_payload", return_value=now) as payload:
            for query in ({"path": "/m/a.mp3"}, {"path": "/m/a.mp3", "sources": "1"}):
                handler._query = lambda q=query: q
                handler._get_dj_history()
        payload.assert_called_once()
        self.assertEqual(payload.call_args.kwargs, {"preview_load": []})       # None wuerde das Grid uebernehmen
        plain, full = (c.args[0] for c in handler._json.call_args_list)
        self.assertNotIn("sources", plain)
        self.assertEqual(full["sources"], {"grid": "tracktab", "phrases": "tracktab", "cues": "edited"})

    def test_measuring_is_recorded_even_without_a_result(self):
        handler = server._Handler.__new__(server._Handler)
        found = {"fields": ["grid"], "applied": True}
        for out in ({"ok": True, "status": "locked"}, {"ok": True, "status": "done", "found": found}):
            with mock.patch.object(server._Handler, "_measure_phrases_run", return_value=dict(out)):
                self.assertNotIn("found", handler._measure_phrases("/m/a.mp3", {}, "grid", True))
        with mock.patch.object(server._Handler, "_measure_phrases_run", side_effect=ValueError("kaputt")):
            with self.assertRaises(ValueError):
                handler._measure_phrases("/m/a.mp3", {}, "grid", True)
        rows = [json.loads(x) for x in (self.dir / djhistory.NAME).read_text(encoding="utf-8").splitlines()]
        self.assertEqual([r["status"] for r in rows], ["locked", "done", "error"])
        self.assertEqual((rows[1]["applied"], rows[2]["error"]), (True, "kaputt"))


if __name__ == "__main__":
    unittest.main()
