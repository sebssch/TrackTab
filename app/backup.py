"""
Datenbank-Backups: automatisch (hoechstens eins pro Kalendertag beim Start
jedes CLI-Befehls, dazu zusaetzlich jedes Mal beim Beenden von 'serve()')
und manuell (Export an einen beliebigen Ort, Wiederherstellung ueber die
Oberflaeche oder CLI).

Ein Backup ist ein 'VACUUM INTO'-Abzug von quality.db, kein rohes
Datei-Kopieren -- das liefert ein sauberes, konsistentes Abbild auch wenn
irgendwo noch eine Verbindung offen ist, statt eine halbgeschriebene Kopie
zu riskieren.

Die automatischen Backups in backup_dir() werden gepackt abgelegt
(quality-<zeit>.db.zst, ohne zstd-Modul .db.gz). An echtem Material: 190 MB
-> 40 MB in 0,5 s (gzip: 61 MB, 1,2 s) -- die Tabellen bestehen grossteils
aus JSON. Ein manueller Export (create_backup(dest=...)) bleibt eine
ungepackte .db, die sich ohne TrackTab oeffnen laesst. restore_backup() nimmt
beides und erkennt die Packart an den Kopfbytes, nicht an der Endung. Aeltere
ungepackte Backups (.db) zaehlen weiter mit und altern regulaer heraus.
"""
from __future__ import annotations

import gzip
import os
import re
import shutil
import sqlite3
import time
from pathlib import Path

try:                                    # ab Python 3.14
    from compression import zstd as _zstd
except ImportError:                     # pragma: no cover - aeltere Laufzeit
    _zstd = None

from . import __version__
from . import config as cfgmod
from . import db as db_mod
from . import errlog

_NAME_PREFIX = "quality-"
_PACK_EXT = ".zst" if _zstd is not None else ".gz"
_NAME_FMT = _NAME_PREFIX + "%Y%m%d-%H%M%S.db"
_DAY_LEN = len(_NAME_PREFIX) + 8   # ".../quality-JJJJMMTT" -- Tagesteil des Namens
_SUFFIXES = (".db", ".db.zst", ".db.gz")

_ZSTD_MAGIC = b"\x28\xb5\x2f\xfd"
_GZIP_MAGIC = b"\x1f\x8b"
_COPY_BUF = 1 << 20
_SPARE_BYTES = 1 << 30                # bleibt beim Entpacken frei


def backup_dir(cfg: dict | None = None) -> Path:
    cfg = cfg or cfgmod.load()
    d = cfgmod.resolve(cfg.get("backup_path", "backup"))
    d.mkdir(parents=True, exist_ok=True)
    return d


def list_backups(cfg: dict | None = None) -> list[Path]:
    """Aelteste zuerst -- der Dateiname ist chronologisch sortierbar (gepackte
    und ungepackte gemischt, die Endung steht hinter dem Zeitstempel)."""
    return sorted(p for p in backup_dir(cfg).glob(f"{_NAME_PREFIX}*")
                  if p.is_file() and p.name.endswith(_SUFFIXES))


# Nur, was TrackTab selbst angelegt hat: ein von Hand gespeichertes Backup liegt oft im
# selben Ordner und hiess bis 2.6.0 in der Vorgabe genauso ("quality-<zeit>.db").
_AUTO_NAME = re.compile(r"quality-\d{8}-\d{6}(-vor-wiederherstellung)?\.db\.(zst|gz)")


# Kennzeichen im Namen der Sicherung vor einer Wiederherstellung: sie ist der
# Rueckweg und darf nicht von der naechsten Sicherung derselben Stunde
# verdraengt werden (siehe _to_keep(hourly=True)).
_RESTORE_MARK = "-vor-wiederherstellung"


def _auto_name(mark: str = "") -> str:
    name = time.strftime(_NAME_FMT)
    if mark:
        name = name.removesuffix(".db") + mark + ".db"
    return name + _PACK_EXT


