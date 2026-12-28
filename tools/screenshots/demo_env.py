"""Abschottung der Demo-Instanz fuer Screenshots (siehe README.md daneben).

Alles liegt unter DEMO, HOME zeigt dorthin, AppleScript und "open" sind gesperrt.
activate() muss laufen, BEVOR irgendein app-Modul importiert wird.
"""
import os
import subprocess
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
DEMO = Path("/Users/Shared/TrackTabDemo")   # neutraler Pfad, steht in den Screenshots
MUSIC, DATA, HOME = DEMO / "Music", DEMO / "data", DEMO / "home"
PORT = 8797
_BLOCKED = {"osascript", "open", "mdfind"}


def _guard(real):
    def call(cmd, *args, **kwargs):
        name = os.path.basename(str(cmd[0] if isinstance(cmd, (list, tuple)) else cmd).split()[0])
        if name in _BLOCKED:
            cmd = ["/usr/bin/false"]
        return real(cmd, *args, **kwargs)
    return call


def activate():
    for folder in (MUSIC, DATA, HOME):
        folder.mkdir(parents=True, exist_ok=True)
    os.environ["HOME"] = str(HOME)          # Rekordbox-/Library-Pfade zeigen ins Leere
    os.environ["PATH"] = f"{PROJECT / 'vendor'}:/opt/homebrew/bin:" + os.environ.get("PATH", "")
    subprocess.run = _guard(subprocess.run)

    class Popen(subprocess.Popen):
        def __init__(self, cmd, *args, **kwargs):
            _guard(lambda c, *a, **k: super(Popen, self).__init__(c, *a, **k))(cmd, *args, **kwargs)

    subprocess.Popen = Popen
    sys.path.insert(0, str(PROJECT))
    from app import config

    config.use_base_dir(DATA)
    resolved = config.resolve(config.load()["db_path"])
    if DEMO.resolve() not in resolved.resolve().parents:
        raise SystemExit(f"Abbruch: Datenbank liegt ausserhalb der Demo: {resolved}")
    return config
