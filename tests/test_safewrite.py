"""Tag-Schreiben mit Netz (app/safewrite.py)."""
import json
import os
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from app import errlog, media, safewrite, tags
from tests import BASE, make_audio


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
        self.assertEqual(self.left_over(), [])

    def set_pid(self, entry, pid):
        note = Path(entry["note"])
        note.write_text(json.dumps({**json.loads(note.read_text()), "pid": pid}))

    def dead_pid(self):
        p = subprocess.Popen(["/usr/bin/true"])
        p.wait()
        return p.pid

    def crash(self, path, damage):
        entry = safewrite._begin(str(path))
        self.assertIsNotNone(entry)
        damage()
        self.set_pid(entry, self.dead_pid())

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

    def test_running_process_is_left_alone(self):
        entry = safewrite._begin(str(self.mp3))
        self.set_pid(entry, os.getppid())
        safewrite.recover()
        self.assertEqual(len(self.left_over()), 2)
        safewrite._drop(entry)

    def test_without_clone_support(self):
        with mock.patch.object(safewrite, "_clonefile", return_value=45):
            tags.write_tags(str(self.mp3), {"title": "ohne Netz"})
        self.assertEqual(tags.read_identity(str(self.mp3))["title"], "ohne Netz")
        self.assertEqual(self.left_over(), [])
