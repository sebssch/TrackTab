"""
Tags lesen und schreiben: Titel, Interpret, Album, Albumkuenstler, Komponist,
Genre, Jahr, BPM, Tonart, Kommentar, Cover, Tracknummer/-gesamtzahl.

mutagen ist bereits Pflicht-Dependency (siehe rewrite.py, das beim
Neukodieren denselben Weg fuer den Tag-Erhalt nutzt). Fuer MP3/WAV/AIFF wird
das ID3-Objekt bearbeitet: es laedt beim Oeffnen ALLE Frames, auch unbekannte
wie GEOB/PRIV (Serato/Rekordbox-Cuepunkte und Analyse-Daten) -- gezieltes
Setzen einzelner Frames per setall()/delall() laesst den Rest unangetastet.
Fuer MP4/AAC/ALAC das MP4-Objekt (eigene Atom-Namen), fuer FLAC die
Vorbis-Kommentare. Anders als beim Neukodieren gibt es hier keine
Formatbeschraenkung auf verlustbehaftet -- ein Tag-Edit ruehrt den
Audio-Stream nicht an, betrifft also auch verlustfreie Formate.
"""
from __future__ import annotations

import io
import math
import re
import zlib
from pathlib import Path
from types import SimpleNamespace

# mutagen gleich ganz laden, nicht erst in den Funktionen: seine Module importieren sich
# gegenseitig. Taten das nach dem Start mehrere Anfragen gleichzeitig fuer verschiedene
# Formate, brach Python mit _DeadlockError ab, und die Datei galt als ohne Cover/Tags.
import mutagen
import mutagen.aiff
import mutagen.flac
import mutagen.id3
import mutagen.id3._frames
import mutagen.mp3
import mutagen.mp4
import mutagen.wave

from . import errlog, safewrite

mutagen.File(io.BytesIO(bytes(64)), easy=True)          # laedt die uebrigen Formate nach

# Manche Konverter uebernehmen ein iTunSMPB-Gapless-Feld (eigentlich ein
# MP4-Atom fuer Encoder-Delay/Padding/Samplezahl, z.B. bei einer
# AAC/M4A->MP3-Wandlung VOR dieser App) unveraendert in ein Kommentarfeld --
# eine Reihe von Hex-Gruppen statt eines von Menschen geschriebenen Texts.
# Erkennung rein an der Form (mindestens zwei durch Leerzeichen getrennte
# Hex-Gruppen, je mindestens 6 Ziffern), nicht am genauen Wert -- deckt damit
# auch verwandte Varianten (z.B. iTunNORM) ab.
_JUNK_COMMENT_RE = re.compile(r"^[0-9A-Fa-f]{6,}(?:\s+[0-9A-Fa-f]{6,})+$")


# ID3 erlaubt mehrere Kommentarfelder (COMM, Schluessel = Sprache + Beschreibung). Der
# Kommentar, den Music.app & Co. zeigen, ist das OHNE Beschreibung. Benannte Felder
# gehoeren anderen Programmen: iTunNORM (Lautstaerkeanpassung), iTunSMPB/iTunPGAP
# (lueckenlose Wiedergabe), iTunes_CDDB_*, Songs-DB_* ... -- nie als Kommentar lesen,
# nie loeschen. Ausnahme "ID3v1 Comment": dieselbe Angabe, von mutagen/Taggern aus dem
# alten ID3v1-Block uebernommen, sie bliebe sonst veraltet stehen.
_ID3V1_COMMENT = "ID3v1 Comment"


def comment_frame(id3):
    """Das COMM-Feld mit dem sichtbaren Kommentar oder None. Vorrang: ohne
    Beschreibung und Sprache "eng" (so schreiben TrackTab und Music.app), dann
    ohne Beschreibung, zuletzt die ID3v1-Kopie."""
    frames = id3.getall("COMM")
    plain = [f for f in frames if not f.desc]
    return next((f for f in plain if f.lang == "eng"), None) \
        or (plain[0] if plain else None) \
        or next((f for f in frames if f.desc == _ID3V1_COMMENT), None)


def drop_comment_frames(id3) -> None:
    """Entfernt den Kommentar, laesst die benannten Felder anderer Programme stehen."""
    keep = [f for f in id3.getall("COMM") if f.desc and f.desc != _ID3V1_COMMENT]
    id3.delall("COMM")
    for frame in keep:
        id3.add(frame)


def is_junk_comment(text: str) -> bool:
    """True, wenn 'text' wie ein technisches Hex-Feld statt wie ein
    Kommentar aussieht (siehe _JUNK_COMMENT_RE)."""
    return bool(_JUNK_COMMENT_RE.match((text or "").strip()))


# ── Tonart ───────────────────────────────────────────────────────────────────
# Intern (DB, Report) steht die Tonart immer in Camelot-Schreibweise ("8A").
# Ob Camelot, Open Key oder Notennamen angezeigt/geschrieben wird, entscheidet
# allein die Einstellung "key_notation" (format_key()). Eingelesen wird jede
# der drei Schreibweisen (normalize_key()).
# Notennamen in der Schreibweise von Mixed In Key (b statt #, ausser 2B/11A/12A).
_KEY_NOTES = {
    "1A": "Abm", "2A": "Ebm", "3A": "Bbm", "4A": "Fm", "5A": "Cm", "6A": "Gm",
    "7A": "Dm", "8A": "Am", "9A": "Em", "10A": "Bm", "11A": "F#m", "12A": "C#m",
    "1B": "B", "2B": "F#", "3B": "Db", "4B": "Ab", "5B": "Eb", "6B": "Bb",
    "7B": "F", "8B": "C", "9B": "G", "10B": "D", "11B": "A", "12B": "E",
}
KEY_NOTATIONS = ("camelot", "openkey", "notes")
_NOTE_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def _camelot_to_open(camelot: str) -> str:
    """8A -> 1m, 8B -> 1d (Open Key beginnt bei C-Dur/A-Moll mit 1)."""
    num = int(camelot[:-1])
    return f"{(num - 8) % 12 + 1}{'m' if camelot.endswith('A') else 'd'}"


KEY_CAMELOT = tuple(f"{n}{m}" for m in "AB" for n in range(1, 13))
# camelot -> (camelot, openkey, notes); Reihenfolge des Tupels = KEY_NOTATIONS
KEY_TABLE = {c: (c, _camelot_to_open(c), _KEY_NOTES[c]) for c in KEY_CAMELOT}


def _pc_to_camelot(pc: int, minor: bool) -> str:
    """Grundton (Halbtonklasse 0-11) -> Camelot. Dur: C=8B, je Quinte +1;
    Moll: Parallel-Dur (3 Halbtoene hoeher) uebernehmen."""
    major_pc = (pc + 3) % 12 if minor else pc
    num = (8 + 7 * major_pc - 1) % 12 + 1
    return f"{num}{'A' if minor else 'B'}"


