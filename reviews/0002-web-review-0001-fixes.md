# Review 0002: web/ — fixes for review 0001 (68fec63..8ccde2d)

Reviewed up to: 8ccde2d
Reviewer model: Claude Opus 5.5 (claude-opus-5-5), fresh-eyes subagent
Gates: `pnpm verify` in web/ passed (exit 0). Prettier clean; `astro check` 0 errors, 0 warnings
(3 deprecation hints in schema.ts); 64/64 unit tests; build 65 pages; 214/214 output tests
(including the new font budget test); `pnpm audit --prod`: no known vulnerabilities.

## In plain words
The fixes are real. I checked each one in the code and in the built site: the pale text now
passes contrast, Tests and Research are linked from the footer on a phone, offline fonts are
saved where the service worker looks for them, "new" links use the same day as the pipeline,
and small links have 44px targets. Nothing here should stop the site going out today. Two things
are weaker than DECISIONS #45 says. A chain longer than four questions now ends its row with a tiny
7px arrow, and the next row starts with no line coming in, so the link between rows is easy to
miss. And most of the fixes came without the test that would catch the bug coming back. The global
standard asks for one with every bug fix.

## Review 0001, finding by finding

| # | Finding | Status | Evidence |
|---|---|---|---|
| 1 | Tests subject line too pale | Fixed | `dist/_astro/Page.*.css`: `.trow .meta{color:var(--mute)}` (4.93:1); each row in `dist/tests/index.html` starts with `<i class="ring">` |
| 2 | "Under pressure" amber 4.44:1 | Fixed | `--warn:#9a6500` = 4.96:1 on white; dark `#e2ac5e` = 9.33:1 |
| 3 | Grey cover words 2.7:1 | Fixed (comment not reworded, see new 3) | `.cover-line i{color:var(--mute)}`, 4.93:1 light, 6.46:1 dark |
| 4 | No Tests link on a phone | Fixed | At 390px the footer's `/tests/` and `/research/` links are visible, 44px tall (measured in the browser) |
| 5 | Two source counts for one item | Fixed | Most carried shows "10 sources … The Conversation … and others"; `carriedCount` gives "12+" at the pipeline's cap of 12 (`fathom/signals/stream.py:423-489`); unit test added |
| 6 | Fonts precached into a cache never read | Fixed (no test, see new 1) | `sw.js:40` puts `/fonts/` into ASSETS, which `cacheFirst` reads. The body is read only once: the HTML is read from `clone()`, a font response is `put` unread. Other precache entries still go through `stamp()`, so offline pages keep their saved-at date. VERSION is now v7, so old caches are cleared |
| 7 | Chains > 4 run off the row | Partly fixed | See new 2 |
| 8 | 302 KB of fonts preloaded | Rejected in writing | DECISIONS #45 sets a 320 KB budget with reasons; output test enforces it (fonts are 308,964 B now). All three files are still preloaded. I did not check the "only 7%" saving figure |
| 9 | Link reasons 11.5px | Fixed | `.stop-verb` now `--fs-meta` (13px), wraps; all current reasons fit on one line at 820px and 1440px (measured) |
| 10 | "New today" UTC vs India day | Fixed | `editionDay()` turns `generated_at` (e.g. `2026-12-08T05:51:14Z`) into its UTC day; pipeline `crossing_date` is `time.gmtime()` (`fathom/memory/connections.py:116`). One helper only; unit test with a 20:00 UTC edition |
| 11 | questionChains tests thin | Mostly fixed | Tests added for a cycle, grouping, UTC day and a new link only in "others". Order between two older groups is still untested (new 5) |
| 12 | Pull quote lost when no paragraphs | Fixed (no test) | `stories/[id].astro:163` renders `<PullQuote>` when `paras.length === 0`; every built story page has exactly one `class="mg pull"` |
| 13 | Links under 44px | Fixed | Measured: "All 26 of What's new" 44px; "Standing alone" links 51–73px at 1440, 73px at 390 |
| 14 | DESIGN.md disagrees with code | Fixed, one point withdrawn | 1280px, no wash, amber for under pressure and `draw-logo.py` #6e7079 are all corrected. Review 0001 said the reference printed as "AI00303". That was wrong: the page prints "Story AI·003·03" with U+00B7 middle dots, which reads correctly. See new 7 for the doc's function name |
| 15 | Dead CSS and tokens | Fixed, one new dead token | `.wash`, `.state-word`, `--dark`, `--on-dark`, `--slow` and `--faint` are gone; `.dark-box` is now `.q-box`. `--soft` is now unused (new 3) |
| 16 | "Only one source had it" overclaims; brotli unrecorded | Partly fixed | The note now reads "Reported by just one of the sources we read". The heading still says "Only one source had it" (`vocabulary.ts:237`). brotli is recorded in #45 |

