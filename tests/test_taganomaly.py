"""Tag-Auffaelligkeiten (taganomaly.py) je Container: AIFF und WAV tragen ihre
ID3-Tags in einem Chunk und wurden frueher nie geprueft."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from mutagen.id3 import COMM, GEOB, ID3, TALB, TIT2, TPE1

from app import media, taganomaly, tags
from tests import make_audio

CODECS = {"mp3": ["-c:a", "libmp3lame"], "aiff": ["-c:a", "pcm_s16be"],
          "aif": ["-c:a", "pcm_s16be"], "wav": ["-c:a", "pcm_s16le"]}
CONTAINER = ("aiff", "aif", "wav")
MISSING = {taganomaly.MISSING_TITLE, taganomaly.MISSING_ARTIST, taganomaly.MISSING_COVER}


def audio_md5(path) -> str:
    return subprocess.run([media.ffmpeg_path(), "-v", "error", "-i", str(path), "-map", "0:a", "-f", "md5", "-"],
                          capture_output=True, text=True, check=True).stdout


class Id3Containers(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="tracktab-tagissue-"))
        self.addCleanup(shutil.rmtree, self.dir, True)

    def make(self, ext, frames=()):
        path = self.dir / f"t.{ext}"
        shutil.copy(make_audio(f"tagissue/t.{ext}", 1.0, *CODECS[ext]), path)
        if frames:
            obj, save = tags._id3_tags(str(path), path.suffix)
            for frame in frames:
                obj.add(frame)
            save()
        return str(path)

    def dirty(self, ext):
        return self.make(ext, [
            TIT2(encoding=3, text=["Titel  (Extended Mix)"]), TPE1(encoding=3, text=["Interpret"]),
            TALB(encoding=3, text=["Album "]),
            COMM(encoding=3, lang="eng", desc="", text=["Volumo - purchased at volumo.com"]),
            GEOB(encoding=3, mime="application/octet-stream", desc="Serato Markers2", data=b"cues")])

    def found(self, path):
        return {(i["code"], i["field"]) for i in taganomaly.detect(path)}

    def test_every_container_reports_the_same(self):
        want = {(taganomaly.WEB_JUNK, "comment"), (taganomaly.MULTI_SPACES, "title"),
                (taganomaly.LEADING_TRAILING_WS, "album"), (taganomaly.MULTI_SPACES, "album"),
                (taganomaly.MISSING_COVER, "")}
        for ext in CODECS:
            with self.subTest(ext=ext):
                self.assertEqual(self.found(self.dirty(ext)), want)

    def test_quick_fix_cleans_the_tags_and_nothing_else(self):
        for ext in CONTAINER:
            with self.subTest(ext=ext):
                path = self.dirty(ext)
                before = audio_md5(path)
                codes, fields = taganomaly.fix_safe(path)
                self.assertEqual(set(codes), {taganomaly.WEB_JUNK, taganomaly.MULTI_SPACES,
                                              taganomaly.LEADING_TRAILING_WS})
                self.assertEqual(fields["title"], "Titel (Extended Mix)")
                obj = tags._id3_tags(path, Path(path).suffix)[0]
                self.assertEqual([str(obj["TIT2"]), str(obj["TPE1"]), str(obj["TALB"])],
                                 ["Titel (Extended Mix)", "Interpret", "Album"])
                self.assertNotIn("volumo.com", tags.read_id3_comment(path))
                self.assertEqual(obj["GEOB:Serato Markers2"].data, b"cues")
                self.assertEqual(audio_md5(path), before)
                self.assertEqual(self.found(path), {(taganomaly.MISSING_COVER, "")})
                self.assertEqual(taganomaly.plan_safe(path)["codes"], [])

    def test_untagged_files_miss_fields_but_are_no_id3v1(self):
        """Die Pruefungen auf ID3v1/ID3v2.2 gelten nur fuer MP3: 128 Bytes ab "TAG"
        am Dateiende sind bei AIFF/WAV Zufall. Pruefen schreibt nichts."""
        for ext in CONTAINER:
            with self.subTest(ext=ext):
                path = self.make(ext)
                with open(path, "ab") as fh:
                    fh.write(b"TAG" + bytes(125))
                before = Path(path).read_bytes()
                self.assertEqual({c for c, _ in self.found(path)}, MISSING)
                self.assertEqual(taganomaly.fix_safe(path), ([], {}))
                self.assertEqual(Path(path).read_bytes(), before)

    def test_mp3_without_tags_stays_silent(self):
        path = self.make("mp3")
        ID3(path).delete(path)
        self.assertEqual(self.found(path), set())

    def test_unreadable_files_report_nothing(self):
        for ext in CODECS:
            path = self.dir / f"kaputt.{ext}"
            path.write_bytes(b"kein Audio")
            self.assertEqual(taganomaly.detect(str(path)), [], ext)


if __name__ == "__main__":
    unittest.main()
