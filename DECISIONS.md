# Decisions

Numbered and append-only. Each says what was decided, why, and what was rejected. Read before
proposing a change; if you reverse one, add a new entry that says so and why.

## 1. The public site is Astro, static, in `web/` (29 Nov 2026)

The site is built with Astro into plain HTML files, with plain CSS and almost no JavaScript, and is
meant to be hosted on Cloudflare. A static site has no server to attack, costs nothing to host, can
move to any host, and is fast on cheap phones.
Rejected: a server or single-page app (nothing on the site needs one); growing the pipeline's own
Python renderer (`fathom/site/renderer.py`), which builds whole pages as strings with client-side
rendering and inline scripts, so it cannot meet a strict Content-Security-Policy or work without
JavaScript.

## 2. `site/` is left alone (29 Nov 2026)

`site/` is the pipeline's older v11 output (written by `fathom/site/renderer.py`, served by
`fathom serve` with its search API). The new site lives in `web/` and writes to `web/dist/`. Nothing in
`site/` was changed. Once the new site is live, the pipeline's renderer can be retired in a separate
change.

## 3. The site reads the pipeline's JSON and checks it at the door (29 Nov 2026)

The build reads `data/site_cache/*.json` and validates each file against `web/src/data/schema.ts`
(Zod, which ships inside Astro). A file of the wrong shape stops the build with the field that broke.
Rejected: reading `data/fathom.db` directly (couples the site to the database schema; the JSON files
are the pipeline's published contract, documented in `docs/ui-data-contracts.md`).

## 4. Broken promises stop the build; leaked held-back material is quarantined (29 Nov 2026)

The build stops if a story is not `READY`, a quote is unverified, a figure is present (no honest figure
renderer yet), an accession number repeats or mismatches its class and drawer, or anything points to
a missing thread. Material from stories the pipeline held back or withdrew that appears in a thread
(nodes, tripwires, and the "story so far" written from them) is left out and listed in the build log.
Why: on 29 Nov the real `threads.json` carried a node, a tripwire and a story-so-far from the held
Riemann story (pkt-49c2376059), despite the pipeline's READY-only rule; stopping every build for that
would block publishing, while showing it would publish what the pipeline rejected.

## 5. Superseded archive copies are skipped (29 Nov 2026)

`data/site_cache/editions/edition-2026-11-28.json` is an older snapshot of the same edition as
`latest_edition.json`, from before accession numbers existed. When an archived file has the same
edition slug as the latest file, the latest wins and the archived copy is not read (the build log
says so). A different archived edition must pass the full schema.

## 6. Addresses come from permanent identifiers (29 Nov 2026)

Objects: `/objects/gp-001-01/` from the accession number. Threads: `/threads/<pipeline slug>/`.
Drawers: `/drawers/001/`. Trailing slashes everywhere.
Rejected: headline words in object URLs (better for search, but they would change when a headline is
corrected, and addresses must last).

## 7. Eight class colours, one per pipeline class (29 Nov 2026)

The design mock-ups used four or five illustrative classes (IN, MO, TE, PO, EN). The pipeline has eight
(EC, GP, AI, EN, SC, HI, SO, VA) and assigns two of them shared palette families (GP and EN both lime,
HI and SO both apricot), which would break "colour means only the class". The site ignores the
pipeline's `palette_family` and gives each class its own field: EC mint, GP lime, AI lilac, EN sky, SC
teal (new), HI apricot, SO coral (new), VA slate (new). Teal, coral and slate are provisional and need
the design session's eye.

## 8. Nothing illustrative on the public site (29 Nov 2026)

The v19 pages include illustrative parts (strained wires, the day clock's hours, the small hive, earlier
history). The public site shows only real data, so those parts are omitted until real data exists, and
empty states say plainly that nothing has happened yet. A figure on a specimen card appears only when
the pipeline supplies one.

## 9. Structured data: NewsArticle and CollectionPage, not ClaimReview (29 Nov 2026)

Objects are `NewsArticle` with their sources as `citation`; threads and drawers are `CollectionPage`.
Rejected: `ClaimReview`, which is meant for rating someone else's claim; our objects are our own
claims, and search engines treat misuse as spam.

## 10. Strict Content-Security-Policy through `_headers`; no inline code (29 Nov 2026)

`web/public/_headers` sets `default-src 'none'`, `script-src 'self'`, `style-src 'self'` and the other
security headers for Cloudflare. Astro is set to write every stylesheet as a file; the only script is
`/site.js`; per-item colours use classes, not `style=""`. A test checks every built page obeys this.
Trade-off: the theme switch runs from a deferred file, so a reader who forced a theme different from
their system setting may see the system theme for a moment on load. Rejected: an inline script with a
CSP hash (more moving parts for a small flash).

## 11. Offline: network first, saved copies say so (29 Nov 2026)

The hand-written service worker (`web/public/sw.js`) always tries the network for pages. Only when
offline does it serve a saved copy, and it marks that copy so the page shows "You are offline. This is
a copy saved on …". Fingerprinted assets and fonts are served from cache. Up to 40 pages are kept.
Rejected: Workbox or an Astro PWA plugin (a dependency for about 100 lines), and cache-first pages
(would show stale editions as current).

## 12. Fonts copied once from Fontsource, not installed (29 Nov 2026)

The Latin woff2 files for Funnel Display, Funnel Sans (with italic) and Spline Sans Mono were copied
from the Fontsource npm packages (5.3.0) into `web/public/fonts/` with their OFL licences, then the
packages were removed. About 80 KB in total.
Rejected: Google Fonts at runtime (a third party sees every reader); keeping the packages as
dependencies (no need once the files are copied).

## 13. Dependencies for the site (29 Nov 2026)

Exact versions, pnpm with `minimumReleaseAge: 10080` (7 days), install scripts blocked except esbuild.

| Package | Why | Platform not enough because |
|---|---|---|
| astro 7.4.13 | Builds pages from components and data into static HTML | Hand-written templating would be more code to maintain |
| @astrojs/check 0.9.12, typescript 6.0.3 | Strict type checking of pages and code in `verify` | Needed for `astro check`; TypeScript 7 is not yet supported by @astrojs/check |
| prettier 3.10.1, prettier-plugin-astro 1.1.2 | One formatting, checked in `verify` | No formatter in the platform |
| @types/node 26.6.6 | Types for Node's file and test APIs | Types only, nothing shipped |

All are widely used and maintained. Tests use Node's built-in test runner (`node --test`), so there is
no test framework dependency. `sharp`, used once by `scripts/make-images.mjs` to draw icons, is
Astro's own dependency, not ours.
Not added yet: ESLint with typescript-eslint (the global standard asks for it; strict TypeScript and
the output tests cover most of what it would catch today, and it adds about 100 packages; revisit
when there is more logic than templates). Lighthouse CI (would add a large dependency and a browser in
CI; measured by hand for now).

## 14. The home page is provisional (29 Nov 2026)

The home page follows the v19 home (who we are, today's objects as one line, the drawer, tripwires,
rare items, opening lines, colophon, then threads) using real data. Bhuvanesh confirms the home page
before it is final; the "other rooms" miniatures, day book and atlas are not built yet.

## 15. Git, GitHub and the daily workflow (29 Nov 2026)

The folder is a git repository with a private GitHub remote (github.com/bebhuvan/fathom). A gitleaks
pre-commit hook in `.githooks/` blocks secrets (turn it on in a fresh clone with
`git config core.hooksPath .githooks`). Dependabot alerts are on. GitHub secret scanning is not
available for private personal repositories; turn it on, with push protection, when the repository
goes public. The "Fathom Daily Pipeline" workflow is disabled on GitHub until Bhuvanesh decides to run
the pipeline there, because it is scheduled daily and would make paid model calls once API keys are
added. Re-enable with `gh workflow enable "Fathom Daily Pipeline"`.

## 16. Plain words on the site, and addresses that use them (29 Nov 2026)

Readers see everyday words: edition, story, test ("what would prove us wrong", with Still holds /
Under pressure / Proved wrong), ongoing question, timeline, topic, overlooked research, long reads,
pulled before publishing, the day's log, more to explore. The Catalogue's museum words (drawer,
object, accession, tripwire, holding, strained, tripped, rooms, case file, colophon) are retired from
the site, its code and its CSS, because readers had to learn a private language first. The look
stays. Full list and reasons: `docs/plain-language.md`. Subjects show reader names ("Economy &
markets", "Geopolitics" …), not codes.
Addresses changed with the words, while nothing is deployed yet so nothing breaks: `/stories/`,
`/questions/`, `/editions/`, `/editions/001/log/` replace `/objects/`, `/threads/`, `/drawers/`.
From the first deploy on, addresses are permanent (decision 6).
`src/data/schema.ts` keeps the pipeline's field names (it describes the pipeline's files); the rest of
the site's code uses the reader words.
Rejected: keeping the museum words with a glossary (makes every reader do the work).

## 17. The day's log has no day clock; More to explore shows only real rooms (29 Nov 2026)

`stream.json`'s times are when each source published (spread over 27–29 Nov, many sharing one import
timestamp), not when we logged them, so a 24-hour clock of "when it moved" would mislead. The log
shows what is true: items by subject, by kind, newest first. "More to explore" on the home page lists
only parts of the site that exist, with pictures from real counts (today's log, ongoing questions,
the first story, past editions). The connections map joins when it is built (it did, replacing the
first story: decision 21).

