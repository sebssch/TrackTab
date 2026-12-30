"""Reine Regeln: Playlist-Abgleich, Einordnung, Dateinamen, Backup-Auswahl."""
import re
import shutil
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from app import backup, classify, config, db, playlistsync, rekordbox, rename, settings, taganomaly
from tests import BASE


class PlaylistMerge(unittest.TestCase):
    def merge(self, now, sides, base, first=None, kind="playlist"):
        return playlistsync.merge(kind, now, sides, {k: set(v) for k, v in base.items()}, first or {})

    def test_nothing_changed(self):
        out = self.merge(["a", "b"], {"music": ["a", "b"]}, {"tracktab": "ab", "music": "ab"})
        self.assertEqual((out["items"], out["music"], out["guard"]), (["a", "b"], {"add": [], "remove": []}, []))

    def test_add_and_remove_travel(self):
        out = self.merge(["a", "b", "c"], {"music": ["b", "d"]}, {"tracktab": "ab", "music": "ab"})
        self.assertEqual(out["items"], ["b", "c", "d"])
        self.assertEqual(out["music"], {"add": ["c"], "remove": []})
        self.assertEqual(out["tracktab"], {"add": ["d"], "remove": ["a"]})

    def test_add_wins_over_remove(self):
        out = self.merge(["a", "x"], {"music": ["x"], "rekordbox": ["a"]},
                         {"tracktab": "a", "music": "a", "rekordbox": "ax"})
        self.assertIn("x", out["items"])

    def test_first_round_only_unites(self):
        out = self.merge(["a"], {"rekordbox": ["b"]}, {"tracktab": "a"}, {"rekordbox": True})
        self.assertEqual(out["items"], ["a", "b"])
        self.assertEqual(out["guard"], [])

    def test_smart_only_goes_outward(self):
        out = self.merge(["a", "b"], {"music": ["b", "z"]}, {}, kind="smart")
        self.assertEqual(out["items"], ["a", "b"])
        self.assertEqual(out["music"], {"add": ["a"], "remove": ["z"]})

    def test_guard_on_emptied_side(self):
        paths = [f"p{i}" for i in range(20)]
        out = self.merge(paths, {"music": []}, {"tracktab": paths, "music": paths})
        self.assertTrue(any(g["side"] == "music" and g.get("empty") for g in out["guard"]))
        self.assertTrue(any(g["side"] == "tracktab" for g in out["guard"]))


class Classify(unittest.TestCase):
    cfg = config.load()

    def verdict(self, cutoff, kbps, family="lossy_mp3", steep=60.0, lowpass=0):
        probe = SimpleNamespace(declared_kbps=kbps, lame_lowpass_hz=lowpass, encoder="", codec_family=family)
        spec = SimpleNamespace(ok=cutoff > 0, error="", cutoff_hz=cutoff, raw_cutoff_hz=cutoff, steepness_db=steep,
                               is_brickwall=steep >= float(self.cfg["steep_brickwall_db"]), at_nyquist=False,
                               gated_blocks=400, plateau_db=0.0, edge_segments=[])
        return classify.classify(probe, spec, self.cfg).verdict

    def test_mp3(self):
        self.assertEqual(self.verdict(20100, 320), classify.VERDICT_OK)
        self.assertEqual(self.verdict(16000, 320), classify.VERDICT_FAKE)
        self.assertEqual(self.verdict(16000, 128), classify.VERDICT_OK)
        self.assertEqual(self.verdict(0, 320), classify.VERDICT_UNKNOWN)

    def test_lame_header_contradicts(self):
        self.assertEqual(self.verdict(19900, 320), classify.VERDICT_OK)
        self.assertNotEqual(self.verdict(19000, 256, lowpass=20600), classify.VERDICT_OK)

    def test_lossless(self):
        self.assertEqual(self.verdict(16000, 0, "lossless"), classify.VERDICT_FAKE)

    def test_from_row_fills_old_rows(self):
        row = dict.fromkeys(("steepness_db", "declared_kbps", "lame_lowpass_hz", "encoder", "codec_family", "cutoff_hz",
                             "edge_segments", "status", "error", "raw_cutoff_hz", "at_nyquist", "gated_blocks",
                             "plateau_db"))
        row.update(status="ok", cutoff_hz=16000, declared_kbps=320, steepness_db=60)
        self.assertEqual(classify.classify(*classify.from_row(row, self.cfg), self.cfg).verdict, classify.VERDICT_FAKE)


