"""Zielformate: Konverter (convert.py) und Stems im Format des Haupttracks."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from mutagen.id3 import COMM, GEOB, ID3, PRIV, TIT2
from mutagen.mp4 import MP4

from app import analyzer, config, convert, db, media, probe, rewrite, server, settings, stemjob, stems, taganomaly, tags
from tests import make_audio

# Endung der Quelle -> (Encoder-Argumente, Format und Bittiefe des Stems)
SOURCES = {
    "wav": (["-c:a", "pcm_s24le"], ("wav", 24)),
    "aiff": (["-c:a", "pcm_s16be"], ("aiff", 16)),
    "flac": (["-c:a", "flac", "-sample_fmt", "s16"], ("flac", 16)),
    "m4a": (["-c:a", "alac", "-sample_fmt", "s16p"], ("alac", 16)),
}


def pcm(path) -> str:
    return subprocess.run([media.ffmpeg_path(), "-v", "error", "-i", str(path), "-f", "md5", "-c:a", "pcm_s24le", "-"],
                          capture_output=True, text=True, check=True).stdout


class Convert(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="tracktab-format-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.cfg = config.load()

    def source(self, ext, codec):
        path = self.dir / f"quelle.{ext}"
        shutil.copy(make_audio(f"fmt/quelle.{ext}", 2.0, *codec), path)
        tags.write_tags(str(path), {"title": "Titel (Mix)", "artist": "Künstler"})
        return path

    def test_never_upscales(self):
        for target in ("aiff", "wav", "flac", "alac"):
            for family, kbps, suffix in (("lossy_mp3", 320, ".mp3"), ("lossy_aac", 256, ".m4a"),
                                         ("lossy_other", 500, ".ogg")):
                self.assertEqual(convert.decide(family, kbps, suffix, target), ("skip", "upscale"))
        self.assertEqual(convert.decide("lossy_mp3", 192, ".mp3", "mp3_320"), ("skip", "upscale"))
        self.assertEqual(convert.decide("lossy_mp3", 192, ".mp3", "aac_256"), ("skip", "upscale"))
        path = self.source("mp3", ["-b:a", "320k"])
        with self.assertRaises(convert.ConvertSkip) as caught:
            convert.convert_format(str(path), "flac", self.cfg, trash_original=False)
        self.assertEqual(caught.exception.reason, "upscale")
        self.assertEqual([p.name for p in self.dir.iterdir()], ["quelle.mp3"])

    def test_lossless_targets_keep_every_sample(self):
        for ext, (codec, (own, depth)) in SOURCES.items():
            path = self.source(ext, codec)
            before = pcm(path)
            for target in ("aiff", "wav", "flac", "alac"):
                with self.subTest(source=ext, target=target):
                    if target == own:
                        with self.assertRaises(convert.ConvertSkip) as caught:
                            convert.convert_format(str(path), target, self.cfg, trash_original=False)
                        self.assertEqual(caught.exception.reason, "already_target")
                        continue
                    new = convert.convert_format(str(path), target, self.cfg, trash_original=False)["new_path"]
                    self.assertEqual(pcm(new), before)
                    self.assertEqual(probe.source_bit_depth(new), depth)
                    self.assertEqual(probe.probe(new).title, "Titel (Mix)")

    def test_wav_has_the_plain_header_players_expect(self):
        """CDJs lehnen WAVE_FORMAT_EXTENSIBLE ab, das ffmpeg ab 24 Bit oder ueber 48 kHz schreibt."""
        def header(path):
            raw = Path(path).read_bytes()
            at = raw.index(b"fmt ")
            return [int.from_bytes(raw[at + a:at + b], "little") for a, b in ((4, 8), (8, 10), (10, 12), (12, 16), (22, 24))]
        for rate, depth, codec in ((44100, 24, "s32"), (96000, 24, "s32"), (96000, 16, "s16"), (44100, 16, "s16")):
            with self.subTest(rate=rate, depth=depth):
                path = self.source("flac", ["-c:a", "flac", "-ac", "2", "-ar", str(rate), "-sample_fmt", codec])
                new = convert.convert_format(str(path), "wav", self.cfg, trash_original=False)["new_path"]
                self.assertEqual(header(new), [16, 1, 2, rate, depth])
                self.assertEqual((pcm(new), probe.source_bit_depth(new)), (pcm(path), depth))
                Path(new).unlink()
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(stems, "_meta", return_value={"samplerate": 44100}):
            stems.write_audio(np.zeros((2, 4410), np.float32), f"{tmp}/s.wav", "wav", 0, 0, 24)
            self.assertEqual(header(f"{tmp}/s.wav"), [16, 1, 2, 44100, 24])

    def test_cue_frames_survive_between_wav_and_aiff(self):
        from mutagen.aiff import AIFF
        from mutagen.id3 import GEOB
        from mutagen.wave import WAVE
        for ext, target, old, new in (("wav", "aiff", WAVE, AIFF), ("aiff", "wav", AIFF, WAVE)):
            path = self.source(ext, SOURCES[ext][0])
            audio = old(str(path))
            audio.tags.add(GEOB(encoding=0, mime="a", filename="", desc="Serato Markers2", data=b"xyz"))
            audio.save()
            out = convert.convert_format(str(path), target, self.cfg, trash_original=False)["new_path"]
            self.assertEqual([f.data for f in new(out).tags.getall("GEOB")], [b"xyz"], ext)

    def test_unreadable_tags_stop_the_conversion(self):
        """Beschaedigter Tag-Block: das Original bleibt, statt dass eine Datei ohne Tags entsteht."""
        def damage(raw, ext):
            if ext in ("wav", "aiff"):
                raw[raw.rindex(b"ID3") + 3] = 9                     # ID3-Version, die es nicht gibt
            else:                                                   # Laengenangabe weit ueber das Dateiende
                at = raw.lower().index(b"title=") - 4 if ext == "flac" else raw.index(b"ilst") + 4
                raw[at:at + 4] = b"\x7f\xff\xff\x7f"
        with mock.patch.object(media, "move_to_trash") as trash:
            for ext, target in (("wav", "aiff"), ("wav", "mp3_320"), ("aiff", "wav"), ("flac", "alac"), ("m4a", "wav")):
                with self.subTest(source=ext, target=target):
                    path = self.source(ext, SOURCES[ext][0])
                    raw = bytearray(path.read_bytes())
                    damage(raw, ext)
                    path.write_bytes(raw)
                    with self.assertRaisesRegex(convert.ConvertError, "Tags"):
                        convert.convert_format(str(path), target, self.cfg)
                    self.assertEqual(path.read_bytes(), raw)
                    path.unlink()
                    self.assertEqual(list(self.dir.iterdir()), [], "nichts Halbes bleibt liegen")
            trash.assert_not_called()

    def test_files_without_tags_convert(self):
        for ext, target in (("wav", "aiff"), ("aiff", "wav"), ("flac", "alac"), ("m4a", "flac"), ("mp3", "aac_256")):
            codec = SOURCES[ext][0] if ext in SOURCES else ["-b:a", "320k", "-id3v2_version", "0"]
            path = make_audio(f"ohne/{ext}/o.{ext}", 2.0, *codec, "-map_metadata", "-1")
            out = convert.convert_format(str(path), target, self.cfg, trash_original=False)
            self.assertTrue(Path(out["new_path"]).is_file(), ext)

    def test_one_target_stays_selected(self):
        keys = ["convert_" + t for t in convert.TARGETS]
        self.assertEqual(set(keys), {k for k in config.defaults() if k.startswith("convert_")})
        self.assertEqual(settings.validate({k: k == "convert_flac" for k in keys})["convert_flac"], True)
        with self.assertRaises(ValueError):
            settings.validate({k: False for k in keys})

    def test_music_app_knows_no_flac(self):
        self.assertFalse(media.music_supports("/m/a.FLAC"))
        self.assertTrue(media.music_supports("/m/a.m4a"))


class Rewrite(unittest.TestCase):
    """Bitrate korrigieren (rewrite.py): nie Tags verlieren."""
    def setUp(self):
        trash = tempfile.TemporaryDirectory(prefix="tracktab-papierkorb-")
        self.addCleanup(trash.cleanup)
        self.trashed = []

        def move(path):
            self.trashed.append(path)
            shutil.move(path, Path(trash.name) / f"{len(self.trashed)}-{Path(path).name}")
        patch = mock.patch.object(media, "move_to_trash", side_effect=move)
        patch.start()
        self.addCleanup(patch.stop)

    def test_unreadable_tags_stop_the_rewrite(self):
        for name, reader in (("r.mp3", "ID3"), ("r.m4a", "MP4")):
            path = make_audio(name, 3.0, "-b:a", "192k")
            before = path.read_bytes()
            with mock.patch.object(rewrite, reader, side_effect=OSError("Lesefehler")), \
                    self.assertRaises(rewrite.RewriteError):
                rewrite.rewrite_bitrate(str(path), 128, config.load())
            self.assertEqual(path.read_bytes(), before)
        self.assertEqual(self.trashed, [])

    def test_tags_survive_and_files_without_tags_still_work(self):
        for name in ("t.mp3", "t.aac"):
            path = make_audio(name, 3.0, "-b:a", "192k", *(["-id3v2_version", "0"] if name == "t.mp3" else []))
            rewrite.rewrite_bitrate(str(path), 128, config.load())
            self.assertIsNone(rewrite._load_tags(path), name)
            frames = ID3()
            frames.add(TIT2(encoding=3, text="Titel"))
            frames.add(GEOB(encoding=3, desc="Serato", data=b"cues"))
            frames.save(str(path))
            rewrite.rewrite_bitrate(str(path), 96, config.load())
            after = ID3(str(path))
            self.assertEqual((str(after["TIT2"]), after.getall("GEOB")[0].data), ("Titel", b"cues"), name)
            self.assertAlmostEqual(probe.probe(str(path)).duration_s, 3.0, delta=0.3)

    def post(self, method, **payload):
        h, sent = server._Handler.__new__(server._Handler), {}
        h._body = lambda *a: json.dumps(payload).encode()
        h._json = lambda data, *a, **k: sent.update(data)
        h._fail = lambda msg, *a, **k: self.fail(msg)
        h._rebuild = lambda *a, **k: None
        getattr(h, method)()
        self.assertTrue(sent["ok"])
        return sent

    def test_purchase_data_and_origin_are_dropped(self):
        # Neu kodiert = kein Original mehr: Kaufdaten und Herkunft fallen weg, sonst nichts.
        path = make_audio("kauf.m4a", 3.0, "-c:a", "aac", "-b:a", "192k")
        audio = MP4(path)
        audio.update({"\xa9nam": ["Titel"], "apID": ["jemand@example.invalid"], "ownr": ["Jemand"],
                      "purd": ["2020-01-01 00:00:00"], "cnID": [1]})
        audio.save()
        cfg = config.load()
        conn = db.connect(cfg)
        self.addCleanup(conn.close)
        st = path.stat()
        db.save(conn, [analyzer.analyse_file((str(path), st.st_size, st.st_mtime, cfg))])
        self.assertEqual(db.sources_map(conn).get(str(path)), "iTunes")
        self.assertEqual(self.post("_post_rewrite", path=str(path), kbps=128)["row"]["pu"], "")
        self.assertNotIn(str(path), db.sources_map(conn))
        self.assertEqual((tags.read_origin(str(path)), MP4(path)["\xa9nam"]), ("", ["Titel"]))
        self.assertFalse(any(x in path.read_bytes() for x in (b"example.invalid", b"Jemand")))

    def test_amazon_mark_is_dropped_but_other_private_frames_stay(self):
        path = make_audio("amazon.mp3", 3.0, "-b:a", "192k")
        frames = ID3()
        for owner in ("www.amazon.com", "Serato"):
            frames.add(PRIV(owner=owner, data=b"daten"))
        frames.save(str(path))
        self.assertEqual(tags.read_origin(str(path)), "Amazon")
        self.assertEqual(rewrite.rewrite_bitrate(str(path), 128, config.load())["file_origin"], "")
        self.assertEqual(tags.read_origin(str(path)), "")
        self.assertEqual([(f.owner, f.data) for f in ID3(str(path)).getall("PRIV")], [("Serato", b"daten")])

    def test_converting_drops_the_origin_of_the_new_file_only(self):
        cfg = config.load()
        conn = db.connect(cfg)
        self.addCleanup(conn.close)
        for keep in (False, True):
            path = make_audio(f"quelle{keep}.wav", 3.0, "-c:a", "pcm_s16le")
            st = path.stat()
            db.save(conn, [analyzer.analyse_file((str(path), st.st_size, st.st_mtime, cfg))])
            db.set_sources(conn, {str(path): "Beatport"})
            tags.write_tags(str(path), {"comment": "Purchased at Beatport"})     # wandert mit
            item = self.post("_post_convert", paths=[str(path)], target="aiff", trash_original=not keep)["results"][0]
            self.assertEqual((item["status"], item["row"]["pu"]), ("converted", ""), item)
            left = db.sources_map(conn)
            self.assertNotIn(item["new_path"], left)
            self.assertEqual(left.get(str(path)), "Beatport" if keep else None)


class CommentFrames(unittest.TestCase):
    """Mehrere COMM-Felder in einer Datei: gelesen wird der sichtbare Kommentar, und
    Felder anderer Programme (iTunNORM ...) ueberleben jede Bearbeitung."""
    TECH = {"iTunNORM": " 00000A9F 00000AF6", "iTunPGAP": "0", "iTunes_CDDB_TrackNumber": "3"}

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="tracktab-comm-"))
        self.addCleanup(shutil.rmtree, self.dir, True)

    def make(self, ext, frames):
        codec = {"mp3": ["-c:a", "libmp3lame"], "aiff": ["-c:a", "pcm_s16be"]}[ext]
        path = self.dir / f"t.{ext}"
        shutil.copy(make_audio(f"fmt/comm.{ext}", 1.0, *codec), path)
        obj, save = tags._id3_tags(str(path), path.suffix)
        obj.delall("COMM")
        for lang, desc, text in frames:
            obj.add(COMM(encoding=3, lang=lang, desc=desc, text=[text]))
        save()
        return str(path)

    def frames(self, path):
        return {(f.lang, f.desc): str(f) for f in tags._id3_tags(path, Path(path).suffix)[0].getall("COMM")}

    def test_reads_the_visible_comment(self):
        tech = [("eng", d, t) for d, t in self.TECH.items()]
        for frames, want in ((tech + [("eng", "", "---MIXTAPE")], "---MIXTAPE"),
                             ([("XXX", "", "Fm"), ("eng", "", "4A - 128")], "4A - 128"),
                             (tech + [("XXX", "", "eigener Text")], "eigener Text"),
                             (tech + [("eng", "ID3v1 Comment", "alt")], "alt"),
                             (tech, "")):
            for ext in ("mp3", "aiff"):
                with self.subTest(want=want, ext=ext):
                    path = self.make(ext, frames)
                    self.assertEqual(tags.read_extra(path)["comment"], want)
                    self.assertEqual(tags.read_id3_comment(path), want)

    def test_edit_keeps_foreign_frames_and_leaves_no_old_comment(self):
        frames = [("eng", d, t) for d, t in self.TECH.items()] + [
            ("eng", "", "alt"), ("XXX", "", "Fm"), ("eng", "ID3v1 Comment", "alt")]
        tech = {("eng", d): t for d, t in self.TECH.items()}
        for ext in ("mp3", "aiff"):
            path = self.make(ext, frames)
            tags.write_tags(path, {"comment": "8A - 128 - E7"})
            self.assertEqual(self.frames(path), {**tech, ("eng", ""): "8A - 128 - E7"})
            tags.write_tags(path, {"comment": ""})
            self.assertEqual(self.frames(path), tech)
            self.assertEqual(tags.read_extra(path)["comment"], "")

    def test_recheck_corrects_a_wrongly_read_comment(self):
        cfg = {**config.load(), "db_path": str(self.dir / "t.db")}
        conn = db.connect(cfg)
        self.addCleanup(conn.close)
        path = self.make("mp3", [("eng", "iTunPGAP", "0"), ("eng", "", "---MIXTAPE")])
        gone = str(self.dir / "weg.mp3")
        conn.executemany("INSERT INTO files (path, comment) VALUES (?, ?)", [(path, "0"), (gone, "bleibt")])
        taganomaly.recheck_all(conn, cfg)
        got = dict(tuple(r) for r in conn.execute("SELECT path, comment FROM files"))
        self.assertEqual(got, {path: "---MIXTAPE", gone: "bleibt"})


class StemFormat(unittest.TestCase):
    def test_stem_has_the_format_of_the_track(self):
        for ext, (codec, (fmt, depth)) in SOURCES.items():
            path = str(make_audio(f"stem/{ext}.{ext}", 1.0, *codec))
            self.assertEqual(stemjob.output_format(path), (fmt, 0, depth), ext)
            self.assertTrue(stemjob.rekordbox_compatible(path))
        mp3 = str(make_audio("stem/a.mp3", 1.0, "-b:a", "128k"))
        aac = str(make_audio("stem/aac.m4a", 1.0, "-c:a", "aac"))
        self.assertEqual(stemjob.output_format(mp3), ("mp3", 320, 0))
        self.assertEqual(stemjob.output_format(aac), ("aac", 256, 0))
        self.assertTrue(stemjob.rekordbox_compatible(aac))
        other = mock.Mock(codec_family="lossy_other", codec="opus")
        with mock.patch.object(probe, "probe", return_value=other):
            self.assertEqual(stemjob.output_format("/m/a.opus"), ("mp3", 320, 0))
            self.assertFalse(stemjob.rekordbox_compatible("/m/a.opus"))

    def test_written_stems_line_up(self):
        """Der Klick liegt in jedem Format dort, wo er im Original liegt; verlustfrei
        zusaetzlich um den gewuenschten Vorlauf spaeter."""
        audio = np.zeros((2, 44100), np.float32)
        audio[:, 20000:20040] = 0.8
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(stems, "_meta", return_value={"samplerate": 44100}):
            for fmt, ext in stemjob._EXT.items():
                for lead in (0, 1000):
                    dest = Path(tmp) / f"{fmt}{ext}"
                    stems.write_audio(audio, str(dest), fmt, 256 if fmt == "aac" else 320, lead, 16)
                    raw = subprocess.run([media.ffmpeg_path(), "-v", "error", "-i", str(dest), "-f", "f32le", "-ac", "1", "-"],
                                         capture_output=True, check=True).stdout
                    at = int(np.argmax(np.abs(np.frombuffer(raw, "<f4")) > 0.3))
                    # AAC: Rekordbox spielt den Vorlauf des Encoders in Original und Stem mit.
                    want = 20000 + lead - (stems._AAC_PRIMING[media.resolved_aac_encoder()] if fmt == "aac" and lead else 0)
                    self.assertLess(abs(at - want), 30, (fmt, lead))
                    self.assertEqual([p.name for p in Path(tmp).iterdir()], [dest.name])
                    dest.unlink()


if __name__ == "__main__":
    unittest.main()
