"""Cover-Fingerabdruck und Gruppierung gleicher Cover.

files.cover_hash ist KEIN Pruefsummen-Hash der Bytes, sondern ein Mini-Bild
des Covers: 8x8 Pixel RGB (192 Bytes, als 384 Hex-Zeichen), siehe
tags.cover_fingerprint(). Grund: Music.app kodiert ein Cover beim Setzen neu
und schreibt ihr eigenes JPEG zurueck in die Datei -- bei jedem Track mit
anderen Bytes. Optisch gleiche Cover haetten dann nie denselben Byte-Hash.

Zwei Cover gelten als gleich, wenn sich ihre Mini-Bilder im Mittel um
hoechstens MAX_MAD Helligkeitsstufen (0-255) je Farbwert unterscheiden --
bei kontrastarmen Bildern weniger (REL_MAD x Streuung, mindestens MIN_MAD).
canonical() bildet jedes Mini-Bild auf die Kennung eines Gruppen-Vertreters
ab; verglichen wird nur mit Vertretern, nicht mit jedem Mitglied (sonst
wuerden Gruppen ueber Ketten kleiner Schritte zusammenwachsen). Der Client
vergleicht nur diese Kennung (r.ch) auf Gleichheit und kennt die Toleranz nicht.

Gemessen an echtem Material (250 Cover, je fuenffach neu kodiert, JPEG
Qualitaet 60-95, teils verkleinert): Neukodierung p99 3,6, schlimmster Fall
6,2; verschiedene Cover ab 9,8; zwei Singles im selben Layout mit anderem
Text 6,6. Ein 64-Bit-dHash (erster Ansatz) trennte schlechter: Neukodierung
bis 11 Bit, aber verschiedene, dunkle Cover schon bei 0-4 Bit.
"""
from __future__ import annotations

import hashlib
import threading

import numpy as np

THUMB_SIZE = 8
THUMB_BYTES = THUMB_SIZE * THUMB_SIZE * 3
FINGERPRINT_HEX = THUMB_BYTES * 2          # 384
MAX_MAD = 5.0
# Kontrastarme Cover (fast schwarz/weiss/einfarbig) liegen auch als
# verschiedene Bilder nah beieinander -- dort gilt eine Schwelle relativ zur
# Streuung des Mini-Bilds (Neukodierung gemessen: hoechstens ~0,1 x Streuung).
REL_MAD = 0.15
MIN_MAD = 1.0

_LOCK = threading.Lock()
_canon: dict[str, str] = {}                # Fingerabdruck (hex) -> Kennung
# Fingerabdruck (hex, klein) -> Platzhalterfarben (placeholder()). Gemerkt wie
# _canon: jeder Report-Bau fragt alle ~11.000 Zeilen ab, die Rechnung je Zeile
# (zwei numpy-Mittelwerte) kostete dort rund 0,2 s je Neubau.
# register_all() raeumt Eintraege weg, die kein Report-Bau mehr nennt.
_place: dict[str, str] = {}
# Vertreter in Anmeldereihenfolge, als zusammenhaengende Matrix (waechst durch
# Verdoppeln). |Mittelwert a - Mittelwert b| ist eine untere Schranke der
# mittleren Abweichung -- nur Vertreter in diesem Fenster kommen in Frage
# (exakt, kein Treffer geht verloren). Frueher lagen die Vertreter als Liste
# einzelner Arrays, sortiert nach Mittelwert, und jedes Nachschlagen baute das
# Fenster per np.stack() neu: ~1 s beim ersten Report-Bau (10.940 Zeilen).
_rep_mat = np.empty((0, THUMB_BYTES), dtype=np.int16)
_rep_means = np.empty(0, dtype=np.float64)
_rep_stds = np.empty(0, dtype=np.float64)
_rep_ids: list[str] = []


def _append_rep(row: np.ndarray, mean: float, std: float, rep_id: str) -> None:
    global _rep_mat, _rep_means, _rep_stds
    n = len(_rep_ids)
    if n == _rep_mat.shape[0]:
        cap = max(64, 2 * n)
        mat = np.empty((cap, THUMB_BYTES), dtype=np.int16)
        mat[:n] = _rep_mat[:n]
        means = np.empty(cap, dtype=np.float64)
        means[:n] = _rep_means[:n]
        stds = np.empty(cap, dtype=np.float64)
        stds[:n] = _rep_stds[:n]
        _rep_mat, _rep_means, _rep_stds = mat, means, stds
    _rep_mat[n] = row
    _rep_means[n] = mean
    _rep_stds[n] = std
    _rep_ids.append(rep_id)


def is_fingerprint(value: str | None) -> bool:
    """True fuer einen Fingerabdruck im aktuellen Format. Alte Eintraege
    (MD5 der Bytes, 32 Zeichen) muessen neu gelesen werden."""
    if not value or len(value) != FINGERPRINT_HEX:
        return False
    try:
        bytes.fromhex(value)
    except ValueError:
        return False
    return True


