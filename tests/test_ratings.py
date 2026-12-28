"""Bewertung und Plays (app/ratings.py), Label und Remixer: Abgleich mit Rekordbox."""
import datetime
import shutil
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from app import analyzer, config, db, jobs, ratings, rekordbox, server, tags
from tests import make_audio
from tests.test_rekordbox_playlists import DuplicateFolder
from tests.test_store import add_track


class Plan(unittest.TestCase):
    def test_wer_gewinnt(self):
        for mine, base, rb, want in (
                (None, None, 0, None), (None, None, 4, "ask:import"), (3, None, 0, "write"), (3, None, 3, "settle"),
                (3, None, 5, "ask:conflict"), (4, 3, 3, "write"), (3, 3, 4, "take"), (4, 3, 5, "ask:conflict"),
                (3, 3, 3, None), (0, 3, 3, "write"), (4, 3, 4, "settle"),
                # Sterne in Rekordbox weg: nie still uebernehmen (neu aufgebaute Sammlung).
                (3, 3, 0, "ask:removed"),
                # "TrackTabs Wert gilt" bei nie bewertetem Track: Rekordbox bleibt, wie es ist.
                (None, 4, 4, None), (None, 4, 5, "take")):
            with self.subTest(mine=mine, base=base, rb=rb):
                out = ratings.plan({"p": mine} if mine is not None else {}, {"p": base} if base is not None else {}, {"p": rb})
                got = next((f"ask:{v['p']}" if k == "ask" else k for k, v in out.items() if "p" in v), None)
                self.assertEqual(got, want)

    def test_nur_ganze_sterne(self):
        self.assertEqual([ratings.stars(0), ratings.stars(5)], [0, 5])
        for bad in (6, -1, 2.5, True, "x", None):
            with self.assertRaises((ValueError, TypeError)):
                ratings.stars(bad)


