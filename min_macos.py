"""
Mindest-macOS eines Bundles aus den Programmdateien selbst ablesen.

Jede Mach-O-Datei traegt die Version, fuer die sie gebaut wurde (minos). Python
und Bibliotheken von Homebrew gelten nur fuer die macOS-Version des Bau-Rechners
-- eine fest eingetragene 13.0 im Info.plist versprach dann mehr, als das Bundle
haelt: auf einem aelteren Mac startet es, bricht aber mit "Symbol not found" ab.
tracktab.spec traegt deshalb den hier gelesenen Wert ein.

    .venv/bin/python min_macos.py dist/TrackTab.app      # Uebersicht
"""
from __future__ import annotations

import os
import struct
import sys

# Fehlen diese auf einem aelteren System, meldet die App die Funktion als nicht
# verfuegbar und laeuft sonst weiter -- sie bestimmen das Mindest-macOS nicht.
OPTIONAL = ("scipy", "lightgbm", "libomp", "onnxruntime", "libsonare", "lib_lightgbm")

_LC_VERSION_MIN_MACOSX, _LC_BUILD_VERSION = 0x24, 0x32


def _thin(data: bytes) -> tuple[int, int] | None:
    if len(data) < 32 or struct.unpack_from("<I", data)[0] != 0xFEEDFACF:
        return None
    count = struct.unpack_from("<I", data, 16)[0]
    at = 32
    for _ in range(count):
        if at + 16 > len(data):
            return None
        cmd, size = struct.unpack_from("<II", data, at)
        if cmd in (_LC_BUILD_VERSION, _LC_VERSION_MIN_MACOSX):
            v = struct.unpack_from("<I", data, at + (12 if cmd == _LC_BUILD_VERSION else 8))[0]
            return v >> 16, (v >> 8) & 0xFF
        at += size
    return None


def minos(path: str) -> tuple[int, int] | None:
    """(Haupt, Neben) oder None, wenn die Datei kein Mach-O ist. Bei
    Universal-Dateien zaehlt die hoechste enthaltene Fassung."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(1 << 16)
            if head[:4] != b"\xca\xfe\xba\xbe":
                return _thin(head)
            found = []
            count = struct.unpack_from(">I", head, 4)[0]
            if count > 8:                    # Java-Klassen tragen dieselbe Kennung
                return None
            for i in range(count):
                fh.seek(struct.unpack_from(">I", head, 8 + i * 20 + 8)[0])
                found.append(_thin(fh.read(1 << 16)))
            return max((v for v in found if v), default=None)
    except (OSError, struct.error):
        return None


def is_optional(path: str) -> bool:
    return any(part.lower().startswith(OPTIONAL) for part in path.split(os.sep))


def lowest(files) -> tuple[tuple[int, int], str]:
    """Kleinstes macOS, auf dem alle noetigen Dateien laufen, und eine Datei, an
    der es haengt. files: (Name im Bundle, Quelldatei)."""
    best, culprit = (11, 0), ""
    for name, src in files:
        if not is_optional(name):
            v = minos(src)
            if v and v > best:
                best, culprit = v, name
    return best, culprit


def _walk(root: str):
    for base, _, names in os.walk(root):
        for n in names:
            p = os.path.join(base, n)
            if not os.path.islink(p):
                yield os.path.relpath(p, root), p


if __name__ == "__main__":
    counts: dict = {}
    for name, src in _walk(sys.argv[1]):
        v = minos(src)
        if v:
            counts.setdefault((v, is_optional(name)), []).append(name)
    for (v, optional), names in sorted(counts.items(), reverse=True):
        print(f"macOS {v[0]}.{v[1]}  {len(names):4} Dateien  {'(optional) ' if optional else ''}z. B. {names[0]}")
    v, culprit = lowest(_walk(sys.argv[1]))
    print(f"Mindestens macOS {v[0]}.{v[1]} ({culprit})")
