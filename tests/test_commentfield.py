"""Kommentar-Feld nach Muster (app/commentfield.py)."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mutagen.id3 import ID3, TXXX

from app import commentfield as cf
from app import config, db, settings

CFG = {"comment_pattern": "{key} - {bpm} - {energy} - {comment}", "comment_mode": "keep", "comment_auto": True,
       "comment_markers": ["---", "---MIXTAPE"], "comment_skip_genres": ["Mixtape"], "key_notation": "camelot"}
FULL = cf.values(CFG, "8A", 128.0, 7.2, 5, "Party", "House", 2013)


def new(comment, known=FULL, genre="", last=None, **cfg):
    return cf.plan({**CFG, **cfg}, comment, known, genre, last).new


class Plan(unittest.TestCase):
    def test_writes_what_is_known_and_adds_the_rest_later(self):
        first = cf.plan(CFG, "", cf.values(CFG, energy=7))
        self.assertEqual(first.new, "E7")
        self.assertEqual(new("E7", last=first.entry), "8A - 128 - E7")
        self.assertEqual(new("E7"), "8A - 128 - E7")           # auch ohne Merkzettel
        self.assertIsNone(new("8A - 128 - E7"))
        self.assertIsNone(new("", cf.values(CFG)))

    def test_keep_and_update(self):
        self.assertEqual(new("10B - 98"), "10B - 98 - E7")
        self.assertEqual(new("10B - 98", comment_mode="update"), "8A - 128 - E7")
        # "update" ohne bekannten Wert verwirft den vorhandenen nicht.
        self.assertEqual(new("10B - 98", cf.values(CFG, energy=7), comment_mode="update"), "10B - 98 - E7")

    def test_own_text_survives(self):
        self.assertEqual(new("E7 - Purchased at Beatport"), "8A - 128 - E7 - Purchased at Beatport")
        self.assertEqual(new("Purchased at Beatport - 10B - 128 - E8"), "10B - 128 - E8 - Purchased at Beatport")
        self.assertEqual(new("Rock - Pop, 100 % Drum-n-Bass"), "8A - 128 - E7 - Rock - Pop, 100 % Drum-n-Bass")
        p = cf.plan({**CFG, "comment_pattern": "{key} - {bpm}"}, "Mein Text", FULL)
        self.assertEqual((p.new, p.why), (None, "text"))

    def test_text_that_only_looks_like_a_value(self):
        for text in ("Vinyl - B", "Top - 100", "99 - Problems", "Vinyl - 2B", "B", "100"):
            for mode in ("keep", "update"):
                self.assertEqual(new(text, comment_mode=mode), f"8A - 128 - E7 - {text}", (text, mode))
        self.assertEqual(new("8A - Top - 100", comment_mode="update"), "8A - 128 - E7 - Top - 100")
        # Gleicht der Wert dem bekannten oder steht er nicht allein, ist es einer.
        self.assertEqual(new("Mein Text - 128"), "8A - 128 - E7 - Mein Text")
        self.assertEqual(new("Dbm - Text", cf.values(CFG, "12A", 128, 7)), "Dbm - 128 - E7 - Text")
        self.assertEqual(new("Top - 9A - 100", comment_mode="update"), "8A - 128 - E7 - Top")
        self.assertEqual(new("12A"), "12A - 128 - E7")
        self.assertEqual(new("100 BPM - Text", comment_pattern="{bpm} BPM - {comment}", comment_mode="update"),
                         "128 BPM - Text")

    def test_mixed_in_key_energy_is_never_ours(self):
        self.assertEqual(new("8A - 128 - Energy 7"), "8A - 128 - E7")
        self.assertEqual(new("Energy 7", cf.values(CFG, "8A", 128)), "8A - 128")
        self.assertEqual(new("Energy 9", comment_pattern="{key} - {energy_mik}"), "8A - Energy 9")

    def test_parts_dropped_from_the_pattern(self):
        self.assertEqual(new("8A - 128 - E7", comment_pattern="{key} - {bpm} - {comment}"), "8A - 128")
        self.assertEqual(new("8A - 128", comment_pattern="{energy} - {comment}"), "E7 - 8A - 128")

    def test_markers_and_genres_stay(self):
        for text in ("-", "--", "---", "---MIXTAPE", "--- Mixtape", "--Mixtape", "---MIXTAPE Vol. 2"):
            self.assertIsNone(new(text), text)
        self.assertEqual(new("---MIXTAPES"), "8A - 128 - E7 - ---MIXTAPES")
        self.assertIsNone(new("", genre="mixtape"))
        self.assertEqual(new("", genre="House"), "8A - 128 - E7")

    def test_tempo_change_and_double_key(self):
        self.assertEqual(new("12A - 128 - 110"), "12A - 128 - 110 - E7")
        self.assertEqual(new("Dbm - 8A"), "8A - 128 - E7")

    def test_free_values_are_recognised_after_a_new_pattern(self):
        old = {**CFG, "comment_pattern": "{genre} | {year} | {comment}"}
        p = cf.plan(old, "Mein Text", FULL)
        self.assertEqual(p.new, "House | 2013 | Mein Text")
        # Genre und Jahr sind bekannt als Werte: sie werden kein eigener Text.
        self.assertEqual(new(p.new, last=p.entry), "8A - 128 - E7 - Mein Text")
        # Auch wenn sich das Genre inzwischen geaendert hat.
        self.assertIsNone(cf.plan(old, p.new, {**FULL, "genre": "Techno"}, "", p.entry).new)
        self.assertEqual(cf.plan({**old, "comment_mode": "update"}, p.new, {**FULL, "genre": "Techno"}, "", p.entry).new,
                         "Techno | 2013 | Mein Text")
        # Von aussen geaendert: der Merkzettel gilt nicht mehr, der neue Text bleibt.
        self.assertEqual(new("Neu", last=p.entry), "8A - 128 - E7 - Neu")

    def test_running_twice_changes_nothing(self):
        for pattern in ("{key} - {bpm} - {energy} - {comment}", "{comment} | {bpm} BPM | {key}",
                        "{key}, {bpm} - ({year}) - {genre} - {comment}"):
            for text in ("", "Mein Text", "8A - 128", "Text - 9A - 120 - E3", "Energy 4"):
                cfg = {**CFG, "comment_pattern": pattern}
                p = cf.plan(cfg, text, FULL)
                self.assertIsNone(cf.plan(cfg, p.new or text, FULL, "", p.entry).new, (pattern, text, p.new))
                self.assertIsNone(cf.plan(cfg, p.new or text, FULL).new, (pattern, text, p.new))


class Pattern(unittest.TestCase):
    def test_rejects(self):
        for bad in ("{x}", "{comment}", "nur Text", "{key}{bpm}", "{key} {bpm}", "{key} - ", "- {key}", "{key} - - {bpm}",
                    "{key} - {key}", "{key} - ({comment})"):
            with self.assertRaises(ValueError, msg=bad):
                cf.validate_pattern(bad)

    def test_accepts(self):
        self.assertEqual(cf.validate_pattern("  "), "")
        self.assertEqual(cf.validate_pattern(cf.DEFAULT_PATTERN), cf.DEFAULT_PATTERN)
        self.assertEqual(new("", comment_pattern="{bpm} BPM | {key} | ({year})"), "128 BPM | 8A | (2013)")


class OldSettings(unittest.TestCase):
    def test_translated(self):
        def conv(content, existing=None, energy=None):
            return config.comment_from_old({k: v for k, v in (("bpmkey_comment_content", content),
                ("bpmkey_comment_existing", existing), ("genremood_write_energy", energy)) if v})
        self.assertEqual(conv("key_bpm_energy", "complete"),
                         {"comment_pattern": "{key} - {bpm} - {energy} - {comment}", "comment_mode": "keep"})
        self.assertEqual(conv("key_bpm", "if_empty"), {"comment_pattern": "{key} - {bpm}", "comment_mode": "keep"})
        self.assertEqual(conv("energy", "append"), {"comment_pattern": "{comment} - {energy}", "comment_mode": "update"})
        self.assertEqual(conv("none", None, "comment")["comment_pattern"], "{energy} - {comment}")
        self.assertEqual(conv("none", "complete"), {})

    def test_saving_and_reset_retire_the_old_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            before = config.base_dir()
            config.use_base_dir(tmp)
            try:
                settings._dump_local({"bpmkey_comment_content": "key_bpm_energy", "bpmkey_comment_existing": "complete"})
                config.reload()
                self.assertEqual(config.load()["comment_pattern"], cf.DEFAULT_PATTERN)
                cfg = settings.save({"comment_mode": "update"})
                self.assertEqual((cfg["comment_pattern"], cfg["comment_mode"]), (cf.DEFAULT_PATTERN, "update"))
                self.assertNotIn("bpmkey_comment_content", settings._read_local())
                # Abschalten bleibt abgeschaltet, auch wenn alte Schluessel dastuenden.
                settings._dump_local({"bpmkey_comment_content": "key"})
                config.reload()
                self.assertEqual(settings.save({"comment_pattern": ""})["comment_pattern"], "")
                settings._dump_local({"bpmkey_comment_content": "key"})
                self.assertEqual(settings.reset("commentfield")["comment_pattern"], "")
            finally:
                config.use_base_dir(before)
                config.reload()


class Library(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.conn = db.connect(path=str(Path(self.tmp.name) / "q.db"))
        self.addCleanup(self.conn.close)
        self.add("/a.mp3", "8A - 128")

    def add(self, path, comment, key="8A", bpm=128, energy=7, genre="House", duration=300):
        self.conn.execute("INSERT INTO files (path, mtime, comment, key, bpm, genre, duration_s) VALUES (?, 1, ?, ?, ?, ?, ?)",
                          (path, comment, key, bpm, genre, duration))
        if energy:
            db.save_genremood(self.conn, path, [], {}, energy, "x")
        self.conn.commit()

    def test_plan_map(self):
        self.add("/gleich.mp3", "8A - 128 - E7")
        self.add("/weg.mp3", "")
        self.add("/mix.mp3", "", duration=5000)
        self.conn.execute("INSERT INTO ignored (path) VALUES ('/weg.mp3')")
        plans = cf.plan_map(self.conn, CFG)
        self.assertEqual(plans, {"/a.mp3": {"old": "8A - 128", "new": "8A - 128 - E7"},
                                 "/mix.mp3": {"old": "", "new": "---MIXTAPE", "mark": 1}})
        self.assertEqual(list(cf.plan_map(self.conn, CFG, ["/a.mp3"])), ["/a.mp3"])
        self.assertEqual(cf.plan_map(self.conn, {**CFG, "comment_pattern": ""}), {})

    def analyse(self, cfg=CFG, **existing):
        fields = {}
        entry = cf.after_analysis(self.conn, cfg, "/a.mp3", {"key": "8A", "bpm": 128, "comment": "", **existing}, fields)
        return fields.get("comment"), entry

    def test_analysis_respects_ignored_and_the_switch(self):
        self.assertEqual(self.analyse()[0], "8A - 128 - E7")
        self.assertIsNone(self.analyse({**CFG, "comment_auto": False})[0])
        db.set_issues_ignored(self.conn, [("/a.mp3", cf.CODE)], True)
        self.assertIsNone(self.analyse()[0])
        # Ein neues Muster hebt das Ignorieren nicht auf.
        self.assertIsNone(self.analyse({**CFG, "comment_pattern": "{bpm} | {comment}"})[0])

    def test_unreadable_file_is_read_again_later(self):
        cfg = {**CFG, "comment_pattern": "{key} - {energy_mik}"}
        path = Path(self.tmp.name) / "b.mp3"
        self.add(str(path), "")
        self.assertEqual(cf.fill_mik_energy(self.conn, cfg, [str(path)]), 0)        # Platte ab
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM mik_energy").fetchone()[0], 0)
        tags = ID3()
        tags.add(TXXX(encoding=3, desc="EnergyLevel", text=["7"]))
        tags.save(path)
        self.assertEqual(cf.fill_mik_energy(self.conn, cfg, [str(path)]), 1)
        self.assertEqual(cf.plan_map(self.conn, cfg, [str(path)])[str(path)]["new"], "8A - Energy 7")
        self.assertEqual(cf.fill_mik_energy(self.conn, cfg, [str(path)]), 0)
        # Lesbar, aber kaputt: gilt als "kein Wert", sonst liefe es bei jedem Abruf erneut.
        broken = Path(self.tmp.name) / "c.flac"
        broken.write_bytes(b"kein flac")
        self.add(str(broken), "")
        self.assertEqual(cf.fill_mik_energy(self.conn, cfg, [str(broken)]), 1)

    def test_file_key_beats_measured_key(self):
        fields = {}
        cf.after_analysis(self.conn, CFG, "/a.mp3", {"key": "5A", "bpm": 0, "comment": ""}, fields, "9A", 130)
        self.assertEqual(fields["comment"], "5A - 130 - E7")

    def scan(self):
        with mock.patch.object(cf.tags_mod, "write_tags") as write, mock.patch.object(db, "refresh_stat"), \
                mock.patch("app.audit_log.log"):
            cf.complete_paths(self.conn, CFG, ["/a.mp3"])
        return [c.args for c in write.call_args_list]

    def test_scan_completes_only_own_untouched_entries(self):
        self.assertEqual(self.scan(), [])                       # nie von TrackTab geschrieben
        cf.remember(self.conn, "/a.mp3", {"written": "8A - 128", "text": "", "vals": {"key": "8A", "bpm": "128"}})
        self.assertEqual(self.scan(), [("/a.mp3", {"comment": "8A - 128 - E7"})])
        self.assertEqual(self.scan(), [])
        self.conn.execute("UPDATE files SET comment = 'von Hand'")
        self.assertEqual(self.scan(), [])

    def test_entry_moves_with_the_file(self):
        cf.remember_written(self.conn, CFG, {"/a.mp3": "8A - 128 - E7"})
        db.move_path(self.conn, "/a.mp3", "/b.mp3")
        self.assertEqual([tuple(r) for r in self.conn.execute("SELECT path, written FROM comment_entry")],
                         [("/b.mp3", "8A - 128 - E7")])


if __name__ == "__main__":
    unittest.main()
