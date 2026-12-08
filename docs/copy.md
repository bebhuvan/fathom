# Pry's interface copy

**Status: applied 8 Dec 2026 (DECISIONS.md #48).** Every word Pry itself writes on the site, as it
was and as it is now. Article data (headlines, summaries, quotes, questions) is not here; nor are
the long essays (About's body, the RSS letter). The words live in `web/src/components/vocabulary.ts`
where they are shared, otherwise in the page that uses them.

Where a name was a real judgement call there are two options, the one applied first. To switch,
change the word in `vocabulary.ts` (or the page named) and run `pnpm verify` in `web/`.

## How Pry talks

1. **Say what the reader gets, not how Pry made it.** "The last three days, a line at a time", not
   "short items from the last 72 hours, each linked to where it came from".
2. **No mechanism talk in labels.** Cut "the sources we read", "each linked to its source", "one
   bears on the other". The one exception is trust: "drafted by one AI model and checked by
   another" and "checked word for word" stay, said once and plainly, because readers are owed them.
3. **Short, concrete, warm, never cute.** No puns, no marketing voice, no em-dash flourishes, no
   "delve", no lists of three for rhythm.
4. **Sentence case** for Pry's own headings. **Indian English** spelling (the site is en-IN).
   **Numerals** for numbers ("3 long reads").
5. **Keep the time marks** (1′ 10′ 20′ months); the words beside them say plainly what is there.
6. **A label needs no key.** If a word needs a sentence under it to make sense, change the word.
7. **Empty states say what is true, briefly.** "No news yet", not a paragraph on why.

## Names (judgement calls)

| Where                         | Was                            | Now (applied)                    | Other option              | Why                                                                                                |
| ----------------------------- | ------------------------------ | -------------------------------- | ------------------------- | -------------------------------------------------------------------------------------------------- |
| Tagline (titles, feed, app)   | India and the world, from the primary record and the best independent writers | India and the world, read at the source | India and the world, from the primary record | Half the length; says the same thing |
| Motto (masthead top line)     | Sorted by how long you have.   | Sorted by how long you have.     | For a minute, or an evening. | Kept: plain, and it explains the 1′ 10′ 20′ marks                                               |
| 20′ section                   | All the way down               | **Our stories**                  | All the way down          | A first-time reader cannot guess what "all the way down" holds. "Our stories" says it: Pry's own reporting |
| 10′ section                   | Worth the time                 | Worth the time                   | Long reads                | Kept: plain and inviting                                                                           |
| 1′ section                    | What's new                     | What's new                       | The news                  | Kept                                                                                               |
| Months section                | Questions we follow            | Questions we follow              | Open questions            | Kept                                                                                               |
| Home, left of What's new      | Most carried                   | **Widely reported**              | Everyone has it           | Says what it is; "carried" is trade jargon                                                         |
| Home, right of What's new     | Only one of our sources had it | **Easy to miss**                 | Reported once             | Says why you would read it, in three words                                                         |
| Research section and page     | Research nobody covered        | **Research few have noticed**    | Research nobody covered   | True (we only know the blogs we read), and kinder to the ear                                       |
| Home cover, margin            | Today, in three sittings       | **Today in brief**               | If you read one thing     | "Sittings" is a conceit; the sentence beside it already shows the three times                      |
| Story, the case               | What the evidence shows / The other side | **The case for / The case against** | For / Against | A pair that reads as a pair                                                                 |
| Story, section heading        | The test                       | **What would prove us wrong**    | The test                  | Says it; the word "test" stays on tags and the Tests page                                          |

## Masthead, navigation, footer

| Where                   | Was                                                     | Now                                     | Why                                   |
| ----------------------- | ------------------------------------------------------- | --------------------------------------- | ------------------------------------- |
| Contents, 1′ note       | 26 short items                                          | 26 items                                | "Short" is implied by a minute        |
| Contents, 20′ note      | 5 stories, all still hold                               | 5 stories, all still hold               | Kept                                  |
| Top-line nav (aria)     | More of the site                                        | Site                                    | Screen readers say "navigation" already |
| Skip link               | Skip to the page                                        | Skip to the content                     | The usual words                       |
| Footer closing line     | That is No. 004, for Tuesday 8 December 2026.           | That's all for No. 004, Tuesday 8 December 2026. | How a person signs off        |
| Footer, how it was made | How it was made: 1,234 sources checked · 456 items kept · 12 quotes checked word for word · 5 stories, each drafted by one AI model and checked by another. Writers are always named and linked, and quotes stay short so they never replace the original. | Made from 1,234 sources. Each of our 5 stories was drafted by one AI model and checked by another, and its quotes were matched word for word. Writers are always named and linked, and quotes are kept short. | A sentence, not a ledger |
| Footer nav (aria)       | More                                                    | Site                                    |                                       |
| Feed subtitle, app      | (the tagline)                                           | India and the world, read at the source |                                       |
| Story social card       | In their words, with the test that would prove it wrong | One claim, and what would prove it wrong | Also the card's alt text             |
| Question social card    | Every entry, what changed, and why                      | Followed for months, as the evidence comes in | No list of three                 |

## Home page

| Where                    | Was                                                                                         | Now                                                                          | Why                                  |
| ------------------------ | ------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------- | ------------------------------------ |
| Meta description         | No. 004, …: 5 stories worked through with the test that would prove each wrong, 26 short items from the sources, 3 long reads and 6 papers nobody else covered. | No. 004, Tuesday 8 December 2026: 5 stories of our own, 26 news items, 3 long reads and 6 new papers on India and the world. | What is in it, no mechanism |
| Cover (aria)             | Today in one sentence                                                                       | Today in brief                                                               |                                      |
| What's new, intro        | Short items from the last 72 hours, each in a line, each linked to where it came from.     | The last three days, a line at a time.                                       | The owner's main complaint           |
| What's new, note         | 26 items, the newest first · updated 11:22 IST                                              | 26 items · updated 11:22 IST                                                 | The order is visible                 |
| Widely reported, note    | How many of the sources we read carried each one                                            | The number is how many sources ran it.                                      | Still needed: it keys the big number |
| Easy to miss, note       | Reported by just one of the sources we read, newest first                                   | Only one source has run these so far.                                       | "So far" is the point                |
| Empty                    | Nothing has come in for this issue yet.                                                     | No news yet today.                                                          |                                      |
| End of list              | All 26 of What's new, by day, with the last 72 hours                                        | All 26 items, by day →                                                       |                                      |
| Worth the time, intro    | Long pieces worth an evening, opened with the writer's own first lines, and papers nobody covered. | Long reads worth an evening, and new research few have noticed.       | Cut the mechanism                    |
| Research, sub-heading line | Papers that no blog or newsletter we read has written about · all 6 papers                | New papers the blogs and newsletters have not picked up · all 6 papers       |                                      |
| Our stories, intro       | Our own stories: one claim each, the words it rests on, and the test that would prove it wrong. | Each makes one claim and says what would prove it wrong.                 | The one idea that matters            |
| Our stories, note        | 5 stories · 4 of 5 tests still hold                                                         | 5 stories · 4 still hold                                                     |                                      |
| Questions, intro         | Questions we follow for months, entry by entry. A line joins two when a source shows one bears on the other. | Questions we keep open for months and add to as the evidence comes in. Linked questions are joined by a line. | Plain |
| Questions, note          | 12 open · 9 connections · 2 moved today                                                     | 12 questions · 2 moved today                                                 | Fewer counts                         |
| Questions, unlinked      | Standing alone, for now                                                                     | Not yet linked to others                                                     |                                      |
| Questions, more links    | Also connected                                                                              | Also linked                                                                  |                                      |
| Questions, links         | All 12 questions · every connection, with its evidence                                      | All 12 questions · how they connect                                          |                                      |
| Story card, case         | What the evidence shows / The other side                                                    | The case for / The case against                                              |                                      |

## Item lists (What's new, home and page)

| Where               | Was                                                  | Now                                         | Why                           |
| ------------------- | ---------------------------------------------------- | ------------------------------------------- | ----------------------------- |
| Filter legend       | Show only one subject                                | Filter by subject                           |                               |
| Link to our story   | Full story →                                         | Our story →                                 | It is ours, not the full item |
| Link to question    | Ongoing question →                                   | The bigger question →                       |                               |
| Pulse caption       | One square per item, by the hour it came in          | Each square is an item, placed by the hour it arrived | |
| Page description    | 26 short items from the last 72 hours, from central banks, journals, analysts and independent writers. Each is a one-line summary that links to its source. | The last three days of news on India and the world, a line at a time: 26 items from central banks, journals, analysts and independent writers. | |
| Page note           | 26 items · last 72 hours · India time                | 26 items · the last three days · India time |                               |
| Page intro          | Short items as they come in from the sources we read. Each line is our one-sentence summary; the source is underneath. Nothing here is rewritten into a story. | The news as it comes in, newest first. Each line is our summary; follow it to the original. | |
| Key heading         | What the marks mean                                  | Who is speaking                             | Says what the marks tell you  |
| Key, last line      | "+2 more" expands to show every source that covered the same news. | "+2 more" lists the other sources that ran it. | |
| Page empty          | Nothing has come in yet.                             | No news yet.                                |                               |

## Story page

| Where                 | Was                                                                 | Now                                                          | Why                         |
| --------------------- | ------------------------------------------------------------------- | ------------------------------------------------------------ | --------------------------- |
| Facts, AI line        | Drafted by one AI model, checked by another                         | Kept                                                         | Owed to readers             |
| Quote link            | read it there / Read it there                                       | read the original / Read the original                        |                             |
| Section               | The case, and what is missing                                       | For and against                                              |                             |
| Empty case against    | Nobody has made the other case with evidence yet.                   | No one has made the case against with evidence yet.          |                             |
| Test heading          | The test                                                            | What would prove us wrong                                    |                             |
| Test line             | Every story names the event that would prove it wrong, and we check for it every day. | We check for it every day.                 | The heading says the rest   |
| Bigger question       | This story feeds a question we follow                               | The bigger question                                          |                             |
| …link                 | Follow the question: 4 entries so far                               | Read all 4 entries                                           |                             |
| How it was made       | How this was made: drafted by one AI model from the sources above, then checked by a second and revised; it passed. 3 of 3 quotes found word for word in their sources. 7 of 9 claims kept; 2 cut for want of evidence. Filed GP·001·01 in No. 001. | How this was made: one AI model drafted it from the sources above and a second checked it (and it was revised). All 3 quotes were found word for word in their sources. 2 of 9 claims were cut for lack of evidence. Reference GP·001·01, No. 001. | Sentences; "it passed" and "filed" were jargon |
| Next                  | Next in No. 001                                                     | Next story in No. 001                                        |                             |

## Questions, topics, connections

| Where                     | Was                                                                 | Now                                                       |
| ------------------------- | ------------------------------------------------------------------- | --------------------------------------------------------- |
| Meta line                 | Open since 28 Nov · 3 entries · Last moved 4 Dec                    | Followed since 28 Nov · 3 entries · latest 4 Dec          |
| …empty                    | No entries yet                                                      | no news yet                                               |
| Timeline: OPENED          | We started following this                                           | We began following this                                   |
| Timeline: SURPRISE        | A test was triggered                                                | Something unexpected                                      |
| Timeline: CORROBORATED    | Supported by new evidence                                           | New evidence for it                                       |
| Questions page intro      | Questions we keep open for months. Each gathers the stories, sources and tests that bear on it, entry by entry. Grouped here by topic. | Questions we keep open for months, grouped by topic. Each grows as the evidence comes in. |
| Questions page note       | 12 open · 2 moved today · 9 connections                             | 12 questions · 2 moved today                              |
| Ring box                  | A line joins two questions when a source shows one bears on the other. Numbered: moved today. | A line joins two questions where one bears on the other. Numbers mark those that moved today. |
| …link                     | Open the connections map →                                          | See every connection →                                    |
| Question, empty so far    | Nothing has moved this question yet. We opened it because the sources we read keep circling it; the first entry appears here when one of them moves it. | Nothing new yet. We follow this because our sources keep coming back to it. |
| Question, timeline head   | Entry by entry                                                      | What has happened                                         |
| Question, timeline end    | The next entry goes here when a source moves this question. We don't add entries to fill the page. | The next entry will appear when something happens. |
| Question, aside           | Where it sits                                                       | Related questions                                         |
| …empty                    | No source has linked this question to another one yet. When one does, the line appears here and on the connections map. | Not linked to another question yet. See how the others connect. |
| Question description      | …: [question] No entries yet.                                       | …: [question]                                             |
| Topic back link           | ← Topics                                                            | ← All questions                                           |
| Topic, empty Lately       | Nothing new on this subject in the last 72 hours.                   | Nothing new on this in the last three days.              |
| Connections intro         | Every question we follow, on one ring, grouped by topic. A line joins two questions only when a source shows that one bears on the other. A sparse map is shown sparse. | Every question we follow, grouped by topic on one ring. A line joins two where one bears on the other; the list below gives each reason. |
| Connections, empty        | No source has connected two questions yet.                          | No two questions are linked yet.                          |
| Connections (aria)        | The ring                                                            | The map of questions                                      |

## Tests, research, past issues, search, 404, offline

| Where                  | Was                                                                 | Now                                                       |
| ---------------------- | ------------------------------------------------------------------- | --------------------------------------------------------- |
| Tests intro            | Every story we work through comes with a test: the thing that would prove it wrong. We check each one every day, and when one trips, we say so here and on the story. | Every story we write names what would prove it wrong. We check each one daily, and if one fails, we say so here and on the story. |
| Tests description      | Every story Pry works through names the evidence that would prove it wrong. … | Every story Pry writes names what would prove it wrong. … |
| Tests legend           | Show tests by state                                                 | Filter by result                                          |
| Tests row              | For the story X · watching Y                                        | From the story X · watching Y                             |
| Tests, empty filter    | No test is in this state.                                           | None right now.                                           |
| Tests, foot            | None has tripped yet. Tests that trip stay on this page, marked, with the source that tripped them. | None has been proved wrong yet. If one is, it stays on this page, marked, with the evidence. |
| Research intro         | New papers from journals, working-paper series and preprint servers that no blog or newsletter we read has written about yet. For each: the question it asks, what it found, and why that matters. Every one links to the paper itself. | New papers from journals and research institutes that the blogs and newsletters have not picked up yet, each with what it found and why it matters. |
| Research legend        | Show only one subject                                               | Filter by subject                                         |
| Past issues intro      | Each issue is a day's reading, kept as it was published. The tests on its stories keep being checked after the day is over. | Every issue as it was published. We keep checking its stories' tests after the day is done. |
| Past issues, link      | Open this issue →                                                   | Read this issue →                                         |
| Past issues, list head | All the way down                                                    | Our stories                                               |
| Issue, how it was made | 1,234 sources checked · 456 items kept · 300 filtered out as noise or repeats · 12 quotes checked word for word · 5 stories drafted, each challenged by a second AI model. | We read 1,234 sources and kept 456 items, setting aside 300 as noise or repeats. 5 stories were drafted by one AI model and challenged by another, and 12 quotes were checked word for word. |
| Issue, pulled          | Stopped before publishing                                           | Dropped before publishing                                 |
| Search status          | Everything we have published: 23 stories, 12 questions, …           | Across 23 stories, 12 questions, … and 80 news items.     |
| 404 title / h1         | Not on file / Not on file.                                          | Page not found / Nothing here.                            |
| 404 text               | That page isn't here. It may have moved, or the link may be wrong. Try search, or start from one of the three speeds. | This page doesn't exist. It may have moved, or the link may be mistyped. Try searching, or start from today's issue. |
| Offline text           | This page was not saved on this device, so we cannot show it without a connection. Pages you opened before are kept, and each one says when it was saved. Nothing here is shown as current when it is not. | This page isn't saved on this device. Pages you have opened before are, and each says when it was saved. |
| Three-speed key (aria) | Three speeds                                                        | Three ways in                                             |
| Key, 1′                | 26 short items, each linked to its source                           | 26 items, a line each                                     |
| Key, 10′               | 3 long reads and 6 papers nobody else covered                       | 3 long reads and 6 new papers                             |
| Key, 20′               | 5 stories, each with the test that would prove it wrong             | 5 stories, each with what would prove it wrong            |
| About description      | What Pry is: what the primary record and the best independent writers said, sorted by how long you have, with their own words and the test that would prove our reading wrong. | What Pry is, how it is made, and who makes it. |

## Kept as they were

Still holds / Under pressure / Proved wrong; "We are wrong if …"; What they found. / Why it matters.;
Moved today; Latest; Show all 26; and one other / and others; 12+; Past issues; About; Search; If
you are new to this; In their words; The story so far; Where topics cross; The long view; What we
watch; the offline banner; the About and RSS essays. Each already reads as a person would say it.

## For the v24 mock-up (not applied; `design/v24/` belongs to another session)

| Mock-up string                                       | Proposed                                       | Other option          |
| ---------------------------------------------------- | ---------------------------------------------- | --------------------- |
| Moved lately                                         | Lately                                         | Recently moved        |
| Waiting for evidence                                 | Still waiting                                  | Nothing yet           |
| Followed, but no source has moved them yet. Each gets its first entry when one does. | We follow these, but nothing has happened yet. | |
| Tomorrow's issue, without coming back for it         | Read Pry in your feed reader                   | Tomorrow's issue, in your feed reader |
| Every story Pry writes arrives in your feed reader: Readwise Reader, Feedly, NetNewsWire, Inoreader, any of them. No account, no email address, nothing to unsubscribe from. Add this address to your reader: | Add this address to any feed reader, such as Feedly, Inoreader, NetNewsWire or Readwise Reader, and every new story will come to you. You need no account and no email address. | |
| Read later in Readwise Reader · or another app       | Save to Readwise Reader · Share                | Save for later: Readwise Reader · another app |
| Asked: (paper question label)                        | The question:                                  | drop the label        |
| Why it matters                                       | Why it matters (kept)                          |                       |
| Latest entry                                         | Latest                                         |                       |
| turning (question status)                            | shifting                                       | may be turning        |
| (build.py's rewritten questions intro) Each gets an entry when a source moves it. | (drop; the new web intro already says this) | |

Note for the mock-up: `build.py` finds the home questions intro by its old first sentence ("Questions
we follow for months, entry by entry."). That sentence is now "Questions we keep open for months and
add to as the evidence comes in.", so the substitution will stop matching until the pattern is updated.
