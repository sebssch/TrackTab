"""Scan-Lauf: Fehler werden gemeldet statt verschluckt, Nacharbeit bleibt sichtbar."""
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from app import config, db, errlog, jobs, server
from tests.test_store import add_track


def wait_for(cond, seconds=5.0):
    end = time.time() + seconds
    while not cond():
        if time.time() > end:
            raise AssertionError("Zeit abgelaufen")
        time.sleep(0.01)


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
