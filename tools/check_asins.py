"""Check that every ASIN the site recommends still resolves to a live product.

Amazon listings vanish quietly: a main pick goes out of stock or is replaced,
the guide keeps pointing at a dead page, and the page silently stops earning.
This script reads content/articles.json, fetches every /dp/ page once and
reports anything that is gone, out of stock or unreachable.

    python tools/check_asins.py            # everything
    python tools/check_asins.py --limit 5  # quick smoke test
    python tools/check_asins.py --slug no-more-clutter

Exit code is 1 when a link is dead, so a scheduled CI job goes red.

Fetching goes through curl on purpose: a plain urllib request with the same
headers is answered with a ~4 KB bot-check stub that has no <title>, which
looks exactly like a broken listing.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASIN_RE = re.compile(r"/dp/([A-Z0-9]{10})")
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
PAUSE = 4.0
STUB_BYTES = 20000  # anything smaller than this is Amazon's bot wall


def collect(articles, slug=None):
    """slug -> {asin: product name} for every product link in the content."""
    found = {}
    for a in articles:
        if slug and a["slug"] != slug:
            continue

        def add(url, name):
            m = ASIN_RE.search(url or "")
            if m:
                found.setdefault(a["slug"], {}).setdefault(m.group(1), name or "")

        for group in ("picks", "more"):
            for item in a.get(group) or []:
                add(item.get("link") or item.get("url"), item.get("name"))
        for row in a.get("table_rows") or []:
            add(row.get("link"), row.get("name"))
        for link in a.get("rec_links") or []:
            add(link.get("link"), link.get("label"))
        add(a.get("start_link"), "main pick")
    return found


def fetch(asin, curl="curl"):
    """Return dict(status, title, size, html) for one product page."""
    url = f"https://www.amazon.com/dp/{asin}"
    cmd = [
        curl, "-sL", "--compressed", "--max-time", "40",
        "-A", UA,
        "-H", "Accept-Language: en-US,en;q=0.9",
        "-w", "\n%{http_code}",
        url,
    ]
    try:
        out = subprocess.run(cmd, capture_output=True, timeout=70)
    except (subprocess.TimeoutExpired, OSError) as err:
        return {"status": 0, "title": "", "size": 0, "html": "", "error": str(err)}

    raw = out.stdout or b""
    body, _, tail = raw.rpartition(b"\n")
    try:
        status = int(tail.strip())
    except ValueError:
        body, status = raw, 0

    html = body.decode("utf-8", "replace")
    m = re.search(r"<title>(.*?)</title>", html, re.S)
    title = re.sub(r"\s+", " ", m.group(1)).strip() if m else ""
    return {"status": status, "title": title, "size": len(body), "html": html, "error": ""}


def verdict(result):
    """ok | blocked | gone | unavailable | error"""
    if result["error"] or result["status"] >= 500 or result["status"] == 0:
        return "error"
    if result["status"] != 200:
        return "gone"
    if result["size"] < STUB_BYTES and not result["title"]:
        return "blocked"
    low = result["title"].lower()
    if not result["title"] or "page not found" in low or "amazon.com" == low.strip():
        return "gone"
    if "currently unavailable" in result["html"].lower() and "add-to-cart-button" not in result["html"]:
        return "unavailable"
    return "ok"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--slug", default="")
    args = ap.parse_args()

    if not shutil.which("curl"):
        print("curl is required for this check")
        return 2

    with open(os.path.join(ROOT, "content", "articles.json"), encoding="utf-8") as fh:
        articles = json.load(fh)

    found = collect(articles, args.slug or None)
    pairs = [(slug, asin, name) for slug, items in found.items() for asin, name in items.items()]
    total = len(pairs)
    if args.limit:
        pairs = pairs[: args.limit]

    print(f"checking {len(pairs)} of {total} product links\n")
    problems, blocked = [], 0
    for i, (slug, asin, name) in enumerate(pairs, 1):
        result = fetch(asin)
        kind = verdict(result)
        if kind == "blocked":
            blocked += 1
        elif kind != "ok":
            problems.append((kind, slug, asin, name, result))
        label = {"ok": "ok", "blocked": "BLOCKED", "gone": "DEAD",
                 "unavailable": "OUT OF STOCK", "error": "ERROR"}[kind]
        print(f"[{i:2}/{len(pairs)}] {label:12} {asin}  {result['status']:>3}  {name[:40]}")
        if i < len(pairs):
            time.sleep(PAUSE)

    print()
    if blocked:
        print(f"note: {blocked} request(s) answered with Amazon's bot wall, not a real page.")
    if problems:
        print(f"{len(problems)} link(s) need attention:")
        for kind, slug, asin, name, result in problems:
            print(f"  {kind.upper():12} {asin}  {slug}  {name}  {result['title'][:70]}")
        return 1
    if blocked:
        print("no dead links found, but the result is incomplete while Amazon is blocking.")
        return 0
    print(f"all {len(pairs)} product links resolve")
    return 0


if __name__ == "__main__":
    sys.exit(main())
