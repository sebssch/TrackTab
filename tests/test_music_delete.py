"""Eintraege aus (nachgestelltem) Music.app entfernen: nie mit Datei im Medienordner,
sonst oeffnet Music.app einen Dialog und haengt (media.music_delete_tracks())."""
import json
import os
import shutil
import stat
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from app import config, db, media, server
from tests import BASE
from tests.test_store import add_track

MEDIA_DIR = BASE / "library" / "Media.localized"
TRASH = BASE / "papierkorb"


class FakeMusic:
    """Eintraege {pid: Pfad}. Liegt die Datei beim Loeschen im Medienordner, wartet ein
    Dialog: keine Antwort, und nach der Bestaetigung (confirm()) ist auch die Datei weg."""

    def __init__(self):
        self.entries, self.waiting, self.resort = {}, [], None

    def find(self, items):
        if self.waiting:
            raise subprocess.TimeoutExpired(["osascript", "geheim"], 1)
        if self.resort:                                  # Lesen sortiert um
            old, new = self.resort
            new.parent.mkdir(parents=True, exist_ok=True)
            os.replace(old, new)
            hits = [(p, str(new)) for p, at in self.entries.items() if at == str(old)]
            self.entries.update(hits)
            return [hits]
        return [[(p, at) for p, at in self.entries.items() if at == items[0]["path"]]]

    def delete(self, pids):
        removed = []
        for pid in pids:
            at = self.entries.get(pid)
            if at and os.path.exists(at) and at.startswith(str(MEDIA_DIR)):
                self.waiting.append(pid)
                raise media.MusicNotAnswering(removed)
            if self.entries.pop(pid, None) is not None:
                removed.append(pid)
        return removed, False

    def set_location(self, pid, path):
        if not os.path.exists(path):
            raise media.MediaToolMissing("alias")
        self.entries[pid] = path


class Case(unittest.TestCase):
    def setUp(self):
        for d in (MEDIA_DIR, TRASH, BASE / "backup" / "music-dup"):
            shutil.rmtree(d, ignore_errors=True)
        MEDIA_DIR.mkdir(parents=True)
        TRASH.mkdir()
        self.cfg = {**config.load(), "external_music": "Music", "external_rekordbox": ""}
        self.conn = db.connect(self.cfg)
        self.addCleanup(self.conn.close)
        for table in ("files", "music_added", "events"):
            self.conn.execute(f"DELETE FROM {table}")
        self.conn.commit()
        self.music = m = FakeMusic()
        for target, name, value in (
                (media, "music_find_tracks", m.find), (media, "music_delete_tracks", m.delete),
                (media, "music_set_location", m.set_location),
                (media, "music_track_location", lambda pid: m.entries.get(pid)),
                (media, "music_locations", lambda pids: {p: m.entries[p] for p in pids if p in m.entries}),
                (media, "move_to_trash", self.trash), (server.MUSIC_INDEX, "get", lambda *a, **k: []),
                (server, "_rekordbox_forget", lambda *a: {}),
                (server.cfgmod, "load", lambda *a, **k: self.cfg),
                (server._Handler, "_rebuild", lambda *a: None)):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

    def trash(self, path):
        if not os.path.exists(path):
            raise RuntimeError("-1700")
        os.replace(path, TRASH / os.path.basename(path))

    def track(self, name="a.mp3", *pids):
        at = MEDIA_DIR / name
        at.write_bytes(b"ton " + name.encode())
        add_track(self.conn, str(at))
        db.mark_music_added(self.conn, [str(at)])
        self.music.entries.update(dict.fromkeys(pids, str(at)))
        return at

    def call(self, method, payload):
        h, sent = server._Handler.__new__(server._Handler), {}
        h._body = lambda *a: json.dumps(payload).encode()
        h._json = lambda data, *a, **k: sent.update(data)
        h._fail = lambda text, code=400: sent.update(ok=False, error=text, code=code)
        getattr(h, method)()
        return sent

    def rows(self):
        return [r["path"] for r in self.conn.execute("SELECT path FROM files")]


