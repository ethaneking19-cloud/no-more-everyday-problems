#!/usr/bin/env python3
"""Validate the Pinterest pin copy, and generate the sheet people paste from.

    python tools/check_pin_copy.py            # check, exit 1 on any problem
    python tools/check_pin_copy.py --write    # regenerate pinterest/next-3.md

`content/pinterest_copy.json` is the only owner of the title, description, alt
text and board. The sheet is rendered from it, so it cannot drift; the tagged
link lives in Pinterest's link field, never in the description people read.
"""

import argparse
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COPY = os.path.join(ROOT, "content", "pinterest_copy.json")
SHEET = os.path.join(ROOT, "pinterest", "next-3.md")
GENERATED = os.path.join(ROOT, "videos", "pinterest", "posts.json")
DISCLOSURE = "As an Amazon Associate I earn from qualifying purchases."
LIMITS = {"title": 100, "description": 500, "alt": 500}
BASE = "https://nomoreeverydayproblems.com"

HEADER = """# Next three pins — ready to publish

Generated from `content/pinterest_copy.json`; edit that file, then run
`python tools/check_pin_copy.py --write`. One a day, one guide each: upload the
clip, paste the title, description and alt text, paste the tagged URL into
Pinterest's link field, pick the board, publish.

Pinterest limits: title <= 100 characters, description <= 500, alt <= 500.
Video files live in `videos/pinterest/`, which git ignores.
"""


def link_for(slug):
    return (
        f"{BASE}/{slug}"
        f"?utm_source=pinterest&utm_medium=video&utm_campaign={slug}"
    )


def render_sheet(copy):
    parts = [HEADER]
    for index, (slug, entry) in enumerate(sorted(copy.items(), key=lambda kv: kv[1]["order"]), start=1):
        parts.append(
            f"\n## Pin {entry['order']} — {entry['label']}\n\n"
            f"- Video: `videos/pinterest/{slug}.mp4`\n"
            f"- Poster: `videos/pinterest/poster/{slug}.jpg`\n"
            f"- Board: **{entry['board']}**\n\n"
            f"**Title**\n\n```\n{entry['title']}\n```\n\n"
            f"**Description**\n\n```\n{entry['description']}\n```\n\n"
            f"**Alt text**\n\n```\n{entry['alt']}\n```\n\n"
            f"**Link field** (Pinterest's link box, not the description)\n\n"
            f"```\n{link_for(slug)}\n```\n"
        )
    return "".join(parts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="regenerate the sheet from the copy file")
    args = parser.parse_args()

    with open(COPY, encoding="utf-8") as fh:
        copy = json.load(fh)

    problems = []
    for slug, entry in sorted(copy.items()):
        for key, limit in LIMITS.items():
            value = (entry.get(key) or "").strip()
            if not value:
                problems.append(f"{slug}: {key} is empty")
            elif len(value) > limit:
                problems.append(f"{slug}: {key} is {len(value)} chars, limit {limit}")
        description = entry.get("description") or ""
        if DISCLOSURE not in description:
            problems.append(f"{slug}: description is missing the Amazon sentence")
        if "utm_" in description:
            problems.append(f"{slug}: description carries a tracking parameter; the link field owns it")
        if f"nomoreeverydayproblems.com/{slug}" not in description:
            problems.append(f"{slug}: description does not name the guide")
        if not entry.get("board"):
            problems.append(f"{slug}: no board named")
        if not entry.get("label") or not entry.get("order"):
            problems.append(f"{slug}: needs a label and an order for the sheet")

    rendered = render_sheet(copy)
    if args.write:
        with open(SHEET, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(rendered)
        print(f"wrote {os.path.relpath(SHEET, ROOT)}")
    else:
        with open(SHEET, encoding="utf-8") as fh:
            if fh.read() != rendered:
                problems.append("pinterest/next-3.md is out of date; run --write")

    if os.path.exists(GENERATED):
        with open(GENERATED, encoding="utf-8") as fh:
            generated = {row["slug"]: row for row in json.load(fh)}
        for slug, entry in sorted(copy.items()):
            row = generated.get(slug)
            if not row:
                continue
            for column, key in (("pinterest_title", "title"), ("pinterest_description", "description"), ("alt", "alt")):
                if (row.get(column) or "").strip() != (entry.get(key) or "").strip():
                    problems.append(f"{slug}: generated {column} is stale; run make_videos.py --posts-only")

    if problems:
        for problem in problems:
            print("FAIL " + problem)
        print(f"{len(problems)} problem(s)")
        return 1
    print(f"OK {len(copy)} pin(s): copy file, sheet and generated posts agree")
    return 0


if __name__ == "__main__":
    sys.exit(main())
