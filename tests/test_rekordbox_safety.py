"""Schreiben nach Rekordbox: was bei einem Fehler mittendrin stehen bleibt (app/rekordbox.py).
Alles an einer eigenen, leeren master.db im Temp-Ordner."""
import datetime
import os
import shutil
import threading
import time
import unicodedata
import unittest
from pathlib import Path
from unittest import mock

from app import config, db, rbsmart, rekordbox, server
from tests import BASE, test_rekordbox_playlists as playlists
from tests.test_store import add_track


class Master(unittest.TestCase):
    def setUp(self):
        playlists.DuplicateFolder.setUp(self)
        self.share = Path(self.db._share_dir)
        rekordbox._guard_commit(self.db)
        self.addCleanup(shutil.rmtree, config.resolve("backup") / "rekordbox", True)

    def content(self, cid):
        from pyrekordbox.masterdb import models
        return self.db.query(models.DjmdContent).filter_by(ID=cid).first()

    def analysis(self, cid, folder=None):
        rel = f"/PIONEER/USBANLZ/{folder or cid * 3 + '/' + cid * 5}/ANLZ0000.DAT"
        path = self.share / rel.strip("/")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"alt")
        self.content(cid).AnalysisDataPath = rel
        self.db.commit()
        return path

    def replace(self, cid):
        rekordbox._replace_anlz_files(self.db, self.content(cid), rekordbox._anlz_dir(self.db, self.content(cid)),
                                      [("ANLZ0000.DAT", b"neu")], datetime.datetime.now())


class Analysis(Master):
    def test_a_failed_save_restores_the_files(self):
        path = self.analysis("1")
        self.replace("1")
        self.assertEqual(path.read_bytes(), b"neu")
        with mock.patch.object(self.db.session, "commit", side_effect=OSError("voll")), self.assertRaises(OSError):
            self.db.commit()
        self.db.rollback()
        self.assertEqual(path.read_bytes(), b"alt")
        self.replace("1")
        self.db.commit()
        self.db.rollback()
        self.assertEqual(path.read_bytes(), b"neu", "gespeichert: bleibt")
        self.assertFalse(list(path.parent.glob("*.tmp")))

    def test_an_error_after_the_save_is_no_failure(self):
        class Xml:
            modified = True

            def get(self, _id):
                raise ValueError("kaputte XML")
        self.db.playlist_xml = Xml()
        self.content("1").Title = "Neu"
        self.db.commit()
        self.db.session.expire_all()
        self.assertEqual(self.content("1").Title, "Neu")

    def test_only_analysis_folders_are_ever_touched(self):
        (self.share / "PIONEER/USBANLZ/x/y").mkdir(parents=True)
        for bad in ("", "ANLZ0000.DAT", "/ANLZ0000.DAT", "/PIONEER/ANLZ0000.DAT", "/PIONEER/USBANLZ/ANLZ0000.DAT",
                    "/PIONEER/USBANLZ/x/ANLZ0000.DAT", "/PIONEER/USBANLZ/x/../../../../a/b/ANLZ0000.DAT",
                    "/PIONEER/Artwork/x/y/a.jpg", None):
            self.assertIsNone(rekordbox._share_folder(self.db, bad, "USBANLZ"), bad)
        keep = self.analysis("2")
        self.content("1").AnalysisDataPath = "/PIONEER/ANLZ0000.DAT"
        self.content("1").ImagePath = "/artwork.jpg"
        self.db.commit()
        self.assertEqual([r["content_id"] for r in rekordbox.remove_from_collection(["1"])["removed"]], ["1"])
        self.assertTrue(keep.is_file())
        self.assertTrue((self.share / "PIONEER/USBANLZ/x/y").is_dir())

    def test_a_shared_analysis_folder_stays(self):
        path = self.analysis("1", "abc/gleich")
        self.analysis("2", "abc/gleich")
        rekordbox.remove_from_collection(["1"])
        self.assertTrue(path.is_file(), "Track 2 benutzt ihn noch")
        rekordbox.remove_from_collection(["2"])
        self.assertFalse(path.parent.exists())

    def test_a_track_whose_file_is_back_is_not_removed(self):
        song = Path(BASE) / "wieder-da.mp3"
        song.write_bytes(b"x")
        self.addCleanup(song.unlink)
        self.content("1").FolderPath = str(song)
        self.db.commit()
        out = rekordbox.remove_from_collection(["1", "2"], missing_only=True)
        self.assertEqual((out["skipped"], [r["content_id"] for r in out["removed"]]), (["1"], ["2"]))
        self.content("3").FolderPath = "/m/weg.mp3"
        out = rekordbox.merge_duplicate_contents([{"stale_id": "1", "live_id": "3"}])
        self.assertEqual((out["merged"], out["skipped"]), ([], ["1"]))


class Lookup(Master):
    def test_the_same_file_in_another_spelling(self):
        folder = Path(BASE) / "Schreibweise"
        folder.mkdir(exist_ok=True)
        self.addCleanup(shutil.rmtree, folder)
        song = folder / unicodedata.normalize("NFC", "Tür.mp3")
        song.write_bytes(b"x")
        self.content("1").FolderPath = unicodedata.normalize("NFD", str(song))
        self.content("2").FolderPath = str(folder / "Andere.mp3")
        self.db.commit()
        self.assertEqual(rekordbox._live_content(self.db, str(song)).ID, "1")
        other = str(folder / "andere.mp3")
        self.assertIsNone(rekordbox._live_content(self.db, other), "ohne Datei wird nicht geraten")
        (folder / "Andere.mp3").write_bytes(b"x")
        if os.path.exists(other):                       # Volume ohne Gross/Klein
            self.assertEqual(rekordbox._live_content(self.db, other).ID, "2")
        self.assertIsNone(rekordbox._live_content(self.db, str(folder / "fremd.mp3")))


