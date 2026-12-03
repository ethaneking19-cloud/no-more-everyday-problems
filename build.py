#!/usr/bin/env python3
"""
Static site builder for No More Everyday Problems.

    python build.py

Reads content/articles.json and writes every page of the site, so the design
lives in one place instead of being copy-pasted across 11 HTML files.

To add a guide: add an entry to content/articles.json (or copy an existing one),
add its display metadata to GUIDES below, then run `python build.py`.
"""

import html
import json
import os
import re
from urllib.parse import urlsplit, urlunsplit

ROOT = os.path.dirname(os.path.abspath(__file__))
BASE = "https://nomoreeverydayproblems.com"
UPDATED = "December 2026"
MAILERLITE_FORM = "0HCgMH"
# Bump when styles.css or the scripts change, so returning visitors get the new
# files instead of a year-old immutable cache.
ASSET_VERSION = "8"

# Amazon Associates tracking ID. This is the only copy: the build appends it to
# every Amazon link and refuses to write a page where one is missing or carries
# a different tag.
AMAZON_TAG = "nomoreeveryda-20"

# Amazon links this build accepts. Short links are rejected because the tag is
# hidden inside them, and non-US storefronts are rejected because this tag only
# earns on amazon.com.
AMAZON_URL_RE = re.compile(
    r"(?:https?:)?//"
    r"(?:(?:[a-z0-9-]+\.)*amazon\.[a-z.]+|amzn\.[a-z.]+|a\.co)"
    r"(?=[/?#:\s\"'<>]|$)[^\"'<>\s]*",
    re.I,
)
AMAZON_SHORT_HOSTS = {"a.co"}


def is_amazon_host(host):
    """True for amazon.com and its subdomains, false for lookalike domains."""
    return host == "amazon.com" or host.endswith(".amazon.com")


def amazon_url_problem(url):
    """Why this URL cannot carry the tag, or "" when it is fine.

    URLs are unescaped first: the templates write `&` as `&amp;`, and a pasted
    multi-parameter link would otherwise look untagged and get a second tag.
    """
    try:
        parts = urlsplit(html.unescape(url))
    except ValueError:
        return "unparseable URL"
    host = (parts.hostname or "").lower()
    if host in AMAZON_SHORT_HOSTS or host.startswith("amzn."):
        return "short Amazon link hides the tag; use the full /dp/ URL"
    if not is_amazon_host(host):
        return f"{host or 'unknown host'} is not amazon.com, where this tag earns"
    tags = []
    for param in parts.query.split("&"):
        if not param:
            continue
        key, _, value = param.partition("=")
        if key.lower() == "tag":
            if key != "tag":
                return "tag parameter must be lowercase"
            tags.append(value)
    if tags != [AMAZON_TAG]:
        found = "none" if not tags else ", ".join(tags)
        return f"tag={found}, expected tag={AMAZON_TAG}"
    return ""


def fix_amazon_url(url):
    """Add AMAZON_TAG when it is missing; never overwrite someone else's tag."""
    problem = amazon_url_problem(url)
    if not problem:
        return url
    parts = urlsplit(html.unescape(url))
    host = (parts.hostname or "").lower()
    if (
        host in AMAZON_SHORT_HOSTS
        or host.startswith("amzn.")
        or not is_amazon_host(host)
    ):
        raise ValueError(problem)
    query = [p for p in parts.query.split("&") if p]
    if any(p.partition("=")[0].lower() == "tag" for p in query):
        raise ValueError(problem)  # a different or duplicate tag needs a human
    query.append("tag=" + AMAZON_TAG)
    return urlunsplit(
        (parts.scheme, parts.netloc, parts.path, "&".join(query), parts.fragment)
    )


def tag_amazon_links(html):
    """Put AMAZON_TAG on every Amazon link, before any #fragment."""
    if not AMAZON_TAG:
        return html

    def fix(match):
        try:
            return fix_amazon_url(match.group(0))
        except ValueError:
            return match.group(0)  # verify_amazon_tags reports why

    return AMAZON_URL_RE.sub(fix, html)


def verify_amazon_tags(html, where):
    """Fail the build unless every Amazon URL carries exactly AMAZON_TAG.

    A missing or stale tag looks identical in a browser, so this checks the
    finished HTML instead of trusting the content that produced it.
    """
    urls = AMAZON_URL_RE.findall(html)
    if not urls:
        return
    if not AMAZON_TAG:
        raise SystemExit(
            f"{where}: AMAZON_TAG is empty, so {len(urls)} Amazon link(s) "
            "would ship untagged. Set it in build.py."
        )
    bad = []
    for url in urls:
        reason = amazon_url_problem(url)
        if reason:
            bad.append(f"{url} ({reason})")
    if bad:
        unique = sorted(set(bad))
        sample = "; ".join(unique[:5])
        more = f" (+{len(unique) - 5} more)" if len(unique) > 5 else ""
        raise SystemExit(
            f"{where}: {len(unique)} Amazon link(s) would earn nothing: "
            f"{sample}{more}"
        )


# Bump when a photo is replaced in place, so browsers fetch the new file instead
# of reusing the old one from cache.
IMAGE_VERSION = "7"

# 1200x630 social preview for the pages that have no cover photo of their own.
SOCIAL_IMAGE = "images/social_card.jpg"

# Named author for the About page and the structured data that points at it.
FOUNDER = "Ethan King"

# Optional third-party wiring. Leave empty and nothing is emitted. Paste the
# value from the Google Search Console / Bing Webmaster Tools / Pinterest /
# Cloudflare Web Analytics dashboard and the tag is added to every page on the
# next build.
GOOGLE_VERIFICATION = ""
BING_VERIFICATION = ""
# Pinterest "Claim your website" tag. Claiming proves the domain is yours, which
# is what lets Pinterest attribute Pins to this domain instead of a lookalike.
PINTEREST_VERIFICATION = "5b40212aa7c8cb35334a0d59f9fc2018"
ANALYTICS_TOKEN = ""
MAILERLITE_LOADER = """<script>
    (function(w,d,e,u,f,l,n){w[f]=w[f]||function(){(w[f].q=w[f].q||[])
    .push(arguments);},l=d.createElement(e),l.async=1,l.src=u,
    n=d.getElementsByTagName(e)[0],n.parentNode.insertBefore(l,n);})
    (window,document,'script','https://assets.mailerlite.com/js/universal.js','ml');
    ml('account', '2531427');
    </script>"""

