#!/usr/bin/env python3
"""Render one vertical product video per guide into videos/.

    python tools/make_videos.py                 # every guide, one MP4 each
    python tools/make_videos.py --only no-more-lost-keys
    python tools/make_videos.py --no-audio      # silent files

Output is 1080x1920, 30 fps, 14.6 s, H.264 + AAC, ready for Reels, TikTok,
Shorts and Pinterest. Each video follows the same five beats:

    hook  ->  pick #1  ->  pick #2  ->  the two-item combo  ->  end card

videos/posts.json and videos/posts.md are rewritten afterwards with the
caption, hashtags and Pinterest copy for every rendered file.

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
SAFE = 96

INK = (12, 20, 36)
CARD_INK = (23, 33, 53)
PAPER = (255, 253, 248)
ORANGE = (224, 89, 15)
BODY = (203, 209, 220)

BLACK = "C:/Windows/Fonts/seguibl.ttf"
REGULAR = "C:/Windows/Fonts/segoeui.ttf"
SEMIBOLD = "C:/Windows/Fonts/seguisb.ttf"

CARD_X, CARD_Y, CARD_W, CARD_H = SAFE, 360, 888, 620
NAME_Y = CARD_Y + CARD_H + 82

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


def fit(d, text, path, size, maxw, maxlines, minsize=30):
    """Largest size at which the text fits, else truncated with an ellipsis."""
    step = max(2, size // 22)
    while size >= minsize:
        face = F(path, size)
        lines = wrap(d, text, face, maxw)
        if len(lines) <= maxlines:
            return face, lines
        size -= step
    face = F(path, minsize)
    lines = wrap(d, text, face, maxw)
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


def tracked_center(d, y, text, face, fill, tracking=2):
    width = tracked_width(d, text, face, tracking)
    tracked(d, ((W - width) / 2, y), text, face, fill, tracking)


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


def play(bg, layer, n, drift=0, fade=0.0):
    """Settle one static layer onto the backdrop: fade in, drift up, hold."""
    for i in range(n):
        t = i / (n - 1) if n > 1 else 1
        alpha = clamp01(t / fade) if fade else 1.0
        y = int(round((1 - ease_out(min(1.0, t / 0.5))) * drift)) if drift else 0
        shown = with_alpha(layer, alpha) if alpha < 1 else layer
        img = bg.copy()
        img.paste(shown, (0, y), shown)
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


def spotlight(src, w=CARD_W, h=CARD_H, zoom=1.0, radius=28, inset=12):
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


def hook_scene(article, bg):
    n = scene_frames("hook")
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)

    head, tail = split_hook(clean(article["h1"]))
    head_face, head_lines = fit(d, head, BLACK, 104, W - SAFE * 2, 4, 66)
    tail_face, tail_lines = (None, [])
    if tail:
        tail_face, tail_lines = fit(d, tail, SEMIBOLD, 52, W - SAFE * 2, 3, 34)

    kicker = F(SEMIBOLD, 26)
    label = clean(article.get("eyebrow") or "No More Everyday Problems").upper()
    rule_after = 34

    head_h = len(head_lines) * head_face.size * 1.05
    tail_h = (len(tail_lines) * tail_face.size * 1.22 + 30) if tail_lines else 0
    total = 26 + 28 + head_h + rule_after + 6 + tail_h

    y = (H - total) / 2 + 20

    tracked(d, (SAFE, y), "NO MORE EVERYDAY PROBLEMS", F(SEMIBOLD, 22), ORANGE, 3.2)
    y += 52
    tracked(d, (SAFE, y), label[:44], kicker, (255, 255, 255, 150), 1.6)
    y += 56

    for line in head_lines:
        d.text((SAFE, y), line, font=head_face, fill=PAPER)
        y += head_face.size * 1.05

    y += rule_after
    d.rectangle([SAFE, y, SAFE + 92, y + 7], fill=ORANGE)
    y += 6 + 30

    for line in tail_lines:
        d.text((SAFE, y), line, font=tail_face, fill=(214, 220, 232))
        y += tail_face.size * 1.22

    foot = F(REGULAR, 30)
    d.text((SAFE, H - 330), "Two products. One fix.", font=foot, fill=(255, 255, 255, 132))

    # Legible within ~0.35 s: the first second is what decides the scroll.
    yield from play(bg, layer, n, drift=34, fade=0.12)


def pick_scene(pick, number, bg):
    n = scene_frames("pick")
    path = os.path.join(ROOT, pick["image"].replace("/", os.sep))
    src = Image.open(path).convert("RGB")

    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)

    tracked(d, (SAFE, 226), f"PICK 0{number}", F(SEMIBOLD, 26), ORANGE, 3.2)
    rank = clean(pick.get("rank") or "Also worth it")
    rank_face, rank_lines = fit(d, rank, SEMIBOLD, 38, W - SAFE * 2, 1, 26)
    d.text((SAFE, 268), rank_lines[0], font=rank_face, fill=(255, 255, 255, 200))

    name_face, name_lines = fit(d, clean(pick["name"]), BLACK, 64, W - SAFE * 2, 3, 42)
    y = NAME_Y
    for line in name_lines:
        d.text((SAFE, y), line, font=name_face, fill=PAPER)
        y += name_face.size * 1.08

    desc_face, desc_lines = fit(d, clean(pick.get("desc") or pick.get("alt") or ""), REGULAR, 36, W - SAFE * 2, 3, 27)
    y += 26
    for line in desc_lines:
        d.text((SAFE, y), line, font=desc_face, fill=BODY)
        y += desc_face.size * 1.32

    brand = F(REGULAR, 27)
    d.rectangle([SAFE, 1462, SAFE + 26, 1466], fill=ORANGE)
    d.text((SAFE + 40, 1440), "nomoreeverydayproblems.com", font=brand, fill=(255, 255, 255, 110))

    for i in range(n):
        t = i / (n - 1) if n > 1 else 1
        img = bg.copy()
        card = spotlight(src, CARD_W, CARD_H, zoom=1.0 + 0.05 * t)
        img.paste(card, (CARD_X, CARD_Y), card)

        ta = clamp01((t - 0.10) / 0.30)
        if ta > 0:
            shown = with_alpha(layer, ta) if ta < 1 else layer
            img.paste(shown, (0, 0), shown)
        yield edge(img, bg, i, n)


def combo_scene(article, bg):
    n = scene_frames("combo")
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)

    tracked_center(d, 470, "THE TWO-ITEM FIX", F(SEMIBOLD, 28), ORANGE, 3.4)

    heading = clean(article.get("rec_h2") or "The best combination")
    face, lines = fit(d, heading, BLACK, 72, W - SAFE * 2, 3, 46)
    y = 540
    for line in lines:
        width = d.textlength(line, font=face)
        d.text(((W - width) / 2, y), line, font=face, fill=PAPER)
        y += face.size * 1.12

    thumb, gap = 360, 96
    top = 900
    total = thumb * 2 + gap
    left = (W - total) // 2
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

    cx, cy = W // 2, top + thumb // 2
    d.ellipse([cx - 34, cy - 34, cx + 34, cy + 34], fill=INK + (245,))
    d.ellipse([cx - 34, cy - 34, cx + 34, cy + 34], outline=ORANGE, width=3)
    d.line([cx - 15, cy, cx + 15, cy], fill=ORANGE, width=5)
    d.line([cx, cy - 15, cx, cy + 15], fill=ORANGE, width=5)

    d.text((SAFE, 1530), "Both picks are linked in the guide", font=F(REGULAR, 30), fill=(255, 255, 255, 120))

    yield from play(bg, layer, n, drift=26)


def end_scene(article, bg):
    n = scene_frames("end")
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)

    no_more = F(BLACK, 104)
    width = d.textlength("NO MORE", font=no_more)
    d.text(((W - width) / 2, 560), "NO MORE", font=no_more, fill=PAPER)
    tracked_center(d, 700, "EVERYDAY PROBLEMS", F(SEMIBOLD, 32), ORANGE, 5.0)

    d.rectangle([W / 2 - 46, 800, W / 2 + 46, 806], fill=(255, 255, 255, 60))

    label = F(REGULAR, 34)
    text = "The full guide"
    width = d.textlength(text, font=label)
    d.text(((W - width) / 2, 880), text, font=label, fill=(255, 255, 255, 140))

    domain = F(SEMIBOLD, 46)
    text = "nomoreeverydayproblems.com"
    width = d.textlength(text, font=domain)
    d.text(((W - width) / 2, 936), text, font=domain, fill=PAPER)

    path_face = F(SEMIBOLD, 46)
    text = "/" + article["slug"]
    width = d.textlength(text, font=path_face)
    d.text(((W - width) / 2, 1002), text, font=path_face, fill=ORANGE)

    save_face = F(REGULAR, 32)
    text = "Save this for the next time it happens."
    width = d.textlength(text, font=save_face)
    d.text(((W - width) / 2, 1122), text, font=save_face, fill=(255, 255, 255, 130))

    # Sits well above the caption/UI band on TikTok and Reels: the disclosure
    # has to be readable in the frame, not behind a username.
    note = F(REGULAR, 28)
    for line_index, line in enumerate(
        wrap(d, "Affiliate link: as an Amazon Associate I earn from qualifying purchases.", note, W - SAFE * 2)
    ):
        width = d.textlength(line, font=note)
        d.text(((W - width) / 2, 1288 + line_index * 40), line, font=note, fill=(172, 180, 196))

    yield from play(bg, layer, n, fade=0.22)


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


def render(article, audio, log=print):
    slug = article["slug"]
    os.makedirs(POSTERS, exist_ok=True)
    mp4 = os.path.join(OUT, slug + ".mp4")
    poster_path = os.path.join(POSTERS, slug + ".jpg")
    started = time.time()

    bg = backdrop(article)
    end_bg = Image.blend(bg, Image.new("RGB", (W, H), INK), 0.42)

    scenes = [
        hook_scene(article, bg),
        pick_scene(article["picks"][0], 1, bg),
        pick_scene(article["picks"][1], 2, bg),
        combo_scene(article, bg),
        end_scene(article, end_bg),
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
                bar = max(0, int(W * index / total))
                ImageDraw.Draw(frame).rectangle([0, 0, bar, 6], fill=ORANGE)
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


def social_copy(article):
    slug = article["slug"]
    url = "https://nomoreeverydayproblems.com/" + slug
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
    tail_text = f" Full guide, with both picks: {url} {disclosure}"
    room = max(0, 500 - len(tail_text) - 1)
    intro = summary[:room].rstrip()
    if room < len(summary):
        intro = intro.rsplit(" ", 1)[0].rstrip()
    if intro and intro[-1] not in ".!?":
        intro += "."
    pinterest = intro + tail_text
    return {
        "title": clean(article["h1"]),
        "caption": caption,
        "hashtags": hashtags,
        "pinterest_title": clean(article["h1"])[:100],
        "pinterest_description": pinterest[:500],
        "url": url,
    }


def write_posts(articles):
    """Rewrite the posting copy for every guide that has a rendered file.

    Reads the output folder rather than the current --only selection, so
    re-rendering one guide never wipes the other sixteen entries.
    """
    rows = []
    for article in articles:
        mp4 = os.path.join(OUT, article["slug"] + ".mp4")
        if not os.path.exists(mp4):
            continue
        poster = os.path.join(POSTERS, article["slug"] + ".jpg")
        copy = social_copy(article)
        rows.append({
            "slug": article["slug"],
            "file": os.path.relpath(mp4, ROOT).replace(os.sep, "/"),
            "poster": os.path.relpath(poster, ROOT).replace(os.sep, "/") if os.path.exists(poster) else "",
            "seconds": round(TOTAL_SECONDS, 2),
            "aspect": "9:16 (1080x1920)",
            "picks": [p["name"] for p in article["picks"]],
            **copy,
        })
    rows.sort(key=lambda r: r["slug"])

    with open(os.path.join(OUT, "posts.json"), "w", encoding="utf-8") as fh:
        json.dump(rows, fh, indent=2, ensure_ascii=False)
        fh.write("\n")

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
            f"- Link: {row['url']}",
            "",
            "**TikTok / Reels / Shorts caption**",
            "",
            "```",
            row["caption"],
            "```",
            "",
            "**Pinterest**",
            "",
            f"Title: {row['pinterest_title']}",
            "",
            f"Description: {row['pinterest_description']}",
            "",
        ]
    with open(os.path.join(OUT, "posts.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))

    print(f"  wrote {len(rows)} entries to videos/posts.json and videos/posts.md")


def main():
    parser = argparse.ArgumentParser(description="Render vertical product videos for every guide.")
    parser.add_argument("--only", action="append", default=[], help="slug to render (repeatable)")
    parser.add_argument("--no-audio", action="store_true", help="render silent files")
    parser.add_argument("--force", action="store_true", help="re-render files that already exist")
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

    os.makedirs(OUT, exist_ok=True)
    os.makedirs(POSTERS, exist_ok=True)
    audio = None if args.no_audio else build_pad(TOTAL_SECONDS + 0.5)

    print(f"Rendering {len(articles)} video(s) into videos/ ...")
    for article in articles:
        target = os.path.join(OUT, article["slug"] + ".mp4")
        if os.path.exists(target) and not args.force:
            print(f"  {article['slug']:<24} exists (use --force to re-render)")
            continue
        render(article, audio)

    write_posts(everything)
    return 0


if __name__ == "__main__":
    sys.exit(main())
