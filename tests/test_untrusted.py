"""Werte aus fremden Dateien (Tags, Namen, Cover), die etwas ausloesen koennten."""
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import zlib
from pathlib import Path
from unittest import mock

from app import (ableton, config, convert, db, media, probe, rename, report, rewrite, safewrite,
                 taganomaly, tags)
from tests import BASE
from tests.test_store import add_track


class Osascript(unittest.TestCase):
    """Ein Titel wie "-eproperty q : (do shell script ...)" waere ohne "--" eine Option von
    osascript und damit ein eigenes Skript."""

    def test_every_call_separates_values(self):
        for path in (config.bundle_dir() / "app").rglob("*.py"):
            for call in re.findall(r'\["osascript",.*?\](?=,|\))', path.read_text("utf-8"), re.S):
                with self.subTest(path.name, call=call[:90]):
                    script_only = re.fullmatch(r'\["osascript", ("-e", [^,]+|"-")?\]|\["osascript"\]', call)
                    self.assertTrue(script_only or '"--"' in call)

    @unittest.skipUnless(sys.platform == "darwin", "nur macOS")
    def test_title_stays_a_value(self):
        mark = BASE / "osascript-marke"
        evil = f'-eproperty q : (do shell script "touch \'{mark}\'")'
        out = media._run_music_script("on run argv\nreturn item 1 of argv\nend run", [evil], "x")
        self.assertEqual((out.strip(), mark.exists()), (evil, False))


class TagValues(unittest.TestCase):
    def test_bpm(self):
        for raw in ("inf", "-inf", "nan", "1e400", "-3", "0", "1000", "", None, "x"):
            self.assertEqual(tags.parse_bpm(raw), 0.0, raw)
        self.assertEqual(tags.parse_bpm("127.5"), 127.5)

    def test_numbers(self):
        for raw in ("²", "9" * 40, "9" * 40 + "/" + "9" * 40, "-1", "٣"):
            self.assertEqual((tags._parse_track_no(raw), tags._parse_track_total(raw)), (0, 0), raw)
        self.assertEqual((tags._parse_track_no("03/12"), tags._parse_track_total("03/12")), (3, 12))
        self.assertEqual(tags._parse_year("²²²²"), 0)

    def test_compressed_frame_is_bounded(self):
        self.assertEqual(tags._bounded_decompress(zlib.compress(b"titel")), b"titel")
        with mock.patch.object(tags, "_FRAME_MAX", 1000), self.assertRaises(zlib.error):
            tags._bounded_decompress(zlib.compress(b"x" * 5000))
        self.assertIs(tags.mutagen.id3._frames.zlib.decompress, tags._bounded_decompress)

    def test_long_values_are_not_searched(self):
        start = time.monotonic()
        for value in ("a." * 40_000, "(" * 80_000, " " * 80_000 + "x", "download from " * 6_000):
            taganomaly._check_cleanup("A", value, {"title": value, "comment": value})
        self.assertLess(time.monotonic() - start, 5)

    def test_images(self):
        import io
        from PIL import Image
        def data(fmt):
            out = io.BytesIO()
            Image.new("RGB", (20, 20)).save(out, fmt)
            return out.getvalue()
        self.assertEqual(tags.open_image(data("PNG")).size, (20, 20))
        with self.assertRaises(Exception):
            tags.open_image(data("PPM"))
        with mock.patch.object(tags, "_COVER_MAX_PIXELS", 100), self.assertRaises(ValueError):
            tags.open_image(data("PNG"))


class Database(unittest.TestCase):
    def setUp(self):
        self.cfg = config.load()
        self.conn = db.connect(self.cfg)
        self.addCleanup(self.conn.close)
        self.conn.execute("DELETE FROM files")

    def test_one_bad_row_does_not_stop_the_others(self):
        rows = [{"path": f"/m/{n}.mp3", "size": 1, "mtime": 1.0, "verdict": "ok", "title": "t" * 5000,
                 "comment": "k" * 20_000, "track_no": 10 ** 40 if n == 1 else n} for n in range(3)]
        db.save(self.conn, rows)
        got = self.conn.execute("SELECT path, length(title), length(comment) FROM files ORDER BY path").fetchall()
        self.assertEqual([tuple(r) for r in got], [("/m/0.mp3", 2000, 10_000), ("/m/2.mp3", 2000, 10_000)])

    def test_payload_is_valid_json(self):
        add_track(self.conn, "/m/a.mp3", title="A")
        self.conn.execute("UPDATE files SET bpm = 9e999, cutoff_hz = -9e999, year = 'x', "
                          "declared_kbps = '<img>', verdict = '\"><img>'")
        row = report.rows_to_payload(db.fetch(self.conn), self.cfg)[0]
        json.dumps(row, allow_nan=False)
        self.assertEqual((row["bp"], row["co"], row["yr"], row["kb"]), (0, 0, 0, 0))
        self.assertIn(row["v"], report._VERDICTS)


