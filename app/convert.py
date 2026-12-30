"""
Format wechseln: MP3 320 kbit/s CBR (maximale LAME-Qualitaetsstufe), AAC
256 kbit/s CBR in .m4a (Apples Encoder ueber afconvert wie Music.app,
Rueckfall ffmpegs 'aac', siehe media.encode_aac()) oder verlustfrei AIFF, WAV,
FLAC und ALAC (Bittiefe der Quelle erhalten, nur aus verlustfreier Quelle).

Wie rewrite.py zuerst komplett bauen und pruefen, dann erst das Original
anfassen -- hier zusaetzlich: die neue Datei traegt eine andere Endung,
landet also unter einem eigenen, kollisionsfreien Pfad statt am Platz des
Originals (kein os.replace an gleicher Stelle wie bei rewrite.py).

Tags/Cover werden -- anders als bei rewrite.py -- nicht als Ganzes vom
Original uebernommen (das setzt denselben Containertyp voraus), sondern ueber
tags.py's formatunabhaengige Feld-API neu geschrieben, mit optionalem
DB-Fallback je Feld. Einzige Ausnahme: WAV<->AIFF, wo beide Seiten ID3-
Container sind -- dort wird zusaetzlich das komplette Tag-Objekt der Quelle
uebernommen, damit unbekannte Frames (GEOB/PRIV, Serato-/Rekordbox-
Cuepunkte) erhalten bleiben.
"""
from __future__ import annotations

import os
import subprocess
import tempfile
import uuid
from pathlib import Path

from . import media
from . import probe as probe_mod
from . import safewrite
from . import tags as tags_mod

_ENCODE_TIMEOUT_S = 600

TARGET_MP3_320 = "mp3_320"
TARGET_AAC_256 = "aac_256"
TARGET_AIFF = "aiff"
# Verlustfreie Ziele -> (Endung der neuen Datei, Endungen, die schon das Ziel sind).
# Der Name ist zugleich das Format fuer media.lossless_args().
_LOSSLESS = {
    TARGET_AIFF: (".aiff", (".aiff", ".aif", ".aifc")),
    "wav": (".wav", (".wav",)),
    "flac": (".flac", (".flac",)),
    "alac": (".m4a", (".m4a", ".mp4", ".alac")),
}
TARGETS = (TARGET_MP3_320, TARGET_AAC_256, *_LOSSLESS)
# 256 kbit/s = "iTunes Plus", die Qualitaet der Apple-Downloads.
_AAC_KBPS = 256


class ConvertError(RuntimeError):
    """Konvertierung fehlgeschlagen -- das Original ist in jedem Fall unangetastet."""


class ConvertSkip(RuntimeError):
    """Keine Fehler, sondern eine bewusste Ablehnung. reason ist 'upscale'
    (Ziel waere eine Qualitaetsverbesserung) oder 'already_target' (Datei
    liegt schon im Zielformat, ein Neukodieren brächte nichts)."""

    def __init__(self, reason: str, message: str):
        super().__init__(message)
        self.reason = reason


