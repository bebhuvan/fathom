# Plain-language labels

**Status: adopted 29 Nov 2026.** These words are used on the site, in the site's code (component
and variable names, CSS classes), and in `web/DESIGN.md`. The design session's mock-ups in `design/`
still use the old words. The three open questions at the end were settled as recommended. Labels
live in `web/src/components/vocabulary.ts`; a test fails if the retired words reappear in labels.

## The problem

The Catalogue design borrowed a museum's vocabulary: drawer, object, accession, wall label, condition
report, rooms, case file. It gave the design a strong look, but readers have to learn a private
language before they can read the news. A first-time visitor should understand every label without
an explanation.

## The rule

- **The look stays; the words go plain.** Cards, tabs, colours and the paper-on-desk layout can keep
  their museum feel. The labels a reader sees use everyday words.
- **Say what it is, not what it's like.** "Today's stories", not "the drawer".
- **No codes in the reader's way.** Codes like `GP·001·01` are kept for permanent links and
  citations, but shown small, once, and explained.
- **One word for one thing, everywhere:** on the page, in the code, in the docs.

## Proposed labels

### Things

| Now | What it means | Proposed | Why |
|---|---|---|---|
| Drawer, Drawer 001 | One day's edition | **Issue**, "No. 001 · 28 Nov 2026"; menu "Past issues" (was Edition until DECISIONS.md #26) | The approved design's word; short and familiar |
| Object, specimen | One story: our claim, its sources, and what would prove it wrong | **Story** | Plain |
| Accessioned | Published | **Published** | |
| Thread, case file | A question we follow for months | **Ongoing question**; page title "Following: [question]" | "Thread" is half-understood; "case file" not at all |
| Chronicle | What has happened on a question, in order | **Timeline** | |
| Story so far | (already plain) | **The story so far** | Keep |
| Field guide | A group of related questions | **Topic** | |
| Rare items (Unheard) | Research that almost nobody else covered | **Overlooked research** | Says why it's there |
| Opening lines | Long reads, introduced by the writer's own first sentence | **Long reads** (subtitle: "in the writer's own first words") | |
| Withdrawn, deaccessioned | A story we pulled before publishing, and why | **Pulled before publishing** | |
| Colophon, "How this drawer was made" | The pipeline's counts | **How today's edition was made** | |
| The other rooms | Links to other parts of the site | **More to explore** | |
| Day book | Everything that came in today, one line each | **Today's log** (menu); page title "The day's log" so past editions read right | |
| Atlas | Map of how questions connect | **Connections map** | |
| Wall label, plates | (design only; a key quote; charts) | **Key quote**, **Charts** | |

### Tripwires

| Now | What it means | Proposed |
|---|---|---|
| Tripwire, wire, condition report | The thing that would prove a story wrong | **"What would prove us wrong"** as the heading; each one a **test** |
| Holding | Nothing has happened that proves it wrong | **Still holds** |
| Strained | Evidence is pushing against it | **Under pressure** |
| Tripped | It happened; we were wrong | **Proved wrong** |
| Watching / Watch | The data or event we keep checking | **We're checking** |
| Seal: "Condition: Holding" | Status of the story's test | **Status: Still holds** |
| "8 wires · 4 strained · 0 tripped" | Counts | "8 tests · 4 under pressure · 0 proved wrong" |

### Subjects (the colours)

The two-letter codes (EC, GP, AI …) stay in the code only. Readers see the name, with its colour:

| Code | Pipeline name | Reader label |
|---|---|---|
| EC | Macro & Markets | **Economy & markets** |
| GP | Geopolitics & Statecraft | **Geopolitics** |
| AI | AI & Computing | **AI & computing** |
| EN | Energy, Grid & Minerals | **Energy & minerals** |
| SC | Science & Biology | **Science** |
| HI | History, Law & Institutions | **History & institutions** |
| SO | Society & Demography | **Society** |
| VA | Varia | **Other** |

(The design mock-ups' IN, MO, TE, PO were illustrative codes for India, Money, Technology and Power.
They no longer exist: the pipeline's eight subjects replaced them, and India is a filter across all
subjects, not a subject of its own.)

### Codes and numbers

| Now | What it means | Proposed |
|---|---|---|
| `GP·001·01` | Subject · edition · story number. Permanent, never reused | Shown once, small, at the foot of a story: "Reference GP-001-01 (geopolitics, edition 1, story 1). Use it to cite this story." Not on cards. |
| `GP·001·01·q1`, `·tw` | Quote 1 and the test of that story | Hidden from readers; kept in the page for citations |
| `001·R1`, `001·L1` | Overlooked research 1, long read 1 | Hidden |
| `AI·001·X1` | A pulled story | Hidden |

### Sources

| Now | Proposed |
|---|---|
| ■ institutions ▲ research ◆ analysts ● independent writers ○ essayists | Keep the glyphs, always with the word beside them the first time on a page |
| "Roman is ours; italic and washed is theirs" | **"Our words are in plain type. Writers' own words are in italics, highlighted."** |
| "Nearest blog post we read: 0.20 similarity (1 = same subject)" | **"Barely covered elsewhere"** / "Some coverage elsewhere" / "Widely covered", with the score in small print. Thresholds to set: under 0.35, 0.35–0.6, over 0.6 |
| "Challenged by a second model" | **"Checked by a second AI model from a different company"** |
| "Corroborating" | **"Supporting reports"** |
| Contrast pair: "Headline / The other side" | **"The headline view"** / **"The other side"**; if empty: **"No counter-view found yet; we won't invent one."** |

### Page sections (the index tabs)

| Page | Now | Proposed |
|---|---|---|
| Home | Today · Drawer · Tripwires · Rare items · Opening lines · How it was made · Threads | **Today · Stories · Tests · More · Research · Long reads · How it was made** |
| Story | Object · Condition · How it was made · Sources · Where it sits | **Story · Test · How it was made · Sources · Related** |
| Ongoing question | The question · Chronicle · Tripwires · Objects · Indicator · Connections | **Question · Timeline · Tests · Stories · Key data · Connections** |
| Navigation | Today · Threads · Drawers | **Today · Today's log · Ongoing questions · Connections · Past editions · Search** |

## Settled

1. The museum look (cards, tabs, paper) stays; the words are plain.
2. "Ongoing question", not "thread".
3. The reference code appears once, small, at the foot of a story, explained, for citing. It is also
   in the story's address. It does not appear on cards.

## Changes with the Catalogue redesign (DECISIONS.md #26, 7 Dec 2026)

- "Edition" became **issue** ("No. 003", "Past issues"); addresses keep `/editions/`.
- Subjects use short names: Economy, Geopolitics, AI, Energy, Science, History, Society, Other.
- "The day's log" became **What's new** (`/new/`); "Overlooked research" became **Research nobody
  covered**; "Ongoing questions" became **Questions we follow**.
- The three speeds name the home page's parts by the time they take: What's new (a minute), Worth
  the time (ten minutes), All the way down (twenty minutes).

## Changes with the copy rewrite (DECISIONS.md #48, 8 Dec 2026)

Every interface string was rewritten for a first-time reader; the whole deck, with the old and new
words, is [copy.md](copy.md). The names that changed:

- All the way down became **Our stories**.
- Most carried and Only one of our sources had it became **Widely reported** and **Easy to miss**.
- Research nobody covered became **Research few have noticed**.
- The cover's "Today, in three sittings" became **Today in brief**.
- On a story, "What the evidence shows / The other side" became **The case for / The case
  against**, and the test's heading **What would prove us wrong**.