class Exports(unittest.TestCase):
    ROW = {"verdict": "", "path": "/m/a.mp3", "artist": "=cmd()", "title": "B\nhttp://boese", "album": "+1",
           "cutoff_hz": 1, "duration_s": 10}

    def test_csv_cells(self):
        self.assertEqual([report._cell(v) for v in ("=1+1", "@x", "-a", "ok", None)],
                         ["'=1+1", "'@x", "'-a", "ok", ""])

    def test_m3u_lines(self):
        cfg = {**config.load(), "m3u_path": str(BASE / "x.m3u")}
        bad = next(iter(report._FLAGGED))
        rows = [{**self.ROW, "verdict": bad}, {**self.ROW, "verdict": bad, "path": "/m/b\n/etc/x.mp3"}]
        lines = report.build_m3u(rows, cfg).read_text("utf-8").splitlines()[2:]
        self.assertEqual(lines, ["#EXTINF:10,=cmd() — B http://boese", "/m/a.mp3"])

    def test_ableton_attribute(self):
        self.assertEqual(ableton._attr('a" x="1\x01<'), "a&quot; x=&quot;1&lt;")


class NeverOverwrite(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(dir=BASE))
        self.addCleanup(shutil.rmtree, self.dir, True)

    def put(self, name, text):
        (self.dir / name).write_text(text)
        return self.dir / name

    def content(self):
        return {p.name: p.read_text() for p in self.dir.iterdir()}

    def test_move_new(self):
        a, b = self.put("a", "A"), self.put("b", "B")
        with self.assertRaises(FileExistsError):
            safewrite.move_new(a, b)
        with mock.patch.object(safewrite, "_libc", return_value=mock.Mock(renamex_np=lambda *x: -1)), \
                mock.patch.object(safewrite.ctypes, "get_errno", return_value=safewrite.errno.ENOTSUP):
            with self.assertRaises(FileExistsError):
                safewrite.move_new(a, b)
            safewrite.move_new(a, self.dir / "c")
        self.assertEqual(self.content(), {"b": "B", "c": "A"})
        safewrite.move_new(self.dir / "c", self.dir / "C")
        self.assertEqual(sorted(self.content()), ["C", "b"])

    def test_other_volume(self):
        a = self.put("a", "A")
        real, calls = safewrite._rename_excl, []

        def excl(src, dst):
            calls.append(src)
            if len(calls) == 1:
                raise OSError(safewrite.errno.EXDEV, "x")
            real(src, dst)
        with mock.patch.object(safewrite, "_rename_excl", excl):
            safewrite.move_new(a, self.dir / "z")
        self.assertEqual(self.content(), {"z": "A"})

    def test_rename_takes_the_next_name(self):
        a = self.put("a.mp3", "A")
        plans = [{"path": str(a), "status": "rename", "new_path": str(self.dir / n)} for n in ("x.mp3", "x-2.mp3")]
        self.put("x.mp3", "fremd")                     # erst nach der Planung entstanden
        with mock.patch.object(rename, "plan", side_effect=plans):
            self.assertEqual(rename.rename_file(str(a), {})["new_path"], str(self.dir / "x-2.mp3"))
        self.assertEqual(self.content(), {"x.mp3": "fremd", "x-2.mp3": "A"})

    def trash(self, path):
        os.unlink(path)

    def test_convert_order(self):
        src, tmp = self.put("t.wav", "alt"), self.put(".tmp.aiff", "neu")
        self.put("t.aiff", "fremd")
        with mock.patch.object(convert.media, "move_to_trash", self.trash):
            got = convert._put_in_place(tmp, self.dir / "t.aiff", src, True)
        self.assertEqual((got.name, self.content()), ("t-2.aiff", {"t.aiff": "fremd", "t-2.aiff": "neu"}))

    def test_convert_trash_fails(self):
        src, tmp = self.put("t.wav", "alt"), self.put(".tmp.aiff", "neu")
        with mock.patch.object(convert.media, "move_to_trash", side_effect=RuntimeError("nein")):
            with self.assertRaises(RuntimeError):
                convert._put_in_place(tmp, self.dir / "t.aiff", src, True)
        self.assertEqual(self.content(), {"t.wav": "alt"})

    def test_convert_same_name_keeps_the_new_file(self):
        src, tmp = self.put("t.m4a", "alt"), self.put(".tmp.m4a", "neu")
        with mock.patch.object(convert.media, "move_to_trash", self.trash), \
                mock.patch.object(convert.safewrite, "move_new", side_effect=PermissionError("nein")):
            with self.assertRaises(convert.ConvertError) as caught:
                convert._put_in_place(tmp, src, src, True)
        (name, text), = self.content().items()
        self.assertEqual((text, name in str(caught.exception)), ("neu", True))

    def test_unreadable_tags_stop_the_conversion(self):
        src, tmp = self.put("t.flac", "kein flac"), self.put(".tmp.mp3", "neu")
        with self.assertRaises(convert.ConvertError):
            convert._transfer_tags(src, tmp, mock.Mock(), None, {})
        self.assertEqual(tags.read_extra(str(src))["title"] if "title" in tags.read_extra(str(src)) else "", "")


