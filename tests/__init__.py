"""
Automatische Pruefungen (nur Standardbibliothek):

    .venv/bin/python -m unittest

Alle Tests laufen gegen einen eigenen, leeren Datenordner in einem Temp-
Verzeichnis -- nie gegen data/quality.db, config.local.yaml oder die echte
Musikbibliothek. Diese Datei wird vor jedem Testmodul geladen, die Umstellung
greift also, bevor irgendein Modul der App einen Pfad aufloest.
"""
import atexit
import shutil
import subprocess
import tempfile
from pathlib import Path

from app import config as cfgmod

BASE = Path(tempfile.mkdtemp(prefix="tracktab-test-")).resolve()
atexit.register(shutil.rmtree, BASE, True)
(BASE / "library").mkdir()
(BASE / "config.local.yaml").write_text(
    f'library_paths: ["{BASE / "library"}"]\nexternal_rekordbox: ""\n', encoding="utf-8")
cfgmod.use_base_dir(BASE)


def make_audio(name: str, seconds: float = 2.0, *codec: str) -> Path:
    """Kurze Testdatei (Sinuston) im Temp-Ordner."""
    from app import media
    out = BASE / name
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([media.ffmpeg_path(), "-v", "error", "-y", "-f", "lavfi", "-i",
                    f"sine=frequency=440:duration={seconds}", *codec, str(out)],
                   check=True, timeout=30)
    return out
