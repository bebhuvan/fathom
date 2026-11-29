# Site build brief

From the design session, at Bhuvanesh's request (29 Nov 2026). Start building the Fathom site.

## What it is
A public, rigorous, non-viral daily "edition" of India × global economics and geopolitics from
overlooked primary sources and independent writers. Read `FOUNDATION.md` and
`docs/editorial-constitution.md`. Gemini has finished testing the full pipeline end to end and run
the first real fetch: ask Bhuvanesh where that output lives (check `runs/` and `data/` first) so
the site builds from real pipeline output, not the mock data in the design files.

## Design (all in `design/`)
- **`design/v14/` is the latest full design:** edition page (`index.html`), thread page
  (`thread.html`) and connections page (`atlas.html`), with shared `fathom.css` and `site.js`, and
  the data shape in `edition.js`. Read `design/v12/NOTES.md`, `design/v13/NOTES.md` and
  `design/v14/NOTES.md` for every decision and what was rejected.
- **Settled:** the leaf (story) page, quotes in the margins, tripwires, the thread chronicle and the
  connections diagram.
- **Not settled: the homepage direction.** Bhuvanesh found v13 and v14 boring. Five bold
  alternatives are in `design/sprint/` (poster, dataart, indian, depth, colour), with the brief in
  `design/sprint/BRIEF.md`. He hasn't picked yet, so confirm the homepage look with him before
  building it. Everything else can start now.
- **The name isn't final** (likely Safina or Periplus; see `docs/naming-round-2.md`). Keep the name
  in one place so changing it is a one-line change.

## What he asked for, from day one
1. **Speed, as a performance budget rather than a polish step.**
   - Static output. His default is Astro, static, hosted on Cloudflare; see his global CLAUDE.md.
   - Minimal JavaScript.
   - Subset and self-host the fonts as woff2 (Newsreader and Schibsted Grotesk, both OFL).
   - No third-party scripts.
   - Inline SVG for figures.
   - Measure with Lighthouse on mobile and keep it green.
2. **SEO.**
   - Semantic HTML, with proper titles, descriptions and canonical URLs.
   - Open Graph and Twitter cards.
   - Structured data: NewsArticle, plus ClaimReview-style or Article data where it fits.
   - A sitemap, robots.txt and an RSS/Atom feed.
   - A stable, readable URL for every story and thread.
3. **Mobile first.** Most readers will be on phones. The phone layouts matter as much as desktop:
   - quotes placed after the sentence they support,
   - the thread chronicle as a vertical list,
   - the connections diagram laid out for a tall screen.
4. **A PWA.**
   - A web app manifest and icons.
   - A service worker that works offline: cache the shell and recent editions, but never present
     stale data as fresh.
   - Installable on Android and iOS.
5. **A documented visual grammar,** so future changes are easy. A living reference, ideally a doc in
   the repo plus a rendered component page, covering:
   - **Colour tokens and what each colour may mean:** only which story, and the tripwire's state.
   - **Type roles:** italic is always the writers' words; roman is always ours.
   - **Spacing and grid.**
   - **Every component:** the leaf, gloss quote, contrast pair, one-sided "left open" state,
     tripwire states, thread line, figures and Unheard documents.
   - **The honesty rules:** quotes stay verbatim, numbers come only from quotes, and illustrative
     data is always marked.

## Constraints (from his CLAUDE.md)
- Security headers and a strict Content-Security-Policy.
- Few dependencies, each with a one-line reason in DECISIONS.md.
- A single `verify` command.
- README and DECISIONS.md kept current.
- No pushes, deploys or paid calls without his OK.
- The folder isn't in git yet. Ask him before setting it up.
