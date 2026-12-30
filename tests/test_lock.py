"""Festgehaltene Pakete: ohne Pruefsumme oder mit stillem Rueckfall waere der Schutz wirkungslos."""
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import lock_requirements as lock

ROOT = Path(lock.__file__).parent


class Lock(unittest.TestCase):
    def test_every_package_has_a_checksum(self):
        for path in (lock.LOCK, lock.BUILD_LOCK):
            entries = lock.read(path)
            self.assertTrue(entries)
            self.assertEqual(len(entries), len(re.findall(r"^[a-z]", path.read_text("utf-8"), re.M)))
            for name, (version, hashes) in entries.items():
                self.assertTrue(version and hashes, name)

    def test_everything_required_is_locked(self):
        text = (ROOT / "requirements.txt").read_text("utf-8")
        wanted = {lock._key(n) for n in re.findall(r"^([A-Za-z][\w.-]*)", text, re.M)}
        self.assertLessEqual(wanted, set(lock.read(lock.LOCK)))
        self.assertFalse(set(lock.read(lock.LOCK)) & lock.BUILD)

    def test_scripts_install_only_checked_packages(self):
        for name in ("run.command", "build_app.sh"):
            text = (ROOT / name).read_text("utf-8")
            for line in re.findall(r"^[^#\n]*pip\"? install.*$", text, re.M):
                if "-r requirements.txt" in line:
                    before = text[:text.index(line)]
                    self.assertGreater(before.rfind('"$TRACKTAB_UNPINNED" = "1"'), before.rfind("\n  else"), line)
                else:
                    self.assertIn("--require-hashes --only-binary :all:", line)

    def test_known_versions_keep_their_checksums(self):
        with tempfile.TemporaryDirectory() as folder:
            path, build = Path(folder, "a.lock"), Path(folder, "b.lock")
            path.write_text(f"rich==1.0 \\\n    --hash=sha256:{'a' * 64}\n", "utf-8")
            with mock.patch.object(lock, "LOCK", path), mock.patch.object(lock, "BUILD_LOCK", build), \
                    mock.patch.object(lock, "fetch_hashes", return_value=["b" * 64]) as fetch:
                lock.write(path, "# Kopf\n", {"onnxruntime": "2.0", "rich": "1.0"})
                self.assertEqual(lock.read(path), {"onnxruntime": ("2.0", ["b" * 64]), "rich": ("1.0", ["a" * 64])})
                fetch.assert_called_once_with("onnxruntime", "2.0")
                self.assertIn('onnxruntime==2.0 ; sys_platform == "darwin" and platform_machine == "arm64"', path.read_text("utf-8"))
                lock.write(path, "", {"rich": "1.1"})
                self.assertEqual(lock.read(path)["rich"], ("1.1", ["b" * 64]))


if __name__ == "__main__":
    unittest.main()
