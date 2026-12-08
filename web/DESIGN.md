# Design reference

The visual grammar of the public site, in words. The look is the approved **Catalogue** design
(canvas generators and renders in `../design/v22/` and `../design/v23/preview/`; DECISIONS.md #24).
Those files are the spec for layout, type, colour and content; the site rebuilds them as its own
components and one stylesheet, `src/styles/site.css`. The words come from
[`../docs/plain-language.md`](../docs/plain-language.md). If this file and the code disagree, one of
them is a bug: fix it in the same change.

## The idea

Pry shows what the primary record and the best independent writers said, **sorted by how long
you have**. The home page has three speeds, each with its own heading rule:

| Speed            | Time           | What it holds                                                   | Rule                    |
| ---------------- | -------------- | --------------------------------------------------------------- | ----------------------- |
| What's new       | A minute       | Short items from the last 72 hours, each linked to its source   | thin grey (`sh-fast`)   |
| Worth the time   | Ten minutes    | Long reads and research nobody covered, linked to the original  | medium (`sh-slow`)      |
| All the way down | Twenty minutes | Pry's own stories, each with the test that would prove it wrong | heavy black (`sh-deep`) |

Only Pry's own stories have pages here. Everything else links out.

## Words

Every word a reader sees lives in `src/components/vocabulary.ts`. Use it; never type a label into a
page. The retired museum words (drawer, object, accession, tripwire, holding, strained, tripped,
colophon, thread …) fail a test (`tests/output/output.test.ts`) if they reappear in our labels.

| Reader sees                                 | Code name                                     | Meaning                                                |
| ------------------------------------------- | --------------------------------------------- | ------------------------------------------------------ |
| Issue, "No. 003"; Past issues               | `Edition`, `issueName()`                      | One day's reading (addresses keep `/editions/`)        |
| Story                                       | `Story`                                       | One claim, its sources, their words and its test       |
| The test; "We are wrong if …"               | pipeline: tripwire; `afterWrongIf()`          | The event or reading that would prove a story wrong    |
| Still holds / Under pressure / Proved wrong | `testStates`, `StatusIcon`                    | The test's state: check, exclamation, cross            |
| Questions we follow                         | `Question` (pipeline: thread)                 | A question followed for months, entry by entry         |
| Topic                                       | `Topic` (pipeline: field guide)               | A group of related questions, with its long view       |
| What's new                                  | `edition.log` (pipeline: stream)              | Short items as they come in, one line each             |
| Research nobody covered                     | `edition.research` (pipeline: unheard)        | Papers no blog or newsletter we read has written about |
| Long reads                                  | `edition.longReads` (pipeline: opening_lines) | Long pieces, introduced by the writer's own words      |
| Connections                                 | `connectionsMap` (`src/data/map.ts`)          | Every question on one ring, lines for proven links     |
| Reference SC·003·07                         | `accession_id`, `readableReference()`         | Subject · issue · story; permanent, for citing         |

## Colour

Colour has three jobs, told apart by form. Never beige.

| Job            | Form                                                      | Classes                                        |
| -------------- | --------------------------------------------------------- | ---------------------------------------------- |
| Subject        | Flat colour: folder tabs, heroes, read cards, chips, dots | `c-ec` … `c-va` set `--c` (tint), `--ci` (ink) |
| Kind of source | A highlighter wash under quoted words, and a mark         | `p-inst`, `p-res`, `p-ind` set `--w`, `--wi`   |
| Test state     | The status icon and its word                              | `s-ok`, `s-warn`, `s-bad` set `--s`            |

| Code | Reader name | Tint     |
| ---- | ----------- | -------- |
| EC   | Economy     | mint     |
| GP   | Geopolitics | lime     |
| AI   | AI          | lilac    |
| EN   | Energy      | sky blue |
| SC   | Science     | teal     |
| HI   | History     | apricot  |
| SO   | Society     | coral    |
| VA   | Other       | slate    |

Marks for kinds of source: ■ institution (blue wash) · ▲ research (gold) · ◆ analyst · ● writer
· ○ essayist (the last three share the pink wash).

Colour is never the only signal: a subject always shows its name, a source its mark and kind, a test
its icon and word. Small subject-coloured text sitting on its own tint uses the ink darkened with 28%
black, because the plain inks miss 4.5:1 on some tints (DECISIONS.md #29). Light only (#25).

## Type

| Role           | Family                           | Use                                         |
| -------------- | -------------------------------- | ------------------------------------------- |
| Display        | Funnel Display                   | Headlines, section titles, big numbers      |
| Reading        | Funnel Sans, plain               | Our words                                   |
| Writers' words | Funnel Sans, _italic_, on a wash | Every quotation, always word for word       |
| Data           | Spline Sans Mono                 | References, times and counts in tables only |

One scale, as custom properties in `site.css`: 13 (labels, meta) · 14 · 16 (reading) · 19 (intros)
· 21 · 26 (card headlines) · section titles 44–84 · the front's newest item 34–76. Nothing is set below 13px.
Headlines use `text-wrap: balance`, running text `pretty`, and citation numbers never wrap away
from their word (`glueCitations`). DECISIONS.md #33, #39.

**Labels are words, not signage.** Sentence case in the reading face with a little weight; never
small capitals, never letter-spaced mono. Mono is for data.

**Depth is weight.** The speed of a section sets the weight of its type: What's new is light (300,
its headlines 400), Worth the time regular (400, titles 500), All the way down semibold (600). The
rule over each section ramps the same way: 2px grey, 5px slate, 9px black.

**Our words are plain. Writers' words are italic; quotes sit on the wash of their kind of source,
low across the letters like a highlighter, and a long read's first lines hang from a quotation mark.** All fonts
are self-hosted from `public/fonts/` (SIL Open Font License) with `font-display: swap`; the two
Funnel faces are preloaded.

## Layout

- Phone first. Breakpoints: 640px, 800px (the phone layout ends here, so tablets in portrait get
  it), 1000px and 1240px. The page is at most 1440px wide with fluid side padding.
- Home, at every width, is one section under another, so the eye never has two things to follow.
  The **front** is the newest of What's new on white: the newest item set as a headline (up to 54px)
  with, beside it, **Our stories today**, a quiet index of every story with its subject dot and its
  test's state, and the next three items in a row beneath. On phones the index follows the headline.
  No single story is ranked above the rest. Under it the **contents**: the three speeds with their minutes set large (1, 10, 20).
  Then the sections in the order of the time they take, each with an **opener** (the time, the
  title, a sentence on what it holds): the rest of What's new as a ledger (one item to a row: time,
  subject, headline, source in fixed columns, hairlines between; eight items, the rest behind "Show
  all"; the 72-hour strip only on the full What's new page), Worth the time with research nobody
  covered, All the way down with every story, then Questions we follow on white, the ring in thin
  lines beside the questions that moved today. DECISIONS.md #38, #39, #40, #41.
- Story cards are folders: a tab in the subject's tint with the subject and reference, the sheet
  hanging from a line of the same tint, no box. In a grid, cards share rows (CSS subgrid) so
  headlines, words and footers line up. Long reads sit on a pale grey card under a line in their subject's tint (a page of solid tints
  was too loud), with the writer's first lines in italic under one drawn, square-cut quotation mark in the subject's colour; their
  titles line up across a row.
