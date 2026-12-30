"""Komplettes Backup (fullbackup.py): Staende, Musikkopie, Ziel, Zeitplan."""
import atexit
import errno
import hashlib
import json
import os
import shutil
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from app import config, db, fullbackup as fb
from tests import BASE
from tests.test_store import add_track

OUTSIDE = Path(tempfile.mkdtemp(prefix="tracktab-platte-")).resolve()
atexit.register(shutil.rmtree, OUTSIDE, True)
TARGET = OUTSIDE / "platte"
LIBRARY = BASE / "library"
OPTS = {"rekordbox": False, "music": True, "training": False, "allow_missing": False}


class FullBackup(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(TARGET, ignore_errors=True)
        TARGET.mkdir()
        for old in LIBRARY.iterdir():
            shutil.rmtree(old) if old.is_dir() else old.unlink()
        self.cfg = {**config.load(), "fullbackup_folder": str(TARGET)}
        fb._state_path(self.cfg).unlink(missing_ok=True)
        fb._VOLUME_CACHE.clear()
        self.addCleanup(shutil.rmtree, TARGET, True)
        self.addCleanup(lambda: fb._state_path(self.cfg).unlink(missing_ok=True))
        conn = db.connect(self.cfg)
        add_track(conn, str(LIBRARY / "a" / "1.mp3"), title="Eins")
        conn.close()
        for n in range(3):
            self.song(f"a/{n}.mp3", f"inhalt {n}")

    def song(self, name, text):
        path = LIBRARY / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def run_backup(self, **opts):
        return fb.run(self.cfg, {**OPTS, **opts})

    def copy(self):
        base = fb.machine_dir(self.cfg) / "Files" / "library"
        return {p.relative_to(base).as_posix(): p.read_text() for p in base.rglob("*") if p.is_file()}

    def archive(self):
        base = fb.machine_dir(self.cfg) / "Files-Archive"
        return sorted(p.name for p in base.rglob("*") if p.is_file())

    # ── Stand ─────────────────────────────────────────────────────────────
    def test_set_is_complete_and_readable(self):
        manifest = self.run_backup()
        self.assertTrue(manifest["complete"], manifest)
        folder = Path(manifest["folder"])
        with zipfile.ZipFile(folder / "TrackTab.zip") as zf:
            self.assertIn("quality.db", zf.namelist())
            self.assertIn("config.local.yaml", zf.namelist())
            self.assertFalse([n for n in zf.namelist() if "access.key" in n])
        self.assertEqual(manifest["library"], [{"path": str(LIBRARY), "music_dir": "library"}])
        self.assertEqual(self.copy(), {f"a/{n}.mp3": f"inhalt {n}" for n in range(3)})
        self.assertTrue(fb.verify(folder)["ok"])
        self.assertFalse(list(folder.parent.glob(".unfinished-*")))

    def test_space_counts_only_what_is_really_written(self):
        big = 20_000_000
        for n in range(3):
            self.song(f"a/{n}.mp3", "x" * big)
        machine = Path(self.run_backup()["folder"]).parent
        (machine / fb.LEDGER).unlink()
        for n in range(3):
            os.utime(LIBRARY / f"a/{n}.mp3", (1, 1))     # nur die Zeit ist anders: wird verglichen
        with mock.patch.object(fb.shutil, "disk_usage", return_value=mock.Mock(free=fb._RESERVE + 30_000_000)):
            music = self.run_backup()["parts"]["music"]
            self.assertEqual((music["ok"], music["copied"]), (True, 0))
            for n in (5, 6):
                self.song(f"a/{n}.mp3", "y" * big)
            self.assertEqual(self.run_backup()["parts"]["music"]["code"], "space")

    def test_unreadable_owner_never_starts_over(self):
        machine = Path(self.run_backup()["folder"]).parent
        owner = machine / fb.OWNER
        good = owner.read_text()
        for break_it in (lambda: owner.write_text("{kaputt"), lambda: owner.chmod(0)):
            break_it()
            with self.assertRaises(fb.BackupError) as caught:
                self.run_backup()
            self.assertEqual(caught.exception.code, "owner")
            status = fb.plan_status(self.cfg)
            self.assertEqual((status["target"]["state"], status["target"]["folder"], status["sets"]),
                             ("owner", str(machine), []))
            self.assertEqual([p.name for p in machine.parent.iterdir()], [machine.name])
            owner.chmod(0o600)
            owner.write_text(good)
        self.assertEqual(Path(self.run_backup()["folder"]).parent, machine)
        # Der kaputte Ordner eines anderen Macs haelt niemanden auf.
        other = machine.parent / "Anderer Mac"
        other.mkdir()
        (other / fb.OWNER).write_text("{kaputt")
        self.assertEqual(fb.machine_dir(self.cfg), machine)

    def test_verify_notices_damage(self):
        folder = Path(self.run_backup()["folder"])
        raw = bytearray((folder / "TrackTab.zip").read_bytes())
        raw[len(raw) // 2] ^= 0xFF
        (folder / "TrackTab.zip").write_bytes(raw)
        (folder.parent / "Files" / "library" / "a" / "0.mp3").unlink()
        self.assertEqual([p["part"] for p in fb.verify(folder)["problems"]], ["tracktab", "music"])

    def outsider(self):
        folder = Path(tempfile.mkdtemp(prefix="fremd-", dir=OUTSIDE))
        for n in range(3):
            (folder / f"{n}.txt").write_text("wichtig")
        return folder

    def test_music_index_never_points_out_of_the_copy(self):
        folder = self.outsider()
        machine = Path(self.run_backup()["folder"]).parent
        for bad in (os.path.relpath(folder, machine / "Files"), str(folder), "a/../../..", "", None, 7):
            (machine / fb.MUSIC_INDEX).write_text(json.dumps({"format": 1, "roots": {str(LIBRARY): bad}}))
            self.assertEqual(fb.load_music_index(machine)["roots"], {})
            self.assertTrue(self.run_backup()["complete"])
            self.assertEqual(len(self.copy()), 3)
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["0.txt", "1.txt", "2.txt"])
        self.assertTrue(fb.inner_name("Music/Techno"))

    def test_linked_copy_folder_is_refused(self):
        folder = self.outsider()
        machine = Path(self.run_backup()["folder"]).parent
        for n, link in enumerate((machine / "Files" / "library", machine / "Files", machine / "Files-Archive")):
            if link.exists():
                link.rename(machine / f"beiseite-{n}")
            link.symlink_to(folder)
            part = self.run_backup()["parts"]["music"]
            self.assertEqual((part["ok"], part["code"]), (False, "outside"))
            link.unlink()
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["0.txt", "1.txt", "2.txt"])

    def test_old_sets_go_only_after_the_new_one_is_on_the_disk(self):
        machine = Path(self.run_backup(music=False)["folder"]).parent
        self.cfg["fullbackup_keep"] = 1
        with mock.patch.object(config, "flush_volume", side_effect=OSError(5, "weg")), self.assertRaises(OSError):
            self.run_backup(music=False)
        self.assertEqual(len(fb.list_sets(machine)), 2)
        calls = []
        with mock.patch.object(config, "flush_volume", side_effect=lambda p: calls.append("sichern")), \
                mock.patch.object(config, "fsync_file", side_effect=lambda p: calls.append(Path(p).name)), \
                mock.patch.object(fb, "_check_zip", side_effect=lambda *a: calls.append("lesen")), \
                mock.patch.object(fb, "_prune_sets", side_effect=lambda *a: calls.append("loeschen")):
            self.run_backup(music=False)
        self.assertEqual(calls, ["TrackTab.zip", "lesen", "sichern", "loeschen"])

    def test_flush_reports_a_lost_disk(self):
        path = TARGET / "x"
        path.write_text("x")
        config.fsync_file(path)
        config.flush_volume(TARGET)
        for call in (config.fsync_file, config.flush_volume):
            with self.assertRaises(OSError):
                call(TARGET / "gibt es nicht")

    def test_cancel_leaves_nothing_behind(self):
        with self.assertRaises(fb.Cancelled):
            fb.run(self.cfg, OPTS, cancelled=lambda: True)
        self.assertEqual(fb.list_sets(fb.machine_dir(self.cfg)), [])
        self.assertFalse(list(fb.machine_dir(self.cfg).glob(".unfinished-*")))

    def test_incomplete_never_replaces_complete(self):
        machine = Path(self.run_backup()["folder"]).parent
        self.cfg["fullbackup_keep"] = 1
        for _ in range(2):
            with mock.patch.object(fb, "_sync_music", side_effect=fb.BackupError("space", "voll")):
                manifest = self.run_backup()
            self.assertFalse(manifest["complete"])
            self.assertEqual(manifest["parts"]["music"]["code"], "space")
        # Der zweite unvollstaendige hat dieselben Teile wie der erste und ersetzt nur diesen.
        self.assertEqual([s["complete"] for s in fb.list_sets(machine)], [False, True])
        self.run_backup()                             # der naechste vollstaendige raeumt auf
        self.assertEqual([s["complete"] for s in fb.list_sets(machine)], [True])

    def test_incomplete_sets_do_not_pile_up(self):
        def parts(*good):
            return {k: {"ok": k in good} for k in ("tracktab", "rekordbox", "music")}
        machine = Path(self.run_backup()["folder"]).parent
        for n, good in enumerate((("tracktab", "rekordbox"), ("tracktab",), ("tracktab",), ("tracktab",))):
            folder = machine / f"2099-01-0{n + 1}-0000"
            folder.mkdir()
            fb._write_manifest(folder, {"format": 1, "created": 4e9 + n, "complete": False, "parts": parts(*good)})
        fb._prune_sets(machine, 2)
        # Die zwei juengsten bleiben, dazu der einzige mit Rekordbox und der vollstaendige.
        self.assertEqual([(s["name"][:10], s["complete"]) for s in fb.list_sets(machine)][:3],
                         [("2099-01-04", False), ("2099-01-03", False), ("2099-01-01", False)])
        self.assertTrue(fb.list_sets(machine)[3]["complete"])

    def test_a_wrong_clock_never_costs_the_new_set(self):
        machine = Path(self.run_backup(music=False)["folder"]).parent
        old = machine / "2099-01-01-0000"
        old.mkdir()
        fb._write_manifest(old, {"format": 1, "created": time.time() + 9e8, "complete": True, "parts": {}})
        self.cfg["fullbackup_keep"] = 1
        self.assertTrue(Path(self.run_backup(music=False)["folder"]).is_dir())
        self.cfg["fullbackup_interval"] = "daily"
        far = time.time() + 9e8
        self.assertLessEqual(fb._due_at(self.cfg, {"last_ok": far, "retry_at": far}), time.time())

    def test_a_broken_manifest_stops_nothing(self):
        machine = Path(self.run_backup()["folder"]).parent
        for n, text in enumerate(('{"format": 1, "created": NaN, "parts": [1]}', '{"format": "x", "created": "gestern"}',
                                  '{"format": 1, "created": 1e999, "complete": true, "parts": {"music": {"ok": true, "dirs": [1]}}}',
                                  '{"format": 1, "parts": {"music": {"ok": true, "dirs": {"library": "x"}}, "tracktab": 3}}',
                                  "[" * 100_000, "[]")):
            folder = machine / f"2020-01-0{n + 1}-0000"
            folder.mkdir()
            (folder / fb.MANIFEST).write_text(text)
        (machine / "2020-02-01-0000").mkdir()
        os.mkfifo(machine / "2020-02-01-0000" / fb.MANIFEST)
        fb.list_sets(machine)
        self.assertTrue(self.run_backup()["complete"])

    def test_links_in_the_copy_never_lead_outside(self):
        folder = self.outsider()
        machine = Path(self.run_backup()["folder"]).parent
        inner = machine / "Files" / "library" / "neu"
        inner.symlink_to(folder)
        self.song("neu/0.txt", "aus der Bibliothek")
        self.assertEqual(self.run_backup()["parts"]["music"]["code"], "outside")
        inner.unlink()
        # Der vorlaeufige Name ist vorhersagbar.
        goal = machine / "Files" / "library" / "neu" / "0.txt"
        goal.parent.mkdir()
        part = goal.with_name("." + hashlib.sha1(b"0.txt").hexdigest()[:20] + fb._PART_SUFFIX)
        part.symlink_to(folder / "0.txt")
        fb._copy(LIBRARY / "neu/0.txt", goal)
        self.assertEqual((goal.read_text(), (folder / "0.txt").read_text()), ("aus der Bibliothek", "wichtig"))

    def test_only_one_run_at_a_time(self):
        with fb._run_lock(self.cfg), self.assertRaises(fb.BackupError) as caught:
            self.run_backup()
        self.assertEqual(caught.exception.code, "busy")
        self.assertTrue(self.run_backup()["complete"])

    def test_foreign_files_in_a_set_survive(self):
        first = Path(self.run_backup()["folder"])
        (first / "notiz.txt").write_text("meins")
        self.cfg["fullbackup_keep"] = 1
        self.run_backup()
        self.assertEqual([p.name for p in first.iterdir()], ["notiz.txt"])

    # ── Musik ─────────────────────────────────────────────────────────────
    def test_only_new_files_are_copied_and_changed_ones_overwritten(self):
        self.run_backup()
        self.assertEqual(self.run_backup()["parts"]["music"]["copied"], 0)
        self.song("a/0.mp3", "andere Tags")
        (LIBRARY / "a" / "1.mp3").unlink()
        self.song("b/neu.mp3", "neu")
        music = self.run_backup()["parts"]["music"]
        self.assertEqual((music["copied"], music["replaced"], music["archived"], music["kept"]), (2, 1, 1, 1))
        self.assertEqual(self.copy(), {"a/0.mp3": "andere Tags", "a/2.mp3": "inhalt 2", "b/neu.mp3": "neu"})
        self.assertEqual(self.archive(), ["1.mp3"])                 # nur das Geloeschte

    def test_mass_loss_stops_the_copy(self):
        for n in range(40):
            self.song(f"viele/{n}.mp3", str(n))
        self.run_backup()
        before = self.copy()
        shutil.rmtree(LIBRARY / "viele")
        manifest = self.run_backup()
        self.assertEqual(manifest["parts"]["music"]["code"], "mass_missing")
        self.assertEqual(self.copy(), before)
        self.assertTrue(self.run_backup(allow_missing=True)["complete"])
        self.assertEqual(len(self.archive()), 40)

    def test_unreadable_folder_is_not_a_deleted_one(self):
        self.song("zu/geheim.mp3", "gut")
        self.run_backup()
        before = self.copy()
        for mode in (0o000, 0o444):                    # nicht auflistbar, nicht oeffenbar
            os.chmod(LIBRARY / "zu", mode)
            self.addCleanup(os.chmod, LIBRARY / "zu", 0o755)
            music = self.run_backup()["parts"]["music"]
            os.chmod(LIBRARY / "zu", 0o755)
            self.assertEqual((music["ok"], music["code"]), (False, "files"), oct(mode))
            self.assertIn("zu", music["failed"][0]["path"])
            self.assertEqual((self.copy(), self.archive()), (before, []))

    def test_unreadable_folder_in_a_zip_makes_the_part_incomplete(self):
        logs = fb.audit_log.log_dir(self.cfg)
        (logs / "zu").mkdir(parents=True)
        self.addCleanup(shutil.rmtree, logs / "zu", True)
        self.addCleanup(os.chmod, logs / "zu", 0o755)
        os.chmod(logs / "zu", 0o000)
        share = OUTSIDE / "rb"
        (share / "share" / "PIONEER").mkdir(parents=True)
        self.addCleanup(shutil.rmtree, share, True)
        self.addCleanup(os.chmod, share / "share" / "PIONEER", 0o755)
        os.chmod(share / "share" / "PIONEER", 0o000)
        manifest = self.run_backup(music=False)
        part = manifest["parts"]["tracktab"]
        self.assertEqual((manifest["complete"], part["ok"], part["code"]), (False, False, "files"))
        self.assertIn("zu", part["error"])
        self.assertEqual([p["part"] for p in fb.verify(Path(manifest["folder"]))["problems"]], ["tracktab"])
        with mock.patch.object(fb.rblibrary, "library_dir", return_value=share), \
                mock.patch.object(fb.rblibrary, "export_master", side_effect=lambda p: p.write_bytes(b"x")), \
                mock.patch.object(fb.rblibrary, "read_library", return_value={"counts": {"tracks": 1}}), \
                mock.patch.object(fb.rblibrary, "playlist_export", return_value=[]):
            info, _lib = fb._rekordbox_zip(share, lambda n: None, lambda: False)
        self.assertEqual((info["ok"], info["counts"]), (False, {"tracks": 1}))
        os.chmod(logs / "zu", 0o755)
        self.assertTrue(self.run_backup(music=False)["complete"])

    def test_unplugged_rekordbox_tracks_belong_to_the_set(self):
        near, usb = OUTSIDE / "usb" / "a.mp3", OUTSIDE / "usb" / "b.mp3"
        near.parent.mkdir()
        self.addCleanup(shutil.rmtree, near.parent, True)
        for path in (near, usb):
            path.write_text("rekordbox")
        lib = {"tracks": {n: {"path": str(p)} for n, p in enumerate((near, usb))}, "counts": {}}

        def rb_zip(work, tick, cancelled):
            with zipfile.ZipFile(work / fb.REKORDBOX_ZIP, "w") as zf:
                zf.writestr("master.db", "x")
            return {"counts": {}}, lib
        (OUTSIDE / "rb-ordner").mkdir()
        self.addCleanup(shutil.rmtree, OUTSIDE / "rb-ordner", True)
        (OUTSIDE / "rb-ordner" / "master.db").write_text("x")
        self.cfg["external_rekordbox"] = "/Applications/rekordbox.app"
        with mock.patch.object(fb, "_rekordbox_zip", side_effect=rb_zip), \
                mock.patch.object(fb.rblibrary, "library_dir", return_value=OUTSIDE / "rb-ordner"), \
                mock.patch.object(fb.rblibrary, "app_version", return_value="7"):
            self.run_backup(rekordbox=True)
            usb.unlink()
            with mock.patch.object(fb, "_volume_of", side_effect=lambda p: "Gibt-es-nicht" if p == str(usb) else ""):
                manifest = self.run_backup(rekordbox=True)
        self.assertTrue(manifest["complete"], manifest["parts"])
        self.assertEqual(manifest["parts"]["music"]["dirs"][fb.EXTRA_DIR], [2, 18])
        folder = Path(manifest["folder"])
        self.assertEqual(fb.verify(folder)["problems"], [])
        next((folder.parent / "Files" / fb.EXTRA_DIR).rglob("b.mp3")).unlink()
        self.assertFalse(fb.verify(folder)["ok"])

    def test_one_broken_file_does_not_stop_the_rest(self):
        self.run_backup()
        for n in range(3):
            self.song(f"a/{n}.mp3", f"inhalt {n}, neu")
        real = shutil.copyfile

        def copyfile(src, dst):
            if str(src).endswith("a/0.mp3"):
                raise OSError(5, "Input/output error", str(src))
            return real(src, dst)
        with mock.patch.object(fb.shutil, "copyfile", side_effect=copyfile):
            music = self.run_backup()["parts"]["music"]
        self.assertEqual((music["ok"], music["copied"], len(music["failed"])), (False, 2, 1))
        self.assertEqual(self.copy(), {"a/0.mp3": "inhalt 0", "a/1.mp3": "inhalt 1, neu", "a/2.mp3": "inhalt 2, neu"})
        self.assertEqual(self.archive(), [])

    def test_vanished_target_stops_the_run(self):
        with mock.patch.object(fb, "_copy", side_effect=OSError(5, "weg")) as copy, \
                mock.patch.object(fb, "_target_alive", return_value=False):
            self.assertFalse(self.run_backup()["complete"])
        self.assertEqual(copy.call_count, 1)

    def test_verify_ignores_folders_of_other_sets(self):
        extra = fb.machine_dir(self.cfg, create=True) / "Files" / "_Rekordbox" / "Users"
        extra.mkdir(parents=True)
        (extra / "alt.mp3").write_text("aus einem frueheren Backup")
        folder = Path(self.run_backup()["folder"])
        self.assertTrue(fb.verify(folder)["ok"])
        (folder.parent / "Files/library/a/1.mp3").unlink()
        self.assertEqual([p["part"] for p in fb.verify(folder)["problems"]], ["music"])

    def test_long_multibyte_name(self):
        name = "\u97f3" * 83 + ".mp3"                    # 253 Bytes, 87 Zeichen
        self.song(name, "lang")
        manifest = self.run_backup()
        self.assertTrue(manifest["complete"], manifest["parts"]["music"])
        self.assertEqual(self.copy()[name], "lang")

    def test_nested_library_folders_are_copied_once(self):
        inner = LIBRARY / "a"
        self.cfg["library_paths"] = [str(inner), str(LIBRARY)]
        manifest = self.run_backup()
        self.assertEqual((manifest["parts"]["music"]["copied"], manifest["complete"]), (3, True))
        self.assertEqual({e["path"]: e["music_dir"] for e in manifest["library"]},
                         {str(LIBRARY): "library", str(inner): "library/a"})
        self.assertTrue(fb.verify(Path(manifest["folder"]))["ok"])
        self.assertEqual(self.run_backup()["parts"]["music"]["copied"], 0)

    def test_an_outer_folder_added_later_moves_the_copy(self):
        inner = LIBRARY / "a"
        for keep_inner in (True, False):               # innerer bleibt eingestellt oder faellt weg
            with self.subTest(keep_inner=keep_inner):
                shutil.rmtree(fb.machine_dir(self.cfg), ignore_errors=True)
                self.cfg["library_paths"] = [str(inner)]
                first = Path(self.run_backup()["folder"])
                self.assertEqual(json.loads((first / "manifest.json").read_text())["library"][0]["music_dir"], "a")
                self.cfg["library_paths"] = [str(LIBRARY), *([str(inner)] if keep_inner else [])]
                manifest = self.run_backup()
                self.assertEqual((manifest["parts"]["music"]["copied"], manifest["complete"]), (0, True))
                machine = first.parent
                self.assertEqual([p.name for p in (machine / "Files").iterdir()], ["library"])
                self.assertEqual(self.copy(), {f"a/{n}.mp3": f"inhalt {n}" for n in range(3)})
                # Aeltere Staende finden ihre Musik ueber den Index wieder.
                self.assertEqual(fb.load_music_index(machine)["roots"][str(inner)], "library/a")
                self.assertTrue(fb.verify(Path(manifest["folder"]))["ok"])
                self.assertEqual(self.run_backup()["parts"]["music"]["copied"], 0)

    def test_an_unreadable_file_leaves_the_rest_of_the_zip(self):
        logs = fb.audit_log.log_dir(self.cfg)
        logs.mkdir(parents=True, exist_ok=True)
        good, bad, torn = logs / "a-gut.txt", logs / "b-gesperrt.txt", logs / "c-kaputt.txt"
        for path in (good, bad, torn):
            path.write_text(path.name * 10)
            self.addCleanup(path.unlink, True)
        bad.chmod(0)
        self.addCleanup(bad.chmod, 0o600)
        real = open

        class Torn:                                    # Lesefehler mitten in der Datei
            def __init__(self): self.reads = 0
            def __enter__(self): return self
            def __exit__(self, *a): return False

            def read(self, _n):
                self.reads += 1
                if self.reads > 1:
                    raise OSError(5, "Input/output error")
                return b"halb"
        with mock.patch.object(fb, "open", lambda p, *a, **k: Torn() if Path(p) == torn else real(p, *a, **k),
                               create=True):
            manifest = self.run_backup()
        part = manifest["parts"]["tracktab"]
        self.assertEqual((part["ok"], part["code"], manifest["complete"]), (False, "files", False))
        self.assertEqual({Path(f["path"]).name for f in part["failed"]}, {bad.name, torn.name})
        with zipfile.ZipFile(Path(manifest["folder"]) / "TrackTab.zip") as zf:
            self.assertIsNone(zf.testzip())
            names = zf.namelist()
        self.assertIn("quality.db", names)
        self.assertIn("logs/a-gut.txt", names)
        self.assertFalse([n for n in names if n.endswith((bad.name, torn.name))])

    def test_a_damaged_state_file_keeps_the_folder(self):
        first = Path(self.run_backup()["folder"])
        own = fb.load_state(self.cfg)["machine_id"]
        fb._state_path(self.cfg).write_text('{"machine_id": "abgeschn')
        self.assertEqual(fb.load_state(self.cfg)["machine_id"], own)
        manifest = self.run_backup()
        self.assertEqual(Path(manifest["folder"]).parent, first.parent)
        self.assertEqual(manifest["parts"]["music"]["copied"], 0)
        self.assertEqual(json.loads(fb._state_path(self.cfg).read_text())["machine_id"], own)

    def test_a_second_browser_does_not_replace_the_main_one(self):
        self.addCleanup(fb.browser_path(self.cfg).unlink, True)
        fb.browser_path(self.cfg).unlink(missing_ok=True)
        self.assertEqual(fb.browser_items(self.cfg), {})
        fb.remember_browser(self.cfg, "app", {"filter": "viel Inhalt", "theme": "dark"})
        fb.remember_browser(self.cfg, "safari", {"theme": "light"})          # einmal kurz, danach
        self.assertEqual(fb.browser_items(self.cfg)["theme"], "dark")
        # Wer inzwischen an mehr Tagen im anderen arbeitet, bekommt dessen Stand.
        for day in (1, 2):
            with mock.patch.object(fb.time, "strftime", return_value=time.strftime(
                    "%Y-%m-%d", time.localtime(time.time() - day * 86400))):
                fb.remember_browser(self.cfg, "safari", {"theme": "light"})
        self.assertEqual(fb.browser_items(self.cfg)["theme"], "light")

    def test_linked_folder_inside_another_is_copied_itself(self):
        real = OUTSIDE / "woanders"
        real.mkdir(exist_ok=True)
        self.addCleanup(shutil.rmtree, real, True)
        (real / "x.mp3").write_text("x")
        link = LIBRARY / "link"
        link.symlink_to(real)
        self.addCleanup(link.unlink)
        self.cfg["library_paths"] = [str(LIBRARY), str(link)]
        self.assertEqual(self.run_backup()["parts"]["music"]["copied"], 4)

    def test_names_that_differ_only_in_case(self):
        """Kann nur auf einem Volume vorkommen, das Gross/Klein unterscheidet: hier nachgestellt."""
        (LIBRARY / "b").mkdir()
        self.song("b/Intro.mp3", "gross")
        other = OUTSIDE / "intro.mp3"
        other.write_text("klein")
        real = fb._walk

        class Twin(type(other)):
            def relative_to(self, *_a):
                return Path("b/intro.mp3")

        def walk(base, errors=None):
            yield from real(base, errors)
            if Path(base) == LIBRARY:
                yield Twin(other)
        with mock.patch.object(fb, "_walk", side_effect=walk):
            first, second = self.run_backup(), self.run_backup()
        self.assertEqual((first["parts"]["music"]["copied"], second["parts"]["music"]["copied"]), (5, 0))
        self.assertEqual((self.copy()["b/Intro.mp3"], self.copy()["b/intro (2).mp3"]), ("gross", "klein"))

    def test_missing_library_folder_is_not_an_empty_one(self):
        self.run_backup()
        self.cfg["library_paths"] = [str(LIBRARY), str(BASE / "abgezogen")]
        self.assertEqual(self.run_backup()["parts"]["music"]["code"], "source_missing")

    def test_archive_expires(self):
        self.run_backup()
        machine = fb.machine_dir(self.cfg)
        for day in ("2020-01-01", time.strftime("%Y-%m-%d"), "eigenes"):
            (machine / "Files-Archive" / day).mkdir(parents=True)
        fb._prune_archive(machine)
        self.assertEqual({p.name for p in (machine / "Files-Archive").iterdir()},
                         {time.strftime("%Y-%m-%d"), "eigenes"})

    # ── Ziel ──────────────────────────────────────────────────────────────
    def state(self, folder):
        return fb.target_status({**self.cfg, "fullbackup_folder": str(folder)})["state"]

    def test_target(self):
        self.assertEqual(self.state(""), "unset")
        self.assertEqual(self.state(TARGET), "ok")
        self.assertEqual(self.state("/Volumes/Gibt Es Nicht/Backup"), "missing")
        self.assertFalse(Path("/Volumes/Gibt Es Nicht").exists())
        self.assertEqual(self.state(BASE / "library"), "in_library")
        with self.assertRaises(fb.BackupError):
            fb.check_folder(self.cfg, str(LIBRARY.parent))   # enthaelt den Musikordner

    def test_unplugged_disk_creates_nothing(self):
        self.cfg["fullbackup_folder"] = str(OUTSIDE / "weg")
        with self.assertRaises(fb.BackupError) as caught:
            self.run_backup()
        self.assertEqual(caught.exception.code, "missing")
        self.assertFalse((OUTSIDE / "weg").exists())

    def test_other_disk_with_the_same_name(self):
        fb.update_state(self.cfg, volume={"folder": str(TARGET), "uuid": "ALT"})
        with mock.patch.object(fb, "volume_info", return_value={"uuid": "NEU", "name": "X", "fs": "apfs"}):
            self.assertEqual(self.state(TARGET), "wrong_volume")

    def test_swapped_disk_with_the_same_device_number(self):
        self.cfg["library_paths"] = []
        with mock.patch.object(fb, "volume_info", return_value={"uuid": "A", "name": "P", "fs": "apfs"}):
            fb.remember_folder(self.cfg, str(TARGET))
            fb._require_target(self.cfg)
        with mock.patch.object(fb, "volume_info", return_value={"uuid": "B", "name": "P", "fs": "apfs"}), \
                self.assertRaises(fb.BackupError) as caught:
            fb._require_target(self.cfg)
        self.assertEqual(caught.exception.code, "wrong_volume")

    def test_read_only_target(self):
        os.chmod(TARGET, 0o555)
        self.addCleanup(os.chmod, TARGET, 0o755)
        self.assertEqual(self.state(TARGET), "denied")

    def test_no_space(self):
        with mock.patch.object(fb.shutil, "disk_usage", return_value=mock.Mock(free=1000)):
            with self.assertRaises(fb.BackupError) as caught:
                self.run_backup()
        self.assertEqual(caught.exception.code, "space")

    def test_new_mac_with_the_same_name_gets_its_own_folder(self):
        old = Path(self.run_backup()["folder"]).parent
        fb._state_path(self.cfg).unlink()
        new = Path(self.run_backup()["folder"]).parent
        self.assertNotEqual(old, new)
        self.assertEqual(len(fb.list_sets(old)), 1)

    # ── Zeitplan ──────────────────────────────────────────────────────────
    def test_next_due(self):
        def day(text):
            return time.mktime(time.strptime(text, "%Y-%m-%d %H:%M"))
        self.assertIsNone(fb.next_due("off", None))
        self.assertEqual(fb.next_due("daily", None), 0.0)
        self.assertEqual(fb.next_due("daily", day("2026-12-31 23:50")), day("2027-01-01 00:00"))
        self.assertEqual(fb.next_due("weekly", day("2026-12-26 09:00")), day("2027-01-02 00:00"))
        self.assertEqual(fb.next_due("monthly", day("2027-01-31 09:00")), day("2027-02-28 00:00"))
        self.assertEqual(fb.next_due("biweekly", day("2026-12-26 09:00")), day("2027-01-09 00:00"))
        self.assertEqual(fb.next_due("daily", day("2026-12-28 21:00"), at="20:30"), day("2026-12-29 20:30"))
        # Spaete Uhrzeit: fertig erst nach Mitternacht zaehlt zum Vorabend, am Morgen danach nicht mehr.
        for done, at, want in (("2026-12-29 00:20", "23:00", "2026-12-29 23:00"),
                               ("2026-12-29 02:30", "22:00", "2026-12-29 22:00"),
                               ("2026-12-29 09:00", "23:00", "2026-12-30 23:00"),
                               ("2026-12-29 02:30", "02:00", "2026-12-30 02:00"),
                               ("2026-12-29 00:20", "", "2026-12-30 00:00")):
            self.assertEqual(fb.next_due("daily", day(done), at=at), day(want), (done, at))
        self.assertEqual(fb.next_due("weekly", day("2026-12-29 00:20"), at="23:00"), day("2027-01-04 23:00"))
        self.assertEqual(fb.next_due("monthly", day("2027-01-01 00:20"), at="23:00"), day("2027-01-31 23:00"))
        self.assertEqual(fb.next_due("weekly", day("2026-12-28 00:20"), 6, "23:00"), day("2027-01-03 23:00"))
        # Sonntags ab 20 Uhr: puenktlich, am Dienstag nachgeholt, am Samstag von Hand vorgezogen.
        for done, weekly, biweekly in (("2026-12-27 20:05", "2027-01-03", "2027-01-10"),
                                       ("2026-12-29 09:00", "2027-01-03", "2027-01-10"),
                                       ("2027-01-02 09:00", "2027-01-03", "2027-01-10")):
            self.assertEqual(fb.next_due("weekly", day(done), 6, "20:00"), day(weekly + " 20:00"))
            self.assertEqual(fb.next_due("biweekly", day(done), 6, "20:00"), day(biweekly + " 20:00"))
        # Sommerzeit: 20 Uhr bleibt 20 Uhr.
        self.assertEqual(fb.next_due("daily", day("2027-03-27 20:00"), at="20:00"), day("2027-03-28 20:00"))

    def with_plans(self, *plans):
        """cfg mit Plaenen: (id, Ordner, weitere Werte)."""
        return {**self.cfg, "fullbackup_plans": [
            {"id": i, "name": i.upper(), "folder": str(folder), "interval": "daily", "music": True, **more}
            for i, folder, more in plans]}

    def second_disk(self):
        other = OUTSIDE / "platte-b"
        other.mkdir(exist_ok=True)
        self.addCleanup(shutil.rmtree, other, True)
        return other

    def test_scheduler_waits_for_the_disk_without_blocking_other_plans(self):
        started = []

        def start(cfg, scheduled):
            started.append(cfg["fullbackup_plan"])
            return True
        plan = fb.Scheduler()
        plan.ASK_S = 0                                              # hier geht es nicht um die Nachfrage

        def tick(cfg, blocked):
            return plan.tick(cfg, blocked) or plan.tick(cfg, blocked)
        away, here = ("a", OUTSIDE / "weg", {}), ("b", TARGET, {})
        with mock.patch.object(fb, "start_backup", side_effect=start):
            self.assertFalse(tick(self.with_plans(away), lambda: False))
            cfg = self.with_plans(away, here, ("c", TARGET, {"interval": "off"}))
            self.assertFalse(tick(cfg, lambda: True))      # Scan laeuft
            self.assertTrue(tick(cfg, lambda: False))
            fb.update_state(fb.plan_cfg(cfg, "b"), last_ok=time.time())
            self.assertFalse(tick(cfg, lambda: False))     # "a" fehlt, "c" nur von Hand
        self.assertEqual(started, ["b"])

    # ── Nachfrage vor dem Start ───────────────────────────────────────────
    def asking(self, **plan):
        """(Zeitplan, tick(), Liste der gestarteten Plaene, cfg des Plans)."""
        cfg = self.with_plans(("a", TARGET, plan))
        started, plan = [], fb.Scheduler()
        patch = mock.patch.object(fb, "start_backup", side_effect=lambda c, scheduled: started.append(1) or True)
        patch.start()
        self.addCleanup(patch.stop)
        return plan, lambda blocked=False: plan.tick(cfg, lambda: blocked), started, fb.plan_cfg(cfg, "a")

    def test_a_due_backup_asks_first_and_starts_without_an_answer(self):
        plan, tick, started, _cfg = self.asking()
        self.assertFalse(tick())
        ask = plan.ask()
        self.assertEqual((ask["plan"], ask["name"], ask["last_ok"], ask["interrupted"]), ("a", "A", None, False))
        self.assertTrue(0 < ask["seconds"] <= plan.ASK_S)
        self.assertFalse(tick())
        self.assertEqual(started, [])
        tick(blocked=True)                                          # Scan kam dazwischen: danach neu fragen
        self.assertIsNone(plan.ask())
        tick()
        plan._ask["until"] = time.monotonic()
        self.assertTrue(tick())
        self.assertEqual((started, plan.ask()), ([1], None))

    def test_answers_move_the_date_and_survive_a_restart(self):
        plan, tick, started, cfg = self.asking(interval="weekly", weekday=6, time="20:00")
        now = time.time()
        for action, want in (("60", now + 3600), ("180", now + 3 * 3600),
                             ("tomorrow", fb.next_due("daily", now, at="20:00")),
                             ("skip", fb.next_due("weekly", now, 6, "20:00"))):
            fb.update_state(cfg, retry_at=0)
            tick()
            self.assertAlmostEqual(plan.answer(cfg, action), want, delta=5)
            self.assertAlmostEqual(fb.plan_status(cfg)["next_due"], want, delta=5)
            self.assertFalse(fb.plan_status(cfg)["due"])
            self.assertFalse(tick())
            self.assertFalse(fb.Scheduler().tick(self.with_plans(("a", TARGET, {})), lambda: False))   # Neustart
            self.assertIsNone(plan.ask())
        with self.assertRaises(fb.BackupError) as caught:           # zweites Fenster
            plan.answer(cfg, "60")
        self.assertEqual(caught.exception.code, "ask_gone")
        fb.update_state(cfg, retry_at=0)
        tick()
        with self.assertRaises(fb.BackupError):
            plan.answer(cfg, "5")
        self.assertTrue(plan.ask())                                 # Unsinn beantwortet nichts
        self.assertIsNone(plan.answer(cfg, "now"))
        self.assertEqual(started, [])                               # startet der Endpunkt

    # ── Abgerissener Lauf ─────────────────────────────────────────────────
    def test_a_crash_is_noticed_and_the_music_goes_on_where_it_stopped(self):
        cfg = self.with_plans(("a", TARGET, {}))
        plan = fb.plan_cfg(cfg, "a")
        real, copies = fb._copy, []

        class Crash(BaseException):
            pass

        def copy(src, dst):
            if len(copies) == 2:
                raise Crash
            copies.append(src)
            return real(src, dst)
        update = fb.update_state

        def dead(cfg, **values):                                    # nach dem Absturz schreibt niemand mehr
            return {} if values.get("running", 1) is None else update(cfg, **values)
        with mock.patch.object(fb, "_copy", side_effect=copy), mock.patch.object(fb, "update_state", side_effect=dead), \
                self.assertRaises(Crash):
            fb.run(plan, OPTS)
        self.assertIsNone(fb.load_state(plan).get("last_ok"))
        with fb._run_lock(plan):                                    # laeuft noch im Terminal: nichts melden
            fb.note_interrupted(cfg)
        self.assertIsNone(fb.load_state(plan).get("last_error"))
        fb.note_interrupted(cfg)
        self.assertEqual(fb.load_state(plan)["last_error"]["code"], "interrupted")
        self.assertEqual([e["result"] for e in fb.load_state(plan)["history"]], ["interrupted"])
        self.assertTrue(fb.plan_status(plan)["due"])
        manifest = fb.run(plan, OPTS)
        self.assertEqual((manifest["complete"], manifest["parts"]["music"]["copied"]), (True, 1))
        state = fb.load_state(plan)
        self.assertEqual((state["last_error"], state["running"]), (None, None))
        self.assertGreaterEqual(state["last_secs"], 0)

    # ── Nur Neues kopieren ────────────────────────────────────────────────
    def forget_times(self):
        """Ein Laufwerk, das die Zeit der Dateien nicht behaelt."""
        for path in fb.music_dir(fb.machine_dir(self.cfg)).rglob("*.mp3"):
            os.utime(path, (1e9, 1e9))

    def music(self, **opts):
        part = self.run_backup(**opts)["parts"]["music"]
        return part["copied"], part["kept"]

    def test_a_drive_that_loses_file_times_does_not_copy_everything_again(self):
        self.assertEqual(self.music(), (3, 0))
        self.forget_times()
        self.song("a/1.mp3", "INHALT 1")                            # gleich gross, anderer Inhalt
        self.assertEqual(self.music(), (1, 2))
        self.assertEqual(self.copy()["a/1.mp3"], "INHALT 1")
        self.assertEqual(self.archive(), [])
        self.forget_times()
        self.assertEqual(self.music(), (0, 3))

    def test_an_older_backup_without_the_ledger_is_taken_over(self):
        for proof in (True, False):                                 # ctime zaehlt, sonst der Inhalt
            with self.subTest(proof=proof):
                self.run_backup()
                (fb.machine_dir(self.cfg) / fb.LEDGER).unlink()
                self.forget_times()
                time.sleep(0.01)
                self.song("a/2.mp3", "ANDERS 2")
                with mock.patch.object(fb._Proof, "holds", return_value=False) if not proof else \
                        mock.patch.object(fb, "_same_content", return_value=None):
                    self.assertEqual(self.music(), (1, 2))
                self.assertEqual(self.copy()["a/2.mp3"], "ANDERS 2")
                self.song("a/2.mp3", "inhalt 2")

    def test_ctime_reveals_a_changed_file_with_an_old_date(self):
        self.run_backup()
        (fb.machine_dir(self.cfg) / fb.LEDGER).unlink()
        self.forget_times()
        path = self.song("a/0.mp3", "ANDERS 0")
        os.utime(path, (5e8, 5e8))
        self.assertEqual(self.music(), (1, 2))
        self.assertEqual(self.copy()["a/0.mp3"], "ANDERS 0")

    def test_cancelling_keeps_what_was_already_copied(self):
        real, copies = fb._copy, []
        with mock.patch.object(fb, "_copy", side_effect=lambda *a: copies.append(a) or real(*a)):
            fb.run(self.cfg, OPTS, None, lambda: len(copies) >= 2)
        self.forget_times()
        self.assertEqual(self.music(), (1, 2))

    def test_an_unreadable_copy_is_never_copied_again(self):
        self.run_backup()
        folder = fb.machine_dir(self.cfg) / "Files" / "library" / "a"
        for locked in (folder, folder.parents[1]):
            locked.chmod(0)
            self.addCleanup(locked.chmod, 0o755)
            with mock.patch.object(fb, "_copy") as copy:
                part = self.run_backup()["parts"]["music"]
            locked.chmod(0o755)
            self.assertFalse(part["ok"])
            self.assertEqual(copy.call_count, 0)
        self.assertEqual((self.music(), self.archive()), ((0, 3), []))

    def test_a_shortened_listing_is_not_believed(self):
        """Ein Netzlaufwerk zeigt nicht alle Dateien, meldet aber keinen Fehler."""
        self.run_backup()
        real = fb._listing

        def short(base, copy=False, errors=None):
            return {} if copy else real(base, copy, errors)
        for ledger in (True, False):
            self.forget_times()
            if not ledger:
                (fb.machine_dir(self.cfg) / fb.LEDGER).unlink()
            with mock.patch.object(fb, "_listing", side_effect=short):
                self.assertEqual(self.music(), (0, 3))

    def test_a_name_the_target_rejects_does_not_stop_the_rest(self):
        self.run_backup()
        self.song("a/lang.mp3", "zu lang")
        self.song("a/neu.mp3", "neu")
        real = os.stat

        def stat(path, *args, **kw):
            if str(path).endswith("Files/library/a/lang.mp3"):
                raise OSError(errno.ENAMETOOLONG, "File name too long", str(path))
            return real(path, *args, **kw)
        with mock.patch.object(fb.os, "stat", side_effect=stat):
            music = self.run_backup()["parts"]["music"]
            self.assertEqual((music["ok"], music["copied"], len(music["failed"])), (False, 1, 1))
            self.assertEqual(self.copy()["a/neu.mp3"], "neu")
            with mock.patch.object(fb, "_target_alive", return_value=False):
                self.assertNotIn("failed", self.run_backup()["parts"]["music"])

    def test_a_failed_overwrite_keeps_the_previous_copy(self):
        self.run_backup()
        self.song("a/0.mp3", "neue laengere Fassung")
        with mock.patch.object(fb.os, "utime", side_effect=OSError(5, "Input/output error")):
            self.assertFalse(self.run_backup()["parts"]["music"]["ok"])
        self.assertEqual(self.copy()["a/0.mp3"], "inhalt 0")

    def test_a_damaged_ledger_only_costs_a_comparison(self):
        self.run_backup()
        for text in ("{kaputt", '{"files": [1]}', '{"files": {"library/a/0.mp3": null}}'):
            (fb.machine_dir(self.cfg) / fb.LEDGER).write_text(text)
            self.forget_times()
            self.assertEqual(self.music(), (0, 3))

    def test_a_backup_with_the_old_names_is_renamed_not_copied(self):
        first = Path(self.run_backup()["folder"])
        machine = first.parent
        (machine / "Files-Archive" / "eigenes").mkdir(parents=True)
        (machine / fb.LEDGER).unlink()
        for new, old in fb._OLD_NAMES.items():
            (machine / new).rename(machine / old)
        self.assertTrue(fb.verify(first)["ok"])                     # lesbar auch vor dem Umbenennen
        self.assertEqual(fb.music_dir(machine), machine / "Musik")
        self.assertEqual(fb.load_music_index(machine)["roots"], {str(LIBRARY): "library"})
        self.forget_times()
        self.assertEqual(self.music(), (0, 3))
        names = {p.name for p in machine.iterdir()}
        self.assertFalse(names & set(fb._OLD_NAMES.values()))
        self.assertLessEqual({"Files", "Files-Archive", "music.json", "copied.json", "README.txt"}, names)
        self.assertTrue((machine / "Files-Archive" / "eigenes").is_dir())

    # ── Verlauf ───────────────────────────────────────────────────────────
    def test_history_keeps_every_outcome(self):
        cfg = self.with_plans(("a", TARGET, {}))
        plan = fb.plan_cfg(cfg, "a")
        fb.run(plan, OPTS)
        with self.assertRaises(fb.Cancelled):
            fb.run(plan, OPTS, None, lambda: True)                  # vor dem ersten Stand
        with mock.patch.object(fb, "_sync_music", side_effect=fb.Cancelled()):
            fb.run(plan, OPTS)
        with mock.patch.object(fb, "_sync_music", side_effect=OSError(5, "kaputt")):
            fb.run(plan, OPTS)
        for _ in range(3):                                          # stuendlich derselbe Grund
            with mock.patch.object(fb, "_require_target", side_effect=fb.BackupError("space", "voll")), \
                    self.assertRaises(fb.BackupError):
                fb.run(plan, OPTS)
        history = fb.plan_status(plan)["history"]
        self.assertEqual([e["result"] for e in history], ["failed", "partial", "cancelled", "cancelled", "complete"])
        self.assertEqual((history[0]["code"], history[0]["times"]), ("space", 3))
        self.assertEqual((history[-1]["copied"], history[-1]["kept"]), (3, 0))
        for _ in range(fb._HISTORY_MAX + 2):
            fb.update_state(plan, history=fb._with_entry(plan, {"ts": 1, "result": "complete"}))
        self.assertEqual(len(fb.load_state(plan)["history"]), fb._HISTORY_MAX)
        json.dumps(history)

    def test_an_error_stays_until_it_is_confirmed(self):
        plan = fb.plan_cfg(self.with_plans(("a", TARGET, {})), "a")
        fb.acknowledge(plan)                                        # nichts zu bestaetigen
        fb.update_state(plan, last_error={"code": "space", "message": "voll", "ts": 1})
        fb.acknowledge(plan)
        self.assertEqual(fb.plan_status(plan)["last_error"], {"code": "space", "message": "voll", "ts": 1, "seen": True})

    def test_a_confirmed_error_does_not_come_back_every_hour(self):
        def attempt(error, scheduled=True, by_user=False):
            job = fb.Job()
            with mock.patch.object(fb, "run", side_effect=error):
                job.start("backup", lambda p, c: fb.run(self.cfg, OPTS, p, c), self.cfg, scheduled, by_user=by_user)
                job._thread.join(30)
            json.dumps(job.snapshot())
            return job.state["noted"], bool(fb.load_state(self.cfg)["last_error"].get("seen"))

        missing = lambda n: fb.BackupError("mass_missing", f"Es fehlen {n} Dateien", missing=n)
        self.assertEqual([attempt(missing(5)), attempt(missing(5))], [("new", False)] * 2)   # noch nicht bestaetigt
        fb.acknowledge(self.cfg)
        self.assertEqual([attempt(missing(5)), attempt(missing(6))], [("known", True)] * 2)
        # Selbst gestartet, ueber den Knopf oder "jetzt" in der Nachfrage: immer melden.
        for how in ({"scheduled": False}, {"by_user": True}):
            self.assertEqual(attempt(missing(6), **how), ("new", False))
            fb.acknowledge(self.cfg)
        self.assertEqual(attempt(fb.BackupError("space", "voll")), ("new", False))           # anderes Problem
        # Sammelkennung: gleicher Text = gleiches Problem.
        self.assertEqual(attempt(ValueError("eins")), ("new", False))
        fb.acknowledge(self.cfg)
        self.assertEqual([attempt(ValueError("eins")), attempt(ValueError("zwei"))], [("known", True), ("new", False)])

    def test_another_failed_part_is_a_new_error(self):
        old = {"code": "space", "codes": ["space"], "message": "", "seen": True}
        self.assertTrue(fb._acknowledged(old, {"code": "space", "codes": ["space"], "message": ""}))
        self.assertFalse(fb._acknowledged(old, {"code": "space", "codes": ["space", "music"], "message": ""}))
        self.assertTrue(fb._acknowledged({"code": "space", "seen": True}, {"code": "space", "codes": ["space"]}))
        self.assertFalse(fb._acknowledged({**old, "seen": False}, old))

    # ── Restzeit ──────────────────────────────────────────────────────────
    def test_time_left_follows_the_recent_speed(self):
        pace = fb._Pace("music", 0, 0.0)
        self.assertIsNone(pace.rest(1000, 20.0))                    # noch nichts kopiert
        pace.add(50, 5.0)
        self.assertIsNone(pace.rest(1000, 9.0))                     # zu frueh
        self.assertEqual(pace.rest(1050, 10.0), 200)
        for n in range(6, 200):                                     # danach zehnmal so schnell
            pace.add(50 + (n - 5) * 100, float(n))
        self.assertAlmostEqual(pace.rest(29450, 199.0), 100, delta=2)
        self.assertGreater(pace.rest(29450, 260.0), 150)            # haengt: Restzeit waechst
        self.assertEqual(pace.rest(10, 200.0), 0)

    def test_job_reports_files_and_time_left_only_for_music(self):
        job, seen = fb.Job(), []

        def work(progress, _cancelled):
            progress("tracktab", 5, 10)
            seen.append(job.snapshot())
            progress("music", 0, 100, (0, 4))
            job._pace.begin -= 20
            job._pace.marks[0] = (job._pace.marks[0][0] - 20, 0)
            progress("music", 50, 100, (2, 4))
            seen.append(job.snapshot())
            progress("verify", 0, 0)
            seen.append(job.snapshot())
        job.start("verify", work, self.cfg)
        job._thread.join(10)
        self.assertEqual([(s["files"], s["rest"]) for s in seen], [(None, None), ((2, 4), 20), (None, None)])
        json.dumps(seen)

    # ── Plaene ────────────────────────────────────────────────────────────
    def test_plans_keep_their_own_state(self):
        cfg = self.with_plans(("a", TARGET, {"keep": 1}), ("b", self.second_disk(), {"music": False}))
        one, two = fb.plan_cfg(cfg, "a"), fb.plan_cfg(cfg, "b")
        for _ in range(2):
            first = fb.run(one, fb.options(one))
        a, b = fb.status(cfg)["plans"]
        self.assertEqual((a["due"], len(a["sets"]), b["due"], b["last_ok"], b["sets"]), (False, 1, True, None, []))
        second = fb.run(two, fb.options(two))
        self.assertEqual((sorted(first["parts"]), sorted(second["parts"])), (["music", "tracktab"], ["tracktab"]))
        fb.update_state(two, last_error={"code": "space"})
        self.assertIsNone(fb.load_state(one)["last_error"])
        self.assertEqual(fb.load_state(one)["machine_id"], fb.load_state(two)["machine_id"])
        fb.forget_plan(cfg, "b")
        self.assertNotIn("last_ok", fb.load_state(two))
        self.assertEqual(len(fb.list_sets(fb.machine_dir(two))), 1)     # Backups bleiben
        with self.assertRaises(fb.BackupError) as caught:
            fb.plan_cfg(cfg, "x")
        self.assertEqual(caught.exception.code, "no_plan")

    def test_one_folder_belongs_to_one_plan(self):
        cfg = self.with_plans(("a", TARGET, {}))
        fb.run(fb.plan_cfg(cfg, "a"), OPTS)
        inside = str(fb.machine_dir(self.cfg) / "Files")
        for folder, plan, once, code in ((TARGET, "b", False, "plan_folder"), (inside, "a", False, "in_backup"),
                                         (inside, None, True, "in_backup"), (LIBRARY, None, True, "in_library")):
            with self.assertRaises(fb.BackupError) as caught:
                fb.check_new_folder(cfg, str(folder), plan, once)
            self.assertEqual(caught.exception.code, code)
        fb.check_new_folder(cfg, str(TARGET), "a")
        fb.check_new_folder(cfg, str(TARGET), once=True)
        fb.check_new_folder(cfg, str(self.second_disk()), "b")

    def test_two_disks_with_the_same_name_take_turns(self):
        cfg = self.with_plans(("a", TARGET, {}), ("b", TARGET, {}))
        disk = {"name": "P", "fs": "apfs"}
        fb.update_state(fb.plan_cfg(cfg, "a"), volume={"folder": str(TARGET), "uuid": "A"})
        with mock.patch.object(fb, "volume_info", return_value={**disk, "uuid": "B"}):
            fb.check_new_folder(self.with_plans(("a", TARGET, {})), str(TARGET), "b")
            fb.remember_folder(fb.plan_cfg(cfg, "b"), str(TARGET))
            self.assertEqual([p["target"]["state"] for p in fb.status(cfg)["plans"]], ["missing", "ok"])
        with mock.patch.object(fb, "volume_info", return_value={**disk, "uuid": "A"}), \
                self.assertRaises(fb.BackupError):
            fb.check_new_folder(self.with_plans(("a", TARGET, {})), str(TARGET), "b")

    def test_former_single_folder_becomes_the_first_plan(self):
        cfg = {"fullbackup_plans": [], "fullbackup_folder": "/Volumes/Alt/Backup", "fullbackup_interval": "weekly",
               "fullbackup_keep": 5, "fullbackup_music": True, "fullbackup_rekordbox": False}
        config._migrate_backup_plan(cfg)
        self.assertEqual(fb.plans(cfg), [{
            "id": "bp_1", "name": "Alt", "folder": "/Volumes/Alt/Backup", "interval": "weekly", "keep": 5,
            "weekday": -1, "time": "", "rekordbox": False, "music": True, "training": False}])
        self.assertEqual(list(cfg), ["fullbackup_plans"])
        fb._state_path(self.cfg).write_text(json.dumps({"machine_id": "m", "last_ok": 5.0, "retry_at": 0}))
        state = fb.load_state(fb.plan_cfg({**self.cfg, **cfg}, "bp_1"))
        self.assertEqual((state["machine_id"], state["last_ok"]), ("m", 5.0))
        fb.update_state({**self.cfg, "fullbackup_plan": "neu"}, last_ok=9.0)
        self.assertEqual(fb.load_state(fb.plan_cfg({**self.cfg, **cfg}, "bp_1"))["last_ok"], 5.0)

    # ── Einmaliges Backup ─────────────────────────────────────────────────
    def once(self, cfg, **kw):
        return fb.run_once(cfg, str(TARGET), OPTS, **kw)

    def names(self):
        return sorted(p.name for p in TARGET.iterdir() if p.name != "TrackTab-Backup")

    def test_one_time_backup_touches_no_plan(self):
        cfg = self.with_plans(("a", TARGET, {"keep": 1}))
        plan = fb.plan_cfg(cfg, "a")
        fb.run(plan, OPTS)
        before = (fb._read_state(cfg), fb.list_sets(fb.machine_dir(plan)), self.copy())
        self.song("a/0.mp3", "danach geaendert")
        first, second = self.once(cfg), self.once(cfg)
        self.assertEqual((fb._read_state(cfg), fb.list_sets(fb.machine_dir(plan)), self.copy()), before)
        self.assertEqual(len(self.names()), 2)                     # immer neu, nie aktualisiert
        self.assertTrue(all(n.startswith(fb.ONCE_NAME) and "(" not in n for n in self.names()))
        for manifest in (first, second):
            self.assertTrue(manifest["complete"])
            self.assertEqual(manifest["parts"]["music"]["copied"], 3)
            self.assertTrue(fb.verify(Path(manifest["folder"]))["ok"])
        self.assertEqual((Path(first["folder"]).parent / "Files/library/a/0.mp3").read_text(), "danach geaendert")

    def test_one_time_backup_that_fails(self):
        with self.assertRaises(fb.Cancelled):
            self.once(self.cfg, cancelled=lambda: True)
        with mock.patch.object(fb, "_sync_music", side_effect=fb.Cancelled()), self.assertRaises(fb.Cancelled):
            self.once(self.cfg)
        with mock.patch.object(fb, "_music_size", return_value=10 ** 18), self.assertRaises(fb.BackupError) as caught:
            self.once(self.cfg)
        self.assertEqual((caught.exception.code, self.names()), ("space", []))
        with mock.patch.object(fb, "_sync_music", side_effect=OSError(5, "kaputt")):
            manifest = self.once(self.cfg)
        self.assertFalse(manifest["complete"])
        self.assertTrue(Path(manifest["folder"]).is_dir())
        self.assertEqual([n.endswith("(incomplete)") for n in self.names()], [True])

    def test_leftover_of_a_one_time_backup_is_removed_only_if_ours(self):
        mine, other = (TARGET / f"{fb.ONCE_NAME} 2020-01-0{n} 1200{fb._UNFINISHED}" for n in (1, 2))
        for folder in (mine, other):
            folder.mkdir()
        fb._mark_owner(self.cfg, mine)
        (other / fb.OWNER).write_text('{"id": "anderer Mac"}')
        self.once(self.cfg)
        self.assertEqual((mine.exists(), other.exists()), (False, True))

    def test_one_time_backup_as_a_job(self):
        cfg = self.with_plans(("a", TARGET, {}))
        job = fb.Job()
        with mock.patch.object(fb, "JOB", job):
            self.assertEqual(fb.once_options(cfg), {"rekordbox": True, "music": True, "training": False})
            self.assertTrue(fb.start_once(cfg, str(TARGET), {"music": False}))
            job._thread.join(30)
        self.assertEqual((job.state["kind"], job.state["plan"], job.state["error"]), ("once", "", None))
        self.assertEqual(fb.once_options(cfg), {"rekordbox": False, "music": False, "training": False})
        self.assertIsNone(fb.status(cfg)["plans"][0]["last_ok"])

    def test_deleting_a_set_by_hand(self):
        self.cfg["fullbackup_keep"] = 5
        first, second = (Path(self.run_backup()["folder"]) for _ in range(2))
        songs = self.copy()
        fb.update_state(self.cfg, last_ok=time.time(), last_name=second.name, last_error=None)
        fb.delete_set(self.cfg, second.name)
        self.assertFalse(second.exists())
        self.assertEqual(self.copy(), songs)                       # Musikkopie gehoert allen
        state = fb.load_state(self.cfg)
        self.assertEqual(state["last_name"], first.name)
        (first / "notiz.txt").write_text("meins")
        fb.delete_set(self.cfg, first.name)
        self.assertEqual([p.name for p in first.iterdir()], ["notiz.txt"])
        state = fb.load_state(self.cfg)
        self.assertIsNone(state["last_ok"])
        self.assertEqual(state["retry_at"], fb.next_due("daily", time.time()))
        for name in (first.name, "../" + fb.machine_dir(self.cfg).name, "Files", ""):
            with self.assertRaises(fb.BackupError) as caught:
                fb.delete_set(self.cfg, name)
            self.assertEqual(caught.exception.code, "no_set")

    def test_a_new_folder_starts_its_own_schedule(self):
        first = self.run_backup()["name"]
        other = OUTSIDE / "platte-b"
        other.mkdir()
        self.addCleanup(shutil.rmtree, other, True)
        cfg = {**self.cfg, "fullbackup_folder": str(other), "fullbackup_interval": "monthly"}
        fb.remember_folder(cfg, str(other))
        status = fb.plan_status(cfg)
        self.assertEqual((status["last_ok"], status["due"]), (None, True))
        fb.remember_folder(self.cfg, str(TARGET))                  # zurueck zur ersten Platte
        self.assertEqual(fb.load_state(self.cfg)["last_name"], first)
        self.assertFalse(fb.plan_status({**self.cfg, "fullbackup_interval": "monthly"})["due"])

    def test_backup_from_the_terminal_counts(self):
        manifest = self.run_backup()                               # wie cli._full_backup(), ohne Job
        state = fb.load_state(self.cfg)
        self.assertTrue(state["last_ok"])
        self.assertEqual(state["last_name"], manifest["name"])
        self.assertFalse(fb.plan_status({**self.cfg, "fullbackup_interval": "daily"})["due"])

    def test_job_remembers_the_outcome(self):
        job = fb.Job()
        job.start("backup", lambda p, c: fb.run(self.cfg, OPTS, p, c), self.cfg)
        job._thread.join(30)
        self.assertIsNone(job.state["error"])
        self.assertTrue(fb.load_state(self.cfg)["last_ok"])
        with mock.patch.object(fb, "_sync_music", side_effect=fb.BackupError("space", "voll", need=5)):
            job.start("backup", lambda p, c: fb.run(self.cfg, OPTS, p, c), self.cfg)
            job._thread.join(30)
        state = fb.load_state(self.cfg)
        self.assertEqual(state["last_error"]["code"], "space")
        # Teil-Backup: nicht stuendlich wiederholen, erst am naechsten Tag.
        self.assertEqual(state["retry_at"], fb.next_due("daily", time.time()))
        json.dumps(fb.status(self.cfg))

    def run_job(self, cfg, error, quit=False):
        job = fb.Job()

        def fail(*args):
            if quit:
                job._quitting = True
            raise error

        with mock.patch.object(fb, "_sync_music", side_effect=fail):
            job.start("backup", lambda p, c: fb.run(cfg, OPTS, p, c), cfg)
            job._thread.join(30)
        return fb.load_state(cfg)

    def test_cancel_waits_for_the_next_regular_date(self):
        cfg = {**self.cfg, "fullbackup_interval": "weekly"}
        state = self.run_job(cfg, fb.Cancelled())
        self.assertEqual(state["retry_at"], fb.next_due("weekly", time.time()))
        self.assertFalse(state.get("last_error"))
        # Abbruch schon beim Packen: kein Stand, ebenfalls kein Fehler.
        fb._state_path(cfg).unlink()
        job = fb.Job()
        with mock.patch.object(fb, "_tracktab_zip", side_effect=fb.Cancelled()):
            job.start("backup", lambda p, c: fb.run(cfg, OPTS, p, c), cfg)
            job._thread.join(30)
        state = fb.load_state(cfg)
        self.assertEqual(state["retry_at"], fb.next_due("weekly", time.time()))
        self.assertFalse(state.get("last_error"))

    def test_quitting_does_not_postpone_by_a_week(self):
        cfg = {**self.cfg, "fullbackup_interval": "weekly"}
        state = self.run_job(cfg, fb.Cancelled(), quit=True)
        self.assertEqual(state["retry_at"], fb.next_due("daily", time.time()))

    def test_unexpected_music_error_is_recorded(self):
        state = self.run_job(self.cfg, ValueError("kaputt"))
        self.assertEqual(state["last_error"]["code"], "music")
        self.assertEqual(state["retry_at"], fb.next_due("daily", time.time()))
        part = fb.list_sets(fb.machine_dir(self.cfg))[0]["parts"]["music"]
        self.assertFalse(part.get("running"))


if __name__ == "__main__":
    unittest.main()
