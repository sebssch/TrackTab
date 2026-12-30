#!/bin/bash
# ╔══════════════════════════════════════════════════════════════╗
# ║  TrackTab — Starter                                           ║
# ╚══════════════════════════════════════════════════════════════╝
# Ohne Argumente: kompletter Durchlauf (scan + report).
# Mit Argumenten: direkt an die CLI durchgereicht, z.B.
#   ./run.command scan --limit 200
#   ./run.command check "/Pfad/zur/Datei.mp3"
#   ./run.command calibrate

cd "$(dirname "$0")" || exit 1

if [ ! -x ".venv/bin/python" ]; then
  echo "Richte die Python-Umgebung ein …"
  # Bevorzugt ein Python, für das es alle festgehaltenen Pakete gibt.
  PYTHON=python3
  for kandidat in python3.14 python3.13 python3.12; do
    if command -v "$kandidat" >/dev/null 2>&1; then PYTHON="$kandidat"; break; fi
  done
  "$PYTHON" -m venv .venv || exit 1
  if [ "$TRACKTAB_UNPINNED" = "1" ]; then
    echo "Achtung: Pakete werden ohne Prüfsummen in den aktuellen Versionen installiert."
    ./.venv/bin/python -m pip install --quiet -r requirements.txt
  else
    # Nur geprüfte Fassungen: pip vergleicht jede Datei mit requirements.lock.
    # Nie still auf ungeprüfte ausweichen, sonst wären die Prüfsummen wirkungslos.
    ./.venv/bin/python -m pip install --quiet --require-hashes --only-binary :all: -r requirements.lock
  fi || {
    rm -f .venv/bin/python        # unvollständig: der nächste Start richtet sie neu ein
    echo
    echo "Die Pakete ließen sich nicht installieren (Grund siehe oben)."
    echo "  - Keine Internetverbindung: später erneut starten."
    echo "  - „No matching distribution“: Für dieses Python ($("$PYTHON" -V 2>&1)) gibt es nicht alle"
    echo "    Pakete. Mit  brew install python@3.14  klappt es."
    echo "  - „HASHES“ oder „do not match“: Eine Datei weicht vom geprüften Stand ab. Nicht installieren."
    echo "Bewusst ohne Prüfung:  TRACKTAB_UNPINNED=1 ./run.command"
    exit 1
  }
fi

if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "ffmpeg fehlt. Installieren mit:  brew install ffmpeg"
  exit 1
fi

if [ $# -eq 0 ]; then
  ./.venv/bin/python -m app scan || exit 1
  ./.venv/bin/python -m app report || exit 1
  # serve statt open: nur mit laufendem Server bleiben ausgeblendete
  # Tracks dauerhaft gespeichert.
  ./.venv/bin/python -m app serve
else
  ./.venv/bin/python -m app "$@"
fi
