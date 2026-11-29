# Homepage sprint brief (shared by all five designers)

## The product
A public, rigorous, non-viral daily "edition" curating India × global economics, geopolitics and
structural shifts from overlooked primary sources (central banks, working papers) and high-craft
independent writers. What makes it different: **memory** (stories are followed as "threads" over
months), **falsifiability** (every claim carries a "tripwire": what would prove it wrong), and
**respect for writers** (short verbatim quotes, always credited and linked, never a substitute).
Working name "Fathom" (may become "Safina" or "Periplus"; keep the wordmark easy to swap).

## The job
Design ONE homepage (the edition's front page only, top to bottom) that is genuinely creative,
visually stunning and unmistakably this product. The owner has rejected, as boring or generic:
- a lead story + big chart + row of three (the standard magazine front, v13)
- tidy full-width rows each with a thin timeline and a headline (v14)
- a single run-on sentence of four headlines joined by semicolons (v12: unclear)
- tiny per-row timelines ("barcodes"), explainer diagrams, grey desk with white cards and shadows,
  beige/cream anything, loud/garish/discordant colour, clever gimmicks with no meaning
  (a balance beam, a Calder mobile).
Wanted: clean core but lively, pleasing, soft-but-bright colour on white (or a deliberate dark),
elegance, modern sophistication, a sense of grace and visual presence. Not attention-economy
clickbait. Creative, opinionated, and the creativity must come from what the product IS.
The four headlines must stay clearly separate and easy to scan, each linking to its story.

## Content (real, use it, never invent facts)
Read `/home/bebhuvan/Documents/fathom/design/v14/edition.js` (object `ED`): `ED.date`, `ED.no`,
`ED.stories` (4 stories: `title`, `thread`, `c` colour key, `since`, `knots`, `moved`, `claim`,
`trip.short`/`trip.text`/`trip.watch`, `src` with verbatim quotes `q`, writer `who`, `date`,
`ped` pedigree, `region`), `ED.unheard`, `ED.lines`, `ED.method`, `ED.spiked`. Thread start
dates and change counts (`since`, `knots`) are ILLUSTRATIVE: if you show them, mark them
illustrative. Quotes must stay verbatim. Numbers in any chart must come from the quotes.
Colour keys and helpers: `/home/bebhuvan/Documents/fathom/design/v14/fathom.css` and `site.js`
(you may reuse or ignore them). The current v14 homepage is `design/v14/index.html` for reference.

## Constraints
- Output: `/home/bebhuvan/Documents/fathom/design/sprint/<your-slug>/index.html`. You may load
  `../../v14/edition.js` and `../../v14/site.js` via <script src>, and fonts by relative URL from
  `../../v14/fonts/` (Newsreader, Newsreader-Italic, SchibstedGrotesk, SchibstedGrotesk-Italic)
  or `../../fonts/` (Fraunces, Source Serif 4, Inter Tight 500, iA Writer Mono/Quattro, C059).
  No third-party requests, no external libraries, no CDNs. Plain HTML/CSS/JS.
- A static server runs at http://localhost:8765/ serving `/home/bebhuvan/Documents/fathom/design/`
  (if not, run `python3 -m http.server 8765 --directory /home/bebhuvan/Documents/fathom/design`
  in the background). Your page is at http://localhost:8765/sprint/<your-slug>/index.html.
- Must work and look intentional on desktop (1440 wide) AND phone (390 wide), light mode at least.
- Verify yourself with headless Chromium (`/usr/bin/chromium --headless=new --screenshot=...
  --window-size=1440,2400 <url>` and 390 wide), look at the screenshots, fix problems, repeat.
  Save final screenshots as `desktop.png` and `phone.png` in your folder. No console errors.
- Do not edit anything outside your own folder.

## Report back (short)
Your folder path, a 3–4 sentence pitch in plain language (the idea, why it fits the product, what
makes it striking), and anything you weren't able to do.