def normalize_key(raw: str) -> str:
    """Tonart in beliebiger Schreibweise (Camelot "8a"/"08A", Open Key
    "1m"/"2d", Notennamen "Am"/"A minor"/"F#"/"Gb major") -> Camelot ("8A").
    Nicht Erkennbares bleibt unveraendert (nur getrimmt) -- nicht raten."""
    text = str(raw or "").strip()
    if not text:
        return ""
    m = re.fullmatch(r"0?(\d{1,2})\s*([ABab])", text)
    if m and 1 <= int(m.group(1)) <= 12:
        return f"{int(m.group(1))}{m.group(2).upper()}"
    m = re.fullmatch(r"0?(\d{1,2})\s*([dDmM])", text)
    if m and 1 <= int(m.group(1)) <= 12:
        num = int(m.group(1))
        # Open Key 1 = Camelot 8
        return f"{(num + 6) % 12 + 1}{'A' if m.group(2).lower() == 'm' else 'B'}"
    m = re.fullmatch(r"([A-Ga-g])\s*([#♯b♭]?)\s*(.*)", text)
    if m:
        pc = _NOTE_PC[m.group(1).upper()]
        acc = m.group(2)
        if acc in ("#", "♯"):
            pc += 1
        elif acc in ("b", "♭"):
            pc -= 1
        mode = m.group(3).strip().lower()
        if mode in ("", "maj", "major", "dur"):
            return _pc_to_camelot(pc % 12, False)
        if mode in ("m", "min", "minor", "moll"):
            return _pc_to_camelot(pc % 12, True)
    return text


def format_key(camelot: str, notation: str = "camelot") -> str:
    """Camelot-Wert (siehe normalize_key) in die gewaehlte Schreibweise
    umsetzen. Unbekannte Werte und unbekannte Schreibweisen bleiben stehen."""
    row = KEY_TABLE.get(normalize_key(camelot))
    if row is None or notation not in KEY_NOTATIONS:
        return str(camelot or "").strip()
    return row[KEY_NOTATIONS.index(notation)]


def key_file_value(camelot: str, cfg: dict) -> str:
    """Tonart so, wie sie in die Datei (Feld und Kommentar) geschrieben wird:
    format_key() in der Schreibweise cfg["key_notation"]. Einzige Stelle, an
    der Schreibweise und Einstellung zusammenkommen -- Tags-Dialog, "Schreibweise
    angleichen" und BPM-/Tonart-Analyse gehen alle hier durch."""
    return format_key(camelot, cfg.get("key_notation", "camelot"))


def key_aliases() -> dict[str, str]:
    """Kleingeschriebene Schreibweise -> Camelot, fuer den Client (Suche und
    Eingabefeld): alle drei Schreibweisen plus gaengige Varianten."""
    out: dict[str, str] = {}
    for camelot, names in KEY_TABLE.items():
        for name in names:
            out[name.lower()] = camelot
    for letter, base in _NOTE_PC.items():
        for acc, delta in (("", 0), ("#", 1), ("b", -1)):
            pc = (base + delta) % 12
            for suffix, minor in (("", False), ("m", True), (" minor", True),
                                  (" major", False), ("min", True), ("maj", False)):
                out.setdefault(f"{letter}{acc}{suffix}".lower(),
                               _pc_to_camelot(pc, minor))
    return out


_MP3_SUFFIXES = (".mp3",)
_WAVE_SUFFIXES = (".wav",)
_AIFF_SUFFIXES = (".aiff", ".aif")
_ID3_LIKE_SUFFIXES = _MP3_SUFFIXES + _WAVE_SUFFIXES + _AIFF_SUFFIXES
_MP4_SUFFIXES = (".m4a", ".mp4", ".aac")
_FLAC_SUFFIXES = (".flac",)


_COVER_FORMATS = ("JPEG", "PNG", "GIF", "BMP", "WEBP", "TIFF")
_COVER_MAX_PIXELS = 100_000_000
_FRAME_MAX = 64 << 20                 # entpackte Groesse eines komprimierten ID3-Frames


def _bounded_decompress(data) -> bytes:
    """Ersetzt zlib.decompress() in mutagen: wenige KB im Tag koennten sonst Gigabytes
    entpacken. Zu grosse Frames gelten wie defekte (mutagen laesst sie aus)."""
    unpack = zlib.decompressobj()
    out = unpack.decompress(data, _FRAME_MAX)
    if not unpack.eof:
        raise zlib.error("ID3-Frame zu gross oder unvollstaendig")
    return out


mutagen.id3._frames.zlib = SimpleNamespace(decompress=_bounded_decompress, error=zlib.error)


def open_image(data: bytes):
    """Cover mit Pillow oeffnen: nur uebliche Bildformate (kein PSD, EPS, ...) und
    keine Riesenbilder, die beim Dekodieren den Speicher fuellen."""
    from PIL import Image
    im = Image.open(io.BytesIO(data), formats=_COVER_FORMATS)
    if im.width * im.height > _COVER_MAX_PIXELS:
        raise ValueError("Bild zu gross")
    return im


class TagError(RuntimeError):
    """Tags oder Cover konnten nicht gelesen/geschrieben werden."""


def _parse_year(raw: str) -> int:
    """Erste 4-stellige Jahreszahl aus einem Datumsstring ('2005-06-01',
    '2005' o.ae. je nach Tagger) -- 0, wenn keine gefunden wird."""
    m = re.search(r"(?<!\d)\d{4}(?!\d)", str(raw or ""))
    if m:
        return int(m.group(0))
    # Ohne Trenner ("20050601"): die ersten vier Ziffern wie bisher.
    digits = "".join(c for c in str(raw or "") if c.isdecimal())
    return int(digits[:4]) if len(digits) >= 4 else 0


def _number(text) -> int:
    """Hoechstens vier Ziffern 0-9, sonst 0. isdigit() kennt auch "²" (int() wirft dann),
    und eine Zahl ueber 64 Bit nimmt SQLite nicht an: der ganze Scan braeche ab."""
    text = str(text or "").strip()
    return int(text) if re.fullmatch(r"[0-9]{1,4}", text) else 0


def parse_bpm(raw) -> float:
    """BPM aus einem Tag. 0 bei allem, was kein Tempo ist: "inf" und "nan" sind gueltige
    float-Texte, im JSON der Oberflaeche aber ein Syntaxfehler."""
    try:
        bpm = float(str(raw))
    except (TypeError, ValueError):
        return 0.0
    return bpm if math.isfinite(bpm) and 0 < bpm < 1000 else 0.0


def _parse_track_no(raw: str) -> int:
    """Fuehrende Zahl vor einem eventuellen '/Gesamtzahl' (Format '3/12' oder
    '3') -- 0, wenn keine gefunden wird."""
    return _number(str(raw or "").split("/")[0])


def _parse_track_total(raw: str) -> int:
    """Gesamtzahl nach dem '/' im Format '3/12' -- 0, wenn keine da ist."""
    parts = str(raw or "").split("/")
    return _number(parts[1]) if len(parts) > 1 else 0


def _format_track_no(no: int, total: int) -> str:
    """'3/12' bzw. nur '3', wenn keine Gesamtzahl bekannt ist."""
    return f"{int(no)}/{int(total)}" if total else str(int(no))


