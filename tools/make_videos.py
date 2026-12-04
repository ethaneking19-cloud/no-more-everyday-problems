#!/usr/bin/env python3
"""Render one vertical product video per guide into videos/.

    python tools/make_videos.py                 # every guide, one MP4 each
    python tools/make_videos.py --only no-more-lost-keys
    python tools/make_videos.py --frame pinterest   # safe-area cut for pins
    python tools/make_videos.py --no-audio      # silent files

Output is 1080x1920, 30 fps, 14.6 s, H.264 + AAC, ready for Reels, TikTok,
Shorts and Pinterest. Each video follows the same five beats:

    hook  ->  pick #1  ->  pick #2  ->  the two-item combo  ->  end card

videos/posts.json and videos/posts.md are rewritten afterwards with the
caption, hashtags, one tagged destination link per channel and the Pinterest
copy for every rendered file. `tools/check_video_frames.py` proves every mark
lands inside the frame's safe box.

Needs Pillow (already used by tools/make_og.py) and imageio-ffmpeg, which
ships a static ffmpeg binary:

    python -m pip install imageio-ffmpeg

Nothing here touches the site build: photos and copy come straight from
content/articles.json, so the videos always match the live guides.
"""

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
import wave
from array import array

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "videos")
POSTERS = os.path.join(OUT, "poster")
CACHE = os.path.join(OUT, ".cache")

W, H = 1080, 1920
FPS = 30

INK = (12, 20, 36)
CARD_INK = (23, 33, 53)
PAPER = (255, 253, 248)
ORANGE = (224, 89, 15)
BODY = (203, 209, 220)

BLACK = "C:/Windows/Fonts/seguibl.ttf"
REGULAR = "C:/Windows/Fonts/segoeui.ttf"
SEMIBOLD = "C:/Windows/Fonts/seguisb.ttf"

# Two compositions from the same scene code. `standard` is the TikTok / Reels /
# Shorts cut; `pinterest` keeps every word inside the rectangle Pinterest's own
# interface leaves visible (x 65-885, y 270-1130 of the 1080x1920 frame).
FRAMES = {
    "standard": {
        "safe_l": 96, "safe_r": 96, "top": 0, "floor": None,
        "bar_y": 0,  # progress bar along the very top edge
        "hook_head": 104, "hook_tail": 52, "hook_kicker": 26,
        "hook_span": 1920, "hook_bias": 20, "hook_foot_y": 1590,
        "pick_kicker_y": 226, "pick_kicker_size": 26,
        "pick_rank_y": 268, "pick_rank_size": 38,
        "card": (96, 360, 888, 620),
        "name_y": 1062, "name_size": 64, "name_max": 3,
        "desc_size": 36, "desc_max": 3,
        "brand_y": 1440,
        "combo_kick_y": 470, "combo_kick_size": 28,
        "combo_head_y": 540, "combo_head_size": 72,
        "combo_thumb_top": 900, "combo_thumb": 360, "combo_gap": 96,
        "combo_foot_y": 1530,
        "end_name_y": 560, "end_name_size": 104,
        "end_tag_y": 700, "end_tag_size": 32, "end_rule_y": 800,
        "end_label_y": 880, "end_label_size": 34,
        "end_domain_y": 936, "end_domain_size": 46,
        "end_slug_y": 1002, "end_slug_size": 46,
        "end_save_y": 1122, "end_save_size": 32,
        "end_note_y": 1288, "end_note_size": 28,
    },
    "pinterest": {
        "safe_l": 65, "safe_r": 195, "top": 270, "floor": 1130,
        # Pinterest's player draws its own progress in the top strip, and ours
        # would sit under the overlay, so this frame goes without one.
        "bar_y": None,
        "hook_head": 88, "hook_tail": 44, "hook_kicker": 22,
        "hook_span": 1400, "hook_bias": 0, "hook_foot_y": 1072,
        "pick_kicker_y": 272, "pick_kicker_size": 24,
        "pick_rank_y": 306, "pick_rank_size": 34,
        "card": (65, 360, 820, 472),
        "name_y": 856, "name_size": 54, "name_max": 2,
        "desc_size": 30, "desc_max": 3,
        "brand_y": None,
        "combo_kick_y": 300, "combo_kick_size": 26,
        "combo_head_y": 352, "combo_head_size": 60,
        "combo_thumb_top": 590, "combo_thumb": 340, "combo_gap": 90,
        "combo_foot_y": 1080,
        "end_name_y": 320, "end_name_size": 92,
        "end_tag_y": 428, "end_tag_size": 28, "end_rule_y": 492,
        "end_label_y": 546, "end_label_size": 30,
        "end_domain_y": 594, "end_domain_size": 42,
        "end_slug_y": 648, "end_slug_size": 42,
        "end_save_y": 738, "end_save_size": 28,
        "end_note_y": 840, "end_note_size": 30,
    },
}


