# v6 — "The Weave"

Open `index.html` through a local server (fonts load by relative path), e.g.
`python3 -m http.server 8765 --directory design` then visit `/v6/index.html`.

## The idea

Fathom's difference from every other aggregator is memory: every story belongs to a longer one.
The design makes that visible instead of describing it.

- **Threads.** Each story we follow is a coloured thread running down the left of the page.
  At the top, the threads come out of the past (Aug → Nov); where two threads cross, those stories
  touched. At "Today" each thread loops out and ties a **knot** into its Sounding. Threads with
  nothing new run past as faint dotted lines ("quiet today"), so silence is shown honestly. After the
  last Sounding the threads fade out: they continue tomorrow.
- **Loose ends.** "Unheard" research has no thread yet: a short, unattached dotted strand, with a
  small meter for how little independent coverage exists.
- **The lead is one sentence.** The whole edition is summarised in a single sentence whose phrases
  are coloured by thread. Hover a phrase, a thread or a Sounding and everything else quiets down.
- **Rigor shown, not claimed.** Counts of sources and verified quotes; receipts sit in the margin
  and light up when you hover their citation; every Sounding ends with "Read the writers" links and
  a short proof line; "What would prove this wrong" gets its own dashed box.
- **Palette.** White, near-black ink, and six soft-but-bright thread colours (saffron, cobalt,
  violet, coral, jade, sky), each with a deeper shade for text so it stays readable. Proper dark mode.
- **Type.** Newsreader (serif, for argument and claims) and Schibsted Grotesk (for labels and data),
  both OFL and self-hosted, no third-party requests.

## What is real and what is not

Soundings, quotes, sources and research items are Edition Zero output (`runs/edition_zero.json`),
lightly copy-edited. The "Nvidia board reinstates Huang" packet was left out: it came from satire.
Thread start dates, knot counts and the past knot dots are **illustrative**: the thread store
that would supply them isn't built yet.
