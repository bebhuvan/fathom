# v17 — the day book and the atlas, built for volume

Two more pages in the Catalogue system (see `../v16-catalogue/NOTES.md`). Same tokens, type and colour rules.
Open the HTML files directly. The first, small-scale versions are kept as `daybook-v1.html` and `atlas-v1.html`.

Bhuvanesh's brief for the second pass: both pages will accumulate a great many items over time and must be
designed for that, and stay very visual.

## `daybook.html` — updates only

A museum's day book logs every object coming in or going out; Fathom's logs every change to the collection.

- **Year ribbon:** one square per day for the last 52 weeks, darker for busier days. Today is outlined.
- **The day's composition:** the total, then one band split by kind of update. The band is also the filter:
  tap a kind to show only that, tap more to add. A thin bar under it splits the day by class.
- **Two views.**
  - *Digest* (default): "What matters today" first (new objects as coloured tiles, conditions set or strained,
    anything withdrawn), then "On the threads" (updates grouped by thread, busiest first; the top six
    open, the rest folded into one line each), then rare items and opening lines in their own sections.
  - *Log*: every entry as a dense numbered row (running day-book number, kind, class, update, source).
- **Search and class chips** work across both views.
- **Small quoted text** gets a full soft highlight instead of the half-height stroke, which reads as
  strikethrough at small sizes.
- Rejected: one long chronological stream with a big visual per entry (the first version). It does not survive
  forty updates a day.

## `atlas.html` — the connections

Rejected: drawing every connection at once (the force-directed blobs of v12–v14, and the first version's arc
shelf). Both become unreadable past a few dozen threads. The atlas now works in layers instead:

1. **How the collection grew:** objects accessioned per month, stacked by class.
2. **The stacks:** every thread as a thin spine, one shelf per class. Height is objects held; faded spines have
   not moved in 90 days; a black cap means it is in today's drawer. Search, "moved in 30 days / dormant" and
   ordering (largest, most recent, A–Z). This view holds hundreds of threads; more simply wrap onto further rows.
3. **Neighbourhood:** one thread at the centre and the threads it has touched around it, line weight by how
   often they crossed. Click a neighbour to walk there; a trail records the path back. A card lists every
   connection with its reason, plus how many more threads lie one step further.
4. **Between classes:** a grid of crossings between subjects, summed. Pick a square for its strongest crossings.

## Real vs illustrative

Real: every quote, source, link, figure and coverage score; the four 001 objects; the withdrawn story.
Illustrative and labelled: the year's volume, the extra day-book rows on other threads (they carry no quotes or
figures), and in the atlas every thread apart from today's four, all counts, dates and connections. Reasons are
hand-written for about two dozen connections; the rest say only how often they crossed.
