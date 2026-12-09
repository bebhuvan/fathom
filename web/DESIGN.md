# Design reference

The visual grammar of the public site, in words. The look is the **Margin** design ("Margin II" on
the design canvas; DECISIONS.md #43): a newspaper's margin column beside the reading, a serif for
reading, the time each section takes set large in the margin. It replaced the Catalogue design
(#24). The site builds it as its own components and one stylesheet, `src/styles/site.css`. The
words come from [`../docs/plain-language.md`](../docs/plain-language.md) and
[`../docs/copy.md`](../docs/copy.md) (#48). If this file and the
code disagree, one of them is a bug: fix it in the same change.

## The idea

Pry shows what the primary record and the best independent writers said, **sorted by how long
you have**. The home page has three speeds, each with its own heading rule:

| Speed          | Mark in the margin | What it holds                                                    | Weight   |
| -------------- | ------------------ | ---------------------------------------------------------------- | -------- |
| What's new     | 1′                 | The last three days, a line at a time, each linked to its source | light    |
| Worth the time | 10′                | Long reads and research few have noticed, linked to the original | regular  |
| Our stories    | 20′                | Pry's own stories, each with the test that would prove it wrong  | semibold |
| Questions      | months             | The questions we follow, by what has happened to them            | regular  |

Only Pry's own stories have pages here. Everything else links out.

## Words

Every word a reader sees lives in `src/components/vocabulary.ts`. Use it; never type a label into a
page. The retired museum words (drawer, object, accession, tripwire, holding, strained, tripped,
colophon, thread …) fail a test (`tests/output/output.test.ts`) if they reappear in our labels.

| Reader sees                                 | Code name                                                 | Meaning                                                |
| ------------------------------------------- | --------------------------------------------------------- | ------------------------------------------------------ |
| Issue, "No. 003"; Past issues               | `Edition`, `issueName()`                                  | One day's reading (addresses keep `/editions/`)        |
| Story                                       | `Story`                                                   | One claim, its sources, their words and its test       |
| The test; "We are wrong if …"               | pipeline: tripwire; `afterWrongIf()`                      | The event or reading that would prove a story wrong    |
| Still holds / Under pressure / Proved wrong | `testStates`, `StatusIcon`                                | The test's state: check, exclamation, cross            |
| Questions we follow                         | `Question` (pipeline: thread)                             | A question followed for months, entry by entry         |
| Topic                                       | `Topic` (pipeline: field guide)                           | A group of related questions, with its long view       |
| What's new                                  | `edition.log` (pipeline: stream)                          | Short items as they come in, one line each             |
| Research few have noticed                   | `edition.research` (pipeline: unheard)                    | Papers no blog or newsletter we read has written about |
| Long reads                                  | `edition.longReads` (pipeline: opening_lines)             | Long pieces, introduced by the writer's own words      |
| Connections                                 | `connectionsMap` (`src/data/map.ts`)                      | Every question on one ring, lines for proven links     |
| Reference SC·003·07                         | `accession_id` (`readableReference()` in structured data) | Subject · issue · story; permanent, for citing         |

## Colour

Mostly ink on paper. Colour has three jobs, told apart by form, and one accent.

| Job            | Form                                                | Classes                                           |
| -------------- | --------------------------------------------------- | ------------------------------------------------- |
| Subject        | A small hollow ring (8px) beside the subject's name | `c-ec` … `c-va` set `--ci` (ink) and `--c` (tint) |
| Kind of source | A mark (■ ▲ ◆ ● ○) in a quiet ink                   | `p-inst`, `p-res`, `p-ind` set `--wi`             |
| Test state     | The status icon and its word                        | `s-ok`, `s-warn`, `s-bad` set `--s`               |

**Coral (`--accent`, #eb4f3b; #ff6b57 in dark) means new or act on**: the "Latest" item, a
connection made today, a test proved wrong, link underlines, the hanging quotation mark, the
logo's full stop. A test under pressure is amber (`--warn`, #9a6500). "Still holds" is set in ink,
because nothing needs doing. Every colour used for text meets 4.5:1 on its paper; subject inks are
used only for the rings, never for text.

The subject inks are one even set, the same lightness and strength in OKLCH so no subject shouts:

| Code | Reader name | Light   | Dark    |
| ---- | ----------- | ------- | ------- |
| EC   | Economy     | #41a86d | #77cd97 |
| GP   | Geopolitics | #5094dd | #80bcff |
| AI   | AI          | #9081da | #b6abfc |
| EN   | Energy      | #be831c | #e2ac5e |
| SC   | Science     | #15a2b6 | #48cbe0 |
| HI   | History     | #ce6c93 | #f298ba |
| SO   | Society     | #b574c0 | #da9ee3 |
| VA   | Other       | #8a8c94 | #878993 |

The tint `--c` is the ink mixed 14% into the paper. No tinted blocks or dark bands: every section
sits on the paper, closed by a hairline.

Colour is never the only signal: a subject always shows its name, a source its mark and kind, a test
its icon and word.

**Light and dark.** The site follows the reader's system setting (`prefers-color-scheme`); only the
tokens change. Dark paper #0f1013, ink #ececef. This reverses "light only" (#25).

## Type

| Role           | Family                                         | Use                                                               |
| -------------- | ---------------------------------------------- | ----------------------------------------------------------------- |
| Display        | Piazzolla, _italic_, light, large optical size | The name, page titles, section titles, speed marks                |
| Reading        | Piazzolla, roman                               | Our words, headlines                                              |
| Writers' words | Piazzolla, _italic_                            | Every quotation, always word for word                             |
| Labels         | Instrument Sans, 13px                          | Subject lines, sources, dates, counts (`.tag`, `.label`, `.meta`) |

Piazzolla (#46) has optical sizing, so the same family is right at 13px and at 120px. Its letters
are taller than most serifs', so its `@font-face` scales it to 94%: the sizes in the stylesheet
mean what they say. It is wider than Newsreader was, so headings are tracked in only lightly; the
name, the speed marks and big numbers keep their tight setting. It sets the minute mark loose, so
`TimeMark` puts the ′ in its own span and `.prime` pulls it back to its digit. Nothing is set
below 13px. Headlines use `text-wrap: balance`, running text `pretty`, and citation numbers never
wrap away from their word (`glueCitations`). #33, #39.

**Labels are words, not signage.** Sentence case; never small capitals or letter-spaced capitals.

**Depth is weight.** The time a section takes sets the weight of its mark and title: What's new
light, Worth the time regular, Our stories semibold.

All fonts are self-hosted from `public/fonts/` (SIL Open Font License) with `font-display: swap`;
all three files are preloaded and saved by the service worker for offline reading. Their budget
is 200 KB in all (about 183 KB now), checked by the output tests (#45, #46).

## Logo

**Pry.** — the name in Piazzolla italic, as in the masthead, with a coral full stop. The mark
for small places (browser tab, app icon) is the italic **P.** in paper on an ink tile, the stop in
coral; it reads at 16px. The letters are outlines drawn from the site's own font by
`scripts/draw-logo.py`, so the files need no font. `public/logo.svg` is for light backgrounds,
`public/logo-dark.svg` for dark; `public/favicon.svg` is the tab icon. The masthead and footer set
the name in live type with the same coral stop (`.name-stop`). Don't redraw the logo by hand: change
the script and run it.

## Layout

- **The margin grid** (`.mg`): at 1000px and wider, a 200px margin column, a 56px gap, and the
  reading column. The margin holds what you glance at (speed marks, dates, facts, quotes beside the
  paragraph that cites them); the reading column holds what you read. Below 1000px it is one column
  and the margin comes first. Breakpoints: 640px, 800px, 1000px. The page is at most 1280px wide (`--max`).
- **Masthead**: a thin top line (motto, the day and issue, Past issues, About, search), then the name
  set large in italic in the margin. On the home page the name sits beside the **index** (#50): the
  day in italic over a heavy rule, then a row for each speed (1′ 10′ 20′ months) with its lead
  item: the subject's ring and a short label, the headline, and "and N more →". Each row is set
  heavier and larger the longer its speed takes (1′ light, 10′ italic because it is a writer's
  title, 20′ semibold, months a quieter question), and a bar under the mark shows the time (a sliver,
  half, the whole bar, dotted for months). The top line drops the day there, since the index says
  it. On every other page the name sits beside the sections. Closed by a heavy rule.
- **The phone bar**: once the masthead has scrolled away, a slim plain-paper bar slides in: the name,
  then on the home page the four marks (the section you are in underlined), elsewhere the sections;
  and search. Wide screens on the home page have the pinned marks instead. While it is away it is
  hidden outright, so the keyboard and screen readers do not land on links that cannot be seen.
- **The margin keeps time** (wide screens, home): each section's mark is pinned in the margin while
  you read that section and gains its name once pinned (CSS sticky and scroll-state queries;
  browsers without them show the mark alone). Clock times sit in the margin in What's new, reading
  minutes in Worth the time, story numbers in Our stories, the day of the latest entry in Questions.
- **Italic has two jobs**: other people's words (quotes, writers' first lines) and the time marks and
  the name. Section titles, day names, questions and labels are upright.
- **A source** sits on its own line under the headline: the publication in ink, the writer in grey
  beside it when the source's name gives one (`sourceParts()`), the subject's ring in front; the
  subject is read out with the headline. Kind-of-source marks appear only where `/new/` keys them.
- **Home**, one section under another, after the masthead's index: each section under a
  **running head** (the issue and the section on the left, its place of four on the right, as in a
  magazine), then its **opener** (the mark large in the margin, the title in italic, a sentence on
  what it holds).
  - Each speed is set at its own pace: What's new a tight single column (a ticker), Worth the time
    a single column with room, Our stories one story to a row, large.
  - What's new: the **three-day strip** (every item a thin tick in its subject's colour, placed by
    when it came in, taller when more sources carried it; dashed lines at midnight in India; SVG,
    positions as attributes, so the strict style policy holds), the editor's note, then **Widely
    reported**: the item most of our sources carried leads, its count set large over a row of dots,
    one per source, with who ran it first; four more follow, each with its own row of dots (the
    pipeline stops counting at 12, shown as "12+"). Then **As it came in**: a timeline, the newest
    twelve items hung off a thin rail, grouped by part of the day ("This morning", "Overnight",
    "Yesterday evening"; `partOfDay()`), each with its time, a dot in its subject's colour on the
    rail, and a coral dot after the source when only one of our sources has run it so far. An item
    under Widely reported is not repeated in the timeline. The full list, with filters, is
    `/new/`. On a phone the rail's clock times go; the part of the day says enough.
  - Worth the time: the first long read opens with the writer's first lines set large in italic
    under a coral quotation mark, then the title and source as its caption, then "Save to Readwise
    Reader · Share". A first line that is a thank-you note ("Many thanks to …",
    `isAcknowledgement()`) is no way into a piece, so the first read that opens with its writer's own
    words leads. The rest sit on **the shelf**: one to a line, a bar for the reading time (full at
    an hour), the minutes, the title and the publication. Then Research few have noticed: six papers
    as numbered lines, each its question, why it matters and the journal.
  - Our stories: the first story open (the case for and against as a facing pair, filled and
    hollow marks, then its test), the rest two to a row on wide screens, set smaller; **every story shows its test** as one
    object: a heavy rule in the state's colour, the state, "We are wrong if …".
  - Questions: **Recently moved** (each question with an entry, newest first, its latest entry hung
    off it on a short rule) and **Still waiting** (the rest, quieter, two columns on desktop). Each
    says how many others it is linked to. Beside them on wide screens (under them on a phone), the
    connections ring without labels, the recently moved questions circled; the connections page
    draws it full size with its reasons.
  - Last, **Read Pry in your feed reader**: the feed's address, a Copy link, and the RSS letter.
- **A story page**: facts in the margin (subject, reference, date, sources, how it was drafted;
  on a phone the title comes first and the facts follow on one line), the title large; each paragraph with the quote it cites beside it in the margin; one pull quote;
  the case for and against as a facing pair; the test boxed under a heavy rule; sources; how it was made; next story.
- **Footer**: light, in the margin grid: the name, the issue closed in a sentence, how it was made,
  the sections and the ways round the site (the home masthead hides the sections on phones, so the
  footer is where a phone reader finds Tests and Research), the licence.
- Filters (subjects on What's new and Research, states on Tests) are text tabs, the chosen one
  underlined in coral, and CSS-only: radio inputs and `:has()`. Each says so honestly when a filter
  leaves nothing.
- Charts drawn in SVG size their labels for the width they are drawn at; axis years are HTML.
- Every control or link on its own line has a hit area at least 44px tall. Nothing is clamped or cut
  with an ellipsis. Checked at 390, 1000 and 1440px, light and dark.

## Pages (`src/pages/`)

| Page                                | What it shows                                                                                                                                                              |
| ----------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `/`                                 | The index of the day; What's new with the strip, Widely reported and the timeline; reads and papers; our stories; questions with the ring; follow by feed                  |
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

| Component                            | What it is                                                                                 |
| ------------------------------------ | ------------------------------------------------------------------------------------------ |
| `SiteHeader`, `SiteFooter`           | The two-tier masthead (the index of the day on home, sections elsewhere); the light footer |
| `Opener`                             | A home section's running head and opener: the mark in the margin, title, sentence, count   |
| `Carried`                            | Widely reported, above What’s new: the lead with its count, a dot per source               |
| `Ticks`, `Rail`                      | The three-day strip; the timeline of What’s new by part of the day                         |
| `ReadLine`                           | A long read on the shelf: a bar for its reading time, title, publication                   |
| `SectionHead`, `TitleBlock`          | A section's title on inner pages; a page's h1 with its note                                |
| `SpeedKey`                           | The three speeds, linking into the home page                                               |
| `StoryCard`, `StoryChart`            | One story, open (with its case and test) or as a list entry; its figure                    |
| `Cited`                              | Our text with [n] turned into citation numbers coloured by kind of source                  |
| `Mark`, `StatusIcon`, `StatusTag`    | A source's mark; a test's icon; icon plus word                                             |
| `Pulse`, `Wire`                      | The 72-hour strip; the river of short items by day, with filters                           |
| `ReadCard`, `PaperCard`, `PaperLine` | A long read; a paper as a card; a paper as one line                                        |
| `QuestionsNow`                       | Questions recently moved and still waiting (data from `byActivity()`)                      |
| `SourceLine`, `ReadLater`            | A source under its headline; save-for-later and share links                                |
| `TestObject`                         | A story's test, drawn the same everywhere                                                  |
| `FollowFeed`                         | The end of the home page: the feed's address and how to use it                             |
| `Ring`                               | The connections ring (SVG, drawn at build time; class `ringmap`)                           |

## Honesty rules

The build enforces what a machine can check (`src/data/collection.ts` and the tests):

1. Quotes are word for word and verified by the pipeline; an unverified quote stops the build.
2. Only stories passed as `READY` are published; anything else stops the build.
3. Charts use only numbers found in a source, and are left out rather than drawn misleadingly
   (#28). The pipeline's SVG is never inserted as HTML.
4. Material from held-back or pulled stories is left out of questions, connections and search, and
   the build says so.
5. Garbled text and repeated stories in the pipeline's data are reported by the build, not hidden.
6. Nothing on the public site is illustrative; empty states say what is true, briefly ("no news yet").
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
  `scripts/draw-logo.py` and `scripts/make-images.mjs`), one `h1`, `lang="en-IN"`. Structured data: `WebSite` with
  `SearchAction` and `Organization` on the home page, `NewsArticle` on stories, `CollectionPage` on
  issues, questions and topics, `BreadcrumbList` on every inner page. The output tests check all of
  it.
