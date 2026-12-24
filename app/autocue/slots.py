"""
Slot-Belegung: welche erkannte Rolle bzw. welche eigene Regel auf welchem Cue landet.

TrackTab speichert die Belegung als Tabelle, wie sie die Einstellungsseite
"Auto Cue" zeigt (config["autocue_slots"]): 8 Hot Cues (A..H) und 10 Memory-
Zeilen, je Zeile

    {"mode": "off" | "role" | "rule",
     "role": "drop2",                         # mode "role"
     "anchor": "drop2", "offset": 8 | "auto", "direction": "before" | "after",
     "color": [r, g, b], "name": "A: Drop 2",
     "loop": 16, "active": True}              # nur wenn eingeschaltet

"loop" = Laenge in Schlaegen (LOOP_BEATS), der Cue wird dann ein Loop. "active"
(Active Memory Loop, greift beim Abspielen von selbst) gibt es in Rekordbox nur bei
Memory Cues und nur einmal je Track -- deshalb hoechstens eine Memory-Zeile, und
keine mit automatischem Abstand (aus der koennen mehrere Cues entstehen).

Die Kette (placement.py) kennt dagegen wie im Autocue-Projekt zwei Teile:
Rollen mit Ziel (structure_cues) und Slot-Regeln (custom_cues). plan() setzt
das eine in das andere um. Die Reihenfolge der Memory-Zeilen ist reine
Anzeige -- nur die Zeilennummer einer Regel wird zur Slot-ID ("memory_3"),
und bei Auto-Regeln auf dieselbe Zone gewinnt die erste.

Farben nur aus rekordbox.cue_palettes() (Hot Cues: alle 62 Geraetefarben): andere RGB-Werte
wuerden beim Schreiben nach Rekordbox ohnehin auf die naechste Palettenfarbe gerundet.
"""
from __future__ import annotations

HOT_LETTERS = "ABCDEFGH"
N_MEMORY = 10

# Rollen, die eine Zeile direkt belegen kann. Die Auswahl entspricht der
# Einstellungsseite des Autocue-Projekts (settings.html). Der Build vor Drop 2 ist
# keine Rolle: er ist die Regel "32 Schlaege vor Drop 2" (upgrade() setzt alte um).
ROLES = ("intro_1", "break1", "drop1", "break2", "drop2", "outro_start")
# Anker, auf die sich eine Regel beziehen darf (config.CUSTOM_ANCHOR_ROLES des Originals).
ANCHORS = ("intro_1", "beat_in", "break1", "drop1", "break2", "drop2", "outro_start")
# Abstaende einer Regel in Takten (so gespeichert); die Oberflaeche zeigt Schlaege (x 4).
OFFSETS = (0, 4, 8, 16, 32)
# Nicht zur Auswahl, in einer gespeicherten Belegung aber gueltig: frueher waehlbar
# (64, 128) oder von upgrade() umgerechnet.
OLD_OFFSETS = (12, 24, 40, 56, 64, 72, 120, 128, 136)
DIRECTIONS = ("before", "after")
# Loop-Laengen in Schlaegen. Passt eine nicht, halbiert placement.loop_end() sie bis zur kleinsten.
LOOP_BEATS = (4, 8, 16, 32, 64)
# Konfidenz-Schwellen je Rolle (config["autocue_conf_<key>"]); alles andere -> default.
CONFIDENCE_KEYS = ("default", "intro_1", "break1", "drop1", "break2", "drop2", "outro_start")

# Konfidenz je Rolle als Stufe statt Zahl (Einstellungsseite). "normal" = der an den
# Modellen kalibrierte Wert je Rolle (frueher die Zahl in config.yaml); "sicher"
# setzt seltener, aber treffsicherer, "riskant" oefter, auch auf Verdacht.
CONFIDENCE_CALIBRATED = {"default": 0.25, "intro_1": 0.3, "break1": 0.3, "drop1": 0.3, "break2": 0.3,
                         "drop2": 0.18, "outro_start": 0.3}
CONFIDENCE_LEVELS = ("very_safe", "safe", "normal", "risky", "very_risky")


