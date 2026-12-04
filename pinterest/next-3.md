# Next three pins — ready to publish

One a day, one guide each. Upload the clip, paste the title, description and
alt text, paste the link into Pinterest's link field, pick the board, publish.

The copy itself lives in `content/pinterest_copy.json`, keyed by slug. That file
is the only owner: `tools/make_videos.py` reads it when it rebuilds
`videos/pinterest/posts.md`, so regenerating the videos cannot replace a pin
title you already reviewed. `tools/check_pin_copy.py` compares this sheet, that
file and the generated posts, and fails if they drift.

Pinterest limits: title <= 100 characters, description <= 500, alt <= 500. Every
claim below appears on the matching guide page; the picks are described the way
the site describes them, chosen from specs and buyer reviews.

Video files are in `videos/pinterest/`, which git ignores, so they exist on this
machine only.

---

## Pin 2 — Cold drafts (publish this one first)

- Video: `videos/pinterest/no-more-cold-drafts.mp4` (1080x1920, 14.6 s)
- Poster: `videos/pinterest/poster/no-more-cold-drafts.jpg`
- Board: **Cold Weather Home Fixes**

**Title**

```
Cold Drafts at the Door? 5 Fixes That Stop the Winter Chill
```

**Description**

```
Cold air comes in under the door and around the window frame, and the heating bill follows it. A two-sided draft stopper seals the gap at the floor; a heat-shrink window kit stops the draught at the glass, and sealing both takes an afternoon. The two picks, before the next cold snap: https://nomoreeverydayproblems.com/no-more-cold-drafts?utm_source=pinterest&utm_medium=video&utm_campaign=no-more-cold-drafts Affiliate links. As an Amazon Associate I earn from qualifying purchases.
```

**Alt text**

```
Fabric draft stopper pushed against the bottom of a white interior door, closing the gap to a wooden floor
```

**Link field** (the link box, not part of the description)

```
https://nomoreeverydayproblems.com/no-more-cold-drafts?utm_source=pinterest&utm_medium=video&utm_campaign=no-more-cold-drafts
```

---

## Pin 3 — Shower drain

- Video: `videos/pinterest/no-more-clogged-drain.mp4` (1080x1920, 14.6 s)
- Poster: `videos/pinterest/poster/no-more-clogged-drain.jpg`
- Board: **Cleaning & Laundry Fixes**

**Title**

```
Shower Draining Slowly? How to Clear It Without Chemicals
```

**Description**

```
Water pooling around your ankles is not a plumbing emergency, it is hair and soap matted just past the grate. A catcher at the drain mouth stops the next one forming; a flexible snake clears what is already in the pipe, without chemicals. Ten minutes now, a weekly rinse after. Both picks: https://nomoreeverydayproblems.com/no-more-clogged-drain?utm_source=pinterest&utm_medium=video&utm_campaign=no-more-clogged-drain Affiliate links. As an Amazon Associate I earn from qualifying purchases.
```

**Alt text**

```
Stainless steel and silicone hair catcher fitted into a white shower drain, catching hair before it reaches the trap
```

**Link field** (the link box, not part of the description)

```
https://nomoreeverydayproblems.com/no-more-clogged-drain?utm_source=pinterest&utm_medium=video&utm_campaign=no-more-clogged-drain
```

---

## Pin 4 — Clutter

- Video: `videos/pinterest/no-more-clutter.mp4` (1080x1920, 14.6 s)
- Poster: `videos/pinterest/poster/no-more-clutter.jpg`
- Board: **Home Organization Ideas**

**Title**

```
Clutter Keeps Coming Back? 5 Storage Fixes That Actually Hold
```

**Description**

```
Clutter does not return because you are messy, it returns because nothing has a home. Clear bins and drawer dividers give the everyday things a place to go, and the surfaces stay clear. The five fixes, with the exact picks: https://nomoreeverydayproblems.com/no-more-clutter?utm_source=pinterest&utm_medium=video&utm_campaign=no-more-clutter Affiliate links. As an Amazon Associate I earn from qualifying purchases.
```

**Alt text**

```
Clear plastic storage bins holding folded clothes on a closet shelf, with the contents visible from the front
```

**Link field** (the link box, not part of the description)

```
https://nomoreeverydayproblems.com/no-more-clutter?utm_source=pinterest&utm_medium=video&utm_campaign=no-more-clutter
```