class Rename(unittest.TestCase):
    pattern = "{artist}_{title}_{bpm}_{bitrate}"

    def test_name(self):
        meta = {"artist": "Die Ärzte", "title": "Schrei nach Liebe / Live!", "bpm": 128.4, "declared_kbps": 320}
        self.assertEqual(rename.build_name(meta, self.pattern), "die-aerzte_schrei-nach-liebe-live_128bpm_320kbps")

    def test_empty_parts_vanish(self):
        self.assertEqual(rename.build_name({"title": "X", "declared_kbps": 900, "codec_family": "lossless"},
                                           self.pattern), "x")

    def test_identity(self):
        self.assertFalse(rename.has_identity(rename.values_for({"declared_kbps": 320}), self.pattern))

    def test_pattern_check(self):
        for bad in ("", "abc", "{foo}", "{artist}/{title}"):
            with self.subTest(bad), self.assertRaises(ValueError):
                rename.validate_pattern(bad)


class StandardRules(unittest.TestCase):
    """Frueher eingebaute Pruefungen -> Standardregeln (settings.migrate_standard_rules())."""

    def setUp(self):
        self.file = BASE / "config.local.yaml"
        self.before = self.file.read_text("utf-8")
        self.addCleanup(self.write, "")

    def write(self, extra):
        self.file.write_text(self.before + extra, "utf-8")
        config.reload()

    def rules(self):
        settings.migrate_standard_rules()
        return config.load()["replace_rules"]

    def test_fresh_install_writes_only_the_marker(self):
        before = settings._read_local()
        self.assertEqual(self.rules(), config.standard_replace_rules())
        self.assertEqual(settings._read_local(), {**before, "replace_rules_std": 1})
        self.assertEqual(settings.validate_replace_rules(config.standard_replace_rules()),
                         config.standard_replace_rules())

    def test_switches_changed_later_leave_the_rules_alone(self):
        self.rules()
        settings._write_local({"tagclean_spaces": False, "tagclean_web": False})
        self.assertEqual(self.rules(), config.standard_replace_rules())

    def test_own_rules_and_old_settings_are_kept(self):
        self.write('replace_rules: [{id: r1, terms: "ft", replace: "feat.", fields: [artist]}]\n'
                   'tagclean_video: false\ntagclean_web_words: ["promo", "a, b"]\n'
                   'tagclean_video_remove: ["video", "teaser"]\n'
                   'tagclean_underscore_single: hyphen\ntagclean_underscore_double: pipe\n')
        rules = {r["id"]: r for r in self.rules()}
        self.assertEqual(list(rules), ["std_promo", "std_video", "std_underscore2", "std_underscore", "r1"])
        self.assertEqual(rules["std_promo"]["terms"], 'promo, "a, b"')
        self.assertEqual((rules["std_video"]["on"], rules["std_video"]["terms"]),
                         (False, "video, teaser, music video, out now"))
        self.assertEqual((rules["std_underscore"]["replace"], rules["std_underscore2"]["replace"]), ("-", " | "))

    def test_deleted_rules_stay_deleted(self):
        settings.save_replace_rules([r for r in config.standard_replace_rules() if r["id"] != "std_promo"])
        self.assertEqual([r["id"] for r in self.rules()], ["std_video", "std_underscore2", "std_underscore"])
        settings.save_replace_rules([])
        self.assertEqual(self.rules(), [])

    def test_ignored_tracks_stay_ignored(self):
        conn = db.connect(config.load())
        self.addCleanup(conn.close)
        self.addCleanup(lambda: (conn.execute("DELETE FROM ignored_issues"), conn.commit()))
        conn.execute("PRAGMA user_version = 0")
        conn.executemany("INSERT INTO ignored_issues (path, code, ts) VALUES (?, ?, 1)",
                         [("/a", "web_junk"), ("/b", "video_words"), ("/c", "underscore_spaces")])
        conn.commit()
        for _ in range(2):
            db._migrate_ignored_to_rules(conn)
        self.assertEqual({p: sorted(c) for p, c in db.ignored_issues_map(conn).items()},
                         {"/a": ["rule:std_promo", "web_junk"], "/b": ["rule:std_video"],
                          "/c": ["multi_spaces", "rule:std_underscore", "rule:std_underscore2"]})

    def test_fixed_checks_leave_rules_alone(self):
        found = lambda title: [(i["code"], i["suggestion"]) for i in
                               taganomaly._check_cleanup("", title, {"title": title})]
        self.assertEqual(found("Song [Promo] (Official Video)_x"), [])
        self.assertEqual(found("Song [www.site.com]"), [("web_junk", "Song")])
        self.assertEqual(found("Song  Two"), [("multi_spaces", "Song Two")])


