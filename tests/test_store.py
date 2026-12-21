"""Datenbank (gepackte Schlaglisten), gebackener Report, Fehlerprotokoll, Backup."""
import json
import re
import unittest
from unittest import mock

from app import audit_log, backup, bpmkey, config, db, errlog, genremood, report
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