## Findings

### 1. [medium] Most of the fixes have no test that would catch the bug coming back
- Where: `web/tests/output/output.test.ts`, `web/tests/unit/`
- Failure: if the fix were reverted, all of these would still pass `verify`:
  - `sw.js` putting fonts back into PAGES (0001 #6 asked for an output test that reads the list);
  - footer links to `/tests/` and `/research/` removed (0001 #4);
  - `--warn`, `--mute` or `.trow .meta` going pale again (0001 #1–3);
  - the pull quote vanishing on a body-less story (0001 #12);
  - `.alone-list a` / `.wire-end a` losing `min-height: 44px` (0001 #13).
  The added tests cover only #5, #10 and #11.
- Rule: global CLAUDE.md, Quality gates: "Every bug fix comes with the test that would have caught it."
- Fix: add output tests that (a) read `dist/sw.js` and check that `/fonts/` URLs go to ASSETS;
  (b) check that `dist/index.html`'s footer links to `/tests/` and `/research/`; (c) parse the text
  colour tokens from the built CSS and check each against `--paper` at 4.5:1 in both modes. Add
  a collection fixture with a story whose body is only the claim, and assert the pull quote renders.
- Resolution: Fixed: output tests for the service worker's font cache, footer section links, and text contrast in both modes (proved to fail on the old grey); unit tests for quote placement, including a story with no paragraphs. The 44px targets have no automated check.

### 2. [low] A chain longer than four questions still reads as two chains on wide screens
- Where: `web/src/styles/site.css:1484-1497` (`.stop:nth-child(4n) .stop-line`, `::after`)
- Failure: in a test copy of the home page (built CSS, a 7-question chain), at 1000px and 1440px:
  the 4th line stops 14px short and ends in a 7px chevron at the far right. The 5th question
  starts the next row with no line coming in. The only clue that row 2 continues row 1 is a
  hairline-sized mark at the opposite edge of the page. The chevron is also always ink, even when
  the link is new (coral). No chain in today's data is longer than four, so nothing shows this yet.
- Fix: give `.stop:nth-child(4n+1)` (when not the first) a short incoming stub from its left edge,
  in the same colour as the link that turned, so the eye can follow the line down. Or repeat the 4th
  question's ring, unlabelled, at the start of the next row. Colour the chevron with the line.
- Resolution: Fixed: the next row starts with a short incoming line, and the turn mark and that line are coral when the link is new.

### 3. [low] `--soft` is now unused, and its comment still allows "large italic"
- Where: `web/src/styles/site.css:40-41` and `:87`
- Failure: the cover words were its last use (0001 #3); `grep 'var(--soft)'` finds nothing in
  `src/` or the built CSS. The comment "For decoration and large italic only" invites someone to
  use a 2.71:1 grey for text again.
- Rule: global standard: no dead code. DECISIONS #45 says "Dead CSS and tokens … removed".
- Fix: delete `--soft` in both modes.
- Resolution: Fixed: --soft removed; the --pale comment now says decoration only.

### 4. [low] "Only one source had it" still claims more than the data knows; "and others" can mean one
- Where: `web/src/components/vocabulary.ts:237` (`one`), `:239` (`others`); `web/src/data/whatsnew.ts:110`
- Failure: the note under the heading was corrected, but the heading still says nobody else had
  the story, when it means no other source *we read*. Separately, `mostCarried` takes items with
  `source_count >= 2`, so an item with 2 sources reads "Ars Technica and others", with one other.
- Fix: heading "Only one of our sources had it"; for a count of 2, say "and one other".
- Resolution: Fixed: "Only one of our sources had it"; two sources read "and one other". Unit test added.

### 5. [low] The order of older chain groups is still untested
- Where: `web/src/data/map.ts:257` (`groups.sort`), `web/tests/unit/map.test.ts`
- Failure: I removed the `|| y.last.localeCompare(x.last)` tie-break in a scratch copy, and all 11
  map tests still passed. If that order broke, the home page could show a stale group above a
  recent one, and nothing would notice. 0001 #11 asked for "two old chains in date order".
- Fix: add a test with two groups, neither new, and assert the more recent one comes first.
- Resolution: Fixed: a test with two older groups, most recent first.

### 6. [low] Review 0001's Resolution lines were left blank
- Where: `reviews/0001-web-margin-design.md`
- Failure: the fresh-eyes process asks the builder to fix or reject each finding in writing under
  `Resolution`. DECISIONS #45 summarises the fixes, but #8 (fonts) was rejected rather than fixed,
  and there is no per-finding record of that. The next reviewer has to rebuild this table.
- Fix: fill in each Resolution line, pointing to 08c9fc2 or to DECISIONS #45 for #8.
- Resolution: Fixed: each finding in review 0001 now has its resolution.

### 7. [low] DESIGN.md names `readableReference()` for a reference the page prints without it
- Where: `web/DESIGN.md:42`; `web/src/components/vocabulary.ts:126`; `web/src/pages/stories/[id].astro:108`
- Failure: the words table says the reference reads "SC·003·07" and is made by
  `readableReference()`. That function turns the dots into hyphens ("SC-003-07") and is used only
  for the JSON-LD identifier. The page prints `accession_id` directly ("Story AI·003·03").
- Fix: in the table, say the page shows `accession_id` as is and `readableReference()` is only for
  structured data. Or drop it from the row.
- Resolution: Fixed: DESIGN.md says the page prints accession_id; readableReference() is for structured data.

## Checked and found sound
- `questionChains`: the new `fresh` set holds exactly the group's lines dated on the edition's UTC
  day. A run that is dropped (no links, no others) cannot hold one, so group and run `isNew`
  agree. Runs of one group stay next to each other (`groups.flatMap`), and ties keep the dots'
  order (stable sort). `editionDay` cannot throw: `generated_at` is checked by `Date.parse` in the
  schema. A bare `YYYY-MM-DD` gives the same day. Today's build: 4 groups, the three with
  2026-12-08 links first, 5 links marked "new".
- `PullQuote.astro` is the same markup as before, moved. Its `href` is a schema `webUrl`
  (http/https only).
- `.stop-verb` with `bottom: calc(100% + 2px)` sits centred over its line. A 3-line reason would
  still fit in the 64px row gap. The real labels (`LINK_KIND_LABELS`, at most "new · shared
  bottleneck") fit on one line at 820px.
- Contrast of every colour used as text: `--mute` 4.93:1 (4.57:1 on `--tray`), `--accent-ink`/`--bad`
  5.32:1, `--warn` 4.96:1 in light. In dark: `--mute` 6.46:1, `--accent-ink` 7.51:1, `--warn` 9.33:1.
  `--accent` (#eb4f3b, 3.68:1) is used only for underlines and for the decorative `.read-open`,
  `.pull-mark` and `.name-stop`, all `aria-hidden` or not text.
- Footer: the new section links appear on every page and are 44px tall at 390px.
- Font budget test: sums every `.woff2` in `dist/` (308,964 B against 327,680 B).
