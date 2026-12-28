"""Vorgemerkte Aenderungen am Rekordbox-Baum (app/rbjobs.py): Reihenfolge, Abbruch, Verwerfen."""

import subprocess
import threading
import unittest
from pathlib import Path
from unittest import mock

from app import config, db, media, rbjobs, rekordbox, server
from tests.test_store import add_track

A, B, C = "/m/a.mp3", "/m/b.mp3", "/m/c.mp3"


class Jobs(unittest.TestCase):
    def setUp(self):
        self.cfg = config.load()
        self.conn = db.connect(self.cfg)
        self.addCleanup(self.conn.close)
        for table in ("files", "rekordbox_jobs", "rekordbox_job_items", "rekordbox_pending", "rekordbox_replace_pending"):
            self.conn.execute(f"DELETE FROM {table}")
        self.conn.commit()
        for p in (A, B, C):
            add_track(self.conn, p)
        self.pushed, self.running, self.missing = [], False, set()
        # Nichts hier darf die echte Rekordbox-Bibliothek anfassen.
        self.known = {A, B, C}
        self.nodes = [{"id": "5", "name": "Techno", "parent": None, "kind": "playlist"}]
        self.rb = {}
        for name, fn in {
            "resolve_content_ids": lambda paths: {p: "1" for p in paths if p in self.known},
            "playlists": lambda: self.nodes, "playlist_tracks": lambda pid: [{"path": A}],
            "create_playlist": lambda n, parent, folder: {"id": "77", "name": n},
            "rename_playlist": lambda i, n, expect=None: {"id": i, "name": n},
            "duplicate_playlist": lambda i, n: {"id": "88", "name": n},
            "move_playlist": lambda i, parent, before: {"id": i, "name": "", "parent": parent},
        }.items():
            p = mock.patch.object(rekordbox, name, side_effect=fn)
            self.rb[name] = p.start()
            self.addCleanup(p.stop)

    def queue(self, **payload):
        job = rbjobs.clean(payload, db.rekordbox_jobs(self.conn))
        job["paths"] = payload.get("paths", [])
        return db.rekordbox_job_add(self.conn, job)

    def push(self, paths, rows, pid):
        if self.running:
            raise rekordbox.RekordboxRunning("laeuft")
        self.pushed.append((pid, paths))
        return {"added": paths, "skipped": [], "errors": {}}

    def write(self, fn):
        if self.running:
            raise rekordbox.RekordboxRunning("laeuft")
        return fn()

    def step(self, skip=()):
        return rbjobs.step(lambda: db.connect(self.cfg), threading.Lock(), self.push, self.write,
                           lambda p: None if p in self.missing else db.row_for_path(self.conn, p), skip)

    @staticmethod
    def rules(genre):
        return {"match": "all", "conditions": [{"prop": "genre", "op": 8, "unit": "", "left": genre, "right": ""}]}

    def test_smart_playlist_vormerken_und_uebertragen(self):
        one, two, three = self.rules("House"), self.rules("Techno"), self.rules("Trance")
        self.queue(op="create", name="Neu", tmp_id="tmp-1", rules=one)
        jobs = db.rekordbox_jobs(self.conn)
        self.assertEqual(rbjobs.smart_rules("tmp-1", jobs), one)
        self.queue(op="duplicate", id="tmp-1", name="Kopie", tmp_id="tmp-2")
        self.queue(op="rules", id="tmp-1", node_name="Neu", rules=two, base=one)
        jobs = db.rekordbox_jobs(self.conn)
        self.assertEqual(rbjobs.smart_rules("tmp-1", jobs), two)
        self.assertEqual(rbjobs.smart_rules("tmp-2", jobs), one, "Kopie vor der Aenderung")
        with mock.patch.object(rekordbox, "create_smart_playlist", return_value={"id": "77", "name": "Neu"}) as make, \
                mock.patch.object(rekordbox, "set_smart_rules", return_value={"id": "77", "name": "Neu"}) as put:
            while self.step()["left"]:
                pass
        make.assert_called_once_with("Neu", None, one)
        put.assert_called_once_with("77", two, one)
        self.assertFalse(self.rb["create_playlist"].called)
        # Verwerfen: die spaetere Aenderung geht wieder vom Stand davor aus.
        first = self.queue(op="rules", id="5", node_name="S", rules=two, base=one)
        self.queue(op="rules", id="5", node_name="S", rules=three, base=two)
        db.rekordbox_jobs_discard(self.conn, [first])
        self.assertEqual([(j["base"], j["rules"]) for j in db.rekordbox_jobs(self.conn)], [(one, three)])

    def test_ungueltige_regeln_werden_nicht_vorgemerkt(self):
        with self.assertRaises(ValueError):
            self.queue(op="create", name="Neu", tmp_id="tmp-1", rules=self.rules(""))
        with self.assertRaises(ValueError):
            self.queue(op="rules", id="5", rules=self.rules("House"))

    def test_kopie_wartet_auch_fuer_den_inhalt_ihres_ordners(self):
        self.nodes += [{"id": "1", "name": "Sets", "parent": None, "kind": "folder"},
                       {"id": "2", "name": "Tief", "parent": "1", "kind": "playlist"},
                       {"id": "3", "name": "Frei", "parent": None, "kind": "playlist"}]

        def waits():
            jobs = db.rekordbox_jobs(self.conn)
            return [i for i in ("1", "2", "3", "5") if rbjobs.copy_waits(i, jobs)]
        self.queue(op="add", id="5", paths=[B])
        self.assertEqual(waits(), [])
        self.queue(op="move", id="3", parent_id="1")
        self.queue(op="duplicate", id="1", name="Sets (Kopie)", folder=True, tmp_id="tmp-1")
        self.assertEqual(waits(), ["1", "2", "3"])         # "3" liegt beim Kopieren schon darin
        self.queue(op="duplicate", id="5", name="Techno (Kopie)", tmp_id="tmp-2")
        self.assertEqual(waits(), ["1", "2", "3", "5"])

    def test_angelegte_playlist_gilt_fuer_alles_danach(self):
        self.queue(op="create", name="Neu", folder=True, tmp_id="tmp-1")
        self.queue(op="create", name="Darin", parent_id="tmp-1", tmp_id="tmp-2")
        self.queue(op="add", id="tmp-2", paths=[A])
        first = self.step()
        self.assertEqual((first["result"]["id"], first["left"]), ("77", 2))
        self.assertEqual(db.rekordbox_jobs(self.conn)[0]["parent_id"], "77")
        self.step()
        self.assertEqual(self.step()["left"], 0)
        self.assertEqual(self.pushed, [("77", [A])])

    def test_rekordbox_startet_dazwischen_nichts_geht_verloren(self):
        self.queue(op="create", name="Neu", tmp_id="tmp-1")
        self.queue(op="add", id="5", paths=[A, B])
        self.running = True
        with self.assertRaises(rekordbox.RekordboxRunning):
            self.step()
        jobs = db.rekordbox_jobs(self.conn)
        # Sicher nicht geschrieben: kein "begonnen", sonst wuerde spaeter eine fremde gleichnamige uebernommen.
        self.assertEqual([(j["op"], j["started_ts"]) for j in jobs], [("create", None), ("add", None)])

    def test_abbruch_nach_dem_schreiben_legt_nicht_doppelt_an(self):
        job = self.queue(op="create", name="Neu", tmp_id="tmp-1")
        db.rekordbox_job_mark(self.conn, job, 1.0)
        self.nodes.append({"id": "42", "name": "Neu", "parent": None, "kind": "playlist"})
        self.assertEqual(self.step()["result"]["id"], "42")
        self.rb["create_playlist"].assert_not_called()

    def test_fehler_beim_austragen_legt_nicht_doppelt_an(self):
        self.queue(op="create", name="Neu", tmp_id="tmp-1")

        def create(n, parent, folder):
            self.nodes.append({"id": "77", "name": n, "parent": parent, "kind": "playlist"})
            return {"id": "77", "name": n}
        self.rb["create_playlist"].side_effect = create
        with mock.patch.object(db, "rekordbox_job_done", side_effect=RuntimeError("database is locked")):
            self.assertIn("failed", self.step())
        self.assertEqual(self.step()["result"]["id"], "77")
        self.assertEqual(self.rb["create_playlist"].call_count, 1)

    def test_fehler_nach_dem_speichern_legt_nicht_doppelt_an(self):
        """commit() schreibt erst master.db, dann masterPlaylists6.xml: scheitert nur die zweite Datei."""
        self.queue(op="create", name="Neu", tmp_id="tmp-1")

        def create(n, parent, folder):
            self.nodes.append({"id": "77", "name": n, "parent": parent, "kind": "playlist"})
            raise PermissionError("masterPlaylists6.xml")
        self.rb["create_playlist"].side_effect = create
        self.assertIn("failed", self.step())
        self.assertEqual(self.step()["result"]["id"], "77")
        self.assertEqual(self.rb["create_playlist"].call_count, 1)

    def test_fehler_ohne_schreiben_uebernimmt_spaeter_keine_fremde(self):
        self.queue(op="create", name="Neu", tmp_id="tmp-1")
        self.rb["create_playlist"].side_effect = OSError("gesperrt")
        self.assertIn("failed", self.step())
        self.assertIsNone(db.rekordbox_jobs(self.conn)[0]["started_ts"])
        self.nodes.append({"id": "42", "name": "Neu", "parent": None, "kind": "playlist"})   # vom Nutzer
        self.rb["create_playlist"].side_effect = lambda n, parent, folder: {"id": "77", "name": n}
        self.assertEqual(self.step()["result"]["id"], "77")

    def test_uebernommen_wird_nur_dieselbe_art(self):
        one = self.rules("House")
        for number, (there, extra) in enumerate((("playlist", {"rules": one}), ("smart", {}), ("smart", {"folder": True}))):
            self.nodes[1:] = [{"id": "42", "name": "Neu", "parent": None, "kind": there}]
            db.rekordbox_job_mark(self.conn, self.queue(op="create", name="Neu", tmp_id=f"tmp-{number}", **extra), 1.0)
            self.rb["create_playlist"].side_effect = lambda n, parent, folder: {"id": "77", "name": n}
            with mock.patch.object(rekordbox, "create_smart_playlist", return_value={"id": "77", "name": "Neu"}):
                self.assertEqual(self.step()["result"]["id"], "77", (there, extra))
        # Kopie einer Smart Playlist: eine Playlist gleichen Namens ist sie nicht, eine Smart Playlist schon.
        for kind, want in (("playlist", "77"), ("smart", "42")):
            self.nodes[:] = [{"id": "6", "name": "Regeln", "parent": None, "kind": "smart"},
                             {"id": "42", "name": "Kopie", "parent": None, "kind": kind}]
            db.rekordbox_job_mark(self.conn, self.queue(op="duplicate", id="6", name="Kopie", tmp_id=f"tmp-{kind}"), 1.0)
            with mock.patch.object(rekordbox, "duplicate_playlist", return_value={"id": "77", "name": "Kopie", "ids": {}}):
                self.assertEqual(self.step()["result"]["id"], want)

    def test_abbruch_vor_dem_schreiben_uebernimmt_keine_fremde(self):
        self.nodes.append({"id": "42", "name": "Neu", "parent": None, "kind": "playlist"})
        self.queue(op="create", name="Neu", tmp_id="tmp-1")
        self.rb["create_playlist"].side_effect = KeyboardInterrupt      # TrackTab wird mittendrin beendet
        with self.assertRaises(KeyboardInterrupt):
            self.step()
        self.assertTrue(db.rekordbox_jobs(self.conn)[0]["started_ts"])
        self.rb["create_playlist"].side_effect = lambda n, parent, folder: {"id": "77", "name": n}
        self.assertEqual(self.step()["result"]["id"], "77")

    def test_abgelehnte_tracks_bleiben_vorgemerkt(self):
        self.queue(op="add", id="5", paths=[A, B, C])
        self.queue(op="rename", id="5", name="X", node_name="Techno")
        bad = {A}

        def push(paths, rows, pid):
            ok = [p for p in paths if p not in bad]
            return {"added": ok, "skipped": [], "errors": {p: "kaputt" for p in paths if p in bad}}
        self.push = push
        out = self.step()
        self.assertEqual((out["done"], out["result"]["added"], out["result"]["errors"]), (False, [B, C], {A: "kaputt"}))
        job = db.rekordbox_jobs(self.conn)[0]
        self.assertEqual((job["paths"], job["error"]), ([A], "a.mp3: kaputt"))
        self.assertEqual(self.step()["failed"], "a.mp3: kaputt")     # kein Fortschritt
        self.assertEqual(db.rekordbox_job_count(self.conn), 2)
        bad.clear()
        self.assertTrue(self.step()["done"])

    def test_gescheiterter_auftrag_haelt_die_uebrigen_nicht_auf(self):
        stuck = self.queue(op="add", id="5", paths=[A])
        later = self.queue(op="add", id="5", paths=[B])
        copy = self.queue(op="duplicate", id="5", name="Kopie", tmp_id="tmp-1")
        inside = self.queue(op="add", id="tmp-1", paths=[C])
        self.queue(op="rename", id="5", name="X", node_name="Techno")
        self.missing = {A}
        self.assertEqual(self.step()["job"]["id"], stuck)
        out = self.step([stuck])
        self.assertEqual((out["job"]["op"], out.get("failed")), ("rename", None))
        self.assertEqual(self.step([stuck]), {"job": None, "done": True, "left": 4})
        self.assertEqual([j["id"] for j in db.rekordbox_jobs(self.conn)], [stuck, later, copy, inside])
        self.assertEqual(self.pushed, [])

    def test_ordnerkopie_wartet_auf_alles_davor_und_haelt_alles_danach(self):
        """Was in einem Ordner liegt, kennt die Warteschlange nicht: Reihenfolge wahren."""
        before = self.queue(op="rename", id="9", name="Y", node_name="Z")
        stuck = self.queue(op="add", id="5", paths=[A])
        copy = self.queue(op="duplicate", id="6", name="Kopie", folder=True, tmp_id="tmp-1")
        after = self.queue(op="move", id="5")
        jobs = db.rekordbox_jobs(self.conn)
        self.assertEqual(rbjobs.held(jobs, {stuck}), {stuck, copy, after})
        self.assertEqual(rbjobs.held(jobs, {copy}), {copy, after})
        self.assertEqual(rbjobs.held(jobs, set()), set())
        self.assertNotIn(before, rbjobs.held(jobs, {stuck}))

    def test_abgebrochene_ordnerkopie_wird_uebernommen(self):
        """Der Ordner entsteht mit allem darin auf einmal: steht er da, ist die Kopie fertig."""
        self.nodes = [{"id": "6", "name": "Sets", "parent": None, "kind": "folder"},
                      {"id": "42", "name": "Kopie", "parent": None, "kind": "folder"}]
        job = self.queue(op="duplicate", id="6", name="Kopie", folder=True, tmp_id="tmp-1")
        db.rekordbox_job_mark(self.conn, job, 1.0)
        self.assertEqual(self.step()["result"]["id"], "42")
        self.rb["duplicate_playlist"].assert_not_called()

    def test_kennung_des_stands_aendert_sich_auch_bei_gleicher_anzahl(self):
        first = self.queue(op="add", id="5", paths=[A, B])
        seen = [db.rekordbox_jobs_rev(self.conn)]
        db.rekordbox_job_drop_paths(self.conn, first, [A])
        seen.append(db.rekordbox_jobs_rev(self.conn))
        db.rekordbox_jobs_discard(self.conn, [first])
        self.queue(op="add", id="5", paths=[B])
        seen.append(db.rekordbox_jobs_rev(self.conn))
        self.assertEqual(len(set(seen)), 3)

    def test_verwerfen_waehrend_der_uebertragung_wird_abgelehnt(self):
        job = self.queue(op="create", name="Neu", tmp_id="tmp-1")
        handler = server._Handler.__new__(server._Handler)
        handler._json_payload = lambda: {"ids": [job]}
        handler._fail, handler._json = mock.Mock(), mock.Mock()
        with server._Handler._rekordbox_jobs_lock:
            handler._post_rekordbox_jobs_discard()
        self.assertEqual((handler._fail.call_args.args[1], db.rekordbox_job_count(self.conn)), (409, 1))
        handler._post_rekordbox_jobs_discard()
        self.assertEqual((handler._json.call_args.args[0]["jobs"], db.rekordbox_job_count(self.conn)), ([], 0))
        self.assertFalse(server._Handler._rekordbox_jobs_lock.locked())

    def test_ziel_weg_faellt_weg_anderer_fehler_bleibt(self):
        self.queue(op="rename", id="5", name="X", node_name="Techno")
        self.rb["rename_playlist"].side_effect = rekordbox.PlaylistChanged("heisst anders")
        self.assertEqual((self.step()["dropped"], db.rekordbox_job_count(self.conn)), ("heisst anders", 0))
        self.queue(op="move", id="5")
        self.rb["move_playlist"].side_effect = ValueError("Kreis")
        self.assertEqual(self.step()["failed"], "Kreis")
        self.assertEqual(db.rekordbox_jobs(self.conn)[0]["error"], "Kreis")

    def test_viele_neue_tracks_in_schritten(self):
        paths = [f"/m/{i}.mp3" for i in range(25)]
        for p in paths:
            add_track(self.conn, p)
        self.queue(op="add", id="5", paths=paths)
        self.assertEqual([self.step()["done"] for _ in range(3)], [False, False, True])
        self.assertEqual([p for _, part in self.pushed for p in part], paths)
        self.assertEqual(max(len(part) for _, part in self.pushed), rbjobs.STEP_NEW)

    def test_nicht_erreichbar_bleibt_geloescht_wird_gemeldet(self):
        self.queue(op="add", id="5", paths=[A, B, C])
        self.conn.execute("DELETE FROM files WHERE path = ?", (C,))
        self.conn.commit()
        self.missing = {B, C}
        out = self.step()
        self.assertEqual((out["done"], out["result"]["added"], list(out["result"]["errors"])), (False, [A], [C]))
        self.assertEqual(db.rekordbox_jobs(self.conn)[0]["paths"], [B])
        self.assertIn("nicht erreichbar", self.step()["failed"])

    def test_abgezogene_platte_haelt_die_erreichbaren_nicht_auf(self):
        paths = [f"/m/{i}.mp3" for i in range(130)]
        for p in paths:
            add_track(self.conn, p)
        away, near = paths[:105], paths[105:]        # mehr als ein Schritt voll
        self.queue(op="add", id="5", paths=paths)
        self.missing = set(away)
        self.assertEqual([self.step().get("failed") for _ in range(3)], [None] * 3)
        self.assertEqual([p for _, part in self.pushed for p in part], near)
        self.assertIn("nicht erreichbar", self.step()["failed"])
        self.missing = set()
        while not self.step()["done"]:
            pass
        self.assertEqual([p for _, part in self.pushed for p in part], near + away)
        self.assertEqual(db.rekordbox_job_count(self.conn), 0)

    def test_alter_pfad_in_rekordbox_erst_nachziehen(self):
        self.queue(op="add", id="5", paths=[A])
        db.rekordbox_pending_add_rename(self.conn, A, "/alt/a.mp3")
        self.assertIn("alten Pfad", self.step()["failed"])
        self.assertEqual((self.pushed, db.rekordbox_job_count(self.conn)), ([], 1))

    def test_verwerfen_nimmt_abhaengiges_mit(self):
        new = self.queue(op="create", name="Neu", tmp_id="tmp-1", folder=True)
        self.queue(op="create", name="Darin", parent_id="tmp-1", tmp_id="tmp-2")
        self.queue(op="add", id="tmp-2", paths=[A])
        keep = self.queue(op="move", id="5", before_id="tmp-1")
        db.rekordbox_jobs_discard(self.conn, [new])
        left = db.rekordbox_jobs(self.conn)
        self.assertEqual([(j["id"], j["before_id"]) for j in left], [(keep, None)])
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM rekordbox_job_items").fetchone()[0], 0)

    def test_verworfenes_umbenennen_vererbt_den_alten_namen(self):
        first = self.queue(op="rename", id="5", name="B", node_name="A")
        self.queue(op="rename", id="5", name="C", node_name="B")
        db.rekordbox_jobs_discard(self.conn, [first])
        self.assertEqual(db.rekordbox_jobs(self.conn)[0]["node_name"], "A")

    def test_vormerken_prueft_kennung_und_doppeltes(self):
        for bad in ({"op": "delete", "id": "5"}, {"op": "add", "id": "tmp-weg"}, {"op": "create", "name": "X"},
                    {"op": "rename", "id": "5"}):
            with self.assertRaises(ValueError):
                self.queue(**bad)
        self.queue(op="add", id="5", paths=[B])
        self.assertEqual(rbjobs.already_there("5", [A, B, C], db.rekordbox_jobs(self.conn)), [A, B])

    def test_umbenannte_datei_wandert_in_allen_auftraegen_mit(self):
        self.queue(op="add", id="5", paths=[A])
        self.queue(op="add", id="6", paths=[A, B])
        db.move_path(self.conn, A, "/m/neu.mp3")
        self.assertEqual([j["paths"] for j in db.rekordbox_jobs(self.conn)], [["/m/neu.mp3"], ["/m/neu.mp3", B]])


