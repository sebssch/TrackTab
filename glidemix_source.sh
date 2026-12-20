#!/bin/bash
# TrackTab — GlideMix-1.3.0-Quellarchiv (Herkunft des Phrasenmodells)
# Eingebunden von fetch_models.sh (Modell herausziehen) und package_sources.sh
# (Quellcode zum Release, GPL). Nicht direkt aufrufen.
#
# Das Phrasenmodell ist fest eingefroren (siehe fetch_models.sh). Das Archiv
# kommt nicht mehr von GlideMix (dort entfernt), sondern:
#   1. vendor/sources/GlideMix-1.3.0-source.tar.xz (lokal, gitignored)
#   2. dist/sources/ (vom letzten package_sources.sh)
#   3. aus dem Quellarchiv eines TrackTab-Releases (TRACKTAB_SOURCES_URL)
# Jede Quelle wird gegen GLIDEMIX_ARCHIVE_SHA256 geprueft, danach liegt das
# Archiv unter 1.

GLIDEMIX_VERSION="1.3.0"
GLIDEMIX_ARCHIVE="GlideMix-${GLIDEMIX_VERSION}-source.tar.xz"
GLIDEMIX_ARCHIVE_SHA256="c97b148b6b9c0f1991948a40b5e03793afa9822c0089e09d7f53b793e45348c7"
GLIDEMIX_LOCAL="vendor/sources/$GLIDEMIX_ARCHIVE"
TRACKTAB_SOURCES_URL="https://github.com/sebssch/TrackTab/releases/download/v2.4.0/TrackTab-2.4.0-third-party-sources.zip"

_glidemix_ok() {
  [ -s "$1" ] && [ "$(shasum -a 256 "$1" | cut -d' ' -f1)" = "$GLIDEMIX_ARCHIVE_SHA256" ]
}

fetch_glidemix_archive() {
  _glidemix_ok "$GLIDEMIX_LOCAL" && return 0
  mkdir -p "$(dirname "$GLIDEMIX_LOCAL")"
  if _glidemix_ok "dist/sources/$GLIDEMIX_ARCHIVE"; then
    cp "dist/sources/$GLIDEMIX_ARCHIVE" "$GLIDEMIX_LOCAL"
    return 0
  fi
  local tmp
  tmp="$(mktemp -d)" || return 1
  echo "Lade $GLIDEMIX_ARCHIVE aus dem TrackTab-Quellarchiv (~180 MB) …"
  if ! curl -fsSL -o "$tmp/sources.zip" "$TRACKTAB_SOURCES_URL" || \
     ! unzip -q -j "$tmp/sources.zip" "sources/$GLIDEMIX_ARCHIVE" -d "$tmp"; then
    rm -rf "$tmp"; return 1
  fi
  if ! _glidemix_ok "$tmp/$GLIDEMIX_ARCHIVE"; then
    echo "FEHLER: Prüfsumme von $GLIDEMIX_ARCHIVE stimmt nicht — nicht übernommen."
    rm -rf "$tmp"; return 1
  fi
  mv "$tmp/$GLIDEMIX_ARCHIVE" "$GLIDEMIX_LOCAL"
  rm -rf "$tmp"
}