def usable_width(L):
    return W - L["safe_l"] - L["safe_r"]


def center_x(L):
    return L["safe_l"] + usable_width(L) / 2

DUR = {"hook": 2.8, "pick": 3.2, "combo": 2.4, "end": 3.0}


def scene_frames(key):
    return int(DUR[key] * FPS)


# Two pick scenes share one duration, so the total is not sum(DUR.values()).
TOTAL_FRAMES = scene_frames("hook") + scene_frames("pick") * 2 + scene_frames("combo") + scene_frames("end")
TOTAL_SECONDS = TOTAL_FRAMES / FPS

# Copy repairs shared with build.py so the videos never ship a typo the site
# has already fixed.
TEXT_FIXES = {
    "The best combination for a organized space": "The best combination for an organized space",
}

TAGS = {
    "no-more-lost-keys": ["keytracker", "airtag", "lostkeys"],
    "no-more-clutter": ["declutter", "storagesolutions", "tidyhome"],
    "no-more-dead-phone": ["powerbank", "phonehacks", "charging"],
    "no-more-tangled-cables": ["cablemanagement", "desksetup", "workfromhome"],
    "no-more-slow-wifi": ["wifitips", "meshnetwork", "homewifi"],
    "no-more-pet-hair": ["pethair", "petcleanup", "dogmom"],
    "no-more-messy-car": ["carorganization", "carcleaning", "roadtrip"],
    "no-more-wrinkled-clothes": ["clothingcare", "laundryhacks", "steamer"],
    "no-more-snoozing-alarms": ["morningroutine", "sleephacks", "alarmclock"],
    "no-more-smelly-shoes": ["shoeodor", "shoecare", "freshfeet"],
    "no-more-stained-shirts": ["laundryhacks", "stainremover", "clothingcare"],
    "no-more-dead-car": ["jumpstarter", "carhacks", "roadside"],
    "no-more-cold-drafts": ["winterproofing", "homeimprovement", "draftstopper"],
    "no-more-smelly-fridge": ["fridgehacks", "kitchenorganization", "foodstorage"],
    "no-more-clogged-drain": ["showerdrain", "plumbing", "bathroomcleaning"],
    "no-more-light-sleep": ["sleephacks", "blackoutcurtains", "bedroomsetup"],
    "no-more-shoe-pile": ["entryway", "shoestorage", "frontdoor"],
}

CATEGORY_TAGS = {
    "home": ["homehacks", "organization", "tidyhome"],
    "tech": ["techhacks", "gadgets", "homeoffice"],
    "car": ["carhacks", "cartok", "roadtrip"],
}

# Where each channel can actually carry a link, so the posting copy never tells
# anyone to paste a URL into a caption that cannot be clicked.
CHANNELS = {
    "tiktok": ("TikTok", "bio link"),
    "instagram": ("Instagram", "bio link"),
    "youtube": ("YouTube", "video description"),
}