class Sync(unittest.TestCase):
    def setUp(self):
        self.cfg = config.load()
        self.conn = db.connect(self.cfg)
        self.addCleanup(lambda: self.conn.close())
        for t in ("files", "track_rating", "rating_base", "rb_plays", "events"):
            self.conn.execute(f"DELETE FROM {t}")
        for p in "abcd":
            add_track(self.conn, f"/m/{p}.mp3")
        self.theirs = {f"/m/{p}.mp3": 0 for p in "abcd"} | {"/m/fremd.mp3": 5}
        patch = mock.patch.object(rekordbox, "ratings", lambda: self.theirs)
        patch.start()
        self.addCleanup(patch.stop)
        self.lock = threading.RLock()

    def test_uebernehmen_fragen_und_schreiben(self):
        a, b, c = "/m/a.mp3", "/m/b.mp3", "/m/c.mp3"
        db.set_ratings(self.conn, {b: 2, c: 3})
        db.set_rating_base(self.conn, {b: 2})
        self.theirs.update({a: 5, b: 4})
        self.assertEqual(ratings.sync(self.cfg, self.lock), {b: 4})
        self.assertEqual(db.ratings_map(self.conn), {b: 4, c: 3})
        groups = ratings.changes(self.cfg)
        self.assertEqual([(g["kind"], g["mine"], g["rb"], g["paths"]) for g in groups], [("import", 0, 5, [a])])
        self.assertEqual(ratings.outgoing(self.cfg), {c: 3})
        self.assertEqual(ratings.outgoing(self.cfg, [a]), {})
        # Veralteter Dialog: Rekordbox steht inzwischen woanders.
        self.assertEqual(ratings.resolve(self.cfg, [{"action": "take", "mine": 0, "rb": 4, "paths": [a]}], self.lock), 0)
        self.assertEqual(ratings.resolve(self.cfg, [{**groups[0], "action": "take"}], self.lock), 1)
        self.assertEqual(db.ratings_map(self.conn)[a], 5)
        self.assertEqual(ratings.changes(self.cfg), [])

    def test_behalten_leert_nichts_in_rekordbox(self):
        a, b = "/m/a.mp3", "/m/b.mp3"
        self.theirs.update({a: 5, b: 1})
        db.set_ratings(self.conn, {b: 4})
        ratings.resolve(self.cfg, [{**g, "action": "keep"} for g in ratings.changes(self.cfg)], self.lock)
        self.assertEqual(ratings.changes(self.cfg), [])
        self.assertEqual(ratings.outgoing(self.cfg), {b: 4})
        self.assertEqual(db.ratings_map(self.conn), {b: 4})

    def test_stand_erst_nach_dem_schreiben(self):
        items = [{"path": "/m/a.mp3", "tags": {"rating": 3}}, {"path": "/m/b.mp3", "tags": {"rating": 2}},
                 {"path": "/m/c.mp3", "tags": {}}, {"path": "/m/d.mp3", "tags": None}]
        ratings.written(self.cfg, items, {"/m/a.mp3": {"written": ["tags"]}, "/m/c.mp3": {"written": ["tags"]}}, self.lock)
        self.assertEqual(db.rating_base_map(self.conn), {"/m/a.mp3": 3})

    def test_rekordbox_nicht_lesbar(self):
        db.set_ratings(self.conn, {"/m/a.mp3": 3})
        self.theirs = None
        self.assertEqual((ratings.sync(self.cfg, self.lock), ratings.changes(self.cfg), ratings.outgoing(self.cfg)), ({}, None, {}))

    def test_plays_getrennt(self):
        db.log_event(self.conn, "play", "/m/a.mp3", duration_s=40)
        info = (1.0, {"/m/a.mp3": (7, 1000.0)})
        with mock.patch.object(rekordbox, "play_info", lambda: info):
            ratings.save_plays(self.cfg, self.lock)
        with mock.patch.object(rekordbox, "play_info", lambda: (None, None)):
            ratings.save_plays(self.cfg, self.lock)          # nicht lesbar: alter Stand bleibt
        out = ratings.stats(self.cfg)
        self.assertEqual((out["plays"], out["rb_plays"]), ({"/m/a.mp3": 1}, {"/m/a.mp3": [7, 1000.0]}))

    def test_bewertung_zieht_mit_dem_pfad_um_und_ueberlebt_das_aufraeumen(self):
        db.set_ratings(self.conn, {"/m/a.mp3": 3, "/m/b.mp3": 2})
        db.move_path(self.conn, "/m/a.mp3", "/m/neu.mp3")
        db.prune_missing(self.conn, {"/m/neu.mp3"})
        self.assertEqual(db.ratings_map(self.conn), {"/m/neu.mp3": 3, "/m/b.mp3": 2})

    def test_endpunkt(self):
        h, sent = server._Handler.__new__(server._Handler), {}
        h._json = lambda data, *a, **k: sent.update(data)
        h._fail = lambda msg, *a, **k: sent.update(fail=msg)
        for payload in ({"paths": ["/m/a.mp3"], "rating": 6}, {"paths": ["/m/x.mp3"], "rating": 1}, {"paths": [], "rating": 1}):
            h._json_payload = lambda p=payload: p
            h._post_rating()
            self.assertIn("fail", sent)
            sent.clear()
        h._json_payload = lambda: {"paths": ["/m/a.mp3", "/m/b.mp3"], "rating": 4}
        h._post_rating()
        self.assertEqual((sent["count"], db.ratings_map(self.conn)), (2, {"/m/a.mp3": 4, "/m/b.mp3": 4}))