CATEGORIES = {
    "home": {"label": "Home & Living", "short": "Home"},
    "tech": {"label": "Tech & Devices", "short": "Tech"},
    "car": {"label": "Car & Travel", "short": "Car"},
}

# Display metadata per guide (the long-form content lives in articles.json).
GUIDES = {
    "no-more-lost-keys": dict(
        category="home",
        icon="&#128273;",
        card="Trackers and one visible drop zone, so your keys stop disappearing.",
    ),
    "no-more-clutter": dict(
        category="home",
        icon="&#128230;",
        card="Clear bins and drawer dividers that keep surfaces clear for good.",
    ),
    "no-more-dead-phone": dict(
        category="tech",
        icon="&#128241;",
        card="Power banks and fast chargers so a dead battery never ends your day.",
    ),
    "no-more-tangled-cables": dict(
        category="tech",
        icon="&#128268;",
        card="Clips, ties, and a management box for a desk with zero wire chaos.",
    ),
    "no-more-slow-wifi": dict(
        category="tech",
        icon="&#128246;",
        card="Mesh systems and placement fixes that finally kill the dead zones.",
    ),
    "no-more-pet-hair": dict(
        category="home",
        icon="&#128021;",
        card="Reusable rollers and grooming tools that lift fur off furniture fast.",
    ),
    "no-more-messy-car": dict(
        category="car",
        icon="&#128663;",
        card="Trash cans, gap fillers, and organizers for a car that stays clean.",
    ),
    "no-more-wrinkled-clothes": dict(
        category="home",
        icon="&#128084;",
        card="A handheld steamer and a spray that replace the ironing board.",
    ),
    "no-more-snoozing-alarms": dict(
        category="tech",
        icon="&#9200;",
        card="Sunrise clocks and runaway alarms that end the snooze habit.",
    ),
    "no-more-smelly-shoes": dict(
        category="home",
        icon="&#128095;",
        card="Charcoal bags and a dryer that remove shoe odor instead of hiding it.",
    ),
    "no-more-stained-shirts": dict(
        category="home",
        icon="&#128085;",
        card="Enzyme sprays and a spot pen for the stains you notice too late.",
    ),
    "no-more-dead-car": dict(
        category="car",
        icon="&#128267;",
        card="A jump starter and an inflator that live in the boot.",
    ),
    "no-more-cold-drafts": dict(
        category="home",
        icon="&#10052;",
        card="Seal the door gap and the window glass, and the room stays warm.",
    ),
    "no-more-smelly-fridge": dict(
        category="home",
        icon="&#129482;",
        card="A catalytic deodorizer and airtight containers stop fridge smell.",
    ),
    "no-more-clogged-drain": dict(
        category="home",
        icon="&#128167;",
        card="Catch hair at the drain and clear the clog without chemicals.",
    ),
    "no-more-light-sleep": dict(
        category="home",
        icon="&#128719;",
        card="Blackout curtains and white noise remove the two wake-up triggers.",
    ),
    "no-more-shoe-pile": dict(
        category="home",
        icon="&#129406;",
        card="A rack for the daily pairs and a tray for the wet ones.",
    ),
}

# Homepage "top picks" strip: (slug, pick index, why it is featured)
FEATURED_PICKS = [
    ("no-more-pet-hair", 0, "Best weekend reset"),
    ("no-more-dead-phone", 0, "Most useful every day"),
    ("no-more-slow-wifi", 0, "Biggest home upgrade"),
    ("no-more-wrinkled-clothes", 0, "Fastest morning win"),
]

TEXT_FIXES = {
    # small copy repairs found while migrating the old pages
    "The best combination for a organized space": "The best combination for an organized space",
}

IMAGE_LOOKUP = {}
ARTICLES = {}
LEGAL = {}
SEO = {}


def esc(value):
    return html.escape(str(value or ""), quote=True)


def fix_case(path):
    """Return a versioned web path for an image, matching the real filename case."""
    if not path:
        return path
    name = os.path.basename(path)
    real = IMAGE_LOOKUP.get(name.lower())
    if real:
        return f"images/{real}?v={IMAGE_VERSION}"
    # generated subfolders (images/og/) keep their own exact paths
    if os.path.exists(os.path.join(ROOT, path.replace("/", os.sep))):
        return f"{path}?v={IMAGE_VERSION}"
    raise SystemExit(f"Build stopped: missing image: {path}")


def clean_copy(text):
    text = TEXT_FIXES.get(text, text or "")
    # stray spaces left behind where the old pages wrapped inline tags
    return re.sub(r"\s+([.,;:!?])", r"\1", text)


def pretty(text):
    """Turn a slug into a readable label."""
    return text


# --------------------------------------------------------------------------
# Shared chrome
# --------------------------------------------------------------------------

BRAND_MARK = """<span class="brand-mark" aria-hidden="true">
            <svg viewBox="0 0 64 64" width="25" height="25" fill="none" stroke-linecap="round" stroke-linejoin="round"><path d="M11 44V21l14 23V21" stroke="#fff" stroke-width="6"/><path d="M29 44V21l7 12 7-12v23" stroke="#fff" stroke-width="6"/><path d="M45 47l5 5 9-11" stroke="#e0590f" stroke-width="6"/></svg>
          </span>"""


def header(active=""):
    chips = [
        ("All fixes", "/#guides", "all"),
        ("Home & Living", "/?cat=home#guides", "home"),
        ("Tech & Devices", "/?cat=tech#guides", "tech"),
        ("Car & Travel", "/?cat=car#guides", "car"),
    ]
    nav = "".join(
        f'<a class="nav-link{" is-current" if key == active else ""}" href="{href}">{esc(label)}</a>'
        for label, href, key in chips
    )
    return f"""<a class="skip-link" href="#main">Skip to content</a>
    <header class="site-header">
      <div class="container header-inner">
        <a class="brand" href="/">
          {BRAND_MARK}
          <span class="brand-text">
            <span class="brand-name">No More</span>
            <span class="brand-tag">Everyday Problems</span>
          </span>
        </a>
        <nav class="site-nav" aria-label="Primary">{nav}</nav>
        <a class="btn btn-primary btn-sm nav-cta" href="/no-more-lost-keys">Start here</a>
      </div>
    </header>"""