def decide(codec_family: str, declared_kbps: int, suffix: str, target: str) -> tuple[str, str]:
    """Reine Entscheidungsfunktion ohne I/O -- Client (app.js) und Server
    nutzen dieselbe Tabelle:

    Verlustfreie Ziele (AIFF, WAV, FLAC, ALAC): nur erlaubt, wenn die Quelle
    schon verlustfrei ist (sonst waere das eine Qualitaetsverbesserung, die es
    real gar nicht gibt -- "eine MP3 darf nicht zu AIFF konvertiert werden").
    Liegt sie bereits im Zielformat vor, gibt es nichts zu tun.

    Ziel MP3 320: eine verlustfreie Quelle darf immer (echte Abwaertskodierung).
    Eine bereits verlustbehaftete Quelle nur, wenn ihre deklarierte Bitrate
    schon mindestens 320 erreicht -- sonst waere das Ziel eine
    Qualitaetsverbesserung ("eine 192-kbit-MP3 darf nicht zu 320 kbit
    konvertiert werden"). Liegt sie schon als MP3 mit >= 320 kbit vor, gibt
    es nichts zu gewinnen (Generationsverlust ohne Nutzen).

    Ziel AAC 256: dieselbe Regel mit 256 statt 320 -- verlustfrei immer,
    verlustbehaftet nur ab 256 kbit deklariert (eine MP3 320 darf also nach
    AAC 256). Eine AAC ab 256 liegt schon im Zielformat.

    Liefert (decision, reason) mit decision in {'allow', 'skip'} und reason
    in {'', 'upscale', 'already_target'}.
    """
    suffix = suffix.lower()
    if target in _LOSSLESS:
        if codec_family != "lossless":
            return "skip", "upscale"
        if suffix in _LOSSLESS[target][1]:
            return "skip", "already_target"
        return "allow", ""
    if target == TARGET_MP3_320:
        if codec_family == "lossless":
            return "allow", ""
        if codec_family == "lossy_mp3":
            return ("skip", "already_target") if declared_kbps >= 320 else ("skip", "upscale")
        return ("allow", "") if declared_kbps >= 320 else ("skip", "upscale")
    if target == TARGET_AAC_256:
        if codec_family == "lossless":
            return "allow", ""
        if codec_family == "lossy_aac":
            return ("skip", "already_target") if declared_kbps >= _AAC_KBPS else ("skip", "upscale")
        return ("allow", "") if declared_kbps >= _AAC_KBPS else ("skip", "upscale")
    raise ValueError(f"Unbekanntes Ziel: {target}")


def convert_format(path: str, target: str, cfg: dict,
                    db_fallback: dict | None = None,
                    trash_original: bool = True) -> dict:
    """Konvertiert 'path' nach 'target' (eines aus TARGETS).

    db_fallback: optionale Metadaten aus der DB-Zeile (artist/title/album/
    album_artist/composer/genre/year/bpm/comment), fuer Felder, die die
    Datei selbst nicht traegt. None fuer Einzelpruefungs-Pfade ohne DB-Zeile.

    trash_original: Original nach erfolgreicher Konvertierung in den
    Papierkorb legen (Standard). False laesst das Original unangetastet
    liegen -- die konvertierte Datei entsteht dann als eigenstaendige,
    zusaetzliche Datei daneben, statt das Original zu ersetzen. Der
    Aufrufer (server.py) entscheidet danach, ob die DB-Zeile umgezogen
    (Ersetzen) oder eine neue angelegt wird (Original bleibt).

    Liefert bei Erfolg {"status": "converted", "old_path", "new_path", "row"}
    -- row in derselben Form wie analyzer.analyse_file(), passend fuer
    db.save(). Wirft ConvertSkip (Upscaling/bereits im Zielformat, kein
    Fehler) oder ConvertError (echter Fehler) -- der Aufrufer (server.py)
    faengt beide und baut daraus den Batch-Bericht.
    """
    from . import analyzer

    if target not in TARGETS:
        raise ConvertError(f"Unbekanntes Ziel: {target}")

    src = Path(path)
    if not src.is_file():
        raise ConvertError("Datei existiert nicht mehr.")

    try:
        orig_probe = probe_mod.probe(str(src))
    except Exception as exc:                          # noqa: BLE001
        raise ConvertError(f"Original nicht lesbar: {exc}") from exc
    if not orig_probe.ok:
        raise ConvertError(orig_probe.error or "Original nicht lesbar.")

    decision, reason = decide(orig_probe.codec_family, orig_probe.declared_kbps,
                               src.suffix, target)
    if decision == "skip":
        if reason == "upscale":
            raise ConvertSkip(
                "upscale",
                "Ziel wäre eine Qualitätsverbesserung (Upscaling) — abgelehnt.")
        raise ConvertSkip("already_target", "Datei liegt bereits im Zielformat.")

    _require_readable_tags(src)

    orig_duration = orig_probe.duration_s
    target_suffix = _LOSSLESS[target][0] if target in _LOSSLESS else \
        {TARGET_MP3_320: ".mp3", TARGET_AAC_256: ".m4a"}[target]
    new_path = _unique_target(src.parent, src.stem, target_suffix,
                              replaces=src if trash_original else None)

    tmp = src.with_name(f".{src.stem}.aqc-{uuid.uuid4().hex[:8]}{target_suffix}")
    try:
        if target == TARGET_MP3_320:
            _encode_mp3_320(src, tmp, orig_probe.sample_rate)
        elif target == TARGET_AAC_256:
            _encode_aac(src, tmp)
        else:
            _encode_lossless(src, tmp, target, probe_mod.source_bit_depth(str(src)))

        new_duration = probe_mod.probe(str(tmp)).duration_s
        if new_duration <= 0 or abs(new_duration - orig_duration) > max(1.0, orig_duration * 0.02):
            raise ConvertError(
                f"Neu kodierte Datei wirkt beschädigt (Dauer {new_duration:.1f}s "
                f"statt {orig_duration:.1f}s) — Original wurde nicht angefasst.")

        _transfer_tags(src, tmp, orig_probe, db_fallback, cfg)

        # Ab hier ist die neue Datei geprueft und vollstaendig -- erst jetzt
        # wird das Original beruehrt (bzw. bewusst NICHT, siehe trash_original).
        new_path = _put_in_place(tmp, new_path, src, trash_original)
    finally:
        _cleanup(tmp)

    st = os.stat(new_path)
    row = analyzer.analyse_file((str(new_path), st.st_size, st.st_mtime, cfg))
    row["file_origin"] = ""          # der Kaufvermerk im Kommentar gilt nur fuers Original
    return {"status": "converted", "old_path": str(src), "new_path": str(new_path),
            "row": row, "trashed": trash_original}


