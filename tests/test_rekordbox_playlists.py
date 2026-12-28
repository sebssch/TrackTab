"""Playlisten und Ordner in Rekordbox duplizieren: Regelwerk smarter Listen, Inhalt, Pruefung im Endpunkt."""

import datetime
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import rekordbox, server


class SmartRules(unittest.TestCase):
    XML = ('<NODE Id="888169998" LogicalOperator="1" AutomaticUpdate="0">'
           '<CONDITION PropertyName="myTag" Operator="8" ValueUnit="" ValueLeft="77" ValueRight=""/></NODE>')

    def test_nur_die_id_wird_ersetzt(self):
        self.assertEqual(rekordbox._smart_rules_for(self.XML, "121069591"),
                         self.XML.replace("888169998", "121069591"))

    def test_grosse_id_steht_als_int32_mit_vorzeichen(self):
        # An echtem Material: Playlist 3174392297 traegt Id="-1120574999".
        out = rekordbox._smart_rules_for(self.XML, 3174392297)
        self.assertIn('<NODE Id="-1120574999" ', out)
        self.assertEqual(rekordbox._smart_rules_for(out, 888169998), self.XML)


class DuplicateFolder(unittest.TestCase):
    """An einer eigenen, leeren master.db im Temp-Ordner (unverschluesselt)."""

    def setUp(self):
        from pyrekordbox import MasterDatabase
        from pyrekordbox.masterdb import models
        from sqlalchemy import create_engine
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "master.db"
        engine = create_engine(f"sqlite:///{path}")
        now = datetime.datetime.now()
        stamps = {"created_at": now, "updated_at": now, "rb_local_deleted": 0}

        def node(id_, name, kind, parent="root", seq=1, dead=0, xml=None):
            return {"ID": id_, "Name": name, "Attribute": kind, "ParentID": parent, "Seq": seq, "UUID": id_,
                    "SmartList": xml, **stamps, "rb_local_deleted": dead}
        rows = {models.DjmdPlaylist: [
            node("100", "Sets", 1), node("200", "Danach", 0, seq=2),
            node("110", "B zuerst", 0, "100", 1), node("120", "Unter", 1, "100", 2),
            node("130", "Weg", 0, "100", 3, dead=1), node("140", "Leer", 1, "100", 4),
            node("121", "Regeln", 4, "120", 1, xml=SmartRules.XML), node("122", "Tief", 0, "120", 2)],
            models.DjmdContent: [{"ID": c, "FolderPath": f"/m/{c}.mp3", "UUID": c, **stamps} for c in ("1", "2", "3")],
            models.DjmdSongPlaylist: [
                {"ID": f"{pl}-{no}", "PlaylistID": pl, "ContentID": c, "TrackNo": no, "UUID": f"{pl}-{no}", **stamps, "rb_local_deleted": dead}
                for pl, no, c, dead in (("110", 1, "2", 0), ("110", 2, "1", 0), ("110", 3, "3", 1), ("110", 4, "2", 0), ("122", 1, "3", 0))],
            models.AgentRegistry: [{"registry_id": "localUpdateCount", "int_1": 1, "created_at": now, "updated_at": now}]}
        with engine.begin() as conn:
            # Ohne die NOT-NULL-Angaben der Modelle, Rekordbox selbst laesst Felder leer.
            for table in models.Base.metadata.sorted_tables:
                cols = ", ".join(f'"{c.name}" {c.type.compile(engine.dialect)}' for c in table.columns)
                conn.exec_driver_sql(f'CREATE TABLE "{table.name}" ({cols})')
            for model, items in rows.items():
                conn.execute(model.__table__.insert(), items)
        engine.dispose()
        rekordbox._stub_pyrekordbox_config(rekordbox._import_pyrekordbox())
        self.db = MasterDatabase(path=path, db_dir=tmp.name, unlock=False)
        self.addCleanup(self.db.close)
        for target, name, value in ((rekordbox, "_check_writable", lambda: None),
                                    (rekordbox, "_with_malformed_retry", lambda mod, fn: fn(self.db))):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        # Laeuft auf dem Rechner gerade Rekordbox, lehnte pyrekordbox das Speichern sonst ab.
        pid = mock.patch("pyrekordbox.masterdb.database.get_rekordbox_pid", return_value=0)
        pid.start()
        self.addCleanup(pid.stop)

    def tree(self, parent):
        out = []
        for n in rekordbox._live_children(self.db, parent):
            songs = [s.ContentID for s in rekordbox._live_songs(self.db, n.ID)]
            out.append((n.Name, n.Attribute, n.Seq, songs, self.tree(n.ID)))
        return out

    def test_ordner_mit_allem_darin(self):
        before = self.tree("100")
        out = rekordbox.duplicate_playlist("100", "Sets (Kopie)")
        self.assertEqual((out["kind"], out["parent"], out["tracks"]), ("folder", None, 4))
        self.assertEqual([(n[0], n[2]) for n in self.tree("root")], [("Sets", 1), ("Sets (Kopie)", 2), ("Danach", 3)])
        self.assertEqual(self.tree("100"), before, "Original unveraendert")
        want = [("B zuerst", 0, 1, ["2", "1", "2"], []),
                ("Unter", 1, 2, [], [("Regeln", 4, 1, [], []), ("Tief", 0, 2, ["3"], [])]),
                ("Leer", 1, 3, [], [])]
        self.assertEqual(self.tree(out["id"]), want)
        # Zuordnung fuer den Client: jeder lebende Knoten darin, der Ordner selbst steht in "id".
        self.assertEqual(set(out["ids"]), {"110", "120", "121", "122", "140"})
        smart = self.db.get_playlist(ID=out["ids"]["121"])
        self.assertEqual(smart.SmartList, rekordbox._smart_rules_for(SmartRules.XML, smart.ID))

    def test_scheitert_etwas_darin_entsteht_nichts(self):
        before = self.tree("root")
        with mock.patch.object(rekordbox, "_smart_rules_for", side_effect=RuntimeError("kaputt")):
            with self.assertRaises(RuntimeError):
                rekordbox.duplicate_playlist("100", "Sets (Kopie)")
        self.db.session.rollback()
        self.assertEqual(self.tree("root"), before)


class DuplicateEndpoint(unittest.TestCase):
    def call(self, payload):
        h = server._Handler.__new__(server._Handler)
        sent = {}
        h._json_payload = lambda: payload
        h._json = lambda data, *a, **k: sent.update(ok=data)
        h._fail = lambda msg, *a, **k: sent.update(fail=msg)
        seen = []

        def write(fn, session=""):
            seen.append(session)
            return fn()

        h._rekordbox_write = write
        with mock.patch.object(rekordbox, "duplicate_playlist",
                               side_effect=lambda i, n: {"id": "9", "name": n, "von": i}) as dup:
            h._post_rekordbox_playlist_edit()
        return sent, seen, dup

    def test_duplizieren_mit_token_des_laufs(self):
        sent, seen, _ = self.call({"op": "duplicate", "id": "5", "name": "Kopie", "session": "tok"})
        self.assertEqual((sent["ok"]["id"], sent["ok"]["von"], seen), ("9", "5", ["tok"]))

    def test_ohne_name_wird_nichts_geschrieben(self):
        sent, seen, dup = self.call({"op": "duplicate", "id": "5", "name": " "})
        self.assertIn("fail", sent)
        self.assertEqual((seen, dup.called), ([], False))


if __name__ == "__main__":
    unittest.main()
