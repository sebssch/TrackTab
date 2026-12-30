"""
Regeln der Smart Playlists ("intelligente Playlisten") von Rekordbox.

Rekordbox legt sie als XML in DjmdPlaylist.SmartList ab:
<NODE Id LogicalOperator AutomaticUpdate><CONDITION PropertyName Operator ValueUnit
ValueLeft ValueRight/>...</NODE>. Hier wird daraus {"match": "all"|"any", "conditions":
[{"prop", "op", "unit", "left", "right"}]} und zurueck. Reine Funktionen, ohne Datenbank
(die liegt in rekordbox.py); die Oberflaeche dazu ist webui/rbsmart.js.

An echtem Material abgelesen (313 Listen, Rekordbox 7): stockDate als JJJJ-MM-TT mit den
Operatoren 3/4/5, "in den letzten" (6) mit ValueUnit "month", key als Text in Rekordbox'
eigener Schreibweise, duration in Sekunden, counter als Zahl. Aus einer dafuer angelegten
Liste: bpm mal 100 (128,11 = 12811) mit ValueUnit und leerem ValueRight als "0", rating als
Sterne 0-5 (leeres ValueRight ebenfalls "0"), grouping als Farb-ID (0 = keine Farbe),
dateReleased und dateCreated wie stockDate, mixName als Text, myTag als ID.
"""
from __future__ import annotations

import datetime
import re
import xml.etree.ElementTree as ET

EQ, NE, GT, LT, RANGE, LAST, NOT_LAST, HAS, HAS_NOT, STARTS, ENDS = range(1, 12)

_TEXT = (HAS, HAS_NOT, EQ, NE, STARTS, ENDS)
_NUM = (EQ, NE, GT, LT, RANGE)
_DATE = (EQ, NE, GT, LT, RANGE, LAST, NOT_LAST)

# Was TrackTab schreibt: Feld -> (Art, erlaubte Operatoren).
FIELDS: dict[str, tuple[str, tuple[int, ...]]] = {
    **{p: ("text", _TEXT) for p in (
        "name", "artist", "album", "albumArtist", "originalArtist", "remixedBy", "producer",
        "genre", "label", "comments", "fileName", "mixName")},
    "year": ("num", _NUM), "duration": ("num", _NUM), "counter": ("num", _NUM),
    "bpm": ("bpm", _NUM), "rating": ("rating", _NUM), "grouping": ("color", (EQ, NE)),
    "stockDate": ("date", _DATE), "dateReleased": ("date", _DATE),
    "dateCreated": ("date", _DATE),
    "key": ("text", (EQ, NE)),
    "myTag": ("mytag", (HAS, HAS_NOT)),
}
# Wie Rekordbox ein ungenutztes (ValueUnit, ValueRight) schreibt, wo es nicht leer ist.
_REST = {"bpm": ("0", "0"), "rating": ("", "0")}
# Schreiben ja, nachrechnen nein: mit welcher Spalte Rekordbox diese Felder vergleicht, ist
# nicht belegt (mixName kennt pyrekordbox gar nicht und liesse die Regel still weg). Statt
# eines geratenen Inhalts zeigt TrackTab bei solchen Listen keinen.
NOT_COMPUTABLE = ("mixName", "dateCreated")

UNITS = ("day", "month")
_MAX_RULES = 50
_CONTROL = re.compile("[\x00-\x1f\x7f\ud800-\udfff\ufffe\uffff]")     # in XML nicht erlaubt


def parse(xml: str) -> dict:
    """Regelwerk aus dem XML. ValueError, wenn es keins ist."""
    try:
        root = ET.fromstring(xml or "")
    except ET.ParseError as exc:
        raise ValueError(f"Regeln nicht lesbar: {exc}") from exc
    conditions = []
    for c in root.findall("CONDITION"):
        prop, left = c.get("PropertyName", ""), c.get("ValueLeft", "")
        if prop == "myTag" and re.fullmatch(r"-\d+", left):
            left = str(int(left) + 2**32)         # My-Tag-ID als int32 mit Vorzeichen
        conditions.append({"prop": prop, "op": int(c.get("Operator", "0")), "unit": c.get("ValueUnit", ""),
                           "left": left, "right": c.get("ValueRight", "")})
    return {"match": "any" if root.get("LogicalOperator") == "2" else "all", "conditions": conditions}


def _attr(value) -> str:
    text = str(value)
    for char, name in (("&", "&amp;"), ("<", "&lt;"), (">", "&gt;"), ('"', "&quot;")):
        text = text.replace(char, name)
    return text


def signed_id(playlist_id) -> int:
    """Rekordbox fuehrt IDs im Regelwerk als int32 mit Vorzeichen (an echtem Material)."""
    return (int(playlist_id) + 2**31) % 2**32 - 2**31


