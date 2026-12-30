"""Verkleinerte Cover fuer Tabelle, Statistik und Warteschlange.

Eingebettete Cover sind oft 1000-3000 px gross (an echtem Material bis
~900 KB je Bild), angezeigt werden sie in einer Zelle von hoechstens 200 px.
Was beim Neuzeichnen der Tabelle wie "Nachladen" aussah, war vor allem das
Dekodieren dieser Bilder. /api/cover?size=N liefert deshalb eine
verkleinerte JPEG-Fassung; Grossansicht und Tags-Dialog holen weiter das
Original (ohne size).

Zwischenspeicher: kleiner LRU im Prozess (Schluessel = ETag der Datei +
Groesse), Obergrenze in Bytes. Der Browser haelt die Antwort ohnehin eine
Woche (Cache-Control in server._get_cover()), der Speicher hier faengt nur
mehrere Fenster und das erste Laden nach einem Neustart des Browsers ab --
bewusst keine Dateien auf der Platte, die man wieder aufraeumen muesste.
"""
from __future__ import annotations

import io
import threading
from collections import OrderedDict

from . import tags as tags_mod

# Erlaubte Kantenlaengen; eine Anfrage wird auf die naechstgroessere
# gerundet, damit der Zwischenspeicher nicht je Pixelwert eine Fassung haelt.
SIZES = (96, 160, 320, 640)
QUALITY = 82
_CACHE_BYTES = 24 * 1024 * 1024


def snap_size(value: str | int | None) -> int:
    """Gerundete Kantenlaenge aus SIZES, 0 = Original (keine/ungueltige Angabe)."""
    try:
        n = int(value or 0)
    except (TypeError, ValueError):
        return 0
    if n <= 0:
        return 0
    for s in SIZES:
        if n <= s:
            return s
    return SIZES[-1]


def make(data: bytes, size: int) -> bytes | None:
    """JPEG mit hoechstens size x size Pixeln, None wenn Pillow fehlt oder das
    Bild nicht lesbar ist (der Aufrufer schickt dann das Original). Ist das
    Original schon klein genug, ebenfalls None -- neu kodieren braechte nichts."""
    try:
        from PIL import Image
        im = tags_mod.open_image(data)
        if max(im.size) <= size:
            return None
        im.draft("RGB", (size, size))        # JPEG: verkleinert schon beim Dekodieren
        if im.mode in ("RGBA", "LA", "P"):
            # Transparenz auf Weiss legen -- JPEG kennt keinen Alphakanal.
            im = im.convert("RGBA")
            bg = Image.new("RGB", im.size, (255, 255, 255))
            bg.paste(im, mask=im.split()[-1])
            im = bg
        else:
            im = im.convert("RGB")
        im.thumbnail((size, size), Image.LANCZOS)
        out = io.BytesIO()
        im.save(out, "JPEG", quality=QUALITY)
        return out.getvalue()
    except Exception:                                  # noqa: BLE001
        return None


class _Cache:
    """LRU mit Byte-Obergrenze, threadsicher (ThreadingHTTPServer)."""

    def __init__(self, limit: int) -> None:
        self._limit = limit
        self._used = 0
        self._items: OrderedDict[tuple[str, int], bytes] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: tuple[str, int]) -> bytes | None:
        with self._lock:
            data = self._items.get(key)
            if data is not None:
                self._items.move_to_end(key)
            return data

    def put(self, key: tuple[str, int], data: bytes) -> None:
        if len(data) > self._limit // 8:
            return
        with self._lock:
            old = self._items.pop(key, None)
            if old is not None:
                self._used -= len(old)
            self._items[key] = data
            self._used += len(data)
            while self._used > self._limit and self._items:
                _, gone = self._items.popitem(last=False)
                self._used -= len(gone)


CACHE = _Cache(_CACHE_BYTES)
