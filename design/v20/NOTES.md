# v20 · Four ideas for the home page

Open `index.html` to compare them side by side, or open each page on its own. Screenshots at 1280px and
390px are in `shots/`.

The brief: the home page needs presence and style, "not safe, not boring, not cliché". Five attempts on
30 Nov (branch `design/refined`) were rejected: the built home (a plain blog with colour), a "refined"
pass (lost the folders), wide third-cut folders (clumsy), calmer folders with the lead story open (too
safe), and a ring dial of counts beside the flag (not working).

## What all four keep

- White paper on a cool grey desk, with index tabs on the paper's right edge (a sticky strip on phones).
- Stories as **file folders**: a trapezoid subject tab sitting at that subject's fixed place along the top
  (Economy far left, Other far right), so with eight stories the tabs step across the page like a real
  drawer, and same-subject stories line up.
- One dark **"What would prove us wrong"** panel.
- The **underlined headline sentence**, writers' words in **italics with a wash**, Funnel Display, Funnel
  Sans and Spline Sans Mono, the soft subject colours, big type and generous space.
- The words from `docs/plain-language.md`.

No numbered sections, no rules under section titles, no uppercase monospace labels: section titles are
plain words in Funnel Display. Monospace is used only for the date line and log sources.

## A · Claim and counter (`a-counter.html`)

The page is a statement and its test. Today's headlines are set as one huge sentence (80px), each clause
underlined in its subject's colour. Directly under it, the dark panel runs edge to edge and answers in the
same way: "And we are proved wrong if…" followed by each story's test as one sentence, underlined in the
same colours, with a green light where each still holds. Folders, research and long reads follow.

From the subject: Fathom's whole promise is that every claim comes with the thing that would break it. Here
the claim and its test are the first two things you see, one white and one black.

## B · The day's rose (`b-rose.html`)

The bold circular picture he liked in v19, made from real data and used as the front page, not a decoration
beside it. A rose of eight petals, one per subject, always in the same place around the circle; a petal's
area is how many of today's 33 items (2 stories, 3 research papers, 4 long reads, 24 log lines) belong to
that subject. Numbered dots pin today's stories to their petals, and the same numbers sit in the headline
sentence underneath. The edition number sits in the middle.

