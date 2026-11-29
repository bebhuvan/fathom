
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

Checked: headless Chromium at 1440 (resting, picked, axis, scrubbed back, stress test), 390 (resting, picked), and dark (stress test). Known limits: on phone, node taps are small at stress-test density (search and the list are the reliable routes); the nodes are not keyboard-focusable on purpose (400 tab stops), keyboard users go through search, the axis buttons and the list; labels avoid each other but can still sit over curves.

## Dossier — case file

`casefile.html` · published https://claude.ai/artifact/U24qYokHum8YAkA9VETzxG

Developed from v18's take B into the real dossier for a thread that keeps growing.

- **Binder** down the right edge (a sticky strip on phones) follows your place, and each tab carries a count.
- **Cover**:
  - class chip, file number, opening date and a rotated "Holding" stamp, with a tally underneath
  - our current position in two sentences
  - four key figures, each citing its exhibit
  - the two **tripwires**, each with a small gauge drawn only from real readings (poverty 47.5% → 27.1% → 2.6% with a "trips if higher" line; the ~$192bn of dollar sales with a "trips if it steadies" box), what we watch, and their state
  - monthly intake stacked by kind of source
- **Exhibits**:
  - provenance filter chips with counts, Full or Rows density
  - grouped by the object that used them and folded: today's object, then items held on file, then earlier objects
  - earlier exhibits show only their kind and date, never invented words
- **File log**, newest first:
  - one fold per month, with a summary line and ticks for the kinds of event; this month is open, and "Open every month" opens the rest
  - a change of mind steps off the rail: the old wording on the left, struck through; the new wording on the right; the objection underneath
  - the real case is shown: the draft of IN·001·01 against the published claim, with the challenger's objection
- **Condition reports** as a table: state, condition, a span showing when it was in force, and when it was last checked.
- **Contributors** in five columns by kind (■ ▲ ◆ ● ○), with how many exhibits each supplied and a mix bar.
- **See also**: cross-references with the reason and how many times the two files crossed.
- **Print**: drops the binder and controls, opens every fold, spells out link URLs and starts each sheet on a new page.

**Real:** every quote, verbatim, with its source, date and link; the four figures; our claim, its draft and the challenger's objection; the condition and what it watches.

**Real quotes, illustrative filing:** three items from edition 001 are shown "held on file": the RBI primary-dealers speech, The Core on the e-rupee, and Data For India.

**Illustrative (labelled):**
- the file number and opening date
- every exhibit and log entry before 28 Nov (seeded)
- the strained and retired conditions
- the monthly counts
- the cross-references and their reasons

**Known limits:**
- On phones, the change-of-mind jog is only a small step, because the before-and-after boxes stack there.
- Printing was checked once through headless Chromium (14 pages, A4), not on a real printer.
- Exhibit numbers are counted from the illustrative history, so they will change with real data.