class RuleTitle(unittest.TestCase):
    def test_title_is_optional_and_kept(self):
        rules = settings.validate_replace_rules([
            {"id": "a", "name": "  Featuring   einheitlich ", "terms": "ft", "fields": ["artist"]},
            {"id": "b", "terms": "vs", "fields": ["artist"]},
            {"id": "c", "name": "x" * 200, "terms": "pres", "fields": ["artist"]}])
        self.assertEqual([r["name"] for r in rules], ["Featuring einheitlich", "", "x" * 80])

    def test_title_does_not_reset_ignored_issues(self):
        old = [{"id": "a", "terms": "ft", "replace": "feat.", "fields": ["artist"]}]
        self.assertEqual(settings.stale_rule_codes(old, [{**old[0], "name": "Neu"}]), [])


class RekordboxBackups(unittest.TestCase):
    """Sicherungen der master.db folgen backup_keep/backup_keep_days wie quality.db."""

    def setUp(self):
        self.dir = config.resolve("backup") / "rekordbox"
        self.assertTrue(self.dir.resolve().is_relative_to(Path(BASE).resolve()))
        shutil.rmtree(self.dir, ignore_errors=True)
        self.dir.mkdir(parents=True)
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.src = self.dir.parent / "master-quelle.db"
        self.src.write_bytes(b"x")
        self.addCleanup(self.src.unlink)

    def add(self, name):
        (self.dir / name).write_bytes(b"x")

    def test_same_numbers_as_own_database(self):
        for day in range(1, 7):
            self.add(f"rekordbox-master-202001{day:02d}-120000.db")
        self.add("rekordbox-read-20200101-120000.db")
        with mock.patch.object(config, "load", return_value={**config.load(), "backup_keep": 1,
                                                              "backup_keep_days": 3}):
            new = rekordbox._backup_master_db(self.src)
        self.assertEqual(sorted(p.name for p in self.dir.glob("*.db")),
                         sorted(["rekordbox-master-20200105-120000.db", "rekordbox-master-20200106-120000.db",
                                 new.name, "rekordbox-read-20200101-120000.db"]))

    def test_read_backup_once_a_day(self):
        self.assertFalse(rekordbox._backed_up_today())
        self.add("rekordbox-read-20200101-120000.db")
        self.assertFalse(rekordbox._backed_up_today())
        rekordbox._backup_master_db(self.src)
        self.assertTrue(rekordbox._backed_up_today())


class RekordboxPlaylistTree(unittest.TestCase):
    def test_cue_analyse_liste_bleibt_verborgen(self):
        def node(ident, name):
            return SimpleNamespace(ID=ident, Name=name, ParentID="root", Attribute=0, Seq=1,
                                   rb_local_deleted=0)

        fake = SimpleNamespace(get_playlist_songs=lambda: [],
                               get_playlist=lambda: [node("200002", "CUE-Analyse Wiedergabeliste"),
                                                     node("2000021", "Warmup")])
        with mock.patch.object(rekordbox, "_import_pyrekordbox"), \
                mock.patch.object(rekordbox, "_query_cached", lambda mod, fn: fn(fake)):
            self.assertEqual([n["name"] for n in rekordbox.playlists()], ["Warmup"])


class BackupSelection(unittest.TestCase):
    def keep(self, *stamps, keep=10, days=7):
        files = [Path(f"quality-{s}.db.zst") for s in sorted(stamps)]
        return sorted(p.name[8:-7] for p in backup._to_keep(files, keep, days, hourly=True))

    def test_one_per_hour(self):
        got = self.keep("20261221-100100", "20261221-100200", "20261221-100900", "20261221-113000")
        self.assertEqual(got, ["20261221-100900", "20261221-113000"])

    def test_restart_series_keeps_history(self):
        series = [f"20261221-1200{i:02d}" for i in range(30)]
        got = self.keep("20261221-080000", "20261220-200000", *series, keep=3, days=2)
        self.assertEqual(got, ["20261220-200000", "20261221-080000", "20261221-120029"])

    def test_restore_safety_copy_survives(self):
        mark = "20261221-101000" + backup._RESTORE_MARK
        self.assertIn(mark, self.keep("20261221-100000", mark, "20261221-102000", "20261221-103000"))

    def test_days(self):
        got = self.keep(*[f"202612{d:02d}-120000" for d in range(1, 21)], keep=1, days=5)
        self.assertEqual(got, [f"202612{d}-120000" for d in range(16, 21)])


