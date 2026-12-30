"""Umzug (migrate.py): Pfade umschreiben, zuordnen, einsetzen, Rekordbox; dazu die
Schutzregeln, die nach einem Umzug nichts verloren gehen lassen."""
import http.client
import json
import os
import shutil
import sqlite3
import subprocess
import tempfile
import time
import threading
import unicodedata
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from app import cli, access, audit_log, backupapi, config, db, fullbackup as fb, jobs, media, migrate, rblibrary, server, settings, taganomaly
from tests import BASE, make_audio
from tests.test_fullbackup import OPTS, OUTSIDE
from tests.test_store import add_track

OLD = OUTSIDE / "alt" / "Music"
NEW = OUTSIDE / "neu" / "Dokumente" / "Music"


def wipe(conn):
    for table in dict.fromkeys(t for t, _c in db.PATH_COLUMNS):
        conn.execute(f"DELETE FROM {table}")
    conn.commit()


class MovePaths(unittest.TestCase):
    def setUp(self):
        self.conn = db.connect(config.load())
        wipe(self.conn)
        self.addCleanup(lambda: (wipe(self.conn), self.conn.close()))

    def paths(self, table, col="path"):
        return sorted(r[0] for r in self.conn.execute(f"SELECT {col} FROM {table}"))

    def test_every_path_column_is_listed(self):
        """Neue Tabelle mit Pfad? Dann nach db.PATH_COLUMNS, sonst bleibt sie beim Umzug liegen."""
        found = set()
        for (table,) in self.conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'"):
            for row in self.conn.execute(f"PRAGMA table_info({table})"):
                if row["name"] == "path" or row["name"].endswith("_path"):
                    found.add((table, row["name"]))
        old_bridge = {("favorites", "path"), ("solved", "path")}
        self.assertEqual(found - old_bridge, set(db.PATH_COLUMNS))

    def test_chain_does_not_overwrite(self):
        for name in "abc":
            add_track(self.conn, f"/{name}", title=name)
        self.assertEqual(db.move_paths(self.conn, {"/a": "/b", "/b": "/c", "/c": "/a"}), 3)
        self.assertEqual({r["path"]: r["title"] for r in self.conn.execute("SELECT path, title FROM files")},
                         {"/b": "a", "/c": "b", "/a": "c"})

    def test_all_columns_move(self):
        add_track(self.conn, "/alt/x")
        self.conn.execute("INSERT INTO events (ts, kind, path) VALUES (1, 'play', '/alt/x'), (2, 'play', '/alt/x')")
        self.conn.execute("INSERT INTO rekordbox_pending VALUES ('/alt/x', 1, '/alt/frueher')")
        self.conn.execute("INSERT INTO rekordbox_stem_pending VALUES ('/alt/x', '/alt/x', 1)")
        self.conn.execute("INSERT INTO playlist_items VALUES ('p', '/alt/x', 0, 1), ('q', '/alt/x', 0, 1)")
        db.move_paths(self.conn, {"/alt/x": "/neu/x", "/alt/frueher": "/neu/frueher"})
        for table, col in db.PATH_COLUMNS:
            self.assertFalse([p for p in self.paths(table, col) if p.startswith("/alt")], (table, col))
        self.assertEqual(len(self.paths("events")), 2)
        self.assertEqual(self.paths("rekordbox_pending", "prior_path"), ["/neu/frueher"])

    def test_two_tracks_on_one_file_are_refused(self):
        add_track(self.conn, "/a")
        add_track(self.conn, "/b")
        with self.assertRaises(ValueError):
            db.move_paths(self.conn, {"/a": "/x", "/b": "/x"})
        self.assertEqual(self.paths("files"), ["/a", "/b"])

    def test_new_timestamp_keeps_the_waveform(self):
        add_track(self.conn, "/a")
        self.conn.execute("INSERT INTO waveform VALUES ('/a', 1.0, '[]', 1)")
        db.move_paths(self.conn, {"/a": "/b"}, {"/b": (1, 99.0)})
        self.assertTrue(db.is_current(db.cached_keys(self.conn), "/b", 1, 99.0))
        self.assertEqual(self.conn.execute("SELECT mtime FROM waveform").fetchone()[0], 99.0)


class Guards(unittest.TestCase):
    def setUp(self):
        self.conn = db.connect(config.load())
        wipe(self.conn)
        self.addCleanup(lambda: (wipe(self.conn), self.conn.close()))
        for n in range(60):
            add_track(self.conn, f"/lib/{n}")

    def test_empty_rekordbox_keeps_the_ids(self):
        full = {f"/lib/{n}": str(n) for n in range(60)}
        db.sync_rekordbox_presence(self.conn, full)
        self.assertEqual(db.sync_rekordbox_presence(self.conn, {"/demo": "900"}), 0)
        self.assertEqual(len(db.rekordbox_content_ids(self.conn)), 60)
        del full["/lib/3"]                             # einzeln entfernt: ID weg wie bisher
        db.sync_rekordbox_presence(self.conn, full)
        self.assertEqual(len(db.rekordbox_content_ids(self.conn)), 59)

    def test_a_big_cleanup_in_rekordbox_needs_a_confirmation(self):
        full = {f"/lib/{n}": str(n) for n in range(60)}
        db.sync_rekordbox_presence(self.conn, full)
        self.assertEqual(db.rekordbox_kept_ids(self.conn, full), 0)
        rest = {f"/lib/{n}": str(n) for n in range(20)}
        for confirmed in (0, 39):                      # nicht oder etwas anderes bestaetigt
            db.sync_rekordbox_presence(self.conn, rest, confirmed)
            self.assertEqual(db.rekordbox_kept_ids(self.conn, rest), 40)
        db.sync_rekordbox_presence(self.conn, rest, 40)
        self.assertEqual(len(db.rekordbox_content_ids(self.conn)), 20)
        self.assertEqual(db.rekordbox_kept_ids(self.conn, rest), 0)

    def test_the_sync_reports_what_it_kept_until_it_is_confirmed(self):
        db.sync_rekordbox_presence(self.conn, {f"/lib/{n}": str(n) for n in range(60)})
        handler = server._Handler.__new__(server._Handler)
        kept = []
        for body in (b"{}", b'{"confirmed_loss": 40}'):
            with mock.patch.object(server.rekordbox_mod, "collection_ids",
                                   return_value={f"/lib/{n}": str(n) for n in range(20)}), \
                    mock.patch.object(handler, "_body", return_value=body, create=True), \
                    mock.patch.object(handler, "_json", create=True) as answer:
                handler._post_rekordbox_sync()
            kept.append(answer.call_args.args[0]["kept"])
        self.assertEqual(kept, [40, 0])

    def test_excluded_folder_follows_the_innermost_library_folder(self):
        base = Path(tempfile.mkdtemp(dir=BASE))
        self.addCleanup(shutil.rmtree, base, True)
        for name in ("N/M", "V/Techno/Alt"):
            (base / name).mkdir(parents=True)
        roots = [{"old": "/M", "new": str(base / "N/M")}, {"old": "/M/Techno", "new": str(base / "V/Techno")}]
        text = json.dumps({"exclude_dirs": ["/M/Techno/Alt", "/M/Weg", "Ableton"]})
        values, dropped = migrate.new_settings({}, text, roots, ["", ""])
        self.assertEqual(values["exclude_dirs"], [str(base / "V/Techno/Alt"), "Ableton"])
        self.assertEqual(dropped, ["/M/Weg"])

    def test_reimported_music_keeps_the_added_date(self):
        dates = {f"/lib/{n}": 1000.0 + n for n in range(60)}
        db.sync_music_added(self.conn, dates)
        db.sync_music_added(self.conn, {})
        self.assertEqual(db.music_added_map(self.conn), dates)
        db.sync_music_added(self.conn, {p: 9e8 for p in dates})
        self.assertEqual(db.music_added_map(self.conn), dates)
        db.sync_music_added(self.conn, {**dates, "/lib/1": 9e8})   # einzeln neu: gilt
        self.assertEqual(db.music_added_map(self.conn)["/lib/1"], 9e8)

    def test_prune_warns(self):
        cfg = config.load()
        self.assertTrue(jobs.prune_risk(self.conn, cfg)["risky"])
        self.conn.execute("DELETE FROM files WHERE path NOT IN ('/lib/1', '/lib/2')")
        self.assertFalse(jobs.prune_risk(self.conn, cfg)["risky"])
        away = {**cfg, "library_paths": ["/lib"]}
        self.assertEqual(jobs.prune_risk(self.conn, away)["offline"], ["/lib"])


PLAN = {"id": "bp_test", "name": "Ziel", "folder": str(OUTSIDE / "ziel"), "interval": "off", "keep": 3,
        "rekordbox": False, "music": True, "training": False}


