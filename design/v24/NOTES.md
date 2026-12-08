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

## Measured

- Desktop home: 11,444px before, 11,587px now. The quick list fell by about two-thirds, but the
  slower 10′ and 20′ sections took that space back, which is the point of the pace.
- Phone home: 20,260px before, 17,406px now.
- To make the desktop page shorter as well, put 20′ in two columns from the fourth story on.

## Not tried yet

- The typeface trial (Newsreader against less common serifs such as Piazzolla). It needs font files
  downloaded, so it waits for a go-ahead.
- Inner pages beyond what the shared stylesheet changes: one page-title style for all of them, and
  question pages that show what is being watched instead of "No entries yet".
- Sentence case for Pry's own headlines.