# ── ID3-Container (MP3 nativ, WAV/AIFF ueber ihren jeweiligen Wrapper) ──────
def _id3_tags(path: str, suffix: str):
    """Liefert (tags_obj, save_fn). Alle drei Container tragen ID3-Frames,
    nur die Huelle drumherum unterscheidet sich."""
    if suffix in _MP3_SUFFIXES:
        from mutagen.id3 import ID3, ID3NoHeaderError
        try:
            tags = ID3(path)
        except ID3NoHeaderError:
            tags = ID3()
        # padding=0 erzwingen: mutagen behaelt sonst das alte Padding bei,
        # wenn die neuen Frames hineinpassen -- die Dateigroesse bleibt dann
        # exakt gleich. Music.app erkennt Aenderungen an bereits importierten
        # Tracks offenbar ueber die Dateigroesse (an echtem Material
        # bestaetigt: Edits ohne Groessenaenderung blieben in Music.app
        # unsichtbar, auch nach erneutem Abspielen -- Rekordbox/Mixed in Key
        # aendern die Groesse bei jedem Schreiben und werden dort erkannt).
        return tags, lambda: tags.save(path, v2_version=3, padding=lambda info: 0)
    if suffix in _WAVE_SUFFIXES:
        from mutagen.wave import WAVE
        audio = WAVE(path)
        if audio.tags is None:
            audio.add_tags()
        return audio.tags, lambda: audio.save(padding=lambda info: 0)
    if suffix in _AIFF_SUFFIXES:
        from mutagen.aiff import AIFF
        audio = AIFF(path)
        if audio.tags is None:
            audio.add_tags()
        return audio.tags, lambda: audio.save(padding=lambda info: 0)
    raise TagError(f"Kein ID3-Container fuer '{suffix}'.")


# Stimmung: ID3v2.4 haette TMOO, geschrieben wird aber v2.3 (siehe _id3_tags),
# und mutagen verwirft TMOO beim Speichern als v2.3. TXXX:MOOD ist die
# v2.3-Entsprechung, die Mp3tag/MusicBrainz Picard ebenso lesen.
_ID3_MOOD_FRAME = "TXXX:MOOD"
_MP4_MOOD_ATOM = "----:com.apple.iTunes:MOOD"
_MP4_MIK_ENERGY_ATOM = "----:com.apple.itunes:energylevel"     # klein, Vergleich ohne Gross/Klein


def _raw_id3(tags) -> str:
    return str(tags.getall("TKEY")[0]).strip() if tags.getall("TKEY") else ""


# Label und Remixer. FLAC kennt fuer das Label mehrere Namen: gelesen werden alle,
# geschrieben wird "label", die anderen nur dort, wo sie schon stehen (sonst kaeme
# ein geleertes Label ueber den zweiten Namen zurueck).
_MP4_LABEL_ATOM = "----:com.apple.iTunes:LABEL"
_MP4_REMIXER_ATOM = "----:com.apple.iTunes:REMIXER"
_FLAC_LABEL_NAMES = ("label", "organization", "publisher")


def _id3_text(tags, frame: str) -> str:
    """Text eines ID3-Frames, mehrere Werte mit Komma verbunden."""
    frames = tags.getall(frame)
    return ", ".join(x for x in (str(v).strip() for v in frames[0].text) if x) if frames else ""


def _mp4_free_name(tags, atom: str) -> str | None:
    """Vorhandener Name eines Freiform-Atoms, Gross/Klein egal (Picard schreibt
    LABEL, andere Programme Label)."""
    return next((k for k in (tags or {}) if str(k).casefold() == atom.casefold()), None)


def _mp4_free_text(tags, atom: str) -> str:
    name = _mp4_free_name(tags, atom)
    values = [v.decode("utf-8", "replace") if isinstance(v, bytes) else str(v)
              for v in (tags[name] if name else [])]
    return ", ".join(v.strip() for v in values if v.strip())


def _set_mp4_free_text(tags, atom: str, value: str) -> None:
    from mutagen.mp4 import MP4FreeForm
    name = _mp4_free_name(tags, atom)
    if name:
        del tags[name]
    if value:
        tags[atom] = [MP4FreeForm(value.encode("utf-8"))]


def _flac_text(audio, *names: str) -> str:
    for name in names:
        value = ", ".join(v.strip() for v in (audio.get(name) or []) if v.strip())
        if value:
            return value
    return ""


def _read_extra_id3(path: str, suffix: str) -> dict:
    tags, _ = _id3_tags(path, suffix)
    genre = ""
    if tags.getall("TCON"):
        genre = str(tags.getall("TCON")[0])
    bpm = 0.0
    if tags.getall("TBPM"):
        bpm = parse_bpm(tags.getall("TBPM")[0])
    album_artist = str(tags.getall("TPE2")[0]) if tags.getall("TPE2") else ""
    composer = str(tags.getall("TCOM")[0]) if tags.getall("TCOM") else ""
    # TYER (ID3v2.3, unser eigenes Schreibformat) zuerst, TDRC (v2.4, z.B.
    # von iTunes getaggte Dateien) als Fallback fuer Fremd-Tags.
    year = 0
    if tags.getall("TYER"):
        year = _parse_year(str(tags.getall("TYER")[0]))
    elif tags.getall("TDRC"):
        year = _parse_year(str(tags.getall("TDRC")[0]))
    comm = comment_frame(tags)
    comment = str(comm) if comm is not None else ""
    has_cover = 1 if tags.getall("APIC") else 0
    trck = str(tags.getall("TRCK")[0]) if tags.getall("TRCK") else ""
    track_no = _parse_track_no(trck)
    track_total = _parse_track_total(trck)
    return {"genre": genre, "bpm": bpm, "has_cover": has_cover,
            "album_artist": album_artist, "composer": composer,
            "year": year, "comment": comment,
            "track_no": track_no, "track_total": track_total,
            "key": normalize_key(_raw_id3(tags)), "key_raw": _raw_id3(tags),
            "label": _id3_text(tags, "TPUB"), "remixer": _id3_text(tags, "TPE4"),
            "compilation": _compilation_id3(tags)}


def _compilation_id3(tags) -> int:
    """Sampler-Markierung (TCMP, iTunes/Music.app): '1' = Compilation."""
    frames = tags.getall("TCMP")
    return 1 if frames and str(frames[0]).strip() not in ("", "0") else 0


