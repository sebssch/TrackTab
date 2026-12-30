"""Baut aus den Einzelbildern von gif.mjs das GIF.  gif_compose.py <bilderordner> <ziel.gif>

Zoomt nach dem Oeffnen des Tracks auf die DJ-Ansicht und rafft die Wartezeiten.
"""
import json
import subprocess
import sys
from pathlib import Path

from PIL import Image

SOURCE = (1440, 860)                      # wie W/H in gif.mjs
WIDTH, FPS, HOLD_S = 960, 12, 1.0
HEIGHT = round(WIDTH * SOURCE[1] / SOURCE[0])
FULL = (0, 0, *SOURCE)
ZOOM = (296, 172, 1440, 172 + 1144 * SOURCE[1] / SOURCE[0])


def main(folder: Path, target: Path) -> None:
    meta = json.loads((folder / "meta.json").read_text())
    start = meta["marks"]["start"]
    mark = {name: t - start for name, t in meta["marks"].items()}
    frames = [(t - start, name) for name, t in meta["frames"]]
    click, cues_set = mark["autocue"] + 0.75, mark["play"] - 1.5
    # (von, bis, Tempo)
    parts = [(0.45, mark["list"], 1.0), (mark["list"], mark["open"] + 0.5, 1.3),
             (mark["open"] + 0.5, mark["autocue"], 1.25), (mark["autocue"], click, 1.0),
             (click, cues_set, 1.7), (cues_set, mark["end"], 1.0)]
    times = []
    for begin, end, speed in parts:
        while begin < end:
            times.append(begin)
            begin += speed / FPS
    times += [mark["end"]] * int(FPS * HOLD_S)

    ffmpeg = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{WIDTH}x{HEIGHT}",
         "-r", str(FPS), "-i", "-", "-filter_complex",
         "split[a][b];[a]palettegen=max_colors=160:stats_mode=full[p];"
         "[b][p]paletteuse=dither=none:diff_mode=rectangle", "-loop", "0", str(target)],
        stdin=subprocess.PIPE)
    zoom_from, zoom_to = mark["open"] + 1.5, mark["open"] + 2.4
    index, loaded, image = 0, None, None
    for t in times:
        while index + 1 < len(frames) and frames[index + 1][0] <= t:
            index += 1
        if loaded != index:
            image, loaded = Image.open(folder / frames[index][1]).convert("RGB"), index
        k = min(1.0, max(0.0, (t - zoom_from) / (zoom_to - zoom_from)))
        k = k * k * (3 - 2 * k)
        box = tuple(a + (b - a) * k for a, b in zip(FULL, ZOOM))
        ffmpeg.stdin.write(image.resize((WIDTH, HEIGHT), Image.LANCZOS, box=box).tobytes())
    ffmpeg.stdin.close()
    if ffmpeg.wait():
        raise SystemExit("ffmpeg fehlgeschlagen")
    print(f"ok   {target.name}: {len(times) / FPS:.1f} s, {target.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