## 18. Garbled text is reported, not fixed by the site (29 Nov 2026)

A source title in `stream.json` arrived double-encoded ("Seekersâ€™"). The build prints every such
case as "fix in the pipeline" and publishes the text as received. Rejected: repairing it in the site
(would silently change source data); stopping the build (one apostrophe should not block an edition).

## 19. The feed reader repairs double-encoded text at the door (29 Nov 2026)

RePEc's NEP feeds send some text double-encoded: their own feed bytes contain "â€™" where the
paper says ’ (checked against the live feed on 29 Nov). `fathom/ingest/encoding.py` reverses this in
`html_to_text_and_tail`, the one function every feed title and text passes through. The repair only
touches runs that decode as valid UTF-8 and leaves correct text alone (tests in
`tests/unit/test_encoding_repair.py`). This restores the writer's own text, so it does not break the
"quotes are verbatim" rule; it undoes a publisher's error.
The 16 records already stored were repaired once by `scripts/repair_double_encoding.py`, after a
backup in `data/backups/`. `items.content_hash` was kept, because it keys cached embeddings and
re-embedding would cost money for an apostrophe. The site's "fix in the pipeline" warning
(decision 18) stays as a safety net for new sources.
Rejected: the `ftfy` package (a dependency for a 40-line, well-tested function); repairing in the
site (the pipeline's database and search would stay wrong).

## 20. Search is hand-written, over published material only (30 Nov 2026)

`/search/` searches stories, ongoing questions, overlooked research, long reads and log lines. The
index (`/search-index.json`, about 20 KB today) is built from the same checked collection as the
pages, so nothing held back or pulled can be found. Matching runs in the browser in
`public/search.js` (about 5 KB, no dependency): every word must appear, ignoring case and accents;
title matches rank first. Results are written as text, never HTML. The form is a plain GET to
`/search/?q=…`, so a search can be shared; the security policy's `form-action` moved from `'none'`
to `'self'` to allow it. The service worker never answers `/search-index.json` from a saved copy
(offline, search says it could not load rather than showing old results) and does not save search
links as pages.
Rejected: Pagefind (a dependency and a build step for a few hundred short items; revisit when the
index passes about 1 MB); the pipeline's own `search_index.json` (600 raw feed items never reviewed
for publishing, with long excerpts of other people's text); a server-side search (needs a server).

## 21. The connections map is a ring of real questions (30 Nov 2026)

`/connections/` replaces the mock-ups' hive. Every ongoing question is a numbered dot on one ring,
grouped by topic and coloured by subject; each connection that held up (`network.json` edges, with
their evidence) is a line across the ring. It is drawn at build time as SVG, so it needs no
JavaScript. Today it shows 13 questions and 1 connection, and looks that sparse on purpose. On the
home page it takes the place of "Today's first story" in More to explore, which repeated the stories
just above it.
A connection needs evidence we can publish: reports from held-back stories are removed, and a
connection left with none is left out and listed in the build log (this also applies to question
pages).
Rejected: a force-directed layout (needs a library or script, and moves between builds); hiding the
map until it is fuller (the brief is to show what is true).

## 22. The home keeps the mock-up's larger type and spacing (30 Nov 2026)

Shown the v19 mock-up home and the built home side by side, Bhuvanesh chose "the one with the bigger
text and the more spaced out things", the mock-up. Most sizes were already shared; the built home
now also takes the mock-up's larger story cards (30px headlines, 17px quotes, more padding and
space between cards) and its 38px headline sentence on phones. The mock-up's big figure numbers
(such as "2.6%") appear only when a story carries a real figure; today's stories have none.
Rejected: copying the mock-up's sample stories or made-up figures to fill the cards.