From the subject: Florence Nightingale's rose diagram (1858), drawn to win an argument with evidence.
Unlike the rejected ring dial, it is one shape with one meaning (where today's attention fell), shown large.

## C · The subject index (`c-index.html`)

The home page as a thumb-indexed reference book. The index tabs on the paper's edge become eight coloured
thumb tabs, one per subject with today's count, always in the same order. The page under the headline
sentence and the tests is the whole day, subject by subject: a huge subject name underlined in its colour,
then that subject's stories (folders), research, long reads and log lines. A subject with nothing today
shows one line, "Nothing today".

From the subject: a catalogue you can thumb. It also answers "what came in on energy today?" without a
separate page.

## D · In their words (`d-words.html`)

The writers speak first. Each story folder opens with its sources' own words, set as large as their length
allows (96px for a short line, down to 34px for a long one), in italics with the wash; our headline and claim
answer underneath under "What we make of it". After the tests, the research abstracts and long reads'
first sentences form a wall of their words, each tagged with its subject.

From the subject: Fathom's rule that our words are plain and theirs are italic and highlighted, turned into
the page's voice. Its presence is the writers' sentences at poster scale.

## One story, eight stories

- **A**: the sentence grows a clause per story; at eight it is long, so the sentence would drop to about
  56px past four stories. The counter-sentence grows the same way.
- **B**: one story is one dot; eight are eight dots, possibly two on one petal (they sit side by side).
  The rose itself does not depend on the story count.
- **C**: stories go to their subject's band; empty subjects collapse to one line.
- **D**: one folder per story; at eight the page is long but each folder is one screen.

Not demonstrated with eight: that would need invented stories.

## Real and not

Everything is Edition 1's real data from `data/site_cache/`: headlines, claims, quotes (word for word),
sources, tests, research, long reads, 24 log lines, 13 questions, 1 connection, the pipeline's counts and
the pulled story. Nothing is illustrative.

Two adjustments, both ours to decide in a port: headlines are lower-cased for the running sentence (the
pipeline sends title case; acronyms kept, proper nouns would need the pipeline's help), and research
abstracts are cut to their first sentence.

## How it's built

`build.py` reads the cache and writes the four pages (`python3 design/v20/build.py` from the repo root).
`shoot.sh` takes the screenshots (Chromium and ImageMagick). The fonts are copied into `fonts/` from
`web/public/fonts/` with their OFL licences, because `design/fonts/` doesn't have the Funnel faces.
Light mode only; dark mode not attempted.

## B2 · The day's rose, second pass (`b2-rose.html`)

Bhuvanesh picked the rose (30 Nov) and asked to push it further and to make the stories and headlines
better. The first pass, `b-rose.html`, stays for comparison.

- **One tile per item.** Each petal is a stack of equal-area tiles, one for each story, research paper,
  long read and log line on that subject, so you can count them. Stories are the deep tiles at the heart,
  in the subject's darker shade. The numbered badges are gone.
- **Names on the rim.** Subject names run around a ring outside the petals, like a dial, using the same full
  names as everywhere else. On phones the ring is replaced by a key under the rose.
- **The rose opens.** Point at a petal or tap it (or its key entry on a phone): the other petals dim and the
  side panel lists that subject's story, research, long reads and first log lines, with a link to the rest.
- **Stories carry their petal.** Each story has its own small rose, with only its petal lit and the story's
  deep tile showing, next to a large sentence-case headline. The claim runs at a reading width, and the quotes sit
  underneath in a row.
- **Fixes from the fresh-eyes review.** No box around the stories (tab plus subject-coloured rule only, text on
  the column edge). Headlines appear twice, not three times (the tests panel names the subject instead).
  No stray glyphs in the story footers. Zeros greyed out in the tests count. No "Today" tab repeating the menu.
  No colour bars in More to explore. No trailing dash on a research title.
- **Quote washes take the story's subject colour** instead of the source's kind (pink, gold, blue). A green
  Geopolitics story now has green-washed quotes. The glyph (■ ▲ ◆ ● ○) still says what kind of source it
  is. This departs from `web/DESIGN.md`'s source-kind washes. **Decided 1 Dec 2026: Bhuvanesh chose the
  subject colour.** The port must update `web/DESIGN.md` and add an entry to `DECISIONS.md` (rejected: the
  source-kind washes, because a story's quotes then clashed with its own subject colour).

The small script that drives the rose is inline here for the mock-up; the site's security policy forbids
inline scripts, so a port moves it into a file. Without JavaScript the rose and the stories still show; only the
petal panel does not open.

### B2 · after the eight-story test and the second review (1 Dec)

`stress.py` writes two test pages, each with a banner saying it is not real: `b2-rose-1-story.html` (Edition 1
with its first story only) and `b2-rose-8-stories.html` (the two real stories repeated under other subjects
and test states to make eight). They exist to check the layout and are not for publishing.

Fixed after the test and a second fresh-eyes review:

- "Under pressure" and "Proved wrong" were showing green; they now show amber and red.
- The headline sentence steps down in size past three stories and again past five, so eight fit on about a
  screen. On phones the sentence now comes before the rose, so the news is the first thing you read.
- Each story's small rose lights only that story's tile, so two stories on one subject look different.
- The tests panel lists trouble first (proved wrong, then under pressure) and links each test to its story.
- Story tiles are a deeper shade of the subject's own colour, no longer the dark "ink" shades, one of which
  was the same green as "Still holds".
- The rose's centre shows the day's total (33 items) instead of a third copy of the edition number.
- Clicking or tapping a petal keeps it open until you click it again, press Esc or pick "All subjects".
  Hovering only previews. The phone key stays visible, with 44px tap targets.
- Better for screen readers and keyboards: the rose is a group of controls, not a picture; a short spoken
  line reports the chosen subject; petals have a clear focus ring.
- Busy petals keep their colour, because the white lines between tiles thin out as tiles get thin.
- Story headlines are always underlined in their subject colour. The caption has a small picture key (story
  tile, other tile). The panel's "more" line says what is left. The panel's items link to their place on the
  page, and the bare coverage score is gone.
- Research and Long reads sections, and their tabs, only appear when there is something in them.
- Back on the grid: no negative margins on the rose or quotes; index tabs back to their normal width.

Left as is: side rim labels still read sideways, and the 8-story phone page is long (about 16,000px).
