#!/bin/bash
# ╔══════════════════════════════════════════════════════════════╗
# ║  TrackTab — Modelle laden (Genre/Stimmung/Energie, Phrasen) ║
# ╚══════════════════════════════════════════════════════════════╝
# Laedt die Essentia-Modelle (MTG, Universitat Pompeu Fabra) einmalig nach
# vendor/models/essentia/. Lizenz der Modelle: CC BY-NC-SA 4.0 -- nur
# nicht-kommerzielle Nutzung (https://essentia.upf.edu/models.html).
#
# Welche Dateien gelten, steht in model_checksums.txt (im Repo): Vorhandene mit
# passender Pruefsumme werden nicht erneut geladen, eine geladene mit falscher
# wird verworfen. Eine neue Modellfassung heisst: dort bewusst eintragen.
# build_app.sh ruft dieses Skript auf; im Terminal-Betrieb genuegt ein
# einmaliger Aufruf, danach laeuft die Analyse ohne Netzwerk.

cd "$(dirname "$0")" || exit 1
set -e

DEST="vendor/models/essentia"
BASE="https://essentia.upf.edu/models"
mkdir -p "$DEST"

# Pfade relativ zu $BASE
FILES=(
  "feature-extractors/discogs-effnet/discogs-effnet-bsdynamic-1.onnx"
  "feature-extractors/discogs-effnet/discogs-effnet-bsdynamic-1.json"
  "classification-heads/mood_aggressive/mood_aggressive-discogs-effnet-1.onnx"
  "classification-heads/mood_aggressive/mood_aggressive-discogs-effnet-1.json"
  "classification-heads/mood_happy/mood_happy-discogs-effnet-1.onnx"
  "classification-heads/mood_happy/mood_happy-discogs-effnet-1.json"
  "classification-heads/mood_party/mood_party-discogs-effnet-1.onnx"
  "classification-heads/mood_party/mood_party-discogs-effnet-1.json"
  "classification-heads/mood_relaxed/mood_relaxed-discogs-effnet-1.onnx"
  "classification-heads/mood_relaxed/mood_relaxed-discogs-effnet-1.json"
  "classification-heads/mood_sad/mood_sad-discogs-effnet-1.onnx"
  "classification-heads/mood_sad/mood_sad-discogs-effnet-1.json"
  "classification-heads/danceability/danceability-discogs-effnet-1.onnx"
  "classification-heads/danceability/danceability-discogs-effnet-1.json"
  "classification-heads/mtg_jamendo_moodtheme/mtg_jamendo_moodtheme-discogs-effnet-1.onnx"
  "classification-heads/mtg_jamendo_moodtheme/mtg_jamendo_moodtheme-discogs-effnet-1.json"
)

SUMS="model_checksums.txt"
for rel in "${FILES[@]}"; do
  name="$(basename "$rel")"
  target="$DEST/$name"
  expected="$(grep " $name\$" "$SUMS" | cut -d' ' -f1)"
  if [ -z "$expected" ]; then
    echo "FEHLER: $name steht nicht in $SUMS."; exit 1
  fi
  if [ -s "$target" ]; then
    if [ "$expected" = "$(shasum -a 256 "$target" | cut -d' ' -f1)" ]; then
      continue
    fi
    echo "Prüfsumme weicht ab, lade neu: $name"
  fi
  echo "Lade $name …"
  # Der Server bricht grosse Downloads gelegentlich ab -- weiterladen statt
  # von vorn (-C -), auch ueber mehrere Versuche hinweg.
  for attempt in 1 2 3 4 5 6; do
    if curl -fsSL -C - --speed-limit 2000 --speed-time 60 \
         -o "$target.part" "$BASE/$rel"; then
      break
    fi
    [ "$attempt" = 6 ] && { echo "FEHLER: $name ließ sich nicht laden."; exit 1; }
    echo "  Abbruch, setze fort (Versuch $((attempt + 1))) …"
    sleep 2
  done
  if [ "$expected" != "$(shasum -a 256 "$target.part" | cut -d' ' -f1)" ]; then
    rm -f "$target.part"
    echo "FEHLER: $name ist nicht die geprüfte Datei (Prüfsumme) — verworfen."
    exit 1
  fi
  mv "$target.part" "$target"
