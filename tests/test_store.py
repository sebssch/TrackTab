"""Datenbank (gepackte Schlaglisten), gebackener Report, Fehlerprotokoll, Backup."""
import json
import os
import re
import sqlite3
import subprocess
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

from app import __version__, audit_log, backup, bpmkey, config, db, errlog, genremood, gridstore, report, server
from tests import BASE

BEATS = [[i * 468.75, i % 4 + 1] for i in range(800)]


def add_track(conn, path, **values):
    row = {c: None for c in db._COLUMNS}
    row.update(path=path, size=1, mtime=1.0, status="ok", verdict="OK", codec_family="lossy_mp3",
               tag_issues="[]", reasons="[]", **values)
    conn.execute(f"INSERT OR REPLACE INTO files ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})",
                 list(row.values()))
    conn.commit()


class Store(unittest.TestCase):
    def setUp(self):
        self.cfg = config.load()
        self.conn = db.connect(self.cfg)
        self.addCleanup(lambda: self.conn.close())
        for t in ("files", "phrases", "rb_snapshot", "genremood", "ignored"):
            self.conn.execute(f"DELETE FROM {t}")
        self.conn.commit()

    def kind(self, table, col, path):
        return self.conn.execute(f"SELECT typeof({col}) FROM {table} WHERE path = ?", (path,)).fetchone()[0]

    def save_phrases(self, path, beats):
        db.save_phrases(self.conn, path, {
            "mode": "auto", "used": "normal", "bpm": 128.0, "confidence": 1.0, "first_beat": 0.0, "downbeat": 0,
            "changes": [], "phrases": [], "mood": "", "uncertain": False, "version": "1", "beats": beats})

    def test_measured_phrases_are_not_hand_edited(self):
        """Eine Messung mit apply landet in dj_track, gilt aber nicht als Bearbeitung
        (sonst entscheidet Auto Cue allein nach ihren Grenzen ueber den Ausklang)."""
        measured = [{"start": 0.0, "end": 30.0, "kind": "intro", "num": 1},
                    {"start": 30.0, "end": 375.0, "kind": "chorus", "num": 1}]
        moved = [{**measured[0], "end": 37.5}, {**measured[1], "start": 37.5}]
        self.addCleanup(self.conn.commit)
        self.addCleanup(self.conn.execute, "DELETE FROM dj_track")

        def origin(path, phrases, grid=None, lock=False, release=False):
            db.save_phrases(self.conn, path, {
                "mode": "auto", "used": "normal", "bpm": 128.0, "confidence": 1.0, "first_beat": 0.0, "downbeat": 0,
                "changes": [], "phrases": measured, "mood": "", "uncertain": False, "version": "1", "beats": BEATS})
            fields = {"phrases": phrases, **({"grid": {"segments": None, "beats": grid}} if grid else {})}
            db.save_dj_track(self.conn, path, fields, auto_lock=lock)
            if release:
                db.set_dj_locks(self.conn, path, {"phrases": False})
            return gridstore.own_inputs(self.conn, path)["phrases_origin"]

        self.assertEqual(origin("/messung", measured), "tracktab")
        self.assertEqual(origin("/bearbeitet", moved, lock=True), "edited")
        self.assertEqual(origin("/sperre-geloest", moved, lock=True, release=True), "edited")
        self.assertEqual(origin("/bestaetigt", measured, lock=True), "edited")
        # Nur das Grid neu gemessen: die Phrasen rasten darauf ein, bearbeitet sind sie nicht.
        grid = [[ms + 100, n] for ms, n in BEATS]
        snapped = gridstore.snap_phrases(measured, grid, False)
        self.assertNotEqual(snapped, measured)
        self.assertEqual(origin("/neues-grid", snapped, grid=grid), "tracktab")
        self.assertEqual(origin("/neues-grid-2", moved, grid=grid), "edited")

    def test_grids_are_packed(self):
        self.save_phrases("/a", BEATS)
        self.save_phrases("/leer", [])
        self.assertEqual((self.kind("phrases", "beats", "/a"), self.kind("phrases", "beats", "/leer")), ("blob", "text"))
        self.assertEqual(db.get_phrases(self.conn, "/a")["beats"], BEATS)
        self.assertEqual(db.get_phrases(self.conn, "/leer")["beats"], [])
        snap = {"grid": BEATS, "phrases": [], "cues": None, "seen": {}, "changed": [], "stamp": "x"}
        db.save_rb_snapshot(self.conn, "/a", snap)
        self.assertEqual(self.kind("rb_snapshot", "grid", "/a"), "blob")
        self.assertEqual(db.get_rb_snapshot(self.conn, "/a"), snap)

    def test_old_grids_are_converted_once(self):
        self.save_phrases("/a", BEATS)
        self.conn.execute("UPDATE phrases SET beats = ?", (json.dumps(BEATS),))
        self.conn.commit()
        self.assertEqual(db.get_phrases(self.conn, "/a")["beats"], BEATS)
        self.assertEqual((db.pack_old_grids(self.conn), db.pack_old_grids(self.conn)), (1, 0))
        self.assertEqual(db.get_phrases(self.conn, "/a")["beats"], BEATS)

    def test_file_shrinks_only_when_much_is_free(self):
        self.save_phrases("/a", BEATS)
        self.assertFalse(db.shrink(self.conn))
        self.conn.execute("CREATE TABLE ballast (x BLOB)")
        self.conn.executemany("INSERT INTO ballast VALUES (?)", [(os.urandom(1_000_000),)] * 4)
        self.conn.execute("DROP TABLE ballast")
        self.conn.commit()
        with mock.patch.object(db, "_SHRINK_MIN_BYTES", 3_000_000):
            self.assertEqual((db.shrink(self.conn), db.shrink(self.conn)), (True, False))
        self.assertEqual(db.get_phrases(self.conn, "/a")["beats"], BEATS)

    def other_process(self, code):
        """Zweiter Prozess auf derselben Datenbank, meldet sich mit einer Zeile."""
        p = subprocess.Popen(
            [sys.executable, "-c", "import sys\nfrom app import config, db\n"
             "config.use_base_dir(sys.argv[1])\n" + code, str(BASE)],
            cwd=Path(__file__).resolve().parent.parent, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, text=True)
        self.addCleanup(lambda: (p.kill(), p.communicate()))
        return p

    def test_no_shrink_while_another_process_uses_the_file(self):
        """Neustart direkt nach dem Beenden: dessen Speichern darf nicht scheitern."""
        with mock.patch.multiple(db, _SHRINK_MIN_BYTES=0, _SHRINK_MIN_SHARE=0):
            p = self.other_process("c = db.connect()\nprint('da', flush=True)\nsys.stdin.readline()")
            self.assertEqual(p.stdout.readline(), "da\n")
            self.assertFalse(db.shrink(self.conn))
            p.communicate("\n", timeout=20)
            self.assertTrue(db.shrink(self.conn), "nach dessen Ende wieder")

    def test_start_during_shrink_waits(self):
        fd = db._mark_in_use(self.conn.execute("PRAGMA database_list").fetchone()["file"])
        db.fcntl.flock(fd, db.fcntl.LOCK_EX | db.fcntl.LOCK_NB)
        self.addCleanup(db.fcntl.flock, fd, db.fcntl.LOCK_SH)
        p = self.other_process("print('los', flush=True)\ndb.connect()\nprint('offen', flush=True)")
        self.assertEqual(p.stdout.readline(), "los\n")
        got = []
        reader = threading.Thread(target=lambda: got.append(p.stdout.readline()), daemon=True)
        reader.start()
        reader.join(0.7)
        self.assertEqual(got, [], "wartet auf das Ende des VACUUM")
        db.fcntl.flock(fd, db.fcntl.LOCK_SH)
        reader.join(20)
        self.assertEqual(got, ["offen\n"])

    def test_scan_skips_snippets_and_long_mixes(self):
        """Was die Analyse ohnehin ablehnt, darf nicht als "ohne Daten" gelten."""
        for path, seconds in (("/kurz", 1.5), ("/track", 200.0), ("/mix", 4000.0)):
            add_track(self.conn, path, duration_s=seconds)
        for force in (False, True):
            self.assertEqual(db.paths_needing_genremood(
                self.conn, genremood.MIN_SECONDS, 600, "v", force), ["/track"])
            self.assertEqual(db.paths_needing_bpmkey(
                self.conn, bpmkey.MIN_SECONDS, 600, True, True, force, force), ["/track"])

    def test_damaged_grid_counts_as_empty(self):
        self.save_phrases("/a", BEATS)
        self.conn.execute("UPDATE phrases SET beats = ?", (b"kaputt",))
        self.assertEqual(db.get_phrases(self.conn, "/a")["beats"], [])

    # ── Report ────────────────────────────────────────────────────────────
    def baked(self):
        html = report.build_all(self.conn, self.cfg)["HTML"].read_text("utf-8")
        data = json.loads(re.search(r'id="ttData">(.*?)</script>', html, re.S).group(1))
        return html, data, [dict(zip(data["k"], r)) for r in data["r"]]

    def test_report_follows_every_input(self):
        add_track(self.conn, "/a", title="Eins", file_hash="f" * 64)
        add_track(self.conn, "/b", title="Zwei")
        self.assertEqual([r["t"] for r in self.baked()[2]], ["Eins", "Zwei"])
        self.conn.execute("UPDATE files SET title = 'Neu' WHERE path = '/a'")
        db.set_ignored(self.conn, "/b", True)
        db.save_genremood(self.conn, "/b", [["Electronic---House", 0.7]], {"party": 0.29}, 6.0, "m")
        _, data, rows = self.baked()
        self.assertEqual((rows[0]["t"], rows[1]["ig"], rows[1]["eg"]), ("Neu", 1, 6.0))
        self.assertEqual(rows[0]["hs"], "f" * 16)
        style, percent = rows[1]["gs"]
        self.assertEqual((data["g"][style], percent), ("Electronic---House", 70))
        self.assertEqual(data["m"][rows[1]["mm"][0]], "party")
        # Einstellung geaendert, Zeile unveraendert: darf nicht aus dem Speicher kommen.
        self.cfg = {**self.cfg, "genremood_min_percent": 90}
        self.assertEqual(self.baked()[2][1]["gs"], [])

    def test_script_in_a_tag_stays_data(self):
        add_track(self.conn, "/a", title='</script><script>alert(1)</script>')
        html, _, rows = self.baked()
        self.assertNotIn("alert(1)</script>", html)
        self.assertEqual(rows[0]["t"], '</script><script>alert(1)</script>')

    def test_every_script_has_its_hash(self):
        html = self.baked()[0]
        policy = re.search(r'Content-Security-Policy" content="([^"]*)"', html).group(1)
        self.assertNotIn("unsafe", policy)
        self.assertEqual(policy.count("'sha256-"), 4)
        self.assertLess(html.index("Content-Security-Policy"), html.index("<script"))

    # ── Playlisten ────────────────────────────────────────────────────────
    def test_duplicate_folder_with_contents(self):
        """Ordner samt Unterordnern: Inhalt und Reihenfolge gleich, Verweise zeigen auf die
        Kopien, das Original bleibt unveraendert, Merkliste/Sperre/Verknuepfung nicht mit."""
        tables = ("playlists", "playlist_items", "playlist_links")
        for t in tables:
            self.conn.execute(f"DELETE FROM {t}")
            self.addCleanup(self.conn.execute, f"DELETE FROM {t}")
        self.addCleanup(self.conn.commit)

        def node(id, kind, parent=None, rules=None, **kw):
            db.save_playlist(self.conn, {"id": id, "kind": kind, "name": id, "parent_id": parent,
                                         "rules": json.dumps(rules) if rules else None, **kw})

        node("top", "folder", seq=3, color="fl2")
        node("sub", "folder", "top", locked=1)
        node("liste", "playlist", "sub", fav_slot=1, icon="sym:disc")
        node("draussen", "playlist")
        node("smart", "smart", "top", {"match": "all", "rules": [
            {"field": "pl", "op": "is", "value": "liste"}, {"field": "pl", "op": "is", "value": "draussen"},
            {"field": "a", "op": "is", "value": "liste"}]})
        node("gen", "generator", "top", {"slots": [], "filters": {"source": "liste"}})
        db.set_playlist_items(self.conn, "liste", ["/b", "/a", "/c"])
        db.set_playlist_link(self.conn, "liste", "music", "X1", "Extern")
        before = db.playlists_all(self.conn)

        h = server._Handler.__new__(server._Handler)
        out = h._playlist_apply(self.conn, "duplicate", {"id": "top", "name": "top (Kopie)", "names": {"smart": "Neu"}})
        ids, after = out["ids"], {n["id"]: n for n in db.playlists_all(self.conn)}
        self.assertEqual(set(ids), {"top", "sub", "liste", "smart", "gen"})
        self.assertEqual([n for n in after.values() if n["id"] not in ids.values()], before)
        copy = {old: after[new] for old, new in ids.items()}
        self.assertEqual((copy["top"]["name"], copy["top"]["seq"], copy["top"]["color"]), ("top (Kopie)", 3, "fl2"))
        self.assertEqual([copy[k]["parent_id"] for k in ("top", "sub", "liste")], [None, ids["top"], ids["sub"]])
        self.assertEqual((copy["liste"]["fav_slot"], copy["sub"]["locked"], copy["liste"]["icon"]), (None, 0, "sym:disc"))
        self.assertEqual(copy["smart"]["name"], "Neu")
        self.assertEqual([r["value"] for r in json.loads(copy["smart"]["rules"])["rules"]],
                         [ids["liste"], "draussen", "liste"])
        self.assertEqual(json.loads(copy["gen"]["rules"])["filters"]["source"], ids["liste"])
        items = db.playlist_items_map(self.conn)
        self.assertEqual(items[ids["liste"]], ["/b", "/a", "/c"])
        self.assertEqual(items["liste"], ["/b", "/a", "/c"])
        self.assertEqual([x["playlist_id"] for x in db.playlist_links(self.conn)], ["liste"])
        for bad in ({"id": "liste", "name": "x"}, {"id": "sub", "name": "x"}, {"id": "top", "name": " "}):
            with self.assertRaises(ValueError):
                h._playlist_apply(self.conn, "duplicate", bad)

    # ── Protokoll und Backup ──────────────────────────────────────────────
    def test_quiet_errors_do_not_flood(self):
        with mock.patch.object(errlog, "_quiet_seen", {}), mock.patch.object(errlog, "log") as log:
            for _ in range(50):
                errlog.quiet("test", ValueError("x"))
            errlog.quiet("test", KeyError("y"))
        self.assertEqual(log.call_count, 2)

    def test_backup_round_trip(self):
        add_track(self.conn, "/a", title="gesichert")
        saved = backup.create_backup(self.cfg)
        self.conn.execute("DELETE FROM files")
        self.conn.commit()
        self.conn.close()
        safety = backup.restore_backup(saved, self.cfg)
        self.assertIn(backup._RESTORE_MARK, safety.name)
        self.conn = db.connect(self.cfg)
        self.assertEqual(self.conn.execute("SELECT title FROM files").fetchone()[0], "gesichert")
        self.assertEqual(audit_log.log_dir().parent, BASE)

    def test_export_never_replaces_the_live_database(self):
        add_track(self.conn, "/a", title="da")
        live = config.resolve(self.cfg["db_path"])
        link = BASE / "verweis.db"
        link.symlink_to(live)
        self.addCleanup(link.unlink)
        for goal in (live, link, live.with_name(live.name.upper()), live.with_name(live.name + "-wal")):
            with self.assertRaises(ValueError):
                backup.create_backup(self.cfg, dest=goal)
        self.assertEqual(self.conn.execute("SELECT title FROM files").fetchone()[0], "da")

    def test_failed_export_keeps_the_file_that_was_there(self):
        goal = BASE / "export.db"
        goal.write_text("alter Export")
        self.addCleanup(goal.unlink)
        with mock.patch.object(backup, "_vacuum_into", side_effect=sqlite3.OperationalError("voll")), \
                self.assertRaises(sqlite3.Error):
            backup.create_backup(self.cfg, dest=goal)
        self.assertEqual(goal.read_text(), "alter Export")
        self.assertEqual(list(BASE.glob(".export.db*")), [])

    def test_damage_outside_the_track_table_is_noticed(self):
        add_track(self.conn, "/a", title="bleibt")
        bad = BASE / "kaputt.db"
        self.addCleanup(bad.unlink)
        backup.create_backup(self.cfg, dest=bad)
        conn = sqlite3.connect(bad)
        page = conn.execute("SELECT rootpage FROM sqlite_master WHERE name = 'playlists'").fetchone()[0]
        size = conn.execute("PRAGMA page_size").fetchone()[0]
        conn.close()
        raw = bytearray(bad.read_bytes())
        raw[(page - 1) * size:page * size] = b"\xa5" * size
        bad.write_bytes(raw)
        with self.assertRaisesRegex(ValueError, "beschädigt|malformed"):
            backup.restore_backup(bad, self.cfg)
        self.assertEqual(self.conn.execute("SELECT title FROM files").fetchone()[0], "bleibt")

    def test_open_connection_survives_a_restore(self):
        """Wer waehrend des Einspielens offen ist, sieht den neuen Stand und schreibt in ihn."""
        add_track(self.conn, "/a", title="gesichert")
        saved = backup.create_backup(self.cfg)
        self.conn.execute("UPDATE files SET title = 'spaeter'")
        self.conn.commit()
        backup.restore_backup(saved, self.cfg)
        self.assertEqual(self.conn.execute("SELECT title FROM files").fetchone()[0], "gesichert")
        self.conn.execute("UPDATE files SET title = 'danach'")
        self.conn.commit()
        other = sqlite3.connect(config.resolve(self.cfg["db_path"]))
        self.addCleanup(other.close)
        self.assertEqual(other.execute("SELECT title FROM files").fetchone()[0], "danach")
        self.assertEqual(other.execute("PRAGMA quick_check").fetchone()[0], "ok")

    def test_broken_database_is_replaced_without_its_wal(self):
        add_track(self.conn, "/a", title="gesichert")
        saved = backup.create_backup(self.cfg)
        self.conn.close()
        live = config.resolve(self.cfg["db_path"])
        wal = live.with_name(live.name + "-wal")
        live.write_bytes(b"keine Datenbank" * 1000)
        wal.write_bytes(b"alt")
        seen = []
        real = os.replace

        def replace(src, dst):
            if Path(dst) == live:
                seen.append(wal.exists())
            real(src, dst)
        with mock.patch.object(backup.os, "replace", side_effect=replace):
            backup.restore_backup(saved, self.cfg)
        self.assertEqual(seen, [False], "das alte WAL ist vor dem Tausch weg")
        self.conn = db.connect(self.cfg)
        self.assertEqual(self.conn.execute("SELECT title FROM files").fetchone()[0], "gesichert")

    def test_no_restore_while_another_process_uses_the_file(self):
        add_track(self.conn, "/a", title="gesichert")
        saved = backup.create_backup(self.cfg)
        self.conn.execute("UPDATE files SET title = 'heute'")
        self.conn.commit()
        p = self.other_process("c = db.connect()\nprint('da', flush=True)\nsys.stdin.readline()")
        self.assertEqual(p.stdout.readline(), "da\n")
        with self.assertRaises(db.DatabaseInUse):
            backup.restore_backup(saved, self.cfg)
        self.assertEqual(self.conn.execute("SELECT title FROM files").fetchone()[0], "heute")
        p.communicate("\n", timeout=20)
        backup.restore_backup(saved, self.cfg)
        self.assertEqual(self.conn.execute("SELECT title FROM files").fetchone()[0], "gesichert")

    def test_restore_gives_up_on_a_writer_that_never_ends(self):
        add_track(self.conn, "/a", title="gesichert")
        saved = backup.create_backup(self.cfg)
        writer = sqlite3.connect(config.resolve(self.cfg["db_path"]))
        self.addCleanup(writer.close)
        writer.execute("UPDATE files SET title = 'offen'")
        with mock.patch.object(backup, "_SWAP_WAIT_S", 0.2), self.assertRaises(db.DatabaseInUse):
            backup.restore_backup(saved, self.cfg)
        writer.commit()
        self.assertEqual(self.conn.execute("SELECT title FROM files").fetchone()[0], "offen")

    def test_backup_from_a_newer_version_is_refused(self):
        """Eine aeltere Version kennt neuere Felder nicht und wuerde sie verlieren."""
        add_track(self.conn, "/a", title="bleibt")
        self.assertEqual(db.stored_version(self.conn), __version__)
        saved = BASE / "neuer.db"

        def stamped(sql):
            backup.create_backup(self.cfg, dest=saved)
            raw = sqlite3.connect(saved)
            raw.execute(sql)
            raw.commit()
            raw.close()
            return saved
        self.addCleanup(lambda: saved.unlink(missing_ok=True))
        newer = stamped("UPDATE app_info SET value = '99.0.0'")
        before = backup.list_backups(self.cfg)
        with self.assertRaises(backup.NewerBackup) as caught:
            backup.restore_backup(newer, self.cfg)
        self.assertIn("99.0.0", str(caught.exception))
        self.assertEqual(backup.list_backups(self.cfg), before)
        self.assertEqual(self.conn.execute("SELECT title FROM files").fetchone()[0], "bleibt")
        # Staende von vor dem Vermerk und aeltere Versionen gehen weiter.
        self.conn.close()
        for sql in ("DROP TABLE app_info", "UPDATE app_info SET value = '2.0.0'"):
            backup.restore_backup(stamped(sql), self.cfg)
            self.conn = db.connect(self.cfg)
            self.assertEqual(db.stored_version(self.conn), __version__)
            self.conn.close()
        self.conn = db.connect(self.cfg)

    def test_backups_made_after_a_downgrade_can_be_restored(self):
        """2.7 hat die Datenbank geoeffnet, danach laeuft wieder diese Version."""
        self.conn.execute("INSERT OR REPLACE INTO app_info VALUES ('version', '99.0.0'), ('writer', '99.0.0')")
        self.conn.commit()
        from_newer, own = BASE / "von-neuer.db", BASE / "eigenes.db"
        self.addCleanup(lambda: [p.unlink(missing_ok=True) for p in (from_newer, own)])
        backup.create_backup(self.cfg, dest=from_newer)
        self.conn.close()
        db.forget_setup()
        self.conn = db.connect(self.cfg)
        self.assertEqual((db.stored_version(self.conn), db.writer_version(self.conn)), ("99.0.0", __version__))
        backup.create_backup(self.cfg, dest=own)
        self.conn.close()
        with self.assertRaises(backup.NewerBackup):
            backup.restore_backup(from_newer, self.cfg)
        backup.restore_backup(own, self.cfg)
        self.conn = db.connect(self.cfg)
        self.conn.execute("DELETE FROM app_info")
        db._stamp_version(self.conn)

    def test_older_version_never_lowers_the_stamp(self):
        self.conn.execute("UPDATE app_info SET value = '99.0.0'")
        db._stamp_version(self.conn)
        self.assertEqual(db.stored_version(self.conn), "99.0.0")
        self.conn.execute("UPDATE app_info SET value = ?", (__version__,))
        self.conn.commit()