def _write_tags_id3(path: str, suffix: str, fields: dict) -> None:
    from mutagen.id3 import TPE1, TIT2, TALB, TPE2, TPE4, TPUB, TCOM, TCON, TYER, TBPM, TKEY, COMM, TRCK
    tags, save = _id3_tags(path, suffix)
    if "artist" in fields:
        tags.setall("TPE1", [TPE1(encoding=3, text=[fields["artist"] or ""])])
    if "title" in fields:
        tags.setall("TIT2", [TIT2(encoding=3, text=[fields["title"] or ""])])
    if "album" in fields:
        tags.setall("TALB", [TALB(encoding=3, text=[fields["album"] or ""])])
    if "album_artist" in fields:
        tags.setall("TPE2", [TPE2(encoding=3, text=[fields["album_artist"] or ""])])
    if "composer" in fields:
        tags.setall("TCOM", [TCOM(encoding=3, text=[fields["composer"] or ""])])
    for key, frame in (("label", TPUB), ("remixer", TPE4)):
        if key in fields:
            text = (fields[key] or "").strip()
            tags.setall(frame.__name__, [frame(encoding=3, text=[text])] if text else [])
    if "genre" in fields:
        tags.setall("TCON", [TCON(encoding=3, text=[fields["genre"] or ""])])
    if "compilation" in fields:
        from mutagen.id3 import TCMP
        if fields["compilation"]:
            tags.setall("TCMP", [TCMP(encoding=3, text=["1"])])
        else:
            tags.delall("TCMP")
    if "year" in fields:
        year = fields["year"]
        if year:
            tags.setall("TYER", [TYER(encoding=3, text=[str(int(year))])])
        else:
            tags.delall("TYER")
            tags.delall("TDRC")
    if "bpm" in fields:
        bpm = fields["bpm"]
        if bpm:
            tags.setall("TBPM", [TBPM(encoding=3, text=[str(int(round(float(bpm))))])])
        else:
            tags.delall("TBPM")
    if "key" in fields:
        key = (fields["key"] or "").strip()
        if key:
            tags.setall("TKEY", [TKEY(encoding=3, text=[key])])
        else:
            tags.delall("TKEY")
    if "comment" in fields:
        comment = fields["comment"] or ""
        if is_junk_comment(comment):
            comment = ""
        drop_comment_frames(tags)
        if comment:
            tags.add(COMM(encoding=3, lang="eng", desc="", text=[comment]))
    if "mood" in fields:
        from mutagen.id3 import TXXX
        mood = (fields["mood"] or "").strip()
        tags.delall(_ID3_MOOD_FRAME)
        if mood:
            tags.add(TXXX(encoding=3, desc="MOOD", text=[mood]))
    if "track_no" in fields or "track_total" in fields:
        existing = str(tags.getall("TRCK")[0]) if tags.getall("TRCK") else ""
        no = int(fields.get("track_no", _parse_track_no(existing)) or 0)
        total = int(fields.get("track_total", _parse_track_total(existing)) or 0)
        if no or total:
            tags.setall("TRCK", [TRCK(encoding=3, text=[_format_track_no(no, total)])])
        else:
            tags.delall("TRCK")
    save()


def _read_cover_id3(path: str, suffix: str) -> tuple[bytes, str] | None:
    tags, _ = _id3_tags(path, suffix)
    frames = tags.getall("APIC")
    if not frames:
        return None
    frame = frames[0]
    return bytes(frame.data), frame.mime or "image/jpeg"


def _write_cover_id3(path: str, suffix: str, data: bytes, mime: str) -> None:
    from mutagen.id3 import APIC
    tags, save = _id3_tags(path, suffix)
    tags.delall("APIC")
    tags.add(APIC(encoding=3, mime=mime, type=3, desc="Cover", data=data))
    save()


def _delete_cover_id3(path: str, suffix: str) -> None:
    tags, save = _id3_tags(path, suffix)
    tags.delall("APIC")
    save()


# ── MP4 (M4A/AAC/ALAC) ──────────────────────────────────────────────────────
def _read_extra_mp4(path: str) -> dict:
    from mutagen.mp4 import MP4
    audio = MP4(path)
    tags = audio.tags or {}
    genre = (tags.get("\xa9gen") or [""])[0]
    bpm = 0.0
    tmpo = tags.get("tmpo")
    if tmpo:
        bpm = parse_bpm(tmpo[0])
    album_artist = (tags.get("aART") or [""])[0]
    composer = (tags.get("\xa9wrt") or [""])[0]
    year = _parse_year((tags.get("\xa9day") or [""])[0])
    comment = (tags.get("\xa9cmt") or [""])[0]
    has_cover = 1 if tags.get("covr") else 0
    trkn = tags.get("trkn")
    track_no = int(trkn[0][0]) if trkn and trkn[0] and trkn[0][0] else 0
    track_total = int(trkn[0][1]) if trkn and trkn[0] and len(trkn[0]) > 1 and trkn[0][1] else 0
    return {"genre": genre, "bpm": bpm, "has_cover": has_cover,
            "album_artist": album_artist, "composer": composer,
            "year": year, "comment": comment,
            "track_no": track_no, "track_total": track_total,
            "key": normalize_key(_key_from_mp4(tags)),
            "key_raw": _key_from_mp4(tags).strip(),
            "label": _mp4_free_text(tags, _MP4_LABEL_ATOM),
            "remixer": _mp4_free_text(tags, _MP4_REMIXER_ATOM),
            "compilation": 1 if tags.get("cpil") else 0}


# Es gibt kein Standard-Atom fuer die Tonart: iTunes/Mixed In Key schreiben ein
# Freiform-Atom, manche Konverter das (nicht offizielle) '\xa9key'.
_MP4_KEY_ATOM = "----:com.apple.iTunes:initialkey"
_MP4_KEY_ATOMS = (_MP4_KEY_ATOM, "----:com.apple.iTunes:KEY", "\xa9key")


def _key_from_mp4(tags) -> str:
    for name in _MP4_KEY_ATOMS:
        value = tags.get(name)
        if value:
            raw = value[0]
            return raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
    return ""


def _write_tags_mp4(path: str, fields: dict) -> None:
    from mutagen.mp4 import MP4
    audio = MP4(path)
    if audio.tags is None:
        audio.add_tags()
    tags = audio.tags
    if "artist" in fields:
        tags["\xa9ART"] = [fields["artist"] or ""]
    if "title" in fields:
        tags["\xa9nam"] = [fields["title"] or ""]
    if "album" in fields:
        tags["\xa9alb"] = [fields["album"] or ""]
    if "album_artist" in fields:
        tags["aART"] = [fields["album_artist"] or ""]
    if "composer" in fields:
        tags["\xa9wrt"] = [fields["composer"] or ""]
    for key, atom in (("label", _MP4_LABEL_ATOM), ("remixer", _MP4_REMIXER_ATOM)):
        if key in fields:
            _set_mp4_free_text(tags, atom, (fields[key] or "").strip())
    if "genre" in fields:
        tags["\xa9gen"] = [fields["genre"] or ""]
    if "compilation" in fields:
        if fields["compilation"]:
            tags["cpil"] = True
        elif "cpil" in tags:
            del tags["cpil"]
    if "year" in fields:
        year = fields["year"]
        tags["\xa9day"] = [str(int(year))] if year else [""]
    if "bpm" in fields:
        bpm = fields["bpm"]
        tags["tmpo"] = [int(round(float(bpm)))] if bpm else [0]
    if "key" in fields:
        from mutagen.mp4 import MP4FreeForm
        key = (fields["key"] or "").strip()
        if key:
            tags[_MP4_KEY_ATOM] = [MP4FreeForm(key.encode("utf-8"))]
        elif _MP4_KEY_ATOM in tags:
            del tags[_MP4_KEY_ATOM]
    if "comment" in fields:
        comment = fields["comment"] or ""
        if is_junk_comment(comment):
            comment = ""
        tags["\xa9cmt"] = [comment]
    if "mood" in fields:
        from mutagen.mp4 import MP4FreeForm
        mood = (fields["mood"] or "").strip()
        if mood:
            tags[_MP4_MOOD_ATOM] = [MP4FreeForm(mood.encode("utf-8"))]
        elif _MP4_MOOD_ATOM in tags:
            del tags[_MP4_MOOD_ATOM]
    if "track_no" in fields or "track_total" in fields:
        trkn = tags.get("trkn")
        cur_no = trkn[0][0] if trkn and trkn[0] else 0
        cur_total = trkn[0][1] if trkn and trkn[0] and len(trkn[0]) > 1 else 0
        no = int(fields.get("track_no", cur_no) or 0)
        total = int(fields.get("track_total", cur_total) or 0)
        tags["trkn"] = [(no, total)]
    audio.save()


