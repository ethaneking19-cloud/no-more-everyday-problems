#!/usr/bin/env python3
"""Fail if the Pinterest pin copy drifts between its three representations.

    python tools/check_pin_copy.py

`content/pinterest_copy.json` is the owner. `pinterest/next-3.md` is the sheet a
person pastes from, and `videos/pinterest/posts.json` is what the generator
writes. If any of them disagree, or a field breaks a Pinterest limit, or the
required Amazon sentence is missing, this exits 1 and names the pin.
"""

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


def fail(message):
    print("FAIL " + message)
    return 1


def sections(text):
    """Split the sheet into {slug: block} using each block's video path."""
    blocks = re.split(r"\n## ", text)
    found = {}
    for block in blocks:
        match = re.search(r"videos/pinterest/(no-more-[a-z-]+)\.mp4", block)
        if match:
            found[match.group(1)] = block
    return found


def field(block, label):
    match = re.search(r"\*\*" + label + r"\*\*[^\n]*\n\s*```\s*(.*?)\s*```", block, re.S)
    return re.sub(r"\s+", " ", match.group(1)).strip() if match else None


def main():
    with open(COPY, encoding="utf-8") as fh:
        copy = json.load(fh)
    with open(SHEET, encoding="utf-8") as fh:
        blocks = sections(fh.read())

    problems = 0
    for slug, entry in sorted(copy.items()):
        for key, limit in LIMITS.items():
            value = (entry.get(key) or "").strip()
            if not value:
                problems += fail(f"{slug}: {key} is empty")
            elif len(value) > limit:
                problems += fail(f"{slug}: {key} is {len(value)} chars, limit {limit}")

        description = entry.get("description") or ""
        if DISCLOSURE not in description:
            problems += fail(f"{slug}: description is missing the Amazon sentence")
        if "utm_source=pinterest" not in description:
            problems += fail(f"{slug}: description has no tagged link")
        if not entry.get("board"):
            problems += fail(f"{slug}: no board named")

        block = blocks.get(slug)
        if not block:
            problems += fail(f"{slug}: missing from pinterest/next-3.md")
            continue
        for label, key in (("Title", "title"), ("Description", "description"), ("Alt text", "alt")):
            sheet_value = field(block, label)
            if sheet_value != (entry.get(key) or "").strip():
                problems += fail(f"{slug}: {label} differs between the sheet and the copy file")
        link = field(block, "Link field")
        if not link or link not in (entry.get("description") or ""):
            problems += fail(f"{slug}: link field is missing or absent from the description")

    if os.path.exists(GENERATED):
        with open(GENERATED, encoding="utf-8") as fh:
            generated = {row["slug"]: row for row in json.load(fh)}
        for slug, entry in sorted(copy.items()):
            row = generated.get(slug)
            if not row:
                continue
            for column, key in (("pinterest_title", "title"), ("pinterest_description", "description"), ("alt", "alt")):
                if (row.get(column) or "").strip() != (entry.get(key) or "").strip():
                    problems += fail(f"{slug}: generated {column} is stale, run make_videos.py --posts-only")

    if problems:
        print(f"{problems} problem(s)")
        return 1
    print(f"OK {len(copy)} pin(s): sheet, copy file and generated posts agree")
    return 0


if __name__ == "__main__":
    sys.exit(main())
