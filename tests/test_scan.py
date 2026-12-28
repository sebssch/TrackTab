"""Scan-Lauf: Fehler werden gemeldet statt verschluckt, Nacharbeit bleibt sichtbar."""
import shutil
import subprocess
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

from app import analyzer, config, db, errlog, jobs, loudness, media, scanner, server, spectral
from tests import BASE
from tests.test_store import add_track


def wait_for(cond, seconds=5.0):
    end = time.time() + seconds
    while not cond():
        if time.time() > end:
            raise AssertionError("Zeit abgelaufen")
        time.sleep(0.01)


class ExcludeDirs(unittest.TestCase):
    """exclude_dirs: Name trifft ueberall, Pfad nur genau diesen Ordner."""

    def test_name_and_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("a/Alt/1.mp3", "a/Neu/2.mp3", "b/Neu/3.mp3", "b/Neu/x/4.mp3"):
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).touch()
            cfg = {"extensions": [".mp3"], "library_paths": [tmp],
                   "exclude_dirs": ["alt", str(root / "b" / "Neu") + "/"]}
            found = [str(Path(p).relative_to(root)) for p, _s, _m in scanner.iter_files(cfg)]
            self.assertEqual(found, ["a/Neu/2.mp3"])
            self.assertTrue(scanner.is_library_file(cfg, str(root / "a/Neu/2.mp3")))
            for name in ("a/Alt/1.mp3", "b/Neu/3.mp3", "b/Neu/x/4.mp3"):
                self.assertFalse(scanner.is_library_file(cfg, str(root / name)), name)


