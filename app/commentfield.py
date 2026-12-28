"""
Kommentar-Feld nach Muster ("{key} - {bpm} - {energy} - {comment}").

Eine Stelle entscheidet, wie der Kommentar eines Tracks lauten soll: plan(). Die
Analysen (after_analysis()), der Scan (complete_paths()), die Auffaelligkeit
"Kommentar passt nicht zum Muster" samt Vorschau (plan_map()) und das Beispiel in den
Einstellungen (preview()) rechnen alle damit.

Regeln (Nutzervorgaben):
- Geschrieben wird, was da ist: ein Platzhalter ohne Wert entfaellt samt Trennzeichen,
  kommt der Wert spaeter dazu, wird der Eintrag ergaenzt.
- Markierungen ("---", "---MIXTAPE", cfg["comment_markers"]) und Tracks bestimmter
  Genres (cfg["comment_skip_genres"]) bleiben unberuehrt.
- Eigener Text geht nie still verloren: {comment} setzt ihn ein. Fehlt {comment} im
  Muster, bleiben Tracks mit eigenem Text unveraendert.
- "Energy 7" stammt von Mixed In Key und hat eine andere Skala als die Energie von
  TrackTab: nie als {energy} deuten, nur {energy_mik} schreibt es.
- Ignorierte Tracks (Code CODE in ignored_issues, dazu ausgeblendete) schreibt auch
  keine Analyse. Das Ignorieren ueberlebt ein geaendertes Muster.

Der zuletzt geschriebene Eintrag steht in der Tabelle 'comment_entry'. Steht er noch
genau so in der Datei, ist damit bekannt, was eigener Text ist und was Werte sind --
auch bei Genre, Jahr oder Stimmung und nach einem geaenderten Muster. Sonst (von aussen
geaendert, von Mixed In Key geschrieben) werden die Werte am Anfang und Ende erkannt.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from functools import lru_cache

from . import errlog
from . import tags as tags_mod

CODE = "comment_pattern"

# Beschreibungen sind UI-Text (Hilfe im Einstellungs-Dialog), deshalb mit Umlauten.
PLACEHOLDERS: tuple[tuple[str, str], ...] = (
    ("key", "Tonart, z. B. 8A"),
    ("bpm", "Tempo, z. B. 128"),
    ("energy", "Energie von TrackTab, z. B. E7"),
    ("energy_mik", "Energie von Mixed In Key (andere Skala), z. B. Energy 7"),
    ("mood", "Stimmung, z. B. Party, Happy"),
    ("genre", "Genre"),
    ("year", "Erscheinungsjahr"),
    ("comment", "eigener Text, der schon im Kommentar steht"),
)
KEYS = tuple(k for k, _ in PLACEHOLDERS)
DEFAULT_PATTERN = "{key} - {bpm} - {energy} - {comment}"
MODES = ("keep", "update")

_PLACEHOLDER_RE = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")
# Trennzeichen im Muster. Striche und Schraegstriche nur mit Leerzeichen: "Drum-n-Bass"
# oder "AC/DC" im eigenen Text duerfen beim Einlesen nicht zerfallen.
_SEP_RE = re.compile(r"\s+[-–—|/·•]+\s+|\s*[,;]\s+")
_BASE_SEP = " - "
_BPM_RE = re.compile(r"^\d{2,3}(?:[.,]\d)?$")
_ENERGY_RE = re.compile(r"^E(?:10|[1-9])$")
_MIK_RE = re.compile(r"^energy\s*(10|[1-9])$", re.IGNORECASE)


# ── Muster ────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Part:
    key: str            # Platzhalter oder "" = fester Text
    before: str = ""    # Text direkt davor/dahinter ("({year})"); fester Text steht in before
    after: str = ""


@dataclass(frozen=True)
class Pattern:
    parts: tuple[Part, ...]
    seps: tuple[str, ...]          # seps[i] steht zwischen parts[i] und parts[i + 1]
    split_re: re.Pattern

    @property
    def keys(self) -> frozenset:
        return frozenset(p.key for p in self.parts if p.key)


def validate_pattern(pattern: str) -> str:
    """Prueft ein Muster aus dem Einstellungs-Dialog, leer = kein Eintrag. Wirft
    ValueError mit einem Text, den der Dialog direkt anzeigen kann."""
    text = " ".join(str(pattern or "").split())
    if text:
        _compile(text)
    return text


@lru_cache(maxsize=32)
def _compile(text: str) -> Pattern:
    names = [m.lower() for m in _PLACEHOLDER_RE.findall(text)]
    unknown = [n for n in names if n not in KEYS]
    if unknown:
        raise ValueError(f"Kommentar-Muster: unbekannte Platzhalter {', '.join('{' + u + '}' for u in unknown)}. "
                         f"Erlaubt sind {', '.join('{' + k + '}' for k in KEYS)}.")
    if not set(names) - {"comment"}:
        raise ValueError("Kommentar-Muster: mindestens ein Platzhalter außer {comment}, z. B. {key} - {bpm}.")
    twice = sorted({n for n in names if names.count(n) > 1})
    if twice:
        raise ValueError(f"Kommentar-Muster: {{{twice[0]}}} darf nur einmal vorkommen.")
    parts: list[Part] = []
    seps: list[str] = []
    for segment, sep in _segments(text):
        found = _PLACEHOLDER_RE.findall(segment)
        if len(found) > 1:
            raise ValueError("Kommentar-Muster: Zwischen zwei Platzhaltern muss ein Trennzeichen stehen, "
                             "z. B. „ - “, „ | “ oder „, “.")
        # Auch "{key} -" am Rand: ohne Leerzeichen dahinter ist es kein Trennzeichen und
        # stuende als Rest im Kommentar.
        if not segment.strip() or re.search(r"^[-–—|/·•,;]+(\s|$)|(^|\s)[-–—|/·•,;]+$|[,;]$", segment):
            raise ValueError("Kommentar-Muster: Am Anfang, am Ende und doppelt sind Trennzeichen nicht erlaubt.")
        if found:
            m = _PLACEHOLDER_RE.search(segment)
            if found[0].lower() == "comment" and segment != m.group(0):
                raise ValueError("Kommentar-Muster: {comment} muss für sich zwischen Trennzeichen stehen.")
            parts.append(Part(found[0].lower(), segment[:m.start()], segment[m.end():]))
        else:
            parts.append(Part("", segment))
        if sep is not None:
            seps.append(sep)
    alternatives = sorted({re.escape(s) for s in seps} | {re.escape(_BASE_SEP)}, key=len, reverse=True)
    return Pattern(tuple(parts), tuple(seps), re.compile("|".join(alternatives)))


def _segments(text: str):
    """(Teil, folgendes Trennzeichen oder None) -- Trennzeichen nur ausserhalb von {}."""
    pos = 0
    for m in _SEP_RE.finditer(text):
        yield text[pos:m.start()], m.group(0)
        pos = m.end()
    yield text[pos:], None


def pattern_of(cfg: dict) -> Pattern | None:
    """Das eingestellte Muster, None = aus (oder von Hand kaputt in die Datei geschrieben)."""
    text = " ".join(str(cfg.get("comment_pattern") or "").split())
    if not text:
        return None
    try:
        return _compile(text)
    except ValueError:
        return None


# ── Ausnahmen ─────────────────────────────────────────────────────────────

def _marker_form(text: str) -> str:
    """Vergleichsform einer Markierung: Zahl der Striche, Leerzeichen und
    Gross-/Kleinschreibung zaehlen nicht ("--- Mixtape" = "---MIXTAPE")."""
    return " ".join(re.sub(r"^\s*[-–—]+\s*", "-", str(text or "")).split()).casefold()


def is_marker(cfg: dict, comment: str) -> bool:
    """Steht hier eine erlaubte Markierung? Eine mit Wort gilt auch mit Zusatz dahinter
    ("---MIXTAPE Vol. 2"), eine nur aus Strichen nur allein."""
    form = _marker_form(comment)
    marks = {_marker_form(m) for m in cfg.get("comment_markers") or []} - {""}
    return form in marks or any(form.startswith(m) and not form[len(m)].isalpha()
                                for m in marks if m != "-" and len(form) > len(m))


def _word_marker(cfg: dict) -> str:
    """Erste Markierung mit Wort -- der Vorschlag fuer lange Mixe ohne Kommentar."""
    return next((str(m).strip() for m in cfg.get("comment_markers") or [] if re.search(r"\w", str(m))), "")


def skips_genre(cfg: dict, genre: str) -> bool:
    name = str(genre or "").strip().casefold()
    return bool(name) and name in {str(g).strip().casefold() for g in cfg.get("comment_skip_genres") or []}


# ── Werte ─────────────────────────────────────────────────────────────────

def values(cfg: dict, key: str = "", bpm=0, energy=0, mik=0, mood: str = "",
           genre: str = "", year=0) -> dict[str, str]:
    """Fertig formatierte Werte aller Platzhalter ausser {comment}, "" = unbekannt.
    key ist Camelot (files.key); was dort nicht als Tonart erkannt ist, zaehlt nicht."""
    def number(v) -> float:
        try:
            return float(v or 0)
        except (TypeError, ValueError):
            return 0.0
    tempo, level, mik_level, y = round(number(bpm)), round(number(energy)), round(number(mik)), int(number(year))
    return {
        "key": tags_mod.key_file_value(key, cfg) if key in tags_mod.KEY_TABLE else "",
        "bpm": str(tempo) if tempo > 0 else "",
        "energy": f"E{level}" if 1 <= level <= 10 else "",
        "energy_mik": f"Energy {mik_level}" if 1 <= mik_level <= 10 else "",
        "mood": str(mood or "").strip(),
        "genre": str(genre or "").strip(),
        "year": str(y) if y > 0 else "",
    }


# ── Vorhandenen Kommentar lesen ───────────────────────────────────────────

def _kind(token: str) -> str:
    if _ENERGY_RE.match(token):
        return "energy"
    if _MIK_RE.match(token):
        return "energy_mik"
    if tags_mod.normalize_key(token) in tags_mod.KEY_TABLE:
        return "key"
    if _BPM_RE.match(token) and 40 <= float(token.replace(",", ".")) <= 250:
        return "bpm"
    return ""


def _read_token(token: str, pat: Pattern, known: dict, last: dict) -> tuple[str, str] | None:
    """(Platzhalter, Wert) eines Teils, ("", "") fuer festen Text des Musters, None =
    eigener Text. Tonart, Tempo und Energie erkennt man an der Form, die uebrigen nur,
    wenn sie dem bekannten oder zuletzt geschriebenen Wert gleichen."""
    token = token.strip()
    for part in pat.parts:
        if not part.key:
            if token == part.before:
                return "", ""
            continue
        if part.key == "comment" or not (token.startswith(part.before) and token.endswith(part.after)):
            continue
        inner = token[len(part.before):len(token) - len(part.after)].strip()
        if inner and (_kind(inner) == part.key or inner.casefold() in (
                known.get(part.key, "").casefold(), str(last.get(part.key, "")).casefold())):
            return part.key, inner
    kind = _kind(token)
    # Ohne Zusatz ("128" bei "{bpm} BPM"). Beide Energie-Formen schreibt nur ein Programm: sie
    # gelten immer als Wert und entfallen, wenn das Muster sie nicht enthaelt. Tonart und
    # Tempo, die das Muster nicht kennt, bleiben dagegen als Text stehen.
    return (kind, token) if kind and (kind in pat.keys or kind in ("energy", "energy_mik")) else None


def _same_value(kind: str, a: str, b: str) -> bool:
    """Derselbe Wert, auch in anderer Schreibweise ("Dbm" = "12A", "127,9" = "128")."""
    if not a or not b:
        return False
    if kind == "key":
        return tags_mod.normalize_key(a) == tags_mod.normalize_key(b)
    try:
        return round(float(a.replace(",", "."))) == round(float(b.replace(",", ".")))
    except ValueError:
        return a == b


def _is_entry(run: list[tuple[str, str, str]], whole: bool, known: dict, last: dict) -> bool:
    """Ob die erkannten Teile an einem Ende wirklich Werte sind. Ein einzelner Buchstabe
    oder eine einzelne Zahl neben eigenem Text ("Vinyl - B", "Top - 100") sieht nur so aus
    und bleibt Text, ausser sie gleicht dem bekannten Wert. Zwei Werte nebeneinander,
    Energie und Werte mit festem Text ("128 BPM") sind eindeutig, eine Tonart auch, wenn
    der Kommentar nur aus ihr besteht."""
    if len(run) != 1:
        return True
    kind, value, token = run[0]
    if kind not in ("key", "bpm") or value != token:
        return True
    return (_same_value(kind, value, known.get(kind, "")) or _same_value(kind, value, str(last.get(kind, "")))
            or (whole and kind == "key" and len(value) > 1))


def _read(comment: str, pat: Pattern, known: dict, last: dict) -> tuple[str, dict]:
    """(eigener Text, gefundene Werte). Gelesen wird von beiden Enden bis zum ersten
    eigenen Text; der bleibt samt seiner Trennzeichen wortgleich."""
    spans, pos = [], 0
    for m in pat.split_re.finditer(comment):
        spans.append((pos, m.start()))
        pos = m.end()
    spans.append((pos, len(comment)))
    tokens = [comment[a:b].strip() for a, b in spans]
    whole = len(tokens) == 1
    i, j = 0, len(spans)
    front: list[tuple[str, str, str]] = []
    while i < j and (hit := _read_token(tokens[i], pat, known, last)) is not None:
        front.append((*hit, tokens[i]))
        i += 1
    if not _is_entry(front, whole, known, last):
        front, i = [], 0
    back: list[tuple[str, str, str]] = []
    while j > i and (hit := _read_token(tokens[j - 1], pat, known, last)) is not None:
        back.append((*hit, tokens[j - 1]))
        j -= 1
    if not _is_entry(back, whole, known, last):
        back, j = [], len(spans)
    found: dict[str, list[str]] = {}
    for kind, value, _token in front + back[::-1]:
        found.setdefault(kind, []).append(value)
    found.pop("", None)
    out = {}
    for kind, got in found.items():
        # Zwei Tempi sind ein Tempowechsel ("128 - 110") und bleiben zusammen; bei zwei
        # Schreibweisen der Tonart ("Dbm - 12A") gilt die eingestellte.
        if kind == "bpm" and len(set(got)) > 1:
            out[kind] = _BASE_SEP.join(got)
        else:
            out[kind] = known[kind] if known.get(kind) in got else got[0]
    text = comment[spans[i][0]:spans[j - 1][1]].strip() if i < j else ""
    return text, out


# ── Plan ──────────────────────────────────────────────────────────────────

@dataclass
class Plan:
    """new = neuer Kommentar, None = nichts zu tun, warum steht in why:
    "off" | "marker" | "genre" | "text" (eigener Text, Muster ohne {comment}) |
    "empty" (kein Wert bekannt) | "same". entry = fuer remember()."""
    new: str | None
    why: str = ""
    entry: dict = field(default_factory=dict)


def plan(cfg: dict, comment: str, known: dict, genre: str = "", last: dict | None = None) -> Plan:
    """Wie der Kommentar nach dem Muster lauten soll. known = values(), last = Zeile aus
    'comment_entry' ({written, text, vals}) oder None."""
    pat = pattern_of(cfg)
    if pat is None:
        return Plan(None, "off")
    comment = str(comment or "").strip()
    if tags_mod.is_junk_comment(comment):
        comment = ""
    if is_marker(cfg, comment):
        return Plan(None, "marker")
    if skips_genre(cfg, genre):
        return Plan(None, "genre")
    last = last or {}
    if comment and comment == last.get("written"):
        text, found = str(last.get("text") or ""), dict(last.get("vals") or {})
    else:
        text, found = _read(comment, pat, known, last.get("vals") or {})
    keep = cfg.get("comment_mode") != "update"
    use = {k: (found.get(k) or known.get(k, "")) if keep else (known.get(k, "") or found.get(k, ""))
           for k in pat.keys if k != "comment"}
    if not any(use.values()):
        return Plan(None, "empty")
    if text and "comment" not in pat.keys:
        return Plan(None, "text")
    out, prev = "", None
    for i, part in enumerate(pat.parts):
        value = text if part.key == "comment" else use.get(part.key, "")
        if part.key and not value:
            continue
        piece = part.before + value + part.after
        out = piece if prev is None else out + pat.seps[i - 1] + piece
        prev = i
    entry = {"written": out, "text": text, "vals": {k: v for k, v in use.items() if v}}
    return Plan(None, "same", entry) if out == comment else Plan(out, "", entry)


# ── Bibliothek ────────────────────────────────────────────────────────────

_ROWS_SQL = """
    SELECT f.path, f.comment, f.genre, f.key, f.bpm, f.year, f.duration_s, g.energy, g.moods,
           m.moods AS edited, e.written, e.text, e.vals, k.value AS mik
      FROM files f
      LEFT JOIN genremood g ON g.path = f.path
      LEFT JOIN mood_edit m ON m.path = f.path
      LEFT JOIN comment_entry e ON e.path = f.path
      LEFT JOIN mik_energy k ON k.path = f.path
     WHERE COALESCE(f.error, '') = '' AND f.path NOT IN (SELECT path FROM ignored)"""


def _json(raw, fallback):
    try:
        out = json.loads(raw) if raw else fallback
    except (TypeError, ValueError):
        return fallback
    return out if isinstance(out, type(fallback)) else fallback


def _rows(conn, paths=None):
    if paths is None:
        yield from conn.execute(_ROWS_SQL)
        return
    paths = list(paths)
    for i in range(0, len(paths), 500):
        part = paths[i:i + 500]
        yield from conn.execute(f"{_ROWS_SQL} AND f.path IN ({','.join('?' * len(part))})", part)


def _mood_words(moods: dict, edited: list | None) -> str:
    from . import genremood
    return genremood.mood_text(moods, edited)


def _row_known(cfg: dict, pat: Pattern, r) -> dict:
    mood = _mood_words(_json(r["moods"], {}), _json(r["edited"], []) if r["edited"] else None) \
        if "mood" in pat.keys else ""
    return values(cfg, r["key"] or "", r["bpm"], r["energy"], r["mik"], mood, r["genre"] or "", r["year"])


def _row_last(r) -> dict | None:
    return {"written": r["written"], "text": r["text"], "vals": _json(r["vals"], {})} if r["written"] else None


def plan_map(conn, cfg: dict, paths=None, counts: dict | None = None) -> dict[str, dict]:
    """Pfad -> {"old", "new"} fuer jeden Track, dessen Kommentar nicht zum Muster passt
    (ohne ausgeblendete; einzeln ignorierte sind dabei, die filtert die Oberflaeche).
    "mark": lange Aufnahme ohne Kommentar -- vorgeschlagen wird die Markierung statt des
    Eintrags, nur zur Pruefung (nie vorausgewaehlt, nie automatisch geschrieben).
    counts zaehlt mit, warum die uebrigen nichts brauchen (Plan.why)."""
    pat = pattern_of(cfg)
    out: dict[str, dict] = {}
    if pat is None:
        return out
    marker, limit = _word_marker(cfg), float(cfg.get("bpmkey_max_minutes") or 10) * 60
    for r in _rows(conn, paths):
        old = r["comment"] or ""
        if marker and float(r["duration_s"] or 0) > limit and not old.strip() \
                and not skips_genre(cfg, r["genre"] or ""):
            out[r["path"]] = {"old": old, "new": marker, "mark": 1}
            why = "mark"
        else:
            p = plan(cfg, old, _row_known(cfg, pat, r), r["genre"] or "", _row_last(r))
            why = p.why or "change"
            if p.new is not None:
                out[r["path"]] = {"old": old, "new": p.new}
        if counts is not None:
            counts[why] = counts.get(why, 0) + 1
    return out


def blocked(conn, path: str) -> bool:
    """Vom Muster ausgenommen: einzeln ignoriert oder ganz ausgeblendet."""
    return conn.execute(
        "SELECT 1 FROM ignored_issues WHERE path = ? AND code = ? UNION ALL "
        "SELECT 1 FROM ignored WHERE path = ? LIMIT 1", (path, CODE, path)).fetchone() is not None


def remember(conn, path: str, entry: dict | None) -> None:
    """Merkt sich, was TrackTab gerade in den Kommentar geschrieben hat (Plan.entry)."""
    if not entry:
        return
    conn.execute("INSERT OR REPLACE INTO comment_entry (path, written, text, vals, ts) VALUES (?, ?, ?, ?, ?)",
                 (path, entry["written"], entry["text"],
                  json.dumps(entry["vals"], ensure_ascii=False), time.time()))
    conn.commit()


def remember_written(conn, cfg: dict, items: dict[str, str]) -> None:
    """Nach "Ergaenzen": merken, wo der geschriebene Kommentar der geplante war. VOR dem
    DB-Update der Zeilen aufrufen -- geplant wird aus dem alten Stand."""
    pat = pattern_of(cfg)
    if pat is None or not items:
        return
    for r in list(_rows(conn, items)):
        p = plan(cfg, r["comment"] or "", _row_known(cfg, pat, r), r["genre"] or "", _row_last(r))
        if p.new is not None and p.new == items[r["path"]]:
            remember(conn, r["path"], p.entry)


# ── Automatisch: nach einer Analyse und im Scan ───────────────────────────

def after_analysis(conn, cfg: dict, path: str, existing: dict, fields: dict,
                   camelot: str = "", bpm=0, energy=0, moods: dict | None = None) -> dict | None:
    """Traegt in fields den Kommentar nach dem Muster ein, falls noetig, und liefert den
    Eintrag fuer remember() (nach dem Schreiben aufrufen). existing = tags.read_extra(),
    fields = was die Analyse sonst schreibt.

    Tonart und Tempo der Datei gehen vor der eigenen Messung (Nutzervorgabe: Mixed In Key
    ist die Quelle); eine Messung zaehlt nur, wo sie das Feld auch fuellt oder keins da ist."""
    from . import db as db_mod
    pat = pattern_of(cfg)
    if pat is None or not cfg.get("comment_auto", True) or blocked(conn, path):
        return None
    mood = ""
    if "mood" in pat.keys:
        mood = _mood_words(moods if moods is not None else db_mod.genremood_moods(conn, path),
                           db_mod.mood_edit(conn, path))
    mik = (_mik_value(path) or 0) if "energy_mik" in pat.keys else 0
    known = values(cfg, camelot if "key" in fields and camelot else existing.get("key") or camelot,
                   fields.get("bpm") or existing.get("bpm") or bpm,
                   energy or db_mod.genremood_energy(conn, path), mik, mood,
                   existing.get("genre") or "", existing.get("year"))
    row = conn.execute("SELECT written, text, vals FROM comment_entry WHERE path = ?", (path,)).fetchone()
    p = plan(cfg, existing.get("comment") or "", known, existing.get("genre") or "",
             _row_last(row) if row else None)
    if p.new is not None:
        fields["comment"] = p.new
    return p.entry or None


def complete_paths(conn, cfg: dict, paths: list[str], on_tags_written=None) -> int:
    """Im Scan geaenderte Dateien: kam ein Wert dazu (z. B. die Tonart aus Mixed In Key),
    wird der Eintrag ergaenzt. Nur, wo der Kommentar noch genau so dasteht, wie TrackTab
    ihn geschrieben hat -- alles andere zeigt erst die Liste, nie schreibt ein Scan
    ungefragt in die ganze Bibliothek."""
    from . import audit_log, db as db_mod
    pat = pattern_of(cfg)
    if pat is None or not cfg.get("comment_auto", True) or not paths:
        return 0
    if "energy_mik" in pat.keys:
        fill_mik_energy(conn, cfg, paths)
    done = 0
    for r in list(_rows(conn, paths)):
        path, old = r["path"], (r["comment"] or "").strip()
        if not r["written"] or old != r["written"] or blocked(conn, path):
            continue
        p = plan(cfg, old, _row_known(cfg, pat, r), r["genre"] or "", _row_last(r))
        if p.new is None:
            continue
        try:
            tags_mod.write_tags(path, {"comment": p.new})
        except Exception as exc:                                  # noqa: BLE001
            errlog.quiet("commentfield.complete_paths", exc)
            continue
        audit_log.log("comment-pattern", path, f"comment: {old} → {p.new}")
        db_mod.update_tags(conn, path, {"comment": p.new})
        db_mod.refresh_stat(conn, path)
        remember(conn, path, p.entry)
        done += 1
        if on_tags_written is not None:
            try:
                on_tags_written(path, {"comment": p.new})
            except Exception as exc:                              # noqa: BLE001
                errlog.quiet("commentfield.complete_paths", exc)
    return done


# ── Energie von Mixed In Key (steht nur in der Datei) ─────────────────────

def _mik_value(path: str) -> float | None:
    """0 = kein Wert in der Datei, None = Datei gerade nicht lesbar (Platte ab)."""
    try:
        raw = tags_mod.read_mik_energy(path)
    except Exception as exc:                                      # noqa: BLE001
        try:
            with open(path, "rb") as fh:
                fh.read(1)
        except FileNotFoundError:
            return None                      # zeigt die Oberflaeche schon als "Datei fehlt"
        except OSError as err:
            errlog.quiet("commentfield.mik_energy", err)
            return None
        # Die Datei ist da, nur ihre Tags sind kaputt: ein zweiter Versuch aendert nichts.
        errlog.quiet("commentfield.mik_energy", exc)
        return 0.0
    try:
        return float(raw.replace(",", ".") or 0)
    except ValueError:
        return 0.0


def fill_mik_energy(conn, cfg: dict, paths=None) -> int:
    """Liest das Feld EnergyLevel der Dateien nach, die seit dem letzten Mal neu oder
    geaendert sind (Tabelle 'mik_energy') -- nur, wenn das Muster {energy_mik} enthaelt.
    Was gerade nicht lesbar ist, bekommt keine Zeile und ist beim naechsten Mal wieder dran.
    Liest Dateien (~1 ms je Track): im Server ausserhalb von self.lock aufrufen."""
    pat = pattern_of(cfg)
    if pat is None or "energy_mik" not in pat.keys:
        return 0
    wanted = None if paths is None else set(paths)
    todo = [(r["path"], r["mtime"]) for r in conn.execute(
        "SELECT f.path, f.mtime FROM files f LEFT JOIN mik_energy k ON k.path = f.path "
        "WHERE k.path IS NULL OR k.mtime IS NOT f.mtime")
        if wanted is None or r["path"] in wanted]
    rows = [(p, m, v) for p, m in todo if (v := _mik_value(p)) is not None]
    conn.executemany("INSERT OR REPLACE INTO mik_energy (path, mtime, value) VALUES (?, ?, ?)", rows)
    conn.commit()
    return len(rows)


def examples(plans: dict[str, dict], limit: int = 4) -> list[dict]:
    """Beispiele fuer die Einstellungsseite: je eins der haeufigsten Formen des bisherigen
    Kommentars ("8A - 128", leer, "8A - 128 - Text")."""
    groups: dict[str, list] = {}
    for path, p in plans.items():
        shape = re.sub(r"\d+", "0", re.sub(r"[^\W\d]+", "a", p["old"]))
        groups.setdefault(shape, []).append({"path": path, **p})
    ranked = sorted(groups.values(), key=len, reverse=True)
    return [g[0] for g in ranked[:limit]]
