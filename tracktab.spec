# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller-Bauplan fuer 'TrackTab'."""

datas = [
    ("app/webui", "app/webui"),      # Weboberflaeche
    ("config.yaml", "."),            # dokumentierte Vorgabe, wird beim
                                      # ersten Start herauskopiert
    ("resources", "resources"),      # Standard-Ableton-Vorlage, siehe
]                                    # config.default_daw_template_path()

# Lizenztexte gehoeren in jede weitergegebene App (GPL-Teile, siehe LICENSE).
datas.append(("LICENSE", "."))
datas.append(("NOTICE.md", "."))
datas.append(("THIRD_PARTY_LICENSES.md", "."))
datas.append(("licenses", "licenses"))

import os
if os.path.isdir("vendor"):
    datas.append(("vendor", "vendor"))   # statisches ffmpeg/ffprobe und die
                                         # Essentia-Modelle (fetch_models.sh)

# Einzige Quelle der Versionsnummer ist app/__init__.py -- nicht hier
# zusaetzlich pflegen, sonst laufen App-Anzeige und Bundle-Version auseinander.
from app import __version__ as _version

# mutagen laedt beim Schreiben von ID3v2.3-Tags (Cover, Titel, ... in MP3s)
# Text-Codecs wie "utf-16-le" dynamisch per Namensstring nach (codecs.lookup).
# PyInstaller erkennt das nicht automatisch -> ohne diese Zeile fehlt das
# Codec-Modul im Bundle und der Schreibvorgang bricht mit
# "unknown encoding: utf-16-le" ab (im Dev-venv unsichtbar, da dort immer
# alle Codecs verfuegbar sind).
from PyInstaller.utils.hooks import collect_submodules
_encodings = collect_submodules("encodings")

# libsonare (BPM-/Tonart-Analyse, app/bpmkey.py) ist optional und wird lazy
# importiert -- PyInstaller sieht den Import deshalb nicht. Die native
# libsonare.dylib liegt neben den Python-Modulen im Paket und wird von
# libsonare/_ffi.py relativ zu seiner eigenen Datei gesucht; collect_dynamic_libs()
# legt sie im Bundle wieder in denselben Ordner. Fehlt das Paket im Build-venv
# (z. B. Intel-Mac), entsteht ein Bundle ohne die Funktion.
_sonare_binaries, _sonare_hidden = [], []
try:
    import libsonare  # noqa: F401
    from PyInstaller.utils.hooks import collect_dynamic_libs
    _sonare_binaries = collect_dynamic_libs("libsonare")
    _sonare_hidden = collect_submodules("libsonare")
except Exception:
    print("HINWEIS: libsonare nicht installiert -- Bundle ohne BPM-/Tonart-Analyse.")

# onnxruntime (Genre-/Stimmungs-Analyse, app/genremood.py) -- gleiche Lage
# wie libsonare: optional, lazy importiert, mit nativer Bibliothek im Paket.
_ort_binaries, _ort_hidden = [], []
try:
    import onnxruntime  # noqa: F401
    from PyInstaller.utils.hooks import collect_dynamic_libs
    _ort_binaries = collect_dynamic_libs("onnxruntime")
    _ort_hidden = collect_submodules("onnxruntime")
except Exception:
    print("HINWEIS: onnxruntime nicht installiert -- Bundle ohne Genre-/Stimmungs-Analyse.")

# LightGBM (Auto-Cue-Training in der App, app/autocue/training/) -- nur im Training
# importiert, Auto Cue selbst wertet die Baeume ohne LightGBM aus (trees.py). Den
# Rest (lib_lightgbm.dylib, libomp ueber dessen rpath) sammelt der Hook aus
# pyinstaller-hooks-contrib. libomp und scipy-Wheels haben ein eigenes Mindest-macOS
# (Homebrew-libomp = das des Bau-Rechners, scipy arm64 = 14): darunter meldet die
# App "Training nicht verfuegbar" (boost.available() laedt wirklich), der Rest
# laeuft weiter. Von scipy braucht LightGBM nur scipy.sparse.
_lgb_hidden = []
try:
    import lightgbm  # noqa: F401
    _lgb_hidden = collect_submodules("app.autocue.training")
except Exception:
    print("HINWEIS: lightgbm nicht installiert -- Bundle ohne Auto-Cue-Training.")
_SCIPY_UNUSED = ["scipy." + m for m in ("signal", "optimize", "stats", "interpolate", "integrate", "ndimage",
                                         "spatial", "io", "odr", "cluster", "datasets", "misc", "differentiate")]