def _read_cover_mp4(path: str) -> tuple[bytes, str] | None:
    from mutagen.mp4 import MP4, MP4Cover
    audio = MP4(path)
    covers = (audio.tags or {}).get("covr")
    if not covers:
        return None
    cover = covers[0]
    mime = "image/png" if cover.imageformat == MP4Cover.FORMAT_PNG else "image/jpeg"
    return bytes(cover), mime


def _write_cover_mp4(path: str, data: bytes, mime: str) -> None:
    from mutagen.mp4 import MP4, MP4Cover
    audio = MP4(path)
    if audio.tags is None:
        audio.add_tags()
    fmt = MP4Cover.FORMAT_PNG if "png" in mime else MP4Cover.FORMAT_JPEG
    audio.tags["covr"] = [MP4Cover(data, imageformat=fmt)]
    audio.save()


def _delete_cover_mp4(path: str) -> None:
    from mutagen.mp4 import MP4
    audio = MP4(path)
    if audio.tags is not None and "covr" in audio.tags:
        del audio.tags["covr"]
        audio.save()


# ── FLAC (Vorbis-Kommentare) ────────────────────────────────────────────────
def _read_extra_flac(path: str) -> dict:
    from mutagen.flac import FLAC
    audio = FLAC(path)
    genre = (audio.get("genre") or [""])[0]
    bpm = 0.0
    if audio.get("bpm"):
        bpm = parse_bpm(audio["bpm"][0])
    album_artist = (audio.get("albumartist") or [""])[0]
    composer = (audio.get("composer") or [""])[0]
    year = _parse_year((audio.get("date") or [""])[0])
    comment = (audio.get("comment") or [""])[0]
    has_cover = 1 if audio.pictures else 0
    tracknumber = (audio.get("tracknumber") or [""])[0]
    track_no = _parse_track_no(tracknumber)
    track_total = _parse_track_total(tracknumber) or _parse_track_no((audio.get("tracktotal") or [""])[0])
    return {"genre": genre, "bpm": bpm, "has_cover": has_cover,
            "album_artist": album_artist, "composer": composer,
            "year": year, "comment": comment,
            "track_no": track_no, "track_total": track_total,
            "key": normalize_key(_key_from_flac(audio)),
            "key_raw": _key_from_flac(audio).strip(),
            "label": _flac_text(audio, *_FLAC_LABEL_NAMES), "remixer": _flac_text(audio, "remixer"),
            "compilation": 1 if (audio.get("compilation") or [""])[0].strip() not in ("", "0") else 0}


def _key_from_flac(audio) -> str:
    for name in ("initialkey", "key"):
        if audio.get(name):
            return str(audio[name][0])
    return ""


def _write_tags_flac(path: str, fields: dict) -> None:
    from mutagen.flac import FLAC
    audio = FLAC(path)
    if "artist" in fields:
        audio["artist"] = fields["artist"] or ""
    if "title" in fields:
        audio["title"] = fields["title"] or ""
    if "album" in fields:
        audio["album"] = fields["album"] or ""
    if "album_artist" in fields:
        audio["albumartist"] = fields["album_artist"] or ""
    if "composer" in fields:
        audio["composer"] = fields["composer"] or ""
    for key, names in (("label", _FLAC_LABEL_NAMES), ("remixer", ("remixer",))):
        if key in fields:
            text = (fields[key] or "").strip()
            for name in names:
                if text and (name == names[0] or name in audio):
                    audio[name] = text
                elif not text and name in audio:
                    del audio[name]
    if "genre" in fields:
        audio["genre"] = fields["genre"] or ""
    if "compilation" in fields:
        if fields["compilation"]:
            audio["compilation"] = "1"
        elif "compilation" in audio:
            del audio["compilation"]
    if "year" in fields:
        year = fields["year"]
        audio["date"] = str(int(year)) if year else ""
    if "bpm" in fields:
        bpm = fields["bpm"]
        audio["bpm"] = str(int(round(float(bpm)))) if bpm else ""
    if "key" in fields:
        key = (fields["key"] or "").strip()
        if key:
            audio["initialkey"] = key
        elif "initialkey" in audio:
            del audio["initialkey"]
    if "comment" in fields:
        comment = fields["comment"] or ""
        if is_junk_comment(comment):
            comment = ""
        audio["comment"] = comment
    if "mood" in fields:
        mood = (fields["mood"] or "").strip()
        if mood:
            audio["mood"] = mood
        elif "mood" in audio:
            del audio["mood"]
    if "track_no" in fields or "track_total" in fields:
        cur_tn = (audio.get("tracknumber") or [""])[0]
        cur_tt = (audio.get("tracktotal") or [""])[0]
        no = int(fields.get("track_no", _parse_track_no(cur_tn)) or 0)
        # tracktotal traegt die blosse Zahl ("12"), tracknumber evtl. "3/12" --
        # dieselbe Reihenfolge wie beim Lesen (_read_extra_flac()).
        total = int(fields.get("track_total", _parse_track_total(cur_tn) or _parse_track_no(cur_tt)) or 0)
        audio["tracknumber"] = str(no) if no else ""
        if total:
            audio["tracktotal"] = str(total)
        elif "tracktotal" in audio:
            del audio["tracktotal"]
    audio.save()


def _read_cover_flac(path: str) -> tuple[bytes, str] | None:
    from mutagen.flac import FLAC
    audio = FLAC(path)
    if not audio.pictures:
        return None
    pic = audio.pictures[0]
    return bytes(pic.data), pic.mime or "image/jpeg"


def _write_cover_flac(path: str, data: bytes, mime: str) -> None:
    from mutagen.flac import FLAC, Picture
    audio = FLAC(path)
    audio.clear_pictures()
    pic = Picture()
    pic.data = data
    pic.mime = mime
    pic.type = 3
    audio.add_picture(pic)
    audio.save()


def _delete_cover_flac(path: str) -> None:
    from mutagen.flac import FLAC
    audio = FLAC(path)
    audio.clear_pictures()
    audio.save()


