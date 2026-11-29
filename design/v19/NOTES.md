
## Day book — the register

`daybook.html` · https://claude.ai/artifact/DyixB3Vioxq7YWdrwmyes6

The loom and the tray both broke at volume, so this take is built around one rule: volume costs rows, never layout.
- **Notices first.** What changed the record (accessioned, conditions set or strained, withdrawn) stays small even on a 400-update day, so it sits above everything.
- **One line per thread.** 365 updates fold into 59 lines. Each line shows the class tab, the latest update, a 24-hour strip of when it moved (tall ticks for accessions and condition changes) and the count. A click unfolds it in place, with the quotes in their provenance washes.
- **The day's shape is the filter.** The hour chart (stacked by class) takes a drag to narrow everything to a time window; "since my last visit" is one click. The class bars hide or show classes.
- **Every update**, one switch away: a flat register, newest first, with sticky hour headers.
- Busiest / latest / by class ordering, kind toggles, search; 30 threads shown, then "show the other N".
- Rare items and opening lines live in a right rail (below the register on phones).

Real: the four objects, figures, conditions, quotes, rare items, opening lines, the withdrawn story and the method counts. Illustrative: the other 55 threads and their updates (lines describe the kind of item only, never a claim or figure), every time of day, earlier days.
Checked: desktop, phone (390) and dark by screenshot. Not built: navigating to earlier days.

Second cut (polish): one 8px spacing scale and five type sizes; each part is a titled section (On the record today,
The shape of the day, The register) with room around it; conditions, updates, rare items and opening lines are real
lists with generous rows; the four objects are full cards. Each thread's strip now has two lanes, record events as
squares above and the evidence barcode below, so they no longer collide. Opened threads list their updates with the
quotes set as block quotes. First cut archived in ../archive/2026-11-29/v19/.

Third cut: the whole page sits on one grid (main column plus a 300px rail), so section titles, notes, the class bars,
the withdrawn note and the rail all line up down the page. The kind toggles and the counts share one quiet line;
condition status sits beside its code so the list scans; the theme switch is a small round icon; phone totals sit
in a three-column grid. Second cut archived as ../archive/2026-11-29/v19/daybook-v2.html.

Fourth cut (beauty): the head now carries a day clock, the day's 374 updates as 24 hour-wedges round a dial, each a
stack of class fields with area-true radii (a wedge twice as big holds twice as many). Clicking a wedge narrows the
register to that hour; it dims with the hour filter. Sections are numbered 01–03. Third cut archived as
../archive/2026-11-29/v19/daybook-v3.html.

Fifth cut (from Bhuvanesh's comments on the page; fourth cut archived as ../archive/2026-11-29/v19/daybook-v4.html):
- **01 On the record**: the solid colour blocks are now the home page's specimen cards (tab, light figure with a
  caption, our headline, one verbatim quote fragment, sources and a Holding mark), followed by the home page's inked
  wires board: 8 wires · 4 strained · 0 tripped; strained first (illustrative, labelled once) with what moved them;
  today's four set today, with a gauge only for poverty (47.5 → 27.1 → 2.6); the withdrawn satire told inside it.
- **02 Where it moved** replaces the hour bars and class bars: one band per class, a block per thread sized by its
  share (names on the wide ones), amber top for strained, ink corner for today's objects. A block opens and scrolls
  to its thread; a class label filters. The hour window moved onto the day clock: tap an hour or drag round it.
- **03 The register** is full width and one chart: every row's strip spans the same 24-hour scale (sticky scale
  header, faint 06/12/18 lines), squares above for record events, ticks below for evidence, count at the strip's end.
  A thin class spine replaces the code box (dotted for illustrative threads, said once at the top). Line two is the
  object's headline and quote for the real four, the strongest item for the rest. An opened row is a soft panel
  with a vertical log.
- **04 Rare items** as specimen cards with coverage dials; **05 Opening lines** as pull quotes; the method is a
  colophon chain, 58 → 488 → 359 → 5 → 4, plus 1 withdrawn.

## Atlas — hive

`atlas-hive.html` · published https://claude.ai/artifact/NUt1q5LmGE65S5NrpV2dcC

Developed from the v18 hive (take B of `../v18/atlas-explore.html`) into the full atlas page.

- **Hive as the hero.** Five class axes; every thread has one fixed place (its axis, at the month we began following it). Rings mark each January (with the year) and July; the rim is today. Today's threads carry an ink square and a label.
- **Time scrubber + play.** A monthly bar chart of new threads (stacked by class) sits over a range slider. Drag back and the hive shows only the threads and connections that existed then; play replays the collection growing outward.
- **Pick a thread.** Its curves are redrawn in ink on top; the card shows objects, first followed, last moved, connections, and the connections grouped by kind (one drives the other, shared actor, shared figure, pulls the other way, same primary source) with a four-step strength mark and, where written, the reason sentence. Clicking a connection walks to it; a trail of up to eight stops, with Back.
- **Pick an axis.** The class's threads, sortable by most connected, newest, most active.
- **Search** in the resting card; today's four threads and the five axes as shortcuts; a key.
- **Companions:** a 5×5 "where the classes meet" matrix (square size = connections; pick a square for its six strongest pairs) and every thread as a plain list in `<details>`, so the page works without the drawing.
- **Now / Stress test.** Now = 107 threads, ~230 connections over 17 months. Stress test = ~400 threads, ~970 connections, as if we had collected for three years (extra threads named "place: topic"). Edge opacity drops automatically when the collection is dense.
- **Phone:** the hive redraws at a smaller square geometry with fewer labels and bigger tap targets; card stacks below; no sideways scroll.

