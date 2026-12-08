# v24: signature moves (8 Dec 2026)

A mock-up of the design review's "signature moves", built on top of the real site, so they show on
today's content and nothing else changes. `build.py` copies `web/dist`, lays `v24.css` over the
site's own stylesheet, adds `v24.js` (the phone bar), and makes a few markup edits. Run it from the
repository root after building the site, then start the `pry-v24` preview (port 4331). The live
design runs beside it as `pry-web` (port 4321). `shots/` has before-and-after pictures.

## What it tries

1. **Pace.** Each speed is set at its own tempo, so the depth shows rather than being described.
   - **1′** is a ticker: one column, tight rows, the source line and "and 5 others" on one line, no
     holes left by uneven rows.
   - **10′** is a single column led by the writer's first lines.
   - **20′** gives each story a row of its own, larger, with its test.
2. **The margin keeps time.**
   - Each section's mark (1′, 10′, 20′, months) stays pinned in the margin while you read that
     section, and gains the section's name once it is pinned.
   - Clock times hang in the margin in 1′, reading minutes in 10′ and story numbers in 20′. So the
     margin always says how long or how late.
   - The pin is plain CSS (sticky); the name appearing only when pinned uses a newer browser feature
     (scroll-state queries). Browsers without it show the mark alone.
3. **Italic has two jobs:** other people's words (quotes, writers' first lines) and the time marks
   and the name. Section titles, day names, questions, story summaries and "What they found" are
   upright now.
4. **The test is one object everywhere:** a heavy rule, the state, then "**We are wrong if** …".
   Every story on the home page now shows its test, read from the story's own page.
5. **Phone.**
   - A slim bar slides in once the masthead has scrolled away. On the home page it is
     `Pry. 1′ 10′ 20′ months` and names the section you are in; on other pages it carries the
     sections.
   - A story starts with its title, and its facts follow on one line.
   - Subject filters scroll sideways instead of wrapping.
6. **Fixes from the review, done here so the mock-up is fair:**
   - "Show all" now hides the rest of What's new (the rule never matched, because the checkbox
     comes after the list).
   - Items under Most carried or Only one source aren't repeated in the list.
   - "Moved today" no longer repeats the chains.
   - The story page's gutter is fixed: its sections set `gap`, which narrowed the column gap from
     56px to 14–20px.
   - Curly quotes and apostrophes throughout.
   - "and N others" instead of "+N more · names…".
   - A plain-paper bar (a frosted-glass blur was tried and dropped: it is a stock trope, and the text
     behind it showed through).
   - Smooth page changes (cross-document view transitions, no script).
   - A visible keyboard focus outline.
   - A smaller masthead on inner pages.

7. **Sources clearly named** (after the phone review). Pictures: `shots/10-` and `shots/11-`.
   - Under every headline, a line of its own says who published it, in ink: "**The
     Conversation**". In What's new, "and 5 others" joins that line. The old grey line that mixed
     the subject and the source is gone; the subject is still read out to screen readers.
   - Tried first, then dropped at the owner's call: the source *before* the headline, like a
     newspaper dateline ("**The Conversation** — Gadi Eisenkot …"). It pushed the news back.
   - Where the source's name already carries the writer's ("Schneier on Security (Bruce
     Schneier)"), the writer shows beside it in grey. The data holds no other writers' names yet;
     a separate piece of work is adding them to the pipeline.
   - The little shapes before each source (diamond, triangle and so on) are dropped; one small ring
     in the subject's colour stays.
   - Papers lead with **what they found**, set as the headline. The journal and the question go
     above it, small (the question marked "Asked:"), and "Why it matters" sits under a thin rule.
   - In the long reads, the title and source step back (smaller, regular weight, softer ink) so
     the writer's own first lines lead and the two read as the quote's caption.
8. **Phone, less chrome.**
   - The issue's contents are four short rows, each a jump to its section: the mark, the
     section's name, and how much is in it ("1′ What's new, 26 short items"). A single row of
     marks alone was tried and dropped: without words, `1′ 10′ 20′ months` reads as a puzzle.
   - The clock times go; the day heading says enough. "Latest" stays.

9. **The case for and against, as a pair** (home page and story pages). Picture: `shots/12-`.
   - One rule spans both halves and a hairline divides them; on phones they stack.
   - Each label is in the bold sans used for "We are wrong if", with a mark: a filled dot for
     what the evidence shows, a hollow one for the other side. Claim, case and test now read as
     one argument in three parts instead of one column of similar text.
   - The lead story's eyebrow loses its internal ID ("AI·004·01"); its summary is a step smaller,
     an intro rather than a second headline.
