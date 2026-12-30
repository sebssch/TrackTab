"""Playlisten und Ordner in Rekordbox duplizieren: Regelwerk smarter Listen, Inhalt, Pruefung im Endpunkt."""

import datetime
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import rbsmart, rekordbox, server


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


    # ── Smart Playlists anlegen und aendern ──
    RULES = {"match": "any", "conditions": [
        {"prop": "genre", "op": rbsmart.HAS, "unit": "", "left": 'Drum & "Bass" />', "right": ""},
        {"prop": "myTag", "op": rbsmart.HAS, "unit": "", "left": "3174392297", "right": ""}]}

    def test_smart_anlegen(self):
        out = rekordbox.create_smart_playlist("Neu", "100", self.RULES)
        node = self.db.get_playlist(ID=out["id"])
        self.assertEqual((node.Attribute, node.ParentID, node.Seq, out["kind"]), (4, "100", 4, "smart"))
        self.assertIn(f'<NODE Id="{rbsmart.signed_id(out["id"])}" LogicalOperator="2" AutomaticUpdate="0">', node.SmartList)
        self.assertIn('ValueLeft="-1120574999"', node.SmartList, "My Tag als int32 mit Vorzeichen")
        self.assertEqual(rbsmart.parse(node.SmartList), self.RULES)

    def test_regeln_aendern_nur_vom_bekannten_stand(self):
        base = rbsmart.parse(SmartRules.XML)
        rekordbox.set_smart_rules("121", self.RULES, base)
        xml = self.db.get_playlist(ID="121").SmartList
        self.assertEqual(rbsmart.parse(xml), self.RULES)
        self.assertIn('Id="888169998"', xml, "uebrige Angaben bleiben")
        rekordbox.set_smart_rules("121", self.RULES, base)       # schon geschrieben: kein Fehler
        other = {"match": "all", "conditions": [{"prop": "year", "op": rbsmart.GT, "unit": "", "left": "2000", "right": ""}]}
        with self.assertRaises(rekordbox.PlaylistChanged):
            rekordbox.set_smart_rules("121", other, base)
        self.assertEqual(self.db.get_playlist(ID="121").SmartList, xml)
        with self.assertRaises(rekordbox.PlaylistNotFound):
            rekordbox.set_smart_rules("110", other, base)

    def test_datum_ist_und_zwischen_zaehlen_den_ganzen_tag(self):
        from sqlalchemy import text
        for cid, day in (("1", "2024-05-01"), ("2", "2024-05-31"), ("3", "2024-06-01")):
            self.db.session.execute(text("UPDATE djmdContent SET StockDate = :d WHERE ID = :i"), {"d": day, "i": cid})

        def hits(op, left, right="", match="all", extra=()):
            rules = {"match": match, "conditions": [
                {"prop": "stockDate", "op": op, "unit": "", "left": left, "right": right}, *extra]}
            return sorted(c.ID for c in rekordbox._smart_query(self.db, rbsmart.build(rules, 1)))
        self.assertEqual(hits(rbsmart.RANGE, "2024-05-01", "2024-05-31"), ["1", "2"])
        self.assertEqual(hits(rbsmart.EQ, "2024-06-01"), ["3"])
        self.assertEqual(hits(rbsmart.NE, "2024-06-01"), ["1", "2"])
        self.assertEqual(hits(rbsmart.LT, "2024-05-31"), ["1"], "vor zaehlt den Tag selbst nicht")
        self.assertEqual(hits(rbsmart.GT, "2024-05-31"), ["3"])
        name = {"prop": "stockDate", "op": rbsmart.GT, "unit": "", "left": "2024-05-15", "right": ""}
        self.assertEqual(hits(rbsmart.EQ, "2024-05-01", extra=[name]), [])
        self.assertEqual(hits(rbsmart.EQ, "2024-05-01", match="any", extra=[name]), ["1", "2", "3"])

    def test_ersetzen_behaelt_label_und_remixer_aus_tracktab(self):
        from pyrekordbox.masterdb import models

        def add(db, path, **kwargs):
            now = datetime.datetime.now()
            row = models.DjmdContent.create(ID=path, UUID=path, FolderPath=path, rb_local_deleted=0,
                                            created_at=now, updated_at=now, **kwargs)
            db.add(row)
            return row
        row = {**{f: "" for f in rekordbox.TAG_FIELDS}, "title": "T", "sample_rate": 44100, "declared_kbps": 256}
        for old_id, own, label, remixer in (("1", {"label": "Neu", "remixer": "Neuer"}, "Neu", "Neuer"),
                                            ("2", {}, None, "Alter Remixer")):
            old = self.db.get_content(ID=old_id)
            old.LabelID, old.RemixerID = "", rekordbox._get_or_create_artist(self.db, "Alter Remixer").ID
            self.db.flush()
            with mock.patch.object(rekordbox, "_prepare_new_track", return_value={}), \
                    mock.patch.object(rekordbox, "_stash_analysis", return_value=(None, [])), \
                    mock.patch.object(rekordbox, "_add_content_fresh", add):
                out = rekordbox.replace_track(old_id, f"/m/{old_id}.m4a", {**row, **own}, None)
            self.db.session.expire_all()
            new = self.db.get_content(ID=out["content_id"])
            self.assertEqual((new.Label and new.Label.Name, new.Remixer and new.Remixer.Name), (label, remixer))

    def test_bpm_bewertung_und_farbe_zaehlen_auch_ungesetzt(self):
        from sqlalchemy import text
        for cid, bpm, stars, color in (("1", 12800, 5, "2"), ("2", 12799, 0, "0"), ("3", 12913, None, None)):
            self.db.session.execute(text("UPDATE djmdContent SET BPM = :b, Rating = :r, ColorID = :c WHERE ID = :i"),
                                    {"b": bpm, "r": stars, "c": color, "i": cid})

        def hits(prop, op, left, right="", match="all"):
            rules = rbsmart.clean({"match": match, "conditions": [
                {"prop": prop, "op": op, "unit": "", "left": left, "right": right}]})
            return sorted(c.ID for c in rekordbox._smart_query(self.db, rbsmart.build(rules, 1)))
        self.assertEqual(hits("bpm", rbsmart.EQ, "12800"), ["1"])
        self.assertEqual(hits("bpm", rbsmart.RANGE, "12750", "12849"), ["1", "2"])
        self.assertEqual(hits("rating", rbsmart.EQ, "0"), ["2", "3"])
        self.assertEqual(hits("rating", rbsmart.GT, "3"), ["1"])
        self.assertEqual(hits("grouping", rbsmart.EQ, "0"), ["2", "3"])
        self.assertEqual(hits("grouping", rbsmart.NE, "2"), ["2", "3"])


