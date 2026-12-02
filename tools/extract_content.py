"""
One-time content extractor for No More Everyday Problems.

Reads the existing hand-built/half-generated article pages and writes a single
structured content file (content/articles.json) that the new builder renders
from. This keeps all the researched copy and product picks while letting the
design be rebuilt from scratch.
"""

import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "content", "articles.json")

AMAZON = re.compile(r'https://www\.amazon\.com/[^"\s]+')
IMG = re.compile(r'<img[^>]*?src="([^"]+)"[^>]*?alt="([^"]*)"', re.S)
AMZ_LINK = re.compile(
    r'<a[^>]*class="([^"]*)"[^>]*href="(https://www\.amazon\.com/[^"]+)"[^>]*>(.*?)</a>', re.S
)


def clean(text):
    text = re.sub(r"<[^>]+>", " ", text)
    text = text.replace("&amp;", "&").replace("&nbsp;", " ")
    return re.sub(r"\s+", " ", text).strip()


def first(pattern, html, default=""):
    m = re.search(pattern, html, re.S)
    return clean(m.group(1)) if m else default


def bullets(block):
    m = re.search(r"<ul>(.*?)</ul>", block, re.S)
    if not m:
        return []
    return [clean(li) for li in re.findall(r"<li>(.*?)</li>", m.group(1), re.S)]


def amazon_in(block):
    m = AMAZON.search(block)
    return m.group(0) if m else ""


def strip_tracking(url):
    """Drop the placeholder tag so the builder/affiliate script owns it."""
    if not url:
        return ""
    url = re.sub(r"[?&]tag=YOURID-20", "", url)
    url = re.sub(r"[?&]tag=[^&]*", "", url)
    return url


def section(html, eyebrow):
    """Return the <section> containing a given eyebrow label."""
    for sec in re.findall(r"<section\b.*?</section>", html, re.S):
        if eyebrow in sec:
            return sec
    return ""


def parse_card(card):
    img = IMG.search(card)
    name = first(r"<strong>(.*?)</strong>", card) or first(r"<h3>(.*?)</h3>", card)
    desc = first(r'<p class="muted">(.*?)</p>', card)
    return {
        "rank": first(r'<span class="pick-rank">(.*?)</span>', card),
        "name": name,
        "image": img.group(1) if img else "",
        "alt": clean(img.group(2)) if img else name,
        "desc": desc,
        "bullets": bullets(card),
        "link": strip_tracking(amazon_in(card)),
    }


def parse(path):
    with open(path, "r", encoding="utf-8") as fh:
        html = fh.read()

    slug = os.path.basename(path).replace(".html", "")
    cover = re.search(r'<div class="cover-visual">\s*<img[^>]*src="([^"]+)"[^>]*alt="([^"]*)"', html, re.S)
    hero = re.search(r'<section class="panel fade-up">(.*?)</section>', html, re.S)
    hero_html = hero.group(1) if hero else html

    picks_block = re.search(r'<div class="picks-banner">(.*?)</div>\s*</section>', html, re.S)
    picks = []
    if picks_block:
        for card in re.findall(r'<div class="pick-card">(.*?)(?=<div class="pick-card">|$)', picks_block.group(1), re.S):
            picks.append(parse_card(card))
    picks = [p for p in picks if p["name"]]

    more_block = re.search(r'<div class="pick-grid">(.*?)</div>\s*</section>', html, re.S)
    more = []
    if more_block:
        for card in re.findall(r'<article class="product-card">(.*?)</article>', more_block.group(1), re.S):
            more.append(parse_card(card))
    more = [m for m in more if m["name"]]

    start = section(html, ">Start here<")
    why = section(html, ">Why this problem sticks<")
    rec = section(html, ">My recommendation<")

    rec_links = []
    for label, href in re.findall(r'<a[^>]*class="button button-secondary"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', rec, re.S):
        rec_links.append({"link": strip_tracking(label), "label": clean(href)})

    callout_block = section(html, 'class="callout-title"')

    table_rows = []
    table = re.search(r"<table>(.*?)</table>", html, re.S)
    if table:
        for row in re.findall(r"<tr>(.*?)</tr>", table.group(1), re.S):
            cells = re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, re.S)
            if len(cells) < 2:
                continue
            first_cell = cells[0]
            link = strip_tracking(amazon_in(first_cell))
            table_rows.append(
                {"name": clean(first_cell), "link": link, "cells": [clean(c) for c in cells[1:]]}
            )

    chips = [clean(c) for c in re.findall(r'<span class="chip[^"]*">(.*?)</span>', hero_html, re.S)]
    chips = [c for c in chips if c and "<" not in c]

    data = {
        "slug": slug,
        "problem": first(r'<div class="breadcrumbs">.*?/\s*(.*?)</div>', html),
        "eyebrow": first(r'<span class="eyebrow">(.*?)</span>', hero_html),
        "h1": first(r"<h1[^>]*>(.*?)</h1>", html),
        "title": first(r"<title>(.*?)\s*\|", html),
        "description": first(r'<meta\s+name="description"\s+content="(.*?)"', html),
        "lead": first(r'<p class="lead">(.*?)</p>', html),
        "chips": chips,
        "cover_image": cover.group(1) if cover else "",
        "cover_alt": clean(cover.group(2)) if cover else "",
        "start_h2": first(r"<h2>(.*?)</h2>", start),
        "start_copy": first(r'<p class="article-copy">(.*?)</p>', start),
        "start_link": strip_tracking(amazon_in(start)),
        "picks": picks,
        "why_h2": first(r"<h2>(.*?)</h2>", why),
        "why_copy": first(r'<p class="article-copy">(.*?)</p>', why),
        "tip_title": first(r'<h3 class="callout-title">(.*?)</h3>', callout_block),
        "tip_copy": first(r'<p class="muted">(.*?)</p>', callout_block),
        "more": more,
        "rec_h2": first(r"<h2>(.*?)</h2>", rec),
        "rec_copy": first(r'<p class="article-copy">(.*?)</p>', rec),
        "rec_links": rec_links,
        "table_rows": table_rows,
    }
    return data


def main():
    pages = sorted(
        f for f in os.listdir(ROOT) if f.startswith("no-more-") and f.endswith(".html")
    )
    out = []
    for page in pages:
        d = parse(os.path.join(ROOT, page))
        out.append(d)
        print(
            f'{page:34} picks={len(d["picks"])} more={len(d["more"])} '
            f'table={len(d["table_rows"])} chips={len(d["chips"])} '
            f'cover={"y" if d["cover_image"] else "N"} start={"y" if d["start_link"] else "N"}'
        )
        if len(d["picks"]) < 2:
            print("   !! expected 2 picks")
        if not d["start_h2"]:
            print("   !! missing start section")

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2, ensure_ascii=False)
    print(f"\nWrote {len(out)} articles to content/articles.json")


if __name__ == "__main__":
    main()