def footer():
    guide_links = "".join(
        f'<a class="footer-link" href="/{slug}">{esc(short_title(ARTICLES[slug]["title"]))}</a>'
        for slug in GUIDES
    )
    return f"""<footer class="site-footer">
      <div class="container footer-grid">
        <div class="footer-brand">
          <a class="brand" href="/">
            {BRAND_MARK}
            <span class="brand-text">
              <span class="brand-name">No More</span>
              <span class="brand-tag">Everyday Problems</span>
            </span>
          </a>
          <p class="footer-note">
            One small product, one clear explanation, one less everyday problem.
            Every guide is written to be read in under five minutes.
          </p>
        </div>
        <div class="footer-col">
          <h2 class="footer-title">Guides</h2>
          {guide_links}
        </div>
        <div class="footer-col">
          <h2 class="footer-title">Site</h2>
          <a class="footer-link" href="/">Home</a>
          <a class="footer-link" href="/about">About this site</a>
          <a class="footer-link" href="/#how">How this site works</a>
          <a class="footer-link" href="/privacy">Privacy &amp; disclosure</a>
          <a class="footer-link" href="/terms">Terms of use</a>
        </div>
      </div>
      <div class="container footer-legal">
        <p class="disclosure-line">
          <strong>Affiliate disclosure:</strong> As an Amazon Associate I earn from qualifying purchases. Links on this site are affiliate links, which never
          change the price you pay.
        </p>
        <p class="footer-copy">&copy; <span data-year></span> No More Everyday Problems.</p>
      </div>
    </footer>"""


def verification_tags():
    """Site-ownership meta tags, emitted only once a value is set."""
    tags = ""
    if GOOGLE_VERIFICATION:
        tags += f'    <meta name="google-site-verification" content="{esc(GOOGLE_VERIFICATION)}" />\n'
    if BING_VERIFICATION:
        tags += f'    <meta name="msvalidate.01" content="{esc(BING_VERIFICATION)}" />\n'
    if PINTEREST_VERIFICATION:
        # Copied verbatim from Pinterest's claim dialog: no self-closing space.
        tags += f'    <meta name="p:domain_verify" content="{esc(PINTEREST_VERIFICATION)}"/>\n'
    return tags


def analytics_tag():
    """Cloudflare Web Analytics beacon, emitted only once a token is set."""
    if not ANALYTICS_TOKEN:
        return ""
    token = json.dumps(ANALYTICS_TOKEN)
    return (
        '    <script defer src="https://static.cloudflareinsights.com/beacon.min.js"'
        " data-cf-beacon='{\"token\": " + token + "}'></script>\n"
    )


def breadcrumb_schema(items):
    """BreadcrumbList JSON-LD for a list of (name, url) pairs."""
    data = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {
                "@type": "ListItem",
                "position": index + 1,
                "name": name,
                "item": BASE + url,
            }
            for index, (name, url) in enumerate(items)
        ],
    }
    return '    <script type="application/ld+json">\n' + json.dumps(data, indent=2) + '\n    </script>\n'


def head(title, description, canonical, og_image, jsonld=None):
    return f"""<head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <base href="/" />
    <title>{esc(title)}</title>
    <meta name="description" content="{esc(description)}" />
    <link rel="canonical" href="{BASE}{canonical}" />
    <meta property="og:type" content="website" />
    <meta property="og:site_name" content="No More Everyday Problems" />
    <meta property="og:title" content="{esc(title)}" />
    <meta property="og:description" content="{esc(description)}" />
    <meta property="og:url" content="{BASE}{canonical}" />
    <meta property="og:image" content="{BASE}/{fix_case(og_image)}" />
    <meta name="twitter:card" content="summary_large_image" />
    <meta name="theme-color" content="#0d1626" />
    <link rel="icon" type="image/svg+xml" href="images/favicon.svg" />
    <link rel="icon" type="image/png" href="images/favicon.png" />
    <link rel="preload" as="font" type="font/woff2" href="fonts/inter-latin.woff2" crossorigin />
    <link rel="stylesheet" href="styles.css?v={ASSET_VERSION}" />
{verification_tags()}{jsonld or ""}  </head>"""


def page(title, description, canonical, og_image, body, jsonld=None, active=""):
    return f"""<!DOCTYPE html>
<html lang="en">
  {head(title, description, canonical, og_image, jsonld)}
  <body>
    {header(active)}
    <main id="main">
{body}
    </main>
    {footer()}
    {analytics_tag()}{MAILERLITE_LOADER if 'ml-embedded' in body else ''}
    <script src="app.js?v={ASSET_VERSION}"></script>
  </body>
</html>
"""


def short_title(title):
    return title.split(":")[0].strip()


def amazon_btn(href, label="View on Amazon", extra=""):
    return f'''<a class="btn btn-amazon" href="{esc(href)}" target="_blank" rel="sponsored noopener">{label}
                  <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M7 17L17 7M9 7h8v8"/></svg>
                </a>{extra}'''


# --------------------------------------------------------------------------
# Homepage
# --------------------------------------------------------------------------

def guide_card(slug, data, meta, delay=0):
    cat = CATEGORIES[meta["category"]]
    return f"""<article class="guide-card" data-category="{meta['category']}" data-search="{esc((short_title(data['title']) + ' ' + meta['card'] + ' ' + cat['label']).lower())}">
              <a class="guide-media" href="/{slug}" tabindex="-1" aria-hidden="true">
                <img src="{esc(fix_case(data['cover_image']))}" alt="" loading="lazy" width="640" height="400" />
              </a>
              <div class="guide-body">
                <span class="guide-tag tag-{meta['category']}"><span class="guide-icon">{meta['icon']}</span> {cat['label']}</span>
                <h3 class="guide-title"><a href="/{slug}">{esc(short_title(data['title']))}</a></h3>
                <p class="guide-desc">{esc(meta['card'])}</p>
                <a class="guide-more" href="/{slug}">See the picks
                  <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg>
                </a>
              </div>
            </article>"""


