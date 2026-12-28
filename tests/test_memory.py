"""Speicherbedarf (grosse Zwischenstaende entstehen einmal und gehen sofort zurueck) und
Verhalten bei gleichzeitigen Anfragen."""
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

import numpy as np

from app import beatgrid, media, phrases, report, wavedetail


class ReportTemplate(unittest.TestCase):
    def test_page_is_assembled_once(self):
        report._template_cache = None
        with mock.patch.object(report, "_template", wraps=report._template) as build:
            first = report._template_parts()
            self.assertIs(report._template_parts(), first)
            self.assertEqual(build.call_count, 1)
        self.assertTrue(all(isinstance(p, bytes) for p in first))

    def test_changed_source_file_rebuilds(self):
        with TemporaryDirectory() as td:
            for name in report._UI_FILES:
                (Path(td) / name).parent.mkdir(exist_ok=True)
                (Path(td) / name).write_text("", "utf-8")
            page = "<head></head><!--__CSS__--><script><!--__JS__--></script>{}<!--__META__-->m<!--__DATA__-->"
            (Path(td) / "index.html").write_text(page.format("alt"), "utf-8")
            with mock.patch.object(report.cfgmod, "webui_dir", return_value=Path(td)):
                self.assertIn(b"alt", report._template_parts()[0])
                (Path(td) / "index.html").write_text(page.format("geändert"), "utf-8")
                self.assertIn("geändert".encode(), report._template_parts()[0])
        report._template_cache = None


class PipePcm(unittest.TestCase):
    def test_output_error_and_timeout(self):
        two = "printf '\\000\\000\\200\\077\\000\\000\\000\\100'"         # 1.0, 2.0
        self.assertEqual(media.pipe_pcm(["/bin/sh", "-c", two], 10).tolist(), [1.0, 2.0])
        # Mittendrin abgebrochen: was da ist, gilt (ein halber Wert nicht). Gar nichts: Fehler.
        self.assertEqual(media.pipe_pcm(["/bin/sh", "-c", two + "; printf ab; exit 3"], 10).tolist(), [1.0, 2.0])
        self.assertEqual(media.pipe_pcm(["/usr/bin/true"], 10).size, 0)
        with self.assertRaisesRegex(RuntimeError, "kaputt"):
            media.pipe_pcm(["/bin/sh", "-c", "echo kaputt >&2; exit 3"], 10)
        started = time.monotonic()
        with self.assertRaises(subprocess.TimeoutExpired):
            media.pipe_pcm(["/bin/sleep", "20"], 0.2)
        self.assertLess(time.monotonic() - started, 5)


