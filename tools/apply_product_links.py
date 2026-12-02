"""
Point each guide's two main picks at the exact Amazon product page (ASIN)
instead of a search results page, and keep every other link on that page that
referred to the same product in sync (start link, combo buttons, table rows).

    python tools/apply_product_links.py
    python build.py

ASINs were taken from live amazon.com/dp/ pages for these products. Re-run this
file whenever a pick changes, then rebuild.
"""

import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "content", "articles.json")

# slug: (pick 0 ASIN, pick 1 ASIN)
LINKS = {
    "no-more-lost-keys": ("B0GJTFXNRX", "B0D632MHWP"),  # Apple AirTag 2nd gen / Tile by Life360 Mate
    "no-more-clutter": ("B0BC8VSWC7", "B08BFHBR6M"),  # Vtopmart clear bins 6-pack / BAMEOS dividers
    "no-more-dead-phone": ("B0D7DKJ75M", "B0DBPPN3HW"),  # Anker MagGo 10K / Amazon Basics 65W GaN
    "no-more-tangled-cables": ("B07Y6HZFB3", "B00846FO0I"),  # TviewSmart clips / D-Line box
    "no-more-slow-wifi": ("B09PRB1MZM", "B083R46CV8"),  # Deco X55 3-pack / NETGEAR EX5000
    "no-more-pet-hair": ("B00BAGTNAQ", "B0899CS5K5"),  # ChomChom / washable gel roller 4-pack
    "no-more-messy-car": ("B009FREAGO", "B0CBJTXH64"),  # High Road TrashStash / gap filler set
    "no-more-wrinkled-clothes": ("B006CR9KGA", "B00JKSYPNQ"),  # Conair steamer / Downy releaser
    "no-more-snoozing-alarms": ("B0093162RM", "B004MSMUGI"),  # Philips HF3520 / Clocky
    "no-more-smelly-shoes": ("B07GQF718S", "B001J4HQ76"),  # charcoal bags 24-pack / PEET dryer
    "no-more-stained-shirts": ("B0BVY2XKJX", "B00I9JKBH6"),  # OxiClean MaxForce / Shout Advanced
}

# Label corrections so the pick name matches the product it now links to.
FIXES = {
    "no-more-tangled-cables": {
        0: {"name": "TviewSmart Adhesive Cord Clips (5-Pack)"},
        1: {"name": "D-Line Cable Management Box"},
    },
    "no-more-pet-hair": {
        1: {
            "name": "Washable Sticky Lint Roller (4-Pack)",
            "desc": "Washable sticky roller that lifts fur off clothes and furniture with no refills to buy.",
            "bullets": {"Rolls fur into a reusable gel pad": "Washable sheets, no refills to buy"},
        },
    },
    "no-more-dead-phone": {
        1: {
            "bullets": {"Foldable prongs for travel": "Charges two devices at once"},
        },
    },
    "no-more-messy-car": {
        0: {
            "bullets": {"Side mesh storage pockets": "Leakproof lining wipes clean"},
        },
        1: {
            "bullets": {
                "Includes cup holder slot": "Doubles as a small storage pocket",
            }
        },
    },
    "no-more-wrinkled-clothes": {
        0: {
            "bullets": {"Folds flat for suitcase packing": "Compact enough for a carry-on"},
        },
        1: {
            "name": "Downy Wrinkle Releaser Spray (33.8 oz)",
            "bullets": {"Includes travel-sized bottle": "One bottle lasts months"},
        },
    },
    "no-more-smelly-shoes": {
        0: {
            "name": "Bamboo Charcoal Shoe Deodorizer Bags (24-Pack)",
            "desc": None,
        },
        1: {"name": "PEET Original Electric Shoe Dryer"},
    },
}


def product_url(asin):
    return f"https://www.amazon.com/dp/{asin}"


def main():
    with open(PATH, "r", encoding="utf-8") as fh:
        articles = json.load(fh)

    for article in articles:
        slug = article["slug"]
        if slug not in LINKS:
            continue

        old_to_new = {}
        for index, asin in enumerate(LINKS[slug]):
            pick = article["picks"][index]
            old_to_new[pick["link"]] = product_url(asin)
            pick["asin"] = asin
            pick["link"] = product_url(asin)

            fix = FIXES.get(slug, {}).get(index, {})
            if "name" in fix:
                pick["name"] = fix["name"]
            if "desc" in fix and fix["desc"]:
                pick["desc"] = fix["desc"]
            for old, new in fix.get("bullets", {}).items():
                pick["bullets"] = [new if b == old else b for b in pick["bullets"]]

        # the "short answer" is always the first pick
        article["start_link"] = article["picks"][0]["link"]

        for link in article["rec_links"]:
            if link["link"] in old_to_new:
                link["link"] = old_to_new[link["link"]]

        for row in article["table_rows"]:
            if row.get("link") in old_to_new:
                row["link"] = old_to_new[row["link"]]

    with open(PATH, "w", encoding="utf-8") as fh:
        json.dump(articles, fh, indent=2, ensure_ascii=False)

    for article in articles:
        if article["slug"] in LINKS:
            print(f'== {article["slug"]}')
            for pick in article["picks"]:
                print(f'   {pick["name"]}  ->  {pick["link"]}')
            print(f'   start -> {article["start_link"]}')
            print(f'   combo -> {[l["link"] for l in article["rec_links"]]}')


if __name__ == "__main__":
    main()