10. **Questions we follow, by what has happened to them.** Pictures: `shots/13-`.
    - **Moved lately**: each question that has an entry, newest first, with that entry's headline
      and note hung off it on a short rule, its date in the margin (as the times are in 1′), and
      "2 entries · followed since 28 Nov · linked to 2 others". A question whose view is shifting
      says "turning".
    - **Waiting for evidence**: the rest, quieter, two columns on desktop, each with its subject
      and the date it was opened.
    - The chain diagram is gone from the home page; each question shows how many others it is
      linked to, and the connections page keeps the full map. The diagram drew attention to the
      links while saying nothing about what had happened, and on phones it became a long ladder.
    - Read from `data/site_cache/threads.json`, which the home page did not use before. This
      lengthens the phone page (the entries' notes); measured below.

11. **Read later, and following by feed.** Picture: `shots/14-`.
    - Under each long read and paper card, one quiet line: "Read later in Readwise Reader". It is a
      plain link to the save address Readwise documents (`wise.readwise.io/save?url=`), so no
      outside script loads and Pry learns nothing about the reader.
    - Instapaper documents no such link (only a signed-in API), so it is not guessed at. Where the
      browser has a share menu (phones), the line adds "or another app", which opens that menu:
      Instapaper, Notes, Messages, whatever the reader has.
    - The end of the home page says how to follow Pry in a feed reader, with the feed's address
      and a Copy link (which selects the address if copying is refused). The footer's "RSS feed",
      which opened raw XML, now reads "Follow in a feed reader" and leads there.
    - The feed (`/feed.xml`) carries Pry's own stories only; What's new and the long reads are not
      in it. Worth deciding before this goes live.

12. **The new copy** (DECISIONS 48, `docs/copy.md`). The mock-up is built from the live site, so it
    now uses the rewritten words ("Widely reported", "Easy to miss", "Our stories", "The case
    for / against"). Its own strings follow the copy deck's proposals: "Recently moved", "Still
    waiting", "Latest", "shifting", "Save to Readwise Reader · Share", "The question:", "Read Pry
    in your feed reader". (Earlier items in these notes use the old names.)

## Measured

- Desktop home: 11,444px before, 11,587px now. The quick list fell by about two-thirds, but the
  slower 10′ and 20′ sections took that space back, which is the point of the pace.
- Phone home: 20,260px before, 17,406px with the first moves, 16,972px with the source before each headline, 16,992px with it under, 18,952px with the questions' latest entries.
- To make the desktop page shorter as well, put 20′ in two columns from the fourth story on.

## The typeface trial: Newsreader or Piazzolla

The corner label has a switch, remembered across pages; `?face=piazzolla` in the address does the
same. Pictures: `shots/5-` to `shots/9-`.

**Piazzolla** is by Huerta Tipográfica, designed for newspapers, under the SIL Open Font License.
The files came from Google Fonts' repository (`ofl/piazzolla`, downloaded 8 Dec 2026). They were cut
to the same Latin characters as the site's Newsreader files, with fontTools 4.69.1 and brotli 1.2.1,
the versions `draw-logo.py` pins. They live in `fonts/`, with the licence. Like Newsreader, it
changes its shapes with size (optical sizes 8–30) and has weights 100–900, upright and italic.

For it:
- It is less common, so it does not look like every other site made this year.
- It has a sturdier, newspaper texture that holds up on phones.
- Its italic is firmer, so quotes read as quotes rather than as decoration.
- It is lighter: 157 KB for upright and italic, against 279 KB for Newsreader, which frees about
  120 KB of the 320 KB font budget.

Against it:
- Its letters are taller, so it needs scaling to 94% to match Newsreader's size.
- It sets the minute mark loose ("10 ′"); fixed here by pulling the mark in.
- Its apostrophes sit a little loose in running text (Anthropic’s).
- Its thin italic at display sizes is less delicate than Newsreader's, so the large 1′ 10′ 20′
  marks lose some of their elegance.
- The logo is drawn from Newsreader's outlines: the live-type name changes with the switch, but
  adopting Piazzolla means redrawing the logo, icons and social cards with `draw-logo.py`.

Tuning done for the trial (Piazzolla only):
- A size adjustment of 94%.
- Less tight tracking on large type.
- The minute mark pulled in.

## Not tried yet
- Inner pages beyond what the shared stylesheet changes: one page-title style for all of them, and
  question pages that show what is being watched instead of "No entries yet".
- Sentence case for Pry's own headlines.