def _pack(src: Path, dest: Path) -> None:
    """Packt 'src' nach 'dest' (zstd bzw. gzip je nach Endung von 'dest').
    Ueber eine Temp-Datei, damit nie ein halb geschriebenes Backup unter dem
    endgueltigen Namen liegt."""
    tmp = dest.with_name(f".{dest.name}.tmp")
    try:
        with open(src, "rb") as fin:
            if dest.name.endswith(".zst"):
                if _zstd is None:
                    raise RuntimeError("zstd ist in dieser Python-Version nicht verfügbar")
                fout = _zstd.open(tmp, "wb")
            else:
                fout = gzip.open(tmp, "wb", compresslevel=1)
            with fout:
                shutil.copyfileobj(fin, fout, _COPY_BUF)
        cfgmod.fsync_file(tmp)                  # danach raeumt prune_backups() aeltere weg
        os.replace(tmp, dest)
    finally:
        tmp.unlink(missing_ok=True)


def _unpack_to(source: Path, dest: Path) -> None:
    """Schreibt den Inhalt von 'source' ungepackt nach 'dest'. Packart nach
    Kopfbytes -- eine umbenannte oder ungepackte Datei funktioniert genauso."""
    with open(source, "rb") as f:
        head = f.read(4)
    if head.startswith(_ZSTD_MAGIC):
        if _zstd is None:
            raise ValueError("Backup ist mit zstd gepackt, das diese Python-Version nicht kennt")
        opener = lambda: _zstd.open(source, "rb")    # noqa: E731
    elif head.startswith(_GZIP_MAGIC):
        opener = lambda: gzip.open(source, "rb")     # noqa: E731
    else:
        shutil.copyfile(source, dest)
        return
    room = shutil.disk_usage(dest.parent).free - _SPARE_BYTES
    try:
        with opener() as fin, open(dest, "wb") as fout:
            while block := fin.read(_COPY_BUF):
                room -= len(block)
                if room < 0:                      # auch eine praeparierte Datei fuellt die Platte nicht
                    raise ValueError("zu wenig Platz auf der Festplatte")
                fout.write(block)
    except Exception as exc:                          # noqa: BLE001
        # Kaputte/abgeschnittene Datei: zstd und gzip/zlib werfen je eigene
        # Fehlerklassen -- fuer den Aufrufer zaehlt nur "kein gueltiges Backup".
        dest.unlink(missing_ok=True)
        raise ValueError(f"Backup lässt sich nicht entpacken: {exc}") from exc


def _db_path(cfg: dict) -> Path:
    return cfgmod.resolve(cfg["db_path"])


def create_backup(cfg: dict | None = None, dest: str | Path | None = None,
                  mark: str = "") -> Path:
    """
    Erstellt einen Snapshot der aktuellen Datenbank per VACUUM INTO.
    Ohne 'dest' landet er gepackt mit Zeitstempel im Namen in backup_dir()
    (fuer die automatische Rotation); mit 'dest' ist es ein manueller Export
    irgendwo hin -- ungepackt, und er zaehlt bewusst nicht zur Rotation.
    """
    cfg = cfg or cfgmod.load()
    src = _db_path(cfg)
    if dest is not None:
        dest = Path(dest)
        if _is_live(dest, src):
            raise ValueError("Das ist die laufende Datenbank von TrackTab. "
                             "Bitte einen anderen Namen oder Ordner wählen.")
        dest.parent.mkdir(parents=True, exist_ok=True)
        # Eine vorhandene Datei weicht erst dem fertigen Export.
        raw = dest.with_name(f".{dest.name}.vacuum")
        raw.unlink(missing_ok=True)
        try:
            _vacuum_into(src, raw)
            cfgmod.fsync_file(raw)
            os.replace(raw, dest)
        finally:
            raw.unlink(missing_ok=True)
        return dest
    dest = backup_dir(cfg) / _auto_name(mark)
    raw = dest.with_name(f".{dest.name}.vacuum")
    raw.unlink(missing_ok=True)
    try:
        _vacuum_into(src, raw)
        _pack(raw, dest)
    finally:
        raw.unlink(missing_ok=True)
    return dest


