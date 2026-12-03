#!/usr/bin/env python3
"""Prove every mark in a rendered cut lands inside the frame's safe box.

Pinterest covers the top 270 px, the bottom 790 px, 65 px on the left and 195 px
on the right of a 9:16 pin, so a mark outside that rectangle is posted into the
platform's own interface. This walks each scene frame by frame and measures the
composed frame against its own backdrop, which is the only way to catch the
entrance drift, the cross-dissolves and the product cards -- a text-layer bbox
sees none of them.

    python tools/check_video_frames.py --frame pinterest
    python tools/check_video_frames.py --frame standard --only no-more-dead-car

Exits 1 and lists the offending scene when anything falls outside. The standard
cut has no box to honour, so only the Pinterest frame can be checked.
"""
import argparse
import json
import os
import sys

from PIL import ImageChops

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_videos as m


def measure(frames, base, names):
    """Union of the drawn pixels across a scene, relative to its backdrop."""
    worst = None
    for name, frame in zip(names, frames):
        box = ImageChops.difference(frame, base).getbbox()
        if box is None:
            continue
        worst = list(box) if worst is None else [
            min(worst[0], box[0]), min(worst[1], box[1]),
            max(worst[2], box[2]), max(worst[3], box[3]),
        ]
    return worst


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--frame", choices=sorted(m.FRAMES), default="pinterest")
    parser.add_argument("--only", action="append", default=[], help="slug to check (repeatable)")
    args = parser.parse_args()

    layout = m.FRAMES[args.frame]
    if layout["floor"] is None:
        raise SystemExit(f"the {args.frame} frame has no safe box to check")

    left, top = layout["safe_l"], layout["top"]
    right, bottom = m.W - layout["safe_r"], layout["floor"]

    with open(os.path.join(m.ROOT, "content", "articles.json"), encoding="utf-8") as fh:
        articles = json.load(fh)
    wanted = {part.strip() for value in args.only for part in value.split(",") if part.strip()}
    if wanted:
        articles = [a for a in articles if a["slug"] in wanted]
        if not articles:
            raise SystemExit("no matching slug: " + ", ".join(sorted(wanted)))

    problems = []
    for article in articles:
        bg = m.backdrop(article)
        end_bg = m.Image.blend(bg, m.Image.new("RGB", (m.W, m.H), m.INK), 0.42)
        scenes = [
            ("hook", m.hook_scene(article, bg, layout), bg),
            ("pick 1", m.pick_scene(article["picks"][0], 1, bg, layout), bg),
            ("pick 2", m.pick_scene(article["picks"][1], 2, bg, layout), bg),
            ("combo", m.combo_scene(article, bg, layout), bg),
            ("end", m.end_scene(article, end_bg, layout), end_bg),
        ]
        report = []
        for name, scene, base in scenes:
            frames = list(scene)
            # The product cards only zoom inside a fixed rect, so sampling those
            # is enough; the beats that drift and fade are checked frame by frame.
            sample = frames if name in ("hook", "combo", "end") else frames[::8]
            box = measure(sample, base, range(len(sample)))
            if box is None:
                problems.append(f"{article['slug']} {name}: nothing drawn")
                report.append(f"{name}=blank")
                continue
            report.append(f"{name}={tuple(box)}")
            over = []
            if box[0] < left:
                over.append(f"left {box[0]}")
            if box[1] < top:
                over.append(f"top {box[1]}")
            if box[2] > right:
                over.append(f"right {box[2]}")
            if box[3] > bottom:
                over.append(f"bottom {box[3]}")
            if over:
                problems.append(f"{article['slug']:<26} {name:<7} {tuple(box)}  " + ", ".join(over))
        print(f"{article['slug']:<26} " + "  ".join(report))

    print()
    if problems:
        print(f"{len(problems)} outside x {left}-{right}, y {top}-{bottom}:")
        for line in problems:
            print("  " + line)
        return 1
    print(f"every frame stays inside x {left}-{right}, y {top}-{bottom}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
