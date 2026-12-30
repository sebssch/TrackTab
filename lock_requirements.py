"""
Festgehaltene Paketversionen mit Pruefsummen (requirements.lock, requirements-build.lock).

requirements.txt nennt Mindestversionen; was wirklich installiert und mit der
App ausgeliefert wird, steht hier fest. So entsteht ein Build aus geprueften
Fassungen und nicht aus dem, was an dem Tag gerade neu auf PyPI lag. Die
Pruefsummen gelten fuer die Pakete zu macOS; pip lehnt damit alles ab, was
unter derselben Versionsnummer nachtraeglich ausgetauscht wurde.

    .venv/bin/python lock_requirements.py           # Stand der Umgebung festhalten
    .venv/bin/python lock_requirements.py --check   # Umgebung dagegen pruefen

Fuer eine unveraenderte Version bleiben die festgehaltenen Pruefsummen stehen.
Nur fuer neue Versionen werden sie bei PyPI geholt.
"""
from __future__ import annotations

import json
import re
import sys
import urllib.request
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOCK = ROOT / "requirements.lock"
BUILD_LOCK = ROOT / "requirements-build.lock"
INSTALL = "pip install --require-hashes --only-binary :all: -r requirements.lock"
HEAD = f"""# Von lock_requirements.py geschrieben, nicht von Hand pflegen.
# Installieren: {INSTALL}
"""
BUILD_HEAD = f"""# Von lock_requirements.py geschrieben, nicht von Hand pflegen. Nur zum Bauen der App.
# Installieren: {INSTALL} -r requirements-build.lock
"""
# Nur zum Bauen noetig: PyInstaller und was es selbst braucht.
BUILD = {"altgraph", "macholib", "pyinstaller", "pyinstaller-hooks-contrib", "setuptools"}
# Kommt mit Python selbst.
SKIP = {"pip", "wheel"}


def _key(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def installed() -> dict[str, str]:
    out = {_key(d.metadata["Name"]): d.version for d in metadata.distributions()}
    return {k: v for k, v in sorted(out.items()) if k not in SKIP}


def read(path: Path) -> dict[str, tuple[str, list[str]]]:
    """{Paket: (Version, Pruefsummen)} aus einer der beiden Dateien."""
    text = path.read_text("utf-8").replace("\\\n", " ") if path.exists() else ""
    out = {}
    for line in text.splitlines():
        if line.strip() and not line.startswith("#"):
            name, version = re.match(r"([\w.-]+)==([^\s;]+)", line).groups()
            out[name] = (version, re.findall(r"--hash=sha256:([0-9a-f]{64})", line))
    return out


def locked() -> dict[str, tuple[str, list[str]]]:
    return read(LOCK) | read(BUILD_LOCK)


def markers() -> dict[str, str]:
    """Pakete, die es nur fuer bestimmte Macs gibt: Bedingung aus requirements.txt."""
    out = {}
    for line in (ROOT / "requirements.txt").read_text("utf-8").splitlines():
        m = re.match(r"([\w.-]+)[^;#]*;\s*([^#]+)", line)
        if m:
            out[_key(m.group(1))] = m.group(2).strip()
    return out


def fetch_hashes(name: str, version: str) -> list[str]:
    with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/{version}/json", timeout=30) as res:
        files = json.load(res)["urls"]
    found = sorted({f["digests"]["sha256"] for f in files if f["packagetype"] == "bdist_wheel"
                    and (f["filename"].endswith("-any.whl") or "macosx" in f["filename"])})
    if not found:
        raise SystemExit(f"FEHLER: {name} {version} hat auf PyPI kein fertiges Paket für macOS.")
    return found


def write(path: Path, head: str, packages: dict[str, str]) -> None:
    old, only = locked(), markers()
    lines = [head]
    for name, version in packages.items():
        known = old.get(name, ("", []))
        hashes = known[1] if known[0] == version and known[1] else fetch_hashes(name, version)
        entry = f"{name}=={version}" + (f" ; {only[name]}" if name in only else "")
        lines.append(" \\\n    ".join([entry, *(f"--hash=sha256:{h}" for h in hashes)]) + "\n")
    path.write_text("".join(lines), encoding="utf-8")


def main() -> int:
    now = installed()
    if "--check" not in sys.argv:
        write(LOCK, HEAD, {k: v for k, v in now.items() if k not in BUILD})
        write(BUILD_LOCK, BUILD_HEAD, {k: v for k, v in now.items() if k in BUILD})
        print(f"{len(now)} Pakete mit Prüfsummen festgehalten in {LOCK.name} und {BUILD_LOCK.name}")
        return 0
    want = {k: v for k, (v, _) in locked().items()}
    # Fehlende Pakete sind erlaubt: einige gibt es nur fuer Apple Silicon.
    wrong = [f"  {k}: {v}, festgehalten ist {want.get(k, 'nichts')}" for k, v in now.items() if want.get(k) != v]
    print("\n".join(wrong) if wrong else "Pakete entsprechen requirements.lock.")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