def confidence_threshold(key: str, level) -> float:
    """Schwelle (0..1) fuer eine Stufe; eine Zahl (alte Einstellung) gilt unveraendert."""
    if isinstance(level, (int, float)) and not isinstance(level, bool):
        return float(level)
    d = CONFIDENCE_CALIBRATED.get(key, CONFIDENCE_CALIBRATED["default"])
    return {"very_safe": d + (1 - d) * 0.5, "safe": d + (1 - d) * 0.25, "normal": d,
            "risky": d * 0.5, "very_risky": d * 0.2}.get(str(level), d)


def confidence_level(key: str, value) -> str:
    """Naechste Stufe zu einer alten Zahl (Uebernahme gespeicherter Einstellungen)."""
    if str(value) in CONFIDENCE_LEVELS:
        return str(value)
    try:
        v = float(value)
    except (TypeError, ValueError):
        return "normal"
    return min(CONFIDENCE_LEVELS, key=lambda lv: (abs(confidence_threshold(key, lv) - v),
                                                  CONFIDENCE_LEVELS.index(lv) != 2))

_HOT_BLUE = [58, 89, 246]          # rekordbox._HOT_CUE_TABLE_COLORS[1]
_MEMORY_BLUE = [0, 102, 255]       # rekordbox._MEMORY_CUE_PALETTE[6]


def _role(role: str, name: str, color: list) -> dict:
    return {"mode": "role", "role": role, "color": list(color), "name": name}


def _rule(anchor: str, offset, direction: str, name: str, color: list) -> dict:
    return {"mode": "rule", "anchor": anchor, "offset": offset, "direction": direction,
            "color": list(color), "name": name}


def off() -> dict:
    return {"mode": "off"}


def defaults() -> dict:
    """Die Belegung aus der config.yaml des Autocue-Projekts (Stand Okt. 2026)."""
    hot = [off() for _ in HOT_LETTERS]
    hot[0] = _role("break1", "A: Break 1", _HOT_BLUE)
    hot[1] = _rule("drop2", 8, "before", "A: Build 32 Schläge vor C", _HOT_BLUE)
    hot[2] = _role("drop2", "A: Drop 2", _HOT_BLUE)
    memory = [
        _role("intro_1", "Intro", _MEMORY_BLUE),
        _role("drop1", "Drop 1", _MEMORY_BLUE),
        _rule("intro_1", "auto", "after", "After Intro", _MEMORY_BLUE),
        _rule("drop1", "auto", "after", "After Drop#1", _MEMORY_BLUE),
        _role("break2", "Break #2", _MEMORY_BLUE),
        _rule("drop2", "auto", "after", "After Drop#2", _MEMORY_BLUE),
        _rule("outro_start", "auto", "after", "After Outro", _MEMORY_BLUE),
        _role("outro_start", "Outro", _MEMORY_BLUE),
        _rule("break2", "auto", "before", "Before Break #2", _MEMORY_BLUE),
        off(),
    ]
    return {"hot": hot, "memory": memory}


_ROLE_NAMES = {"break1": "Break 1", "drop1": "Drop 1", "break2": "Break 2", "drop2": "Drop 2",
               "outro_start": "Outro", "intro_1": "Intro"}


# Fruehere Stellen: Name -> (Anker, Takte dahinter). Die ersten drei setzt eine Regel genauso;
# build1/build2 waren der Anfang des erkannten Aufbaus, meist 32 Schlaege vor dem Drop.
_OLD_ANCHORS = {"first_beat": ("intro_1", 0), "pre_drop1": ("drop1", -8), "setup": ("drop2", -8),
                "build1": ("drop1", -8), "build2": ("drop2", -8)}


def upgrade(slots):
    """Gespeicherte Belegung auf den heutigen Stand (config.load()): Zeilen auf einer
    frueheren Stelle (_OLD_ANCHORS) werden zur Regel, die dort (Build: ueblicherweise) liegt."""
    if not isinstance(slots, dict):
        return slots

    def row(s):
        spot = (s.get("role") if s.get("mode") == "role" else s.get("anchor")) if isinstance(s, dict) else None
        old = _OLD_ANCHORS.get(spot) if isinstance(spot, str) else None
        if old is None or s.get("mode") not in ("role", "rule"):
            return s
        anchor, shift = old
        new = {**{k: v for k, v in s.items() if k != "role"}, "mode": "rule", "anchor": anchor}
        if s.get("offset") == "auto":
            # Um "32 Schlaege vor Drop" und Builds gab es keine Zone, so eine Zeile setzte nie etwas.
            return new if shift == 0 else off()
        try:
            bars = shift + int(s.get("offset") or 0) * (-1 if s.get("direction") == "before" else 1)
        except (TypeError, ValueError, OverflowError):
            return off()                # von Hand verschrieben: laeuft bei jedem Start, darf nie werfen
        return {**new, "offset": abs(bars), "direction": "after" if bars > 0 else "before"}
    return {k: [row(s) for s in v] if isinstance(v, list) else v for k, v in slots.items()}


