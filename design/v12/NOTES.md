# v12: the glossed page, made to prove itself

Serve the `design` folder (`python3 -m http.server 8765 --directory design`) and open:

- `/v12/`: today's edition (front page, four leaves, Unheard, Opening lines, Method)
- `/v12/thread.html`: one thread followed over months ("India's development path")
- `/v12/atlas.html`: the connections diagram
- Add `?name=safina` or `?name=periplus` to any page to see the other shortlisted names in the wordmark.
- The **Dark** button in the masthead switches theme. Pages follow the system setting until you choose.

## What was wrong with v11

There were two critiques. One was mine. The other came from a separate reviewer who saw only the screenshots and files. The two agreed on most points.

1. **The front page said the same thing three times.** The sentence, the thread rows and the tripwire table each listed the four titles. The headline's coloured underlines and its "bank⁰¹;" superscripts still read as hyperlinks.
2. **The memory wasn't legible.** Each thread line was random ticks, like a barcode. A reader couldn't learn what any tick was. The real dates of every quoted source were in the data, but none of them were used.
3. **The glosses weren't glosses.** The quotes stacked at the top of each margin, away from the sentences they support. Two thirds of every margin was meaningless white space. On the phone, the quotes fell to the very end as a list, after the tripwire.
4. **Rigour was claimed, not shown.** The data already had real evidence of it: each source's pedigree (central bank, analyst, independent), its region (India or elsewhere), the challenger model's objections, and the story that was spiked. The page used almost none of it. "Holding · set today" was repeated eight times and told the reader nothing.
5. **The tripwire had only one state ever drawn.** Nothing showed what straining or tripping would look like.
6. **Unheard looked like a developer tool.** It used grey rounded code boxes with line numbers. It also showed each paper's first lines instead of its finding, even though the data held the key verbatim finding, with numbers.
7. **The connections page came from another product.** It had a grey desk, a white card with a drop shadow, a yellow pill and glowing clouds. Its labels collided.
8. **Smaller faults:**
   - The figures were tiny, with about 8px labels.
   - The same 40–50% bar appeared twice.
   - One quote was cut mid-sentence: "27% higher than in the".
   - Another carried a stray footnote digit: "20252".
   - The grey metadata failed contrast.
   - There was no dark mode.
   - India × world had no visual form at all.

What v11 got right, and v12 keeps: the white sheet; the claim in the centre with verbatim words in the margins; one colour per thread; the thread line opening each leaf; the contrast pair with labels chosen per story; the honest open side; the tripwire as its own block; and the counted method.

## The moves in v12

1. **The margins mean something.** The left margin holds institutions and analysts. The right margin holds independent writers. Both follow the pipeline's own pedigree tiers. An empty margin is now a finding, not a gap. For example, "No central bank, research paper or analyst desk on this story yet" (story 3), or "No independent writer has taken this up yet" (story 4).
2. **Each gloss is pinned level with the sentence that cites it** on desktop. A quote's number sits on the margin rule, like a manuscript's reference mark. Hovering any number lights up the quote, its citations, its figure caption and its dot on the thread line together. On the phone, the glosses come straight after the claim, before the contrast.
3. **The thread line is a real clock.** It shows months from the day the thread began, with today as a heavy bar. Thin ticks are the recorded changes, labelled *illustrative*. The numbered dots are the sources quoted on that leaf, placed at their real publication dates. On the front page all four threads share one clock, so you can compare at a glance how long each story has been followed.
4. **India × world has a constant device: "Voices".** Every story shows its sources split into India and Elsewhere, each with its pedigree mark. The marks are ■ central bank, ▲ research paper, ◆ analyst, ● independent writer, ○ essayist. This exposes a real pattern: three of today's four stories have no Indian voice. Each leaf header also says whether the story is about "India × world" or "World".
5. **The tripwire has four designed states.** Each is drawn as a wire between two posts:
   - *holding*: taut, in ink
   - *strained*: pulled down, in amber
   - *tripped*: snapped, in red
   - *retired*: dashed, in grey

   The front page explains all four and says plainly that all four tripwires were set today. Each leaf's tripwire now has a tinted body, a wire that draws itself across the top, a state ladder, *Watching* and a real *Latest reading* (a quoted number with its source and date). The thread page shows a placeholder tripwire that strains and is then retired.
6. **Rigour you can inspect.** Each leaf has "How this claim was made", which shows three things: the writer model's draft, the challenger model's actual objection, and the published sentence. All three are real. The thread page shows the draft and the published claim as tracked changes. The Method section draws one square for each of the 488 items read and states the story we **spiked**. It was a satire piece the pipeline read as news, and the challenger missed it.
7. **One type rule.** *Italic is always their words; roman is always ours.* That includes the Unheard findings and the Opening lines. Two typefaces only: the monospace is gone.
8. **The front page is a register, not a repeat.** It has one ink-only sentence and a small "How to read a leaf" diagram. Below that, a register has one row per story: title, thread clock, voices and tripwire.
9. **Every figure comes from words on the page.** Each figure carries the numeral of the quote it was drawn from.
   - India's growth against the world's, with the 0.6-point upgrade marked (RBI quoting the IMF)
   - The poverty line: 47.5 → 27.1 → 2.6%
   - Capex +118% beside output per hour +2%, on one shared scale
   - The 40–50% margin beside the unknown server life: "five years? Seven years?"
   - The four named data sellers
   - In Unheard: primary dealer subscription 65 → 54 → 58%, and 42 in every 100 pre-registered hypotheses with public results