def build(rules: dict, playlist_id, old_xml: str | None = None) -> str:
    """XML zu einem Regelwerk. old_xml: die uebrigen Angaben des Knotens (Id,
    AutomaticUpdate) von dort uebernehmen. Nicht ueber SmartList.to_xml(): das rechnet kleine
    IDs falsch und verstuemmelt Werte mit " />"."""
    head = {"Id": str(signed_id(playlist_id)), "LogicalOperator": "1", "AutomaticUpdate": "0"}
    if old_xml:
        head.update(ET.fromstring(old_xml).attrib)
    head["LogicalOperator"] = "2" if rules["match"] == "any" else "1"
    out = ["<NODE " + " ".join(f'{k}="{_attr(v)}"' for k, v in head.items()) + ">"]
    for c in rules["conditions"]:
        left = c["left"]
        if c["prop"] == "myTag" and re.fullmatch(r"[0-9]+", left):
            left = signed_id(left)
        out.append(f'<CONDITION PropertyName="{_attr(c["prop"])}" Operator="{int(c["op"])}" '
                   f'ValueUnit="{_attr(c["unit"])}" ValueLeft="{_attr(left)}" ValueRight="{_attr(c["right"])}"/>')
    xml = "".join(out) + "</NODE>"
    # Ein nicht lesbares Regelwerk machte die Liste in Rekordbox unbrauchbar.
    if any(_CONTROL.search(str(c[k])) for c in rules["conditions"] for k in ("prop", "unit", "left", "right")) \
            or len(parse(xml)["conditions"]) != len(rules["conditions"]):
        raise ValueError("Ungültiger Text in einer Regel.")
    return xml


def _condition(raw) -> dict:
    if not isinstance(raw, dict):
        raise ValueError("Ungültige Regel.")
    try:
        op = int(raw.get("op"))
    except (TypeError, ValueError) as exc:
        raise ValueError("Ungültige Regel.") from exc
    return {"prop": str(raw.get("prop") or ""), "op": op, "unit": str(raw.get("unit") or ""),
            "left": str(raw.get("left") or ""), "right": str(raw.get("right") or "")}


def shape(rules) -> dict:
    """Nur die Form pruefen, nicht den Inhalt (fuer den Stand, von dem eine Aenderung ausging)."""
    if not isinstance(rules, dict) or not isinstance(rules.get("conditions"), list):
        raise ValueError("Ungültige Regeln.")
    return {"match": "any" if rules.get("match") == "any" else "all",
            "conditions": [_condition(c) for c in rules["conditions"]]}


def _number(text: str) -> int:
    if not re.fullmatch(r"[0-9]{1,9}", text):
        raise ValueError(f"„{text}“ ist keine ganze Zahl." if text else "In einer Regel fehlt der Wert.")
    return int(text)


def _stars(text: str) -> int:
    if _number(text) > 5:
        raise ValueError("Die Bewertung geht von 0 bis 5 Sternen.")
    return int(text)


def _date(text: str) -> datetime.date:
    try:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
            raise ValueError
        return datetime.date.fromisoformat(text)
    except ValueError:
        raise ValueError(f"„{text}“ ist kein Datum." if text else "In einer Regel fehlt das Datum.") from None


def clean(rules, keep: dict | None = None) -> dict:
    """Regelwerk aus einer Anfrage, geprueft. ValueError mit lesbarem Text.
    keep: bisheriges Regelwerk; was daraus unveraendert stammt, darf auch enthalten, was
    TrackTab selbst nicht schreibt (unbekannte Felder, Operatoren, Einheiten)."""
    out = shape(rules)
    if not out["conditions"]:
        raise ValueError("Mindestens eine Regel angeben.")
    if len(out["conditions"]) > _MAX_RULES:
        raise ValueError(f"Höchstens {_MAX_RULES} Regeln.")
    kept = shape(keep)["conditions"] if keep else []
    for c in out["conditions"]:
        if c in kept:
            continue
        c["left"], c["right"] = c["left"].strip(), c["right"].strip()
        kind, ops = FIELDS.get(c["prop"], ("", ()))
        if c["op"] not in ops:
            raise ValueError(f"Diese Regel kann TrackTab in Rekordbox nicht anlegen: {c['prop'] or '?'}")
        unit, rest = _REST.get(c["prop"], ("", ""))
        if c["op"] != RANGE:
            c["right"] = rest
        if c["op"] in (LAST, NOT_LAST):
            if c["unit"] not in UNITS or not _number(c["left"]):
                raise ValueError("Ungültiger Zeitraum.")
            continue
        c["unit"] = unit
        if kind in ("num", "bpm", "rating", "date"):
            read = _date if kind == "date" else _stars if kind == "rating" else _number
            left = read(c["left"])
            if c["op"] == RANGE and read(c["right"]) < left:
                raise ValueError("Bei „zwischen“ muss der zweite Wert größer sein.")
        elif not c["left"]:
            raise ValueError("In einer Regel fehlt der Wert.")
        elif len(c["left"]) > 255 or _CONTROL.search(c["left"]):
            raise ValueError("Ungültiger Text in einer Regel.")
        elif kind == "mytag" and not (re.fullmatch(r"[0-9]{1,10}", c["left"]) and int(c["left"]) < 2**32):
            raise ValueError("Ungültiges My Tag.")
        elif kind == "color" and not re.fullmatch(r"[0-9]{1,2}", c["left"]):
            raise ValueError("Ungültige Farbe.")
    return out
