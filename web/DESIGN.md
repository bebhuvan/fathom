# Design reference

The visual grammar of the public site, in words. The same thing is rendered with live data at
`/design/` (source: `src/pages/design.astro`). The look comes from the **Catalogue** direction
(`../design/v16-catalogue/`, refined in `../design/v19/`); read their `NOTES.md` for the reasoning.
The words come from [`../docs/plain-language.md`](../docs/plain-language.md). If this file and the
code disagree, one of them is a bug: fix it in the same change.

## The idea

A daily **edition** of **stories**. Each story is one claim, the sources it rests on, and a **test**
that would prove it wrong. Stories belong to **ongoing questions** we follow for months. The look
keeps the Catalogue's cards, tabs and paper-on-a-desk; the words stay plain.

## Words

Every word a reader sees lives in `src/components/vocabulary.ts`. Use it; never type a label into a
page. The museum words of the design mock-ups (drawer, object, accession, wire, tripwire, holding,
strained, tripped, rare item, opening line, colophon, room, case file, thread) are retired on the
site, and a test (`tests/output/output.test.ts`) fails if they reappear in our labels.

| Reader sees                                 | Code name                                     | Meaning                                                    |
| ------------------------------------------- | --------------------------------------------- | ---------------------------------------------------------- |
| Edition 1                                   | `Edition`                                     | One day's edition                                          |
| Story                                       | `Story`                                       | One claim, its sources and its test                        |
| Test; "What would prove us wrong"           | `Test` (pipeline: tripwire)                   | The event or reading that would prove a story wrong        |
| Still holds / Under pressure / Proved wrong | `testStates`                                  | The test's state                                           |
| Ongoing question                            | `Question` (pipeline: thread)                 | A question followed for months                             |
| Timeline                                    | `thread.nodes`                                | What has happened on a question                            |
| Topic                                       | `Topic` (pipeline: field guide)               | A group of related questions                               |
| Overlooked research                         | `edition.research` (pipeline: unheard)        | Research almost nobody else covered                        |
| Long reads                                  | `edition.longReads` (pipeline: opening_lines) | Long pieces, introduced by the writer's own first sentence |
| Pulled before publishing                    | `edition.pulled` (pipeline: deaccessioned)    | A story stopped at review, with the reason                 |
| The day's log                               | `edition.log` (pipeline: stream)              | Everything that came in, one line each                     |
| More to explore                             | `MoreToExplore`                               | Ways into the rest of the site                             |
| Connections map                             | `connectionsMap` (`src/data/map.ts`)          | Every question on one ring, lines for proven connections   |
| Search                                      | `searchDocuments` (`src/data/search.ts`)      | Search over what we publish, nothing else                  |
| Reference GP-001-01                         | `readableReference`                           | Subject · edition · story; permanent, for citing           |

`src/data/schema.ts` keeps the pipeline's field names, because it describes the pipeline's files.
Everything after it uses the words above.

## Colour

Colour has two jobs, told apart by form, plus the test states. Never beige.

| Job            | Form                                           | Tokens (`src/styles/tokens.css`)                                                                                        |
| -------------- | ---------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------- |
| Subject        | Flat colour only: tabs, chips, bars, card tops | `--ec --gp --ai --en --sc --hi --so --va`, each with an `-ink` partner                                                  |
| Kind of source | Highlight under quoted words only              | `--w-inst` (institutions, blue), `--w-res` (research, gold), `--w-ind` (analysts, independent writers, essayists, pink) |
| Test state     | Lights, status box, counts                     | `--ok` Still holds, `--warn` Under pressure, `--bad` Proved wrong                                                       |

| Code | Reader name            | Colour   |
| ---- | ---------------------- | -------- |
| EC   | Economy & markets      | mint     |
| GP   | Geopolitics            | lime     |
| AI   | AI & computing         | lilac    |
| EN   | Energy & minerals      | sky blue |
| SC   | Science                | teal     |
| HI   | History & institutions | apricot  |
| SO   | Society                | coral    |
| VA   | Other                  | slate    |

Colour is never the only signal: a subject always shows its name, and a source always shows its
symbol. CSS classes `c-ec` … `c-va` set `--c` (field) and `--ci` (ink); `inst`, `res`, `ind` set
`--hl` (highlight) and `--wi` (highlight ink). Dark mode is the same design on deep ink.

## Type

| Role           | Family                             | Use                                    |
| -------------- | ---------------------------------- | -------------------------------------- |
| Display        | Funnel Display                     | Headlines, section titles, big numbers |
| Reading        | Funnel Sans, plain                 | Our words: claim, how it works, notes  |
| Writers' words | Funnel Sans, _italic_, highlighted | Every quotation, always word for word  |
| Utility        | Spline Sans Mono                   | Dates, labels, references              |