done

echo "Modelle liegen in $DEST ($(du -sh "$DEST" | cut -f1))."

# ── Phrasenmodell (Beatgrid & Phrasen, app/phrases.py) ─────────────────────
# Fest eingefroren: unveraendert glidemix_phrases.onnx aus GlideMix 1.3.0
# (glidemix.com, GPL). Es wird bewusst NICHT mehr bei GlideMix geladen:
# GlideMix hat das 1.3.0-Release entfernt, das 2.0.0-Quellarchiv enthaelt das
# Modell nicht mehr (die 2.0.0-App bringt es byte-gleich mit, Rechenweg in
# mixhousephrasemodel.cpp/mixhousephrasedetector.cpp unveraendert, geprueft
# 2026-12-20). Kein Abgleich mit neueren GlideMix-Fassungen.
# Quelle ist unsere eigene, gepruefte Kopie des GlideMix-1.3.0-Quellarchivs
# (glidemix_source.sh: vendor/sources/, sonst aus dem Quellarchiv eines
# TrackTab-Releases).
# Ein Fehler bricht nichts ab: ohne Modell blendet die App die Funktion aus.
# Version, Pruefsummen und fetch_glidemix_archive() stehen in glidemix_source.sh.
. ./glidemix_source.sh
PHRASES_SHA256="a0c0b5d90d8f3899c29499b0d080334f1efbeebdb4578f3780f0cfd91181b89b"
PHRASES_DEST="vendor/models/phrases"
PHRASES_FILE="$PHRASES_DEST/phrases.onnx"

fetch_phrases() {
  if [ -s "$PHRASES_FILE" ]; then
    if [ "$(shasum -a 256 "$PHRASES_FILE" | cut -d' ' -f1)" = "$PHRASES_SHA256" ]; then
      return 0
    fi
    echo "Hinweis: $PHRASES_FILE ist nicht das Modell aus GlideMix $GLIDEMIX_VERSION — bleibt unverändert."
    echo "         Herkunft und Lizenz dieser Datei vor einer Weitergabe selbst klären."
    return 0
  fi
  fetch_glidemix_archive || return 1
  local tmp
  tmp="$(mktemp -d)" || return 1
  if ! tar -xJf "$GLIDEMIX_LOCAL" -C "$tmp" \
       "GlideMix-${GLIDEMIX_VERSION}-source/src/mixhouse/models/glidemix_phrases.onnx"; then
    rm -rf "$tmp"; return 1
  fi
  local got="$tmp/GlideMix-${GLIDEMIX_VERSION}-source/src/mixhouse/models/glidemix_phrases.onnx"
  if [ "$(shasum -a 256 "$got" | cut -d' ' -f1)" != "$PHRASES_SHA256" ]; then
    echo "FEHLER: Prüfsumme des Phrasenmodells stimmt nicht — nicht übernommen."
    rm -rf "$tmp"; return 1
  fi
  mkdir -p "$PHRASES_DEST"
  mv "$got" "$PHRASES_FILE"
  ( cd "$PHRASES_DEST" && shasum -a 256 phrases.onnx > SHA256SUMS )
  rm -rf "$tmp"
  echo "Phrasenmodell liegt in $PHRASES_FILE."
}
fetch_phrases || echo "Hinweis: Phrasenmodell ließ sich nicht laden — die App kommt ohne Phrasenerkennung."

# Stem-Trennung (Demucs): bewusst NICHT hier -- die Gewichte werden nicht
# mit der App ausgeliefert, der Nutzer laedt sie in den Einstellungen
# (app/stems.py, Lizenz siehe THIRD_PARTY_LICENSES.md).
