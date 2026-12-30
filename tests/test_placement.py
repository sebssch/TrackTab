"""Neue Musik im Ordner "TrackTab" ablegen, Zusammenspiel mit (nachgestelltem) Music.app."""
import json
import os
import shutil
import stat
import subprocess
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from app import config, db, media, placement, playlistsync, server, tags
from tests import BASE, make_audio
from tests.test_store import add_track

LIB = BASE / "library"
OWN = LIB / "TrackTab"
MEDIA_DIR = LIB / "Media.localized" / "Music"


class FakeMusic:
    """Verhaelt sich wie Music.app beim Hinzufuegen. mode: copy, move, stay, refuse,
    timeout, other (legt eine Datei mit anderem Ton ab)."""

    def __init__(self, mode="copy"):
        self.mode, self.calls, self.trashed, self.located = mode, [], [], []
        self.refuse: set[str] = set()

    def add(self, paths):
        self.calls.append(list(paths))
        if self.mode == "timeout":
            raise subprocess.TimeoutExpired(["osascript", "-e", "geheim"], 1)
        return [self._one(p) for p in paths]

    def _one(self, path):
        if self.mode == "refuse" or os.path.basename(path) in self.refuse:
            return "", "Dateifehler"
        if self.mode == "stay":
            return path, ""
        new = MEDIA_DIR / "Interpret" / os.path.basename(path)
        new.parent.mkdir(parents=True, exist_ok=True)
        if self.mode == "other":
            shutil.copyfile(make_audio("other.mp3", 3.3), new)
        elif self.mode == "move":
            os.replace(path, new)
        else:
            shutil.copy2(path, new)
        return str(new), ""

    def trash(self, path):
        self.trashed.append(str(path))
        os.unlink(path)

    def set_location(self, pid, path):
        self.located.append((pid, path))


class Case(unittest.TestCase):
    def setUp(self):
        self.src = BASE / "downloads"
        for d in (self.src, LIB):
            shutil.rmtree(d, ignore_errors=True)
            d.mkdir()
        self.cfg = {**config.load(), "external_music": "Music", "external_rekordbox": "",
                    "extensions": [".mp3", ".flac"]}
        self.conn = db.connect(self.cfg)
        self.addCleanup(self.conn.close)
        for table in ("files", "music_added", "events", "track_source"):
            self.conn.execute(f"DELETE FROM {table}")
        self.conn.commit()
        self.music = FakeMusic()
        self.late, self.adds = mock.Mock(), mock.Mock()
        self.late.cursor.return_value = {"seq": 0, "watching": 0}
        for target, name, value in (
                (media, "music_add", self.music.add), (media, "move_to_trash", self.music.trash),
                (media, "music_set_location", self.music.set_location),
                (media, "music_track_ids", lambda path, title: ["PID"]),
                (server.cfgmod, "load", lambda *a, **k: self.cfg),
                (server, "MUSIC_LATE", self.late), (server, "MUSIC_LATE_ADDS", self.adds),
                (server._Handler, "_rebuild", lambda *a: None),
                (server._Handler, "_drop_origins", {}),
                (server._Handler, "_unscanned_paths", server._PickedPaths())):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

    def file(self, name, seconds=1.0):
        return str(make_audio(f"downloads/{name}", seconds))

    def add(self, *paths, pick=True):
        if pick:                                         # aus der Dateiauswahl
            server._Handler._unscanned_paths.add(*paths)
        h, sent = server._Handler.__new__(server._Handler), {}
        h._body = lambda *a: json.dumps({"paths": list(paths)}).encode()
        h._json = lambda data, *a, **k: sent.update(data)
        h._fail = lambda text, code=400: sent.update(ok=False, error=text, code=code)
        h._post_add_to_library()
        return sent

    def call(self, method, **payload):
        h, sent = server._Handler.__new__(server._Handler), {}
        h._body = lambda *a: json.dumps(payload).encode()
        h._json = lambda data, *a, **k: sent.update(data)
        h._fail = lambda msg, *a, **k: self.fail(msg)
        getattr(h, method)()
        return sent

    def rows(self):
        return sorted(r["path"] for r in self.conn.execute("SELECT path FROM files"))

    def marked(self):
        return sorted(r["path"] for r in self.conn.execute("SELECT path FROM music_added"))

    def assert_consistent(self, count):
        """Genau eine Zeile je Track, jede mit vorhandener Datei, keine Datei ohne Zeile."""
        rows = self.rows()
        self.assertEqual(len(rows), count)
        on_disk = sorted(str(p) for p in LIB.rglob("*") if p.is_file())
        self.assertEqual(on_disk, rows)