class Tree(Master):
    def test_folders_in_a_circle_end(self):
        from pyrekordbox.masterdb import models
        self.db.query(models.DjmdPlaylist).filter_by(ID="100").first().ParentID = "120"
        self.db.commit()
        with self.assertRaises(ValueError):
            rekordbox.duplicate_playlist("100", "Kopie")
        self.db.rollback()
        with self.assertRaises(ValueError):
            rekordbox.move_playlist("200", "120")
        self.db.rollback()
        self.assertGreaterEqual(rekordbox.delete_playlist("100")["playlists"], 4)

    def test_names_and_internal_lists(self):
        for bad in ("", "a\x00b", "a\nb", "x" * 300):
            with self.assertRaises(ValueError):
                rekordbox.rename_playlist("200", bad)
        from pyrekordbox.masterdb import models
        self.db.query(models.DjmdPlaylist).filter_by(ID="200").first().ID = "200000"
        self.db.commit()
        with self.assertRaises(rekordbox.PlaylistNotFound):
            rekordbox.delete_playlist("200000")


class Backups(unittest.TestCase):
    def setUp(self):
        self.dir = config.resolve("backup") / "rekordbox"
        shutil.rmtree(self.dir, ignore_errors=True)
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.src = Path(BASE) / "rb" / "master.db"
        self.src.parent.mkdir(exist_ok=True)
        self.addCleanup(shutil.rmtree, self.src.parent)
        self.src.write_bytes(b"daten")
        (self.src.parent / "masterPlaylists6.xml").write_text("<x/>")

    def test_same_second_newest_stays_and_the_xml_comes_along(self):
        with mock.patch.object(rekordbox.time, "strftime", return_value="20261230-120000"):
            made = [rekordbox._backup_master_db(self.src, keep=2, keep_days=0) for _ in range(3)]
        self.assertEqual([p.exists() for p in made], [False, True, True])
        self.assertEqual([rekordbox._xml_backup(p).exists() for p in made], [False, True, True])

    def test_a_cut_copy_never_counts_as_a_backup(self):
        with mock.patch.object(rekordbox.shutil, "copyfile", side_effect=lambda _s, d: Path(d).write_bytes(b"da")), \
                self.assertRaises(OSError):
            rekordbox._backup_master_db(self.src)
        self.assertEqual([p.name for p in self.dir.iterdir()], [])

    def test_one_session_for_many_tracks(self):
        with rekordbox.shared_session() as outer:
            with rekordbox.shared_session() as inner:
                self.assertEqual(inner.token, outer.token)


class Limits(unittest.TestCase):
    def test_a_grid_never_loops_forever(self):
        started = time.monotonic()
        for beats in ([[0, 1, float("nan")]], [[0, 1, 1e12]], [[9e15, 1, 128.0]], [[float("inf"), 1, 128.0]]):
            self.assertEqual(rekordbox._grid_from_start(beats), beats)
        self.assertLess(time.monotonic() - started, 1)
        self.assertEqual(rekordbox._grid_from_start([[1000, 1, 120.0]]),
                         [[0, 3, 120.0], [500, 4, 120.0], [1000, 1, 120.0]])

    def test_smart_rules_are_always_readable_xml(self):
        rule = {"prop": "artist", "op": rbsmart.EQ, "unit": "", "left": "x", "right": ""}
        for bad in ("a\ufffe", "a\ud800", "a\x00"):
            with self.assertRaises(ValueError):
                rbsmart.clean({"match": "all", "conditions": [{**rule, "left": bad}]})
            with self.assertRaises(ValueError):
                rbsmart.build({"match": "all", "conditions": [{**rule, "left": bad}]}, "5")
        with self.assertRaises(ValueError):
            rbsmart.clean({"match": "all", "conditions": [{**rule, "prop": "year", "left": "٢٠٢٠"}]})


class Pending(unittest.TestCase):
    def test_a_missing_drive_keeps_the_queue(self):
        cfg = config.load()
        conn = db.connect(cfg)
        self.addCleanup(conn.close)
        path = "/Volumes/Gibt-es-hier-nicht-4711/a.mp3"
        add_track(conn, path)
        self.addCleanup(lambda: (conn.execute("DELETE FROM files"), conn.commit()))
        with mock.patch.object(server.rekordbox_mod, "is_running", return_value=False), \
                mock.patch.object(server.rekordbox_mod, "agent_running", return_value=False), \
                mock.patch.object(server.rekordbox_mod, "resolve_content_ids", return_value={}):
            out = server._rekordbox_replace(cfg, [{"path": path, "prior_path": path, "content_id": "1"}])
        self.assertEqual((list(out["errors"]), out["refused"]), ([path], []))

    def test_only_one_transfer_at_a_time(self):
        handler = server._Handler.__new__(server._Handler)
        inside, go = threading.Event(), threading.Event()
        with mock.patch.object(server._Handler, "_apply_rekordbox_pending",
                               lambda self: (inside.set(), go.wait(5))), \
                mock.patch.object(server._Handler, "_fail") as fail:
            first = threading.Thread(target=handler._post_rekordbox_pending_apply)
            first.start()
            inside.wait(5)
            handler._post_rekordbox_pending_apply()
            go.set()
            first.join()
        self.assertEqual(fail.call_args.args[1], 409)


if __name__ == "__main__":
    unittest.main()