class Trash(Case):
    def test_file_goes_first_so_music_does_not_ask(self):
        at = self.track("a.mp3", "P1", "P2")
        out = self.call("_post_trash", {"path": str(at)})
        self.assertEqual((out["ok"], out["removed_from_music"], out["music_error"], out["music_missed"]),
                         (True, True, None, False))
        self.assertEqual((self.music.entries, self.music.waiting, self.rows()), ({}, [], []))
        self.assertTrue((TRASH / "a.mp3").exists())

    def test_file_resorted_while_reading_is_found(self):
        at = self.track("a.mp3", "P1")
        new = MEDIA_DIR / "Neu" / "b.mp3"
        self.music.resort = (at, new)
        out = self.call("_post_trash", {"path": str(at)})
        self.assertEqual((out["removed_from_music"], out["already_gone"]), (True, False))
        self.assertTrue((TRASH / "b.mp3").exists())
        self.assertFalse(new.exists())

    def test_finder_refuses_nothing_is_lost(self):
        at = self.track("a.mp3", "P1")
        with mock.patch.object(media, "move_to_trash", side_effect=RuntimeError("gesperrt")):
            out = self.call("_post_trash", {"path": str(at)})
        self.assertEqual((out["ok"], out["code"]), (False, 500))
        self.assertEqual((list(self.music.entries), self.rows()), (["P1"], [str(at)]))
        self.assertTrue(at.exists())

    def test_music_does_not_answer(self):
        at = self.track("a.mp3", "P1")
        self.music.waiting.append("anderer Dialog")
        out = self.call("_post_trash", {"path": str(at)})
        self.assertEqual((out["ok"], out["music_waiting"], out["music_missed"]), (True, True, False))
        self.assertNotIn("osascript", out["music_error"])
        self.assertEqual(self.rows(), [])

    def test_unknown_in_music_and_already_gone(self):
        at = self.track("a.mp3")
        self.assertTrue(self.call("_post_trash", {"path": str(at)})["music_missed"])
        at = self.track("b.mp3", "P1")
        at.unlink()
        self.assertTrue(self.call("_post_trash", {"path": str(at)})["already_gone"])
        self.assertEqual(self.rows(), [])


