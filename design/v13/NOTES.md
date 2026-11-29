# v13 — Bhuvanesh's review of v12, acted on

Serve the `design` folder (`python3 -m http.server 8765 --directory design`) and open `/v13/`,
`/v13/thread.html` and `/v13/atlas.html`. Single-file copies for phones are in `standalone/`.
Built on v12 (see `../v12/NOTES.md`); v12 is unchanged.

## What changed, and why

1. **Homepage: a lead, then the rest.** The one-sentence lede made four headlines blur into one
   (separated only by semicolons). Now there is a lead story (large headline, its claim, how long
   the thread has run, its tripwire) beside **the day's figure**: the lead's own evidence drawn
   large (extreme poverty 47.5% → 27.1% → 2.6%, from quote 2, Marginal Revolution). The other three
   stories follow as separate, clearly bounded entries, each with its number, colour rule, headline,
   what moved, and its tripwire. The figure is the only image on the page and it is real evidence.
2. **A voice from today.** One writer's verbatim words set large, with their name and link (ChinaTalk,
   quoted in story 04), so the homepage carries the writers too.
3. **Cut the "how to read a leaf" diagram.** Readers work it out from one leaf. Its one useful line,
   "Italic is always their words; roman is always ours", moved to the foot of the Method section.
4. **Cut the per-row timelines on the homepage.** At that size they were a barcode, mostly
   illustrative. Each story now says it in words ("Followed since Feb 2026 · 15 changes"). The full
   timeline stays where there is room: the top of each leaf and the thread page.
5. **Quotes with presence, on phones especially.** On a phone each quote now sits after the sentence
   it supports at near body size (20px), with a rule in the story's colour, hanging quotation marks
   and a proper byline (name in small capitals, then type and date). Desktop margins got slightly
   larger type and the same byline.
6. **Softer tripwires and a colour rule.** The tinted tripwire box is gone: it is a fine wire with
   two posts, plain text, and one word for its state. Colour now means only two things: which story
   (one colour per thread) and the tripwire's state (amber strained, red tripped). The tinted leaf
   header, the tinted thread-page box and the grey note panels are gone; notes use a dashed rule.
7. **"The thread at a glance" rebuilt as a chronicle.** One clock across the page. Our leaves stand
   above the line as flags (a stem from the leaf's date, a card with its date and headline; today's
   in the story's colour and linked). The tripwire runs along the line as one continuous wire: taut
   while it held, sagging while strained, dashed once retired, a new one set today. The sources land
   below the line on their real publication dates, with their names listed underneath. On phones the
   same chronicle reads downward, newest first.
8. **Leaf header restyled.** No tint: a coloured top rule, the large thin number, the thread, what
   moved, and "Voices" as one tidy line ("India 2 · Elsewhere 2" with source-type marks).
9. **Connections page, refined.** Today's four threads are in full colour with a ring; the rest are
   quieter tints. Topic names are set in italic serif. Lines between topics gather near each group's
   centre before leaving, so lines between the same two groups run together instead of crossing;
   lines touching today's threads are stronger. Hover or tap a line to read why the two threads are
   joined, right on the diagram. On phones the diagram is laid out for a tall screen (groups stacked,
   cross-topic lines routed along the sides) instead of a scrolled desktop view.

## Checked

Desktop (1440) and phone (390) for all three pages, plus dark mode: no console errors, nothing
spills sideways. The standalone files were opened on their own (fonts embedded; their content
security policy additionally allows embedded `data:` fonts, still no outside requests).

## Real vs illustrative

As in v12: quotes, dates, figures and counts are from Edition Zero; claim wording is hand-edited;
thread histories, change counts, earlier leaves, past tripwire states and the whole connections
network are illustrative and marked so on the page.