## 23. Curation engine overhaul for the eclectic magazine scope (4 Dec 2026)

Auditing the live 281-feed corpus and Editions 1–3 showed seven structural gaps after the shift from a
regional wire to an eclectic curation magazine: repeated stories across editions, working-paper feeds
crowding independent blogs out of Today's Log, 49.5% false *Varia* (`VA`) classifications, dropped
thread centroids on re-match, `sents[0]` fallback quotes, summary-only RSS stubs, and TLS ALPN `403`s on
WordPress-hosted blogs. Fixed across `fathom/` without changing `web/`'s data contract:
- `net_guard.py` sets `http/1.1` ALPN on `SSLContext` and `rss.py` adds official WordPress REST fallback
  plus `<article>`/`<main>` HTML rescue for summary-only open feeds (`281/281` feeds healthy).
- `packets.py` excludes all `packet_id`s and `item_id`s published in prior editions, blocks crossposts,
  boosts shared-outbound-link convergence, lazily resolves PDFs on shortlisted candidates, requires
  cross-encoder + cosine agreement on packet companions, and gates *Opening Lines* to genuine long-form
  essays.
- `stream.py` caps per-feed, per-network, and solo-paper shares before selection and keys batch delta
  prompts by `cluster_id` with lexical verification so deltas can never shift across rows.
- `composer.py` ranks fallback quotes by lexical/numeric overlap with the claim and figure numbers, and
  `connections.py` strips internal pipeline words ("thread", "tripwire") from connection labels.

## 24. The site adopts the approved Catalogue design (v23) on every page (7 Dec 2026)