Real: the four threads in today's drawer and their accession numbers. Illustrative and seeded: every other thread, count, date and connection; the stress test is a device, not a forecast. A dozen reason sentences are hand-written examples.

### Polish pass (version 2, same URL)

- **Curves are the piece.** Classic hive cubics: handles stay at each end's radius and turn 38% toward the other axis, so every curve sweeps around the centre in one family of shapes. Within a class they loop clockwise, wider the further apart. Weight by strength (hairline for 1, about 2px for 4), opacity by strength too, drawn weakest first so strong curves sit on top; dense collections lower the opacity automatically.
- **Cross-class curves run from one class ink to the other** (a two-stop gradient per curve along its own line), so the colour says where it goes; within a class, its own ink.
- **Nodes:** class field with a fine ink ring and a 1.5px paper halo where curves pass under. Today's threads get an outer ink ring and dot (replacing the square). The picked thread gets a dashed ring, an ink label plate, and its curves redrawn on top at full strength with a stroke-draw reveal (off under reduced motion). Everything else fades with a 0.35s opacity transition.
- **Engraved rules:** hairline January rings with the year set in the empty sector at the bottom, dotted July rings, an ink rule for today; 1px axes with year ticks; class tabs with the full class name beside them.
- **Scrubber:** class fields (not inks), a 1px track with a round paper thumb, round play button.
- **Card and lists:** 4/8px spacing, 32px tab rows, an underline search field, strength as rising bars, tighter type. **Matrix:** hairline grid, off-diagonal squares split into the two class fields, counts at top-left, class marks as thin bars. Axis lists now count links as of the scrubbed month.

Checked (v2, at least three rounds): 1440 resting/picked (now and stress test)/axis scrubbed back to Apr 2025/full page; 390 picked (stress test) and dark full page; 1440 dark resting and picked. Earlier v1 checks: 1440 (resting, picked, axis, scrubbed back, stress test), 390 (resting, picked), and dark (stress test). Known limits: on phone, node taps are small at stress-test density (search and the list are the reliable routes); the nodes are not keyboard-focusable on purpose (400 tab stops), keyboard users go through search, the axis buttons and the list; labels avoid each other but can still sit over curves.

## Dossier — case file

`casefile.html` · published https://claude.ai/artifact/U24qYokHum8YAkA9VETzxG (version 2, polish pass; version 1 is backed up in `../archive/2026-11-29/v19/`)

Polish pass: same structure as version 1, rebuilt to a finished standard.

**System**
- **Spacing:** one scale in 4px steps (`--s1` to `--s10`: 4 to 128px). Sheets are 128px apart (96px on phones), and the paper has 64px padding.
- **Type:** a short scale.
  - 104px title, 64 and 40px figures and headings, 28px for our position, 20/17/15px text, 12/11px mono labels
  - figures in light numerals with small units on the baseline, and the currency sign raised (`.num`, `.u`, `.pre`)
- **Grid:** a 200px margin column for labels and sheet numbers; the reading column stays clean.
- **Desk and paper:** the file is a white sheet on a cool grey desk (never beige). In dark mode, a lifted panel on near-black.

**Components**
- **Index tabs:**
  - hang off the right edge with rounded outer corners, tinted in steps
  - the active tab turns paper-coloured, joins the sheet and carries an apricot spine
  - on phones they become folder tabs hanging from the top edge, scrolling sideways and following your place
- **Seal:** a quiet double-rule "Condition: Holding" block in place of the rotated rubber stamp.
- **Tripwire panel:** the one inked block on the page.
  - a large heading and a readout (2 set, 0 tripped)
  - wire 01: a real chart (47.5 → 27.1 → 2.6%), a dashed "trips above 2.6%" threshold and a ring for the next estimate
  - wire 02: a two-row "today → trips when" dial (dollar sales → stop; the rupee kept falling → steadies)
  - each wire has a Now / Trips if / Watch list
  - the condition as published, at the foot
- **Exhibits:** set as museum wall labels.
  - a numeral, then the quote in its wash, then a hairline
  - source, kind and region, linked title and date, and accession number
  - a "Rows" mode for scanning
  - earlier objects collapse into one dated list under "Earlier in the file"
- **Change of mind:** an amber field headed "We changed the claim before it ran". The struck draft on the old track, a drawn jog to the published wording, and the challenger's objection underneath.
- **Proper lists throughout:** month folds, conditions (with a March to November span), contributors by kind (count, names, exhibit bars) and See also.