class AddToLibrary(Case):
    def test_music_copies(self):
        src = self.file("a.mp3")
        out = self.add(src)
        self.assertEqual((out["results"][0]["status"], out["results"][0]["music"]), ("imported", "added"))
        self.assertEqual(self.music.trashed, [str(OWN / "a.mp3")])
        self.assertTrue(os.path.isfile(src))
        self.assertEqual(self.marked(), self.rows())
        self.assertIsNotNone(out["rows"][0])
        self.assert_consistent(1)

    def test_music_moves(self):
        self.music.mode = "move"
        out = self.add(self.file("a.mp3"))
        self.assertEqual(self.rows(), [str(MEDIA_DIR / "Interpret" / "a.mp3")])
        self.assertEqual((out["results"][0]["music"], self.music.trashed), ("added", []))
        self.assert_consistent(1)

    def test_music_leaves_it_in_place(self):
        self.music.mode = "stay"
        self.add(self.file("a.mp3"))
        self.assertEqual(self.rows(), [str(OWN / "a.mp3")])
        self.assertEqual(self.marked(), self.rows())
        self.assert_consistent(1)

    def test_music_refuses(self):
        for mode in ("refuse", "timeout"):
            with self.subTest(mode):
                self.setUp()
                self.music.mode = mode
                out = self.add(self.file("a.mp3"))["results"][0]
                self.assertEqual((out["status"], out["music"]), ("imported", "failed"))
                self.assertTrue(out["error"])
                self.assertNotIn("osascript", out["error"])
                self.assertEqual((self.rows(), self.marked()), ([str(OWN / "a.mp3")], []))
                # Nach einem Zeitlimit kann Music.app die Datei noch bewegen.
                self.assertEqual(self.late.watch.call_args.args[0], [(str(OWN / "a.mp3"), [])])
                self.assert_consistent(1)

    def test_copy_with_other_audio_is_not_adopted(self):
        self.music.mode = "other"
        self.add(self.file("a.mp3"))
        self.assertEqual(self.rows(), [str(OWN / "a.mp3")])
        self.assertEqual(self.music.located, [("PID", str(OWN / "a.mp3"))])
        self.assertEqual(self.music.trashed, [str(MEDIA_DIR / "Interpret" / "a.mp3")])
        self.assert_consistent(1)

    def test_mixed_batch_with_one_refused(self):
        self.music.refuse = {"b.mp3"}
        out = self.add(self.file("a.mp3", 1.0), self.file("b.mp3", 1.2), self.file("c.flac", 1.4))
        self.assertEqual([r["music"] for r in out["results"]], ["added", "failed", "unsupported"])
        self.assertEqual(self.music.calls, [[str(OWN / "a.mp3"), str(OWN / "b.mp3")]])
        self.assertEqual(self.marked(), [str(MEDIA_DIR / "Interpret" / "a.mp3")])
        self.assert_consistent(3)

    def test_flac_keeps_its_own_added_date(self):
        out = self.add(self.file("c.flac"))
        self.assertEqual((self.music.calls, self.rows()), ([], [str(OWN / "c.flac")]))
        self.assertEqual((out["rows"][0]["im"], self.marked()), (0, []))
        self.assertAlmostEqual(out["rows"][0]["da"], time.time(), delta=60)

    def test_without_music_app(self):
        self.cfg["external_music"] = ""
        out = self.add(self.file("a.mp3"))
        self.assertEqual((self.music.calls, out["results"][0]["music"]), ([], "off"))
        self.assertEqual(self.rows(), [str(OWN / "a.mp3")])
        self.assertGreater(out["rows"][0]["da"], 0)

    def test_origin_survives_a_cleaned_comment(self):
        # Einzelpruefung: die Regel leert den Kommentar VOR dem Aufnehmen, die Herkunft zaehlt trotzdem.
        src = self.file("a.mp3")
        tags.write_tags(src, {"title": "Titel", "artist": "Wer", "comment": "Volumo - purchased at volumo.com"})
        server._Handler._unscanned_paths.add(src)
        self.call("_post_analyse_path", paths=[src])
        tags.write_tags(src, {"comment": ""})
        self.call("_post_analyse_path", paths=[src])
        renamed = self.call("_post_rename", paths=[src])["results"][0]["new_path"]
        self.assertNotEqual(renamed, src)
        out = self.add(renamed)
        self.assertEqual(db.sources_map(self.conn), {out["results"][0]["final"]: "Volumo"})
        self.assertEqual(out["rows"][0]["pu"], "Volumo")

    def test_origin_shown_and_editable_before_adding(self):
        # Einzelpruefung: erkannte Herkunft kommt mit der Zeile, was im Tags-Dialog steht, zaehlt.
        a, b, c = (self.file(n, 3.0 + i) for i, n in enumerate(("a.mp3", "b.mp3", "c.mp3")))
        for p in (a, b):
            tags.write_tags(p, {"comment": "Purchased at Beatport"})
        for p in (a, b, c):
            server._Handler._unscanned_paths.add(p)
            row = self.call("_post_analyse_path", paths=[p])["rows"][0]
            self.assertEqual(row["file_origin"], "" if p == c else "Beatport")
        self.call("_post_track_source", paths=[b], source="")
        self.call("_post_track_source", paths=[c], source="Bandcamp")
        for p, shop in ((a, "Beatport"), (b, ""), (c, "Bandcamp")):     # "neu analysieren" aendert nichts
            self.assertEqual(self.call("_post_analyse_path", paths=[p])["rows"][0]["file_origin"], shop)
        self.assertEqual(db.sources_map(self.conn), {})                  # noch nicht in der Bibliothek
        out = self.add(a, b, c)
        self.assertEqual([r["pu"] for r in out["rows"]], ["Beatport", "", "Bandcamp"])
        self.assertEqual(server._Handler._drop_origins, {})

    def test_origin_only_for_the_original(self):
        paths = [self.file(n, 3.0 + i) for i, n in enumerate(("bitrate.mp3", "neustart.mp3"))]
        for p in paths:
            tags.write_tags(p, {"comment": "Purchased at Beatport"})
            server._Handler._unscanned_paths.add(p)
            self.call("_post_analyse_path", paths=[p])
            self.call("_post_rewrite_drop", path=p, kbps=96)
        server._Handler._drop_origins.pop(paths[1])          # nach einem Neustart: Aenderungsprotokoll
        out = self.add(*paths)
        self.assertEqual([r["pu"] for r in out["rows"]], ["", ""])
        self.assertEqual(db.sources_map(self.conn), {})

    def test_same_audio_only_once(self):
        first = self.file("a.flac")
        self.add(first)
        again = str(shutil.copy2(first, self.src / "anderer Name.flac"))
        out = self.add(again)
        self.assertEqual((out["results"][0]["status"], out["results"][0]["existing"]),
                         ("exists", str(OWN / "a.flac")))
        self.assertEqual((out["count"], out["rows"]), (0, [None]))
        self.assert_consistent(1)

    def test_twins_in_one_call_point_to_the_final_place(self):
        a = self.file("a.mp3")
        out = self.add(a, str(shutil.copy2(a, self.src / "b.mp3")))["results"]
        self.assertEqual([r["status"] for r in out], ["imported", "exists"])
        self.assertEqual(out[1]["existing"], out[0]["final"])
        self.assert_consistent(1)

    def test_library_track_is_not_copied_again(self):
        self.music.mode = "stay"
        at = LIB / "x.mp3"
        shutil.copy2(self.file("x.mp3"), at)
        flac = LIB / "y.flac"
        shutil.copy2(self.file("y.flac", 1.2), flac)
        for p in (at, flac):
            add_track(self.conn, str(p))
        out = self.add(str(at), str(flac))
        self.assertEqual([r["music"] for r in out["results"]], ["added", "unsupported"])
        self.assertTrue(all(r["known"] for r in out["results"]))
        self.assertFalse(OWN.exists())
        self.assertEqual(self.marked(), [str(at)])
        # Der FLAC-Track war schon da: kein neues Hinzugefuegt-Datum.
        self.assertEqual([r["path"] for r in self.conn.execute("SELECT path FROM events")], [str(at)])

    def test_known_track_outside_the_library_goes_to_music(self):
        self.music.mode = "stay"
        src = self.file("a.mp3")
        add_track(self.conn, src)
        self.conn.execute("UPDATE files SET audio_hash = ?", (media.audio_fingerprint(src),))
        self.conn.commit()
        out = self.add(src, pick=False)["results"][0]
        self.assertEqual((out["status"], out["music"], out["final"]), ("imported", "added", src))
        self.assertEqual((self.music.calls, self.marked(), OWN.exists()), ([[src]], [src], False))

    def test_only_authorised_paths(self):
        src = self.file("fremd.mp3")
        out = self.add(src, pick=False)
        self.assertEqual((out["ok"], out["code"]), (False, 404))
        self.assertEqual((self.rows(), self.music.calls, OWN.exists()), ([], [], False))

    def test_double_click_adds_once(self):
        src, out = self.file("a.flac"), []
        server._Handler._unscanned_paths.add(src)
        go = threading.Barrier(2)
        real = server._Handler._authorize_path

        def both_checked(handler, path):
            answer = real(handler, path)
            go.wait(10)
            return answer

        with mock.patch.object(server._Handler, "_authorize_path", both_checked):
            runs = [threading.Thread(target=lambda: out.append(self.add(src, pick=False))) for _ in range(2)]
            for r in runs:
                r.start()
            for r in runs:
                r.join()
        self.assertEqual(sorted(o["results"][0]["status"] for o in out), ["exists", "imported"])
        self.assert_consistent(1)

    def test_music_answers_too_late_but_adds(self):
        for mode in ("copy", "stay"):
            with self.subTest(mode):
                self.setUp()
                self.music.mode = "timeout"
                self.add(self.file("a.mp3"))
                at = str(OWN / "a.mp3")
                items, started = self.adds.watch.call_args.args
                self.assertEqual([(p, own) for p, _, own in items], [(at, True)])
                entries = {p: {"before": b, "trash": own, "started": started} for p, b, own in items}
                self.music.mode = mode
                new = self.music._one(at)[0]
                index = [{"path": str(LIB / "alt.mp3"), "added": 1.0}]
                with mock.patch.object(server.MUSIC_INDEX, "get", lambda age=None: index):
                    # Noch nicht angekommen: weiter warten, nichts anfassen.
                    self.assertEqual(server._MusicLateAdds.check(entries), set())
                    self.assertEqual((self.rows(), self.music.trashed), ([at], []))
                    index.append({"path": new, "added": time.time()})
                    self.assertEqual(server._MusicLateAdds.check(entries), {at})
                self.assertEqual((self.rows(), self.marked()), ([new], [new]))
                self.assert_consistent(1)

    def test_late_check_keeps_a_file_edited_meanwhile(self):
        self.music.mode = "timeout"
        self.add(self.file("a.mp3"))
        at = str(OWN / "a.mp3")
        items, started = self.adds.watch.call_args.args
        self.music.mode = "copy"
        new = self.music._one(at)[0]
        tags.write_tags(at, {"title": "spaeter getaggt"})
        index = [{"pid": "LATE", "path": new, "added": time.time()}]
        with mock.patch.object(server.MUSIC_INDEX, "get", return_value=index):
            done = server._MusicLateAdds.check({p: {"before": b, "trash": own, "started": started}
                                                for p, b, own in items})
        self.assertEqual((done, self.rows(), self.marked()), ({at}, [at], [at]))
        self.assertEqual((self.music.located, self.music.trashed), ([("LATE", at)], [new]))
        self.assertEqual(tags.read_identity(at)["title"], "spaeter getaggt")
        self.assert_consistent(1)

    def test_late_check_leaves_other_audio_alone(self):
        self.music.mode = "timeout"
        self.add(self.file("a.mp3"))
        at = str(OWN / "a.mp3")
        items, started = self.adds.watch.call_args.args
        other = str(shutil.copyfile(make_audio("other.mp3", 3.3), LIB / "a.mp3"))
        with mock.patch.object(server.MUSIC_INDEX, "get", return_value=[{"path": other, "added": time.time()}]):
            done = server._MusicLateAdds.check({p: {"before": b, "trash": own, "started": started}
                                                for p, b, own in items})
        self.assertEqual((done, self.rows(), self.music.trashed, self.marked()), (set(), [at], [], []))

    def test_library_folder_missing(self):
        shutil.rmtree(LIB)
        out = self.add(self.file("a.mp3"))
        self.assertEqual((out["ok"], out["code"]), (False, 409))
        self.assertFalse(LIB.exists())
        self.assertEqual((self.rows(), self.music.calls), ([], []))


