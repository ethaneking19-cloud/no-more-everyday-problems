"""
One-time extractor: pulls the written Privacy / Terms sections out of the
committed HTML (git HEAD) into content/legal.json so the builder renders them
instead of reading files it also writes.

    python tools/extract_legal.py
"""

import json
import os
import re
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "content", "legal.json")

PAGES = {
    "privacy": {
        "file": "privacy.html",
        "eyebrow": "Legal",
        "heading": "Privacy & Affiliate Disclosure",
        "intro": "How this site handles your data, and how the Amazon affiliate links work.",
    },
    "terms": {
        "file": "terms.html",
        "eyebrow": "Legal",
        "heading": "Terms of Use",
        "intro": "The short version of the rules for using this site and its recommendations.",
    },
}


def original(path):
    return subprocess.run(
        ["git", "show", f"HEAD:{path}"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout


def tidy(html):
    html = re.sub(r'\s*class="(panel|fade-up|delay-\d)[^"]*"', "", html)
    html = re.sub(r"<section[^>]*>|</section>", "", html)
    html = re.sub(r"\n\s*\n+", "\n", html)
    return html.strip()


def main():
    data = {}
    for key, meta in PAGES.items():
        source = original(meta["file"])
        main_block = re.search(r"<main[^>]*>(.*?)</main>", source, re.S)
        inner = main_block.group(1) if main_block else ""
        sections = re.findall(r"<section[^>]*>(.*?)</section>", inner, re.S)
        # first section is the old page hero, which the new template replaces
        body = sections[1:] if len(sections) > 1 else sections
        data[key] = {
            "eyebrow": meta["eyebrow"],
            "heading": meta["heading"],
            "intro": meta["intro"],
            "sections": [tidy(s) for s in body if tidy(s)],
        }
        print(f'{key}: {len(data[key]["sections"])} sections')

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
    print("wrote content/legal.json")


if __name__ == "__main__":
    main()