def feature_card(slug, data, meta):
    pick = data["picks"][0]
    return f"""<aside class="hero-card" aria-labelledby="hero-card-title">
              <div class="hero-card-media">
                <img src="{esc(fix_case(pick['image']))}" alt="{esc(pick['alt'])}" width="640" height="420" />
              </div>
              <div class="hero-card-body">
                <span class="hero-card-label">Start with this one</span>
                <h2 class="hero-card-title" id="hero-card-title">{esc(pick['name'])}</h2>
                <p class="hero-card-desc">{esc(pick['desc'])}</p>
                <div class="hero-card-actions">
                  {amazon_btn(pick['link'], "Check the price")}
                  <a class="text-link" href="/{slug}">Read the guide</a>
                </div>
              </div>
            </aside>"""


def pick_strip(articles):
    out = []
    for slug, index, reason in FEATURED_PICKS:
        data = articles[slug]
        pick = data["picks"][index]
        meta = GUIDES[slug]
        out.append(f"""<article class="pick-mini">
              <a class="pick-mini-media" href="/{slug}" tabindex="-1" aria-hidden="true">
                <img src="{esc(fix_case(pick['image']))}" alt="" loading="lazy" width="320" height="240" />
              </a>
              <div class="pick-mini-body">
                <span class="pick-mini-label">{reason}</span>
                <h3 class="pick-mini-name">{esc(pick['name'])}</h3>
                <a class="pick-mini-guide" href="/{slug}">{esc(short_title(data['title']))}</a>
                <a class="btn btn-amazon btn-block btn-sm" href="{esc(pick['link'])}" target="_blank" rel="sponsored noopener">View on Amazon</a>
              </div>
            </article>""")
    return "\n            ".join(out)


def build_home(articles):
    cards = "\n            ".join(guide_card(slug, articles[slug], meta) for slug, meta in GUIDES.items())
    hero = feature_card("no-more-lost-keys", articles["no-more-lost-keys"], GUIDES["no-more-lost-keys"])
    total_picks = sum(len(a["picks"]) + len(a["more"]) for a in articles.values())

    body = f"""      <section class="hero">
        <div class="container hero-grid">
          <div class="hero-copy">
            <span class="eyebrow">{len(GUIDES)} guides &middot; {total_picks} hand-picked products</span>
            <h1>Everyday problems, solved with one good purchase.</h1>
            <p class="lead">
              No endless research and no 40-item shopping lists. Each guide explains why the
              problem keeps happening, then names the few products that actually fix it &mdash;
              with a direct link to Amazon when you are ready.
            </p>
            <div class="hero-actions">
              <a class="btn btn-primary" href="#guides">Browse all guides</a>
              <a class="btn btn-secondary" href="/no-more-lost-keys">Start with lost keys</a>
            </div>
            <ul class="hero-badges">
              <li><span class="tick" aria-hidden="true">&#10003;</span> One clear pick per problem</li>
              <li><span class="tick" aria-hidden="true">&#10003;</span> Budget alternatives included</li>
              <li><span class="tick" aria-hidden="true">&#10003;</span> No paid placements</li>
            </ul>
          </div>
          {hero}
        </div>
      </section>

      <section class="section" id="guides">
        <div class="container">
          <div class="section-head">
            <div>
              <span class="eyebrow">The library</span>
              <h2>Pick the problem you want gone today.</h2>
            </div>
            <p class="section-sub">
              Every guide follows the same structure: the short answer, the products worth
              buying, and what to skip.
            </p>
          </div>

          <div class="filter-bar">
            <label class="search-field">
              <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/></svg>
              <span class="visually-hidden">Search guides</span>
              <input type="search" placeholder="Search a problem (keys, wifi, pet hair&hellip;)" data-guide-search />
            </label>
            <div class="filter-chips" role="group" aria-label="Filter by category">
              <button class="chip-btn is-active" type="button" data-filter="all">All fixes</button>
              <button class="chip-btn" type="button" data-filter="home">Home &amp; Living</button>
              <button class="chip-btn" type="button" data-filter="tech">Tech &amp; Devices</button>
              <button class="chip-btn" type="button" data-filter="car">Car &amp; Travel</button>
            </div>
          </div>

          <div class="guide-grid" data-guide-grid>
            {cards}
          </div>
          <p class="no-results" data-no-results hidden>No guides match that search yet. Try &ldquo;keys&rdquo;, &ldquo;wifi&rdquo;, or &ldquo;clothes&rdquo;.</p>
        </div>
      </section>

      <section class="section section-alt" id="how">
        <div class="container">
          <div class="section-head">
            <div>
              <span class="eyebrow">How this site works</span>
              <h2>Short guides, useful products, zero fluff.</h2>
            </div>
          </div>
          <ol class="steps-grid">
            <li class="step">
              <span class="step-num">1</span>
              <h3>Name the real problem</h3>
              <p>Each guide starts with the thing that actually keeps happening &mdash; the pile of cables, the dead zone upstairs, the keys you cannot find.</p>
            </li>
            <li class="step">
              <span class="step-num">2</span>
              <h3>Show the two best fixes</h3>
              <p>Two picks, explained in plain language, plus cheaper or more specialised options if your situation is different.</p>
            </li>
            <li class="step">
              <span class="step-num">3</span>
              <h3>Send you somewhere useful</h3>
              <p>When a pick fits, the button takes you straight to Amazon so you can check the current price and reviews yourself.</p>
            </li>
          </ol>
        </div>
      </section>

      <section class="section">
        <div class="container">
          <div class="section-head">
            <div>
              <span class="eyebrow">Quick shortcuts</span>
              <h2>Four picks worth starting with.</h2>
            </div>
            <p class="section-sub">A shortcut if you already know roughly what you need.</p>
          </div>
          <div class="picks-strip">
            {pick_strip(articles)}
          </div>
        </div>
      </section>

      <section class="section" id="newsletter">
        <div class="container">
          <div class="newsletter">
            <div class="newsletter-copy">
              <span class="eyebrow">One email a week</span>
              <h2>One fix, one pick, one less annoyance.</h2>
              <p>Get a single practical idea every week. No roundups, no spam, unsubscribe whenever.</p>
            </div>
            <div class="newsletter-form">
              <div class="ml-embedded" data-form="{MAILERLITE_FORM}"></div>
            </div>
          </div>
        </div>
      </section>
"""
    jsonld = """    <script type="application/ld+json">
    {
      "@context": "https://schema.org",
      "@type": "WebSite",
      "name": "No More Everyday Problems",
      "url": "BASE/",
      "description": "Practical product guides for the small everyday annoyances that should be easier to fix."
    }
    </script>
""".replace("BASE", BASE)

    return page(
        "No More Everyday Problems | Practical fixes for everyday annoyances",
        f"{len(GUIDES)} short guides to everyday problems, with the specific Amazon products that fix them: lost keys, slow WiFi, pet hair, cold drafts, dead car batteries and more.",
        "/",
        SOCIAL_IMAGE,
        body,
        jsonld,
        active="all",
    )


