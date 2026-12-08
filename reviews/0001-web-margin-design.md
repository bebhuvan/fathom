# Review 0001: web/ — the Margin design, logo and icons (6933f8c..4537fe1)

Reviewed up to: 4537fe1
Reviewer model: Claude Opus 5.5 (claude-opus-5-5), fresh-eyes subagent
Gates: `pnpm verify` in web/ passed (exit 0). Prettier clean; `astro check` 0 errors, 0 warnings
(3 deprecation hints in schema.ts); 59/59 unit tests; build 65 pages; 213/213 output tests
(including the CSP test); `pnpm audit --prod`: no known vulnerabilities.

## In plain words
The new design is built cleanly and safely: every outside link is checked to be http(s), nothing
from the pipeline is inserted as raw HTML, the built pages have no inline styles or scripts, and
the logo script reproduces the committed logo files exactly. The main problems are readability and
honesty of small details. Several bits of text are now too pale to read comfortably (the subject
line on the Tests page, "Under pressure", and the grey "In a minute," words on the home page). On
a phone the home page no longer links to Tests at all. The same item says "and 9 more" in Most
carried but "+5 more" a few lines lower. Fonts are now about 300 KB on every page, nine times what
they were, and the offline copy of the fonts does not actually get used.

## Findings

### 1. [high] Subject line on the Tests page is set in the ring colours, now far too pale to read
- Where: `web/src/styles/site.css:2534` (`.trow .meta { color: var(--ci) }`), used by `web/src/pages/tests.astro:77`
- Failure: `--ci` used to be a dark subject ink (Economy was #0a7650, about 5.6:1). These commits
  made `--ci` the light ring colour (Economy #41a86d). The 13px line "Economy · EC… · No. 003" on
  every row of /tests/ is now 2.98:1 (Economy) to 3.39:1 (History) on white. WCAG AA needs 4.5:1.
- Rule: DESIGN.md "Colour" (subject colour is for the ring, the name is the signal); site.css's own
  comment "Labels and small text never go lighter than this [--mute]".
- Fix: set `.trow .meta` to `var(--mute)` and put a `<i class="ring">` before the subject name, as
  every other subject line now does.
- Resolution: Fixed in 08c9fc2: grey (--mute, 4.93:1) with a subject ring. Contrast now checked by an output test (review 0002 #1).

### 2. [medium] "Under pressure" text fails contrast in light mode
- Where: `web/src/styles/site.css:61` (`--warn: #a86a00`), applied as text by `.status-tag` (:1609),
  `.state`, `.story-state b`, `.wrong-if b`
- Failure: #a86a00 on white is 4.44:1, under the 4.5:1 AA minimum for 13–17px text. The previous
  value #9a6500 was 4.96:1, so this is a regression.
- Fix: go back to #9a6500 (or any amber at 4.5:1 or above).
- Resolution: Fixed in 08c9fc2: --warn back to #9a6500 (4.96:1); covered by the contrast test.

### 3. [medium] The cover's "In a minute, / In ten, / In twenty," are 2.7:1
- Where: `web/src/styles/site.css:712` (`.cover-line i { color: var(--soft) }`)
- Failure: #9b9da4 on white is 2.71:1. The text is 28–47px at weight 300, so the large-text minimum
  of 3:1 applies, and it still fails. These are words that carry meaning (which speed each headline
  belongs to), not decoration. Dark mode (3.75:1) passes.
- Fix: use `--mute` (#6e7079, 4.9:1) for these words, or a value of at least 3:1, and reword the
  `--soft` comment so it no longer allows "large italic".
- Resolution: Fixed in 08c9fc2: --mute. --soft later removed (review 0002 #3).

### 4. [medium] On a phone the home page has no link to Tests (and the header has no sections)
- Where: `web/src/components/SiteHeader.astro:78-86` and `web/src/styles/site.css:439`
- Failure: on the home page the section links (What's new, Questions, Tests, Research) live only in
  `.mast-util-extra`, and `.mast-util li:not(:last-child)` hides them below 800px. Past issues and
  About are hidden too. At 390px the header shows only the search icon (checked in a screenshot).
  `dist/index.html` has exactly one `href="/tests/"`, the hidden one, so the Tests page cannot be
  reached from the home page on a phone. The footer does not list Tests either.
- Fix: show the section links on phones (for example a wrapped row under the contents), or add
  Tests and Research to the footer's list.
- Resolution: Fixed in 08c9fc2: the footer links to all four sections on every page; an output test checks it.

### 5. [medium] The same item gives two different source counts on the home page
- Where: `web/src/components/Carried.astro:41` (`carriedWords.others(x.source_count - 1)`) against
  `web/src/components/Wire.astro:123` (`+{rel.length} more`)
- Failure: in today's data the Eisenkot item has `source_count` 10 but 5 `related_links`. Most
  carried says "The Conversation … and 9 more"; the same item in the list below says "+5 more", and
  only 5 others can be opened anywhere. The pipeline also caps a cluster at 12 members
  (`fathom/signals/stream.py:423`), so "12" can mean "12 or more".
- Rule: DESIGN.md honesty rules (numbers a reader sees must trace to what we can show).
- Fix: say "carried by 10 sources" (the number we have) without "and N more", or make "and N more"
  count only the links shown; pick one wording and use it in both places.
- Resolution: Fixed in 08c9fc2: the count stands alone, 12 shows as "12+", and the line says "and others" ("and one other" for two sources, review 0002 #4).

### 6. [medium] The service worker precaches the fonts into a cache it never reads them from
- Where: `web/public/sw.js:14-40` (install puts every PRECACHE url into `PAGES`) and
  `web/public/sw.js:70` (`/fonts/` requests are answered by `cacheFirst`, which looks only in `ASSETS`)
- Failure: on a first visit the page loads its fonts before the service worker controls it, so
  they never reach `ASSETS`. Offline later, the font request misses `ASSETS`, the network fetch
  fails, and the page falls back to Georgia/Arial, although the fonts sit unused in `PAGES`. The
  bug was there before; these commits changed the list, and DESIGN.md's claim that all three fonts
  are "saved by the service worker for offline reading" is not true in practice.
- Fix: put `/fonts/` (and `/site.js`) PRECACHE entries into `ASSETS` at install, or have
  `cacheFirst` fall back to `caches.match(request)`. Add an output test that reads the list.
- Resolution: Fixed in 08c9fc2: fonts are precached into ASSETS; an output test checks the built sw.js.

### 7. [medium] A chain of more than four questions draws a line to nowhere on wide screens
- Where: `web/src/styles/site.css` `@media (min-width: 800px)` `.chain` (4 columns) and `.stop-line`
- Failure: I rendered a 6-question chain with the built CSS at 1200px. The 4th question's line and
  its link reason ("link 4 to 5") run to the right edge with nothing there. Question 5 starts the
  next row with no line coming in, so the reader cannot see that 4 links to 5. `questionChains`
  does produce long runs: a group p-q-r-z-y-x gave one 6-station chain. Today's data has at most
  4, so it doesn't show yet.
- Fix: split a run into rows of four in `QuestionChains.astro` and carry the link over the break
  (for example a short "continues" line, or repeat the 4th question at the start of the next row),
  or let the row scroll horizontally.
- Resolution: Fixed in 08c9fc2, completed after review 0002 #2: a turn mark ends the row and the next row starts with a short line in the link's colour.

### 8. [medium] Every page now preloads about 302 KB of fonts (was about 34 KB)
- Where: `web/src/layouts/Page.astro:72-92`; `web/public/fonts/` (Newsreader normal 132,000 B,
  italic 146,872 B; Instrument Sans 30,092 B)
- Failure: all three are `rel=preload`, so every page, phones on mobile data included, fetches
  them before first paint whether or not italic is used. Previously the two preloaded files were
  17,440 + 17,740 B.
- Fix: instance Newsreader to the weight and optical-size ranges the CSS actually uses (fontTools
  is already used by `draw-logo.py`), and preload only the roman. Record a font budget in DESIGN.md.
- Resolution: Rejected, with a budget instead: DECISIONS.md #45. Limiting the weight axis saved 7%; the optical-size axis is the cost and the point. A 320 KB budget is enforced by an output test.

### 9. [low] Chain link reasons are 11.5px on wide screens
- Where: `web/src/styles/site.css:1514-1523` (`.stop-verb { font-size: 11.5px }` inside the 800px query)
- Failure: breaks "Nothing is set below 13px" (DESIGN.md, Type) and the stylesheet's own single type
  scale. These words ("shared mechanism", "policy spillover") are the reason for each link.
- Fix: use `var(--fs-meta)` and let the label wrap, or give the columns more room.
- Resolution: Fixed in 08c9fc2: 13px, wrapping upward.

### 10. [low] "New today" on chains compares a UTC date with an India date
- Where: `web/src/pages/index.astro:41` (`indiaDay(today.date)`), `web/src/data/map.ts` `isNew`
  and `web/src/components/QuestionChains.astro:17`, against `fathom/memory/connections.py:116`
  (`crossing_date` is `time.gmtime()`)
- Failure: if the pipeline runs between 18:30 and 24:00 UTC (00:00–05:30 IST), the connections it
  makes carry yesterday's UTC date. The issue's India day is today, so none of them is drawn in coral
  as new. The 00:30 UTC cron avoids this. A manual evening run does not.
- Fix: write `crossing_date` in India time in the pipeline, or compare like with like. Keep one
  `isNew` helper (it is written twice, in map.ts and in the component).
- Resolution: Fixed in 08c9fc2: editionDay() compares UTC days, as the pipeline dates connections; one helper, the chain carries its fresh set.

### 11. [low] questionChains: tests miss cycles, ordering and "new" coming only from an extra link
- Where: `web/tests/unit/map.test.ts:90-155`; `web/src/data/map.ts:179-249`
- Failure: the logic is correct on the cases I ran (triangle, five-arm star, branch, empty), and no
  question is lost. But the tests would still pass if the cycle walk, the newest-first ordering
  between non-new chains, or `isNew` from `others` broke. One behaviour is also surprising: a
  single connected group can come out as two rows that are sorted apart, with other chains between
  them. Example: h–a, h–b, h–c, then c–x (today), x–y gives rows [c,x,y] and [a,h,b], and the
  h–c link is listed under the second row.
- Fix: add tests for a cycle, for two old chains in date order, and for a today link that ends up
  in `others`. Keep the runs of one group next to each other when sorting.
- Resolution: Fixed in 08c9fc2: tests for a cycle, group order, the UTC day and an extra-only new link; the older-group order test followed review 0002 #5.

### 12. [low] A story's pull quote vanishes when the body has no paragraphs besides the claim
- Where: `web/src/pages/stories/[id].astro:75` and `:159`
- Failure: when `paras` is empty (the body is only the claim), `paras.map` renders nothing, so the
  pull quote, the first checked quote, is never shown. It is not in `loose` either, which only
  holds `sideQuotes`.
- Fix: when `paras.length === 0`, render the pull quote (or add it to `loose`).
- Resolution: Fixed in 08c9fc2; placement moved into src/data/quotes.ts with unit tests after review 0002 #1.

### 13. [low] Some links on their own line are under the 44px hit area
- Where: `.alone-list a` (`site.css`, "Standing alone, for now") and `.wire-end a`
- Failure: measured in the browser: at 1440px three of the standalone question links are 38px tall;
  the "All 26 of What's new…" link is 18px at both 390 and 1440px.
- Rule: DESIGN.md Layout: "Every control or link on its own line has a hit area at least 44px tall".
- Fix: `display: inline-flex; min-height: 44px; align-items: center` on both, as `.mast-util a` does.
- Resolution: Fixed in 08c9fc2: 44px min-height on the alone-list and wire-end links (measured 44–73px in review 0002). No automated test: the output tests cannot measure layout.

### 14. [low] DESIGN.md disagrees with the code in several places
- Where: `web/DESIGN.md`
- Failure:
  - "The page is at most 1440px wide", but `--max: 1280px` (`site.css:79`).
  - Kind of source: "a highlighter wash under quoted words", but `--w` is `transparent` for all
    kinds and `.wash` is used nowhere. There is no wash.
  - Coral is said to mark "a test under pressure", but under pressure uses `--warn` (amber); only
    "proved wrong" uses the coral-red `--bad`.
  - The words table says the reference reads "SC·003·07" (`readableReference()`), but the new
    story facts column prints the raw "Story AI00303" (`stories/[id].astro:108`).
  - `draw-logo.py` says its colours are "the site's tokens", but its `MUTE` is #6b6d75; the site's
    is #6e7079.
- Fix: correct whichever side is wrong in one change. Most likely: update the doc for 1280, drop
  the wash, say amber for under pressure, use `readableReference()` in the facts column, and use
  #6e7079 in the script.
- Resolution: Fixed in 08c9fc2/8ccde2d. The reference point was withdrawn by review 0002 (the middle dots are there); the readableReference() note was corrected after review 0002 #7.

### 15. [low] Dead CSS and tokens left from the old design
- Where: `web/src/styles/site.css`
- Failure: `.wash` (:345) and `.state-word` (:3073) match nothing in `src/` or `dist/`. The tokens
  `--dark`, `--on-dark`, `--slow` and `--faint` are defined in both modes but never read (`--faint`
  is a copy of `--mute`). `.dark-box` on the questions page is no longer dark.
- Rule: global standard: no dead code.
- Fix: delete them; rename `.dark-box` to say what it is.
- Resolution: Fixed in 08c9fc2; --soft removed after review 0002 #3.

### 16. [low] "Only one source had it" says more than the data knows; one new Python dependency is not recorded
- Where: `web/src/components/vocabulary.ts:237-238`; `web/scripts/draw-logo.py:3`
- Failure: `source_count` 1 means that no other source *we read* was clustered with the item. The
  heading claims nobody else had it. "Single reports worth knowing about" claims a selection,
  but `singleSource` just takes the newest three. Separately, `brotli==1.2.1` (needed to read
  woff2) is added in the script header, and DECISIONS #44 names only fontTools.
- Fix: "Only one of our sources had it" / "The newest reports only one source we read carried";
  add brotli's one-line reason to #44.
- Resolution: Fixed: note reworded in 08c9fc2, heading "Only one of our sources had it" after review 0002 #4; brotli recorded in DECISIONS #45.

## Checked and found sound
- No `set:html` other than JSON-LD, which escapes `<`. Every external `href` comes from a schema
  field that `webUrl` limits to http(s) (`src/data/schema.ts:10`).
- Built output: 0 `style=` attributes, 0 `<style>` elements, and the only `<script>` without a
  `src` is `application/ld+json`. The `_headers` CSP is unchanged and strict.
- `sw.js` PRECACHE: every listed file exists in `dist/`, and VERSION was bumped to v6 so the old
  caches are cleared.
- `uv run scripts/draw-logo.py` in a scratch copy reproduced `favicon.svg`, `logo.svg` and
  `logo-dark.svg` byte for byte.
- `mostCarried` / `singleSource`: correct for ties (newer first), empty input and n; the two lists
  cannot share an item. Heading order on home and story pages has no skipped levels. Focus
  outline and reduced motion are present. Subject ring colours in dark mode are all at least 5.4:1.