def for_label_slots(label_slots: dict | None) -> dict:
    """Slot-Belegung, die zur Cue-Konvention eines Trainings passt (Manifest
    "suggested_slots"). Bei der Vorgabe-Konvention genau defaults(); sonst liegen
    die gelernten Rollen auf ihren Hot Cues, Memory wie in defaults() ohne die
    Rollen, die jetzt einen Hot Cue haben (eine Rolle belegt nur EINE Zeile)."""
    from app.autocue.training.labels import DEFAULT_LABEL_SLOTS
    if not label_slots or dict(label_slots) == DEFAULT_LABEL_SLOTS:
        return defaults()
    base = defaults()
    hot = [off() for _ in HOT_LETTERS]
    for role, slot in sorted(label_slots.items(), key=lambda kv: kv[1]):
        hot[int(slot) - 1] = _role(role, f"{HOT_LETTERS[int(slot) - 1]}: {_ROLE_NAMES.get(role, role)}", _HOT_BLUE)
    memory = [m if not (m.get("mode") == "role" and m.get("role") in label_slots) else off()
              for m in base["memory"]]
    return {"hot": hot, "memory": memory}


def _clean_color(value, palette: list) -> list:
    rgb = [int(v) for v in value][:3]
    if len(rgb) != 3 or rgb not in palette:
        raise ValueError(f"Farbe {value!r} ist keine Rekordbox-Farbe")
    return rgb


def _clean_loop(raw: dict, slot: dict, hot: bool, where: str) -> dict:
    """Loop-Felder einer Zeile. Ohne Loop bleiben sie weg, damit eine Belegung ohne
    Loops genauso aussieht wie vor dieser Funktion (Vergleich mit suggested_slots)."""
    loop = raw.get("loop")
    if not loop:
        return slot
    if isinstance(loop, bool) or loop not in LOOP_BEATS:
        raise ValueError(f"{where}: Loop muss einer von {', '.join(map(str, LOOP_BEATS))} Schlägen sein")
    slot["loop"] = int(loop)
    if raw.get("active"):
        if hot:
            raise ValueError(f"{where}: Automatisch aktive Loops gibt es nur bei Memory Cues")
        if slot.get("offset") == "auto":
            raise ValueError(f"{where}: Mit automatischem Abstand kann der Loop nicht automatisch aktiv sein")
        slot["active"] = True
    return slot


def _clean_slot(raw, hot: bool, palette: list, where: str) -> dict:
    if not isinstance(raw, dict):
        raise ValueError(f"{where}: ungültiger Eintrag")
    mode = str(raw.get("mode") or "off")
    if mode == "off":
        return off()
    name = str(raw.get("name") or "").strip()[:80]
    color = _clean_color(raw.get("color") or [], palette)
    if mode == "role":
        role = str(raw.get("role") or "")
        if role not in ROLES:
            raise ValueError(f"{where}: unbekannte Rolle {role!r}")
        return _clean_loop(raw, _role(role, name, color), hot, where)
    if mode == "rule":
        anchor = str(raw.get("anchor") or "")
        if anchor not in ANCHORS:
            raise ValueError(f"{where}: unbekannter Anker {anchor!r}")
        direction = str(raw.get("direction") or "")
        if direction not in DIRECTIONS:
            raise ValueError(f"{where}: Richtung muss vor oder nach sein")
        offset = raw.get("offset")
        if offset == "auto":
            if hot:
                raise ValueError(f"{where}: „automatisch“ gibt es nur für Memory Cues")
        else:
            try:
                offset = int(offset)
            except (TypeError, ValueError):
                raise ValueError(f"{where}: ungültiger Abstand") from None
            if offset not in OFFSETS + OLD_OFFSETS:
                raise ValueError(f"{where}: Abstand muss einer von {', '.join(str(o * 4) for o in OFFSETS)} Schlägen sein")
        return _clean_loop(raw, _rule(anchor, offset, direction, name, color), hot, where)
    raise ValueError(f"{where}: unbekannte Art {mode!r}")


