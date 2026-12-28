"""Erzeugt die Demo-Bibliothek neu: synthetische Tracks mit erfundenen Namen und
eigenen Covern, Scan, Playlisten, Statistik.  .venv/bin/python tools/screenshots/make_demo.py
"""
import io
import json
import os
import random
import runpy
import shutil
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).parent))
import demo_env  # noqa: E402

SR = 44100
rng = np.random.default_rng(7)
random.seed(7)

ARTISTS = ["Nova Harbor", "Paper Comets", "Lumen & Vale", "Kiro Stane", "The Glass Arcade",
           "Mira Solen", "Deep Orchard", "Vantablue", "Ivo Kestrel", "Sunday Voltage",
           "Coral Static", "Nachtfahrt"]
WORDS = ["Midnight", "Signal", "Golden", "Parallel", "Echo", "Summer", "Neon", "Gravity",
         "Ocean", "Wildfire", "Horizon", "Velvet", "Orbit", "Daybreak", "Mirage", "Pulse"]
NOUNS = ["Drive", "Lines", "Hour", "Lights", "Garden", "Motion", "Theory", "Skies", "Fever",
         "Bloom", "River", "Code"]
GENRES = [("House", 124), ("Tech House", 126), ("Melodic Techno", 123), ("Drum & Bass", 174),
          ("Dance Pop", 120), ("Trance", 136), ("Hip-Hop", 96), ("Deep House", 121)]
CAMELOT = ["8A", "9A", "7A", "8B", "11A", "4A", "2A", "10A", "5A", "12B"]
MOODS = ["happy", "party", "relaxed", "aggressive", "sad"]


def kick(n):
    t = np.arange(n) / SR
    return np.sin(2 * np.pi * (45 * t + 2.2 * (1 - np.exp(-t * 30)))) * np.exp(-t * 14)