# --------------------------------------------------------------------------
# Guide pages
# --------------------------------------------------------------------------

def pick_row(pick, number, total):
    bullets = "".join(f"<li>{esc(b)}</li>" for b in pick["bullets"])
    return f"""<article class="pick-row">
              <div class="pick-media">
                <img src="{esc(fix_case(pick['image']))}" alt="{esc(pick['alt'])}" loading="lazy" width="420" height="320" />
              </div>
              <div class="pick-body">
                <div class="pick-kicker">
                  <span class="rank">#{number}</span>
                  <span class="rank-label">{esc(pick['rank'] or 'Also worth it')}</span>
                </div>
                <h3 class="pick-name">{esc(pick['name'])}</h3>
                <p class="pick-desc">{esc(pick['desc'])}</p>
                <ul class="pick-bullets">{bullets}</ul>
                <div class="pick-actions">
                  {amazon_btn(pick['link'])}
                  <span class="price-note">Price and availability on Amazon</span>
                </div>
              </div>
            </article>"""


def option_card(item):
    return f"""<article class="option-card">
              <div class="option-media">
                <img src="{esc(fix_case(item['image']))}" alt="{esc(item['alt'])}" loading="lazy" width="240" height="200" />
              </div>
              <h3 class="option-name">{esc(item['name'])}</h3>
              <p class="option-desc">{esc(item['desc'])}</p>
              <a class="text-link" href="{esc(item['link'])}" target="_blank" rel="sponsored noopener">View on Amazon
                <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M7 17L17 7M9 7h8v8"/></svg>
              </a>
            </article>"""


def aside_pick(number, item):
    return f"""<li class="aside-pick">
                  <span class="aside-num">{number}</span>
                  <a href="{esc(item['link'])}" target="_blank" rel="sponsored noopener">
                    <span class="aside-name">{esc(item['name'])}</span>
                    <span class="aside-meta">{esc(item['rank'] or 'Alternative')}</span>
                  </a>
                </li>"""



# Hand-picked topical neighbours per guide; related_cards falls back to
# the rest of the catalogue after these.
RELATED = {
    "no-more-lost-keys": ['no-more-shoe-pile', 'no-more-clutter', 'no-more-messy-car'],
    "no-more-clutter": ['no-more-shoe-pile', 'no-more-tangled-cables', 'no-more-smelly-fridge'],
    "no-more-dead-phone": ['no-more-tangled-cables', 'no-more-dead-car', 'no-more-slow-wifi'],
    "no-more-messy-car": ['no-more-dead-car', 'no-more-lost-keys', 'no-more-clutter'],
    "no-more-pet-hair": ['no-more-smelly-shoes', 'no-more-stained-shirts', 'no-more-clutter'],
    "no-more-slow-wifi": ['no-more-tangled-cables', 'no-more-dead-phone', 'no-more-light-sleep'],
    "no-more-smelly-shoes": ['no-more-shoe-pile', 'no-more-smelly-fridge', 'no-more-stained-shirts'],
    "no-more-snoozing-alarms": ['no-more-light-sleep', 'no-more-dead-phone', 'no-more-wrinkled-clothes'],
    "no-more-stained-shirts": ['no-more-wrinkled-clothes', 'no-more-smelly-shoes', 'no-more-pet-hair'],
    "no-more-tangled-cables": ['no-more-clutter', 'no-more-slow-wifi', 'no-more-dead-phone'],
    "no-more-wrinkled-clothes": ['no-more-stained-shirts', 'no-more-snoozing-alarms', 'no-more-smelly-shoes'],
    "no-more-dead-car": ['no-more-messy-car', 'no-more-cold-drafts', 'no-more-lost-keys'],
    "no-more-cold-drafts": ['no-more-dead-car', 'no-more-light-sleep', 'no-more-smelly-fridge'],
    "no-more-smelly-fridge": ['no-more-clogged-drain', 'no-more-clutter', 'no-more-smelly-shoes'],
    "no-more-clogged-drain": ['no-more-smelly-fridge', 'no-more-pet-hair', 'no-more-stained-shirts'],
    "no-more-light-sleep": ['no-more-snoozing-alarms', 'no-more-cold-drafts', 'no-more-slow-wifi'],
    "no-more-shoe-pile": ['no-more-lost-keys', 'no-more-smelly-shoes', 'no-more-clutter'],
}

def related_cards(slug, articles):
    picks = [s for s in RELATED.get(slug, []) if s in GUIDES and s != slug]
    picks += [s for s in GUIDES if s != slug and s not in picks]
    options = [(s, GUIDES[s]) for s in picks]
    cards = []
    for other, other_meta in options[:3]:
        data = articles[other]
        cards.append(f"""<a class="related-card" href="/{other}">
                <span class="related-media"><img src="{esc(fix_case(data['cover_image']))}" alt="" loading="lazy" width="400" height="240" /></span>
                <span class="related-body">
                  <span class="guide-tag tag-{other_meta['category']}">{CATEGORIES[other_meta['category']]['label']}</span>
                  <strong>{esc(short_title(data['title']))}</strong>
                  <span class="related-desc">{esc(other_meta['card'])}</span>
                </span>
              </a>""")
    return "\n              ".join(cards)


def faq_block(items):
    """FAQ section markup plus its FAQPage schema, or empty strings."""
    if not items:
        return "", ""
    rows = "\n              ".join(
        f"""<div class="faq-item">
                <h3>{esc(item['q'])}</h3>
                <p>{esc(item['a'])}</p>
              </div>"""
        for item in items
    )
    section = f"""<section class="article-block" id="faq">
              <div class="block-head">
                <span class="eyebrow">Common questions</span>
                <h2>Questions people ask before they buy</h2>
              </div>
              <div class="faq-list">
              {rows}
              </div>
            </section>"""
    schema = (
        '    <script type="application/ld+json">\n'
        + json.dumps(
            {
                "@context": "https://schema.org",
                "@type": "FAQPage",
                "mainEntity": [
                    {
                        "@type": "Question",
                        "name": item["q"],
                        "acceptedAnswer": {"@type": "Answer", "text": item["a"]},
                    }
                    for item in items
                ],
            },
            indent=2,
        )
        + "\n    </script>\n"
    )
    return section, schema