# ── Oeffentliche Schnittstelle ───────────────────────────────────────────────
def read_extra(path: str) -> dict:
    """Albumkuenstler, Komponist, Genre, Jahr, BPM, Tonart (als Camelot,
    siehe normalize_key()), Kommentar,
    Cover-Vorhandensein und Tracknummer/-gesamtzahl -- fuer den Scan
    (Interpret/Titel/Album kommen weiterhin aus probe.py/ffprobe).

    Best effort: liefert bei jedem Fehler (kaputte/unbekannte Datei) leere
    Werte statt den Scan abzubrechen, wie probe.py es fuer optionale Details
    bereits handhabt.
    """
    try:
        extra = read_extra_strict(path)
        if extra is not None:
            return extra
    except Exception:                                  # noqa: BLE001
        pass
    return {"genre": "", "bpm": 0.0, "has_cover": 0,
            "album_artist": "", "composer": "", "year": 0, "comment": "",
            "track_no": 0, "track_total": 0, "key": "", "key_raw": "",
            "cover_hash": "", "compilation": 0, "label": "", "remixer": ""}


def read_extra_strict(path: str) -> dict | None:
    """Wie read_extra(), aber Lesefehler kommen beim Aufrufer an: wer die Felder in eine
    neue Datei uebertraegt, darf "nicht lesbar" nicht fuer "leer" halten. None bei einem
    Format ohne Tags."""
    suffix = Path(path).suffix.lower()
    extra = None
    if suffix in _ID3_LIKE_SUFFIXES:
        extra = _read_extra_id3(path, suffix)
    elif suffix in _MP4_SUFFIXES:
        extra = _read_extra_mp4(path)
    elif suffix in _FLAC_SUFFIXES:
        extra = _read_extra_flac(path)
    if extra is not None:
        extra["cover_hash"] = read_cover_hash(path) if extra.get("has_cover") else ""
    return extra


def read_id3_comment(path: str) -> str | None:
    """Nur der Kommentar einer Datei mit ID3-Tags. None = anderes Format oder nicht
    lesbar (dann den gespeicherten Wert behalten)."""
    suffix = Path(path).suffix.lower()
    if suffix not in _ID3_LIKE_SUFFIXES:
        return None
    try:
        frame = comment_frame(_id3_tags(path, suffix)[0])
    except Exception:                                  # noqa: BLE001
        return None
    return str(frame) if frame is not None else ""


def read_label_remixer(path: str) -> tuple[str, str] | None:
    """(Label, Remixer) -- reiner Tag-Read fuer das Nachtragen alter Zeilen.
    None = nicht lesbar (dann bleibt die Zeile offen)."""
    suffix = Path(path).suffix.lower()
    try:
        if suffix in _ID3_LIKE_SUFFIXES:
            tags, _ = _id3_tags(path, suffix)
            return _id3_text(tags, "TPUB"), _id3_text(tags, "TPE4")
        if suffix in _MP4_SUFFIXES:
            from mutagen.mp4 import MP4
            tags = MP4(path).tags or {}
            return _mp4_free_text(tags, _MP4_LABEL_ATOM), _mp4_free_text(tags, _MP4_REMIXER_ATOM)
        if suffix in _FLAC_SUFFIXES:
            from mutagen.flac import FLAC
            audio = FLAC(path)
            return _flac_text(audio, *_FLAC_LABEL_NAMES), _flac_text(audio, "remixer")
        return "", ""
    except Exception:                                  # noqa: BLE001
        return None


# Kaufvermerke der Shops im Kommentar, an echten Dateien geprueft. Bewusst nur ganze
# Vermerke, nie der blosse Shopname ("soundcloud.com/..." ist meist Werbung des Kuenstlers).
# Die ID3v1-Kopie ist nach 30 Zeichen abgeschnitten; bei Volumo bleibt der Vermerk ohne
# Adresse uebrig, wenn die Auffaelligkeit "Web-Adresse" sie entfernt hat.
_SHOP_COMMENTS = tuple((name, re.compile(pattern, re.IGNORECASE)) for name, pattern in (
    ("Beatport", r"\bpurchased\s+at\s+beatport\b"),
    ("Beatsource", r"\bpurchased\s+at\s+beatsource\b"),
    ("Volumo", r"\bpurchased\s+at\s+volumo\b|\bvolumo\s*-\s*purchased\s+at\b"),
    ("Amazon", r"\bamazon\.[a-z.]{2,6}\s+song\s+i"),
))


def shop_from_comment(text: str) -> str:
    """Shop, dessen Kaufvermerk im Kommentar steht, sonst ""."""
    return next((name for name, pattern in _SHOP_COMMENTS if pattern.search(text or "")), "")


# "Kodiert von" (TENC) der Shops. Nur der ganze Wert: andere Seiten lassen Beatports
# Link (WOAF) stehen und schreiben sich selbst ins TENC, der Link belegt also nichts.
_SHOP_ENCODERS = re.compile(r"(?:encoded by )?(beatport|beatsource)", re.IGNORECASE)
_VOLUMO_TRACK = re.compile(r"https?://(?:www\.)?volumo\.com/track/\d+", re.IGNORECASE)


def _shop_from_frames(id3) -> str:
    """Shop laut der Frames, die kein Programm anzeigt und Mixed In Key nicht anfasst, sonst ""."""
    if any(f.owner.lower() == "www.amazon.com" for f in id3.getall("PRIV")):
        return "Amazon"
    for frame in id3.getall("TENC"):
        for text in frame.text:
            if hit := _SHOP_ENCODERS.fullmatch(text.strip()):
                return hit[1].capitalize()
    # Manche Links beginnen mit einem Steuerzeichen (Kodierungsbyte des Shops).
    if any(_VOLUMO_TRACK.match(f.url.lstrip("\x00\x01\x02\x03")) for f in id3.getall("WOAF")):
        return "Volumo"
    return ""


def read_origin(path: str) -> str | None:
    """Herkunft, soweit die Datei sie selbst belegt, sonst "". None = nicht lesbar.

    MP3/AIFF/WAV/FLAC: Kaufvermerk des Shops im Kommentar (_SHOP_COMMENTS), gelesen aus allen
    Kommentarfeldern: Mixed In Key ueberschreibt nur das sichtbare, die ID3v1-Kopie bleibt.
    Fehlt er dort, bei MP3/AIFF/WAV die unsichtbaren Frames (_shop_from_frames()), bei FLAC
    nur Volumos Link: Dateien der anderen Shops lagen nicht zum Pruefen vor.
    MP4: nur "iTunes". Ein Kaufvermerk dort stammt aus einer Umwandlung, also kein Original.
    Apple schreibt in Dateien aus dem iTunes Store das Kaeuferkonto (apID), in manche
    aeltere nur Kaufdatum (purd) und Katalognummer (cnID). Wer gekauft hat, ist egal
    (Nutzervorgabe): Konto und Name werden weder gespeichert noch ausgegeben."""
    suffix = Path(path).suffix.lower()
    try:
        if suffix in _MP4_SUFFIXES:
            from mutagen.mp4 import MP4
            tags = MP4(path).tags or {}
            return "iTunes" if any(tags.get("apID") or ()) or ("purd" in tags and "cnID" in tags) else ""
        if suffix in _ID3_LIKE_SUFFIXES:
            id3 = _id3_tags(path, suffix)[0]
            texts = [str(f) for f in id3.getall("COMM")]
            return next(filter(None, map(shop_from_comment, texts)), "") or _shop_from_frames(id3)
        elif suffix in _FLAC_SUFFIXES:
            from mutagen.flac import FLAC
            audio = FLAC(path)
            texts = [*(audio.get("comment") or []), *(audio.get("description") or [])]
            # Volumos Track-Link heisst hier WWWAUDIOFILE (in ID3: WOAF).
            if any(map(_VOLUMO_TRACK.match, audio.get("wwwaudiofile") or [])):
                texts.append("purchased at volumo")
        else:
            return ""
    except Exception:                                  # noqa: BLE001
        return None
    return next(filter(None, map(shop_from_comment, texts)), "")