class NewFiles(Case):
    def ingest(self, *paths):
        h, sent = server._Handler.__new__(server._Handler), {}
        h._body = lambda *a: json.dumps({"paths": list(paths), "steps": {
            "bpmkey": False, "genremood": False, "rekordbox": False}}).encode()
        h._json = lambda data, *a, **k: sent.update(data)
        h._fail = lambda text, code=400: self.fail(text)
        with mock.patch.object(server.NEW_FILES, "listed", return_value=list(paths)), \
                mock.patch.object(server, "_music_dates_checked", return_value={}), \
                mock.patch.object(server.MUSIC_INDEX, "get", return_value=[]), \
                mock.patch.object(server.jobs, "_fill_covers"):
            h._post_new_files_ingest()
        return sent

    def test_moved_instead_of_copied(self):
        self.music.mode = "move"
        at = shutil.copy2(self.file("a.mp3"), LIB / "a.mp3")
        out = self.ingest(str(at))
        self.assertEqual(self.rows(), [str(MEDIA_DIR / "Interpret" / "a.mp3")])
        self.assertEqual((out["moved"], out["trashed"], self.music.located), (1, 0, []))
        self.assert_consistent(1)

    def test_origin_from_the_single_check_counts(self):
        at = str(shutil.copy2(self.file("a.mp3"), LIB / "a.mp3"))
        server._Handler._unscanned_paths.add(at)
        self.call("_post_track_source", paths=[at], source="SoundCloud")
        out = self.ingest(at)
        self.assertEqual(out["rows"][0]["pu"], "SoundCloud")
        self.assertEqual((list(db.sources_map(self.conn).values()), server._Handler._drop_origins),
                         (["SoundCloud"], {}))

    def test_place_of_another_track_is_left_alone(self):
        # Music.app nennt den Ort eines Tracks, der laengst zur Bibliothek gehoert.
        for name, seconds in (("anderer Ton", 3.3), ("gleicher Ton", 1.0)):
            with self.subTest(name):
                other = str(shutil.copy2(self.file("alt.mp3", seconds), LIB / "alt.mp3"))
                add_track(self.conn, other)
                at = str(shutil.copy2(self.file("a.mp3"), LIB / "a.mp3"))
                with mock.patch.object(media, "music_add", lambda paths: [(other, "")]):
                    self.ingest(at)
                self.assertTrue(os.path.isfile(other) and os.path.isfile(at))
                self.assertEqual((self.music.trashed, self.music.located), ([], []))
                self.assertEqual((self.rows(), self.marked()), ([at, other], []))
                self.conn.execute("DELETE FROM files")
                self.conn.commit()

    def test_waits_for_add_to_library_and_skips_what_it_added(self):
        at = str(shutil.copy2(self.file("a.mp3"), LIB / "a.mp3"))
        out = []
        with server._Handler._add_lock:
            run = threading.Thread(target=lambda: out.append(self.ingest(at)))
            run.start()
            run.join(0.5)
            self.assertTrue(run.is_alive())
            add_track(self.conn, at)
        run.join(10)
        self.assertEqual((out[0]["skipped"], out[0]["rows"], self.music.calls), ([at], [], []))

    def test_flac_stays_where_it_is(self):
        flac = str(shutil.copy2(self.file("a.flac"), LIB / "a.flac"))
        bad = str(shutil.copy2(self.file("b.mp3", 1.2), LIB / "b.mp3"))
        self.music.refuse = {"b.mp3"}
        out = self.ingest(flac, bad)
        self.assertEqual(self.music.calls, [[bad]])
        self.assertEqual((out["music_added"], out["music_error"]), (0, "Dateifehler"))
        self.assertEqual((self.rows(), self.marked()), ([flac, bad], []))


    def test_plan_announces_no_move_for_flac(self):
        h, sent = server._Handler.__new__(server._Handler), {}
        h._json = lambda data, *a, **k: sent.update(data)
        paths = [str(LIB / "a.flac"), str(LIB / "b.mp3")]
        with mock.patch.object(server.NEW_FILES, "snapshot", return_value={"paths": paths}), \
                mock.patch.object(server._Handler, "_music_media_root", return_value=str(MEDIA_DIR)):
            h._get_new_files_plan()
        self.assertEqual((sent["paths"], sent["outside_media"]), (paths, paths[1:]))