def build_guide(slug, data, articles):
    meta = GUIDES[slug]
    cat = CATEGORIES[meta["category"]]
    title = short_title(data["title"])
    chips = "".join(f'<span class="meta-chip">{esc(c)}</span>' for c in data["chips"][:3])

    rows = []
    for row in data["table_rows"]:
        if row["name"].lower() == "product":
            continue
        cells = "".join(f"<td>{esc(c)}</td>" for c in row["cells"])
        name = (
            f'<a href="{esc(row["link"])}" target="_blank" rel="sponsored noopener">{esc(row["name"])}</a>'
            if row["link"]
            else esc(row["name"])
        )
        rows.append(f"<tr><th scope=\"row\">{name}</th>{cells}</tr>")
    table = "\n                  ".join(rows)

    all_picks = data["picks"] + data["more"]
    aside = "\n                  ".join(
        aside_pick(i + 1, p) for i, p in enumerate(all_picks)
    )

    combo_buttons = "".join(
        f'<a class="btn btn-secondary btn-sm" href="{esc(l["link"])}" target="_blank" rel="sponsored noopener">{esc(l["label"])}</a>'
        for l in data["rec_links"]
    )

    seo = SEO.get(slug, {})
    og_image = f"images/og/{slug}.jpg"
    if not os.path.exists(os.path.join(ROOT, og_image)):
        raise SystemExit(
            f"Build stopped: no share card at {og_image}.\n"
            "Run: python tools/make_og.py"
        )
    faq = seo.get("faq") or []
    faq_html, faq_jsonld = faq_block(faq)
    faq_toc = '<a href="#faq">Common questions</a>' if faq else ""

    body = f"""      <div class="container article-shell">
        <nav class="breadcrumb" aria-label="Breadcrumb">
          <a href="/">Home</a>
          <span aria-hidden="true">/</span>
          <a href="/?cat={meta['category']}#guides">{cat['label']}</a>
          <span aria-hidden="true">/</span>
          <span>{esc(data['problem'] or title)}</span>
        </nav>

        <header class="article-head">
          <span class="guide-tag tag-{meta['category']}"><span class="guide-icon">{meta['icon']}</span> {esc(data['eyebrow'] or cat['label'])}</span>
          <h1>{esc(data['h1'])}</h1>
          <p class="lead">{esc(clean_copy(data['lead']))}</p>
          <div class="article-meta">
            <span>By the No More team</span>
            <span class="meta-dot" aria-hidden="true"></span>
            <span>Updated {UPDATED}</span>
            <span class="meta-dot" aria-hidden="true"></span>
            <span>{len(all_picks)} picks</span>
          </div>
          <div class="meta-chips">{chips}</div>
          <p class="inline-disclosure">
            <strong>Affiliate note:</strong> As an Amazon Associate I earn from qualifying
            purchases. It never changes what you pay, and it does not decide our picks.
          </p>
        </header>

        <div class="article-layout">
          <div class="article-body">
            <section class="short-answer" aria-labelledby="short-answer-title">
              <div class="sa-media">
                <img src="{esc(fix_case(data['picks'][0]['image']))}" alt="{esc(data['picks'][0]['alt'])}" loading="lazy" width="360" height="300" />
              </div>
              <div class="sa-body">
                <span class="sa-label" id="short-answer-title">The short answer</span>
                <h2>{esc(clean_copy(data['start_h2']))}</h2>
                <p>{clean_copy(data['start_copy'])}</p>
                <div class="sa-actions">
                  {amazon_btn(data['start_link'], "Check the price")}
                  <a class="text-link" href="#compare">Compare all options</a>
                </div>
              </div>
            </section>

            <section class="article-block" id="picks">
              <div class="block-head">
                <span class="eyebrow">Top picks</span>
                <h2>The two products that fix this fastest</h2>
              </div>
              {pick_row(data['picks'][0], 1, 2)}
              {pick_row(data['picks'][1], 2, 2) if len(data['picks']) > 1 else ''}
            </section>

            <section class="article-block" id="why">
              <div class="block-head">
                <span class="eyebrow">Why it keeps happening</span>
                <h2>{esc(data['why_h2'])}</h2>
              </div>
              <p class="prose">{clean_copy(data['why_copy'])}</p>
              <aside class="callout">
                <h3>{esc(data['tip_title'])}</h3>
                <p>{esc(clean_copy(data['tip_copy']))}</p>
              </aside>
            </section>

            <section class="article-block" id="options">
              <div class="block-head">
                <span class="eyebrow">More options</span>
                <h2>Different budgets, different situations</h2>
              </div>
              <div class="options-grid">
              {"".join(option_card(m) for m in data['more'])}
              </div>
            </section>

            <section class="article-block" id="compare">
              <div class="block-head">
                <span class="eyebrow">Side by side</span>
                <h2>Which one is right for you?</h2>
              </div>
              <div class="table-wrap">
                <table>
                  <thead>
                    <tr><th scope="col">Product</th><th scope="col">Best for</th><th scope="col">What it helps with</th><th scope="col">Why people like it</th></tr>
                  </thead>
                  <tbody>
                  {table}
                  </tbody>
                </table>
              </div>
            </section>

            <section class="combo" id="combo">
              <span class="eyebrow">If you buy two things</span>
              <h2>{esc(clean_copy(data['rec_h2']))}</h2>
              <p>{esc(clean_copy(data['rec_copy']))}</p>
              <div class="combo-actions">{combo_buttons}</div>
            </section>

            {faq_html}

            <section class="article-block" id="related">
              <div class="block-head">
                <span class="eyebrow">Keep going</span>
                <h2>Other problems worth fixing</h2>
              </div>
              <div class="related-grid">
              {related_cards(slug, articles)}
              </div>
            </section>

            <section class="newsletter newsletter-inline" id="newsletter">
              <div class="newsletter-copy">
                <h2>One fix, one pick, once a week.</h2>
                <p>Get the next guide before it goes anywhere else.</p>
              </div>
              <div class="newsletter-form">
                <div class="ml-embedded" data-form="{MAILERLITE_FORM}"></div>
              </div>
            </section>
          </div>

          <aside class="article-side" aria-label="Guide shortcuts">
            <div class="side-card">
              <h2 class="side-title">At a glance</h2>
              <ol class="aside-list">
                  {aside}
              </ol>
              <a class="btn btn-primary btn-block btn-sm" href="#compare">Compare all picks</a>
              <p class="side-note">Prices change often &mdash; Amazon always shows the current one.</p>
            </div>
            <div class="side-card side-toc">
              <h2 class="side-title">In this guide</h2>
              <a href="#picks">Top picks</a>
              <a href="#why">Why it happens</a>
              <a href="#options">More options</a>
              <a href="#compare">Comparison table</a>
              <a href="#combo">The two-item combo</a>
              {faq_toc}
            </div>
          </aside>
        </div>
      </div>
"""

    jsonld = f"""    <script type="application/ld+json">
    {{
      "@context": "https://schema.org",
      "@type": "Article",
      "headline": {json.dumps(data['h1'])},
      "description": {json.dumps(data['description'])},
      "image": "{BASE}/{fix_case(data['cover_image'])}",
      "author": {{ "@type": "Organization", "name": "No More Everyday Problems" }},
      "publisher": {{ "@type": "Organization", "name": "No More Everyday Problems" }},
      "mainEntityOfPage": "{BASE}/{slug}"
    }}
    </script>
{breadcrumb_schema([('Home', '/'), (cat['label'], '/?cat=' + meta['category']), (short_title(data['title']), '/' + slug)])}{faq_jsonld}"""

    return page(
        seo.get("seo_title") or f"{title} | No More Everyday Problems",
        data["description"],
        f"/{slug}",
        og_image,
        body,
        jsonld,
        active=meta["category"],
    )


