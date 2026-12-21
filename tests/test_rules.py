"""Reine Regeln: Playlist-Abgleich, Einordnung, Dateinamen, Backup-Auswahl."""
import unittest
from pathlib import Path
from types import SimpleNamespace

from app import backup, classify, config, playlistsync, rename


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
