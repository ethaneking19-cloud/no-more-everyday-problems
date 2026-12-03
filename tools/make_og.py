"""Generate a 1200x630 share card per guide into images/og/.

Run after editing content/articles.json:  python tools/make_og.py
build.py refuses to build if a card is missing, so this must run before a build
that includes a new guide.
"""

import json
import os
import sys
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "images", "og")
W, H = 1200, 630

INK = (12, 20, 36)
ORANGE = (224, 89, 15)
PAPER = (255, 253, 248)
MUTED = (108, 114, 130)

BOLD = "C:/Windows/Fonts/segoeuib.ttf"
REGULAR = "C:/Windows/Fonts/segoeui.ttf"


def font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()


def cover_crop(path, size):
    im = Image.open(path).convert("RGB")
    tw, th = size
    scale = max(tw / im.width, th / im.height)
    im = im.resize((max(1, round(im.width * scale)), max(1, round(im.height * scale))), Image.LANCZOS)
    left = (im.width - tw) // 2
    top = (im.height - th) // 2
    return im.crop((left, top, left + tw, top + th))


def wrap(draw, text, face, max_width):
    words = text.split()
    lines, line = [], ""
    for word in words:
        trial = (line + " " + word).strip()
        if draw.textlength(trial, font=face) <= max_width or not line:
            line = trial
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def card(slug, title, eyebrow, image_path):
    im = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(im)

    # product photo, right half, bled to the edges
    media_w = 470
    if image_path and os.path.exists(image_path):
        photo = cover_crop(image_path, (media_w, H))
        im.paste(photo, (W - media_w, 0))
    d.rectangle([W - media_w, 0, W - media_w + 4, H], fill=ORANGE)

    small = font(BOLD, 22)
    d.text((72, 66), "NO MORE EVERYDAY PROBLEMS", font=small, fill=ORANGE)

    head = font(BOLD, 60)
    lines = wrap(d, title, head, W - media_w - 130)[:4]
    y = 150
    for line in lines:
        d.text((72, y), line, font=head, fill=INK)
        y += 74

    d.rectangle([72, y + 26, 132, y + 34], fill=ORANGE)

    tag = font(REGULAR, 28)
    d.text((72, y + 66), eyebrow[:64], font=tag, fill=MUTED)
    d.text((72, H - 74), "nomoreeverydayproblems.com", font=font(REGULAR, 26), fill=MUTED)

    out = os.path.join(OUT, slug + ".jpg")
    im.save(out, "JPEG", quality=84, optimize=True, progressive=True)
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(ROOT, "content", "articles.json"), encoding="utf-8") as fh:
        articles = json.load(fh)

    written = 0
    for a in articles:
        slug = a["slug"]
        image = a.get("cover_image") or (a["picks"][0]["image"] if a.get("picks") else "")
        image_path = os.path.join(ROOT, image.replace("/", os.sep)) if image else ""
        path = card(slug, a["h1"], a.get("eyebrow") or "", image_path)
        written += 1
        print("  ", os.path.basename(path))
    print(f"{written} share cards written to images/og/")


if __name__ == "__main__":
    sys.exit(main())
