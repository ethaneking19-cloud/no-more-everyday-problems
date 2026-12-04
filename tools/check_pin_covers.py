#!/usr/bin/env python3
"""Prove every Pinterest clip opens on a readable hook, not a blank cover.

    python tools/check_pin_covers.py
    python tools/check_pin_covers.py --only no-more-lost-keys

Pinterest uses frame 0 of a video as the cover in the feed. A clip that starts
on its backdrop looks like an empty dark rectangle until someone plays it, so
this decodes the first frame of each rendered file and requires real text
pixels inside the safe box. Exits 1 and names the clip when a cover is blank.
"""

import argparse
import glob
import io
import os
import subprocess
import sys

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_videos as m

import imageio_ffmpeg

# A hook card puts roughly 1-3% of the frame in near-white text. A backdrop is
# below 0.1%, so this sits well clear of both.
MIN_BRIGHT = 0.005
BRIGHT_LEVEL = 200


def first_frame(ffmpeg, path):
    out = subprocess.run(
        [ffmpeg, "-loglevel", "error", "-i", path, "-frames:v", "1",
         "-f", "image2pipe", "-vcodec", "png", "-"],
        capture_output=True,
        check=True,
    ).stdout
    return Image.open(io.BytesIO(out)).convert("RGB")


def bright_fraction(frame, box):
    left, top, right, bottom = box
    crop = frame.crop((left, top, right, bottom))
    pixels = crop.load()
    bright = 0
    for y in range(crop.height):
        for x in range(crop.width):
            r, g, b = pixels[x, y]
            if (r * 299 + g * 587 + b * 114) // 1000 >= BRIGHT_LEVEL:
                bright += 1
    return bright / (crop.width * crop.height)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", action="append", default=[], help="slug to check (repeatable)")
    args = parser.parse_args()

    layout = m.FRAMES["pinterest"]
    box = (layout["safe_l"], layout["top"], m.W - layout["safe_r"], layout["floor"])
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()

    paths = sorted(glob.glob(os.path.join(m.ROOT, "videos", "pinterest", "*.mp4")))
    wanted = {part.strip() for value in args.only for part in value.split(",") if part.strip()}
    if wanted:
        paths = [p for p in paths if os.path.splitext(os.path.basename(p))[0] in wanted]
    if not paths:
        raise SystemExit("no clips found in videos/pinterest")

    problems = []
    for path in paths:
        slug = os.path.splitext(os.path.basename(path))[0]
        share = bright_fraction(first_frame(ffmpeg, path), box)
        status = "ok" if share >= MIN_BRIGHT else "BLANK"
        print(f"  {slug:<28} bright={share * 100:5.2f}%  {status}")
        if share < MIN_BRIGHT:
            problems.append(f"{slug}: first frame has {share * 100:.2f}% text, needs {MIN_BRIGHT * 100:.1f}%")

    print()
    if problems:
        print(f"{len(problems)} clip(s) would ship a blank cover:")
        for line in problems:
            print("  " + line)
        return 1
    print(f"all {len(paths)} clips open on a readable cover")
    return 0


if __name__ == "__main__":
    sys.exit(main())