class Keep(Case):
    def left_over(self):
        folder = BASE / "backup" / "music-dup"
        return list(folder.iterdir()) if folder.exists() else []

    def test_duplicates_never_touch_the_file(self):
        at = self.track("a.mp3", "KEEP", "D1", "D2")
        ino = at.stat().st_ino
        tracks = [{"pid": p, "path": str(at), "name": "a", "artist": ""} for p in ("KEEP", "D1", "D2")]
        with mock.patch.object(server.MUSIC_INDEX, "get", lambda *a, **k: tracks), \
                mock.patch.object(server._Handler, "_music_dup_groups", lambda *a: [tracks]):
            out = self.call("_post_music_cleanup", {"dups": ["D1", "D2"]})
        self.assertEqual((out["removed_dups"], out["errors"]), (2, []))
        self.assertEqual((self.music.entries, self.music.waiting), ({"KEEP": str(at)}, []))
        self.assertEqual((at.stat().st_ino, self.left_over()), (ino, []))

    def test_no_answer_stops_and_keeps_the_copy(self):
        at = self.track("a.mp3", "KEEP", "D1")
        tracks = [{"pid": p, "path": str(at), "name": "a", "artist": ""} for p in ("KEEP", "D1")]
        with mock.patch.object(server.MUSIC_INDEX, "get", lambda *a, **k: tracks), \
                mock.patch.object(media, "music_delete_tracks", side_effect=[([], False), media.MusicNotAnswering()]), \
                mock.patch.object(server._Handler, "_music_dup_groups", lambda *a: [tracks, tracks]):
            out = self.call("_post_music_cleanup", {"dups": ["D1"]})
        self.assertEqual((out["removed_dups"], len(out["errors"])), (0, 1))
        self.assertTrue(at.exists())
        # D1 zeigt auf die Kopie, sie muss bleiben.
        copy = self.music.entries["D1"]
        self.assertTrue(os.path.exists(copy))
        self.assertEqual(len(self.left_over()), 1)
        # Der naechste Abgleich bietet ihn an und entfernt ihn.
        tracks[1]["path"] = copy
        for t in tracks:
            t.update(added=1.0, plays=0)
        with mock.patch.object(server.MUSIC_INDEX, "get", lambda *a, **k: tracks), \
                mock.patch.object(server, "_music_refresh_paths", return_value={"relinked": []}), \
                mock.patch.object(media, "music_playlists_of", return_value={}):
            found = self.call("_post_music_check", {"dead": True, "dups": True})
            self.assertEqual(([e["pid"] for e in found["dead"]], found["dups"]), (["D1"], []))
            self.assertEqual(self.call("_post_music_cleanup", {"dead": ["D1"]})["removed_dead"], 1)
        self.assertEqual((self.music.entries, at.exists()), ({"KEEP": str(at)}, True))

    def test_failure_halfway_points_back_to_the_file(self):
        at = self.track("a.mp3", "D1", "D2")
        real = self.music.set_location

        def refuse(pid, path):
            if pid == "D2":
                raise media.MediaToolMissing("nein")
            real(pid, path)
        with mock.patch.object(media, "music_set_location", side_effect=refuse):
            with self.assertRaises(media.MediaToolMissing):
                server._music_delete_keeping(["D1", "D2"], str(at))
        self.assertEqual(self.music.entries, {"D1": str(at), "D2": str(at)})
        with mock.patch.object(media, "music_delete_tracks", side_effect=media.MediaToolMissing("nein")):
            with self.assertRaises(media.MediaToolMissing):
                server._music_delete_keeping(["D1"], str(at))
        self.assertEqual(self.music.entries["D1"], str(at))

    def test_locked_file_and_missing_entry_leave_no_copy(self):
        at = self.track("a.mp3", "D1")
        os.chflags(at, stat.UF_IMMUTABLE)
        self.addCleanup(os.chflags, at, 0)
        real = self.music.set_location

        def known_only(pid, path):
            if pid not in self.music.entries:
                raise media.MediaToolMissing("unbekannt")
            real(pid, path)
        with mock.patch.object(media, "music_set_location", side_effect=known_only):
            self.assertEqual(server._music_delete_keeping(["D1", "WEG"], str(at)), ["D1"])
        self.assertEqual((self.left_over(), at.exists()), ([], True))
        os.chflags(at, 0)

    def test_full_disk_leaves_no_copy(self):
        at = self.track("a.mp3", "D1")
        with mock.patch.object(server.shutil, "copy2", side_effect=OSError(28, "voll")):
            with self.assertRaises(OSError):
                server._music_delete_keeping(["D1"], str(at))
        self.assertEqual((self.left_over(), self.music.entries["D1"]), ([], str(at)))

    def test_sweep_only_removes_unused_old_copies(self):
        base = BASE / "backup" / "music-dup"
        old, used, young, other = (base / n for n in (
            "20260101-120000-aaaaaa", "20260101-120000-bbbbbb", "20260101-120000-cccccc", "eigenes"))
        for d in (old, used, young, other):
            d.mkdir(parents=True)
            (d / "x.mp3").write_bytes(b"x")
            if d is not young:
                os.utime(d, (1, 1))
        server._music_dup_sweep([])                      # Mediathek nicht lesbar
        self.assertEqual(len(self.left_over()), 4)
        server._music_dup_sweep([{"path": str(used / "x.mp3")}, {"path": ""}])
        self.assertEqual(sorted(self.left_over()), sorted([used, young, other]))

    def test_removed_before_the_hang_are_counted(self):
        at = self.track("a.mp3", "KEEP", "D1", "D2")
        tracks = [{"pid": p, "path": str(at), "name": "a", "artist": ""} for p in ("KEEP", "D1", "D2")]
        with mock.patch.object(server.MUSIC_INDEX, "get", lambda *a, **k: tracks), \
                mock.patch.object(media, "music_delete_tracks", side_effect=[([], False), media.MusicNotAnswering(["D1"])]), \
                mock.patch.object(server._Handler, "_music_dup_groups", lambda *a: [tracks]):
            out = self.call("_post_music_cleanup", {"dups": ["D1", "D2"]})
        self.assertEqual((out["removed_dups"], len(out["errors"])), (1, 1))

    def test_entry_that_cannot_be_moved_is_not_deleted(self):
        at = self.track("a.mp3", "D1")
        with mock.patch.object(media, "music_set_location", side_effect=media.MediaToolMissing("nein")):
            with self.assertRaises(media.MediaToolMissing):
                server._music_delete_keeping(["D1"], str(at))
            self.music.entries["D1"] = ""                # ohne Datei fragt Music.app nicht
            self.assertEqual(server._music_delete_keeping(["D1"], str(at)), ["D1"])
        self.assertTrue(at.exists())


class Script(unittest.TestCase):
    def run_with(self, out, code=0):
        done = subprocess.CompletedProcess([], code, out.encode(), b"")
        with mock.patch.object(media.subprocess, "run", return_value=done):
            return media.music_delete_tracks(["A", "B"])

    def test_answer(self):
        self.assertEqual(self.run_with("A matched\nB unknown\n"), (["A", "B"], True))
        self.assertEqual(self.run_with("B no longer available\n"), (["B"], False))
        self.assertEqual(media.music_delete_tracks([]), ([], False))

    def test_timeout_reports_what_was_removed(self):
        with self.assertRaises(media.MusicNotAnswering) as caught:
            self.run_with("A unknown\ntimeout\n")
        self.assertEqual(caught.exception.removed, ["A"])

    def test_script_compiles(self):
        with mock.patch.object(media.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, b"", b"")) as run:
            media.music_delete_tracks(["A"])
        target = Path(BASE) / "loeschen.scpt"
        done = subprocess.run(["osacompile", "-o", str(target), "-e", run.call_args.args[0][2]], capture_output=True)
        self.assertEqual((done.returncode, done.stderr), (0, b""))


if __name__ == "__main__":
    unittest.main()
