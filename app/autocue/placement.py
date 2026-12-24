"""
Schritt 8 der Analysekette: aus Ankern fertige Cue-Punkte machen.

Hier werden die Regeln 4 bis 8 umgesetzt:

    4  Alle Cues liegen auf dem Raster
    5  Gleichmaessige Abstaende, abschnittsweise gezaehlt
    6  Memory Cues auf Drop 1 und Break 2
    7  Die uebrigen Memory-Plaetze auf die Auto-Slots verteilen
    8  Kurzer Track: der einzige Drop ist der letzte, Hot Cues haben Vorrang

Die Zuordnung Rolle -> Cue-Slot passiert ganz am Ende und kommt aus der
Konfiguration (slots.py, Einstellungsseite "Auto Cue"). Bis dahin kennt das
Verfahren nur Rollen, keine Buchstaben -- dadurch laesst sich die Belegung frei
aendern, ohne dass die Erkennung etwas davon merkt.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from app.autocue.anchors import AnchorSet
from app.autocue.slots import LOOP_BEATS, SlotPlan
from app.autocue.types import BARS_PER_PHRASE, BarFeatures, CuePoint, Lattice

# Anker, die es an jedem Track gibt (die erste 1 im Beatgrid). Bleibt nur das uebrig,
# hat Auto Cue nichts erkannt.
INTRO_ANCHORS = ("intro_1",)

# "Unsicher" = gesetzt, waere aber schon eine Konfidenz-Stufe strenger ("sicher",
# slots.confidence_threshold()) weggefallen.
UNSURE_MARGIN = 0.25


@dataclass
class PlacementResult:
    """notes: was nicht wie belegt gesetzt wurde, je Eintrag {code, name, slot (1..8 oder
    None), role, ...}; den Text dazu bildet die Oberflaeche (i18n "autocue.note.<code>").
      missing    Stelle auf diesem Track nicht erkannt
      weak       Konfidenz (confidence) unter der Schwelle (limit)
      tail       laege im Ausklang          outside     laege ausserhalb des Tracks
      same_spot  gleiche Stelle wie other   budget      kein Memory-Platz mehr frei
      zone       Bereich fuer automatische Zwischenpunkte fehlt
      loop_short Loop auf beats statt wanted Schlaege gekuerzt; loop_none kein Platz
      only_intro ausser dem Intro nichts erkannt, deshalb gar nichts gesetzt
    checks: je belegter Stelle {role, confidence, limit, level: ok|unsure|weak|missing}."""
    cues: list = field(default_factory=list)          # list[CuePoint]
    notes: list[dict] = field(default_factory=list)
    checks: list[dict] = field(default_factory=list)

    def note(self, code: str, kind: int, name: str, role: str, **extra) -> None:
        entry = {"code": code, "name": name, "slot": kind or None, "role": role, **extra}
        if entry not in self.notes:
            self.notes.append(entry)


# --- Loops ---

def loop_end(lattice: Lattice, start_sec: float, beats: int, limit_sec: float) -> float | None:
    """
    Ende eines Loops ab einem Schlag des Beatgrids, in Schlaegen gezaehlt (stimmt
    damit auch ueber Tempowechsel). Reicht er ueber limit_sec hinaus, wird er
    halbiert, bis er passt; passt auch der kuerzeste nicht, None. Hinter dem letzten
    Schlag laeuft das Grid im letzten Tempo weiter -- es darf vor dem Trackende enden.
    """
    fit = _fit_loop(lattice, start_sec, beats, limit_sec)
    return fit[0] if fit else None


def _fit_loop(lattice: Lattice, start_sec: float, beats: int, limit_sec: float) -> tuple[float, int] | None:
    """(Ende, tatsaechliche Laenge in Schlaegen) zu loop_end()."""
    times = np.asarray(lattice.grid.times, dtype=float)
    if len(times) < 2:
        return None
    first = int(np.argmin(np.abs(times - start_sec)))
    last, gap = len(times) - 1, float(times[-1] - times[-2])
    while beats >= LOOP_BEATS[0]:
        k = first + beats
        end = float(times[k]) if k <= last else float(times[last]) + (k - last) * gap
        if end <= limit_sec + 0.001:
            return end, beats
        beats //= 2
    return None


def _apply_loops(cues, lattice: Lattice, loops: dict, limit_sec: float,
                 result: "PlacementResult") -> None:
    """Loops nach der Slot-Belegung an die fertigen Cues haengen. Andere Cues spielen
    dabei keine Rolle: ein Loop darf ueber sie hinweglaufen."""
    for cue in cues:
        beats, active = loops.get(cue.role, (0, False))
        if not beats:
            continue
        fit = _fit_loop(lattice, cue.time_sec, beats, limit_sec)
        cue.loop_end = fit[0] if fit else None
        cue.loop_active = active and fit is not None
        if fit is None:
            result.note("loop_none", cue.kind, cue.name, cue.role, wanted=beats)
        elif fit[1] != beats:
            result.note("loop_short", cue.kind, cue.name, cue.role, wanted=beats, beats=fit[1])


def _track_end(lattice: Lattice, music_end: int | None) -> tuple[int, bool]:
    """(Musikende, ob es erkannt ist), sonst das Ende des Grids. Automatische Memory Cues
    halten dazu eine Phrase Abstand (_auto_zone())."""
    if music_end is not None and 0 < music_end < lattice.n_bars:
        return int(music_end), True
    return lattice.n_bars, False


def build_cues(anchors: AnchorSet, features: BarFeatures, lattice: Lattice,
               max_memory_cues: int = 10,
               min_confidence: float | dict[str, float] = 0.4,
               slots: SlotPlan | None = None, music_end: int | None = None,
               duration: float = 0.0, phrase_bars=()) -> PlacementResult:
    """
    Die fertige Cue-Liste erzeugen.

    Args:
        slots: Belegung (slots.SlotPlan). Ohne sie entstehen keine Cues.
        music_end: Takt, ab dem nur noch der Ausklang laeuft (tail.music_end());
            ab dort entsteht kein Cue, auch kein Hot Cue, und kein Loop laeuft hinein.
        duration: Tracklaenge in Sekunden, Grenze fuer Loops (0 = letzter Schlag des Grids).
        phrase_bars: Takte, an denen eine Phrase beginnt (bevorzugt fuer Auto-Slots).
    """
    if slots is None:
        slots = SlotPlan(None)
    result = PlacementResult()

    # Ausklang am Trackende: dort entsteht kein Cue. Schon beim Anlegen pruefen,
    # nicht erst am Ende -- sonst belegte ein verworfener Kern- oder Regel-Cue einen
    # Memory-Platz, der den Auto-Slots dann fehlt.
    end, known = _track_end(lattice, music_end)
    limit_t = lattice.time_of_bar(end) - 0.05 if known else float("inf")

    def in_tail(kind: int, name: str, role: str, time_sec: float) -> bool:
        if time_sec < limit_t:
            return False
        result.note("tail", kind, name, role)
        return True

    def threshold_for(role: str) -> float:
        if isinstance(min_confidence, dict):
            return float(min_confidence.get(role, min_confidence.get("default", 0.4)))
        return float(min_confidence)

    def weak(anchor, limit: float, kind: int, name: str, role: str) -> bool:
        if anchor.confidence >= limit:
            return False
        result.note("weak", kind, name, role, confidence=round(float(anchor.confidence), 3), limit=round(limit, 3))
        return True

    result.checks = _checks(anchors, slots, threshold_for)

    # --- Rollen aus den Ankern ---
    placed_memory: list[int] = []        # belegte Takte
    cues: list[CuePoint] = []

    for role, (kind, label, color) in slots.structure.items():
        anchor = anchors.get(role)
        if anchor is None:
            result.note("missing", kind, label, role)
            continue
        # Regel: lieber keine Cue als eine falsche. Die Schwelle gilt je Rolle,
        # damit Hot C strenger oder lockerer sein kann als Hot A.
        if weak(anchor, threshold_for(role), kind, label, role):
            continue
        if in_tail(kind, label, role, anchor.time_sec):
            continue
        cues.append(CuePoint(
            time_sec=anchor.time_sec, kind=kind, name=label,
            comment=label, color=color,
            priority=1 if role in INTRO_ANCHORS else 2,
            role=role,
        ))
        if kind == 0:
            placed_memory.append(anchor.bar)

    # --- Eigene Regeln: "N Takte vor/nach Anker X" je Hot-Cue-/Memory-Slot ---
    # Rein additiv und nachgelagert: anchors ist zu diesem Zeitpunkt bereits
    # das fertige AnchorSet (alle Kernanker erkannt), eine eigene Regel liest
    # daraus nur -- die Erkennungsreihenfolge bleibt unberuehrt.
    auto_rules: list[tuple[str, dict]] = []
    for slot_id, rule in slots.custom:
        if rule["offset_bars"] == "auto":
            # Erst sammeln: Auto-Slots teilen sich die Plaetze, die nach
            # allen festen Cues noch frei sind.
            auto_rules.append((slot_id, rule))
            continue

        kind, label, ref = rule["kind"], rule["label"], rule["anchor"]
        ref_anchor = anchors.get(ref)
        if ref_anchor is None:
            result.note("missing", kind, label, ref)
            continue
        # Die Schwelle des Ankers, keine eigene: gilt Drop 2 als erkannt (Hot C), steht
        # auch der Cue 32 Schlaege davor (Hot B) fest.
        if weak(ref_anchor, threshold_for(ref), kind, label, ref):
            continue

        offset = rule["offset_bars"]
        target_bar = ref_anchor.bar - offset if rule["direction"] == "before" else ref_anchor.bar + offset
        if not (0 <= target_bar < lattice.n_bars):
            result.note("outside", kind, label, ref)
            continue
        if in_tail(kind, label, ref, lattice.time_of_bar(target_bar)):
            continue
        cues.append(CuePoint(
            time_sec=lattice.time_of_bar(target_bar), kind=kind,
            name=label, comment=label, color=rule["color"],
            priority=2, role=slot_id,
        ))
        if kind == 0:
            placed_memory.append(target_bar)

    # --- Auto-Slots: freie Memory-Plaetze auf die Zonen zwischen den Ankern ---
    if auto_rules and AUTO_ENABLED:
        auto_cues = _place_auto_cues(auto_rules, anchors, lattice, placed_memory,
                                     max_memory_cues, threshold_for, result, music_end,
                                     change_curve(features), phrase_bars)
        for bar, slot_id, label in auto_cues:
            cues.append(CuePoint(
                time_sec=lattice.time_of_bar(bar), kind=0, name=label,
                comment=label, color=slots.custom_color(slot_id), priority=3, role=slot_id,
            ))

    # Auto-Slots enden schon an den Zonengrenzen; das hier faengt nur noch Uebriges ab.
    cues = [c for c in cues if c.time_sec < limit_t]
    if known:
        loop_limit = lattice.time_of_bar(end)
    else:
        loop_limit = duration if duration > 0 else float(lattice.grid.times[-1])
    _apply_loops(cues, lattice, slots.loops, loop_limit, result)
    result.cues = _finalise(cues, max_memory_cues, result)

    if _only_intro(result.cues, slots):
        result.cues = []
        result.note("only_intro", 0, "", "intro_1")
    return result


def _checks(anchors: AnchorSet, slots: SlotPlan, threshold_for) -> list[dict]:
    """Wie sicher die belegten Stellen erkannt sind, in Track-Reihenfolge (fehlende hinten).
    Ohne das Intro: das ist keine Erkennung."""
    roles = [r for r in slots.structure]
    roles += [rule["anchor"] for _sid, rule in slots.custom if rule["offset_bars"] != "auto"]
    out = []
    for role in dict.fromkeys(roles):
        if role in INTRO_ANCHORS:
            continue
        anchor, limit = anchors.get(role), threshold_for(role)
        if anchor is None:
            out.append((float("inf"), {"role": role, "confidence": None, "limit": round(limit, 3), "level": "missing"}))
            continue
        conf = float(anchor.confidence)
        level = "weak" if conf < limit else "unsure" if conf < limit + (1 - limit) * UNSURE_MARGIN else "ok"
        out.append((anchor.time_sec, {"role": role, "confidence": round(conf, 3), "limit": round(limit, 3),
                                      "level": level}))
    return [c for _t, c in sorted(out, key=lambda x: x[0])]


def _only_intro(cues, slots: SlotPlan) -> bool:
    """Steht am Ende nur, was es an jedem Track gibt, obwohl mehr belegt ist?"""
    fixed_intro = {sid for sid, rule in slots.custom
                   if rule["anchor"] in INTRO_ANCHORS and rule["offset_bars"] != "auto"}
    intro = fixed_intro | set(INTRO_ANCHORS)
    wanted = set(slots.structure) | {sid for sid, _rule in slots.custom}
    return bool(cues) and all(c.role in intro for c in cues) and bool(wanted - intro)


# --- Auto-Slots (custom_cues.<memory_n>.offset_bars: "auto") ---
#
# Ein Auto-Slot steht fuer die Zone zwischen seinem Anker und dem naechsten SICHER
# erkannten Anker in Richtung direction. Ein unsicherer Anker dazwischen begrenzt
# nichts: die Zone laeuft ueber ihn hinweg, statt wegzufallen (sonst blieb der ganze
# Teil vor Break 2 leer, sobald Break 1 und Drop 1 unsicher waren, und alle Plaetze
# landeten am Trackende). In jeder Zone werden ab dem Zonenstart die Beats gezaehlt
# und ein 32er-Raster gelegt. Reichen die freien Memory-Plaetze nicht fuer jeden
# Rasterpunkt, gewinnen die Punkte, an denen sich die Musik aendert (Nutzervorgabe:
# nicht stumpf in der Mitte teilen): Bass, Drums oder Melodie setzen ein oder aus,
# eine Phrase beginnt. Dazu zaehlen das Gewicht der Zone und der Abstand zu den Cues,
# die schon stehen -- ohne Wechsel bleibt es also bei gleichmaessigen Abstaenden.
#
# Kalibriert am Gold-Set (tools/eval/memory_auto.py --analyse, 150 Tracks):
# Hand-Cues liegen zu 94-100 % im 32er-Raster vorwaerts ab dem Zonenstart. Der
# Anteil belegter 32er-Rasterpunkte ist das Gewicht -- Intro 75 %, Break 1 bis
# Drop 1 62 %, Drop-Zonen 56 %, Break 2 bis Drop 2 39 %, Outro 27 %.

AUTO_ENABLED = True     # nur fuer Vergleichslaeufe (tools/eval/memory_auto.py)

# Anker, die Zonen begrenzen, in Track-Reihenfolge -> Gewicht des Abschnitts, der dort
# beginnt. Reicht eine Zone ueber mehrere Abschnitte, zaehlt der erste.
AUTO_ZONE_WEIGHTS = {
    "intro_1": 0.75, "break1": 0.62, "drop1": 0.56,
    "break2": 0.39, "drop2": 0.56, "outro_start": 0.27,
}

# Nur diese Zonen duerfen ohne weiteren Anker bis zum Ende laufen. Sonst fuellte
# "nach Intro" einen Track, an dem nichts erkannt ist.
AUTO_OPEN_END = ("drop2", "outro_start")

# Punktwert eines Rasterpunkts = Zonengewicht / (1 + AUTO_ZONE_FILL * schon gesetzte in
# der Zone, damit keine Zone alle Plaetze nimmt) + AUTO_CHANGE * Wechsel (0..1) + AUTO_PHRASE am Phrasenanfang + AUTO_GAP je
# 32 Beats Abstand zum naechsten Cue oder Anker (hoechstens AUTO_GAP_MAX). Gemessen an
# 1.434 Tracks mit mehr Rasterpunkten als Plaetzen und der eigenen Slot-Belegung, siehe
# technical_functions.de.md.
AUTO_CHANGE = 0.5
AUTO_PHRASE = 0.2
AUTO_GAP = 0.2
AUTO_GAP_MAX = 3
AUTO_ZONE_FILL = 1.0

# Woran ein Wechsel gemessen wird, und ueber wie viele Takte davor und danach.
CHANGE_COLUMNS = ("sub_rms", "bass_rms", "mid_rms", "high_rms", "percussive_rms")
CHANGE_BARS = 4


def change_curve(features: BarFeatures | None) -> np.ndarray | None:
    """Je Takt 0..1, wie stark sich die Musik dort aendert: Mittel der CHANGE_BARS Takte
    davor gegen danach, ueber alle Frequenzbereiche. 1 = so stark wie die groessten
    Wechsel des Tracks (95. Perzentil). Nur gelesen, kein Merkmal fuer die Modelle."""
    columns = [c for c in CHANGE_COLUMNS if features is not None and features.has(c)]
    if not columns:
        return None
    x = np.stack([features[c] for c in columns], axis=1)
    n = len(x)
    total = np.vstack([np.zeros(x.shape[1]), np.cumsum(x, axis=0)])
    out = np.zeros(n)
    for b in range(1, n):
        lo, hi = max(0, b - CHANGE_BARS), min(n, b + CHANGE_BARS)
        out[b] = np.abs((total[hi] - total[b]) / (hi - b) - (total[b] - total[lo]) / (b - lo)).mean()
    top = float(np.percentile(out, 95))
    return np.clip(out / top, 0.0, 1.0) if top > 1e-9 else np.zeros(n)


def _auto_borders(anchors: AnchorSet, limit: float) -> dict[str, int]:
    """Sicher erkannte Zonengrenzen: Anker -> Takt."""
    out = {}
    for name in AUTO_ZONE_WEIGHTS:
        a = anchors.get(name)
        if a is not None and a.confidence >= limit:
            out[name] = int(a.bar)
    return out


def _auto_zone(anchor: str, direction: str, borders: dict[str, int], lattice: Lattice,
               music_end: int | None) -> tuple[str, int, int] | None:
    """Zone eines Auto-Slots mit sicherem Anker: (Startanker, Start, Ende)."""
    order = list(AUTO_ZONE_WEIGHTS)
    bar = borders[anchor]
    if direction == "before":
        # Dieselbe Zone wie "nach" dem Anker davor (bei gleichem Takt der spaetere).
        prev = [n for n in borders if borders[n] < bar]
        if not prev:
            return None
        anchor = max(prev, key=lambda n: (borders[n], order.index(n)))
        start, stop = borders[anchor], bar
    else:
        start = bar
        stop = min((b for b in borders.values() if b > bar), default=None)
        if stop is None:
            if anchor not in AUTO_OPEN_END:
                return None
            end = _track_end(lattice, music_end)[0]
            if end <= start:
                return None
            # Die letzten 32 Schlaege bleiben frei (Nutzervorgabe): fuer die Verteilung endet
            # der Track dort. Vor dem Ausklang bricht die Musik ab, das saehe sonst wie der
            # staerkste Wechsel aus. Ist der Rest kuerzer, bleibt die Zone leer.
            stop = max(start + 1, end - BARS_PER_PHRASE)

    return anchor, start, stop


def _place_auto_cues(auto_rules, anchors: AnchorSet, lattice: Lattice,
                     placed_memory, max_memory_cues: int, threshold_for,
                     result: PlacementResult, music_end: int | None = None,
                     change: np.ndarray | None = None, phrase_bars=()) -> list[tuple[int, str, str]]:
    """Auto-Slots aufloesen. Gibt (Takt, Slot-ID, Beschriftung) je Punkt zurueck."""
    limit = threshold_for("default")        # Einstellung "Uebrige Cues"
    borders = _auto_borders(anchors, limit)

    # Zonenstart -> Zone und erster Slot, der sie anfordert (liefert Beschriftung und
    # Farbe). Zeigen zwei Slots auf dieselbe Zone, zaehlt sie nur einmal.
    bounds: dict[int, tuple[str, int, int]] = {}
    zone_slot: dict[int, tuple[str, str]] = {}
    for slot_id, rule in auto_rules:
        label, ref = rule["label"], rule["anchor"]
        anchor = anchors.get(ref)
        if ref in AUTO_ZONE_WEIGHTS and ref not in borders and anchor is not None:
            # Wo der eigene Anker liegt, ist offen -- dann auch, was "davor" und "danach" ist.
            result.note("weak", 0, label, ref, limit=round(limit, 3),
                        confidence=round(float(anchor.confidence), 3))
            continue
        zone = _auto_zone(ref, rule["direction"], borders, lattice, music_end) if ref in borders else None
        if zone is None:
            result.note("zone", 0, label, ref)
            continue
        bounds.setdefault(zone[1], zone)
        zone_slot.setdefault(zone[1], (slot_id, label))

    # Zonen in Track-Reihenfolge -- bei gleichem Gewicht gewinnt die fruehere.
    zones = sorted(zone_slot)
    occupied = set(placed_memory)
    budget = max_memory_cues - len(placed_memory)
    if not zones:
        return []
    if budget <= 0:
        for z in zones:
            result.note("budget", 0, zone_slot[z][1], bounds[z][0])
        return []

    # Freie Rasterpunkte: Takt -> Zone. Der Zonenstart selbst zaehlt nicht.
    free = {b: z for z in zones for b in range(z + BARS_PER_PHRASE, bounds[z][2], BARS_PER_PHRASE)
            if b not in occupied}
    wanted = set(free.values())
    phrase_bars = set(phrase_bars)
    base = {b: (AUTO_CHANGE * float(change[b]) if change is not None and b < len(change) else 0.0)
            + (AUTO_PHRASE if b in phrase_bars else 0.0) for b in free}
    # Auch das Ende einer offenen Zone zaehlt als Nachbar: geteilt wird der Platz bis dorthin.
    near = occupied | set(borders.values()) | {bounds[z][2] for z in zones}
    count = dict.fromkeys(zones, 0)
    chosen: list[int] = []

    def value(b: int) -> float:
        gap = min(abs(b - n) for n in near) // BARS_PER_PHRASE
        weight = AUTO_ZONE_WEIGHTS[bounds[free[b]][0]] / (1 + AUTO_ZONE_FILL * count[free[b]])
        return weight + base[b] + AUTO_GAP * min(gap, AUTO_GAP_MAX)

    while len(chosen) < budget and len(chosen) < len(free):
        b = max((b for b in free if b not in chosen), key=lambda b: (round(value(b), 9), -b))
        chosen.append(b)
        near.add(b)
        count[free[b]] += 1

    for z in zones:
        # Eine Zone ohne freien Rasterpunkt ist kein Hinweis wert: dort gibt es nichts zu setzen.
        if z in wanted and not count[z]:
            result.note("budget", 0, zone_slot[z][1], bounds[z][0])
    return [(b, *zone_slot[free[b]]) for b in sorted(chosen)]


def _finalise(cues, max_memory_cues: int, result: PlacementResult):
    """Sortieren, doppelte Memory Cues entfernen, Memory-Budget durchsetzen."""
    cues.sort(key=lambda c: (c.time_sec, -c.kind, not c.loop_active))

    # Doppelte NUR unter Memory Cues entfernen. Ein Hot Cue und ein Memory Cue duerfen
    # auf derselben Zeit liegen, ebenso zwei Hot Cues: jeder hat seinen eigenen Platz, und
    # wer B und D belegt, will beide Tasten benutzen koennen. Auch ein Cue und ein Loop an
    # derselben Stelle bleiben beide: der Cue markiert sie, der Loop haelt sie.
    kept = []
    for cue in cues:
        twin = next((c for c in kept if cue.kind == 0 and c.kind == 0 and abs(c.time_sec - cue.time_sec) < 0.2
                     and (c.loop_end is None) == (cue.loop_end is None)), None)
        if twin is not None:
            result.note("same_spot", 0, cue.name, cue.role, other=twin.name)
            continue
        kept.append(cue)

    memory = [c for c in kept if c.kind == 0]
    if len(memory) > max_memory_cues:
        memory.sort(key=lambda c: (c.priority, c.time_sec))
        for cue in memory[max_memory_cues:]:
            result.note("budget", 0, cue.name, cue.role)
        keep = set(id(c) for c in memory[:max_memory_cues])
        kept = [c for c in kept if c.kind != 0 or id(c) in keep]

    # Loop-Hinweise nur zu Cues, die es noch gibt.
    roles = {c.role for c in kept}
    result.notes = [n for n in result.notes if not n["code"].startswith("loop_") or n["role"] in roles]
    kept.sort(key=lambda c: c.time_sec)
    return kept