**Phone (390):**
- the stat grid becomes a 2×2 ruled tally, and the figures become a list (numeral left, sentence right)
- the filters scroll sideways
- the tripwire panel and the change-of-mind block bleed to the paper edge
- charts are drawn at their real pixel width, so labels stay readable

**Print:**
- the tripwire panel turns light
- folds open, and link URLs are spelled out
- 19 A4 pages in a headless Chromium PDF

**Checked:** screenshots at 1440, 390 and dark (desktop and phone), with three critique-and-fix rounds. Fixes included:
- tally numerals collapsing under a stray rule
- gauge labels colliding
- a class clash that made a change-of-mind marker huge
- the repetitive "earlier object" rows
- tabs too loud in dark mode
- crowded phone filters, condition rows and masthead
- print overlap

**Real vs illustrative:** unchanged from version 1. Real: every quote, the figures, the claim, its draft and the challenger's objection, and the tripwires. Illustrative and labelled: the file number and date, all history before 28 Nov, the earlier conditions, the counts and the cross-references.

**Limits:**
- Print was checked only as a PDF.
- Funnel Display may not have true tabular figures, so columns of numbers are aligned by layout.
- The phone tab strip needs a sideways swipe to reach "See also".

## Object page

`object.html` · https://claude.ai/artifact/9PFh7QaFn9NYzUTAr5hmi9

One accessioned piece, IN·001·01 "India’s ascent strains its central bank", set as a sibling of the case file:
the same desk, paper, index tabs, margin column, 4px spacing scale and short type scale. Seven sheets:
1. **Object.** Title, seal, tally, then the reading. Our roman claim and mechanism carry numbered reference
   pills; pointing at one lights its source note in the right-hand column and dims the rest, and pointing at a
   note lights its pills. "Today" and "History" are labelled lists. On phones the notes follow the text.
2. **Plates.** p1 extreme poverty (columns at their years, so the gaps are to scale) and p2 the growth
   projections the RBI quoted, both drawn at their real width so labels never shrink; then an "in figures"
   ledger with each number's quote accession.
3. **Wall label.** The poverty line in large washed italic, with a museum label (kind, date, scope, where it is used).
4. **Condition report.** The inked block: the condition as published, a today → trips-when dial for both wires,
   the latest reading, what we watch.
5. **How it was made.** The struck first draft, the jog to the published claim, the challenger’s objection with
   live references; then Drawer 001’s pipeline (58 feeds → 4 objects).
6. **Sources.** A dated timeline of the evidence up to accession, then sources by kind with quote counts.
7. **Where it sits.** Thread (case file), atlas connections, day book, and the drawer’s four objects.
Print: tabs dropped, light colours forced, link addresses spelled out (10 A4 pages as PDF).

Real (Edition 001, injected from `../v14/edition.js` at build): title, claim, mechanism, today/history lines, first
draft, challenger, condition and watch, every quote verbatim with source, date, kind and link, every plotted figure,
method counts. Proposed: accession numbers. Illustrative and marked: the thread’s start date and the connected threads.
Source with a `%%DATA%%` placeholder: `object.template.html`.
Checked: 1440 and 390, light and dark, three rounds; print to PDF. Not checked: real printer; touch behaviour of the
reference pills on a real phone (they jump to the note).

## Home page

`home.html` (built from `home.template.html` plus the day book's data block, so the day clock matches the day book exactly).

The front door is "Drawer 001 opened", on the same desk, paper, index tabs and margin column as the object page and the case file. It has no feed and no hero image.

1. **Today.** Who we are in one display sentence, with "primary record" and "independent writers" in their washes. The glyph key, then today's sentence: four clauses, each underlined in its class field and carrying its accession number, each linking to its card.
2. **The drawer.** Four specimen cards on white:
   - the class tab on top
   - the figure in light numerals, with what it measures
   - our headline, one verbatim quote fragment in its wash, then the source count with its glyphs, and "Read the object".
3. **Wires.** The one inked block, with a readout: 8 wires, 4 strained, 0 tripped. The strained wires come first as compact lamps (illustrative); then today's four with their latest reading and what we watch. A gauge appears only where real readings exist (poverty: 47.5%, 27.1%, 2.6%).
4. **Other rooms.** Live miniatures, each linking to its published page:
   - the day clock, linking to the day book
   - a small hive with two-colour curves, linking to the atlas
   - a case file with its index tabs and seal, linking to the case file
   - the poverty plate, linking to the object page
5. **Rare items.** Specimen cards, each with a coverage dial (real overlap scores).
6. **Opening lines.** Set as pull quotes.
7. **Colophon.** 58 feeds read, 488 items in, 359 kept, 5 drafted, 4 accessioned. The withdrawn Nvidia satire is struck through, with the honest account of how it slipped through.

**Real:** everything from Edition 001: the sentence, the figures, the quote fragments (checked as verbatim substrings), the wires, latest readings and what we watch, the rare items, the opening lines, the withdrawn story and the method counts.

**Illustrative, and marked:** the four strained wires, the day clock's hours and the small hive.

Only IN·001·01 has an object page, so the other three cards link nowhere yet.

**Checked:** 1440 and 390, light and dark, over three rounds of fixes.