Bhuvanesh approved the "Catalogue" canvas (generators and renders in `design/v22/` and `design/v23/`).
Every page of `web/` was rebuilt to match it, phone first, with the three requirements he named:
mobile, speed and search engines. The design's generator scripts are the spec for layout, type,
colour and content, not code: the site has its own Astro components and one phone-first stylesheet
(`web/src/styles/site.css`, about 39 KB before compression) in place of the four old ones. Pages
that left the design were removed rather than kept alive alongside (the `/design/` reference page,
the per-issue log pages, and 18 components). Measured with Lighthouse 13.6 (mobile) on 7 Dec: home,
a story and questions score 100 on performance, accessibility, best practices and SEO; every other
page type scores 100 on the last three (search excepted, see #30).
Rejected: restyling the old pages in place (the layouts differ too much to share markup); copying
the generator's HTML (inline styles break the security policy, and it is not maintainable).

## 25. Light only: dark mode and the theme switch are dropped (7 Dec 2026)

The approved design is drawn in light only, and its subject tints, washes and the dark bands (the
questions band, footer) were tuned for a white page. A dark version would be a second design nobody
has approved. `site.js` no longer carries the switch; `color-scheme: light` is declared.
Rejected: an automatic dark version by inverting colours (the tints would turn muddy and the
contrast work in #29 would be undone).

## 26. "Issue" in place of "edition" for readers; short subject names (7 Dec 2026)

The design calls a day's reading an issue: "No. 003", "Past issues". The reader word changes with
it; addresses keep `/editions/` (decision 6: addresses are permanent) and the code keeps `Edition`.
Subjects use the design's short names (Economy, Geopolitics, AI, Energy, Science, History, Society,
Other), which fit chips and card headers on a phone. `docs/plain-language.md` is updated.

## 27. New pages, and where the retired ones go (7 Dec 2026)

New: `/new/` (What's new, the last 72 hours of short items), `/tests/` (every story's test across
all issues), `/research/` (every paper nobody covered), `/topics/<slug>/` (one per field guide) and
`/about/` (what Fathom is; it holds the pitch the home page no longer carries). `/editions/<n>/log/`
and `/design/` are gone; `public/_redirects` sends them to `/new/` and `/about/` with a 301, so old
links still land somewhere useful. Only Fathom's own stories have pages: wire items, long reads and
papers link straight to their source (the design's rule, and it keeps us from republishing).

## 28. Charts and "Where topics cross" are drawn only from data we can show (7 Dec 2026)

A story's figure is drawn as a big number (one value) or labelled bars (several), only from the
numbers the pipeline found in a source; negative values are left undrawn rather than drawn
misleadingly. A topic's "long view" redraws the pipeline's World Bank chart in the site's style by
reading only the numbers out of its SVG path data; the pipeline's SVG is never inserted as HTML, and
the lines are drawn only when there is exactly one per table row, so a line can never be read as the
wrong country. "Where topics cross" on the connections page is derived from the connections that
held up (with publishable evidence), not from `domain_bridges` in the guides, which can carry
material from held-back stories.
Rejected: inserting the pipeline's SVG directly (untrusted markup; and it would not match the
design).

## 29. Touch targets and contrast are checked, not assumed (7 Dec 2026)

Every link or control that stands on its own line has a hit area at least 44px tall (padding taken
back with a negative margin, so the design's spacing does not move); inline citation numbers get an
invisible larger hit area. Small subject-coloured text on its own subject tint is darkened by mixing
28% black into the ink, because the design's inks reach only 3.8–4.1:1 on the Economy, History and
Society tints (4.5:1 is the minimum). Checked at 375, 390, 768, 1024 and 1440px across every page:
no sideways scroll, no clamped or ellipsised text.

## 30. Search shows whole results and stays out of search engines (7 Dec 2026)

Results show the whole text of each item with the matching words marked, not a snippet cut with an
ellipsis (the brief: no clamped text). Once there are results, buttons filter them by kind. The
search page keeps `noindex`: result pages are thin and endless, and search engines advise against
indexing them, so Lighthouse's SEO score for that one page (66, "page is blocked from indexing") is
expected. The site's search box is advertised to search engines through `WebSite`/`SearchAction`
structured data on the home page instead.

## 31. A story the pipeline published twice is a repeat, not a second page (7 Dec 2026)

The pipeline published one story in issue 001 and again in issue 002 (SO·001·02 and SO·002·05,
same headline and claim). The site cannot drop either: both references are permanent. The later
copy keeps its page but says where it first ran, points search engines at the first copy with its
canonical link, and is left out of the sitemap, the feed, the Tests page and search. The build lists
each repeat. Fixing the duplicate belongs to the pipeline (decision 23 added a guard for new issues).

## 32. Licence: Fathom's own words under CC BY-SA 4.0; sources keep their copyright (7 Dec 2026)

Bhuvan chose Creative Commons Attribution-ShareAlike 4.0 for everything Fathom itself writes and
publishes (stories, summaries, questions, tests and the data behind them): anyone may share and
adapt it, with credit, under the same licence. Material Fathom quotes or links to stays with its
original authors and publishers, who keep their copyright; the site says so on About, in the
footer of every page and in the feed's `<rights>`. The code is under MIT (the default in the
owner's standards; a CC licence is not designed for software). Both are in `LICENSE`. The owner's
name, site and contact address (Bhuvan, bebhuvan.com, bhuvan@bebhuvan.com) live once in
`web/src/site.config.ts`; the site's structured data names Bhuvan as founder and stories carry the
licence URL. Rejected: CC BY 4.0 without ShareAlike (the owner wanted adaptations to stay open).

## 33. Three review passes on proportion and type (7 Dec 2026)

After the rebuild, the design was reviewed three times: once by the author at full size, and twice
by an independent reviewer working only from screenshots and the stylesheet. What changed:
- An 11px floor for every label (22 rules were at 9–10px), and near-duplicate sizes snapped to one
  ladder (19→20, 21→22, 23 and 25→24, 34→36, 46→48).
- Headlines balance their lines (`text-wrap: balance`); running text and the test sentences avoid
  short last lines (`pretty`); citation numbers are glued to the word before them so they never
  wrap alone.
- One inset (44px) for every tinted band on wide screens; the story's text and quotes line up with
  its hero on both sides.
- SVG labels (the ring, the 72-hour strip) are sized for the width they are drawn at; the long
  view's years moved out of the SVG into HTML.
- Phones: the header's links are one scrolling row with a fade, saving about 45px on every page.
- Prose in the footer and "How this was made" is set in the reading face, not mono.
- Stories show their chart on their own page; a chart's caption keeps only the source when its
  first part repeats the title.
Rejected from the reviews: a lighter rule for page titles (the approved design uses the heavy
rule), and turning straight quotes into curly ones in source text (quotes must stay word for word;
listed for the pipeline instead).

## 34. First public deploy of the Catalogue design; deploy settings in wrangler.jsonc (8 Dec 2026)

Bhuvanesh approved taking the redesign live. It was merged to `main` and deployed to the `fathom`
Worker. The old `web/cloudflare.config.ts` was not read by Wrangler (the deploy failed without a
config), so it is replaced by `web/wrangler.jsonc` with the same settings plus the account, because
the Cloudflare login can see two accounts and a non-interactive deploy cannot choose. The account ID
is not a secret. Wrangler is run at a pinned version with `npx` rather than added as a dependency,
since only the person deploying needs it. Rejected: deploying from CI (it would need a Cloudflare
token in GitHub secrets; worth doing later with the owner's agreement).

## 35. Three-speed pipeline restructuring, declarative source registry, and open-PDF journal expansion (7 Dec 2026)

Fathom's curation engine (`fathom/`) was restructured around the three-speed exploration taxonomy (`fast` / `slow_read` + `slow_research` / `deep`) while preserving 100% additive JSON compatibility with the Astro `web/` contract (`provenanceKind` strictly within `institution | research | analyst | writer | essayist`, `classCode` within `EC | GP | AI | EN | SC | HI | SO | VA`):
- **Declarative registry (`data/sources.json`, `schema_version=2`):** Replaced hardcoded Python lists and external `smallweb/data/blogs.json` runtime coupling in `fathom/ingest/cohort.py` with a single validated registry carrying `status` (`active|degraded|dormant|retired`), `ingest_kind`, `primary_speed`, `eligible_speeds`, `format_kind`, and `default_domain`, synced non-destructively into SQLite `sources`.
- **Source overhaul across existing 342 feeds:** Fixed moved URLs (`sw-highcapacity`, `csep-india`, `ember-energy`, `sub-fedguy`, `sub-thediff`, `sub-capitalmind`, `sub-semianalysis`, `bruegel`, `rhodiumgroup`, `aeon`, `icrier`, `wb-prwp` via World Bank OKR DSpace 7 JSON), switched `sci-advances`/`qje`/`restud` to OpenAlex OA, fixed `_extract_readable_article_html` to select the longest `<article>`/`<main>` block (`max_fetches=15`), deduplicated `sw-danluu`, marked 7 dormant blogs and 11 dead/empty stubs inactive without deleting DB rows, and recategorized mislabeled pedigrees/formats.
- **Speed 1 curated news + Speed 2B open-PDF journals & briefs:** Added curated general & beat news feeds (`NEWS_WIRE`) gated exclusively to `fast`/`deep` on a 72-hour rolling window, and live-verified, `%PDF-`-confirmed peer-reviewed OA journals, central-bank papers, think-tank reports, and CRS parliamentary briefs across all domains.
- **arXiv & preprint gating:** Retained `arXiv`/`bioRxiv`/`medRxiv` (`format_kind="preprint"`) but excluded unconverged preprints from Speed 1 and solo Soundings, and required `OPEN_FULL_PDF` + `information_gain >= 1.85` (capped at `<= 2` per edition) in Speed 2B (`unheard`).
- **Tooling & docs consolidation:** Added `fathom sources validate|audit|sync-db|probe`, wrote `docs/source-rubric.md`, updated `FOUNDATION.md`, `docs/pipeline-and-models.md`, `docs/ui-data-contracts.md`, and `README.md`, and removed 7 obsolete scratch/historical docs to avoid documentation sprawl.

## 36. Canonical merit-first Editor-in-Chief (`fathom/desk/editor_persona.py`) & 444-source expansion (8 Dec 2026)

- **Unified Editor-in-Chief persona & pre-composition slate selection:** Replaced scattered inline MiniMax prompts with `fathom/desk/editor_persona.py` (`FATHOM_EDITORIAL_CHARTER` + per-speed `SPEED_SELECTION_BRIEFS`), unifying Stage-1 scoring (`decisions.py`) and pre-composition slate curation across Speed 1 (`stream.py`), Speed 2A (`opening_lines`), Speed 2B (`unheard`), Speed 3 (`soundings_packets`), and final `READY` Soundings lead ranking (`edition_builder.py`).
- **Strictly merit-first ranking & regional tags as passive metadata:** Removed all legacy `india` and cross-region numeric score bonuses (`+0.08`..`+0.65`) from `packets.py` and `stream.py`, keeping `region_lens` (`india`, `china-asia`, `us-eu`, `global`) solely as a passive filter tag, and tightened `FATHOM_EDITORIAL_CHARTER` to ban padding regions or domains for artificial representativeness.
- **Think-tank, eclectic slow-essay & global Speed-1 expansion (reaching 444 total / 424 active sources):** Added Brookings (`brookings-articles`), PIIE OA (`oa-piie`), Carnegie OA (`oa-carnegie`), CSIS OA (`oa-csis`), Pew Research (`pew-research`), Vidhi (`vidhi-india`), eclectic slow Substacks/blogs (`sub-andymasley`, `sub-blundercheck`, `sub-angusbylsma`, `lesswrong-curated`, `dynomight`, `statmodeling`, `psyche`, `publicbooks`, `thepointmag`, `transformer-ai`, `sub-maximumprogress`, `mattlakeman`, `freaktakes`, `robinsloan`, `interconnected`, `overcomingbias`, `slowboring`, `sub-vpostrel`, `sub-samdumitriu`, `sub-secondbest`, `sub-brankomilanovic`, `caseyhandmer`, `austinvernon`, `jacobtrefethen`, `emilyoster`), plus 16 live-verified Speed-1 outlets (`nyt-world`, `nyt-tech`, `nyt-science`, `wsj-world`, `wsj-markets`, `propublica`, `semafor`, `wired`, `irishtimes`, `scmp-asia`, `scmp-business`, `dailymaverick`, `npr-world`, `npr-business`, `japantimes`, `aljazeera`) alongside `READER_UA` timeout fallback & circuit breaking in `rss.py`.

## 37. The project is called Pry; folder renamed, code names kept for now (8 Dec 2026)

The publication was already renamed Pry on the site. Bhuvanesh asked for the project to follow: the
folder is now `Documents/pry` (the design side copy is `Documents/pry-refined`), and the README,
FOUNDATION, LICENSE and docs call it Pry. Earlier entries in this file keep the old name, since they
record what was true then. The Python package `fathom/`, the `fathom` command, the `FATHOM_*`
settings, `data/fathom.db`, the GitHub repo `bebhuvan/fathom` and the `fathom` Cloudflare Worker keep
their names: renaming them touches about 1,300 places, the owner's `.env` and the live deploy, for no
change a reader would see. Tests that had the old folder path written in now find their files
relative to the project. Rejected: renaming everything at once (large, risky, and the repo and
Worker renames need their own go-ahead).

## 38. Home page restructured: one section under another, stories as folders (8 Dec 2026)

Bhuvanesh found that the two-column home made the reader fight two things at once: the stories and a
What's new list that ran far longer than them. The home is now one section under another at every
width. Pry's own stories come first because they are what no one else publishes; a reader with a
minute uses the speed key at the top to jump to What's new. What's new shows its latest eight with
the rest behind "Show all", with its heading and 72-hour strip held beside two columns of items on
wide screens. Story cards became folders (subject tab, a tinted line, no box), aligned across a row
with CSS subgrid, and the lead uses the width for its headline and claim. Quotes now sit on a
highlighter-style wash low across the letters instead of a block behind every line, which read as
loud. Long reads lost the pink band (nearly every read was an independent writer, so every band was
pink) and now sit on their subject's tint with the reading time and the writer's first lines in
italic, since they are the writer's words. Research cards lost their boxes. Rejected: ascending
order (a minute, ten, twenty), which matches the speed names but puts the stories three screens
down; keeping What's new beside the stories with a shorter list, which still splits the eye.

## 39. A design grammar for the home page: cover, contents, openers, plain labels (8 Dec 2026)

Bhuvanesh asked for one refined, harmonious design rather than more tweaks, with presence on landing
and a style of its own for each section. The stylesheet had 32 font sizes and 32 labels in 11px
letter-spaced mono capitals, which read as clutter and as a generic "AI-made" look. Now: one type
scale with a 13px floor; labels in sentence case in the reading face, mono kept for data; "depth is
weight", so each speed's weight runs through its title, headlines and rule. The home opens with a
cover (the lead story full width in its tint, headline up to 136px) and the three speeds as
contents with their minutes set large. Sections now run in the order of the time they take (a
minute, ten, twenty), which matches the speed names and the contents; the cover keeps the stories'
presence at the top, so the reason for #38's stories-first order no longer holds. Quotes hang
their opening mark; on a tint the wash is white so it does not fight the subject colour, and the
citation still names the kind of source. Rejected: a depth gauge or sounding visual (the owner ruled
out the "Sounding" direction), and keeping stories first under the cover, which would split the
lead from the order the contents promise.

## 40. The home page opens with What's new, not a lead story (8 Dec 2026)

Bhuvanesh found a single lead story odd. It broke the page's order (it started twenty minutes deep,
jumped back to one minute, then showed its own section again), and it declared one story the most
important of the day, a bigger editorial claim than a site that shows its working should make.
The page now opens with a front: the newest four items of What's new, the first set as a headline
and the next three in a row, then one line pointing down to our stories with how many of their
tests still hold, so our own work is named on the first screen. The ledger under What's new
carries on from the fifth item, and All the way down shows every story. The front is white;
colour stays in the subject dots. Rejected: two or three lead stories, which are All the way down
moved up and bring back cards competing at the top; keeping the lead below the newest items,
which still ranks one story; repeating the newest four in the ledger, which shows them twice.

## 41. Questions we follow on white, not a black band (8 Dec 2026)

Bhuvanesh did not like the black band at the foot of the home page. It was the one place the page
shouted, and it made the end of the page feel like another site. The section is now white like
every other, with the same opener, and the ring is drawn in its light form: thin grey lines, the
topics' arcs in their colours, the questions that moved today numbered and ringed. The moved
questions sit beside it on hairlines, "Today" in the subject's colour instead of a filled tag.
Rejected: a pale grey tray, which sets the section apart again for no reason the reader needs.
The connections page and a question's own header keep their dark bands for now.

## 42. Our stories as an index on the first screen (8 Dec 2026)

With What's new opening the page (#40), the first screen was bare: a long headline, a blank space
beside it, and our own stories reduced to one line. Bhuvanesh found it empty. Beside the newest item
there is now an index of every story today, each with its subject dot and its test's state, and a
link down to them. It fills the space with what only Pry has, and adds colour through the dots
without a tinted block. It replaces the one-line pointer. Rejected: the 72-hour strip of when items
came in, which is decoration rather than something to read and was taken off the home page before;
moving the story cards up, which brings back cards competing at the top.

## 43. The Margin design replaces Catalogue; dark mode added (8 Dec 2026)

Bhuvanesh dropped the Catalogue look (#24): too many tinted blocks and dark bands, too busy for a
paper you read. He chose "Margin II" on the design canvas: a newspaper's margin column beside the
reading, with some of the "Lines" direction (the questions drawn as chains) and asked for it to be
built. What changed, and why:

- **Type.** Newsreader (a serif with optical sizing) for reading and display, Instrument Sans for
  small labels only. One serif family reads well from 13px to the 120px name, and italic carries
  the display voice. Both are OFL fonts self-hosted from `public/fonts/` (copied from
  `@fontsource-variable/newsreader` and `@fontsource-variable/instrument-sans` 5.3.0; they are files,
  not code dependencies). Funnel and Spline Sans Mono are removed.
- **The margin grid.** At 1000px and wider a 200px margin holds what you glance at (the time a
  section takes, dates, facts, quotes beside the paragraph that cites them). One column on phones.
- **Colour.** Paper and ink; subjects as small hollow rings in an even OKLCH set, always with their
  name; coral only for what is new or needs acting on. "Still holds" is in ink. Tinted blocks and
  dark bands are gone (this also ends the dark bands kept in #41).
- **Dark mode**, following the reader's system setting. This reverses "light only" (#25): with the
  page now plain paper and ink, dark costs only a second set of tokens.
- **The home page.** A two-tier masthead with the issue's contents (1′ 10′ 20′ months); a cover
  sentence naming one thing from each speed; What's new opens with **Most carried** and **Only one
  source had it**, both straight from the source counts the pipeline already records; the questions
  are drawn as **chains** of linked questions, each link's reason written on it, instead of the ring
  (the ring stays on Connections and question pages, where there is room to read it). These replace
  the front with its story index (#42) and the moved-question list beside the ring (#41).
- **All the way down opens its first story larger**, with its case and test. This partly revisits
  #40: the page still opens with What's new and no story is ranked at the top of the page; this is
  only the issue's own order inside its own section.

Rejected: keeping Funnel Sans with a serif for quotes only (two voices fighting for the reading);
filled subject chips (loud, and the reason Catalogue felt busy); a single accent colour per subject
(eight competing accents); keeping the ring on the home page (unreadable at that size on a phone).

## 44. A logo: "Pry." with a coral full stop (8 Dec 2026)

Bhuvanesh asked for a logo and a favicon to finish the Margin design. The logo is the name as the
masthead sets it, Newsreader italic, with a coral full stop: a paper's full stop, in the colour the
site keeps for what is new. The small mark is the italic P with its stop, paper on an ink tile,
which stands out on both light and dark browser tabs and still reads at 16px. The masthead and
footer now carry the same stop. The social cards are redrawn in the same style.

The letters are outlines drawn from the site's own fonts by `web/scripts/draw-logo.py`
(fontTools, run with `uv`, only when the logo or name changes; not part of the build), because
sharp, which turns the art into PNGs, cannot read the site's woff2 fonts and would fall back to a
system font. Outlining OFL letters into artwork is allowed by the licence.

Rejected: a prime mark (P′) echoing 1′ 10′ 20′, which collided with the P's bowl; a coral margin
rule beside the P, which reads as a symbol rather than a name; the whole word as the favicon,
which is unreadable at 16px.

## 45. Fixes from the first review of the Margin design; a font budget (8 Dec 2026)

A fresh-eyes review (`reviews/0001-web-margin-design.md`) found one serious problem and several
smaller ones, all fixed:

- Text colours that failed contrast: the subject line on Tests (it used the light ring colour; now
  grey with a ring), "Under pressure" (back to #9a6500), and the grey cover words. Subject inks are
  for rings only, never text.
- **Most carried** counted sources differently from the "+N more" links under the same item, and
  the pipeline stops counting at 12. The count now stands alone, 12 shows as "12+", and the line
  under each item says only "and others".
- "New today" for a connection compared a UTC date with an India date; it now uses the edition's
  UTC day, because the pipeline dates connections in UTC. One connected group's rows stay together.
- Chains longer than four questions now turn onto the next row; link reasons wrap instead of
  shrinking below 13px. Small links got 44px targets. The pull quote shows even when a story has
  no body paragraphs. The phone home page reaches Tests and Research through the footer.
- The service worker saved the fonts where it never looked for them; it now saves them with the
  other fixed assets, so offline pages keep their type.
- Dead CSS and tokens left from Catalogue removed; DESIGN.md corrected.

**Font budget: 320 KB.** The three variable fonts are about 310 KB, against about 35 KB before.
Limiting Newsreader to the weights in use saves only 7%, because the optical-size axis is what
costs, and that axis is what makes one family right from 13px to 120px. They are fetched once,
cached for a year and kept by the service worker. Rejected: a static serif without optical sizes
(the display and the text would need separate files anyway); serving the italic only on demand
(it is on the first screen, in the name). The output tests fail if the fonts pass 320 KB.

`draw-logo.py` (#44) also needs `brotli`, to read the woff2 fonts; both are pinned in the
script's own header and used only when the logo is redrawn.

## 46. Piazzolla replaces Newsreader (8 Dec 2026)

The design review (in conversation, 8 Dec) found that Newsreader with Instrument Sans has become
one of the most common pairings on sites made this year, so it made Pry look like many others.
Bhuvanesh's own notes had already ruled out "Newsreader-style default serifs". A side-by-side trial
on the real pages (`design/v24/`, NOTES.md and `shots/5-` to `9-`) compared Newsreader with
Piazzolla, a typeface made for newspapers by Huerta Tipográfica under the SIL Open Font License.
Bhuvanesh chose Piazzolla.

- **Why:** it is far less common; its sturdier, newspaper texture holds up on phones; its italic
  is firmer, so quoted words read as quotes; and it is lighter. The two files, cut to Latin, are
  157 KB against Newsreader's 279 KB, so the font budget drops from 320 KB to 200 KB.
- **Like Newsreader,** it changes its shapes with size (optical sizes 8–30) and has variable weight,
  upright and italic, so one family still carries everything from 13px to the 120px marks.
- **Tuning:**
  - It is scaled to 94% in `@font-face`, because its letters are taller.
  - Headings are tracked in to about 40% of their old tightening, because it is wider. The name,
    the speed marks and big numbers keep their setting.
  - It sets the minute mark loose, so the new `TimeMark` component puts the ′ in its own span and
    `.prime` pulls it back to its digit.
- **The logo,** icons and social cards are redrawn from Piazzolla by `draw-logo.py`, with optical
  size 30 (its largest) for the name. The stop is pulled in to sit just past the y, as before.
- **The service worker's** cache version is bumped, so returning readers drop the old fonts.

Rejected: keeping Newsreader (elegant at headline sizes, but the default look the review set out to
leave); Source Serif 4 (just as common); a static serif without optical sizes (the display and the
text would need separate files).

## 48. Interface copy rewritten (8 Dec 2026)

(Numbered 48 because `feat/bylines` holds #47; renumber at merge if that branch does not land
first.)

The words Pry writes itself read like a product explaining its machinery: "Short items from the last
72 hours, each in a line, each linked to where it came from", "Only one of our sources had it",
"Most carried", "A sparse map is shown sparse". The owner's verdict was that nobody cares how it was
made; they want to know what is there, in a newspaper's voice. Every interface string was rewritten
to the rules at the top of [docs/copy.md](docs/copy.md): say what the reader gets, cut mechanism
talk, short and plain, no marketing voice, no triplets for rhythm, sentence case, en-IN spelling.
The deck lists every string, old and new.

Names that changed: All the way down → **Our stories** (a first-time reader cannot guess what it
holds); Most carried / Only one of our sources had it → **Widely reported** / **Easy to miss**;
Research nobody covered → **Research few have noticed** (truer: we only know the blogs we read);
Today, in three sittings → **Today in brief**; the tagline → **India and the world, read at the
source**. The social cards were redrawn with the new tagline.

Kept on purpose: the motto ("Sorted by how long you have."), the time marks, What's new, Worth the
time, Questions we follow, the test states (Still holds, Under pressure, Proved wrong) and "We are
wrong if". The one piece of mechanism kept is the AI disclosure ("drafted by one AI model and
checked by another") and "checked word for word": readers are owed both, so each is said once,
plainly.

Rejected: dropping section intros altogether (a first-time reader still needs one plain line);
keeping "All the way down" as a brand phrase (cryptic, against #26's plain-language rule);
"Overlooked research" (retired in #26); cuter names ("Everyone's talking about").

## 49. Margin, second pass: the v24 design on the site (8 Dec 2026)

The design review found the Margin design (#43) sound in its bones but unfinished: every section set
at the same pace, the margin mostly empty, italic used for everything, the test drawn four different
ways, sources and subjects in one grey line nobody read, papers that buried what they found, and a
question chain that showed links but not what had happened. The moves were tried on the real site's
output in `design/v24/` (see its NOTES.md and pictures) and judged on phone and desktop by the
owner, then brought to the site:

- **Pace.** Each speed has its own tempo: What's new a one-column ticker, Worth the time one column
  with room, Our stories one story to a row, large.
- **The margin keeps time.** Section marks pin in the margin while you read the section (sticky;
  the name joins once pinned, via scroll-state queries, which older browsers skip). Clock times,
  reading minutes, story numbers and the day of a question's latest entry sit in the margin.
- **Italic has two jobs:** other people's words, and the time marks and the name.
- **The test is one object** (`TestObject`), on every story, not only the first.
- **Sources** get a line of their own under the headline, the writer beside the publication when
  the source's name gives one (`sourceParts()`, until the pipeline's bylines land: a bracket counts
  as a writer only if it is on a written-out list. A guess from capital letters was tried and
  called "American Economic Association" a writer and missed "swyx").
  Kind-of-source marks stay only on `/new/`, which keys them.
- **Papers** lead with what they found; **the case** for and against is a facing pair.
- **Questions** are grouped by what has happened to them (Recently moved, with the latest entry;
  Still waiting). The home page's chain diagram and its code (`QuestionChains`,
  `questionChains()`) are retired: they drew links and said nothing about what had moved, and on a
  phone became a long ladder. The connections page keeps the map.
- **Read later** links to Readwise Reader's documented save address; where the browser has a share
  menu, a "Share" link opens it (Instapaper and others live there; Instapaper documents no save
  link, so none is guessed). **Follow by feed**: the home page ends with the feed's address and a
  Copy link; the footer's "RSS feed", which opened raw XML, leads there.
- **The phone bar**: a slim plain-paper bar once the masthead has gone (site.js).
- **Fixes**: "Show all" never hid anything (its rule used `.more-input ~ .river`, but the checkbox
  comes after the list; now `.wire:has(...)`, with a test); items under Widely reported or Easy to
  miss are no longer repeated below; curly quotes are set once where data enters (`typeset.ts`),
  only on fields named as prose: a first version curled every field but addresses, and that blanked
  the topic charts, whose drawings arrive as SVG text (a test now checks every drawn chart keeps its
  lines); the story page's gutter; "and N others".

Rejected: a frosted-glass bar (a stock trope, and text showed through); datelines before the
headline (pushed the news back; tried in v24 and dropped at the owner's call); the contents as
marks alone on phones (a puzzle); app logos for read-later (a share-bar look, and each needs its
maker's permission).

## 50. The landing, third pass: an index of the day, a timeline, and a little visuality (9 Dec 2026)

The owner asked whether What's new was shown well and set a world-class benchmark for the landing
(FT Weekend and The Economist for type discipline, NYT The Morning for an answer above the fold,
The Browser for one line per item, Monocle for air). The landing was redesigned on a design canvas
with today's real items, revised in comments, and taken live on the owner's word:

- **The index of the day** replaces the cover sentence and the four-column contents: the date, then
  a row per speed with its lead item, each set heavier the longer the speed takes, with a bar for
  its time. The day is answered before the first scroll.
- **Running heads** over each section, as in a magazine ("Pry No. 005 — What's new · 01 / 04").
- **What's new**: a three-day strip (one tick per item, coloured by subject, taller when more
  sources carried it); **Widely reported** with the lead's count set large and a dot per source;
  then **a timeline** grouped by part of the day, where a coral dot marks an item only one source
  has run. Easy to miss is retired as a column: its signal is that dot. The home page no longer
  repeats the full river; `/new/` has it, with filters. The Wire's home-only parts ("Show the
  other N", "continued", the end link) are removed with their styles and test.
- **Worth the time**: the first long read's opening words set large; the rest on **the shelf**, a
  bar for each read's time. A thank-you first line ("Many thanks to …") never leads
  (`isAcknowledgement()`; the pipeline picked one for issue 005).
- **Our stories**: after the open story, two to a row on wide screens, set smaller.
- **Questions**: the connections ring sits beside the list, recently moved questions circled. This
  brings back a picture of how questions connect, which #49 retired from the home page as a chain;
  the ring is the connections page's own drawing, small and without labels, not the chain.

Kept from #48: "Widely reported", not the canvas's "Most carried" ("carried" is trade jargon).
Rejected on the canvas: findings cards with large figures for the papers and a two-column shelf
(the owner called them odd and asked to revert); the first read's quote crossing the margin (it
collides with the pinned section marks); a drawn frame left on the canvas.
Not done here, for the pipeline: headlines run 100–130 characters, so few items fit on one line
(an 80-character limit when they are written would let "a line at a time" be literal), and the
same story can arrive as several items (Saxony-Anhalt twice, Nvidia six times); they should be
merged with their sources counted together.


## 51. Cloudflare Web Analytics' beacon is allowed (9 Dec 2026)

The owner asked that Cloudflare Web Analytics not be blocked. Cloudflare adds its beacon to every
page at the edge, and Pry's policy (`script-src 'self'`) was refusing it, so no visits were
counted. The Content-Security-Policy in `web/public/_headers` now allows exactly two outside
addresses: the beacon's files (`https://static.cloudflareinsights.com/beacon.min.js/`, a path, not
the whole host) in script-src, and `https://cloudflareinsights.com`, where it reports, in
connect-src. The beacon sets no cookies and keeps no personal data, which fits the rule to collect
as little as possible. The output test checks for exactly these two additions; anything else from
outside still fails the build.

Rejected: allowing the whole `static.cloudflareinsights.com` host (wider than the one script);
turning the beacon off in Cloudflare (the owner wants the counts).