class ExpandPicked(unittest.TestCase):
    """Dateien oeffnen: Dateien und Ordner gemischt."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for name in ("a/2.mp3", "a/1.MP3", "a/cover.jpg", "a/._1.mp3", "a/sub/3.flac",
                     "a/Alt/4.mp3", "a/.versteckt/5.mp3", "b.mp3", "notiz.txt"):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()

    def expand(self, *names, limit=100):
        files, skipped, too_many = scanner.expand_picked(
            [".mp3", ".flac"], ["alt"], [str(self.root / n) for n in names], limit)
        rel = lambda paths: [str(Path(p).relative_to(self.root)) for p in paths]
        return rel(files), rel(skipped), too_many

    def test_files_and_folders_mixed(self):
        self.assertEqual(self.expand("b.mp3", "a", "notiz.txt", "a/2.mp3"),
                         (["b.mp3", "a/1.MP3", "a/2.mp3", "a/sub/3.flac"], ["notiz.txt"], False))

    def test_limit(self):
        self.assertEqual(self.expand("a", limit=3)[2], False)
        self.assertEqual(self.expand("a", limit=2), ([], [], True))

    def pick(self, picked):
        handler = server._Handler.__new__(server._Handler)
        with mock.patch.object(server.media, "choose_audio_files_or_folders", return_value=picked), \
                mock.patch.object(server._Handler, "_unscanned_paths", server._PickedPaths()) as allowed, \
                mock.patch.object(server._Handler, "_json") as answer:
            handler._post_open_file_pick()
        return answer.call_args[0][0], allowed

    def test_only_audio_files_are_released(self):
        data, allowed = self.pick([str(self.root / "a")])
        self.assertIn(str(self.root / "a/2.mp3"), data["paths"])
        self.assertIn(str(self.root / "a/2.mp3"), allowed)
        self.assertNotIn(str(self.root / "a"), allowed)
        self.assertNotIn(str(self.root / "a/cover.jpg"), allowed)

    def test_second_large_pick_keeps_the_first(self):
        allowed = server._PickedPaths()
        first = [f"/a/{i}.mp3" for i in range(server._PICKED_LIMIT)]
        second = [f"/b/{i}.mp3" for i in range(server._PICKED_LIMIT)]
        allowed.add(*first)
        allowed.add(*second)
        self.assertTrue(all(p in allowed for p in first + second))

    def test_oldest_release_goes_first(self):
        allowed = server._PickedPaths(idle_s=float("inf"), limit=2)
        with mock.patch.object(server.time, "monotonic", side_effect=[1, 2, 3]):
            for p in ("/1.mp3", "/2.mp3", "/3.mp3"):
                allowed.add(p)
        self.assertNotIn("/1.mp3", allowed)
        self.assertIn("/2.mp3", allowed)
        self.assertIn("/3.mp3", allowed)

    def test_cancelled(self):
        self.assertEqual(self.pick(None)[0], {"ok": True, "cancelled": True})


class ScanState(unittest.TestCase):
    def test_error_without_text_is_reported(self):
        job = jobs.ScanJob()
        with mock.patch.object(jobs, "run_scan", side_effect=MemoryError()), \
                mock.patch.object(errlog, "log") as log:
            job.start({})
            wait_for(lambda: not job.state["running"])
        self.assertEqual(job.state["error"], "MemoryError")
        log.assert_called_once()

    def followup(self, **patch):
        """Scan samt server._after_scan(), run_scan() liefert sofort."""
        job = jobs.ScanJob()
        handler = server._Handler.__new__(server._Handler)
        with mock.patch.object(server, "SCAN", job), \
                mock.patch.object(jobs, "run_scan", return_value={"cancelled": False}), \
                mock.patch.object(server._Handler, "_scan_followup", **patch), \
                mock.patch.object(errlog, "log"):
            job.start({}, followup=True)
            handler._after_scan({})
        return job.state

    def test_followup_ends(self):
        seen = []
        state = self.followup(side_effect=lambda cfg, st: seen.append((st["running"], st["followup"])))
        self.assertEqual(seen, [(False, True)])
        self.assertFalse(state["followup"])
        self.assertEqual(state["error"], "")

    def test_followup_failure_is_reported(self):
        state = self.followup(side_effect=OSError("voll"))
        self.assertFalse(state["followup"])
        self.assertEqual(state["error"], "voll")


class AnalysisErrors(unittest.TestCase):
    def test_failed_track_is_listed(self):
        from app import genremood
        cfg = {**config.load(), "measure_bpm": False, "measure_key": False}
        conn = db.connect(cfg)
        self.addCleanup(conn.close)
        conn.execute("DELETE FROM files")
        with tempfile.NamedTemporaryFile(suffix=".mp3") as fh:
            path = str(Path(fh.name))
            add_track(conn, path, duration_s=200.0)
            result: dict = {}
            with mock.patch.object(genremood, "available", return_value=True), \
                    mock.patch.object(genremood, "analyse", side_effect=RuntimeError("kaputt")), \
                    mock.patch.object(errlog, "log") as log:
                jobs._analyse_genremood(conn, cfg, result, True, lambda *a: None, lambda: False)
        self.assertEqual(result["genremood_failed"], 1)
        self.assertEqual(result["analysis_errors"], [{"path": path, "error": "Genre & Stimmung: kaputt"}])
        log.assert_called_once()


class TagOnlyChange(unittest.TestCase):
    """Schreibt ein anderes Programm nur Tags, gelten Cutoff und Lautheit weiter."""

    MEASURED = ("cutoff_hz", "raw_cutoff_hz", "steepness_db", "plateau_db", "edge_segments", "is_brickwall",
                "at_nyquist", "gated_blocks", "total_blocks", "spectrum", "measured_kbps", "declared_class",
                "class_steps", "verdict", "confidence", "reasons", "integrated_lufs", "true_peak_dbtp", "lra_lu")

    @classmethod
    def setUpClass(cls):
        cls.masters = []
        for seed in (1, 2):
            out = BASE / f"tagonly-{seed}.mp3"
            subprocess.run([media.ffmpeg_path(), "-v", "error", "-y", "-f", "lavfi", "-i",
                            f"anoisesrc=color=pink:seed={seed}:duration=12", "-b:a", "128k", str(out)],
                           check=True, timeout=30)
            cls.masters.append(out)

    def setUp(self):
        self.cfg = {**config.load(), "min_duration_s": 5.0, "cover_auto_fill": False, "comment_auto": False}
        self.conn = db.connect(self.cfg)
        self.addCleanup(self.conn.close)
        for table in ("files", "phrases"):
            self.conn.execute(f"DELETE FROM {table}")
        self.conn.commit()
        self.folder = BASE / "library" / "tagonly"
        self.folder.mkdir(parents=True)
        self.addCleanup(shutil.rmtree, self.folder)
        self.path = self.folder / "track.mp3"
        shutil.copy(self.masters[0], self.path)
        self.scan()
        self.before = self.row()
        self.assertGreater(self.before["cutoff_hz"], 0)
        self.assertLess(self.before["integrated_lufs"], 0)

    def scan(self, **kwargs):
        """(Ergebnis, Cutoff-Messungen, Lautheits-Messungen)"""
        with mock.patch.object(jobs, "ProcessPoolExecutor", ThreadPoolExecutor), \
                mock.patch.object(spectral, "analyse", wraps=spectral.analyse) as cut, \
                mock.patch.object(loudness, "analyse", wraps=loudness.analyse) as loud:
            result = jobs.run_scan(self.cfg, paths=[str(self.folder)], **kwargs)
        return result, cut.call_count, loud.call_count

    def row(self):
        return dict(self.conn.execute("SELECT * FROM files WHERE path = ?", (str(self.path),)).fetchone())

    def retag(self, title="Neuer Titel"):
        from mutagen.id3 import ID3, TIT2
        tags = ID3(self.path)
        tags.add(TIT2(encoding=3, text=title + " " * 5000))
        tags.save(self.path)

    def assert_kept(self):
        after = self.row()
        self.assertEqual({k: after[k] for k in self.MEASURED}, {k: self.before[k] for k in self.MEASURED})
        self.assertEqual(after["size"], self.path.stat().st_size)
        self.assertTrue(after["title"].startswith("Neuer Titel"))

    def test_measurement_is_kept(self):
        self.retag()
        result, cut, loud = self.scan()
        self.assertEqual((result["todo"], result["reused"], cut, loud), (1, 1, 0, 0))
        self.assert_kept()
        self.assertEqual(self.scan()[0]["todo"], 0)

    def test_switched_off_measurements_are_not_lost(self):
        self.retag()
        _result, cut, loud = self.scan(skip_spectral=True, skip_loudness=True)
        self.assertEqual((cut, loud), (0, 0))
        self.assert_kept()

    def test_other_audio_is_measured(self):
        shutil.copy(self.masters[1], self.path)
        self.retag()
        result, cut, loud = self.scan()
        self.assertEqual((result["reused"], result["replaced"], cut, loud), (0, 1, 1, 1))

    def test_full_scan_always_measures(self):
        self.retag()
        result, cut, loud = self.scan(force=True)
        self.assertEqual((result["reused"], cut, loud), (0, 1, 1))

    def test_only_missing_parts_are_measured(self):
        # Zeile von vor der Abschnittsmessung, Lautheit vorhanden.
        self.conn.execute("UPDATE files SET edge_segments = NULL")
        self.conn.commit()
        self.retag()
        self.assertEqual(self.scan()[1:], (1, 0))
        self.assert_kept()

    def test_unknown_fingerprint_is_measured(self):
        self.conn.execute("UPDATE files SET audio_hash = NULL")
        self.conn.commit()
        self.retag()
        with mock.patch.object(media, "audio_fingerprint", return_value=""):
            self.assertEqual(self.scan()[1:], (1, 1))

    def test_columns_exist(self):
        self.assertLessEqual(set(analyzer.REUSE_COLUMNS), set(db._COLUMNS))


class RekordboxBatchReasons(unittest.TestCase):
    """/api/dj-rekordbox-batch nennt, warum ein Track nicht uebertragen wurde. Ohne Rekordbox:
    kein Track hat etwas zu schreiben, update_tracks() darf nicht laufen."""

    def test_unchanged_absent_and_unreadable(self):
        states = {"/same.mp3": {"available": True, "present": True},
                  "/absent.mp3": {"available": True, "present": False},
                  "/broken.mp3": {"available": False, "present": False, "error": "gesperrt"}}
        handler = server._Handler.__new__(server._Handler)
        with mock.patch.object(server._Handler, "_json_payload", return_value={"paths": list(states)}), \
                mock.patch.object(server._Handler, "_known_file", return_value={"path": "x"}), \
                mock.patch.object(server._Handler, "_dj_update_fields", return_value=[]), \
                mock.patch.object(server.rekordbox_mod, "track_state", side_effect=states.get), \
                mock.patch.object(server.rekordbox_mod, "update_tracks") as write, \
                mock.patch.object(server._Handler, "_json") as answer:
            handler._post_dj_rekordbox_batch()
        write.assert_not_called()
        data = answer.call_args.args[0]
        self.assertEqual(data["skipped"], ["/same.mp3", "/absent.mp3"])
        self.assertEqual(data["unchanged"], ["/same.mp3"])
        self.assertEqual(data["errors"], {"/broken.mp3": "Rekordbox nicht lesbar: gesperrt"})