class InRekordbox(unittest.TestCase):
    def setUp(self):
        DuplicateFolder.setUp(self)
        from pyrekordbox.masterdb import models
        now = datetime.datetime.now()
        with self.db.engine.begin() as conn:
            for model, items in {
                    models.DjmdHistory: [{"ID": "h1", "DateCreated": "2024-03-01"}, {"ID": "h2", "DateCreated": "2025-06-30"}],
                    models.DjmdSongHistory: [{"ID": f"s{i}", "HistoryID": h, "ContentID": c} for i, (h, c) in
                                             enumerate((("h2", "1"), ("h1", "1"), ("h1", "2")))]}.items():
                conn.execute(model.__table__.insert(),
                             [{**x, "UUID": x["ID"], "created_at": now, "updated_at": now, "rb_local_deleted": 0} for x in items])
        for name, value in (("_query_cached", lambda mod, fn: fn(self.db)), ("master_db_mtime", lambda: None)):
            patch = mock.patch.object(rekordbox, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(rekordbox._rb_tags_cache.clear)

    def test_schreiben_vergleichen_lesen(self):
        row = {f: "" for f in rekordbox.TAG_FIELDS} | {"title": "T", "label": "Toolroom", "remixer": "Kink"}
        self.assertEqual(rekordbox.tag_diff_map({"/m/1.mp3": row}), {"/m/1.mp3": ["title", "remixer", "label"]})
        content = self.db.get_content(ID="1")
        content.DJPlayCount = 2
        rekordbox._write_tags(self.db, content, {**row, "rating": 4}, datetime.datetime.now())
        self.db.session.flush()
        self.db.session.expire_all()                # neue IDs so lesen, wie sie in der Datei stehen
        self.assertEqual((content.Rating, content.Label.Name, content.Remixer.Name), (4, "Toolroom", "Kink"))
        self.assertEqual(rekordbox.tag_diff_map({"/m/1.mp3": row}), {})
        self.assertEqual(rekordbox.tag_diff_map({"/m/1.mp3": {**row, "rating": 0}}), {"/m/1.mp3": ["rating"]})
        # Ein zweiter Track mit demselben Label legt keinen Doppelgaenger an.
        rekordbox._write_tags(self.db, self.db.get_content(ID="2"), row, datetime.datetime.now())
        self.assertEqual(self.db.get_label(Name="Toolroom").count(), 1)
        self.assertEqual(rekordbox.ratings(), {"/m/1.mp3": 4, "/m/2.mp3": 0, "/m/3.mp3": 0})
        _stamp, plays = rekordbox.play_info()
        day = {p: (n, datetime.date.fromtimestamp(ts).isoformat()) for p, (n, ts) in plays.items()}
        self.assertEqual(day, {"/m/1.mp3": (2, "2025-06-30"), "/m/2.mp3": (0, "2024-03-01")})

    def test_ohne_bewertung_bleibt_sie_stehen(self):
        content = self.db.get_content(ID="1")
        content.Rating = 5
        rekordbox._write_tags(self.db, content, {f: "" for f in rekordbox.TAG_FIELDS}, datetime.datetime.now())
        self.assertEqual(content.Rating, 5)


class LabelRemixer(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="tracktab-label-"))
        self.addCleanup(shutil.rmtree, self.dir, True)

    def file(self, ext, codec):
        path = self.dir / f"a.{ext}"
        shutil.copy(make_audio(f"label/a.{ext}", 1.0, *codec), path)
        return str(path)

    FORMATS = {"mp3": ["-b:a", "128k"], "wav": ["-c:a", "pcm_s16le"], "aiff": ["-c:a", "pcm_s16be"],
               "flac": ["-c:a", "flac"], "m4a": ["-c:a", "aac"]}

    def test_jedes_format(self):
        for ext, codec in self.FORMATS.items():
            with self.subTest(ext):
                path = self.file(ext, codec)
                tags.write_tags(path, {"title": "Bleibt", "label": "Ostgut Ton", "remixer": "Åme & Co"})
                extra = tags.read_extra(path)
                self.assertEqual((extra["label"], extra["remixer"]), ("Ostgut Ton", "Åme & Co"))
                self.assertEqual(tags.read_label_remixer(path), ("Ostgut Ton", "Åme & Co"))
                tags.write_tags(path, {"label": ""})
                self.assertEqual(tags.read_label_remixer(path), ("", "Åme & Co"))
                self.assertEqual(tags.read_identity(path)["title"], "Bleibt")

    def test_andere_schreibweisen_kommen_nach_dem_leeren_nicht_zurueck(self):
        from mutagen.flac import FLAC
        from mutagen.mp4 import MP4, MP4FreeForm
        flac = self.file("flac", self.FORMATS["flac"])
        audio = FLAC(flac)
        audio["organization"] = "Alt"
        audio.save()
        m4a = self.file("m4a", self.FORMATS["m4a"])
        audio = MP4(m4a)
        audio["----:com.apple.iTunes:Label"] = [MP4FreeForm(b"Alt")]
        audio.save()
        for path in (flac, m4a):
            with self.subTest(path):
                self.assertEqual(tags.read_label_remixer(path)[0], "Alt")
                tags.write_tags(path, {"label": "Neu"})
                self.assertEqual(tags.read_label_remixer(path)[0], "Neu")
                tags.write_tags(path, {"label": ""})
                self.assertEqual(tags.read_label_remixer(path)[0], "")

    def test_alte_zeilen_einmal_nachlesen(self):
        conn = db.connect(config.load())
        self.addCleanup(conn.close)
        conn.execute("DELETE FROM files")
        path = self.file("mp3", self.FORMATS["mp3"])
        tags.write_tags(path, {"label": "Aus der Datei", "remixer": "R"})
        add_track(conn, path)
        add_track(conn, "/weg/x.mp3")
        db.update_tags(conn, path, {"label": "Gerade gespeichert"})
        self.assertEqual(jobs.backfill_labels(conn), 1)
        row = db.row_for_path(conn, path)
        self.assertEqual((row["label"], row["remixer"]), ("Gerade gespeichert", "R"))
        self.assertEqual(db.paths_without_label(conn), ["/weg/x.mp3"])      # nicht lesbar: bleibt offen
        self.assertEqual((analyzer.blank_row("x", 1, 1)["label"], analyzer.blank_row("x", 1, 1)["remixer"]), ("", ""))


if __name__ == "__main__":
    unittest.main()