def bar(bpm, root, part):
    beat = int(round(SR * 60 / bpm))
    out = np.zeros(beat * 4)
    k = kick(beat) * 0.8
    hat = rng.standard_normal(beat // 6) * np.exp(-np.arange(beat // 6) / (beat / 40)) * 0.16
    for i in range(4):
        s = i * beat
        if part in ("intro", "drop", "outro"):
            out[s:s + beat] += k
        if part in ("drop", "build", "intro"):
            out[s + beat // 2:s + beat // 2 + len(hat)] += hat
        if part == "drop":
            t = np.arange(beat // 2) / SR
            f = root * [1, 1, 1.5, 1.335][i]
            out[s + beat // 2:s + beat // 2 + len(t)] += 0.3 * np.tanh(3 * np.sin(2 * np.pi * f * t))
    if part in ("drop", "break", "build"):
        t = np.arange(len(out)) / SR
        for m in (4, 4.76, 6):
            out += 0.05 * np.sin(2 * np.pi * root * m * t) * np.minimum(1, t * 8)
    out += rng.standard_normal(len(out)) * (0.012 if part == "drop" else 0.003)
    return out


def render(bpm, root, seconds):
    bars = max(32, int(seconds / (240 / bpm) / 8) * 8)
    plan = [("intro", 2), ("build", 1), ("drop", 3), ("break", 2), ("build", 1),
            ("drop", 3), ("outro", 2)]
    total = sum(w for _, w in plan)
    cache, parts = {}, []
    for name, weight in plan:
        cache.setdefault(name, bar(bpm, root, name))
        parts += [cache[name]] * max(4, round(bars * weight / total / 4) * 4)
    return np.concatenate(parts)


def ramp(start, end, root):
    """Uebergangs-Track: festes Tempo, Rampe ueber 16 Takte, festes Tempo."""
    parts = [bar(start, root, "intro")] * 8 + [bar(start, root, "drop")] * 16
    parts += [bar(start + (end - start) * i / 16, root, "drop") for i in range(16)]
    parts += [bar(end, root, "drop")] * 24 + [bar(end, root, "outro")] * 8
    return np.concatenate(parts)


def cover(index, path):
    hue = (index * 47) % 360
    img = Image.new("RGB", (600, 600), f"hsl({hue},55%,22%)")
    d = ImageDraw.Draw(img)
    r = random.Random(index)
    for i in range(14):
        x, y, s = r.randrange(600), r.randrange(600), r.randrange(60, 320)
        colour = f"hsl({(hue + r.randrange(-60, 120)) % 360},70%,{r.randrange(35, 70)}%)"
        shape = index % 3
        if shape == 0:
            d.ellipse([x - s / 2, y - s / 2, x + s / 2, y + s / 2], outline=colour, width=14)
        elif shape == 1:
            d.polygon([(x, y - s / 2), (x + s / 2, y + s / 2), (x - s / 2, y + s / 2)], fill=colour)
        else:
            d.rectangle([x, i * 45, x + s, i * 45 + 22], fill=colour)
    img.save(path, quality=88)


def ff(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True)


def encode(samples, target, tags, art, kind):
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "a.wav"
        with wave.open(str(wav), "wb") as fh:
            fh.setnchannels(1)
            fh.setsampwidth(2)
            fh.setframerate(SR)
            fh.writeframes((np.clip(samples * 0.82, -1, 1) * 32767).astype("<i2").tobytes())
        source = wav
        if kind.startswith("from"):                   # hochgerechnete Bitrate
            source = Path(tmp) / "low.mp3"
            ff("-i", wav, "-ac", 2, "-c:a", "libmp3lame", "-b:a", f"{kind[4:]}k", source)
        meta = [x for k, v in tags.items() for x in ("-metadata", f"{k}={v}")]
        codec = {"m4a": ["-c:a", "aac", "-b:a", "256k"], "aiff": ["-c:a", "pcm_s16be", "-write_id3v2", 1]}.get(
            kind, ["-c:a", "libmp3lame", "-b:a", "320k", "-id3v2_version", 3])
        pic = ["-i", art, "-map", "0:a", "-map", "1:v", "-c:v", "copy", "-disposition:v", "attached_pic"] \
            if art else []
        ff("-i", source, *pic, "-ac", 2, *codec, *meta, target)


def build_files():
    shutil.rmtree(demo_env.DEMO, ignore_errors=True)
    demo_env.activate()
    art_dir = demo_env.DEMO / "art"
    art_dir.mkdir()
    titles = [f"{w} {n}" for w in WORDS for n in NOUNS]
    random.shuffle(titles)
    tracks = []
    for i in range(48):
        genre, bpm = GENRES[i % len(GENRES)]
        artist, title = ARTISTS[i % len(ARTISTS)], titles[i]
        if i % 5 == 0:
            title += " (Extended Mix)"
        kind = {3: "from128", 11: "from128", 19: "from96", 27: "from128", 14: "from192",
                33: "from192"}.get(i, "m4a" if i % 7 == 2 else "aiff" if i % 11 == 6 else "mp3")
        tracks.append(dict(artist=artist, title=title, genre=genre, bpm=bpm + i % 3 - 1, kind=kind,
                           key=CAMELOT[i % len(CAMELOT)], album=f"{titles[60 + i % 16]} EP",
                           year=2019 + i % 8, seconds=150 + (i * 13) % 80, art=i))
    # Auffaelligkeiten, Duplikate, Uebergang
    tracks[5]["artist"] += " ft. Mira Solen"
    tracks[9]["title"] = tracks[9]["title"].replace(" ", "_")
    tracks[17]["art"] = tracks[29]["art"] = tracks[41]["art"] = None
    for i in (2, 8):
        tracks.append(dict(tracks[i], kind="m4a" if tracks[i]["kind"] == "mp3" else "mp3",
                           folder="Promos"))
    tracks.append(dict(artist="Sunday Voltage", title="Crossfade City (100-128 Transition)",
                       genre="House", bpm=100, kind="mp3", key="8A", album="Transitions", year=2026,
                       seconds=170, art=50, ramp=(100, 128)))

    # Zwei Schreibweisen derselben Alben: Futter fuer die Zusammenfuehren-Vorschlaege.
    for a, b in ((12, 13), (20, 21)):
        tracks[a]["album"], tracks[b]["album"] = "City Sessions Vol. 1", "City Sessions Vol 1"
        tracks[b]["artist"] = tracks[a]["artist"]
    now = time.time()
    for n, t in enumerate(tracks):
        folder = demo_env.MUSIC / t.get("folder", t["artist"].split(" ft.")[0]) / t["album"]
        folder.mkdir(parents=True, exist_ok=True)
        ext = {"m4a": "m4a", "aiff": "aiff"}.get(t["kind"], "mp3")
        target = folder / f"{t['artist']} - {t['title']}.{ext}"
        art = None
        if t["art"] is not None:
            art = art_dir / f"{t['art']}.jpg"
            cover(t["art"], art)
        root = 55 * 2 ** (int(t["key"][:-1]) / 12)
        audio = ramp(*t["ramp"], root) if "ramp" in t else render(t["bpm"], root, t["seconds"])
        tags = {"title": t["title"], "artist": t["artist"], "album": t["album"], "genre": t["genre"],
                "date": t["year"], "TBPM": t["bpm"], "TKEY": t["key"],
                "comment": f"{t['key']} - {t['bpm']}"}
        encode(audio, target, tags, art, t["kind"])
        added = now - (n % 40) * 86400 * 6 - n * 3600
        os.utime(target, (added, added))
        t["path"] = str(target)
        print(f"{n + 1}/{len(tracks)} {target.name}")
    return tracks


def write_config(**extra):
    cfg = {"library_paths": [str(demo_env.MUSIC)], "extensions": [".mp3", ".m4a", ".aiff"],
           "watch_library": False, "cover_auto_fill": False, "update_check_on_start": False,
           "external_browser": "", "external_music": "", "external_rekordbox": ""}
    cfg.update(extra)
    import yaml
    (demo_env.DATA / "config.local.yaml").write_text(yaml.safe_dump(cfg), "utf-8")
    from app import config
    config.reload()


def cli(*args):
    sys.argv = ["app", *args]
    try:
        runpy.run_module("app", run_name="__main__")
    except SystemExit as exc:
        if exc.code:
            raise


def seed(tracks):
    from app import config
    import sqlite3
    con = sqlite3.connect(config.resolve(config.load()["db_path"]))
    now = time.time()
    for n, t in enumerate(tracks):
        added = os.path.getmtime(t["path"])
        con.execute("INSERT OR REPLACE INTO music_added VALUES (?,?,?)", (t["path"], added, now))
        moods = {m: round(random.random() * (0.9 if m != "sad" else 0.3), 2) for m in MOODS}
        moods["danceability"] = 0.8
        con.execute("INSERT OR REPLACE INTO genremood VALUES (?,?,?,?,?,?)",
                    (t["path"], json.dumps([[t["genre"], 0.62], ["House", 0.18]]), json.dumps(moods),
                     3 + (n * 5) % 7, "demo", now))
        for _ in range(random.randrange(0, 9) if n % 3 else 14):
            con.execute("INSERT INTO events (ts,kind,path,duration_s,in_music) VALUES (?,?,?,?,1)",
                        (now - random.randrange(0, 330) * 86400, "play", t["path"], t["seconds"]))
        if n % 6 == 0:
            con.execute("INSERT INTO user_tags VALUES (?,?,?)",
                        (t["path"], ["Warm-up", "Peak Time", "Closing"][n // 6 % 3], now))
    lists = [("demo-sets", None, "folder", "Sets", None, "fl7", None, None),
             ("demo-warm", "demo-sets", "playlist", "Warm-up", "sym:sunrise", "fl3", None, None),
             ("demo-peak", "demo-sets", "playlist", "Peak Time", "sym:flame", "fl1", None, None),
             ("demo-gen", "demo-sets", "generator", "Open Air 2027", "sym:music", "fl9", None, None),
             ("demo-fav", None, "playlist", "Favoriten", "sym:heart", "fl2", None, 1),
             ("demo-car", None, "playlist", "Auto", "sym:car", "fl8", None, 2),
             ("demo-smart", None, "smart", "Neu in 6 Monaten", "sym:clock", "fl4",
              json.dumps({"match": "all", "rules": [{"field": "da", "op": "in_last_days", "value": 180}]}), None)]
    for seq, (pid, parent, kind, name, icon, color, rules, slot) in enumerate(lists):
        con.execute("INSERT OR REPLACE INTO playlists (id,parent_id,kind,name,icon,color,rules,seq,ts,fav_slot)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (pid, parent, kind, name, icon, color, rules, seq, now, slot))
    for pid, step in (("demo-warm", 4), ("demo-peak", 3), ("demo-gen", 2), ("demo-fav", 7), ("demo-car", 9)):
        for pos, t in enumerate(tracks[::step][:14]):
            con.execute("INSERT OR REPLACE INTO playlist_items VALUES (?,?,?,?)", (pid, t["path"], pos, now))
    # Die leere Vorgabe-Merkliste weg, Aenderungsprotokoll fuer die Statistik.
    con.execute("DELETE FROM playlists WHERE name='Merken' AND id NOT LIKE 'demo-%'")
    con.commit()
    con.close()
    logs = config.resolve(config.load().get("logs_path", "logs"))
    logs.mkdir(parents=True, exist_ok=True)
    kinds = ["tag-edit", "umbenannt", "konvertiert", "cover", "verschoben", "tag-edit", "tag-edit"]
    for back in range(0, 340, 5):
        day = time.strftime("%Y-%m-%d", time.localtime(now - back * 86400))
        lines = [json.dumps({"time": "12:00:00", "action": random.choice(kinds), "path": random.choice(tracks)["path"]})
                 for _ in range(random.randrange(1, 9))]
        (logs / f"{day}.json").write_text("\n".join(lines) + "\n", "utf-8")


if __name__ == "__main__":
    tracks = build_files()
    write_config()
    cli("scan")
    seed(tracks)
    # Erst NACH dem Scan: Music.app und Rekordbox nur fuer die Anzeige (AppleScript ist
    # gesperrt, die Rekordbox-Datenbank gibt es nicht).
    write_config(external_music="/System/Applications/Music.app",
                 external_rekordbox="/Applications/rekordbox 7/rekordbox.app",
                 watch_library=False)
    cli("recheck-tags")
    cli("report")
    (demo_env.DEMO / "tracks.json").write_text(json.dumps(tracks, indent=1), "utf-8")
    print("Demo fertig:", demo_env.DEMO)