def read_compilation(path: str) -> int:
    """Sampler-Markierung (ID3 TCMP, MP4 cpil, Vorbis COMPILATION) -- reiner
    Tag-Read fuer das Nachtragen alter Zeilen. 0 bei jedem Fehler."""
    try:
        return int(read_extra(path).get("compilation") or 0)
    except Exception:                                  # noqa: BLE001
        return 0


def read_cover_hash(path: str) -> str:
    """Fingerabdruck des ersten eingebetteten Covers ('' = keins oder nicht
    lesbar): Mini-Bild des Bildinhalts (cover_fingerprint()), NICHT der Bytes
    (Music.app kodiert Cover beim Setzen neu, siehe coverhash.py). Dient nur
    dem Vergleich zwischen Dateien (Cover-Auffaelligkeiten), nie der
    Sicherheit. Best effort wie read_extra()."""
    suffix = Path(path).suffix.lower()
    try:
        data = b""
        if suffix in _ID3_LIKE_SUFFIXES:
            tags, _ = _id3_tags(path, suffix)
            frames = tags.getall("APIC")
            data = bytes(frames[0].data) if frames else b""
        elif suffix in _MP4_SUFFIXES:
            from mutagen.mp4 import MP4
            covr = (MP4(path).tags or {}).get("covr")
            data = bytes(covr[0]) if covr else b""
        elif suffix in _FLAC_SUFFIXES:
            from mutagen.flac import FLAC
            pics = FLAC(path).pictures
            data = bytes(pics[0].data) if pics else b""
        return cover_fingerprint(data) if data else ""
    except Exception:                                  # noqa: BLE001
        return ""


def cover_fingerprint(data: bytes) -> str:
    """Mini-Bild des Covers: 8x8 Pixel RGB (Flaechenmittel), als Hex-Text --
    Format und Vergleich siehe coverhash.py. '' bei unlesbarem Bild oder
    fehlendem Pillow."""
    try:
        from PIL import Image
        im = open_image(data)
        im.draft("RGB", (64, 64))        # JPEG: verkleinert schon beim Dekodieren
        return im.convert("RGB").resize((8, 8), Image.BOX).tobytes().hex()
    except Exception:                                  # noqa: BLE001
        return ""


def read_key(path: str) -> str:
    """Die Tonart ("initial key") genau so, wie die Datei sie traegt (z.B.
    "8A" oder "Abm") -- leer, wenn die Datei keine hat. Fuer den Platzhalter
    {key} beim automatischen Umbenennen; der Scan nimmt stattdessen den
    normalisierten Wert aus read_extra()["key"].

    Geschrieben wird die Tonart in der Regel von aussen (Mixed In Key, siehe
    media.open_in_mik()) oder ueber den Tags-Dialog (write_tags()).

    Best effort wie read_extra(): bei jedem Fehler ein leerer Wert.
    """
    suffix = Path(path).suffix.lower()
    try:
        if suffix in _ID3_LIKE_SUFFIXES:
            tags, _ = _id3_tags(path, suffix)
            return str(tags.getall("TKEY")[0]) if tags.getall("TKEY") else ""
        if suffix in _MP4_SUFFIXES:
            from mutagen.mp4 import MP4
            return _key_from_mp4(MP4(path).tags or {})
        if suffix in _FLAC_SUFFIXES:
            from mutagen.flac import FLAC
            return _key_from_flac(FLAC(path))
    except Exception:                                  # noqa: BLE001
        pass
    return ""


def read_mood(path: str) -> str:
    """Der Stimmungs-Tag der Datei (TXXX:MOOD / TMOO, MP4-Freiform "MOOD",
    Vorbis "mood") -- leer, wenn keiner da ist. Bewusst nicht Teil von
    read_extra(): die Stimmung ist keine Spalte in 'files', sie wird nur vor
    dem Schreiben der eigenen Analyse verglichen (genremood.plan_fields()).

    Best effort wie read_extra(): bei jedem Fehler ein leerer Wert.
    """
    suffix = Path(path).suffix.lower()
    try:
        if suffix in _ID3_LIKE_SUFFIXES:
            tags, _ = _id3_tags(path, suffix)
            for frame in (_ID3_MOOD_FRAME, "TMOO"):
                if tags.getall(frame):
                    return str(tags.getall(frame)[0]).strip()
            return ""
        if suffix in _MP4_SUFFIXES:
            from mutagen.mp4 import MP4
            value = (MP4(path).tags or {}).get(_MP4_MOOD_ATOM)
            if value:
                raw = value[0]
                return (raw.decode("utf-8", "replace") if isinstance(raw, bytes)
                        else str(raw)).strip()
            return ""
        if suffix in _FLAC_SUFFIXES:
            from mutagen.flac import FLAC
            return str((FLAC(path).get("mood") or [""])[0]).strip()
    except Exception:                                  # noqa: BLE001
        pass
    return ""


def read_mik_energy(path: str) -> str:
    """Energie von Mixed In Key aus deren eigenem Feld (TXXX:EnergyLevel, M4A-Freiform und
    FLAC "energylevel"), leer ohne Wert. Eigene Skala: nie mit der Energie der
    Genre-/Stimmungs-Analyse mischen. TrackTab schreibt das Feld nicht. Wirft, wenn sich
    die Datei nicht lesen laesst: "kein Wert" und "nicht lesbar" sind zweierlei."""
    suffix = Path(path).suffix.lower()
    value = None
    if suffix in _ID3_LIKE_SUFFIXES:
        tags, _ = _id3_tags(path, suffix)
        value = next((f.text[0] for f in tags.getall("TXXX")
                      if f.desc.lower() == "energylevel" and f.text), None)
    elif suffix in _MP4_SUFFIXES:
        from mutagen.mp4 import MP4
        value = next((v[0] for k, v in (MP4(path).tags or {}).items()
                      if k.lower() == _MP4_MIK_ENERGY_ATOM and v), None)
    elif suffix in _FLAC_SUFFIXES:
        from mutagen.flac import FLAC
        value = (FLAC(path).get("energylevel") or [None])[0]
    if isinstance(value, bytes):
        value = value.decode("utf-8", "replace")
    return str(value or "").strip()[:12]