- On wide screens every tinted band (story hero, topic hero, lead card, "next" band) insets its text
  44px, and the story's body lines up with its hero on both sides.
- Charts drawn in SVG size their labels for the width they are drawn at; axis years are HTML.
- Dark full-width bands (the connections ring, a question's own header) bleed to the window edges from
  inside the page column without widening the page.
- Filters (subjects on What's new and Research, states on Tests) are text tabs, the chosen one
  underlined, and CSS-only: radio inputs and
  `:has()`. Each says so honestly when a filter leaves nothing.
- Every control or link on its own line has a hit area at least 44px tall. Nothing is clamped or cut
  with an ellipsis. Checked at 375, 390, 768, 1024 and 1440px.

## Pages (`src/pages/`)

| Page                                | What it shows                                                                                                                                                              |
| ----------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `/`                                 | The three speeds; today's stories; the 72-hour strip and What's new; reads and papers; questions                                                                           |
| `/stories/<ref>/`                   | Hero with claim and test state; text with citations; "In their words"; the case and what is missing; the test; background; sources; the question it feeds; how it was made |
| `/new/`                             | Everything in What's new, by day, with subject filters and the marks key                                                                                                   |
| `/questions/`, `/questions/<slug>/` | Questions grouped by topic, with the ring; one question's story so far, entries and tests                                                                                  |
| `/connections/`                     | The ring, where topics cross, and every connection with its reason                                                                                                         |
| `/topics/<slug>/`                   | A topic's questions, its latest items and its long view chart with the table of values                                                                                     |
| `/tests/`                           | Every story's test across all issues, counted by state, filterable                                                                                                         |
| `/research/`                        | Every paper nobody covered, with the question it asks, what it found and why it matters                                                                                    |
| `/editions/`, `/editions/<n>/`      | Past issues; one issue in full                                                                                                                                             |
| `/search/`                          | Search over everything published, with filters by kind                                                                                                                     |
| `/about/`                           | What Pry is, the three speeds, how a story is made, the marks, and who makes it                                                                                            |
| `/rss/`                             | A love letter to RSS: why open feeds endure and how to subscribe                                                                                                           |
| `/404`, `/offline/`                 | Not found; offline and not saved                                                                                                                                           |

## Components (`src/components/`)

| Component                            | What it is                                                                   |
| ------------------------------------ | ---------------------------------------------------------------------------- |
| `SiteHeader`, `SiteFooter`           | Name, issue line and sections; the dark footer with how the issue was made   |
| `SectionHead`, `TitleBlock`          | A section's rule (by speed) and title; a page's h1 with its note             |
| `SpeedKey`                           | The three speeds, linking into the home page                                 |
| `StoryCard`, `StoryChart`            | One story as a card (lead or regular); its figure as a big number or bars    |
| `Cited`                              | Our text with [n] turned into citation chips coloured by kind of source      |
| `Mark`, `StatusIcon`, `StatusTag`    | A source's mark; a test's icon; icon plus word                               |
| `Pulse`, `Wire`                      | The 72-hour strip; the river of short items by day, with filters             |
| `ReadCard`, `PaperCard`, `PaperLine` | A long read; a paper as a card; a paper as one line                          |
| `Ring`, `MovedQuestion`              | The connections ring (SVG, drawn at build time); a question that moved today |

## Honesty rules

The build enforces what a machine can check (`src/data/collection.ts` and the tests):

1. Quotes are word for word and verified by the pipeline; an unverified quote stops the build.
2. Only stories passed as `READY` are published; anything else stops the build.
3. Charts use only numbers found in a source, and are left out rather than drawn misleadingly
   (#28). The pipeline's SVG is never inserted as HTML.
4. Material from held-back or pulled stories is left out of questions, connections and search, and
   the build says so.
5. Garbled text and repeated stories in the pipeline's data are reported by the build, not hidden.
6. Nothing on the public site is illustrative; empty states say what is true ("No entries yet").
7. Search finds only what the site publishes.
8. Writers are always named and linked; quotes stay short so they never replace the original.
9. Every story says it was drafted by one AI model and checked by another.
10. A saved offline copy always says it is a saved copy, with the date it was saved.
11. A connection is shown only with evidence we can publish.

## Speed and search engines

- Static HTML; no client framework. JavaScript only for the offline notice, the service worker and
  search (about 1 KB on every page, plus 8 KB on the search page). Charts are inline SVG.
- No inline styles or scripts (the security policy in `public/_headers` forbids them).
- Every page: its own title and description, a canonical address, Open Graph and Twitter cards with
  an image per kind of page (`og.png`, `og-story.png`, `og-question.png`, `og-page.png`, drawn by
  `scripts/make-images.mjs`), one `h1`, `lang="en-IN"`. Structured data: `WebSite` with
  `SearchAction` and `Organization` on the home page, `NewsArticle` on stories, `CollectionPage` on
  issues, questions and topics, `BreadcrumbList` on every inner page. The output tests check all of
  it.