def _put_in_place(tmp: Path, target: Path, src: Path, trash_original: bool) -> Path:
    """Gibt der fertigen Datei ihren Namen, ohne je eine andere zu ueberschreiben, und legt
    das Original weg. Reihenfolge: erst liegt die neue Datei, dann geht das Original in
    den Papierkorb. Nur wenn beide gleich heissen (ALAC -> AAC in .m4a), umgekehrt; der
    fertige Ton bleibt dann auch bei einem Fehler liegen. Liefert den endgueltigen Pfad."""
    same_name = target.exists() and target.samefile(src)
    if trash_original and same_name:
        media.move_to_trash(str(src))
    for attempt in range(5):
        try:
            safewrite.move_new(tmp, target)
            break
        except FileExistsError:                  # inzwischen vergeben: naechster freier Name
            if attempt == 4:
                raise
            target = _unique_target(target.parent, src.stem, target.suffix)
        except OSError as exc:
            if not same_name:
                raise
            raise ConvertError(_rescued(tmp, target, exc)) from exc
    if trash_original and not same_name:
        try:
            media.move_to_trash(str(src))
        except BaseException:
            _cleanup(target)                     # Original liegt noch da, die Kopie muss weg
            raise
    return target


def _rescued(tmp: Path, target: Path, exc: Exception) -> str:
    """Das Original liegt schon im Papierkorb, die neue Datei liess sich nicht umbenennen:
    sie bekommt einen sichtbaren Namen, damit das Aufraeumen sie nicht loescht."""
    kept = target.with_name(f"{target.stem}-neu-{uuid.uuid4().hex[:6]}{target.suffix}")
    try:
        os.rename(tmp, kept)
    except OSError as err:
        return f"Neue Datei nicht abgelegt ({err}). Das Original liegt im Papierkorb."
    return (f"Neue Datei liegt unter \"{kept.name}\", der alte Name war nicht frei ({exc}). "
            "Das Original liegt im Papierkorb.")


def _unique_target(folder: Path, stem: str, suffix: str,
                   replaces: Path | None = None) -> Path:
    """Zielpfad, der noch frei ist -- wie rename._unique_target(), aber fuer
    einen Endungswechsel. 'replaces' = Quelle, die ersetzt wird: bei gleicher
    Endung (ALAC -> AAC in .m4a) zaehlt sie nicht als Kollision."""
    candidate = folder / f"{stem}{suffix}"
    n = 2
    while candidate.exists() and not (
            replaces is not None and candidate.name.casefold() == replaces.name.casefold()
            and candidate.samefile(replaces)):
        candidate = folder / f"{stem}-{n}{suffix}"
        n += 1
    return candidate