def _is_live(path: Path, live: Path) -> bool:
    """Zeigt 'path' auf die laufende Datenbank oder eine ihrer Begleitdateien? Auch ueber
    einen Verweis oder in anderer Schreibweise (das Laufwerk unterscheidet meist kein A und a)."""
    for suffix in ("", "-wal", "-shm", ".lock"):
        own = live.with_name(live.name + suffix)
        if db_mod.path_norm_key(os.path.realpath(path)) == db_mod.path_norm_key(os.path.realpath(own)):
            return True
        try:
            if os.path.samefile(path, own):
                return True
        except OSError:                          # eine der beiden gibt es nicht
            pass
    return False


def _vacuum_into(src: Path, dest: Path) -> None:
    conn = sqlite3.connect(str(src))
    try:
        conn.execute("VACUUM INTO ?", (str(dest),))
    finally:
        conn.close()


def _to_keep(backups: list[Path], keep: int, keep_days: int,
             prefix: str = _NAME_PREFIX, hourly: bool = False) -> set[Path]:
    """Welche Backups bleiben (backups: aelteste zuerst, Namen
    '<prefix>JJJJMMTT-...'). Dieselbe Regel gilt fuer Rekordbox' master.db
    (rekordbox._prune_backups(), eigener prefix).

    Zwei Stufen:
    - die juengsten 'keep', egal von welchem Tag;
    - dazu je das letzte Backup der juengsten 'keep_days' Tage, an denen es
      ueberhaupt eines gibt.

    hourly=True (quality.db): in der ersten Stufe zaehlt je Stunde nur das
    letzte. Beim Beenden entsteht immer eines -- wer die App zehnmal in zehn
    Minuten startet, hatte sonst zehn fast gleiche Staende und keinen von
    vorhin. Eine Sicherung vor einer Wiederherstellung zaehlt fuer sich.

    Die zweite Stufe gibt es, weil bei JEDEM Beenden ein Backup entsteht:
    nach ein paar Sitzungen (an einem regen Tag schnell erreicht) waeren sonst
    alle Plaetze mit dem Stand von heute belegt. Faellt ein Schaden erst
    spaeter auf (versehentlich aufgeraeumt, falsches Backup eingespielt), gab
    es keinen aelteren Stand mehr. Gezaehlt werden Tage MIT Backup, nicht
    Kalendertage -- wer die App einen Monat nicht oeffnet, verliert dadurch
    nichts.
    """
    young = backups
    if hourly:
        last_of_hour: dict[str, Path] = {}
        for p in backups:                       # aufsteigend: der letzte gewinnt
            key = p.name if _RESTORE_MARK in p.name else p.name[len(prefix):len(prefix) + 11]
            last_of_hour[key] = p
        young = sorted(last_of_hour.values())
    kept = set(young[-max(1, keep):])                    # nie alle, auch bei unsinniger Einstellung
    if keep_days > 0:
        last_of_day: dict[str, Path] = {}
        for p in backups:                       # aufsteigend: der letzte gewinnt
            last_of_day[p.name[len(prefix):len(prefix) + 8]] = p
        for day in sorted(last_of_day)[-keep_days:]:
            kept.add(last_of_day[day])
    return kept


def prune_backups(cfg: dict | None = None, protect: Path | None = None) -> int:
    """Raeumt die automatischen Backups auf: es bleiben die juengsten
    backup_keep und je eines pro Tag fuer backup_keep_days Tage (siehe
    _to_keep()). protect = die eben geschriebene: steht die Uhr falsch, traegt sie einen
    alten Namen und fiele sonst sofort wieder weg."""
    cfg = cfg or cfgmod.load()
    backups = [p for p in list_backups(cfg) if _AUTO_NAME.fullmatch(p.name)]
    kept = _to_keep(backups, int(cfg.get("backup_keep", 3)),
                    int(cfg.get("backup_keep_days", 3)), hourly=True)
    excess = [p for p in backups if p not in kept and p != protect]
    for p in excess:
        p.unlink(missing_ok=True)
    return len(excess)


def maybe_auto_backup(cfg: dict | None = None) -> Path | None:
    """
    Hoechstens ein automatisches Backup pro Kalendertag -- sonst waeren die
    Plaetze bei mehreren Starts am selben Tag im Nu weg und es gaebe kaum
    Historie ueber mehrere Tage. Wird beim Start jedes CLI-Befehls geprueft.
    """
    cfg = cfg or cfgmod.load()
    if not _db_path(cfg).exists():
        return None   # nichts zu sichern (frische Installation)
    today = time.strftime("%Y%m%d")
    existing = list_backups(cfg)
    if any(p.name[len(_NAME_PREFIX):_DAY_LEN] == today for p in existing):
        return None
    path = create_backup(cfg)
    prune_backups(cfg, path)
    return path