class MusicCopy(unittest.TestCase):
    def run_copy(self, fail):
        calls = []

        def script(text, args, what, timeout=120):
            calls.append(("make new" in text and "anlegen") or ("delete (first" in text and "loeschen") or "fuellen")
            if calls[-1] == "fuellen" and fail:
                raise fail
            return "NEU\n"
        with mock.patch.object(media, "_run_music_script", side_effect=script):
            try:
                return media.music_duplicate_playlist("ALT", "Kopie"), calls
            except media.MediaToolMissing as exc:
                return exc, calls

    def test_halbe_kopie_wird_wieder_geloescht(self):
        self.assertEqual(self.run_copy(None), ("NEU", ["anlegen", "fuellen"]))
        for fail in (media.MediaToolMissing("kaputt"), subprocess.TimeoutExpired("osascript", 300)):
            exc, calls = self.run_copy(fail)
            self.assertIsInstance(exc, media.MediaToolMissing)
            self.assertEqual(calls, ["anlegen", "fuellen", "loeschen"])


class LateStart(unittest.TestCase):
    def test_commit_reports_a_late_start_as_running(self):
        """pyrekordbox' eigene Ablehnung muss als RekordboxRunning ankommen, alles andere unveraendert."""
        for text, kind in (("Rekordbox is running. Please close Rekordbox before commiting changes.", rekordbox.RekordboxRunning),
                           ("etwas anderes", RuntimeError)):
            handle = mock.Mock()
            handle.commit.side_effect = RuntimeError(text)
            with mock.patch.object(rekordbox, "_check_writable"):
                rekordbox._guard_commit(handle)
                with self.assertRaises(RuntimeError) as caught:
                    handle.commit()
            self.assertIs(type(caught.exception), kind)

    def test_presence_is_read_while_rekordbox_runs(self):
        """Der Abgleich liest nur: weder Sicherung noch Schreibpruefung duerfen ihn aufhalten."""
        row = mock.Mock(FolderPath="/a.mp3", ID=7, rb_local_deleted=0)
        lib = mock.Mock()
        lib.MasterDatabase.return_value.get_content.return_value = [row]
        running = mock.Mock(side_effect=rekordbox.RekordboxRunning("laeuft"))
        with mock.patch.multiple(rekordbox, _import_pyrekordbox=lambda: lib, _check_writable=running, _cached_db=None,
                                 _stub_pyrekordbox_config=mock.DEFAULT, _backed_up_today=lambda: True,
                                 _resolve_master_db_path=lambda: Path("/gibt/es/nicht/master.db")):
            self.assertEqual(rekordbox.collection_ids(), {"/a.mp3": "7"})
        running.assert_not_called()


if __name__ == "__main__":
    unittest.main()