class Rules(unittest.TestCase):
    def one(self, prop, op, left, right="", unit="", keep=None):
        return rbsmart.clean({"match": "all", "conditions": [
            {"prop": prop, "op": op, "unit": unit, "left": left, "right": right}]}, keep)["conditions"][0]

    def test_gueltige_regeln(self):
        self.assertEqual(self.one("genre", rbsmart.HAS, " House ", "weg", "weg"),
                         {"prop": "genre", "op": 8, "unit": "", "left": "House", "right": ""})
        self.assertEqual(self.one("stockDate", rbsmart.LAST, "6", unit="month")["unit"], "month")
        self.assertEqual(self.one("year", rbsmart.RANGE, "1990", "1999")["right"], "1999")

    def test_ungueltige_regeln(self):
        for args in (("genre", rbsmart.HAS, " "), ("genre", rbsmart.GT, "x"), ("year", rbsmart.EQ, "19x"),
                     ("year", rbsmart.RANGE, "1999", "1990"), ("stockDate", rbsmart.GT, "2024-02-31"),
                     ("stockDate", rbsmart.LAST, "6", "", "week"), ("stockDate", rbsmart.LAST, "0", "", "day"),
                     ("myTag", rbsmart.HAS, "abc"), ("cutoff", rbsmart.EQ, "1"), ("genre", rbsmart.HAS, "a\x00")):
            with self.subTest(args), self.assertRaises(ValueError):
                self.one(*args)
        with self.assertRaises(ValueError):
            rbsmart.clean({"match": "all", "conditions": []})

    def test_schreibweise_wie_in_rekordbox(self):
        # Abgelesen an einer in Rekordbox 7 angelegten Liste (BPM 128,11, 5 Sterne, Farbe, Datum).
        xml = ('<NODE Id="-1439795204" LogicalOperator="1" AutomaticUpdate="0">'
               '<CONDITION PropertyName="bpm" Operator="1" ValueUnit="0" ValueLeft="12811" ValueRight="0"/>'
               '<CONDITION PropertyName="bpm" Operator="3" ValueUnit="0" ValueLeft="12913" ValueRight="0"/>'
               '<CONDITION PropertyName="rating" Operator="1" ValueUnit="" ValueLeft="5" ValueRight="0"/>'
               '<CONDITION PropertyName="grouping" Operator="2" ValueUnit="" ValueLeft="5" ValueRight=""/>'
               '<CONDITION PropertyName="dateReleased" Operator="1" ValueUnit="" ValueLeft="2026-12-13" ValueRight=""/>'
               '<CONDITION PropertyName="myTag" Operator="8" ValueUnit="" ValueLeft="134264333" ValueRight=""/></NODE>')
        rules = rbsmart.parse(xml)
        bare = {"match": "all", "conditions": [{**c, "unit": "", "right": ""} for c in rules["conditions"]]}
        self.assertEqual(rbsmart.build(rbsmart.clean(bare), 2855172092), xml)
        for args in (("rating", rbsmart.EQ, "6"), ("grouping", rbsmart.GT, "1"), ("bpm", rbsmart.EQ, "128.1")):
            with self.subTest(args), self.assertRaises(ValueError):
                self.one(*args)

    def test_unbekanntes_feld_wird_nicht_geschrieben_aber_behalten(self):
        with self.assertRaises(ValueError):
            self.one("discNo", rbsmart.EQ, "1")
        old = {"match": "all", "conditions": [{"prop": "discNo", "op": 1, "unit": "", "left": " 1", "right": "2"}]}
        self.assertEqual(self.one("discNo", 1, " 1", "2", keep=old)["left"], " 1")
        with self.assertRaises(ValueError):
            self.one("discNo", 1, "1", "3", keep=old)

    def test_mix_name_und_erstelldatum_ohne_geratenen_inhalt(self):
        # Abgelesen an einer in Rekordbox 7 angelegten Liste.
        xml = ('<NODE Id="-1439795204" LogicalOperator="1" AutomaticUpdate="0">'
               '<CONDITION PropertyName="dateCreated" Operator="5" ValueUnit="" ValueLeft="2026-12-21" ValueRight="2026-12-27"/>'
               '<CONDITION PropertyName="mixName" Operator="8" ValueUnit="" ValueLeft="???" ValueRight=""/></NODE>')
        rules = rbsmart.clean(rbsmart.parse(xml))
        self.assertEqual(rbsmart.build(rules, 2855172092), xml)
        for cond in rules["conditions"]:
            # pyrekordbox liesse mixName still weg: die Liste zeigte dann die ganze Sammlung.
            one = {"match": "all", "conditions": [cond]}
            self.assertIsNone(rekordbox.smart_match_count(one))
            with self.assertRaises(ValueError):
                rekordbox._smart_query(None, rbsmart.build(one, 1))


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