class ConvertAndStems(Case):
    def test_converted_copy_leaves_no_second_file(self):
        at = str(shutil.copy2(self.file("a.flac"), LIB / "a.flac"))
        add_track(self.conn, at)
        out = self.call("_post_convert", paths=[at], target=server.convert_mod.TARGET_MP3_320)["results"][0]
        self.assertEqual((out["status"], out["music_relinked"], out.get("music_error")), ("converted", True, None))
        self.assertEqual(self.marked(), self.rows())
        self.assert_consistent(1)

    def test_converted_but_music_refuses(self):
        self.music.mode = "refuse"
        at = str(shutil.copy2(self.file("a.flac"), LIB / "a.flac"))
        add_track(self.conn, at)
        out = self.call("_post_convert", paths=[at], target=server.convert_mod.TARGET_MP3_320)["results"][0]
        self.assertEqual((out["music_relinked"], out["music_error"], self.marked()), (False, "Dateifehler", []))
        self.assert_consistent(1)

    def approve(self):
        stem = self.file("stem.mp3", 2.1)
        tags.write_tags(stem, {"title": "T", "comment": "Purchased at Beatport.com"})
        stem = str(shutil.copy2(stem, LIB / "stem.mp3"))
        jobs = mock.Mock(state={"path": str(LIB / "haupt.mp3"), "previews": {}})
        jobs.finalize.return_value = {"path": stem}
        with mock.patch.object(server.stemjob_mod, "JOBS", jobs):
            return self.call("_post_stems_approve", job="j", kind="acapella")

    def test_stem_has_no_origin(self):
        out = self.approve()
        self.assertEqual((out["music"], db.sources_map(self.conn)), (True, {}))
        self.assertEqual(self.marked(), self.rows())
        self.assert_consistent(1)
        # Auch nach einem erneuten Einlesen (Aenderungsprotokoll).
        own = server.audit_log.reencoded_paths(self.cfg, server.audit_log.NOT_ORIGINAL)
        self.assertIn(self.rows()[0], own)

    def test_stem_too_late_is_checked_again(self):
        self.music.mode = "timeout"
        out = self.approve()
        self.assertIn("nicht rechtzeitig", out["music"])
        self.assertEqual(self.marked(), [])
        self.adds.watch.assert_called_once()