class WaveDetail(unittest.TestCase):
    def setUp(self):
        wavedetail.forget("/x.mp3")
        self.addCleanup(wavedetail.forget, "/x.mp3")
        t = np.arange(wavedetail._SR * 40, dtype=np.float32) / wavedetail._SR
        self.audio = (np.sin(2 * np.pi * 90 * t) * (t % 0.5 < 0.1) * 0.7).astype(np.float32)

    def test_parallel_requests_decode_once(self):
        def slow(_path):
            time.sleep(0.2)
            return self.audio
        with mock.patch.object(wavedetail, "_decode", side_effect=slow) as decode:
            got = []
            threads = [threading.Thread(target=lambda: got.append(
                wavedetail._entry("/x.mp3", 1.0, lambda _x, _sr: 2205))) for _ in range(4)]
            for th in threads:
                th.start()
            for th in threads:
                th.join()
            self.assertEqual(decode.call_count, 1)
            self.assertEqual({e[0] for e in got}, {0.1})
            # Ohne Versatz gefragt: gleiche Wellenform, aber nie dessen Versatz.
            self.assertEqual(wavedetail.styled("/x.mp3", 1.0, "rgb"), got[0][1]["rgb"])
            self.assertEqual(wavedetail.lead("/x.mp3", 1.0, None), 0.0)
            self.assertEqual(decode.call_count, 1)
            # Neuer Stand der Datei oder von Rekordbox: neu messen.
            wavedetail.styled("/x.mp3", 2.0, "rgb")
            wavedetail.lead("/x.mp3", 1.0, lambda _x, _sr: 0, "neu")
            self.assertEqual(decode.call_count, 3)
        self.assertFalse(wavedetail._busy)

    def test_failed_decode_releases_the_track(self):
        with mock.patch.object(wavedetail, "_decode", side_effect=RuntimeError("weg")):
            with self.assertRaises(RuntimeError):
                wavedetail.styled("/x.mp3", 1.0, "rgb")
        self.assertFalse(wavedetail._busy)

    def test_blocks_match_the_whole_track(self):
        """Die abschnittsweise Rechnung liefert dasselbe wie die ueber den ganzen Track."""
        x, hop, frame = self.audio, wavedetail._STYLED_HOP, wavedetail._STYLED_FRAME
        n = len(x) // hop
        self.assertGreater(n, 4096)                     # mehr als ein Abschnitt
        padded = np.concatenate([np.zeros(frame // 2, x.dtype), x, np.zeros(frame, x.dtype)])
        idx = np.arange(n)[:, None] * hop + np.arange(frame)
        power = np.abs(np.fft.rfft(padded[idx] * np.hanning(frame), axis=1)) ** 2
        hz = np.fft.rfftfreq(frame, 1.0 / wavedetail._SR)
        low = np.sqrt(power[:, :np.searchsorted(hz, wavedetail._STYLED_LOW_HZ)].sum(axis=1))
        scale, gamma = wavedetail._BAND_FIT[0]
        want = (np.clip(scale * np.maximum(low, 1e-6) ** gamma, 0, 126) * 255 / 126).astype(np.uint8)
        got = np.frombuffer(wavedetail._styled(x)["3band"], np.uint8).reshape(-1, 4)[:, 0]
        self.assertTrue(np.array_equal(got, want))


class MappedPcm(unittest.TestCase):
    """Beatgrid und Phrasen: eingeblendete Dateien, blockweise gerechnet, gleiche Werte."""

    def setUp(self):
        self.x = np.random.default_rng(1).normal(0, 0.4, 700001).astype("<f4")

    def test_map_outlives_the_file(self):
        with TemporaryDirectory() as td:
            raw, empty = Path(td) / "a.raw", Path(td) / "leer.raw"
            self.x.tofile(raw)
            empty.touch()
            got, none = media.map_pcm(raw), media.map_pcm(empty)
        self.assertTrue(np.array_equal(got, self.x))
        self.assertEqual(len(none), 0)

    def test_row_power_equals_whole_track(self):
        for width in (2, 441, 300000):
            n = len(self.x) // width
            whole = (self.x[:n * width].astype(np.float64) ** 2).reshape(n, width).mean(axis=1)
            self.assertTrue(np.array_equal(media.row_power(self.x, width), whole), width)

    def test_limit_catches_broken_frames(self):
        x = self.x.copy()
        x[5], x[300000], x[600000], x[-1] = np.nan, 19204.0, -np.inf, np.inf
        whole = np.nan_to_num(x).clip(-beatgrid._PEAK_MAX, beatgrid._PEAK_MAX)
        self.assertTrue(np.array_equal(beatgrid._limit(x), whole))

    def test_overview_equals_whole_track(self):
        n = phrases._BUCKETS
        for frames in (0, 7, n - 1, n, 3 * n + 11, 350000):
            st, low = self.x[:frames * 2], self.x[::-1][:frames].copy()
            idx = np.minimum(n - 1, np.arange(frames) // max(1, frames // n))
            cnt = np.maximum(np.bincount(idx, minlength=n), 1)
            sq = (st.astype(np.float64) ** 2).reshape(frames, 2).mean(axis=1)
            loud = np.floor(np.minimum(1.0, np.sqrt(np.bincount(idx, sq, n) / cnt)) * 255.0)
            bass = np.sqrt(np.bincount(idx, low.astype(np.float64) ** 2, n) / cnt)
            bass = np.floor(np.minimum(255.0, 255.0 * np.minimum(1.0, bass) + 0.5))
            got = phrases._overview({"st": st, "low": low})
            self.assertTrue(np.array_equal(got[0], loud) and np.array_equal(got[1], bass), frames)


class LazyImports(unittest.TestCase):
    def test_tags_loads_mutagen_completely(self):
        """Nachladen in den Anfrage-Threads endete in _DeadlockError und "kein Cover"."""
        code = ("import sys, io; from app import tags; before = set(sys.modules); import mutagen; "
                "[mutagen.File(io.BytesIO(bytes(64)), easy=e) for e in (True, False)]; "
                "assert {'mutagen.id3', 'mutagen.mp4', 'mutagen.flac', 'mutagen.aiff', 'mutagen.wave'} <= before; "
                "late = [m for m in set(sys.modules) - before if m.startswith('mutagen')]; assert not late, late")
        root = Path(__file__).resolve().parent.parent
        res = subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True, timeout=60)
        self.assertEqual(res.returncode, 0, res.stderr.decode())


if __name__ == "__main__":
    unittest.main()