def _encode_mp3_320(src: Path, dst: Path, sample_rate: int = 0) -> None:
    """MP3 mit durchgehend 320 kbit/s. Bevorzugt ueber das eigene lame-
    Programm, sonst (oder bei einem Fehler dort) ueber ffmpeg."""
    lame = media.lame_path()
    if lame:
        try:
            _encode_mp3_lame(lame, src, dst, sample_rate)
            return
        except (ConvertError, OSError):
            # OSError: lame liess sich nicht starten (nicht ausfuehrbar, falsche
            # Architektur) -- auch dann ueber ffmpeg weiter.
            _cleanup(dst)
    _encode_mp3_ffmpeg(src, dst)


def _encode_mp3_ffmpeg(src: Path, dst: Path) -> None:
    # Rueckfall: libmp3lame ueber ffmpeg. Bei CBR 320 setzt LAME den Lowpass
    # fest auf ~20 kHz, `-cutoff` darueber wird ignoriert.
    cmd = [
        media.ffmpeg_path(), "-v", "error", "-y", "-nostdin",
        "-i", str(src),
        "-map", "0:a:0", "-map_metadata", "-1",
        "-c:a", "libmp3lame", "-b:a", "320k", "-compression_level", "0",
        "-id3v2_version", "0",
        str(dst),
    ]
    _run(cmd, dst)


def _mp3_rate(sample_rate: int) -> int:
    """Samplerate, die MP3 kennt (32/44,1/48 kHz): die Quelle, falls erlaubt,
    sonst die naechste passende Familie (Vielfache von 44,1 kHz -> 44,1 kHz,
    alles andere -> 48 kHz). Ohne das waehlt lame die Zielrate selbst."""
    if sample_rate in (32000, 44100, 48000):
        return sample_rate
    return 44100 if sample_rate and sample_rate % 44100 == 0 else 48000


