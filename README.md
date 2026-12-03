# No More Everyday Problems

**Short, honest product guides for the everyday annoyances that should be easier to fix.**

A static Amazon Associates site: seventeen guides, each with a clear recommendation,
two top picks, cheaper alternatives, a comparison table, and direct Amazon links.

---

## Start here

```bash
# rebuild every page after editing content
python build.py

# preview locally
python -m http.server 8777 --bind 127.0.0.1
# then open http://127.0.0.1:8777
```

There is no install step and no framework: the output is plain HTML, CSS and
JavaScript that works on Netlify, Cloudflare Pages/Workers, GitHub Pages or any
static host.

---

## Turn on your affiliate earnings (one line)

All Amazon links are real Amazon search/product links. Your Associates tag lives
in exactly one place, `AMAZON_TAG` in **`build.py`**:

```python
AMAZON_TAG = "yoursite-20"  # your Amazon Associates tracking ID
```

The build adds it to every Amazon link that has no tag of its own, so a visitor
without JavaScript still earns the click. It then checks the finished HTML and
stops with an error if any link would earn nothing: a missing or different tag,
a duplicate `tag=`, a short link (`amzn.to`, `a.co`) or a non-US storefront all
fail the build instead of deploying quietly.

`rel="sponsored noopener"` is baked into the links the same way. Nothing rewrites
the tag at runtime, so a cached script or a browser setting cannot send a click
to a different account. An empty tag stops the build rather than shipping pages
that cannot earn.

---

## How the site is built

```
content/articles.json   All guide copy: intros, picks, bullets, tips, tables
build.py                Renders every page from that content
styles.css              The whole design system (no framework)
app.js                  Guide search + category filter, footer year
images/                 Product photos and illustrations
```

`python build.py` writes `index.html`, the `no-more-*.html` guide pages,
`privacy.html`, `terms.html` and `sitemap.xml`. Never hand-edit those generated
pages — the change will be overwritten on the next build. Edit the JSON (or the
templates in `build.py`) instead.

### Add a new guide

1. Add an entry to `content/articles.json` (copy an existing guide and change the
   copy, images, links and table rows). The `slug` becomes the file name.
2. Add display metadata for that slug to `GUIDES` in `build.py` (category, icon,
   one-line card description).
3. Run `python build.py`.

### Change which product a pick links to

Each guide's two main picks point at exact Amazon product pages (`/dp/ASIN`),
not search results. To swap one, change its ASIN in `LINKS` inside
`tools/apply_product_links.py`, then run:

```bash
python tools/apply_product_links.py && python build.py
```

That rewrites the pick, the "short answer" button, the combo buttons and the
comparison-table row together, and saves the ASIN on the pick so it is easy to
recheck later. Optional "more options" items still use Amazon search links.

### Replacing a photo

Drop the new file into `images/` and point the pick's `image` field at it, then
rebuild. If you overwrite a file under the same name, bump `IMAGE_VERSION` in
`build.py` first so returning visitors do not keep seeing the old photo from
their browser cache.

If a path in `content/articles.json` does not match a real file in `images/`,
the build stops before writing anything and prints the missing paths, so a
typo cannot ship as a broken image. Paths that live in the code rather than the
content files — currently `SOCIAL_IMAGE` — are checked in the same pass.

The share card for the home, privacy and terms pages is `images/social_card.jpg`
(1200×630, set via `SOCIAL_IMAGE` in `build.py`). Replace it with another
1200×630 JPEG and rebuild if you want different artwork.

`tools/extract_content.py` and `tools/extract_legal.py` are the one-off scripts
used to migrate the original pages into `content/`; you do not need them day to
day.

### Product videos

`tools/make_videos.py` renders one vertical clip per guide into `videos/`
(1080×1920, ~15 s, captions burned in, quiet original music bed), plus a poster
frame and `videos/posts.md` with the caption, hashtags, one tracked destination
link per channel, and the Pinterest copy for each file.

```bash
python tools/make_videos.py                          # every guide, TikTok/Reels/Shorts cut
python tools/make_videos.py --only no-more-lost-keys
python tools/make_videos.py --frame pinterest        # Pinterest-safe cut
python tools/make_videos.py --no-audio               # silent cut
```

The default `standard` frame fills the whole 1080×1920 frame: that is the cut for
TikTok, Reels and Shorts. `--frame pinterest` keeps every mark — headline, URL
and the affiliate disclosure included — inside Pinterest's visible box
(x 65–885, y 270–1130), and writes to `videos/pinterest/` with its own
`posts.json` / `posts.md`. The two cuts never overwrite each other.

```bash
python tools/check_video_frames.py --frame pinterest
```

That walks every scene frame by frame and fails if a single mark sits outside
the box, which is what catches the entrance drift and the cross-dissolves. Run
it after changing copy or layout.

It reads straight from `content/articles.json`, so a video always matches the
live guide. Needs `python -m pip install imageio-ffmpeg` for the ffmpeg binary
(Pillow is already required by the share-card script). `videos/` is generated
output and is not committed.

---

## Page structure that does the selling

Every guide follows the same order, which is also the order the design is built to
support:

1. **The short answer** — the single product to buy if you read nothing else.
2. **Top picks** — two ranked picks with bullets and a buy button.
3. **Why it keeps happening** — the explanation that builds trust, plus one tip.
4. **More options** — alternatives for other budgets and situations.
5. **Comparison table** — side-by-side decision help.
6. **The two-item combo** — a natural upsell that raises average order value.
7. **Related guides** — keeps the session going.

A sticky "At a glance" card repeats every pick on desktop, so the buy button is
never more than a glance away.

---

## Compliance notes

- Every guide carries an inline affiliate disclosure; the footer repeats the
  Amazon Associates statement site-wide.
- `privacy.html` covers the Associates disclosure, cookies and the newsletter.
- Amazon requires the disclosure to be visible before the first affiliate link —
  it is, directly under each guide's intro.

---

## Deploy

Static output only. Netlify (`netlify.toml` is included) publishes the repo root;
Cloudflare Workers serves it through `worker.js`. Update the `BASE` constant in
`build.py` if the domain changes, then rebuild so canonicals, Open Graph URLs and
the sitemap all stay in sync.

```bash
bash tools/deploy.sh
```

`tools/deploy.sh` rebuilds from `content/` first, then stages the list of files
that ship (pages, `fonts/`, `images/`, CSS/JS, the IndexNow key and `worker.js`)
with the same `wrangler.jsonc` the site runs on. The Deploy workflow calls it after a push to `main` once the
repository has `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` secrets; until
then the run exits green with a notice and nothing is published.

---

## License

MIT — see [LICENSE](LICENSE).