class Place(Case):
    def test_companion_file_is_refused(self):
        src = self.file("a.mp3")
        os.rename(src, self.src / "._a.mp3")
        with self.assertRaises(placement.PlacementError):
            placement.place(str(self.src / "._a.mp3"), self.cfg)
        self.assertEqual(list(OWN.iterdir()), [])

    def test_name_taken_and_no_leftovers(self):
        a = self.file("a.mp3")
        self.assertEqual([placement.place(a, self.cfg) for _ in range(3)],
                         [str(OWN / n) for n in ("a.mp3", "a 2.mp3", "a 3.mp3")])
        self.assertEqual(len(list(OWN.iterdir())), 3)

    def test_failure_leaves_nothing_behind(self):
        a = self.file("a.mp3")
        for target in ("app.placement._copy", "app.placement.os.replace"):
            with self.subTest(target), mock.patch(target, side_effect=OSError(28, "Kein Platz")):
                with self.assertRaises(placement.PlacementError):
                    placement.place(a, self.cfg)
                self.assertEqual(list(OWN.iterdir()), [])
        self.assertTrue(os.path.isfile(a))

    def test_copy_without_clone(self):
        a = self.file("a.mp3")
        with mock.patch.object(placement.safewrite, "clone_file", return_value=18):
            at = placement.place(a, self.cfg)
        self.assertEqual(Path(at).read_bytes(), Path(a).read_bytes())
        self.assertEqual(os.stat(at).st_mtime_ns, os.stat(a).st_mtime_ns)

    def test_locked_original(self):
        a = self.file("a.mp3")
        os.chmod(a, 0o444)
        os.chflags(a, stat.UF_IMMUTABLE)
        try:
            at = placement.place(a, self.cfg)
        finally:
            os.chflags(a, 0)
        self.assertTrue(os.access(at, os.W_OK))
        os.unlink(at)

    def test_folder_must_be_usable(self):
        with self.assertRaises(placement.PlacementError):
            placement.folder({**self.cfg, "exclude_dirs": ["TrackTab"]})
        with self.assertRaises(placement.PlacementError):
            placement.folder({**self.cfg, "library_paths": []})
        OWN.write_text("x")
        with self.assertRaises(placement.PlacementError):
            placement.folder(self.cfg)

    def test_cleanup_removes_only_old_own_leftovers(self):
        OWN.mkdir()
        part = OWN / f".tracktab-{'a' * 32}.part"
        other = OWN / ".tracktab-notiz.part"
        for p in (part, other):
            p.write_text("x")
        self.assertEqual(placement.cleanup(self.cfg), 0)
        with mock.patch.object(placement, "_PART_AGE_S", -1.0):
            self.assertEqual(placement.cleanup(self.cfg), 1)
        self.assertEqual([p.name for p in OWN.iterdir()], [other.name])