def write_blocker(path: str) -> str:
    """Grund, warum TrackTab die Datei nicht beschreiben kann, sonst "".

    "locked": im Finder als "Geschuetzt" markiert (Flag uchg/schg) -- dann
                schlaegt jedes Schreiben mit EPERM fehl, auch fuer den Besitzer.
    "readonly": keine Schreibrechte (Dateirechte, nur-lesbares Volume).
    Fehlt die Datei, liefert die Funktion "" -- das melden die Aufrufer selbst.
    Gelesen wird nur stat()/access(), die Datei wird nicht geoeffnet.
    """
    import os
    import stat
    try:
        st = os.stat(path)
    except OSError:
        return ""
    if getattr(st, "st_flags", 0) & (stat.UF_IMMUTABLE | stat.SF_IMMUTABLE):
        return "locked"
    if not os.access(path, os.W_OK):
        return "readonly"
    return ""


WRITE_BLOCKER_TEXT = {
    "locked": "Die Datei ist schreibgeschützt (im Finder „Geschützt“).",
    "readonly": "Keine Schreibrechte für diese Datei.",
}


def _check_writable(path: str) -> None:
    reason = write_blocker(path)
    if reason:
        raise TagError(WRITE_BLOCKER_TEXT[reason])


def write_tags(path: str, fields: dict) -> None:
    """Schreibt eine Teilmenge von Titel/Interpret/Album/Albumkuenstler/
    Komponist/Genre/Jahr/BPM/Tonart/Kommentar/Stimmung/Label/Remixer/Tracknummer/-gesamtzahl in die
    Datei (die Tonart so, wie sie uebergeben wird -- Umsetzen in die gewaehlte
    Schreibweise ist Sache des Aufrufers, siehe format_key()).

    'fields' darf eine Teilmenge der Schluessel sein -- nur die angegebenen
    werden geaendert, alles andere (inkl. GEOB/PRIV bei ID3) bleibt
    unangetastet. Anders als beim Lesen fuer den Scan wird ein Fehler hier
    NICHT verschluckt: ein fehlgeschlagenes Schreiben muss dem Aufrufer
    sichtbar werden.
    """
    suffix = Path(path).suffix.lower()
    try:
        _check_writable(path)
        with safewrite.guarded(path):
            if suffix in _ID3_LIKE_SUFFIXES:
                _write_tags_id3(path, suffix, fields)
            elif suffix in _MP4_SUFFIXES:
                _write_tags_mp4(path, fields)
            elif suffix in _FLAC_SUFFIXES:
                _write_tags_flac(path, fields)
            else:
                raise TagError(f"Tag-Bearbeitung fuer '{suffix}' wird nicht unterstuetzt.")
    except TagError:
        raise
    except Exception as exc:                          # noqa: BLE001
        raise TagError(f"Tags konnten nicht geschrieben werden: {exc}") from exc


def read_identity(path: str) -> dict:
    """Dauer plus Interpret/Titel/Album -- die Merkmale, an denen sich eine
    verschobene Datei wiedererkennen laesst (siehe scanner.find_moved()).

    Bewusst ueber mutagen statt ueber probe.py/ffprobe: hier wird im Zweifel
    eine ganze Bibliothek durchgesehen, und ein Unterprozess je Datei waere
    dafuer nicht vertretbar. mutagen liest Tags und Dauer in einem Rutsch aus
    demselben geoeffneten Objekt.

    mutagen.File(easy=True) liefert die Tags fuer MP3/MP4/FLAC bereits unter
    den normierten Namen artist/title/album. Bei WAV/AIFF nicht: deren .tags
    haengt am RIFF/IFF-Wrapper und bleibt rohes ID3 -- dafuer der Rueckfall
    auf die Frames.

    Best effort wie read_extra(): bei jedem Fehler leere Werte statt einer
    Ausnahme, eine unlesbare Datei faellt einfach als Kandidat aus.
    """
    out = {"duration_s": 0.0, "artist": "", "title": "", "album": ""}
    try:
        audio = mutagen.File(path, easy=True)
        if audio is None:
            return out
        if getattr(audio, "info", None) is not None:
            out["duration_s"] = float(getattr(audio.info, "length", 0.0) or 0.0)
        for key in ("artist", "title", "album"):
            value = (audio.get(key) or [""])[0] if audio.tags is not None else ""
            out[key] = str(value or "")
        if not out["artist"] and not out["title"]:
            suffix = Path(path).suffix.lower()
            if suffix in _WAVE_SUFFIXES + _AIFF_SUFFIXES:
                frames, _ = _id3_tags(path, suffix)
                for key, frame in (("artist", "TPE1"), ("title", "TIT2"),
                                   ("album", "TALB")):
                    got = frames.getall(frame)
                    if got:
                        out[key] = str(got[0])
    except Exception:                                  # noqa: BLE001
        pass
    return out


def read_cover(path: str) -> tuple[bytes, str] | None:
    """Liefert (Bilddaten, MIME-Typ) des eingebetteten Covers, oder None."""
    suffix = Path(path).suffix.lower()
    try:
        if suffix in _ID3_LIKE_SUFFIXES:
            return _read_cover_id3(path, suffix)
        if suffix in _MP4_SUFFIXES:
            return _read_cover_mp4(path)
        if suffix in _FLAC_SUFFIXES:
            return _read_cover_flac(path)
    except Exception as exc:                           # noqa: BLE001
        errlog.quiet("tags.read_cover", exc)
    return None


def write_cover(path: str, data: bytes, mime: str) -> None:
    """Ersetzt das eingebettete Cover vollstaendig durch 'data'."""
    suffix = Path(path).suffix.lower()
    try:
        _check_writable(path)
        with safewrite.guarded(path):
            if suffix in _ID3_LIKE_SUFFIXES:
                _write_cover_id3(path, suffix, data, mime)
            elif suffix in _MP4_SUFFIXES:
                _write_cover_mp4(path, data, mime)
            elif suffix in _FLAC_SUFFIXES:
                _write_cover_flac(path, data, mime)
            else:
                raise TagError(f"Cover-Bearbeitung fuer '{suffix}' wird nicht unterstuetzt.")
    except TagError:
        raise
    except Exception as exc:                          # noqa: BLE001
        raise TagError(f"Cover konnte nicht geschrieben werden: {exc}") from exc


def delete_cover(path: str) -> None:
    """Entfernt ein eingebettetes Cover vollstaendig, falls vorhanden."""
    suffix = Path(path).suffix.lower()
    try:
        _check_writable(path)
        with safewrite.guarded(path):
            if suffix in _ID3_LIKE_SUFFIXES:
                _delete_cover_id3(path, suffix)
            elif suffix in _MP4_SUFFIXES:
                _delete_cover_mp4(path)
            elif suffix in _FLAC_SUFFIXES:
                _delete_cover_flac(path)
            else:
                raise TagError(f"Cover-Bearbeitung fuer '{suffix}' wird nicht unterstuetzt.")
    except TagError:
        raise
    except Exception as exc:                          # noqa: BLE001
        raise TagError(f"Cover konnte nicht geloescht werden: {exc}") from exc