10. **New thread page.** It has three lanes on one clock: our leaves, the sources quoted and the tripwires. Below them is "the record", newest first, set as a glossed page, and then the tracked-changes view.
11. **Dark mode.** The background is deep ink, not black. Every thread colour has a lighter partner. Everything is built on the same colour tokens.
12. **Connections, polished but not reinvented.** It is the same network diagram on the white sheet, with:
    - flat, faint topic fields, and no glow, card or shadow
    - labels that avoid collisions
    - rings on today's four threads, which link back to their leaves
    - keyboard focus
    - a scrollable diagram on the phone, with the list below it

## Second independent review, and what it changed

After the first build, a separate reviewer looked at the v12 screenshots and code. It found real problems, and they are fixed:

- **Story 1's tripwire was already met by its own evidence.** The condition was "the RBI keeps serving no single objective", while the latest reading beside it said the RBI is "seen as inconsistent". It now reads: extreme poverty rises again in the next official estimate, or the rupee steadies without more heavy dollar sales. Both can be measured, and neither has happened.
- **"About fifteen years" was not visible in any quote.** Marginal Revolution's own sentence ("lagged behind China but by only about 15 years") is now quoted. The 1978/1991 reasoning, which gives 13 years, was removed from our lines.
- **The mechanism no longer mentions the swap window or rate rises.** They are in the source, but not in any quote on the page.
- **"Poverty conquered" became "Poverty mostly conquered".** That is the source's word.
- **The Unheard RBI chart now starts at zero.** It had made 65 → 54 → 58% look like a collapse.
- **The coverage score is now explained in words:** "low similarity (0.25 of 1)", with a hover note.
- **Two comparison charts now say what they compare.** The growth chart notes that the world figure is calendar 2026 while India's is fiscal 2026–27. The productivity chart notes that it is a different measure from capex, drawn on the same scale only to compare size.
- **On the phone, each quote now sits straight after the sentence that cites it.** It no longer sits in a grouped block.
- **Design fixes:**
  - The register's Voices column says it in words: "India 2 · Elsewhere 2 / 1 institution · 3 writers".
  - The tripwire key is lighter.
  - The connections page has clearly different line weights, with weak links faded.
  - The Method legend shows the four story colours.
  - The spacing is tighter.

Not taken: moving "How to read a leaf" off the front page. It is the one place a new reader learns the format. A returning-reader version could hide it, but that needs remembering the reader, which this mock doesn't do.

## Rejected along the way

- **Hairlines drawn from each quote to its phrase.** Pinning plus hover-linking does the job without clutter.
- **A "For India: …" line on non-India stories.** It would have meant writing claims the sources don't make. The Voices device says "none yet" instead.
- **Numeric thresholds and "days held" on tripwires**, as the reviewer suggested. No source gives a threshold, and inventing one breaks the honesty rule. The *Latest reading* line uses only quoted figures.
- **A time-matrix connections page**, also suggested by the reviewer. The brief said to polish the network diagram, not reinvent it.
- **Numerals inside the lede sentence.** They read as stray marks. The register below numbers the stories instead.
- Everything already rejected stays out: balance beam or weights, Signal ⟷ Drag, dumbbells, the frame of publication names, drop caps, the grey desk with cards, the four-colour headline, cords and beads.

## The name

The wordmark is plain text in one element (`[data-name]`): Newsreader at 560 weight, optical size 72, beside a hairline and the edition number. Swapping the name means changing that text and nothing else. `?name=` previews the shortlisted names.

- **Safina** (6 letters) sets almost the same width as Fathom. Its rounded *S* and *a* sit well with Newsreader's soft serifs.
- **Periplus** (8 letters) is wider. The descender of the *p* gives it a strong shape. It also carries the right meaning: an Indian Ocean sailing log of ports and goods.
- Neither name needs a logo mark. The wordmark plus the edition number is the identity.

## Real or illustrative

- **Real, from `runs/edition_zero.json`:**
  - every quote, verbatim
  - every source name, author, date, pedigree, region and URL
  - every number in every figure
  - the challenger's objections and the draft claims
  - the Unheard findings and their coverage-overlap scores
  - the spiked story
  - all Method counts: 58 feeds, 51 answered, 488 items, 359 kept, 5 drafted and challenged, 1 spiked, 4 published
- **Hand-written for the mock:**
  - the claim and mechanism wording
  - the contrast labels and the lines under them
  - the short tripwire forms, *Watching* and *What moved today*
- **Illustrative, and labelled on the page with a hatched swatch:**
  - thread start dates and change counts, and where the change ticks sit
  - connected threads
  - the whole connections network
  - the thread page's entries before October 2026
  - the strained and retired tripwire states shown there
- **Quote edits:**
  - Two quotes are shortened with a marked cut ("[…]" or a leading "…"): Benedict Evans and the RBI directions.
  - The Overshoot quote drops a footnote marker ("2025²").
  - The Marginal Revolution and Noahpinion author names are left out because the feed does not give them.
  - The second Marginal Revolution passage is two consecutive sentences.
  - The Noahpinion quote is restored to its original lower-case "extreme". The pipeline had capitalised it.
  - A console check confirms that no piece is quoted for more than 280 characters in total.
  - A script confirmed that every other quote appears word for word in the stored source text, once curly quotes and dashes are normalised.

## Checked

- Headless Chromium, through the script in this session's scratchpad: desktop at 1440 wide and phone at 390 wide, for all three pages, plus dark mode.
- No console errors and no horizontal overflow at either width.
- The Content-Security-Policy allows nothing outside the site. Fonts are self-hosted (OFL).
- **Not checked:** Safari and Firefox rendering, screen-reader reading order, and print.