# --------------------------------------------------------------------------
# Legal pages (content is preserved from the existing files)
# --------------------------------------------------------------------------

def build_legal(key, filename, title, description):
    data = LEGAL[key]
    eyebrow = data["eyebrow"]
    heading = data["heading"]
    intro = data["intro"]
    kept = "\n".join(
        f'<section class="legal-block">{section}</section>' for section in data["sections"]
    )

    body = f"""      <div class="container article-shell legal-shell">
        <nav class="breadcrumb" aria-label="Breadcrumb">
          <a href="/">Home</a><span aria-hidden="true">/</span><span>{esc(heading)}</span>
        </nav>
        <header class="article-head">
          <span class="eyebrow">{esc(eyebrow)}</span>
          <h1>{esc(heading)}</h1>
          <p class="lead">{esc(intro)}</p>
        </header>
        <div class="prose legal-body">
{kept}
        </div>
      </div>
"""
    with open(os.path.join(ROOT, filename), "w", encoding="utf-8") as fh:
        crumbs = breadcrumb_schema([("Home", "/"), (heading, "/" + filename.replace(".html", ""))])
        fh.write(
            page(
                f"{title} | No More Everyday Problems",
                description,
                f"/{filename.replace('.html', '')}",
                SOCIAL_IMAGE,
                body,
                crumbs,
            )
        )
    print(f"  wrote {filename}")


def build_about():
    body = f"""      <div class="container article-shell legal-shell">
        <nav class="breadcrumb" aria-label="Breadcrumb">
          <a href="/">Home</a><span aria-hidden="true">/</span><span>About this site</span>
        </nav>
        <header class="article-head">
          <span class="eyebrow">About</span>
          <h1>About No More Everyday Problems</h1>
          <p class="lead">
            One annoying problem, one honest explanation, and the few products that
            actually fix it.
          </p>
        </header>
        <div class="prose legal-body">
          <section class="legal-block">
            <h2>What this site is</h2>
            <p class="article-copy">
              A small library of guides to the annoyances that cost a few minutes every
              day: keys that vanish, a fridge that smells, a car that will not start on a
              cold morning, a hallway with a pile of shoes in it. Each guide explains why
              the problem keeps happening, names the two or three products that fix it,
              and mentions alternatives for the cases the main picks do not cover.
            </p>
          </section>

          <section class="legal-block">
            <h2>How the picks are chosen</h2>
            <p class="article-copy">
              Picks come from published specifications, the pattern across hundreds of
              verified buyer reviews, and price. Nothing here has been through a testing
              lab, and this site does not claim hands-on testing it has not done. What it
              does claim is that every recommendation has been checked against the real
              situation it is meant for &mdash; whether the thing actually fits under a
              door, whether the size on the box matches the size of the gap.
            </p>
            <p class="article-copy">
              Where a product only suits a narrow case &mdash; one iPhone model, one width
              of doorway, one size of shoe tree &mdash; the guide says so rather than
              pretending the pick is universal.
            </p>
          </section>

          <section class="legal-block">
            <h2>How the site makes money</h2>
            <p class="article-copy">
              As an Amazon Associate I earn from qualifying purchases. Some links on this
              site go to Amazon with an affiliate tag, and if you buy through one, Amazon
              pays a small commission. The price you pay is exactly the same either way,
              and the commission does not change which products are recommended. No brand
              has paid for a placement here, because placements are not for sale.
            </p>
          </section>

          <section class="legal-block">
            <h2>What this site does not do</h2>
            <p class="article-copy">
              No sponsored posts and no padding a guide out to ten products when two will
              do. No prices copied onto these pages, because they change constantly &mdash;
              Amazon always shows the current one. No description of a product that claims
              more than the listing does. And no selling or sharing of the email addresses
              of people who subscribe to the newsletter.
            </p>
          </section>

          <section class="legal-block">
            <h2>Who writes it</h2>
            <p class="article-copy">
              No More Everyday Problems is written and maintained by {esc(FOUNDER)}. It
              started as a list of fixes for problems that should have been easy to solve
              and somehow were not. When a pick stops being right &mdash; the product is
              discontinued, the fit is wrong, the reviews stop holding up &mdash; it gets
              replaced rather than left up.
            </p>
          </section>

          <section class="legal-block">
            <h2>Suggest a guide</h2>
            <p class="article-copy">
              If something in your house annoys you every week and there is no guide for
              it yet, reply to any newsletter email and say so. What gets written next
              comes from those replies more often than from anything else.
            </p>
          </section>
        </div>
      </div>
"""
    jsonld = (
        '    <script type="application/ld+json">\n'
        + json.dumps(
            {
                "@context": "https://schema.org",
                "@type": "AboutPage",
                "name": "About No More Everyday Problems",
                "url": BASE + "/about",
                "author": {"@type": "Person", "name": FOUNDER},
                "publisher": {
                    "@type": "Organization",
                    "name": "No More Everyday Problems",
                },
            },
            indent=2,
        )
        + "\n    </script>\n"
        + breadcrumb_schema([("Home", "/"), ("About this site", "/about")])
    )
    with open(os.path.join(ROOT, "about.html"), "w", encoding="utf-8") as fh:
        fh.write(
            page(
                "About No More Everyday Problems | How the picks are chosen",
                "Who writes No More Everyday Problems, how the product picks are chosen, and how the site makes money.",
                "/about",
                SOCIAL_IMAGE,
                body,
                jsonld,
            )
        )
    print("  wrote about.html")


