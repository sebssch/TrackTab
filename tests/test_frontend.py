"""Startet die Pruefungen der Oberflaeche in node (tests/frontend.js)."""
import shutil
import subprocess
import unittest
from pathlib import Path


@unittest.skipUnless(shutil.which("node"), "node nicht installiert")
class Frontend(unittest.TestCase):
    def test_frontend(self):
        res = subprocess.run(["node", str(Path(__file__).with_name("frontend.js"))],
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