def _encode_mp3_lame(lame: str, src: Path, dst: Path, sample_rate: int) -> None:
    """VBR V0 mit Mindest- UND Hoechstbitrate 320: jeder Frame hat 320 kbit/s
    (praktisch CBR), aber LAME wendet den VBR-Lowpass an und behaelt das
    Spektrum bis zur Nyquist-Frequenz (ffmpeg/CBR schneidet bei ~20 kHz ab).
    Danach steht im Kopf `Info` statt `Xing`, damit Player die Datei als CBR
    sehen. ffmpeg dekodiert, lame bekommt WAV ueber die Pipe."""
    dec = [
        media.ffmpeg_path(), "-v", "error", "-nostdin",
        "-i", str(src), "-map", "0:a:0", "-map_metadata", "-1",
        "-ac", "2", "-ar", str(_mp3_rate(sample_rate)),
        "-c:a", "pcm_s24le", "-f", "wav", "-",
    ]
    enc = [lame, "--quiet", "-V0", "-q", "0", "-b", "320", "-B", "320",
           "-", str(dst)]
    # ffmpegs stderr in eine Datei: eine Pipe, die erst nach lame gelesen wird,
    # laeuft bei defekten Quellen voll und beide warten aufeinander.
    err_file = tempfile.TemporaryFile()
    dec_proc = subprocess.Popen(dec, stdout=subprocess.PIPE, stderr=err_file)
    try:
        enc_proc = subprocess.Popen(enc, stdin=dec_proc.stdout,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        dec_proc.stdout.close()      # lame bekommt EOF, sobald ffmpeg fertig ist
        try:
            _, enc_err = enc_proc.communicate(timeout=_ENCODE_TIMEOUT_S)
            dec_proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            enc_proc.kill()
            raise ConvertError("lame hat nicht rechtzeitig geantwortet.")
    finally:
        dec_proc.kill()
        dec_proc.wait()
        err_file.seek(0)
        dec_err = err_file.read(4000)
        err_file.close()
    if enc_proc.returncode != 0 or not dst.is_file():
        raise ConvertError(
            enc_err.decode("utf-8", "replace").strip()[:300]
            or "lame konnte die Datei nicht kodieren.")
    if dec_proc.returncode != 0:
        raise ConvertError(
            dec_err.decode("utf-8", "replace").strip()[:300]
            or "ffmpeg konnte die Quelle nicht dekodieren.")
    _mark_cbr(dst)


def _mark_cbr(dst: Path) -> None:
    """Setzt das Kopf-Kennzeichen von `Xing` (VBR) auf `Info` (CBR). Der
    Audiostrom bleibt unveraendert; alle Frames haben ohnehin 320 kbit/s."""
    with open(dst, "r+b") as fh:
        head = fh.read(512)
        pos = head.find(b"Xing")
        if 0 < pos < 64:
            fh.seek(pos)
            fh.write(b"Info")


def _encode_aac(src: Path, dst: Path) -> None:
    """AAC-LC 256 kbit/s CBR in .m4a ueber media.encode_aac() -- derselbe Weg
    wie "Bitrate korrigieren" und calibrate: Apples Encoder ueber afconvert
    (Float-Eingang, kein Clipping lauter Quellen), sonst ffmpegs 'aac'. Tags
    und Cover kommen danach ueber _transfer_tags()."""
    try:
        media.encode_aac(src, dst, _AAC_KBPS, timeout=_ENCODE_TIMEOUT_S)
    except media.EncodeError as exc:
        raise ConvertError(str(exc)) from exc


def _encode_lossless(src: Path, dst: Path, fmt: str, bit_depth: int) -> None:
    cmd = [
        media.ffmpeg_path(), "-v", "error", "-y", "-nostdin",
        "-i", str(src),
        "-map", "0:a:0", "-map_metadata", "-1",
        *media.lossless_args(fmt, bit_depth),
        str(dst),
    ]
    _run(cmd, dst)
    if fmt == "wav":
        media.plain_wav_header(dst)


def _run(cmd: list[str], dst: Path) -> None:
    result = subprocess.run(cmd, capture_output=True, timeout=_ENCODE_TIMEOUT_S)
    if result.returncode != 0 or not dst.is_file():
        raise ConvertError(
            result.stderr.decode("utf-8", "replace").strip()[:300]
            or "ffmpeg konnte die Datei nicht konvertieren.")


_DB_FIELD_MAP = {
    "artist": "artist", "title": "title", "album": "album",
    "album_artist": "album_artist", "composer": "composer", "genre": "genre",
    "comment": "comment", "label": "label", "remixer": "remixer",
}


def _transfer_tags(src: Path, dst: Path, orig_probe, db_fallback: dict | None,
                   cfg: dict | None = None) -> None:
    """Metadaten und Cover von 'src' (bzw. der DB-Zeile als Rueckfallebene)
    auf 'dst' (die neu kodierte, noch namenlose Zieldatei) uebertragen.

    Sonderfall WAV <-> AIFF: beide sind ID3-Container mit demselben
    Wrapper-Prinzip (mutagen.wave.WAVE / mutagen.aiff.AIFF) -- hier wird
    zuerst das GESAMTE Tag-Objekt der Quelle uebernommen, damit unbekannte
    Frames (GEOB/PRIV, Serato-/Rekordbox-Cuepunkte) erhalten bleiben. Danach
    ueberschreiben die generischen Feld-Writes unten gezielt die
    normalisierten Felder -- GEOB/PRIV bleiben davon unberuehrt, write_tags()
    setzt/loescht nur benannte Frames.

    Tonart: der Wert aus der Datei unveraendert (key_raw, dieselbe
    Schreibweise wie im Original), sonst aus der DB-Zeile (Camelot) in der
    eingestellten Schreibweise (tags.key_file_value()). Stimmung: nur aus der
    Datei (tags.read_mood()) -- ins Ziel kommt nur, was das Original schon
    traegt, die Analyse schreibt die Stimmung ausschliesslich nach Einstellung.

    Fuer jede andere Quelle/Ziel-Kombination gibt es nichts zu bruecken:
    AAC/ALAC/FLAC-Container kennen kein GEOB/PRIV (ID3-exklusiv), und eine
    MP3/AAC-Quelle -> verlustfreies Ziel ist ohnehin durch die Upscale-Regel blockiert,
    bevor diese Funktion ueberhaupt aufgerufen wird.
    """
    if _id3_wrapper(src) and _id3_wrapper(dst):
        _bridge_id3(src, dst)

    try:
        extra = tags_mod.read_extra_strict(str(src)) or {}
    except Exception as exc:                           # noqa: BLE001
        raise ConvertError(f"Die Tags der Datei lassen sich nicht lesen, sie gingen verloren ({exc}). "
                           "Original wurde nicht angefasst.") from exc
    fallback = db_fallback or {}

    def pick(key: str, probe_value: str = "") -> str:
        value = probe_value or extra.get(key) or ""
        if not value and key in _DB_FIELD_MAP:
            value = fallback.get(_DB_FIELD_MAP[key]) or ""
        return value

    year = extra.get("year") or 0
    if not year:
        year = fallback.get("year") or 0
    bpm = extra.get("bpm") or 0.0
    if not bpm:
        bpm = fallback.get("bpm") or 0.0
    track_no = extra.get("track_no") or 0
    if not track_no:
        track_no = fallback.get("track_no") or 0
    track_total = extra.get("track_total") or 0
    if not track_total:
        track_total = fallback.get("track_total") or 0

    key = (extra.get("key_raw") or "").strip()
    if not key and fallback.get("key"):
        key = tags_mod.key_file_value(fallback["key"], cfg or {})

    fields = {
        "artist": pick("artist", orig_probe.artist),
        "title": pick("title", orig_probe.title),
        "album": pick("album", orig_probe.album),
        "album_artist": pick("album_artist"),
        "composer": pick("composer"),
        "remixer": pick("remixer"),
        "label": pick("label"),
        "genre": pick("genre"),
        "year": year,
        "bpm": bpm,
        "comment": pick("comment"),
        "track_no": track_no,
        "track_total": track_total,
    }
    if key:
        fields["key"] = key
    mood = tags_mod.read_mood(str(src))
    if mood:
        fields["mood"] = mood
    tags_mod.write_tags(str(dst), fields)

    cover = tags_mod.read_cover(str(src))
    if cover is not None:
        data, mime = cover
        tags_mod.write_cover(str(dst), data, mime)


def _require_readable_tags(src: Path) -> None:
    """Bricht ab, wenn sich die Tags von 'src' nicht lesen lassen. tags.read_extra() und
    read_cover() melden dann nur "leer": die neue Datei stuende ohne Tags, Cover und
    Cue-Punkte da, waehrend das Original im Papierkorb liegt. Gar keine Tags sind in Ordnung."""
    from mutagen.flac import FLAC
    from mutagen.id3 import ID3, ID3NoHeaderError
    from mutagen.mp4 import MP4
    suffix = src.suffix.lower()
    reader = _id3_wrapper(src) or {".flac": FLAC, ".mp3": ID3, ".m4a": MP4, ".mp4": MP4}.get(suffix)
    try:
        if suffix == ".aac":            # MP4-Container oder rohes AAC (ADTS), das nur ID3 traegt
            with open(src, "rb") as fh:
                reader = MP4 if fh.read(12)[4:8] == b"ftyp" else ID3
        if reader:
            reader(str(src))
    except ID3NoHeaderError:
        pass
    except Exception as exc:                           # noqa: BLE001
        raise ConvertError("Die Tags der Datei lassen sich nicht lesen, sie gingen beim "
                           f"Konvertieren verloren ({exc}). Original wurde nicht angefasst.") from exc


def _id3_wrapper(path: Path):
    """mutagen-Klasse fuer ID3 im WAV-/AIFF-Container, sonst None."""
    from mutagen.aiff import AIFF
    from mutagen.wave import WAVE
    return {".wav": WAVE, ".aiff": AIFF, ".aif": AIFF, ".aifc": AIFF}.get(path.suffix.lower())


def _bridge_id3(src: Path, dst: Path) -> None:
    """Uebernimmt das komplette ID3-Tag-Objekt wortwoertlich zwischen WAV und
    AIFF, damit GEOB/PRIV (Serato-/Rekordbox-Cuepunkte) erhalten bleiben --
    dieselbe "ganzes Objekt umladen"-Idee wie rewrite.py, nur ueber die
    Wrapper-Klassengrenze hinweg."""
    source_tags = _id3_wrapper(src)(str(src))
    if source_tags.tags is None or len(source_tags.tags) == 0:
        return
    audio = _id3_wrapper(dst)(str(dst))
    if audio.tags is None:
        audio.add_tags()
    for frame in list(source_tags.tags.values()):
        audio.tags.add(frame)
    audio.save(padding=lambda info: 0)


def _cleanup(tmp: Path) -> None:
    try:
        if tmp.is_file():
            tmp.unlink()
    except OSError:
        pass