def backup_on_close(cfg: dict | None = None) -> Path | None:
    """
    Backup beim Beenden von 'serve()' -- anders als maybe_auto_backup() NICHT
    auf eins pro Kalendertag begrenzt, weil genau das Schliessen (Server-Stop,
    Cmd+Q/Dock/'/api/quit' der gepackten App) der Zeitpunkt ist, an dem der
    Nutzer den aktuellen Stand gesichert haben will -- auch bei mehreren
    Sitzungen am selben Tag. Gleich danach raeumt prune_backups() auf: von
    mehreren Sicherungen derselben Stunde bleibt die letzte.
    """
    cfg = cfg or cfgmod.load()
    if not _db_path(cfg).exists():
        return None   # nichts zu sichern (frische Installation)
    path = create_backup(cfg)
    prune_backups(cfg, path)
    return path


class NewerBackup(ValueError):
    """Der Stand stammt aus einer neueren TrackTab-Version als dieser."""

    def __init__(self, version: str) -> None:
        super().__init__(f"Das Backup stammt aus einer neueren TrackTab-Version ({version}). "
                         "Bitte zuerst TrackTab aktualisieren.")
        self.version = version


# Meldungen von quick_check, die nur den Inhalt gegen das Schema betreffen. Die Datei
# selbst ist dann heil; ein Backup deswegen abzulehnen, naehme dem Nutzer den Rueckweg.
_SCHEMA_NOTES = ("NULL value in", "CHECK constraint failed", "NUMERIC value in", "TEXT value in",
                 "non-INT value in", "non-TEXT value in", "non-BLOB value in")


def _validate(path: Path) -> None:
    """Prueft eine Datei, bevor sie als Datenbank eingespielt wird -- ein klarer
    Fehler ist besser als eine kaputte quality.db. quick_check liest dafuer jede
    Seite: ein Schaden in einer anderen Tabelle fiele sonst nicht auf. Lehnt auch
    Staende aus einer neueren Version ab: deren Felder kennt diese nicht und
    wuerde sie beim naechsten Speichern verlieren. Es zaehlt, wer zuletzt damit
    gearbeitet hat: eigene Sicherungen nach einem Downgrade gehen."""
    try:
        conn = sqlite3.connect(str(path))
        try:
            conn.execute("PRAGMA trusted_schema = OFF")
            # TrackTab legt keine an. Ein Trigger liefe bei jedem spaeteren Schreiben mit.
            if conn.execute("SELECT 1 FROM sqlite_master WHERE type IN ('trigger', 'view')").fetchone():
                raise ValueError("Die Datei enthält Trigger oder Sichten, die nicht von TrackTab stammen.")
            damage = [r[0] for r in conn.execute("PRAGMA quick_check")
                      if r[0] != "ok" and not str(r[0]).startswith(_SCHEMA_NOTES)]
            if damage:
                raise ValueError(f"Die Datenbank darin ist beschädigt: {str(damage[0])[:200]}")
            conn.execute("SELECT COUNT(*) FROM files")
            version = db_mod.writer_version(conn)
        finally:
            conn.close()
    except sqlite3.Error as exc:
        raise ValueError(f"Keine gültige Datenbank: {exc}") from exc
    if db_mod.version_key(version) > db_mod.version_key(__version__):
        raise NewerBackup(version)


# So lange wartet das Einspielen auf einen Schreiber in diesem Prozess.
_SWAP_WAIT_S = 10.0
# SQLite-Fehler, bei denen sich in die bisherige Datei nicht mehr schreiben laesst:
# READONLY (andere Seitengroesse), CORRUPT, NOTADB.
_UNUSABLE = (8, 11, 26)