class FlacAndMusic(unittest.TestCase):
    def test_flac_is_never_matched_by_title(self):
        rows = [{"path": "/m/a.flac", "title": "A"}, {"path": "/m/b.flac", "title": "B"}]
        with mock.patch.object(media, "music_added_dates_for",
                               side_effect=AssertionError("Titelsuche fuer FLAC")):
            self.assertEqual(server._music_dates_checked(rows, {"/m/a.flac"}), {"/m/a.flac": None})

    def test_single_check_does_not_search_flac(self):
        paths, asked, sent = ["/m/a.flac", "/m/a.mp3"], [], {}
        h = server._Handler.__new__(server._Handler)
        h._body = lambda *a: json.dumps({"paths": paths, "extra_checks": True}).encode()
        h._json = lambda data, *a, **k: sent.update(data)
        h._authorize_path = lambda p: (None, True)
        cfg = {**config.load(), "external_music": "Music", "external_rekordbox": ""}

        def dates(items):
            asked.extend(p for p, _ in items)
            return {p: 5.0 for p, _ in items}

        with mock.patch.object(server.cfgmod, "load", lambda *a, **k: cfg), \
                mock.patch.object(server.os, "stat"), \
                mock.patch("app.analyzer.analyse_file", lambda job, **k: {"path": job[0], "title": "A", "status": "ok"}), \
                mock.patch.object(server.coverfill, "fill_cover_for_untracked", return_value=False), \
                mock.patch.object(media, "music_added_dates_for", dates):
            h._post_analyse_path()
        self.assertEqual(asked, ["/m/a.mp3"])

    def test_playlist_sync_leaves_flac_out(self):
        out = playlistsync.merge("playlist", ["a.mp3", "b.flac"], {"music": ["a.mp3"]},
                                 {"tracktab": {"a.mp3", "b.flac"}, "music": {"a.mp3", "b.flac"}}, {},
                                 {"music": {"b.flac"}})
        self.assertEqual(out["items"], ["a.mp3", "b.flac"])
        self.assertEqual(out["music"], {"add": [], "remove": []})
        self.assertEqual(out["tracktab"], {"add": [], "remove": []})

    def test_no_answer_is_a_timeout_not_a_refusal(self):
        done = subprocess.CompletedProcess([], 0, b"timeout\n", b"")
        with mock.patch.object(media.subprocess, "run", return_value=done) as run:
            with self.assertRaises(subprocess.TimeoutExpired):
                media.music_add(["/m/a.mp3"])
        target = BASE / "hinzufuegen.scpt"
        built = subprocess.run(["osacompile", "-o", str(target), "-e", run.call_args.args[0][2]], capture_output=True)
        self.assertEqual((built.returncode, built.stderr), (0, b""))

    def test_answer_of_the_script(self):
        text = "/m/a.mp3\x1f\x1e\x1fFehler\nmit Umbruch\x1e\x1f\n"
        self.assertEqual(media.parse_music_add(text, 4)[:3],
                         [("/m/a.mp3", ""), ("", "Fehler mit Umbruch"), ("", "")])
        self.assertTrue(media.parse_music_add(text, 4)[3][1])


if __name__ == "__main__":
    unittest.main()