**Our words are in plain type. Writers' own words are in italics, highlighted.** Never italicise our
own text; never set a quotation in plain type. All three families are under the SIL Open Font
License, served from `public/fonts/`.

Source symbols: ■ institution · ▲ research paper · ◆ analyst or think tank · ● independent writer ·
○ essayist.

## Spacing and layout

- One spacing scale in 4px steps: `--s1` 4px, `--s2` 8, `--s3` 12, `--s4` 16, `--s5` 24, `--s6` 32,
  `--s7` 48, `--s8` 64, `--s9` 96, `--s10` 128.
- A page is a white **paper** on a cool grey **desk**, with a 168px margin column for labels beside
  the reading column (120px under 1180px; gone under 860px).
- **Tabs** hang off the paper's right edge and link to its sections; on phones they become a sticky
  sideways strip at the top.
- Sections are 128px apart (96px on phones). Each opens with a rule, a light number and a title.

## Components (`src/components/`, shown at `/design/`)

| Component                   | What it is                                                                           |
| --------------------------- | ------------------------------------------------------------------------------------ |
| `SectionHeader`             | Rule, number, title, optional count and note                                         |
| `SectionTabs`               | The tabs on the paper's edge                                                         |
| `SubjectChip`, `SubjectBar` | A subject's name on its colour; a bar split by subject from real counts              |
| `Quote`                     | Writers' words: symbol, italic, highlight                                            |
| `StoryCard`                 | One story: subject tab, date, test state, headline, one quote, sources               |
| `TestPanel`, `TestList`     | The one dark block: counts, then each test with what we're checking and its state    |
| `ResearchList`              | Overlooked research: abstract in its words, our one line, how much coverage we found |
| `LongReadList`              | Long reads, each introduced by its first sentence                                    |
| `HowItWasMade`              | The pipeline's counts for an edition, and stories pulled before publishing           |
| `QuestionList`              | Ongoing questions with subject bar, status and counts                                |
| `LogList`                   | The day's log, grouped by subject                                                    |
| `MoreToExplore`             | Ways into the rest of the site, each with a picture from real data                   |
| `EditionSections`           | A whole edition: stories, tests, research, long reads, how it was made               |

The story page: the reading (claim and how it works, with numbered pointers to the notes; pointing at
one dims the other notes, in CSS), the headline view and the other side (or "no counter-view found
yet"), the status box, the counts, how it was made, sources, related, and the reference at the foot.
The question page: the story so far, timeline, tests, stories, key data, and connections with their
evidence.

The connections map (`/connections/`): every ongoing question as a numbered dot on a ring, grouped by
topic (a grey arc behind each group), coloured by subject; a line for each connection that held up,
thicker the more often it has been seen. The picture is drawn at build time as SVG; the numbered list
under it is the accessible version. A sparse map is shown sparse.

Search (`/search/`): one plain form; results are written by `public/search.js` as text, never HTML,
from `/search-index.json`. Every word must match; title matches rank first. Without JavaScript the
page says so and points to the lists.

## Honesty rules

The build enforces what a machine can check (`src/data/collection.ts` and the tests):

1. Quotes are word for word and verified by the pipeline; an unverified quote stops the build.
2. Only stories passed as `READY` are published; anything else stops the build.
3. Numbers come only from sources. There is no chart renderer yet, so a story with a figure stops the
   build until one exists that plots only numbers present in the quotes.
4. Material from held-back or pulled stories is left out of ongoing questions, and the build says so.
5. Garbled text in the pipeline's data is reported by the build, not hidden or silently changed.
6. Nothing on the public site is illustrative. Mock-ups stay in `../design/`. A picture that would
   need data we don't have (the mock-ups' day clock) is left out until the data exists. The mock-ups'
   hive is replaced by the connections map, which draws only real questions and proven connections.
7. Search finds only what the site publishes; the pipeline's raw feed items are not searchable.
8. Writers are always named and linked; quotes stay short so they never replace the original.
9. Every story page says its words were drafted by one AI model and checked by another.
10. A saved offline copy always says it is a saved copy, with the date it was saved.
11. A connection is shown only with evidence we can publish; one left with none is left out.
12. Search is fresh or says it failed: the offline copy never answers a search.

## Accessibility and speed

- One `h1` per page; landmarks; a skip link; visible focus; `prefers-reduced-motion` and
  `prefers-color-scheme` respected.
- No inline styles or scripts (the security policy forbids them); per-item colour comes from classes.
- Under 50 KB of JavaScript per page (about 2 KB; the search page adds about 5 KB and fetches its
  index only when you search); fonts subset; figures as inline SVG.