class AutoDropSwitches(unittest.TestCase):
    """Ein Schalter je Teilanalyse statt einem je Analyse (config.split_auto_drops())."""
    def setUp(self):
        self.before = config.base_dir()
        self.dir = BASE / "autodrops"
        self.dir.mkdir(parents=True, exist_ok=True)
        config.use_base_dir(self.dir)

    def tearDown(self):
        config.use_base_dir(self.before)
        config.reload()
        shutil.rmtree(self.dir, ignore_errors=True)

    def stored(self, values):
        settings._dump_local(values)
        cfg = config.reload()
        return [cfg[k + "_auto_drops"] for k in ("bpm", "key", "genre", "mood")]

    def test_old_choice_is_kept(self):
        self.assertEqual(self.stored({"bpmkey_auto_drops": False, "genremood_auto_drops": True}),
                         [False, False, True, True])
        self.assertEqual(self.stored({"bpmkey_auto_drops": False, "key_auto_drops": True}), [False, True, False, False])

    def test_reset_of_one_section_leaves_the_other(self):
        self.stored({"bpmkey_auto_drops": False})
        cfg = settings.reset("bpmkey_key")
        self.assertEqual((cfg["bpm_auto_drops"], cfg["key_auto_drops"]), (False, True))
        self.assertNotIn("bpmkey_auto_drops", settings._read_local())


class DefaultColumns(unittest.TestCase):
    """Vorgabe der Spalten: Cover, Interpret und Titel vor den Messwerten."""
    def visible(self, ident):
        view = settings._default_fixed_view(ident)
        return [k for k in view["order"] if k not in view["hidden"]]

    def test_title_comes_before_measurements(self):
        self.assertEqual(self.visible(settings.STD_EDIT_VIEW)[:6], ["v", "po", "cv", "a", "t", "co"])
        self.assertEqual(self.visible(settings.STD_PLAYER_VIEW)[:5], ["v", "po", "cv", "ta", "co"])
        for ident in (settings.STD_EDIT_VIEW, settings.STD_PLAYER_VIEW):
            self.assertEqual(sorted(settings._default_fixed_view(ident)["order"]), sorted(settings._ALL_COLUMNS))

    def test_client_uses_the_same_order(self):
        text = (config.bundle_dir() / "app" / "webui" / "app.js").read_text(encoding="utf-8")
        lead = ", ".join(f'"{k}"' for k in settings._LEAD_COLUMNS)
        self.assertIn(f"const LEAD_COLUMNS = [{lead}];", text)

    def test_same_columns_as_the_client(self):
        text = (config.bundle_dir() / "app" / "webui" / "app.js").read_text(encoding="utf-8")
        block = text.split("const OPTIONAL_COLUMNS = [", 1)[1].split("\n];", 1)[0]
        self.assertEqual(re.findall(r'\{key: "(\w+)"', block), settings._ALL_COLUMNS)
        for ident in (settings.STD_EDIT_VIEW, settings.STD_PLAYER_VIEW, settings.STD_DROP_VIEW):
            self.assertNotIn("pu", self.visible(ident))

    def test_saved_views_stay(self):
        saved = {"id": settings.STD_EDIT_VIEW, "order": ["co", "v", "t"], "hidden": [], "widths": {}}
        self.assertEqual(settings._with_fixed_views([saved])[0]["order"], ["co", "v", "t"])


class SettingGroups(unittest.TestCase):
    def test_switch_and_dependent_field_share_a_section(self):
        # Gesperrte Felder nennen ihren Schalter nicht mehr, er muss also danebenstehen.
        for g in settings.GROUPS:
            keys = {f["key"] for f in g["fields"]}
            for f in g["fields"]:
                needs = f.get("requires") or []
                for need in [needs] if isinstance(needs, str) else needs:
                    if need.startswith("on:"):
                        self.assertIn(need[3:], keys, f["key"])


class PartialAnalysis(unittest.TestCase):
    def test_only_narrows(self):
        from app import server
        cfg = {"measure_bpm": True, "measure_key": False}
        self.assertIs(server._only_parts(cfg, {}, ("bpm", "key")), cfg)
        self.assertEqual(server._only_parts(cfg, {"parts": ["bpm", "key"]}, ("bpm", "key")), cfg)
        self.assertEqual(server._only_parts(cfg, {"parts": ["key"]}, ("bpm", "key")),
                         {"measure_bpm": False, "measure_key": False})