def placeholder(value: str | None) -> str:
    """Platzhalterfarben fuer ein noch nicht geladenes Cover: Mittelfarbe der
    oberen und der unteren Bildhaelfte als 12 Hex-Zeichen ("rrggbbrrggbb"),
    '' ohne Fingerabdruck im aktuellen Format. Der Client zeichnet daraus
    einen senkrechten Verlauf hinter das Cover (coverPlaceholderStyle() in
    app.js) -- wirkt wie ein unscharfes Vorschaubild, ohne eine eigene
    Messung: das Mini-Bild liegt fuer den Cover-Vergleich ohnehin vor.

    Prozessweit gemerkt (_place); register_all() rechnet alle eines
    Report-Baus vorab in einem Zug."""
    if not is_fingerprint(value):
        return ""
    value = value.lower()
    known = _place.get(value)
    if known is not None:
        return known
    px = np.frombuffer(bytes.fromhex(value), dtype=np.uint8).reshape(1, THUMB_BYTES)
    result = _placeholders(px)[0]
    with _LOCK:
        _place[value] = result
    return result


def _placeholders(rows: np.ndarray) -> list[str]:
    """Platzhalterfarben fuer n Mini-Bilder (n x THUMB_BYTES, uint8) in einem
    Zug. np.round rundet wie Pythons round() (Haelfte zur geraden Zahl)."""
    half = THUMB_SIZE // 2
    px = rows.reshape(len(rows), THUMB_SIZE, THUMB_SIZE, 3)
    top = px[:, :half].reshape(len(rows), -1, 3).mean(axis=1)
    bottom = px[:, half:].reshape(len(rows), -1, 3).mean(axis=1)
    cols = np.round(np.concatenate([top, bottom], axis=1)).astype(np.int64)
    return ["".join("%02x" % c for c in row) for row in cols.tolist()]


def canonical(value: str | None) -> str:
    """Kennung (12 Hex-Zeichen) fuer einen Fingerabdruck: die des naechsten
    Vertreters mit mittlerer Abweichung <= MAX_MAD, sonst wird das Cover
    Vertreter einer neuen Gruppe. Leer bleibt leer; ein altes Format wird bis
    zum Nachtragen (naechster Scan) gekuerzt durchgereicht.

    Prozessweit gemerkt, damit eine einzelne, nach einem Cover-Schreiben neu
    gebaute Zeile dieselbe Kennung bekommt wie im gebackenen Report."""
    if not value:
        return ""
    if not is_fingerprint(value):
        return value[:12]
    value = value.lower()
    with _LOCK:
        known = _canon.get(value)
        if known is not None:
            return known
        row = np.frombuffer(bytes.fromhex(value), dtype=np.uint8).astype(np.int16)
        return _assign(value, row, float(row.mean()), float(row.std()))


def _assign(value: str, row: np.ndarray, mean: float, std: float) -> str:
    """Kern von canonical(), unter _LOCK aufzurufen."""
    n = len(_rep_ids)
    means = _rep_means[:n]
    cand = np.flatnonzero((means >= mean - MAX_MAD) & (means <= mean + MAX_MAD))
    result = ""
    if cand.size:
        mads = np.abs(_rep_mat[cand] - row).mean(axis=1)
        limit = np.clip(REL_MAD * np.minimum(_rep_stds[cand], std), MIN_MAD, MAX_MAD)
        ok = np.flatnonzero(mads <= limit)
        if ok.size:
            # Bei gleicher Abweichung gewinnt wie frueher der Vertreter mit
            # dem kleineren Mittelwert, bei gleichem Mittelwert der aeltere.
            best = ok[mads[ok] == mads[ok].min()]
            if best.size > 1:
                best = best[np.lexsort((cand[best], means[cand[best]]))]
            result = _rep_ids[int(cand[best[0]])]
    if not result:
        result = hashlib.md5(value.encode("ascii")).hexdigest()[:12]
        _append_rep(row, mean, std, result)
    _canon[value] = result
    return result


def register_all(values) -> None:
    """Alle Fingerabdruecke eines Report-Baus in fester Reihenfolge anmelden,
    damit die Gruppierung nicht von der Zeilenreihenfolge abhaengt."""
    with _LOCK:
        current = {v.lower() for v in values if is_fingerprint(v)}
        # Platzhalter nur fuer die Cover der Bibliothek behalten: nach Cover-
        # Aenderungen bliebe sonst jeder alte Fingerabdruck bis zum Neustart
        # liegen. (_canon bleibt vollstaendig -- die Gruppen-Kennungen muessen
        # ueber die Laufzeit stabil sein.)
        for stale in _place.keys() - current:
            del _place[stale]
        todo = sorted(current - _canon.keys())
        if not todo:
            return
        # Mini-Bilder, Mittelwerte und Streuungen in einem Zug -- je Zeile
        # dieselbe Rechnung wie row.mean()/row.std() in canonical().
        rows = (np.frombuffer(bytes.fromhex("".join(todo)), dtype=np.uint8)
                .reshape(len(todo), THUMB_BYTES).astype(np.int16))
        means = rows.mean(axis=1)
        stds = rows.std(axis=1)
        for i, v in enumerate(todo):
            _assign(v, rows[i], float(means[i]), float(stds[i]))
        # Platzhalter gleich mit, gleiche Schluessel wie _canon.
        for v, place in zip(todo, _placeholders(rows.astype(np.uint8))):
            _place.setdefault(v, place)
