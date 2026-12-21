"""
Festgehaltene Paketversionen (requirements.lock).

requirements.txt nennt Mindestversionen; was wirklich installiert und mit der
App ausgeliefert wird, steht hier fest. So entsteht ein Build aus geprueften
Fassungen und nicht aus dem, was an dem Tag gerade neu auf PyPI lag.

    .venv/bin/python lock_requirements.py           # Stand der Umgebung festhalten
    .venv/bin/python lock_requirements.py --check   # Umgebung dagegen pruefen
"""
from __future__ import annotations

import re
import sys
from importlib import metadata
from pathlib import Path

LOCK = Path(__file__).resolve().parent / "requirements.lock"
HEAD = """# Von lock_requirements.py geschrieben, nicht von Hand pflegen.
# Installieren: pip install -r requirements.txt -c requirements.lock
"""
# Werkzeug der Umgebung selbst, wandert nicht ins Bundle.
SKIP = {"pip", "setuptools", "wheel"}


def installed() -> dict[str, str]:
    out = {re.sub(r"[-_.]+", "-", d.metadata["Name"]).lower(): d.version for d in metadata.distributions()}
    return {k: v for k, v in sorted(out.items()) if k not in SKIP}


def locked() -> dict[str, str]:
    lines = LOCK.read_text("utf-8").splitlines()
    return dict(line.split("==") for line in lines if line and not line.startswith("#"))


def main() -> int:
    now = installed()
    if "--check" not in sys.argv:
        LOCK.write_text(HEAD + "".join(f"{k}=={v}\n" for k, v in now.items()), encoding="utf-8")
        print(f"{len(now)} Pakete festgehalten in {LOCK.name}")
        return 0
    want = locked()
    # Fehlende Pakete sind erlaubt: einige gibt es nur fuer Apple Silicon.
    wrong = [f"  {k}: {v}, festgehalten ist {want.get(k, 'nichts')}" for k, v in now.items() if want.get(k) != v]
    print("\n".join(wrong) if wrong else "Pakete entsprechen requirements.lock.")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