a = Analysis(
    ["desktop_main.py"],
    pathex=[],
    binaries=_sonare_binaries + _ort_binaries,
    datas=datas,
    hiddenimports=["app.analyzer", "app.classify", "app.spectral", "app.probe",
                   "app.macapp", "app.bpmkey", "app.genremood", "app.stems", "app.stemjob"]
                  + _encodings + _sonare_hidden + _ort_hidden + _lgb_hidden,
    hookspath=[],
    # sklearn/pandas: optionale Extras von LightGBM, fuers Training nicht noetig.
    excludes=["tkinter", "matplotlib", "pytest", "PyInstaller", "sklearn", "pandas"] + _SCIPY_UNUSED,
    noarchive=False,
)
# Die Demucs-Gewichte duerfen nicht mit der App ausgeliefert werden (Lizenz, siehe
# NOTICE.md); der Nutzer laedt sie in den Einstellungen. Ein vorhandenes
# vendor/models/demucs/ aus dem Entwicklungsbetrieb bleibt deshalb draussen.
# vendor/sources/ (GlideMix-Quellarchiv, ~70 MB, glidemix_source.sh) braucht nur das
# Einrichten; der Quellcode liegt dem Release bei (package_sources.sh).
a.datas = [d for d in a.datas if not d[0].startswith(("vendor/models/demucs/", "vendor/sources/"))]
pyz = PYZ(a.pure)

exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="TrackTab",
    console=False,
    argv_emulation=False,
    target_arch=None,
)
# Mindest-macOS aus den Dateien selbst (min_macos.py). TRACKTAB_MIN_MACOS setzt
# den Wert von Hand, z. B. nach einem Test auf einem aelteren Mac.
import sys
sys.path.insert(0, SPECPATH)
import min_macos
_files = [(name, src) for name, src, _ in a.binaries]
_files += [(name, src) for name, src, _ in a.datas if name.startswith("vendor/")]
_lowest, _culprit = min_macos.lowest(_files)
_min_macos = os.environ.get("TRACKTAB_MIN_MACOS") or f"{_lowest[0]}.{_lowest[1]}"
print(f"MINDEST-MACOS: {_min_macos} (Dateien verlangen {_lowest[0]}.{_lowest[1]}, zuerst {_culprit})")

coll = COLLECT(exe, a.binaries, a.datas, name="TrackTab")

app = BUNDLE(
    coll,
    name="TrackTab.app",
    icon="build_assets/appicon.icns" if os.path.exists("build_assets/appicon.icns") else None,
    # Bundle-ID ab jetzt fest. macOS haengt erteilte Berechtigungen
    # (Festplattenzugriff, Automation fuer Music.app/Finder) an diese ID --
    # wer sie aendert, muss sie alle neu bestaetigen lassen.
    bundle_identifier="com.sgt.tracktab",
    info_plist={
        "CFBundleName": "TrackTab",
        "CFBundleDisplayName": "TrackTab — Music Library Toolkit by sgt.works",
        "CFBundleShortVersionString": _version,
        "CFBundleVersion": _version,
        "LSMinimumSystemVersion": _min_macos,
        "NSHighResolutionCapable": True,
        "LSUIElement": False,
        # Text der macOS-Rueckfrage, bevor die App Music.app/Finder steuert.
        "NSAppleEventsUsageDescription":
            "TrackTab gleicht Tags und Playlisten mit Music ab und legt Dateien über den Finder in den Papierkorb.",
        # Cocoa-Anwendung: macapp.py haengt eine echte NSApplication samt
        # Menueleiste davor, damit Cmd+Q und "Beenden" im Dock ankommen.
        "NSPrincipalClass": "NSApplication",
        # Eigenes URL-Schema, damit die "Server nicht erreichbar"-Seite der
        # PWA (app/webui/sw.js) die App per Klick starten kann, statt den
        # Umweg ueber Finder/Spotlight zu verlangen. macOS registriert das
        # Schema ueber die Launch-Services-Indizierung dieses Bundles, auch
        # ohne dass die App je gestartet wurde. macapp.py behandelt den
        # resultierenden Apple Event in application_openURLs_.
        "CFBundleURLTypes": [
            {
                "CFBundleURLName": "com.sgt.tracktab.start",
                "CFBundleURLSchemes": ["tracktab"],
            },
        ],
    },
)
