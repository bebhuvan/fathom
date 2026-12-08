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

## 24. Three-speed pipeline restructuring, declarative source registry, and open-PDF journal expansion (7 Dec 2026)

Fathom's curation engine (`fathom/`) was restructured around the three-speed exploration taxonomy (`fast` / `slow_read` + `slow_research` / `deep`) while preserving 100% additive JSON compatibility with the Astro `web/` contract (`provenanceKind` strictly within `institution | research | analyst | writer | essayist`, `classCode` within `EC | GP | AI | EN | SC | HI | SO | VA`):
- **Declarative registry (`data/sources.json`, `schema_version=2`):** Replaced hardcoded Python lists and external `smallweb/data/blogs.json` runtime coupling in `fathom/ingest/cohort.py` with a single validated registry carrying `status` (`active|degraded|dormant|retired`), `ingest_kind`, `primary_speed`, `eligible_speeds`, `format_kind`, and `default_domain`, synced non-destructively into SQLite `sources`.
- **Source overhaul across existing 342 feeds:** Fixed moved URLs (`sw-highcapacity`, `csep-india`, `ember-energy`, `sub-fedguy`, `sub-thediff`, `sub-capitalmind`, `sub-semianalysis`, `bruegel`, `rhodiumgroup`, `aeon`, `icrier`, `wb-prwp` via World Bank OKR DSpace 7 JSON), switched `sci-advances`/`qje`/`restud` to OpenAlex OA, fixed `_extract_readable_article_html` to select the longest `<article>`/`<main>` block (`max_fetches=15`), deduplicated `sw-danluu`, marked 7 dormant blogs and 11 dead/empty stubs inactive without deleting DB rows, and recategorized mislabeled pedigrees/formats.
- **Speed 1 curated news + Speed 2B open-PDF journals & briefs:** Added 25 live-verified high-signal general & beat news feeds (`NEWS_WIRE`) gated exclusively to `fast`/`deep` on a 72-hour rolling window, and 29 live-verified, `%PDF-`-confirmed peer-reviewed OA journals, central-bank papers, think-tank reports, and CRS parliamentary briefs across all 7 domains + India.
- **arXiv & preprint gating:** Retained `arXiv`/`bioRxiv`/`medRxiv` (`format_kind="preprint"`) but excluded unconverged preprints from Speed 1 and solo Soundings, and required `OPEN_FULL_PDF` + `information_gain >= 1.85` (capped at `<= 2` per edition) in Speed 2B (`unheard`).
- **Tooling & docs consolidation:** Added `fathom sources validate|audit|sync-db|probe`, wrote `docs/source-rubric.md`, updated `FOUNDATION.md`, `docs/pipeline-and-models.md`, `docs/ui-data-contracts.md`, and `README.md`, and removed 7 obsolete scratch/historical docs to avoid documentation sprawl.

## 25. Canonical Editor-in-Chief persona (`fathom/desk/editor_persona.py`) & curated think-tank / slow-essay expansion (7 Dec 2026)

- **Unified Editor-in-Chief persona & pre-composition slate selection:** Replaced scattered inline MiniMax prompts with [fathom/desk/editor_persona.py](file:///home/bebhuvan/Documents/fathom/fathom/desk/editor_persona.py) (`FATHOM_EDITORIAL_CHARTER` + per-speed `SPEED_SELECTION_BRIEFS`), unifying Stage-1 scoring (`decisions.py`) and pre-composition slate curation across Speed 1 (`stream.py`), Speed 2A (`opening_lines`), Speed 2B (`unheard`), Speed 3 (`soundings_packets`), and final `READY` Soundings lead ranking (`edition_builder.py`). Candidate pools for `unheard` (`24`), `opening_lines` (`16`), `soundings_packets` (`max_packets + 6`), and `stream` (`<= 44`) were widened so MiniMax selects from ~2x candidates before drafting begins, with strict ID allowlisting, safety floors, and offline deterministic fallback.
- **22 live-verified think tanks & eclectic slow resources:** Added Brookings (`brookings-articles` via `wp_json`), PIIE OA (`oa-piie`), Carnegie Endowment OA (`oa-carnegie`), CSIS OA (`oa-csis`), Pew Research Center (`pew-research`), Vidhi Centre for Legal Policy (`vidhi-india`), plus eclectic independent thinkers across energy/infra, safety/protocols, statistics, philosophy, history, and culture (`sub-andymasley`, `sub-blundercheck`, `lesswrong-curated` via curated-only `?view=curated-rss`, `dynomight`, `statmodeling`, `psyche`, `publicbooks`, `thepointmag`, `transformer-ai`, `sub-maximumprogress`, `mattlakeman`, `freaktakes`, `robinsloan`, `interconnected`, `overcomingbias`, `slowboring`).
- **Strictly merit-first ranking & regional tags as passive metadata:** Removed all legacy `india` and cross-region numeric score bonuses (`+0.08`..`+0.65`) from `packets.py` and `stream.py`, keeping `region_lens` (`india`, `china-asia`, `us-eu`, `global`) solely as a passive category filter tag, and tightened `FATHOM_EDITORIAL_CHARTER` in `editor_persona.py` to ban padding regions or domains for artificial representativeness. Also added `nyt-world`, `nyt-tech`, `nyt-science`, `wsj-world`, and `wsj-markets` (`hard_paywall`, `eligible_speeds: ["fast"]`) as Speed-1 headline pointers alongside `ft-international` and `economist-*` (skipping `nyt-business` advice noise and `bloomberg-markets` paywall-chrome stubs).