class Move(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audio = [make_audio(f"quelle/{n}.mp3", 1.0 + n, "-b:a", "128k") for n in range(5)]
        cls.hashes = [media.audio_fingerprint(str(p)) for p in cls.audio]

    def setUp(self):
        for base in (OLD.parent, NEW.parents[1], OUTSIDE / "ziel"):
            shutil.rmtree(base, ignore_errors=True)
        (OUTSIDE / "ziel").mkdir()
        self.local = config.local_config_path().read_text("utf-8")
        self.addCleanup(self.reset)
        settings.import_local({"library_paths": [str(OLD)], "fullbackup_plans": [PLAN],
                               "external_mik": "/Applications/Gibt Es Nicht.app", "backup_keep": 7}, merge=True)
        self.cfg = fb.plan_cfg(config.load(), PLAN["id"])
        fb._VOLUME_CACHE.clear()
        self.conn = db.connect(self.cfg)
        wipe(self.conn)
        self.names = ["a/eins.mp3", unicodedata.normalize("NFD", "ü/zwei.mp3"), "b/drei.mp3", "b/vier.mp3"]
        for n, name in enumerate(self.names):
            goal = OLD / name
            goal.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(self.audio[n], goal)
            st = goal.stat()
            add_track(self.conn, str(goal), title=f"T{n}", audio_hash=self.hashes[n], duration_s=1.0 + n)
            self.conn.execute("UPDATE files SET size = ?, mtime = ? WHERE path = ?",
                              (st.st_size, st.st_mtime, str(goal)))
        self.conn.execute("INSERT INTO playlist_items VALUES ('p', ?, 0, 1)", (str(OLD / "a/eins.mp3"),))
        self.conn.execute("INSERT INTO rekordbox_ids VALUES (?, '77', 1)", (str(OLD / "a/eins.mp3"),))
        self.conn.commit()

    def reset(self):
        migrate.finish(self.cfg)
        self.conn.close()
        conn = db.connect(self.cfg)
        wipe(conn)
        conn.close()
        for p in BASE.glob("config.local.yaml.vor-umzug-*"):
            p.unlink()
        fb._state_path(self.cfg).unlink(missing_ok=True)
        config.atomic_write_text(config.local_config_path(), self.local)
        config.reload()

    def packed(self, music=True):
        """Backup auf dem 'alten Mac', danach dessen Musik und Datenbank weg."""
        self.conn.close()
        folder = Path(fb.run(self.cfg, {**OPTS, "music": music})["folder"])
        return folder

    def wipe_old(self):
        shutil.rmtree(OLD.parent)
        self.conn = db.connect(self.cfg)
        wipe(self.conn)

    def titles(self):
        # Neu verbinden: apply() tauscht die Datei aus.
        self.conn.close()
        self.conn = db.connect(self.cfg)
        return {r["path"]: r["title"] for r in self.conn.execute("SELECT path, title FROM files")}

    def test_full_round_trip_with_music(self):
        folder = self.packed()
        self.wipe_old()
        NEW.parent.mkdir(parents=True)
        data = migrate.prepare(self.cfg, migrate.inspect(str(OUTSIDE / "ziel")))
        self.assertTrue(migrate.active(self.cfg))
        self.assertEqual((data["roots"][0]["old"], data["roots"][0]["count"], data["roots"][0]["new"]),
                         (str(OLD), 4, ""))
        copied = migrate.copy_music(self.cfg, 0, str(NEW.parent))
        self.assertEqual((copied["copied"], copied["target"]), (4, str(NEW)))
        self.assertEqual(migrate.match(self.cfg)["same"], 4)
        report = migrate.apply(self.cfg)
        self.assertEqual((report["open"], report["problems"]), (0, []))
        self.assertEqual(report["dropped"], ["/Applications/Gibt Es Nicht.app"])
        self.assertEqual(sorted(self.titles().values()), ["T0", "T1", "T2", "T3"])
        for path in self.titles():
            self.assertTrue(os.path.isfile(path) and path.startswith(str(NEW)), path)
        moved = str(NEW / "a/eins.mp3")
        self.assertEqual(self.conn.execute("SELECT path FROM playlist_items").fetchone()[0], moved)
        self.assertEqual(db.rekordbox_content_ids(self.conn), {moved: "77"})
        self.assertEqual(audit_log.move_chain(self.cfg).get(str(OLD / "a/eins.mp3")), moved)
        new_cfg = config.load()
        self.assertEqual(new_cfg["library_paths"], [str(NEW)])
        self.assertEqual((new_cfg["external_mik"], new_cfg["backup_keep"]), ("", 7))
        self.assertEqual(new_cfg["fullbackup_plans"], [PLAN])
        # Nichts muss neu gemessen werden.
        keys = db.cached_keys(self.conn)
        for path in self.titles():
            st = os.stat(path)
            self.assertTrue(db.is_current(keys, path, st.st_size, st.st_mtime))
        migrate.finish(self.cfg)
        self.assertFalse(migrate.active(self.cfg))
        self.assertTrue(fb.verify(folder)["ok"])       # das Backup blieb unberuehrt

    def test_one_time_backup_next_to_a_plan_can_be_read(self):
        self.packed()
        folder = Path(fb.run_once(self.cfg, str(OUTSIDE / "ziel"), OPTS)["folder"])
        self.conn = db.connect(self.cfg)
        # Gleicher Mac: kein "mehrere Macs", es gilt das juengste vollstaendige.
        for chosen in (OUTSIDE / "ziel", folder.parent, folder):
            info = migrate.inspect(str(chosen))
            self.assertEqual((info["set"], info["music"]), (str(folder), str(folder.parent / "Files")))
        (folder.parent / fb.OWNER).write_text('{"id": "anderer"}')
        with self.assertRaises(migrate.MoveError) as caught:
            migrate.inspect(str(OUTSIDE / "ziel"))
        self.assertEqual(caught.exception.code, "several_macs")

    def test_leftover_row_at_the_new_place_does_not_block(self):
        old, new = str(OLD / "a/eins.mp3"), str(NEW / "a/eins.mp3")
        for path, plays in ((old, 5), (new, 1)):       # am neuen Ort: aufgeraeumter Track, Nutzerdaten stehen noch
            self.conn.execute("INSERT INTO dj_track (path, ts) VALUES (?, ?)", (path, plays))
            self.conn.execute("INSERT INTO user_tags (path, tag) VALUES (?, 'x')", (path,))
        self.conn.execute("INSERT INTO user_tags (path, tag) VALUES (?, 'nur hier')", (new,))
        self.conn.commit()
        self.packed(music=False)
        shutil.copytree(OLD, NEW)
        self.wipe_old()
        migrate.prepare(self.cfg, migrate.inspect(str(OUTSIDE / "ziel")))
        migrate.set_root(self.cfg, 0, str(NEW))
        migrate.match(self.cfg)
        migrate.apply(self.cfg)
        self.assertEqual(len(self.titles()), 4)
        self.assertEqual([tuple(r) for r in self.conn.execute("SELECT path, ts FROM dj_track")], [(new, 5)])

    def test_a_vanishing_track_still_stops_the_move(self):
        self.packed(music=False)
        shutil.copytree(OLD, NEW)
        self.wipe_old()
        migrate.prepare(self.cfg, migrate.inspect(str(OUTSIDE / "ziel")))
        migrate.set_root(self.cfg, 0, str(NEW))
        migrate.match(self.cfg)
        path = migrate.folder(self.cfg) / "match.json"
        found = json.loads(path.read_text())
        # Ein Track zoege auf den Platz eines anderen, der selbst stehen bleibt.
        found["moves"] = {str(OLD / "a/eins.mp3"): str(OLD / "b/drei.mp3")}
        path.write_text(json.dumps(found))
        with self.assertRaises(migrate.MoveError) as caught:
            migrate.apply(self.cfg)
        self.assertEqual(caught.exception.code, "count")

    def test_path_rules_of_smart_playlists_move(self):
        def rule(value, op="starts", field="p"):
            return {"field": field, "op": op, "value": value}
        lists = {"ordner": [rule(str(OLD / "a") + "/"), rule("Techno", field="ge")],
                 "datei": [rule(str(OLD / "a/eins.mp3"), "is")],
                 "fremd": [rule("/Volumes/Gibt Es Nicht/x")],
                 "stueck": [rule("eins.mp3", "ends")]}
        for name, rules in lists.items():
            self.conn.execute("INSERT INTO playlists (id, kind, name, rules) VALUES (?, 'smart', ?, ?)",
                              (name, name, json.dumps({"match": "all", "rules": rules})))
        self.addCleanup(lambda: (self.conn.execute("DELETE FROM playlists WHERE kind = 'smart' AND id IN "
                                                   "('ordner', 'datei', 'fremd', 'stueck')"), self.conn.commit()))
        self.conn.commit()
        self.packed(music=False)
        shutil.copytree(OLD, NEW)
        self.wipe_old()
        migrate.prepare(self.cfg, migrate.inspect(str(OUTSIDE / "ziel")))
        migrate.set_root(self.cfg, 0, str(NEW))
        migrate.match(self.cfg)
        self.assertEqual(migrate.apply(self.cfg)["rules_open"], ["fremd"])
        self.titles()                                  # neu verbinden
        now = {r["id"]: [x["value"] for x in json.loads(r["rules"])["rules"]]
               for r in self.conn.execute("SELECT id, rules FROM playlists WHERE kind = 'smart'") if r["id"] in lists}
        self.assertEqual(now, {"ordner": [str(NEW / "a") + "/", "Techno"], "datei": [str(NEW / "a/eins.mp3")],
                               "fremd": ["/Volumes/Gibt Es Nicht/x"], "stueck": ["eins.mp3"]})

    def test_rule_paths_are_never_guessed(self):
        pairs, home = [("/Users/alt/Music/Set", "/Volumes/X/Music/Set")], ["/Users/alt", "/Users/gibtesnicht"]
        for value, goal in {"/Users/alt/Music/Set": "/Volumes/X/Music/Set", "/Users/alt/Music/": "/Volumes/X/Music/",
                            "/Users/alt": "/Volumes/X", "/Users/alt/Desktop": None}.items():
            self.assertEqual(migrate._rule_path(value, pairs, home, {}), goal, value)
        self.assertIsNone(migrate._rule_path("/Users/alt/Music", [("/Users/alt/Music/Set", "/Volumes/X/Anders")], home, {}))

    def test_settings_error_is_reported_and_the_lock_ends_before_copying(self):
        self.packed()
        self.wipe_old()
        NEW.mkdir(parents=True)
        migrate.prepare(self.cfg, migrate.inspect(str(OUTSIDE / "ziel")))
        migrate.copy_music(self.cfg, 0, str(NEW.parent))
        migrate.match(self.cfg)
        lock, held = threading.Lock(), []
        with mock.patch.object(settings, "import_local", side_effect=OSError("schreibgeschuetzt")), \
                mock.patch.object(migrate, "_add_tree", lambda *a: held.append(lock.locked())):
            report = migrate.apply(self.cfg, with_settings=False, confirm_missing=True, lock=lock)
        self.assertIn("schreibgeschuetzt", report["problems"][0])
        self.assertTrue(held)
        self.assertNotIn(True, held)

    def test_apply_and_abort_never_overlap(self):
        api = backupapi.BackupApi()
        api._payload = {}
        api._rekordbox_lock = threading.Lock()
        steps = ("finish", "apply", "resolve", "rekordbox_apply", "match", "prepare")
        calls = (api._post_migrate_finish, api._post_migrate_apply, api._post_migrate_resolve,
                 api._post_migrate_rekordbox_apply, api._post_migrate_match, api._post_migrate_prepare)
        mocks = {name: mock.patch.object(migrate, name).start() for name in steps}
        self.addCleanup(mock.patch.stopall)
        mock.patch.object(backupapi, "_MOVE_WAIT", 0).start()
        mock.patch.object(backupapi.BackupApi, "_move_source", {}).start()
        api._scan_busy = lambda: False

        def refused():
            for call in calls:
                with self.assertRaises(fb.BackupError) as caught:
                    call()
                self.assertEqual(caught.exception.code, "move_busy", call.__name__)
        with backupapi._MOVE_LOCK:
            refused()
        # Umgekehrt: solange ein Schritt als Job laeuft, kommt auch keiner herein.
        go = threading.Event()
        self.addCleanup(go.set)
        self.assertTrue(fb.JOB.start("migrate", lambda p, c: go.wait(10) and {}, self.cfg))
        refused()
        go.set()
        fb.JOB._thread.join(10)
        self.assertEqual([n for n, m in mocks.items() if m.called], [])
        self.assertFalse(backupapi._MOVE_LOCK.locked())

    def test_a_finished_move_stays_finished(self):
        self.packed(music=False)
        migrate.prepare(self.cfg, migrate.inspect(str(OUTSIDE / "ziel")))
        migrate.finish(self.cfg)
        with self.assertRaises(migrate.MoveError):
            migrate._save(self.cfg, rekordbox={"updated": 1})
        self.assertFalse(migrate.active(self.cfg))

    def test_folder_choice_belongs_to_its_move(self):
        self.packed(music=False)
        info = migrate.inspect(str(OUTSIDE / "ziel"))
        migrate.prepare(self.cfg, info)
        api = backupapi.BackupApi()
        api._payload = {"index": 0}

        def choose(_title):                             # inzwischen: beendet und neu begonnen
            migrate.finish(self.cfg)
            migrate.prepare(self.cfg, info)
            return [str(OUTSIDE / "ziel")]
        with mock.patch.object(media, "choose_folders", choose), mock.patch.object(migrate, "set_root") as root, \
                self.assertRaises(fb.BackupError):
            api._post_migrate_root()
        self.assertFalse(root.called)

    def test_swapped_database_is_checked_again(self):
        marker = taganomaly.marker_path(self.cfg)
        self.addCleanup(lambda: marker.unlink(missing_ok=True))
        self.packed(music=False)
        marker.write_text(json.dumps({"stamp": taganomaly.stamp(self.cfg)}))
        migrate.prepare(self.cfg, migrate.inspect(str(OUTSIDE / "ziel")))
        migrate.set_root(self.cfg, 0, str(OLD))
        migrate.match(self.cfg)
        self.assertTrue(marker.exists())                # bis dahin gilt der alte Stand
        migrate.apply(self.cfg)
        self.assertFalse(marker.exists())
        server._recheck_tags_if_new(self.cfg, 0)
        self.assertEqual(json.loads(marker.read_text())["total"], 4)

    def test_terminal_leaves_the_database_alone_while_moving(self):
        for argv in (["scan"], ["reclassify"], ["recheck-tags"], ["backup", "restore", "x.db"]):
            args = cli.build_parser().parse_args(argv)
            with mock.patch.object(migrate, "active", return_value=True), \
                    mock.patch.object(db, "connect") as connect, mock.patch.object(cli.console, "print"):
                self.assertEqual(args.func(args), 0 if argv == ["scan"] else 1)
            self.assertFalse(connect.called, argv)

    def test_a_running_scan_blocks_the_swap(self):
        api = backupapi.BackupApi()
        api._payload, api._scan_busy = {}, lambda: True
        with self.assertRaises(fb.BackupError) as caught:
            api._post_migrate_apply()
        self.assertEqual(caught.exception.code, "scan")
        handler = server._Handler.__new__(server._Handler)
        handler._body, handler._fail = lambda _n: b"{}", mock.Mock()
        with mock.patch.object(fb.JOB, "is_running", return_value=True), \
                mock.patch.dict(fb.JOB.state, kind="migrate"), mock.patch.object(server.SCAN, "start") as start:
            handler._post_scan()
        self.assertEqual((handler._fail.call_args.args[1], start.called), (409, False))

    def test_changed_renamed_and_missing_files(self):
        self.packed(music=False)
        shutil.copytree(OLD, NEW)
        self.wipe_old()
        # eins: nur Tags geaendert; zwei: umbenannt; drei: andere Aufnahme; vier: weg
        one = NEW / "a/eins.mp3"
        subprocess.run([media.ffmpeg_path(), "-v", "error", "-y", "-i", str(one), "-c", "copy", "-metadata",
                        "title=Neuer Titel", str(NEW / "a/x.mp3")], check=True)
        os.replace(NEW / "a/x.mp3", one)
        os.rename(NEW / self.names[1], NEW / "anders.mp3")
        shutil.copyfile(self.audio[4], NEW / "b/drei.mp3")
        (NEW / "b/vier.mp3").unlink()
        migrate.prepare(self.cfg, migrate.inspect(str(OUTSIDE / "ziel")))
        migrate.set_root(self.cfg, 0, str(NEW))
        result = migrate.match(self.cfg)
        self.assertEqual({k: result[k] for k in ("same", "retagged", "moved", "review", "missing")},
                         {"same": 0, "retagged": 1, "moved": 1, "review": 1, "missing": 1})
        self.assertEqual(migrate.details(self.cfg)["review"][0]["why"], "changed")
        with self.assertRaises(migrate.MoveError) as caught:
            migrate.apply(self.cfg)
        self.assertEqual(caught.exception.code, "many_missing")
        self.assertEqual(self.titles(), {})            # noch nichts angefasst
        migrate.resolve(self.cfg, {str(OLD / "b/drei.mp3"): "/etc/hosts"})     # nicht angeboten
        self.assertEqual(migrate.session(self.cfg)["decided"], {})
        migrate.apply(self.cfg, confirm_missing=True)
        self.assertEqual(self.titles(), {
            str(one): "Neuer Titel", str(NEW / "anders.mp3"): self.titles()[str(NEW / "anders.mp3")],
            str(OLD / "b/drei.mp3"): "T2", str(OLD / "b/vier.mp3"): "T3"})

    def test_folder_inside_another_still_matches(self):
        settings.import_local({"library_paths": [str(OLD), str(OLD / "b")]}, merge=True)
        self.cfg = fb.plan_cfg(config.load(), PLAN["id"])
        self.packed(music=False)
        shutil.copytree(OLD, NEW)
        self.wipe_old()
        data = migrate.prepare(self.cfg, migrate.inspect(str(OUTSIDE / "ziel")))
        for index, root in enumerate(data["roots"]):
            migrate.set_root(self.cfg, index, str(NEW / os.path.relpath(root["old"], OLD)))
        result = migrate.match(self.cfg)
        self.assertEqual((result["same"], result["moved"], result["review"], result["missing"]), (4, 0, 0, 0))

    def test_confirmed_other_recording_is_measured_again(self):
        old, new = str(OLD / "b/drei.mp3"), str(NEW / "b/drei.mp3")
        for path in (old, str(OLD / "a/eins.mp3")):
            self.conn.execute("INSERT INTO phrases (path, phrases, ts) VALUES (?, '[]', 1)", (path,))
        self.conn.commit()
        self.packed(music=False)
        shutil.copytree(OLD, NEW)
        self.wipe_old()
        shutil.copyfile(self.audio[4], new)
        migrate.prepare(self.cfg, migrate.inspect(str(OUTSIDE / "ziel")))
        migrate.set_root(self.cfg, 0, str(NEW))
        migrate.match(self.cfg)
        migrate.resolve(self.cfg, {old: new})
        migrate.apply(self.cfg)
        self.assertEqual(migrate.session(self.cfg)["remeasure"], [new])
        self.assertIn(new, self.titles())
        self.assertEqual([r[0] for r in self.conn.execute("SELECT path FROM phrases")], [str(NEW / "a/eins.mp3")])
        st = os.stat(new)
        self.assertFalse(db.is_current(db.cached_keys(self.conn), new, st.st_size, st.st_mtime))
        # Nach dem Beenden misst der Server genau diese Datei.
        handler, done = server._Handler.__new__(server._Handler), threading.Event()
        with mock.patch.object(server._Handler, "_rebuild"), mock.patch.object(handler, "_json", create=True), \
                mock.patch.object(server.FSWATCH, "refresh"), mock.patch.object(server.NEW_FILES, "reconcile"), \
                mock.patch.object(server.NEW_FILES_RELINK, "kick", side_effect=done.set):
            handler._post_migrate_finish()
            self.assertTrue(done.wait(60))
        row = self.conn.execute("SELECT audio_hash FROM files WHERE path = ?", (new,)).fetchone()
        self.assertEqual(row[0], self.hashes[4])
        self.assertTrue(db.is_current(db.cached_keys(self.conn), new, st.st_size, st.st_mtime))
        # Eine Seite, die erst danach zum ersten Mal fragt, bekommt die neue Zeile trotzdem.
        self.addCleanup(setattr, server.NEW_FILES_RELINK, "remeasured", ())
        with mock.patch.object(handler, "_query", return_value={}, create=True), \
                mock.patch.object(handler, "_json", create=True) as answer:
            handler._get_new_files()
        moved = answer.call_args.args[0]["relinked"]
        self.assertEqual([(m["old"], m["new"], m["row"]["du"]) for m in moved], [(new, new, 5.0)])

    def test_browser_settings_follow_the_switch(self):
        self.conn.close()
        fb.remember_browser(self.cfg, "app", {"tracktab.theme": "dark", "fremd": "x"})
        self.addCleanup(fb.browser_path(self.cfg).unlink, True)
        fb.run(self.cfg, OPTS)
        self.wipe_old()
        for keep, want in ((True, {"tracktab.theme": "dark"}), (False, {})):
            migrate.prepare(self.cfg, migrate.inspect(str(OUTSIDE / "ziel")))
            NEW.mkdir(parents=True, exist_ok=True)
            migrate.set_root(self.cfg, 0, str(NEW))
            migrate.match(self.cfg)
            migrate.apply(self.cfg, confirm_missing=True, with_settings=keep)
            self.assertEqual(migrate.browser_state(self.cfg), want)
            migrate.finish(self.cfg)

    def test_same_audio_twice_is_never_guessed(self):
        self.packed(music=False)
        shutil.copytree(OLD, NEW)
        self.wipe_old()
        os.rename(NEW / "a/eins.mp3", NEW / "kopie1.mp3")
        shutil.copyfile(NEW / "kopie1.mp3", NEW / "kopie2.mp3")
        migrate.prepare(self.cfg, migrate.inspect(str(OUTSIDE / "ziel")))
        migrate.set_root(self.cfg, 0, str(NEW))
        self.assertEqual(migrate.match(self.cfg)["review"], 1)
        entry = migrate.details(self.cfg)["review"][0]
        self.assertEqual((entry["why"], len(entry["candidates"])), ("several", 2))
        migrate.resolve(self.cfg, {entry["path"]: str(NEW / "kopie2.mp3")})
        migrate.apply(self.cfg)
        self.assertIn(str(NEW / "kopie2.mp3"), self.titles())

    def test_two_old_folders_on_one_new(self):
        other = OLD.parent / "Kopie"
        (other / "a").mkdir(parents=True)
        shutil.copyfile(OLD / "a/eins.mp3", other / "a/eins.mp3")
        st = (other / "a/eins.mp3").stat()
        add_track(self.conn, str(other / "a/eins.mp3"), title="Kopie", audio_hash=self.hashes[0], duration_s=1.0)
        self.conn.execute("UPDATE files SET size = ?, mtime = ? WHERE path = ?",
                          (st.st_size, st.st_mtime, str(other / "a/eins.mp3")))
        # Verlauf ohne eigenen Track, der auf dieselbe Datei zeigen wuerde.
        self.conn.execute("INSERT INTO events (ts, kind, path) VALUES (1, 'play', ?)", (str(OLD / "a/EINS.mp3"),))
        self.conn.commit()
        settings.import_local({"library_paths": [str(OLD), str(other)]}, merge=True)
        self.cfg = fb.plan_cfg(config.load(), PLAN["id"])
        self.packed(music=False)
        shutil.copytree(OLD, NEW)
        self.wipe_old()
        migrate.prepare(self.cfg, migrate.inspect(str(OUTSIDE / "ziel")))
        for index in range(2):
            migrate.set_root(self.cfg, index, str(NEW))
        result = migrate.match(self.cfg)
        self.assertEqual((result["same"], result["review"], result["missing"]), (3, 2, 0))
        entries = migrate.details(self.cfg)["review"]
        self.assertEqual({e["why"] for e in entries}, {"shared"})
        migrate.resolve_single(self.cfg)               # dieselbe Datei zweimal: beide bleiben offen
        self.assertEqual(migrate.session(self.cfg)["decided"], {})
        migrate.resolve(self.cfg, {str(OLD / "a/eins.mp3"): str(NEW / "a/eins.mp3")})
        migrate.apply(self.cfg)
        self.assertEqual({p: t for p, t in self.titles().items() if t in ("T0", "Kopie")},
                         {str(NEW / "a/eins.mp3"): "T0", str(other / "a/eins.mp3"): "Kopie"})

    def test_all_single_suggestions_skip_shared_files(self):
        self.packed(music=False)
        self.wipe_old()
        migrate.prepare(self.cfg, migrate.inspect(str(OUTSIDE / "ziel")))
        migrate._save(self.cfg, phase="matched", decided={"/d": "/neu/4"})
        review = [{"path": p, "why": "tags", "candidates": c} for p, c in (
            ("/a", ["/neu/1"]), ("/b", ["/neu/1"]), ("/c", ["/neu/2"]), ("/d", ["/neu/4"]),
            ("/e", ["/neu/4"]), ("/f", ["/neu/5", "/neu/6"]))]
        (migrate.folder(self.cfg) / "match.json").write_text(json.dumps({"review": review, "missing": []}))
        migrate.resolve_single(self.cfg)
        self.assertEqual(migrate.session(self.cfg)["decided"], {"/d": "/neu/4", "/c": "/neu/2"})
        self.assertEqual(len(migrate.details(self.cfg, 3)["review"]), 3)

    def test_older_backup_after_an_aborted_move(self):
        """Die Arbeitskopie liegt immer am selben Pfad, das Schema muss trotzdem jedes Mal mit."""
        saved = migrate.backup_mod.create_backup(self.cfg)
        old = OUTSIDE / "alt.db"
        old.unlink(missing_ok=True)
        migrate.backup_mod._unpack_to(saved, old)
        conn = sqlite3.connect(old)
        conn.execute("ALTER TABLE files DROP COLUMN audio_hash")
        conn.commit()
        conn.close()
        for source in (saved, old):
            migrate.prepare(self.cfg, migrate.inspect(str(source)))
            self.assertEqual(migrate.match(self.cfg)["total"], 4)
            migrate.finish(self.cfg)

    def test_several_macs_are_never_guessed(self):
        folder = self.packed(music=False)
        shutil.copytree(folder.parent, folder.parent.with_name("Neuer Mac"))
        (folder.parent.with_name("Neuer Mac") / fb.OWNER).write_text('{"id": "neuer Mac"}')
        for base in (OUTSIDE / "ziel", folder.parents[1]):
            with self.assertRaises(migrate.MoveError) as caught:
                migrate.inspect(str(base))
            self.assertEqual(caught.exception.code, "several_macs")
        self.assertEqual(migrate.inspect(str(folder.parent))["set"], str(folder))

    def test_second_try_after_a_crash(self):
        self.packed(music=False)
        shutil.copytree(OLD, NEW)
        self.wipe_old()
        migrate.prepare(self.cfg, migrate.inspect(str(OUTSIDE / "ziel")))
        migrate.set_root(self.cfg, 0, str(NEW))
        migrate.match(self.cfg)
        with mock.patch.object(migrate.backup_mod, "restore_backup", side_effect=OSError("Absturz")):
            with self.assertRaises(OSError):
                migrate.apply(self.cfg)
        self.assertEqual(migrate.session(self.cfg)["phase"], "matched")
        migrate.apply(self.cfg)
        self.assertEqual(len(self.titles()), 4)

    def test_a_crash_after_the_swap_still_takes_the_settings(self):
        for finish_only in (False, True):
            with self.subTest(finish_only=finish_only):
                self.setUp()
                self.packed(music=False)
                shutil.copytree(OLD, NEW, dirs_exist_ok=True)
                self.wipe_old()
                migrate.prepare(self.cfg, migrate.inspect(str(OUTSIDE / "ziel")))
                migrate.set_root(self.cfg, 0, str(NEW))
                migrate.match(self.cfg)
                with mock.patch.object(migrate, "_take_settings", side_effect=OSError("Absturz")), \
                        self.assertRaises(OSError):
                    migrate.apply(self.cfg)
                self.assertEqual(migrate.session(self.cfg)["phase"], "swapped")
                self.assertNotEqual(config.load()["library_paths"], [str(NEW)])
                if finish_only:
                    migrate.finish(self.cfg)
                else:
                    with mock.patch.object(migrate.backup_mod, "restore_backup", side_effect=AssertionError("doppelt")):
                        self.assertEqual(migrate.apply(self.cfg)["problems"], [])
                    self.assertEqual(migrate.session(self.cfg)["phase"], "applied")
                self.assertEqual((config.load()["library_paths"], len(self.titles())), ([str(NEW)], 4))
                migrate.finish(self.cfg)

    def test_a_backup_brings_only_known_files(self):
        for name, rel, ok in (("models", "autocue-library/20261104-153012/manifest.json", True),
                              ("models", "autocue-library/20261104-153012/boese.py", False),
                              ("models", "autocue-library/../x/manifest.json", False),
                              ("models", "demucs/modell.onnx", False),
                              ("favicons", "www.beatport.com.ico", True), ("favicons", "a/b.ico", False),
                              ("autocue-training", "runs/20261104/train.log", True),
                              ("autocue-training", "start.command", False)):
            self.assertEqual(migrate._known_file(name, Path(rel)), ok, rel)

    def test_a_database_with_triggers_is_refused(self):
        bad = OUTSIDE / "ausloeser.db"
        bad.unlink(missing_ok=True)
        migrate.backup_mod._vacuum_into(config.resolve(self.cfg["db_path"]), bad)
        conn = sqlite3.connect(bad)
        conn.execute("CREATE TRIGGER t AFTER UPDATE ON files BEGIN DELETE FROM playlists; END")
        conn.commit()
        conn.close()
        with self.assertRaises(ValueError):
            migrate.backup_mod.restore_backup(bad, self.cfg)
        self.assertEqual(len(self.titles()), 4)

    def test_old_database_backup_and_wrong_level(self):
        """Ein .db-Backup kennt keine Musikordner; gewaehlt wird eine Ebene zu hoch."""
        saved = migrate.backup_mod.create_backup(self.cfg)
        shutil.copytree(OLD, NEW)
        self.conn.close()
        self.wipe_old()
        data = migrate.prepare(self.cfg, migrate.inspect(str(saved)))
        self.assertEqual([r["old"] for r in data["roots"]], [str(OLD)])
        data = migrate.set_root(self.cfg, 0, str(NEW.parent))
        self.assertEqual((data["roots"][0]["new"], data["roots"][0]["match"]["hits"]), (str(NEW), 4))

    def test_refused_sources(self):
        folder = self.packed(music=False)
        manifest = json.loads((folder / "manifest.json").read_text())
        manifest["versions"]["tracktab"] = "99.0.0"
        (folder / "manifest.json").write_text(json.dumps(manifest))
        with self.assertRaises(migrate.MoveError) as caught:
            migrate.inspect(str(folder))
        self.assertEqual(caught.exception.code, "newer")
        with self.assertRaises(migrate.MoveError):
            migrate.inspect(str(BASE))
        manifest["versions"]["tracktab"] = "2.0.0"
        (folder / "manifest.json").write_text(json.dumps(manifest))
        raw = bytearray((folder / "TrackTab.zip").read_bytes())
        raw[-200] ^= 0xFF
        (folder / "TrackTab.zip").write_bytes(raw)
        with self.assertRaises(migrate.MoveError) as caught:
            migrate.prepare(self.cfg, migrate.inspect(str(folder)))
        self.assertEqual(caught.exception.code, "damaged")
        self.assertFalse(migrate.active(self.cfg))

    def test_newer_database_without_manifest_is_refused(self):
        """Einzelne .db und TrackTab.zip ohne manifest.json: die Version steht in der Datenbank."""
        self.conn.execute("UPDATE app_info SET value = '99.0.0'")
        self.conn.commit()
        self.addCleanup(self.restamp)
        folder = self.packed(music=False)
        (folder / "manifest.json").unlink()
        for source in (migrate.backup_mod.create_backup(self.cfg), folder / "TrackTab.zip"):
            with self.assertRaises(migrate.MoveError) as caught:
                migrate.prepare(self.cfg, migrate.inspect(str(source)))
            self.assertEqual(caught.exception.code, "newer")
            self.assertFalse(migrate.active(self.cfg))

    def restamp(self):
        conn = db.connect(self.cfg)
        conn.execute("DELETE FROM app_info")
        db._stamp_version(conn)
        conn.close()

    def test_rekordbox_is_only_written_with_a_known_version(self):
        for installed, confirm, code in (("", True, "rb_missing"), ("6.8.5", True, "rb_older"),
                                         ("7.4.0.0001", False, "rb_untested")):
            with mock.patch.object(rblibrary, "app_version", return_value=installed):
                version = migrate.rekordbox_version(self.cfg, {"versions": {"rekordbox": "7.3.0.0379"}})
            with mock.patch.object(migrate, "rekordbox_plan", return_value={
                    "case": "paths", "fixes": [1], "version": version}), \
                    mock.patch.object(rblibrary, "apply_paths") as write, \
                    self.assertRaises(migrate.MoveError) as caught:
                migrate.rekordbox_apply(self.cfg, confirm)
            self.assertEqual(caught.exception.code, code)
            write.assert_not_called()

    def test_existing_music_is_never_overwritten(self):
        self.packed()
        self.wipe_old()
        (NEW / "a").mkdir(parents=True)
        (NEW / "a/eins.mp3").write_text("meins")
        migrate.prepare(self.cfg, migrate.inspect(str(OUTSIDE / "ziel")))
        out = migrate.copy_music(self.cfg, 0, str(NEW.parent))
        self.assertEqual((out["copied"], out["kept"]), (3, 1))
        self.assertEqual((NEW / "a/eins.mp3").read_text(), "meins")

    def test_music_from_a_backup_never_lands_where_code_runs(self):
        """Ein manipulierter Backup-Ordner legt nichts in LaunchAgents oder .zshenv ab."""
        folder = self.packed()
        self.wipe_old()
        home = OUTSIDE / "neu" / "home"
        extra = folder.parent / "Files" / fb.EXTRA_DIR / "Users" / "alt"
        cloud = "Library/Mobile Documents/com~apple~CloudDocs/ok.mp3"
        for name in ("Library/LaunchAgents/x.plist", "Library/LaunchAgents/x.mp3", ".zshenv", ".ssh/x.mp3",
                     "Downloads/x.command", "Downloads/ok.mp3", cloud):
            (extra / name).parent.mkdir(parents=True, exist_ok=True)
            (extra / name).write_text("x")
        manifest = json.loads((folder / "manifest.json").read_text())
        (folder / "manifest.json").write_text(json.dumps({**manifest, "home": "/Users/alt"}))
        home.mkdir(parents=True)
        with mock.patch.object(migrate.Path, "home", return_value=home):
            migrate.prepare(self.cfg, migrate.inspect(str(folder)))
        out = migrate.copy_music(self.cfg, 0, str(home))
        self.assertEqual(sorted(p.relative_to(home).as_posix() for p in home.rglob("*")
                                if p.is_file() and home / "Music" not in p.parents), ["Downloads/ok.mp3", cloud])
        self.assertEqual((out["copied"], out["failed_count"]), (6, 5))

    def test_only_safe_places_in_the_home_folder(self):
        """Auch wenn der alte Musikordner "Library" heisst und der Benutzerordner gewaehlt ist."""
        home = str(OUTSIDE / "heim")
        for goal, allowed in (("Library/LaunchAgents/a.plist", False), ("library/x.mp3", False), (".x/a.mp3", False),
                              ("Library/CloudStorage/Dropbox/a.mp3", True), ("Music/.versteckt/a.mp3", True),
                              ("../platte/Library/a.mp3", True)):
            self.assertEqual(migrate._may_write(Path(home, goal), home), allowed, goal)

    def test_settings_from_a_backup_are_checked_like_in_the_dialog(self):
        app = OUTSIDE / "neu" / "Fremd.app"
        app.mkdir(parents=True)
        script = OUTSIDE / "neu" / "x.sh"
        script.write_text("")
        good = {"id": "gut", "name": "Gut", "url": "https://example.org/?q={q}", "color": "#123456", "enabled": True}
        installed = "/System/Applications/Music.app"
        text = json.dumps({"external_editor": str(script), "external_browser": str(app), "theme": "dark",
                           "external_music": installed,
                           "extensions": [".mp3", ".pdf", "FLAC"],
                           "shops": [good, {"name": "Boese", "url": "javascript:alert(1)//{q}"}, "kaputt"]})
        values, dropped = migrate.new_settings(self.cfg, text, [], ["", ""])
        self.assertFalse({"external_editor", "external_browser"} & set(values), "auch keine App von der Backup-Platte")
        self.assertEqual((values["external_music"], values["theme"]), (installed, "dark"))
        self.assertEqual((values["extensions"], values["shops"]), ([".mp3", ".flac"], [good]))
        self.assertEqual(sorted(dropped), sorted([str(script), str(app), ".pdf", "Boese", "kaputt"]))

    def test_settings_of_the_wrong_kind_never_arrive(self):
        """Ein Wert falscher Art liesse config.load() scheitern: TrackTab startete nicht mehr."""
        bad = {"cutoff_classes": "x", "fft_size": 10 ** 9, "smooth_hz": float("inf"), "search_floor_hz": "viel",
               "backup_keep": 0, "column_widths": {"edit": {"t": "1px;}<b>"}}, "autocue_model": "../../x",
               "accent_color": "red;}", "column_views": [{"id": 3}], "db_path": "/tmp/x.db", "erfunden": 1,
               "status_column_movable": "ja", "skip_head_pct": [1]}
        values, _dropped = migrate.new_settings(self.cfg, json.dumps(bad), [], ["", ""])
        for key in set(bad) - {"column_widths", "column_views"}:
            self.assertNotIn(key, values)
        self.assertNotIn("px", json.dumps(values.get("column_widths")))
        settings.import_local(values)
        self.assertEqual(config.load()["fft_size"], config.defaults()["fft_size"])

    def test_own_settings_arrive_complete(self):
        gone = {*settings.MACHINE_KEYS, "library_paths", "version", "column_views"}
        own = {k: v for k, v in config.defaults().items() if k not in gone and v is not None}
        own |= {"dj_waveform_source": "rekordbox", "bpmkey_comment_content": "key", "autocue_conf_drop2": 0.4}
        values, dropped = settings.clean_imported(own)
        self.assertEqual((dropped, {k for k in own if values.get(k) != own[k]}), ([], set()))

    def test_an_unusable_import_keeps_the_old_file(self):
        before = config.local_config_path().read_bytes()
        with mock.patch.object(config, "reload", side_effect=[ValueError("kaputt"), None]), \
                self.assertRaises(ValueError):
            settings.import_local({"theme": "dark"})
        self.assertEqual(config.local_config_path().read_bytes(), before)

    def test_an_emptied_shop_list_stays_empty(self):
        bad = {"name": "Boese", "url": "javascript:alert(1)//{q}"}
        for shops, kept, gone in (([], True, []), ([bad], False, ["Boese"]), (None, False, [])):
            values, dropped = migrate.new_settings(self.cfg, json.dumps({"shops": shops}), [], ["", ""])
            self.assertEqual(("shops" in values, dropped), (kept, gone), shops)
        values, _ = migrate.new_settings(self.cfg, json.dumps({"shops": []}), [], ["", ""])
        settings.import_local(values)
        self.assertEqual(config.load()["shops"], [], "sonst kaemen die Standard-Shops zurueck")

    def test_a_busy_database_stops_the_move_with_a_reason(self):
        self.packed(music=False)
        migrate.prepare(self.cfg, migrate.inspect(str(OUTSIDE / "ziel")))
        migrate.match(self.cfg)
        with mock.patch.object(migrate.backup_mod, "restore_backup", side_effect=db.DatabaseInUse()), \
                self.assertRaises(migrate.MoveError) as caught:
            migrate.apply(self.cfg, confirm_missing=True)
        self.assertEqual(caught.exception.code, "db_in_use")
        self.assertEqual(migrate.session(self.cfg)["phase"], "matched", "der Schritt laesst sich wiederholen")

    def test_unreadable_music_in_the_backup_is_reported(self):
        self.packed()
        self.wipe_old()
        NEW.parent.mkdir(parents=True)
        data = migrate.prepare(self.cfg, migrate.inspect(str(OUTSIDE / "ziel")))
        shut = Path(data["info"]["music"]) / data["roots"][0]["music_dir"] / "b"
        shut.chmod(0)
        self.addCleanup(shut.chmod, 0o755)
        out = migrate.copy_music(self.cfg, 0, str(NEW.parent))
        self.assertEqual((out["copied"], out["failed_count"]), (2, 1))
        self.assertEqual(out["failed"][0]["path"], str(shut))


def library(tracks, playlists=None):
    empty = {"cues": [], "grid": [], "tags": [], "title": "", "artist": ""}
    return {"tracks": {cid: {**empty, **t} for cid, t in tracks.items()}, "counts": {},
            "playlists": {pid: {"parent": None, "kind": "playlist", "seq": 0, "smart": "", **p}
                          for pid, p in (playlists or {}).items()}}


class RekordboxPlan(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(NEW.parents[1], ignore_errors=True)
        NEW.mkdir(parents=True)
        self.moves, self.ids, self.tracks = {}, {}, {}
        for n in range(40):
            (NEW / f"{n}.mp3").write_text(str(n))
            self.moves[f"/alt/{n}.mp3"] = str(NEW / f"{n}.mp3")
            self.ids[str(NEW / f"{n}.mp3")] = str(n)
            self.tracks[str(n)] = {"path": f"/alt/{n}.mp3"}

    def plan(self, tracks=None, translate=lambda p: None):
        return rblibrary.plan_paths(library(self.tracks if tracks is None else tracks),
                                    self.moves, self.ids, translate)

    def test_paths(self):
        self.tracks["900"] = {"path": "/alt/nur-rekordbox.mp3"}
        self.tracks["901"] = {"path": "/alt/weg.mp3"}
        self.tracks["902"] = {"path": "soundcloud:tracks:1"}
        (NEW / "extra.mp3").write_text("x")
        plan = self.plan(translate=lambda p: str(NEW / "extra.mp3") if "nur-rekordbox" in p else None)
        self.assertEqual((plan["case"], len(plan["fixes"]), [m["id"] for m in plan["missing"]]),
                         ("paths", 41, ["901"]))

    def test_already_right(self):
        plan = self.plan({n: {"path": self.moves[t["path"]]} for n, t in self.tracks.items()})
        self.assertEqual((plan["case"], plan["right"]), ("ok", 40))

    def test_empty_foreign_and_reimported(self):
        self.assertEqual(self.plan({"1000": {"path": "/demo.mp3"}})["case"], "empty")
        stranger = self.plan({n: {"path": f"/fremd/{n}.mp3"} for n in self.tracks})
        self.assertEqual((stranger["case"], stranger["fixes"]), ("foreign", []))
        again = self.plan({f"9{n}": {"path": self.moves[t["path"]]} for n, t in self.tracks.items()})
        self.assertEqual(again["case"], "reimport")

    def test_never_two_entries_on_one_path(self):
        self.tracks["900"] = {"path": self.moves["/alt/3.mp3"]}
        plan = self.plan()
        self.assertEqual([d["id"] for d in plan["duplicates"]], ["3"])
        self.assertEqual(len(plan["fixes"]), 39)

    def test_version(self):
        self.assertEqual(rblibrary.version_verdict("7.3.0.0379", "7.3.0.0379"), "ok")
        self.assertEqual(rblibrary.version_verdict("7.4.0.0001", "7.3.0.0379"), "untested")
        self.assertEqual(rblibrary.version_verdict("6.8.5", "7.3.0.0379"), "older")
        self.assertEqual(rblibrary.version_verdict(""), "missing")

    def test_compare(self):
        old = library({"1": {"path": "/a", "cues": [[1]]}, "2": {"path": "/b"}, "3": {"path": "/c"}},
                      {"p": {"name": "Set", "tracks": ["1", "2"]}, "q": {"name": "Alt", "tracks": []}})
        self.assertTrue(rblibrary.compare(old, old)["same"])
        new = library({"1": {"path": "/neu/a", "cues": []}, "9": {"path": "/b"}, "4": {"path": "/d"}},
                      {"p": {"name": "Set", "tracks": ["9", "1"]}})
        diff = rblibrary.compare(old, new, {"/a": "/neu/a"})
        names = {k: [t["id"] for t in v] for k, v in diff["tracks"].items() if v}
        self.assertEqual(names, {"missing": ["3"], "added": ["4"], "moved": ["1"], "cues": ["1"]})
        self.assertEqual({k: [p["name"] for p in v] for k, v in diff["playlists"].items() if v},
                         {"missing": ["Alt"], "order": ["Set"]})
        self.assertFalse(diff["same"])


class Http(unittest.TestCase):
    """Endpunkte (backupapi.py), Umzugsmodus und die Rueckfrage beim Aufraeumen."""

    @classmethod
    def setUpClass(cls):
        report = config.resolve("data/tracktab.html")
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text("<p>Bibliothek</p>", encoding="utf-8")
        cls.patches = [mock.patch.object(access, "allowed", return_value=True),
                       mock.patch.object(server._Handler, "_rebuild"),
                       mock.patch.object(server.REPORT, "flush")]
        for p in cls.patches:
            p.start()
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), type("H", (server._Handler,), {"report_path": report}))
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        for p in cls.patches:
            p.stop()

    def setUp(self):
        port = self.httpd.server_address[1]
        self.link = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        self.addCleanup(self.link.close)
        self.headers = {"Origin": f"http://127.0.0.1:{port}"}
        self.conn = db.connect(config.load())
        wipe(self.conn)
        self.addCleanup(lambda: (wipe(self.conn), self.conn.close()))

    def call(self, path, body=None):
        self.link.request("GET" if body is None else "POST", path,
                          json.dumps(body) if body is not None else None, self.headers)
        res = self.link.getresponse()
        return res.status, json.loads(res.read())

    def test_quit_waits_for_backup_and_restore(self):
        go = threading.Event()
        self.addCleanup(go.set)

        def quit_(**body):
            with mock.patch.object(server, "request_stop", return_value=True) as stop:
                code, data = self.call("/api/quit", body)
            return code, data.get("blocked"), data.get("cancellable"), stop.called

        with mock.patch.object(fb, "JOB", fb.Job()):
            for kind, blocked in (("backup", "backup"), ("once", "backup"), ("migrate", "restore")):
                go.clear()
                # Ein Lauf, der den Abbruch erst spaeter bemerkt.
                fb.JOB.start(kind, lambda p, c: go.wait(20) and {"complete": True}, config.load())
                with mock.patch.object(server.SCAN, "is_running", return_value=True), \
                        mock.patch.object(server.SCAN, "cancel") as cancel:
                    self.assertEqual(quit_(), (409, blocked, True, False))
                    self.assertEqual(quit_(force=True), (409, blocked, True, False))
                cancel.assert_not_called()
                self.call("/api/fullbackup/cancel", {})
                self.assertEqual(quit_()[0], 409, "erst wenn der Lauf wirklich steht")
                go.set()
                fb.JOB._thread.join(20)
                self.assertEqual(quit_(), (200, None, None, True))
            go.clear()
            fb.JOB.start("verify", lambda p, c: go.wait(20), config.load())
            self.assertEqual(quit_(), (200, None, None, True))     # liest nur
            go.set()
            fb.JOB._thread.join(20)

    def test_quit_waits_for_steps_within_a_request(self):
        seen = []

        def step(result):
            return lambda *a, **k: (seen.append(fb.quit_blocker()), result)[1]

        with mock.patch.object(migrate, "apply", side_effect=step({})), \
                mock.patch.object(migrate, "rekordbox_apply", side_effect=step({})), \
                mock.patch.object(media, "choose_single_file", return_value="/x.db"), \
                mock.patch.object(media, "choose_save_path", return_value="/x.db"), \
                mock.patch.object(server.backup_mod, "create_backup", side_effect=step("/x.db")), \
                mock.patch.object(server.backup_mod, "restore_backup", side_effect=step(None)):
            for path in ("/api/migrate/apply", "/api/migrate/rekordbox-apply",
                         "/api/backup/restore-pick", "/api/backup/create"):
                self.assertTrue(self.call(path, {})[1]["ok"], path)
                self.link.close()                                  # /api/backup/* liest keinen Koerper
        self.assertEqual([(b["kind"], b["cancellable"]) for b in seen],
                         [("restore", False)] * 3 + [("backup", False)])
        self.assertIsNone(fb.quit_blocker())
        with self.assertRaises(OSError), fb.no_quit("restore"):
            raise OSError
        self.assertIsNone(fb.quit_blocker())                       # auch nach einem Fehler frei

    def test_ctrl_c_in_the_terminal_asks_once(self):
        running = {"kind": "backup", "cancellable": True, "run": 1}
        short = {"kind": "restore", "cancellable": False, "run": None}
        for blockers, rounds in (([None], 1), ([running, running], 2), ([running, None], 2),
                                 ([running, {**running, "run": 2}, None], 3), ([short, short, None], 3)):
            httpd = mock.Mock()
            httpd.serve_forever.side_effect = KeyboardInterrupt
            quiet = [mock.patch.object(server, n) for n in
                     ("REPORT", "FSWATCH", "MUSIC_TAGS", "backup_mod", "stemjob_mod", "_recover_tag_writes",
                      "_backfill_cover_hashes_bg", "_recheck_tags_if_new", "_pack_old_grids", "_start_fswatch")]
            for p in quiet:
                p.start()
            try:
                with mock.patch.object(server, "_Server", return_value=httpd), \
                        mock.patch.object(fb, "SCHEDULER") as scheduler, \
                        mock.patch.object(server.db_mod, "shrink"), \
                        mock.patch.object(fb, "quit_blocker", side_effect=blockers):
                    server.serve(mock.Mock(), port=1, open_browser=False)
            finally:
                for p in quiet:
                    p.stop()
            self.assertEqual(httpd.serve_forever.call_count, rounds, blockers)
            scheduler.stop.assert_called_once()

    def test_unused_body_does_not_break_the_next_request(self):
        with mock.patch.object(media, "choose_folders", return_value=None):
            self.assertEqual(self.call("/api/fullbackup/folder", {"egal": 1}), (200, {"ok": True, "cancelled": True}))
        self.assertTrue(self.call("/api/fullbackup/status")[1]["ok"])      # gleiche Verbindung

    def test_client_cannot_choose_paths(self):
        code, data = self.call("/api/fullbackup/verify", {"name": "../../etc"})
        self.assertEqual((code, data["code"]), (409, "no_plan"))
        for path in ("plan", "once"):
            data = self.call("/api/fullbackup/" + path, {"folder": "/etc", "name": "x", "interval": "off", "keep": 1})[1]
            self.assertEqual(data["code"], "unset")
        self.assertFalse(self.call("/api/fullbackup/delete", {"name": "../../etc"})[1]["ok"])
        server.BackupApi._move_source = None
        self.assertEqual(self.call("/api/migrate/prepare", {"source": "/etc"})[1]["code"], "wrong_step")

    def test_backup_plans(self):
        local = config.local_config_path().read_text("utf-8")
        goal = OUTSIDE / "plan-ziel"
        goal.mkdir()

        def reset():
            shutil.rmtree(goal, True)
            fb._state_path(config.load()).unlink(missing_ok=True)
            config.atomic_write_text(config.local_config_path(), local)
            config.reload()
        self.addCleanup(reset)

        def pick(**body):
            with mock.patch.object(media, "choose_folders", return_value=[str(goal)]):
                return self.call("/api/fullbackup/folder", body)[1]
        picked = pick()
        self.assertEqual((picked["path"], picked["name"], config.load()["fullbackup_plans"]),
                         (str(goal), "plan-ziel", []))
        plan = {"folder": picked["folder"], "name": " Meine  SSD ", "interval": "weekly", "keep": "4", "music": True}
        for wrong in ({"name": " "}, {"interval": "oft"}, {"keep": 0}, {"keep": ""}, {"weekday": 7},
                      {"weekday": "x"}, {"time": "25:00"}, {"time": "20:00\n"}):
            self.assertEqual(self.call("/api/fullbackup/plan", {**plan, **wrong})[1]["code"], "plan")
        ident = self.call("/api/fullbackup/plan", plan)[1]["id"]
        want = {"id": ident, "folder": str(goal), "name": "Meine SSD", "interval": "weekly", "keep": 4,
                "weekday": -1, "time": "", "rekordbox": False, "music": True, "training": False}
        self.assertEqual(config.load()["fullbackup_plans"], [want])
        self.assertEqual(pick()["code"], "plan_folder")
        self.assertTrue(pick(once=True)["ok"])
        # Aendern ohne neuen Ordner; ein Pfad vom Client wird nie uebernommen.
        self.assertTrue(self.call("/api/fullbackup/plan", {**plan, "id": ident, "folder": "", "keep": 2})[1]["ok"])
        self.assertEqual(config.load()["fullbackup_plans"], [{**want, "keep": 2}])
        self.assertEqual(self.call("/api/fullbackup/plan", {**plan, "id": ident, "folder": "/etc"})[1]["code"], "unset")
        status = self.call("/api/fullbackup/status")[1]["plans"][0]
        self.assertEqual((status["id"], status["target"]["state"], status["due"]), (ident, "ok", True))
        # Zeitplan: ein neuer Rhythmus hebt Verschobenes auf, ein neuer Name nicht. Was nicht zum
        # Rhythmus passt, faellt weg.
        own = lambda: fb.plan_cfg(config.load(), ident)
        edit = {**plan, "id": ident, "folder": "", "interval": "biweekly", "weekday": "6", "time": "20:00"}
        for change, kept in (({}, False), ({"name": "Neu"}, True), ({"interval": "daily"}, False)):
            fb.update_state(own(), retry_at=time.time() + 9999)
            self.assertTrue(self.call("/api/fullbackup/plan", {**edit, **change})[1]["ok"])
            self.assertEqual(bool(fb.load_state(own())["retry_at"]), kept)
        saved = config.load()["fullbackup_plans"][0]
        self.assertEqual((saved["weekday"], saved["time"]), (-1, "20:00"))
        # Nachfrage: verschieben, zweite Antwort zu spaet, jetzt starten.
        with mock.patch.object(fb, "SCHEDULER", fb.Scheduler()) as plans, \
                mock.patch.object(fb, "start_backup", return_value=True) as start:
            answer = lambda action: self.call("/api/fullbackup/answer", {"plan": ident, "action": action})[1]
            self.assertIsNone(self.call("/api/migrate/status")[1]["ask"])
            plans.tick(config.load(), lambda: False)
            self.assertEqual(self.call("/api/migrate/status")[1]["ask"]["plan"], ident)
            self.assertGreater(answer("60")["next"], time.time() + 3500)
            self.assertEqual(answer("skip")["code"], "ask_gone")
            start.assert_not_called()
            fb.update_state(own(), retry_at=0)
            plans.tick(config.load(), lambda: False)
            self.assertEqual((answer("now")["ok"], start.call_args.kwargs), (True, {"scheduled": True, "by_user": True}))
        self.assertTrue(self.call("/api/fullbackup/plan", {**plan, "id": ident, "folder": ""})[1]["ok"])
        with mock.patch.object(fb, "start_backup", return_value=True) as start:
            self.assertTrue(self.call("/api/fullbackup/start", {"plan": ident, "music": False})[1]["ok"])
        cfg, given = start.call_args.args
        self.assertEqual((cfg["fullbackup_music"], given), (True, {"allow_missing": False}))   # nur Gespeichertes
        self.assertTrue(self.call("/api/fullbackup/plan-delete", {"plan": ident})[1]["ok"])
        self.assertEqual((config.load()["fullbackup_plans"], goal.is_dir()), ([], True))
        self.assertEqual(self.call("/api/fullbackup/plan-delete", {"plan": ident})[1]["code"], "no_plan")

    def test_own_backups_are_picked_by_plan_and_name(self):
        local = config.local_config_path().read_text("utf-8")
        goal = OUTSIDE / "plan-einlesen"
        goal.mkdir()

        def reset():
            shutil.rmtree(goal, True)
            server.BackupApi._move_source = None
            fb._state_path(config.load()).unlink(missing_ok=True)
            config.atomic_write_text(config.local_config_path(), local)
            config.reload()
        self.addCleanup(reset)
        plan = {**PLAN, "id": "bp_einlesen", "folder": str(goal)}
        settings.import_local({"fullbackup_plans": [plan]}, merge=True)
        folder = Path(fb.run(fb.plan_cfg(config.load(), plan["id"]), {**OPTS, "music": False})["folder"])
        item = self.call("/api/fullbackup/status")[1]["plans"][0]
        self.assertEqual([x["name"] for x in item["sets"]], [folder.name])
        data = self.call("/api/migrate/pick", {"plan": item["id"], "name": folder.name})[1]
        self.assertEqual((data["ok"], data["source"], data["has"]["tracktab"]), (True, str(folder), True))
        self.assertIsNone(data["rb_version"])
        # Zu altes Rekordbox: Hinweis schon bei der Auswahl, eingelesen wird trotzdem.
        (folder / "Rekordbox.zip").write_bytes(b"")
        manifest = json.loads((folder / "manifest.json").read_text())
        manifest["versions"]["rekordbox"] = "7.3.0.0379"
        (folder / "manifest.json").write_text(json.dumps(manifest))
        with mock.patch.object(rblibrary, "app_version", return_value="6.8.5"):
            data = self.call("/api/migrate/pick", {"plan": item["id"], "name": folder.name})[1]
        self.assertEqual((data["ok"], data["rb_version"]["verdict"]), (True, "older"))
        self.assertEqual(self.call("/api/migrate/pick", {"name": folder.name})[1]["code"], "no_plan")
        self.assertEqual(self.call("/api/migrate/pick", {"plan": item["id"], "name": "../x"})[1]["code"], "no_set")

    def test_queued_copy_blocks_direct_changes(self):
        calls, copy = [], {"op": "duplicate", "node_id": "5", "name": "Kopie", "tmp_id": "tmp-1", "folder": False,
                           "parent_id": None, "before_id": None, "node_name": None, "paths": []}
        nodes = [{"id": i, "name": i, "parent": None, "kind": "playlist"} for i in ("5", "6")]
        done = {"playlist": "x", "removed": ["e"], "restored": ["c"]}
        fakes = {n: mock.Mock(side_effect=lambda pid, ids: calls.append(pid) or done) for n in
                 ("remove_entries_from_playlist", "restore_playlist_entries", "reorder_playlist")}
        self.addCleanup(lambda: (self.conn.execute("DELETE FROM rekordbox_jobs"), self.conn.commit()))
        ident = db.rekordbox_job_add(self.conn, copy)
        self.conn.commit()

        def send(pid):
            return [self.call(url, {"playlist_id": pid, "entry_ids": ["e"], "content_ids": ["c"]})[1]["ok"] for url in
                    ("/api/rekordbox-remove-entries", "/api/rekordbox-restore-entries", "/api/rekordbox-reorder")]
        with mock.patch.multiple(server.rekordbox_mod, playlists=lambda: nodes, **fakes):
            self.assertEqual((send("5"), calls), ([False] * 3, []))
            self.assertEqual((send("6"), calls), ([True] * 3, ["6"] * 3))
            db.rekordbox_jobs_discard(self.conn, [ident])
            self.conn.commit()
            self.assertEqual(send("5"), [True] * 3)

    def test_linked_playlist_waits_for_a_queued_copy(self):
        self.addCleanup(lambda: ([self.conn.execute(f"DELETE FROM {t}") for t in
                                  ("rekordbox_jobs", "playlist_links", "playlists")], self.conn.commit()))
        self.conn.execute("INSERT INTO playlists (id, name, kind) VALUES ('p', 'Set', 'playlist')")
        self.conn.execute("INSERT INTO playlist_links (playlist_id, source, ext_id) VALUES ('p', 'rekordbox', '5')")
        ident = db.rekordbox_job_add(self.conn, {"op": "duplicate", "node_id": "5", "name": "Kopie", "tmp_id": "tmp-1",
                                                 "folder": False, "parent_id": None, "before_id": None, "node_name": None, "paths": []})
        self.conn.commit()
        read = mock.Mock(side_effect=server.playlistsync.LinkBroken("weg"))

        def state():
            return self.call("/api/playlist-link-sync", {"playlist_id": "p"})[1]["status"]["rekordbox"]
        with mock.patch.multiple(server.rekordbox_mod, playlists=lambda: [{"id": "5", "parent": None}],
                                 is_running=lambda: False, agent_running=lambda: False), \
                mock.patch.object(server.playlistsync, "read_rekordbox", read):
            self.assertEqual((state(), read.called), ("pending", False))
            db.rekordbox_jobs_discard(self.conn, [ident])
            self.conn.commit()
            self.assertEqual(state(), "broken")

    def test_only_the_move_works_while_moving(self):
        add_track(self.conn, "/weg/a.mp3")
        with mock.patch.object(migrate, "active", return_value=True):
            for path in ("/api/scan", "/api/prune", "/api/settings", "/api/tags", "/api/gibt-es-nicht"):
                code, data = self.call(path, {})
                self.assertEqual((code, data.get("moving")), (409, True), path)
                self.link.close()
            self.assertEqual(self.call("/api/fullbackup/start", {})[1]["code"], "moving")
            self.assertEqual(self.call("/api/fullbackup/delete", {"name": "x"})[1]["code"], "moving_delete")
            self.assertEqual(self.call("/api/migrate/status")[0], 200)
        self.assertEqual(self.conn.execute("SELECT count(*) FROM files").fetchone()[0], 1)

    def test_prune_asks_first(self):
        for n in range(60):
            add_track(self.conn, f"/weg/{n}.mp3")
        self.conn.commit()
        code, data = self.call("/api/prune", {})
        self.assertEqual((code, data["confirm"], data["count"], data["total"]), (409, True, 60, 60))
        self.assertEqual(self.conn.execute("SELECT count(*) FROM files").fetchone()[0], 60)
        self.assertEqual(self.call("/api/prune", {"force": True})[1]["removed"], 60)


if __name__ == "__main__":
    unittest.main()