def validate(raw, palettes: dict) -> dict:
    """Pruefen und normieren (settings.validate_autocue_slots()). ValueError mit
    anzeigbarem Text. Eine Rolle darf nur EINE Zeile belegen -- im Original ist
    sie ein einzelner Eintrag in structure_cues mit genau einem Ziel."""
    if not isinstance(raw, dict):
        raise ValueError("Ungültige Slot-Belegung")
    hot_raw, mem_raw = raw.get("hot"), raw.get("memory")
    if not isinstance(hot_raw, list) or len(hot_raw) != len(HOT_LETTERS):
        raise ValueError("Es braucht genau 8 Hot-Cue-Zeilen")
    if not isinstance(mem_raw, list) or len(mem_raw) != N_MEMORY:
        raise ValueError(f"Es braucht genau {N_MEMORY} Memory-Zeilen")
    hot = [_clean_slot(s, True, palettes["hot"], f"Hot Cue {HOT_LETTERS[i]}") for i, s in enumerate(hot_raw)]
    memory = [_clean_slot(s, False, palettes["memory"], f"Memory {i + 1}") for i, s in enumerate(mem_raw)]
    seen: dict[str, str] = {}
    for where, slot in [(f"Hot Cue {HOT_LETTERS[i]}", s) for i, s in enumerate(hot)] + \
                       [(f"Memory {i + 1}", s) for i, s in enumerate(memory)]:
        if slot["mode"] != "role":
            continue
        if slot["role"] in seen:
            raise ValueError(f"Die Rolle ist doppelt belegt: {seen[slot['role']]} und {where}")
        seen[slot["role"]] = where
    active = [f"Memory {i + 1}" for i, s in enumerate(memory) if s.get("active")]
    if len(active) > 1:
        raise ValueError(f"Nur ein Loop je Track kann automatisch aktiv sein: {' und '.join(active)}")
    return {"hot": hot, "memory": memory}


class SlotPlan:
    """Die Belegung in der Form, die placement.build_cues() braucht."""

    def __init__(self, slots: dict | None):
        slots = slots or {"hot": [off()] * len(HOT_LETTERS), "memory": [off()] * N_MEMORY}
        self.structure: dict[str, tuple[int, str, list]] = {}
        self.custom: list[tuple[str, dict]] = []
        self.loops: dict[str, tuple[int, bool]] = {}    # Rolle bzw. Slot-ID -> (Schlaege, aktiv)
        for i, slot in enumerate(slots.get("hot") or []):
            self._add(slot, i + 1, f"hot_{HOT_LETTERS[i].lower()}")
        for i, slot in enumerate(slots.get("memory") or []):
            self._add(slot, 0, f"memory_{i + 1}")

    def _add(self, slot: dict, kind: int, slot_id: str) -> None:
        mode = (slot or {}).get("mode")
        name = (slot.get("name") or "") if slot else ""
        if mode == "role" and slot["role"] not in self.structure:
            self.structure[slot["role"]] = (kind, name or slot["role"], slot.get("color"))
            self._add_loop(slot["role"], slot, kind)
        elif mode == "rule":
            self.custom.append((slot_id, {"anchor": slot["anchor"], "offset_bars": slot["offset"],
                                          "direction": slot["direction"], "label": name or slot_id,
                                          "color": slot.get("color"), "kind": kind}))
            self._add_loop(slot_id, slot, kind)

    def _add_loop(self, key: str, slot: dict, kind: int) -> None:
        if slot.get("loop") in LOOP_BEATS:
            self.loops[key] = (int(slot["loop"]), bool(slot.get("active")) and kind == 0)

    def resolve(self, role: str):
        """Rolle -> (kind, label, color); kind None = nicht gesetzt."""
        hit = self.structure.get(role)
        if hit is None:
            return None, role, None
        return hit

    def custom_color(self, slot_id: str):
        for sid, rule in self.custom:
            if sid == slot_id:
                return rule["color"]
        return None