class Probe(unittest.TestCase):
    def test_absurd_sample_rate(self):
        data = {"format": {"duration": "10"}, "streams": [{"codec_type": "audio", "codec_name": "pcm_s16le",
                                                           "sample_rate": "4000000000"}]}
        with mock.patch.object(probe, "_ffprobe", return_value=data):
            res = probe.probe("/m/a.wav")
        self.assertEqual((res.ok, "Samplerate" in res.error), (False, True))



class Models(unittest.TestCase):
    """Auto-Cue-Modelle kommen als ZIP von anderen Rechnern."""

    def model(self, left):
        import numpy as np
        return {"feat": np.zeros((1, 2), np.int32), "thr": np.zeros((1, 2)), "left": np.array([left], np.int32),
                "right": np.array([left], np.int32), "leaf": np.ones((1, 3)), "root": np.zeros(1, np.int32),
                "sigmoid": np.float64(1), "n_features": np.int32(1)}

    def test_a_tree_without_an_end(self):
        import numpy as np
        from app.autocue import trees
        self.assertEqual(trees.raw_score(self.model([1, -1]), np.zeros((2, 1))).tolist(), [1.0, 1.0])
        with self.assertRaises(ValueError):
            trees.raw_score(self.model([1, 0]), np.zeros((2, 1)))

    def test_an_absurd_number_of_features(self):
        import io
        import numpy as np
        from app.autocue import trees
        for count, ok in ((1, True), (2_000_000_000, False), (-1, False)):
            raw = io.BytesIO()
            np.savez_compressed(raw, **{**self.model([1, -1]), "n_features": np.int32(count)})
            raw.seek(0)
            if ok:
                self.assertEqual(int(trees.load(raw)["n_features"]), 1)
            else:
                with self.assertRaises(ValueError):
                    trees.load(raw)

    def test_a_small_file_that_unpacks_to_gigabytes(self):
        import io
        import zipfile
        from app.autocue import trees
        raw = io.BytesIO()
        with zipfile.ZipFile(raw, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("feat.npy", bytes(trees._MAX_UNPACKED + 1))
        raw.seek(0)
        self.assertLess(len(raw.getvalue()), 1_000_000)
        with self.assertRaises(ValueError):
            trees.load(raw)


class Network(unittest.TestCase):
    def test_answers_are_limited_in_size_and_time(self):
        import io
        from app import lookup

        class Answer(io.BytesIO):
            pass
        self.assertEqual(lookup.read_capped(Answer(b"x" * 10), 10), b"x" * 10)
        self.assertIsNone(lookup.read_capped(Answer(b"x" * 11), 10))
        self.assertIsNone(lookup.read_capped(Answer(b"x"), 10, seconds=-1))

    def test_only_apple_opens_the_store(self):
        from unittest import mock
        from app import media
        for url, ok in (("https://music.apple.com/de/album/1", True), ("https://boese.example/x", False),
                        ("file:///Applications/Rechner.app", False), (None, False)):
            with mock.patch.object(media, "itunes_lookup", return_value={"trackViewUrl": url, "trackName": "T"}), \
                    mock.patch.object(media.subprocess, "run") as run, mock.patch.object(media.webbrowser, "open"):
                run.return_value.returncode = 0
                found = media.open_itunes_store("a b")
            self.assertEqual("boese" in str(run.call_args) or "Rechner" in str(run.call_args), False)
            self.assertEqual(found.get("track") == "T", ok, url)
            self.assertEqual(found["matched"], ok, url)

    def test_a_finished_partial_download_is_not_requested_again(self):
        import hashlib
        import tempfile
        from pathlib import Path
        from unittest import mock
        from app import stems
        folder = Path(tempfile.mkdtemp())
        (folder / "m.part").write_bytes(b"modell")
        with mock.patch.object(stems, "_user_model_dir", return_value=folder), \
                mock.patch.object(stems, "MODEL_SIZE", {"m": 6}), \
                mock.patch.object(stems, "MODEL_SHA256", {"m": hashlib.sha256(b"modell").hexdigest()}), \
                mock.patch.object(stems.urllib.request, "urlopen", side_effect=AssertionError("Netz")):
            stems._download()
        self.assertEqual((folder / "m").read_bytes(), b"modell")


if __name__ == "__main__":
    unittest.main()
