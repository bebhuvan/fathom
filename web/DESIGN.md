# Design reference

The visual grammar of the public site, in words. The same thing is rendered with live data at
`/design/` (source: `src/pages/design.astro`). The direction is **Catalogue**, chosen in
`../design/v16-catalogue/` and refined in `../design/v19/`; read their `NOTES.md` for the reasoning
and what was rejected. If this file and the code disagree, one of them is a bug: fix it in the same
change.

## The idea

Fathom is a collection, not a feed. Each edition is a **drawer** with a permanent number; each story is
an **object** with an accession number that never changes; each long-running question is a **thread**.

## Colour

Colour has two jobs, told apart by form, plus the tripwire states. Never beige.

| Job             | Form                                           | Tokens (`src/styles/tokens.css`)                                                                                        |
| --------------- | ---------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------- |
| Catalogue class | Flat fields only: tabs, chips, bars, card tops | `--ec --gp --ai --en --sc --hi --so --va`, each with an `-ink` partner                                                  |
| Kind of source  | Washes under quoted words only                 | `--w-inst` (institutions, blue), `--w-res` (research, gold), `--w-ind` (analysts, independent writers, essayists, pink) |
| Tripwire state  | Lamps, seals, readout numbers                  | `--ok` Holding, `--warn` Strained, `--bad` Tripped                                                                      |

Class colours follow the pipeline's eight classes:

| Code | Class                       | Field    |
| ---- | --------------------------- | -------- |
| EC   | Macro & Markets             | mint     |
| GP   | Geopolitics & Statecraft    | lime     |
| AI   | AI & Computing              | lilac    |
| EN   | Energy, Grid & Minerals     | sky blue |
| SC   | Science & Biology           | teal     |
| HI   | History, Law & Institutions | apricot  |
| SO   | Society & Demography        | coral    |
| VA   | Varia                       | slate    |

Colour is never the only signal: a class always shows its code, and a source always shows its glyph.
Use a class tone with the classes `c-ec` … `c-va`; they set `--c` (field) and `--ci` (ink). Use a
provenance tone with `inst`, `res` or `ind`; they set `--hl` (wash) and `--wi` (wash ink).

Dark mode is the same design on deep ink: fields deepen, washes become full soft fields.

## Type roles

| Role        | Family                           | Use                                                          |
| ----------- | -------------------------------- | ------------------------------------------------------------ |
| Display     | Funnel Display                   | Headlines, sheet titles, figures (light weight for numerals) |
| Reading     | Funnel Sans, roman               | Our words: claim, mechanism, notes                           |
| Their words | Funnel Sans, _italic_, on a wash | Every quotation, always verbatim                             |
| Utility     | Spline Sans Mono                 | Accession numbers, dates, locators, labels                   |

**Italic and washed is always the writers' words. Roman is always ours.** Never set our own text in
italic, and never set a quotation in roman.

All three families are under the SIL Open Font License, self-hosted as Latin-subset woff2 in
`public/fonts/` (see the README there).

## Source glyphs

■ institution · ▲ research paper · ◆ analyst or think tank · ● independent writer · ○ essayist.
Defined once in `src/components/vocabulary.ts`.

## Accession numbers

`GP·001·01` = class · drawer · object. Sub-locators: `·q1` (quote), `·tw` (tripwire), `·p1` (plate).
Rare items are `001·R1`, opening lines `001·L1`, withdrawn stories `AI·001·X1`. They are assigned by
the pipeline and become addresses: `/objects/gp-001-01/`.

## Spacing and grid

- One spacing scale in 4px steps: `--s1` 4px, `--s2` 8, `--s3` 12, `--s4` 16, `--s5` 24, `--s6` 32,
  `--s7` 48, `--s8` 64, `--s9` 96, `--s10` 128.
- A page is a white **paper** on a cool grey **desk**. The paper has a 168px **margin column** for
  labels beside the reading column (120px under 1180px; gone under 860px).
- **Index tabs** hang off the right edge of the paper and link to its sheets; on phones they become a
  sticky sideways strip at the top.
- Sheets are separated by 128px (96px on phones). Each sheet opens with a rule, a light number and a
  title.

## Components

Each lives in `src/components/` and is shown at `/design/`.

| Component      | File                                | What it is                                                                                                          |
| -------------- | ----------------------------------- | ------------------------------------------------------------------------------------------------------------------- |
| Sheet header   | `SheetHeader.astro`                 | Rule, number, title, optional count and note                                                                        |
| Class chip     | `ClassChip.astro`                   | Code and class name on the class field                                                                              |
| Quote          | `Quote.astro`                       | Their words: glyph, italic, wash                                                                                    |
| Specimen card  | `SpecimenCard.astro`                | One object in a drawer: tab, accession, condition, headline, one quote, sources                                     |
| Tripwire panel | `WirePanel.astro`, `WireList.astro` | The one inked block: readout (set, strained, tripped) and each wire's condition, what we watch, and state           |
| Rare item      | `RareList.astro`                    | A primary document almost nobody covered: abstract in its words, our one line, a dial for the nearest blog coverage |
| Opening line   | `LinesList.astro`                   | A long read introduced only by its writer's first sentence                                                          |
| Colophon       | `Colophon.astro`                    | The pipeline's counts for a drawer, and withdrawn stories struck through with the reason                            |
| Thread list    | `ThreadList.astro`                  | Thread questions with class bar, status and counts                                                                  |
| Binder         | `Binder.astro`                      | The index tabs                                                                                                      |
| Drawer sheets  | `DrawerSheets.astro`                | A whole drawer: objects, tripwires, rare items, opening lines, colophon                                             |

On the object page: the reading (claim and mechanism with numbered reference pills that point to the
notes; pointing at a pill dims the other notes, in CSS), the contrast pair or its honest "left open"
state, the seal (condition), the tally, "how it was made", sources, and "where it sits". On the thread
page: the story so far, the chronicle (a vertical log), tripwires, objects, the reference indicator,
and connections with their evidence.

## Honesty rules

The build enforces what a machine can check (see `src/data/collection.ts` and the tests):

1. Quotes are verbatim and verified by the pipeline; an unverified quote stops the build.
2. Only stories passed as `READY` are published; anything else stops the build.
3. Numbers come only from sources. There is no figure renderer yet, so a story with a figure stops
   the build until one exists that plots only numbers present in the quotes.
4. Material from held-back or withdrawn stories is left out of threads, and the build says so.
5. Nothing on the public site is illustrative. Mock-ups and illustrative data stay in `../design/`.
6. Writers are always named and linked; quotes stay short so they never replace the original.
7. Every object page says its roman text was machine-drafted and challenged by a second model.
8. A saved offline copy always says it is a saved copy, with the date it was saved.

## Accessibility and speed

- One `h1` per page; landmarks (`header`, `main`, `nav`, `footer`); a skip link; visible focus.
- Respect `prefers-reduced-motion` and `prefers-color-scheme`.
- No inline styles or scripts (the Content-Security-Policy forbids them); per-item colour comes from
  classes, never `style=""`.
- Budget: under 50 KB of JavaScript per page (today about 2 KB); fonts subset; figures as inline SVG.