def _categories():
    """Read the category map from build.py so the two can never drift apart."""
    try:
        import importlib.util

        spec = importlib.util.spec_from_file_location("nmep_build", os.path.join(ROOT, "build.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return {slug: meta["category"] for slug, meta in module.GUIDES.items()}
    except Exception as error:
        # Better a warning than 17 posts silently re-tagged as #homehacks.
        print(f"  warning: could not read categories from build.py ({error})", file=sys.stderr)
        return {}


CATEGORIES = _categories()


def category_of(slug):
    """Which of the three site categories a guide belongs to."""
    return CATEGORIES.get(slug, "home")


_fonts = {}


def F(path, size):
    key = (path, size)
    if key not in _fonts:
        try:
            _fonts[key] = ImageFont.truetype(path, size)
        except OSError:
            _fonts[key] = ImageFont.load_default()
    return _fonts[key]


def clean(text):
    text = TEXT_FIXES.get(text, text or "")
    return re.sub(r"\s+([.,;:!?])", r"\1", text).strip()


def wrap(d, text, face, maxw):
    lines, line = [], ""
    for word in text.split():
        trial = (line + " " + word).strip()
        if d.textlength(trial, font=face) <= maxw or not line:
            line = trial
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def split_word(d, line, face, maxw):
    """Break a single unbreakable line into pieces that fit the column."""
    if d.textlength(line, font=face) <= maxw:
        return [line]
    pieces, piece = [], ""
    for ch in line:
        if piece and d.textlength(piece + ch, font=face) > maxw:
            pieces.append(piece)
            piece = ch
        else:
            piece += ch
    if piece:
        pieces.append(piece)
    return pieces


def fit(d, text, path, size, maxw, maxlines, minsize=30):
    """Largest size at which the text fits, else truncated with an ellipsis."""
    step = max(2, size // 22)
    while size >= minsize:
        face = F(path, size)
        lines = wrap(d, text, face, maxw)
        # wrap() cannot split one long word, so also reject a line that still
        # overhangs the column -- otherwise a future product name crosses the
        # edge of the safe box without a word of warning.
        widest = max((d.textlength(line, font=face) for line in lines), default=0)
        if len(lines) <= maxlines and widest <= maxw:
            return face, lines
        size -= step
    face = F(path, minsize)
    # Shrinking cannot save a word wider than the column, so break it instead of
    # letting it run past the edge of the safe box.
    lines = [piece for line in wrap(d, text, face, maxw) for piece in split_word(d, line, face, maxw)]
    if len(lines) > maxlines:
        print(f"  warning: copy truncated to fit the frame: {text[:70]!r}", file=sys.stderr)
        lines = lines[:maxlines]
        lines[-1] = lines[-1].rstrip(" .,;:") + "..."
    return face, lines


def tracked_width(d, text, face, tracking):
    return sum(d.textlength(ch, font=face) for ch in text) + tracking * (len(text) - 1)


def tracked(d, xy, text, face, fill, tracking=2):
    x, y = xy
    for ch in text:
        d.text((x, y), ch, font=face, fill=fill)
        x += d.textlength(ch, font=face) + tracking


def tracked_center(d, y, text, face, fill, tracking=2, cx=W / 2):
    width = tracked_width(d, text, face, tracking)
    tracked(d, (cx - width / 2, y), text, face, fill, tracking)


def ease_out(t):
    return 1 - (1 - max(0.0, min(1.0, t))) ** 3


def clamp01(value):
    return max(0.0, min(1.0, value))


def with_alpha(layer, k):
    if k >= 1:
        return layer
    out = layer.copy()
    out.putalpha(out.getchannel("A").point(lambda v: int(v * k)))
    return out


def edge(img, bg, i, n, fin=4, fout=5):
    """A quick dissolve through the backdrop between beats.

    Deliberately short: a long crossfade of two full layouts ghosts the text of
    one beat over the photo of the next.
    """
    if i < fin:
        return Image.blend(bg, img, i / fin)
    if i >= n - fout:
        return Image.blend(bg, img, (n - 1 - i) / fout)
    return img


def play(bg, layer, n, drift=0, fade=0.0, floor=None):
    """Settle one static layer onto the backdrop: fade in, drift up, hold.

    The drift sets every mark down by up to `drift` px before it settles, so a
    frame with a `floor` -- the last row the platform leaves visible -- clips
    that slide instead of letting the disclosure ride under the interface.
    """
    room = drift
    if floor is not None:
        box = layer.getchannel("A").getbbox()
        if box and box[3] > floor:
            raise ValueError(f"layer bottom {box[3]} sits below the visible floor {floor}")
        if box:
            room = max(0, min(drift, floor - box[3]))
    for i in range(n):
        t = i / (n - 1) if n > 1 else 1
        alpha = clamp01(t / fade) if fade else 1.0
        y = int(round((1 - ease_out(min(1.0, t / 0.5))) * room)) if room else 0
        shown = with_alpha(layer, alpha) if alpha < 1 else layer
        img = bg.copy()
        img.paste(shown, (0, y), shown)
        if i == 0 and not fade:
            # The very first frame is the cover Pinterest shows in the feed, so
            # it must already be the finished hook instead of a bare backdrop.
            yield img
        else:
            yield edge(img, bg, i, n)


def cover_crop(im, w, h):
    scale = max(w / im.width, h / im.height)
    im = im.resize((max(1, round(im.width * scale)), max(1, round(im.height * scale))), Image.Resampling.LANCZOS)
    left = (im.width - w) // 2
    top = (im.height - h) // 2
    return im.crop((left, top, left + w, top + h))


def backdrop(article):
    """Blurred, darkened cover photo: the texture behind every scene."""
    rel = article.get("cover_image") or article["picks"][0]["image"]
    path = os.path.join(ROOT, rel.replace("/", os.sep))
    im = cover_crop(Image.open(path).convert("RGB"), W, H)
    small = im.resize((W // 5, H // 5), Image.Resampling.BILINEAR).filter(ImageFilter.GaussianBlur(9))
    im = small.resize((W, H), Image.Resampling.BICUBIC)
    im = ImageEnhance.Brightness(im).enhance(0.5)
    return Image.blend(im, Image.new("RGB", (W, H), INK), 0.62)


def photo_fit(src, box_w, box_h, zoom):
    """Contain the whole product inside the box at one fractional zoom level."""
    scale = min(box_w / src.width, box_h / src.height) * zoom
    nw = max(1, round(src.width * scale))
    nh = max(1, round(src.height * scale))
    im = src.resize((nw, nh), Image.Resampling.LANCZOS)
    cw, ch = min(box_w, nw), min(box_h, nh)
    left = (nw - cw) // 2
    top = (nh - ch) // 2
    return im.crop((left, top, left + cw, top + ch))


def spotlight(src, w, h, zoom=1.0, radius=28, inset=12):
    """A rounded card holding the whole product at one zoom level.

    Every frame is resampled from the original photo, so the content inside the
    card keeps moving by fractions of a pixel instead of freezing between
    pre-rendered zoom steps and then jumping.
    """
    card = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(card).rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=CARD_INK + (235,))

    box_w, box_h = w - inset * 2, h - inset * 2
    photo = photo_fit(src, box_w, box_h, zoom)
    mask = Image.new("L", photo.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [0, 0, photo.width - 1, photo.height - 1], radius=max(6, radius - 12), fill=255
    )
    card.paste(photo, ((w - photo.width) // 2, (h - photo.height) // 2), mask)

    ImageDraw.Draw(card).rounded_rectangle(
        [0, 0, w - 1, h - 1], radius=radius, outline=(255, 255, 255, 34), width=2
    )
    return card


def split_hook(h1):
    for sep in (":", "?"):
        if sep in h1:
            head, tail = h1.split(sep, 1)
            return head.strip() + (sep if sep == "?" else ""), tail.strip()
    return h1.strip(), ""


def hook_scene(article, bg, L):
    n = scene_frames("hook")
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    safe = L["safe_l"]
    maxw = usable_width(L)

    head, tail = split_hook(clean(article["h1"]))
    head_face, head_lines = fit(d, head, BLACK, L["hook_head"], maxw, 4, 66)
    tail_face, tail_lines = (None, [])
    if tail:
        tail_face, tail_lines = fit(d, tail, SEMIBOLD, L["hook_tail"], maxw, 3, 34)

    kicker = F(SEMIBOLD, L["hook_kicker"])
    label = clean(article.get("eyebrow") or "No More Everyday Problems").upper()
    rule_after = 34

    head_h = len(head_lines) * head_face.size * 1.05
    tail_h = (len(tail_lines) * tail_face.size * 1.22 + 30) if tail_lines else 0
    total = 26 + 28 + head_h + rule_after + 6 + tail_h

    y = (L["hook_span"] - total) / 2 + L["hook_bias"]

    tracked(d, (safe, y), "NO MORE EVERYDAY PROBLEMS", F(SEMIBOLD, 22), ORANGE, 3.2)
    y += 52
    tracked(d, (safe, y), label[:44], kicker, (255, 255, 255, 150), 1.6)
    y += 56

    for line in head_lines:
        d.text((safe, y), line, font=head_face, fill=PAPER)
        y += head_face.size * 1.05

    y += rule_after
    d.rectangle([safe, y, safe + 92, y + 7], fill=ORANGE)
    y += 6 + 30

    for line in tail_lines:
        d.text((safe, y), line, font=tail_face, fill=(214, 220, 232))
        y += tail_face.size * 1.22

    foot = F(REGULAR, 30)
    d.text((safe, L["hook_foot_y"]), "Two products. One fix.", font=foot, fill=(255, 255, 255, 132))

    # No fade on the hook: frame 0 is the pin's cover, and a dissolve from the
    # backdrop made the whole video look like a black rectangle in the feed.
    yield from play(bg, layer, n, drift=34, fade=0.0, floor=L["floor"])


def pick_scene(pick, number, bg, L):
    n = scene_frames("pick")
    path = os.path.join(ROOT, pick["image"].replace("/", os.sep))
    src = Image.open(path).convert("RGB")
    safe = L["safe_l"]
    maxw = usable_width(L)
    card_x, card_y, card_w, card_h = L["card"]
    if not (
        card_x >= safe
        and card_x + card_w <= safe + maxw
        and card_y >= L["top"]
        and (L["floor"] is None or card_y + card_h <= L["floor"])
    ):
        raise ValueError(f"card {L['card']} falls outside the safe box (pick {number}: {pick['name']})")
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)

    tracked(d, (safe, L["pick_kicker_y"]), f"PICK 0{number}", F(SEMIBOLD, L["pick_kicker_size"]), ORANGE, 3.2)
    rank = clean(pick.get("rank") or "Also worth it")
    rank_face, rank_lines = fit(d, rank, SEMIBOLD, L["pick_rank_size"], maxw, 1, 26)
    d.text((safe, L["pick_rank_y"]), rank_lines[0], font=rank_face, fill=(255, 255, 255, 200))

    name_face, name_lines = fit(d, clean(pick["name"]), BLACK, L["name_size"], maxw, L["name_max"], 42)
    y = L["name_y"]
    for line in name_lines:
        d.text((safe, y), line, font=name_face, fill=PAPER)
        y += name_face.size * 1.08

    desc_face, desc_lines = fit(
        d, clean(pick.get("desc") or pick.get("alt") or ""), REGULAR, L["desc_size"], maxw, L["desc_max"], 27
    )
    y += 26
    for line in desc_lines:
        d.text((safe, y), line, font=desc_face, fill=BODY)
        y += desc_face.size * 1.32

    if L["brand_y"] is not None:
        brand = F(REGULAR, 27)
        d.rectangle([safe, L["brand_y"] + 22, safe + 26, L["brand_y"] + 26], fill=ORANGE)
        d.text((safe + 40, L["brand_y"]), "nomoreeverydayproblems.com", font=brand, fill=(255, 255, 255, 110))

    if L["floor"] is not None:
        box = layer.getchannel("A").getbbox()
        if box and box[3] > L["floor"]:
            raise ValueError(
                f"pick text bottom {box[3]} is below the visible floor {L['floor']} ({pick['name']})"
            )

    for i in range(n):
        t = i / (n - 1) if n > 1 else 1
        img = bg.copy()
        card = spotlight(src, card_w, card_h, zoom=1.0 + 0.05 * t)
        img.paste(card, (card_x, card_y), card)

        ta = clamp01((t - 0.10) / 0.30)
        if ta > 0:
            shown = with_alpha(layer, ta) if ta < 1 else layer
            img.paste(shown, (0, 0), shown)
        yield edge(img, bg, i, n)


def combo_scene(article, bg, L):
    n = scene_frames("combo")
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    safe = L["safe_l"]
    maxw = usable_width(L)
    cx = center_x(L)

    tracked_center(d, L["combo_kick_y"], "THE TWO-ITEM FIX", F(SEMIBOLD, L["combo_kick_size"]), ORANGE, 3.4, cx)

    heading = clean(article.get("rec_h2") or "The best combination")
    face, lines = fit(d, heading, BLACK, L["combo_head_size"], maxw, 3, 46)
    y = L["combo_head_y"]
    for line in lines:
        width = d.textlength(line, font=face)
        d.text((cx - width / 2, y), line, font=face, fill=PAPER)
        y += face.size * 1.12

    thumb, gap = L["combo_thumb"], L["combo_gap"]
    top = L["combo_thumb_top"]
    total = thumb * 2 + gap
    left = safe + (maxw - total) // 2
    picks = article["picks"][:2]

    for index, pick in enumerate(picks):
        src = Image.open(os.path.join(ROOT, pick["image"].replace("/", os.sep))).convert("RGB")
        card = spotlight(src, thumb, thumb, radius=24, inset=10)
        x = left + index * (thumb + gap)
        layer.alpha_composite(card, (x, top))
        name_face, name_lines = fit(d, clean(pick["name"]), SEMIBOLD, 28, thumb, 3, 22)
        ny = top + thumb + 26
        for line in name_lines:
            width = d.textlength(line, font=name_face)
            d.text((x + (thumb - width) / 2, ny), line, font=name_face, fill=(226, 231, 240))
            ny += name_face.size * 1.28

    cy = top + thumb // 2
    d.ellipse([cx - 34, cy - 34, cx + 34, cy + 34], fill=INK + (245,))
    d.ellipse([cx - 34, cy - 34, cx + 34, cy + 34], outline=ORANGE, width=3)
    d.line([cx - 15, cy, cx + 15, cy], fill=ORANGE, width=5)
    d.line([cx, cy - 15, cx, cy + 15], fill=ORANGE, width=5)

    d.text((safe, L["combo_foot_y"]), "Both picks are linked in the guide", font=F(REGULAR, 30), fill=(255, 255, 255, 120))

    yield from play(bg, layer, n, drift=26, floor=L["floor"])


def end_scene(article, bg, L):
    n = scene_frames("end")
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    cx = center_x(L)
    maxw = usable_width(L)

    no_more = F(BLACK, L["end_name_size"])
    width = d.textlength("NO MORE", font=no_more)
    d.text((cx - width / 2, L["end_name_y"]), "NO MORE", font=no_more, fill=PAPER)
    tracked_center(d, L["end_tag_y"], "EVERYDAY PROBLEMS", F(SEMIBOLD, L["end_tag_size"]), ORANGE, 5.0, cx)

    d.rectangle([cx - 46, L["end_rule_y"], cx + 46, L["end_rule_y"] + 6], fill=(255, 255, 255, 60))

    label = F(REGULAR, L["end_label_size"])
    text = "The full guide"
    width = d.textlength(text, font=label)
    d.text((cx - width / 2, L["end_label_y"]), text, font=label, fill=(255, 255, 255, 140))

    domain = F(SEMIBOLD, L["end_domain_size"])
    text = "nomoreeverydayproblems.com"
    width = d.textlength(text, font=domain)
    d.text((cx - width / 2, L["end_domain_y"]), text, font=domain, fill=PAPER)

    path_face = F(SEMIBOLD, L["end_slug_size"])
    text = "/" + article["slug"]
    width = d.textlength(text, font=path_face)
    d.text((cx - width / 2, L["end_slug_y"]), text, font=path_face, fill=ORANGE)

    save_face = F(REGULAR, L["end_save_size"])
    text = "Save this for the next time it happens."
    width = d.textlength(text, font=save_face)
    d.text((cx - width / 2, L["end_save_y"]), text, font=save_face, fill=(255, 255, 255, 130))

    # Kept inside the frame's safe box: the disclosure has to be readable in the
    # video, not behind a platform's own interface.
    note = F(REGULAR, L["end_note_size"])
    for line_index, line in enumerate(
        wrap(d, "Affiliate link: as an Amazon Associate I earn from qualifying purchases.", note, maxw)
    ):
        width = d.textlength(line, font=note)
        d.text((cx - width / 2, L["end_note_y"] + line_index * 40), line, font=note, fill=(172, 180, 196))

    yield from play(bg, layer, n, fade=0.22, floor=L["floor"])


def ffmpeg_exe():
    """A real ffmpeg binary, or a clear instruction instead of a stack trace."""
    try:
        import imageio_ffmpeg

        path = imageio_ffmpeg.get_ffmpeg_exe()
        if os.path.exists(path):
            return path
    except Exception:
        pass
    found = shutil.which("ffmpeg")
    if found:
        return found
    raise SystemExit("No ffmpeg found. Install it with:\n    python -m pip install imageio-ffmpeg")


def build_pad(seconds):
    """A quiet original pad (D add9), so the files are not silent."""
    os.makedirs(CACHE, exist_ok=True)
    # Keyed by length: a cached bed from an older cut must never be reused.
    path = os.path.join(CACHE, f"pad-{seconds:.1f}.wav")
    if os.path.exists(path):
        return path

    rate = 44100
    count = int(rate * seconds)
    freqs = (146.83, 220.00, 293.66, 369.99)
    amps = (0.42, 0.30, 0.20, 0.14)
    buf = [0.0] * count

    for freq, amp in zip(freqs, amps):
        step = 2 * math.pi * freq / rate
        for i in range(count):
            drift = 0.35 * math.sin(2 * math.pi * 0.07 * i / rate + freq)
            buf[i] += amp * math.sin(step * i + drift)

    tremolo = 2 * math.pi * 0.13 / rate
    fade = int(rate * 1.1)
    samples = array("h")
    for i, value in enumerate(buf):
        env = 1.0
        if i < fade:
            env = i / fade
        elif i > count - fade:
            env = max(0.0, (count - i) / fade)
        env *= 0.86 + 0.14 * math.sin(tremolo * i)
        sample = int(max(-1.0, min(1.0, value * env * 0.11)) * 32767)
        samples.append(sample)
        samples.append(sample)

    with wave.open(path, "wb") as fh:
        fh.setnchannels(2)
        fh.setsampwidth(2)
        fh.setframerate(rate)
        fh.writeframes(samples.tobytes())
    return path


def render(article, audio, layout, out_dir, poster_dir, log=print):
    slug = article["slug"]
    os.makedirs(poster_dir, exist_ok=True)
    mp4 = os.path.join(out_dir, slug + ".mp4")
    poster_path = os.path.join(poster_dir, slug + ".jpg")
    started = time.time()

    bg = backdrop(article)
    end_bg = Image.blend(bg, Image.new("RGB", (W, H), INK), 0.42)

    scenes = [
        hook_scene(article, bg, layout),
        pick_scene(article["picks"][0], 1, bg, layout),
        pick_scene(article["picks"][1], 2, bg, layout),
        combo_scene(article, bg, layout),
        end_scene(article, end_bg, layout),
    ]
    total = TOTAL_FRAMES
    poster_at = scene_frames("hook") + 46

    cmd = [
        ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y",
        "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
    ]
    if audio:
        cmd += ["-i", audio, "-c:a", "aac", "-b:a", "112k", "-shortest"]
    cmd += [
        "-c:v", "libx264", "-preset", "medium", "-crf", "20",
        "-pix_fmt", "yuv420p", "-profile:v", "high", "-level", "4.1",
        "-g", str(FPS * 2), "-movflags", "+faststart", mp4,
    ]

    log_path = os.path.join(CACHE, slug + ".ffmpeg.log")
    with open(log_path, "wb") as err:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=err)

    index = 0
    try:
        for scene in scenes:
            for frame in scene:
                if index == poster_at:
                    frame.save(poster_path, "JPEG", quality=90, optimize=True)
                if layout["bar_y"] is not None:
                    bar = max(0, int(W * index / total))
                    ImageDraw.Draw(frame).rectangle([0, layout["bar_y"], bar, layout["bar_y"] + 6], fill=ORANGE)
                proc.stdin.write(frame.tobytes())
                index += 1
    finally:
        proc.stdin.close()
        code = proc.wait()

    if code != 0:
        with open(log_path, "r", encoding="utf-8", errors="replace") as fh:
            tail = fh.read().strip().splitlines()[-6:]
        raise RuntimeError(f"ffmpeg failed for {slug}: " + " | ".join(tail))

    size_mb = os.path.getsize(mp4) / (1024 * 1024)
    log(
        f"  {slug:<24} {index / FPS:5.1f}s  {size_mb:4.1f} MB  "
        f"{time.time() - started:5.1f}s wall"
    )


def load_pin_copy():
    """Hand-written Pinterest copy, keyed by slug, or an empty mapping.

    This file is the single owner of the pin title, description and alt text.
    A re-render reads it instead of rebuilding generic copy, so a pin that was
    already reviewed cannot silently change under the person posting it.
    """
    path = os.path.join(ROOT, "content", "pinterest_copy.json")
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict):
        raise SystemExit(f"{path} must hold an object keyed by slug")
    return data


PIN_COPY = load_pin_copy()


def destination(article, source):
    """The URL to post, tagged so traffic can be attributed to one channel."""
    slug = article["slug"]
    return (
        f"https://nomoreeverydayproblems.com/{slug}"
        f"?utm_source={source}&utm_medium=video&utm_campaign={slug}"
    )


def social_copy(article):
    slug = article["slug"]
    # The tagged link belongs in the platform's link field, not in the
    # description people read: a raw ?utm_source=... line looks like spam.
    plain = "https://nomoreeverydayproblems.com/" + slug
    tags = CATEGORY_TAGS[category_of(slug)] + TAGS.get(slug, [])
    hashtags = " ".join(dict.fromkeys("#" + tag for tag in tags))
    head, tail = split_hook(clean(article["h1"]))
    first = head if not tail else head + (" " if head.endswith(("?", "!")) else ": ") + tail

    caption = (
        f"{first}\n\n"
        "Two products, one fix.\n"
        f"Full guide: nomoreeverydayproblems.com/{slug}\n\n"
        "As an Amazon Associate I earn from qualifying purchases.\n\n"
        f"{hashtags}"
    )

    summary = clean(article.get("description") or article.get("lead") or "")
    disclosure = "Affiliate link. As an Amazon Associate I earn from qualifying purchases."
    # Reserve room for the link and the disclosure so neither is ever truncated.
    tail_text = f" Full guide, with both picks: {plain}\n{disclosure}"
    room = max(0, 500 - len(tail_text) - 1)
    intro = summary[:room].rstrip()
    if room < len(summary):
        intro = intro.rsplit(" ", 1)[0].rstrip()
    if intro and intro[-1] not in ".!?":
        intro += "."
    pinterest = intro + tail_text
    override = PIN_COPY.get(slug) or {}
    return {
        "title": clean(article["h1"]),
        "caption": caption,
        "hashtags": hashtags,
        "pinterest_title": (override.get("title") or clean(article["h1"]))[:100],
        "pinterest_description": (override.get("description") or pinterest)[:500],
    }


def write_posts(articles, frame, out_dir):
    """Rewrite the posting copy for every guide that has a rendered file.

    Reads the output folder rather than the current --only selection, so
    re-rendering one guide never wipes the rest.
    """
    sources = ("pinterest",) if frame == "pinterest" else ("tiktok", "instagram", "youtube")
    rows = []
    for article in articles:
        mp4 = os.path.join(out_dir, article["slug"] + ".mp4")
        if not os.path.exists(mp4):
            continue
        poster = os.path.join(out_dir, "poster", article["slug"] + ".jpg")
        copy = social_copy(article)
        rows.append({
            "slug": article["slug"],
            "file": os.path.relpath(mp4, ROOT).replace(os.sep, "/"),
            "poster": os.path.relpath(poster, ROOT).replace(os.sep, "/") if os.path.exists(poster) else "",
            "seconds": round(TOTAL_SECONDS, 2),
            "aspect": "9:16 (1080x1920)",
            "picks": [p["name"] for p in article["picks"]],
            "alt": (PIN_COPY.get(article["slug"]) or {}).get("alt")
            or article["picks"][0].get("alt", ""),
            "destinations": {source: destination(article, source) for source in sources},
            **copy,
        })
    rows.sort(key=lambda r: r["slug"])

    with open(os.path.join(out_dir, "posts.json"), "w", encoding="utf-8") as fh:
        json.dump(rows, fh, indent=2, ensure_ascii=False)
        fh.write("\n")

    if frame == "pinterest":
        lines = [
            "# Pinterest video pins",
            "",
            f"{len(rows)} vertical clips, 1080x1920, {TOTAL_SECONDS:.1f} s each. Every word sits inside",
            "Pinterest's visible box (x 65-885, y 270-1130), the disclosure included.",
            "Regenerate with `python tools/make_videos.py --frame pinterest`.",
            "",
        ]
        for row in rows:
            lines += [
                f"## {row['title']}",
                "",
                f"- File: `{row['file']}`",
                f"- Poster: `{row['poster']}`",
                f"- Destination: {row['destinations']['pinterest']}",
                f"- Alt text: {row['alt']}",
                "",
                f"**Pin title**: {row['pinterest_title']}",
                "",
                f"**Pin description**: {row['pinterest_description']}",
                "",
            ]
    else:
        lines = [
            "# Product videos",
            "",
            f"{len(rows)} vertical clip{'s' if len(rows) != 1 else ''}, 1080x1920, ~{TOTAL_SECONDS:.1f} s each, "
            "captions burned in so they work muted.",
            "Regenerate with `python tools/make_videos.py`.",
            "",
        ]
        for row in rows:
            lines += [
                f"## {row['title']}",
                "",
                f"- File: `{row['file']}`",
                f"- Poster: `{row['poster']}`",
                f"- Products: {', '.join(row['picks'])}",
                "",
                "**TikTok / Reels / Shorts caption**",
                "",
                "```",
                row["caption"],
                "```",
                "",
                "**Where the tagged link goes**",
                "",
            ]
            for source, url in row["destinations"].items():
                label, where = CHANNELS[source]
                lines.append(f"- {label} ({where}): {url}")
            lines += [
                "",
                "TikTok and Instagram make one bio link clickable at a time, so point the "
                "bio at whichever guide you are pushing that week.",
                "",
                f"**Pinterest title**: {row['pinterest_title']}",
                "",
                f"**Pinterest description**: {row['pinterest_description']}",
                "",
            ]

    with open(os.path.join(out_dir, "posts.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))

    print(f"  wrote {len(rows)} entries to {os.path.relpath(out_dir, ROOT)}/posts.json and posts.md")


def main():
    parser = argparse.ArgumentParser(description="Render vertical product videos for every guide.")
    parser.add_argument("--only", action="append", default=[], help="slug to render (repeatable)")
    parser.add_argument("--frame", choices=sorted(FRAMES), default="standard",
                        help="standard = TikTok/Reels/Shorts, pinterest = safe-area cut")
    parser.add_argument("--no-audio", action="store_true", help="render silent files")
    parser.add_argument("--force", action="store_true", help="re-render files that already exist")
    parser.add_argument("--posts-only", action="store_true",
                        help="refresh posts.json and posts.md without rendering video")
    args = parser.parse_args()

    with open(os.path.join(ROOT, "content", "articles.json"), encoding="utf-8") as fh:
        articles = json.load(fh)
    everything = list(articles)

    wanted = set()
    for value in args.only:
        wanted.update(part.strip() for part in value.split(",") if part.strip())
    if wanted:
        unknown = wanted - {a["slug"] for a in articles}
        if unknown:
            raise SystemExit("Unknown slug(s): " + ", ".join(sorted(unknown)))
        articles = [a for a in articles if a["slug"] in wanted]

    layout = FRAMES[args.frame]
    if args.frame == "standard":
        out_dir, poster_dir = OUT, POSTERS
    else:
        out_dir = os.path.join(OUT, args.frame)
        poster_dir = os.path.join(out_dir, "poster")
    os.makedirs(poster_dir, exist_ok=True)
    if args.posts_only:
        write_posts(everything, args.frame, out_dir)
        return 0
    audio = None if args.no_audio else build_pad(TOTAL_SECONDS + 0.5)

    print(f"Rendering {len(articles)} {args.frame} video(s) into {os.path.relpath(out_dir, ROOT)} ...")
    for article in articles:
        target = os.path.join(out_dir, article["slug"] + ".mp4")
        if os.path.exists(target) and not args.force:
            print(f"  {article['slug']:<24} exists (use --force to re-render)")
            continue
        render(article, audio, layout, out_dir, poster_dir)

    write_posts(everything, args.frame, out_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