def _swap_in(staged: Path, dest: Path) -> None:
    """Inhalt von 'staged' an die Stelle von 'dest' bringen, ganz oder gar nicht.

    Nicht per os.replace(): eine noch offene Verbindung schriebe in die entfernte Datei
    weiter (ihre Aenderung waere ohne Fehlermeldung weg), und bricht der Prozess vor dem
    Loeschen des alten -wal ab, wendet SQLite es auf den neuen Stand an. Die Backup-Funktion
    von SQLite schreibt in einer Transaktion in dieselbe Datei. Getauscht wird nur, wenn die
    bisherige Datei selbst kaputt ist."""
    if dest.exists():
        try:
            _copy_into(staged, dest)
            return
        except sqlite3.DatabaseError as exc:
            if (getattr(exc, "sqlite_errorcode", 0) & 0xFF) not in _UNUSABLE:
                raise
    # Erst das WAL der alten Datei weg, dann tauschen: nie umgekehrt.
    for suffix in ("-wal", "-shm"):
        dest.with_name(dest.name + suffix).unlink(missing_ok=True)
    cfgmod.fsync_file(staged)
    os.replace(staged, dest)


def _copy_into(staged: Path, dest: Path) -> None:
    until = time.monotonic() + _SWAP_WAIT_S

    def waiting(status: int, _left: int, _total: int) -> None:
        # Connection.backup() versucht es bei BUSY/LOCKED sonst ohne Ende.
        if status in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED) and time.monotonic() > until:
            raise db_mod.DatabaseInUse()

    src = sqlite3.connect(str(staged))
    try:
        conn = sqlite3.connect(str(dest), timeout=1.0)
        try:
            src.backup(conn, progress=waiting, sleep=0.1)
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")     # nur Aufraeumen, darf ausfallen
        finally:
            conn.close()
    finally:
        src.close()


def restore_backup(source: str | Path, cfg: dict | None = None) -> Path | None:
    """
    Spielt ein Backup als aktuelle Datenbank ein. Der bisherige Stand wird
    vorher selbst weggesichert (Rueckgabewert) -- eine Wiederherstellung soll
    sich noetigenfalls wieder rueckgaengig machen lassen. db.DatabaseInUse, solange
    ein anderer Prozess die Datenbank benutzt.
    """
    cfg = cfg or cfgmod.load()
    source = Path(source)
    if not source.is_file():
        raise FileNotFoundError(f"Backup nicht gefunden: {source}")
    dest = _db_path(cfg)
    dest.parent.mkdir(parents=True, exist_ok=True)
    # Erst entpacken und pruefen, dann die aktuelle DB anfassen. Die Temp-Datei
    # liegt neben quality.db, damit os.replace() in _swap_in() atomar bleibt.
    staged = dest.with_name(f".{dest.name}.restore")
    staged.unlink(missing_ok=True)
    try:
        _unpack_to(source, staged)
        _validate(staged)

        safety = None
        with db_mod.exclusive_use(dest):
            if dest.exists():
                try:
                    safety = create_backup(cfg, mark=_RESTORE_MARK)
                except sqlite3.Error:
                    # Die aktuelle Datenbank ist selbst nicht sauber lesbar (z.B.
                    # beschaedigt) -- genau dann darf die Sicherung nicht an einem
                    # VACUUM scheitern. Die Bytes roh (gepackt) aufzuheben ist dann
                    # die einzige Moeglichkeit, den alten Stand zu behalten.
                    safety = backup_dir(cfg) / _auto_name(_RESTORE_MARK)
                    _pack(dest, safety)
                prune_backups(cfg, safety)
            _swap_in(staged, dest)
    finally:
        for leftover in (staged, staged.with_name(staged.name + "-wal"),
                         staged.with_name(staged.name + "-shm")):
            leftover.unlink(missing_ok=True)
    # Der eingespielte Stand kann ein aelteres Schema haben -- die einmalige
    # Einrichtung je Prozess muss ihn deshalb erneut sehen.
    db_mod.forget_setup(dest)
    # Der Merker gehoert zur ersetzten Datenbank: bliebe er liegen, gaelte der
    # eingespielte Stand als schon geprueft (server._recheck_tags_if_new()).
    from . import taganomaly
    try:
        taganomaly.marker_path(cfg).unlink(missing_ok=True)
    except OSError as exc:
        errlog.quiet("Merker der Tag-Pruefung loeschen", exc)
    return safety
