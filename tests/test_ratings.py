"""Bewertung und Plays (app/ratings.py), Label und Remixer: Abgleich mit Rekordbox."""
import datetime
import shutil
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from app import analyzer, audit_log, config, db, jobs, ratings, rekordbox, server, stats, tags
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
        db.log_event(self.conn, "play", "/m/a.mp3", duration_s=40)
        self.conn.execute("UPDATE events SET ts = 2000 + id")
        newest = self.conn.execute("SELECT MAX(ts) FROM events").fetchone()[0]
        self.conn.commit()
        info = (1.0, {"/m/a.mp3": (7, 1000.0)})
        with mock.patch.object(rekordbox, "play_info", lambda: info):
            ratings.save_plays(self.cfg, self.lock)
        with mock.patch.object(rekordbox, "play_info", lambda: (None, None)):
            ratings.save_plays(self.cfg, self.lock)          # nicht lesbar: alter Stand bleibt
        out = ratings.stats(self.cfg)
        self.assertEqual((out["plays"], out["plays_last"], out["rb_plays"]),
                         ({"/m/a.mp3": 2}, {"/m/a.mp3": newest}, {"/m/a.mp3": [7, 1000.0]}))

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


class Source(unittest.TestCase):
    """Herkunft (Tabelle track_source): nur Datenbank."""

    def setUp(self):
        self.cfg = config.load()
        self.conn = db.connect(self.cfg)
        self.addCleanup(lambda: self.conn.close())
        for t in ("files", "track_source"):
            self.conn.execute(f"DELETE FROM {t}")
        for p in "ab":
            add_track(self.conn, f"/m/{p}.mp3")

    def test_zieht_mit_dem_pfad_um_und_ueberlebt_das_aufraeumen(self):
        db.set_sources(self.conn, {"/m/a.mp3": "iTunes", "/m/b.mp3": "Beatport"})
        db.move_path(self.conn, "/m/a.mp3", "/m/neu.mp3")
        db.prune_missing(self.conn, {"/m/neu.mp3"})
        self.assertEqual(db.sources_map(self.conn), {"/m/neu.mp3": "iTunes", "/m/b.mp3": "Beatport"})

    def test_herkunft_in_der_statistik(self):
        for p in "cde":
            add_track(self.conn, f"/m/{p}.mp3")
        lib = stats.library(self.cfg, self.conn)
        self.assertEqual((lib["origins"], lib["without_origin"]), ([], 5))
        # Schreibweisen zaehlen zusammen, verwaiste Zeilen gar nicht.
        db.set_sources(self.conn, {"/m/a.mp3": "Beatport", "/m/b.mp3": "Beatport", "/m/c.mp3": "beatport",
                                   "/m/d.mp3": "iTunes", "/m/weg.mp3": "iTunes"})
        lib = stats.library(self.cfg, self.conn)
        self.assertEqual(lib["origins"], [{"source": "Beatport", "tracks": 3}, {"source": "iTunes", "tracks": 1}])
        self.assertEqual((lib["without_origin"], lib["total"]), (1, 5))

    def test_nachtrag_erreicht_die_offene_seite(self):
        """Der Nachtrag laeuft erst nach dem Seitenstart: ohne Meldung stand die Herkunft in
        der Statistik, war aber nicht zu finden."""
        handler = server._Handler.__new__(server._Handler)

        def filled():
            with mock.patch.object(handler, "_query", return_value={}, create=True), \
                    mock.patch.object(handler, "_json", create=True) as answer:
                handler._get_new_files()
            return answer.call_args.args[0]["tags_filled"]
        self.conn.execute("UPDATE files SET label = NULL, remixer = NULL")
        self.conn.execute("DELETE FROM app_info WHERE key = 'origin_pending'")
        self.conn.commit()
        before = filled()
        with mock.patch.object(tags, "read_origin", lambda p: "Amazon" if p == "/m/a.mp3" else ""), \
                mock.patch.object(tags, "read_label_remixer", lambda p: ("Toolroom", "") if p == "/m/b.mp3" else ("", "")), \
                mock.patch.object(server.REPORT, "mark_dirty"):
            server._fill_labels(self.cfg, 0)
            self.assertEqual(filled(), before + 1)
            server._fill_labels(self.cfg, 0)                  # nichts Neues: keine Meldung
        self.assertEqual(filled(), before + 1)
        out = ratings.stats(self.cfg, labels=True)
        self.assertEqual((out["sources"], out["labels"]), ({"/m/a.mp3": "Amazon"}, {"/m/b.mp3": ["Toolroom", ""]}))
        self.assertNotIn("labels", ratings.stats(self.cfg))

    def store_file(self, folder, name, **atoms):
        from mutagen.mp4 import MP4
        path = str(Path(folder) / f"{name}.m4a")
        make_audio(path, 2.0, "-c:a", "aac")
        audio = MP4(path)
        for key, value in atoms.items():
            audio[key] = [value]
        audio.save()
        return path

    def test_itunes_store_wird_erkannt(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        konto = self.store_file(folder, "konto", apID="jemand@example.invalid", ownr="Jemand")
        alt = self.store_file(folder, "alt", purd="2008-01-01 00:00:00", cnID=1)
        nummer = self.store_file(folder, "nummer", cnID=1)
        datum = self.store_file(folder, "datum", purd="2008-01-01 00:00:00")
        self.assertEqual([tags.read_origin(p) for p in (konto, alt, nummer, datum, "/m/a.mp3", "/weg/x.m4a", "/m/a.ogg")],
                         ["iTunes", "iTunes", "", "", None, None, ""])

        def scan(path):
            db.save(self.conn, [analyzer.analyse_file((path, 1, 1.0, self.cfg))])

        # Neue Datei: automatisch. Eigene Angabe und geleertes Feld ueberstehen den naechsten Scan.
        db.set_sources(self.conn, {alt: "Von Hand"})
        for path in (konto, alt, nummer):
            scan(path)
        self.assertEqual(db.sources_map(self.conn), {konto: "iTunes", alt: "Von Hand"})
        db.set_sources(self.conn, {konto: ""})
        scan(konto)
        self.assertEqual(db.sources_map(self.conn), {alt: "Von Hand"})
        self.assertFalse(any("example.invalid" in line for line in self.conn.iterdump()))

    def test_kaufvermerk_im_kommentar(self):
        for text, shop in (("Purchased at Beatport", "Beatport"), ("Purchased at Beatport.com", "Beatport"),
                           ("Purchased at Beatport - 10B - 123 - E8", "Beatport"),
                           ("Gm - Purchased at Beatport.c", "Beatport"), ("Purchased at Beatsource.com", "Beatsource"),
                           ("Volumo - purchased at volumo.com", "Volumo"), ("Volumo - purchased at", "Volumo"),
                           ("Amazon.com Song ID: 246368382", "Amazon"), ("Fm - Amazon.com Song I", "Amazon"),
                           # Shopname allein ist kein Kaufvermerk.
                           ("soundcloud.com/krunk", ""), ("Beatport Top 100", ""), ("volumo.com", ""),
                           ("Free download, not purchased at all", ""), ("Song ID: 246368382", ""), ("", "")):
            self.assertEqual(tags.shop_from_comment(text), shop, text)

    def test_kaufvermerk_in_allen_formaten(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        for ext, codec, shop in (("mp3", "libmp3lame", "Volumo"), ("aiff", "pcm_s16be", "Volumo"),
                                 ("wav", "pcm_s16le", "Volumo"), ("flac", "flac", "Volumo"), ("m4a", "aac", "")):
            path = str(Path(folder) / f"t.{ext}")
            make_audio(path, 1.0, "-c:a", codec)
            tags.write_tags(path, {"comment": "Volumo - purchased at volumo.com"})
            self.assertEqual(tags.read_origin(path), shop, ext)
        # Mixed In Key ueberschreibt den sichtbaren Kommentar, die ID3v1-Kopie bleibt.
        from mutagen.id3 import COMM, ID3
        path = str(Path(folder) / "t.mp3")
        id3 = ID3(path)
        id3.delall("COMM")
        id3.add(COMM(encoding=3, lang="eng", desc="", text="8A - 128"))
        id3.add(COMM(encoding=0, lang="eng", desc="ID3v1 Comment", text="Purchased at Beatport"))
        id3.save(path)
        self.assertEqual(tags.read_origin(path), "Beatport")

    def test_unsichtbare_kaufspuren(self):
        # Mixed In Key hat den Kaufvermerk im Kommentar ersetzt, die uebrigen Frames bleiben.
        from mutagen.aiff import AIFF
        from mutagen.id3 import COMM, ID3, PRIV, TENC, WOAF
        from mutagen.wave import WAVE
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        beatport = WOAF(url="http://www.beatport.com/track/x/1")
        cases = (([PRIV(owner="www.amazon.com", data=b"x")], "Amazon"),
                 ([TENC(encoding=3, text="Beatport")], "Beatport"),
                 ([TENC(encoding=3, text="Encoded by Beatport"), beatport], "Beatport"),
                 ([TENC(encoding=3, text="Beatsource")], "Beatsource"),
                 ([WOAF(url="https://volumo.com/track/6939811")], "Volumo"),
                 # Fremde Seite laesst Beatports Link stehen; blosse Namen und andere Links zaehlen nicht.
                 ([TENC(encoding=3, text="www.example.invalid"), beatport], ""),
                 ([TENC(encoding=3, text="iTunes 11.0"), PRIV(owner="www.example.invalid", data=b"www.amazon.com")], ""),
                 ([TENC(encoding=3, text="Beatport Top 100 Rip")], ""),
                 ([WOAF(url="https://volumo.com/label/1")], ""),
                 # Der Kaufvermerk im Kommentar zaehlt zuerst.
                 ([COMM(encoding=3, lang="eng", desc="", text="Purchased at Beatport"),
                   PRIV(owner="www.amazon.com", data=b"x")], "Beatport"))
        for ext, codec, load in (("mp3", "libmp3lame", ID3), ("aiff", "pcm_s16be", AIFF), ("wav", "pcm_s16le", WAVE)):
            path = str(Path(folder) / f"t.{ext}")
            make_audio(path, 1.0, "-c:a", codec)
            tags.write_tags(path, {"comment": "8A - 128 - E7"})
            for frames, shop in cases:
                audio = load(path)
                id3 = audio if load is ID3 else audio.tags
                for name in ("PRIV", "TENC", "WOAF"):
                    id3.delall(name)
                for frame in frames:
                    id3.add(frame)
                audio.save()
                self.assertEqual(tags.read_origin(path), shop, (ext, frames))
                if shop:                                   # eigenes Schreiben laesst die Spur stehen
                    tags.write_tags(path, {"comment": "9A - 124", "title": "Neu"})
                    if frames[0].FrameID != "COMM":
                        self.assertEqual(tags.read_origin(path), shop, (ext, frames))

    def test_unsichtbare_kaufspur_in_flac(self):
        from mutagen.flac import FLAC
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = str(Path(folder) / "t.flac")
        make_audio(path, 1.0, "-c:a", "flac")
        for comment, link, shop in (("5A - 140 - E7", "https://volumo.com/track/6939811", "Volumo"),
                                    ("5A - 140 - E7", "https://volumo.com/label/765098", ""),
                                    ("5A - 140 - E7", "https://example.invalid/track/1", ""),
                                    ("Purchased at Beatport", "https://volumo.com/track/1", "Beatport")):
            audio = FLAC(path)
            audio["wwwaudiofile"] = link
            audio.save()
            tags.write_tags(path, {"comment": comment})
            self.assertEqual(tags.read_origin(path), shop, (comment, link))

    def test_scan_liest_den_kaufvermerk(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        original, kodiert = (str(Path(folder) / f"{n}.mp3") for n in ("original", "kodiert"))
        for n, p in enumerate((original, kodiert)):
            make_audio(p, 2.0 + n, "-c:a", "libmp3lame")
            tags.write_tags(p, {"comment": "Purchased at Beatport"})
        audit_log.log("convert", kodiert, "vorher kodiert.wav")          # Vermerk nur mitkopiert
        cfg = {**self.cfg, "library_paths": [folder], "external_music": "", "external_rekordbox": ""}
        jobs.run_scan(cfg, paths=[original, kodiert])
        self.assertEqual(db.sources_map(self.conn), {original: "Beatport"})
        # Eine Regel, die den Kommentar danach leert, nimmt die Herkunft nicht mit.
        tags.write_tags(original, {"comment": ""})
        jobs.run_scan(cfg, paths=[original])
        self.assertEqual(db.sources_map(self.conn), {original: "Beatport"})

    def test_bestand_wird_einmal_nachgelesen(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        self.conn.execute("DELETE FROM app_info WHERE key = 'origin_pending'")
        neu, eigen, korrigiert, hand = (self.store_file(folder, n, apID="x@example.invalid")
                                        for n in ("neu", "eigen", "korrigiert", "hand"))
        for p in (korrigiert, hand):                           # frueher neu kodiert: kein Original
            audit_log.log("reencode", p, "auf 128 kbps")
            add_track(self.conn, p)
        spaeter = str(Path(folder) / "spaeter.m4a")            # Platte gerade nicht da
        for p in (neu, eigen, spaeter):
            add_track(self.conn, p)
        db.set_sources(self.conn, {eigen: "Beatport", hand: "Beatport"})
        self.assertEqual(jobs.backfill_origins(self.conn), 1)
        self.assertEqual(db.sources_map(self.conn), {neu: "iTunes", eigen: "Beatport"})
        db.set_sources(self.conn, {neu: ""})
        self.store_file(folder, "spaeter", apID="x@example.invalid")
        self.assertEqual(jobs.backfill_origins(self.conn), 1)
        self.assertEqual(db.sources_map(self.conn), {spaeter: "iTunes", eigen: "Beatport"})
        # Die beiden MP3 aus setUp() gibt es nicht: nicht lesbar, bleiben offen.
        self.assertEqual(db.origins_to_read(self.conn), ["/m/a.mp3", "/m/b.mp3"])

    def test_endpunkt(self):
        h, sent = server._Handler.__new__(server._Handler), {}
        h._json = lambda data, *a, **k: sent.update(data)
        h._fail = lambda msg, *a, **k: sent.update(fail=msg)

        def post(payload):
            sent.clear()
            h._json_payload = lambda: payload
            h._post_track_source()
            return dict(sent)

        for bad in ({"paths": ["/m/x.mp3"], "source": "iTunes"}, {"paths": [], "source": "iTunes"},
                    {"paths": "/m/a.mp3", "source": "iTunes"}, {"paths": ["/m/a.mp3"], "source": 1}, {"paths": ["/m/a.mp3"]}):
            self.assertIn("fail", post(bad))
        self.assertEqual(db.sources_map(self.conn), {})
        both = ["/m/a.mp3", "/m/b.mp3"]
        self.assertEqual(post({"paths": both, "source": "  Purchased \n Beatport "})["source"], "Purchased Beatport")
        self.assertEqual(ratings.stats(self.cfg)["sources"], dict.fromkeys(both, "Purchased Beatport"))
        self.assertEqual(len(post({"paths": ["/m/b.mp3"], "source": "x" * 999})["source"]), 200)
        post({"paths": ["/m/b.mp3"], "source": " "})
        self.assertEqual(ratings.stats(self.cfg)["sources"], {"/m/a.mp3": "Purchased Beatport"})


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
