"""Tag-Schreiben mit Netz (app/safewrite.py)."""
import json
import os
import subprocess
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

from app import errlog, media, safewrite, tags
from tests import BASE, make_audio

ROOT = Path(__file__).resolve().parent.parent


class SafeWrite(unittest.TestCase):
    def setUp(self):
        self.mp3 = make_audio("safe.mp3", 2, "-b:a", "128k")
        self.flac = make_audio("safe.flac")
        self.m4a = make_audio("safe.m4a")
        self.aiff = make_audio("safe.aiff")

    def left_over(self):
        d = safewrite.journal_dir()
        return list(d.iterdir()) if d.is_dir() else []

    def test_write_keeps_inode_and_audio(self):
        for f in (self.mp3, self.flac, self.m4a, self.aiff):
            with self.subTest(f.suffix):
                inode, audio = f.stat().st_ino, media.audio_fingerprint(str(f))
                tags.write_tags(str(f), {"title": "Neuer Titel " * 40})
                self.assertEqual(f.stat().st_ino, inode)
                self.assertEqual(media.audio_fingerprint(str(f)), audio)
                self.assertTrue(tags.read_identity(str(f))["title"].startswith("Neuer Titel"))
        self.assertEqual(self.left_over(), [])

    def test_fingerprint_never_reads_the_terminal(self):
        """In eigener Prozessgruppe haelt macOS ein ffmpeg an, das die Tastatur anfasst."""
        with mock.patch.object(media.subprocess, "run", wraps=subprocess.run) as run:
            self.assertTrue(media.audio_fingerprint(str(self.mp3)))
        self.assertEqual(run.call_args.kwargs["stdin"], subprocess.DEVNULL)
        self.assertIn("-nostdin", run.call_args.args[0])

    def test_failure_restores_content(self):
        before, inode = self.mp3.read_bytes(), self.mp3.stat().st_ino

        def broken(path, suffix, fields):
            with open(path, "r+b") as fh:
                fh.write(b"\0" * 5000)
                fh.truncate(6000)
            raise OSError("Platte voll")

        with mock.patch.object(tags, "_write_tags_id3", broken):
            with self.assertRaises(tags.TagError):
                tags.write_tags(str(self.mp3), {"title": "x"})
        self.assertEqual(self.mp3.read_bytes(), before)
        self.assertEqual(self.mp3.stat().st_ino, inode)
        self.assertEqual(self.left_over(), [])

    def test_volume_vanishes_while_writing(self):
        before, real, gone = self.mp3.read_bytes(), os.stat, []

        def stat(path, *a, **kw):
            if gone and str(path) == str(self.mp3):
                raise OSError(6, "Device not configured")
            return real(path, *a, **kw)

        with mock.patch.object(os, "stat", stat), mock.patch.object(errlog, "log"), \
             mock.patch.object(safewrite, "_restore", side_effect=OSError(6, "Device not configured")):
            with self.assertRaises(OSError), safewrite.guarded(str(self.mp3)):
                os.truncate(self.mp3, len(before) // 2)
                gone.append(True)
                raise OSError(6, "Device not configured")
        self.assertEqual(len(self.left_over()), 2)
        self.assertEqual(safewrite.recover()["restored"], [str(self.mp3)])
        self.assertEqual(self.mp3.read_bytes(), before)
        self.assertEqual(self.left_over(), [])

    def test_note_stays_while_clone_is_unreachable(self):
        entry = safewrite._begin(str(self.mp3))
        real = entry["clone"]
        safewrite._drop({**entry, "clone": "/Volumes/gibt es nicht/x.tracktab-journal"})
        self.assertTrue(os.path.exists(entry["note"]))
        safewrite._drop({**entry, "clone": real})
        safewrite._release(entry)
        self.assertEqual(self.left_over(), [])

    def crash(self, path, damage):
        entry = safewrite._begin(str(path))
        self.assertIsNotNone(entry)
        damage()
        safewrite._release(entry)          # macht das System, wenn der Prozess endet
        return entry

    def test_recover_after_crash(self):
        before = self.mp3.read_bytes()
        self.crash(self.mp3, lambda: os.truncate(self.mp3, len(before) // 2))
        self.assertEqual(safewrite.recover()["restored"], [str(self.mp3)])
        self.assertEqual(self.mp3.read_bytes(), before)
        self.assertEqual(self.left_over(), [])
        self.assertTrue(list((BASE / "backup" / "tag-journal").iterdir()))

    def test_recover_keeps_finished_write(self):
        def finish():
            from mutagen.id3 import ID3, TIT2
            t = ID3()
            t.add(TIT2(encoding=3, text="fertig"))
            t.save(str(self.mp3))
        self.crash(self.mp3, finish)
        out = safewrite.recover()
        self.assertEqual((out["restored"], out["intact"]), ([], 1))
        self.assertEqual(tags.read_identity(str(self.mp3))["title"], "fertig")

    def test_killed_process_is_recovered(self):
        """Echter Abbruch, und die Prozess-Nummer im Vermerk (alte Fassung) lebt noch."""
        before = self.mp3.read_bytes()
        code = ("import os, sys\nfrom app import config, safewrite\n"
                "config.use_base_dir(sys.argv[1])\n"
                "with safewrite.guarded(sys.argv[2]):\n"
                "    os.truncate(sys.argv[2], 6000)\n    os._exit(9)\n")
        p = subprocess.run([sys.executable, "-c", code, str(BASE), str(self.mp3)], cwd=ROOT)
        self.assertEqual(p.returncode, 9)
        note = next(f for f in self.left_over() if f.suffix == ".json")
        note.write_text(json.dumps({**json.loads(note.read_text()), "pid": 1}))
        self.assertEqual(safewrite.recover()["restored"], [str(self.mp3)])
        self.assertEqual((self.mp3.read_bytes(), self.left_over()), (before, []))

    def test_running_write_is_left_alone(self):
        entry = safewrite._begin(str(self.mp3))
        safewrite.recover()
        self.assertEqual(len(self.left_over()), 2)
        safewrite._drop(entry)
        safewrite._release(entry)

    def test_new_write_settles_the_crash_first(self):
        """Neue Tags nach dem Absturz ueberleben die Wiederherstellung beim Start."""
        audio = media.audio_fingerprint(str(self.mp3))
        self.crash(self.mp3, lambda: os.truncate(self.mp3, self.mp3.stat().st_size // 2))
        tags.write_tags(str(self.mp3), {"title": "danach"})
        self.assertEqual(safewrite.recover(), {"restored": [], "intact": 0, "kept": 0})
        self.assertEqual(tags.read_identity(str(self.mp3))["title"], "danach")
        self.assertEqual(media.audio_fingerprint(str(self.mp3)), audio)

    def test_new_write_waits_for_recovery(self):
        self.crash(self.mp3, lambda: os.truncate(self.mp3, self.mp3.stat().st_size // 2))
        inside, go, real = threading.Event(), threading.Event(), safewrite._restore

        def slow(entry):
            inside.set()
            go.wait(10)
            real(entry)

        with mock.patch.object(safewrite, "_restore", slow):
            first = threading.Thread(target=safewrite.recover)
            first.start()
            self.assertTrue(inside.wait(10))
            second = threading.Thread(target=tags.write_tags, args=(str(self.mp3), {"title": "danach"}))
            second.start()
            second.join(0.3)
            self.assertTrue(second.is_alive())
            go.set()
            first.join(10)
            second.join(10)
        self.assertEqual(tags.read_identity(str(self.mp3))["title"], "danach")
        self.assertEqual((self.left_over(), safewrite._LOCKS), ([], {}))

    def test_without_clone_support(self):
        with mock.patch.object(safewrite, "clone_file", return_value=45):
            tags.write_tags(str(self.mp3), {"title": "ohne Netz"})
        self.assertEqual(tags.read_identity(str(self.mp3))["title"], "ohne Netz")
        self.assertEqual(self.left_over(), [])