# --------------------------------------------------------------------------
# Sitemap
# --------------------------------------------------------------------------

def build_robots():
    with open(os.path.join(ROOT, "robots.txt"), "w", encoding="utf-8") as fh:
        fh.write(f"""User-agent: *
Allow: /

Sitemap: {BASE}/sitemap.xml
""")
    print("  wrote robots.txt")


def build_sitemap(articles):
    urls = [("/", "1.0", "weekly")] + [
        (f"/{slug}", "0.8", "monthly") for slug in GUIDES
    ] + [("/about", "0.6", "yearly"), ("/privacy", "0.3", "yearly"), ("/terms", "0.3", "yearly")]
    entries = "\n".join(
        f"""  <url>
    <loc>{BASE}{path}</loc>
    <lastmod>2026-12-02</lastmod>
    <changefreq>{freq}</changefreq>
    <priority>{prio}</priority>
  </url>"""
        for path, prio, freq in urls
    )
    with open(os.path.join(ROOT, "sitemap.xml"), "w", encoding="utf-8") as fh:
        fh.write(
            f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
{entries}
</urlset>
"""
        )
    print("  wrote sitemap.xml")


def image_paths(node):
    """Yield every image path referenced anywhere in the content tree."""
    if isinstance(node, dict):
        for key, value in node.items():
            if key in ("image", "cover_image") and isinstance(value, str):
                yield value
            else:
                yield from image_paths(value)
    elif isinstance(node, list):
        for value in node:
            yield from image_paths(value)


def check_images(content, extra=()):
    """Stop the build before writing anything if a referenced photo is missing.

    `extra` covers paths that are not stored in the content files, such as the
    social preview the legal pages use.
    """
    refs = set(image_paths(content)) | {path for path in extra if path}
    missing = sorted({
        path for path in refs
        if os.path.basename(path).lower() not in IMAGE_LOOKUP
    })
    if missing:
        raise SystemExit(
            "Build stopped: these images are referenced but not in images/:\n  "
            + "\n  ".join(missing)
            + "\nPoint each reference at a real file, or add the missing image."
        )


INDEXNOW_KEY = "9f2b7c41d8e54a3b8c6f0d1e7a5b3c92"


def build_indexnow():
    """Publish the IndexNow key file so Bing and Yandex can verify submissions."""
    with open(os.path.join(ROOT, INDEXNOW_KEY + ".txt"), "w", encoding="utf-8") as fh:
        fh.write(INDEXNOW_KEY)


def main():
    global IMAGE_LOOKUP, ARTICLES, LEGAL, SEO
    IMAGE_LOOKUP = {f.lower(): f for f in os.listdir(os.path.join(ROOT, "images"))}
    with open(os.path.join(ROOT, "content", "legal.json"), "r", encoding="utf-8") as fh:
        LEGAL = json.load(fh)
    with open(os.path.join(ROOT, "content", "seo.json"), "r", encoding="utf-8") as fh:
        SEO = json.load(fh)

    with open(os.path.join(ROOT, "content", "articles.json"), "r", encoding="utf-8") as fh:
        raw = json.load(fh)
    articles = {a["slug"]: a for a in raw}
    ARTICLES = articles

    missing = [s for s in GUIDES if s not in articles]
    if missing:
        raise SystemExit(f"No content for: {missing}")

    # a wrong or missing filename should stop the build, not ship a dead <img>
    check_images([articles, LEGAL], extra=[SOCIAL_IMAGE])

    # repair small extraction artifacts before rendering
    for a in articles.values():
        a["problem"] = re.sub(r"^.*/\s*", "", a["problem"] or "").strip()
        a["table_rows"] = [r for r in a["table_rows"] if r["name"].lower() != "product"]

    with open(os.path.join(ROOT, "index.html"), "w", encoding="utf-8") as fh:
        fh.write(build_home(articles))
    print("  wrote index.html")

    for slug in GUIDES:
        with open(os.path.join(ROOT, f"{slug}.html"), "w", encoding="utf-8") as fh:
            fh.write(build_guide(slug, articles[slug], articles))
        print(f"  wrote {slug}.html")

    build_legal(
        "privacy",
        "privacy.html",
        "Privacy Policy & Affiliate Disclosure",
        "Privacy policy and Amazon affiliate disclosure for No More Everyday Problems.",
    )
    build_legal(
        "terms",
        "terms.html",
        "Terms of Use",
        "Terms of use for No More Everyday Problems.",
    )
    build_about()
    build_sitemap(articles)
    build_robots()
    build_indexnow()

    # tag and verify every HTML file the deploy ships: the tag is the only
    # thing that credits a sale, so a page missing it must never ship
    for name in sorted(n for n in os.listdir(ROOT) if n.endswith(".html")):
        page = os.path.join(ROOT, name)
        with open(page, encoding="utf-8") as fh:
            original = fh.read()
        tagged = tag_amazon_links(original)
        verify_amazon_tags(tagged, name)
        if tagged != original:
            with open(page, "w", encoding="utf-8") as fh:
                fh.write(tagged)

    print("\nBuild complete.")


if __name__ == "__main__":
    main()
