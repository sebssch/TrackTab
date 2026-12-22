#!/bin/bash
# ╔══════════════════════════════════════════════════════════════╗
# ║  TrackTab — DMG packen                                        ║
# ╚══════════════════════════════════════════════════════════════╝
# Verpackt ein bereits gebautes "dist/TrackTab.app" (siehe build_app.sh)
# in eine einzelne "TrackTab-<version>.dmg" fuer die Weitergabe. Der
# Empfaenger braucht dafuer kein Terminal: DMG oeffnen, App auf die
# Programme-Verknuepfung ziehen, starten. Ohne Signatur blockt macOS den ersten
# Start (Systemeinstellungen -> Datenschutz & Sicherheit -> "Dennoch oeffnen").
#
# Bewusst getrennt von build_app.sh, nicht automatisch daran gekoppelt --
# nicht jeder App-Build braucht sofort eine neue DMG.

cd "$(dirname "$0")" || exit 1
set -e

if [ ! -d "dist/TrackTab.app" ]; then
  echo "FEHLER: dist/TrackTab.app fehlt. Erst  ./build_app.sh  ausfuehren."
  exit 1
fi
VENV="${TRACKTAB_VENV:-.venv}"      # wie in build_app.sh
if [ ! -x "$VENV/bin/python" ]; then
  echo "FEHLER: $VENV fehlt."
  exit 1
fi

VERSION=$("$VENV/bin/python" -c "from app import __version__; print(__version__)")
DMG_NAME="TrackTab-${VERSION}.dmg"
STAGING=$(mktemp -d)
trap 'rm -rf "$STAGING"' EXIT

echo "Version: $VERSION"
echo "Baue $DMG_NAME …"

# ditto statt cp: erhaelt Verknuepfungen und Signatur unveraendert.
ditto "dist/TrackTab.app" "$STAGING/TrackTab.app"
ln -s /Applications "$STAGING/Programme"

rm -f "dist/$DMG_NAME"
hdiutil create -volname "TrackTab $VERSION" \
  -srcfolder "$STAGING" \
  -fs HFS+ \
  -format UDZO \
  -ov \
  "dist/$DMG_NAME"

echo
echo "Fertig: dist/$DMG_NAME"
du -sh "dist/$DMG_NAME"
