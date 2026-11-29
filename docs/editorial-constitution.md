# Fathom Editorial Constitution & Signature Format (*The Glossed Page*)

## 1. The Standard
Fathom is not a breaking-news wire and not an AI link-summarizer. It is an **editorial intelligence ledger** built around two simultaneous speeds — **The Stream** (today's verified developments) and **The Ocean** (compounding multi-month memory, historical situating, and primary data) — blending institutional working papers and central banks with independent essayists.

---

## 2. Five Non-Median Curation Principles

1. **Tension & Context Over Consensus Mush:**
   Grouping four articles that repeat the same take produces filler. Multi-source packets earn a **Glossed Leaf** when primary figures collide with popular narrative, institutional rules meet ground-level friction, or historical precedent reframes today's move.
2. **Silence Over Forced Symmetry ("Null-Default"):**
   We never ask LLMs to invent cute analogies or fake "both-sides" boxes. Contrast frames, historical `[CTX]` origin notes, plotted SVG figures, and cross-thread connections all default to `null` unless backed by verified evidence.
3. **Disproportionate Silence (*Unheard*):**
   Mainstream feeds amplify whatever is already trending. Fathom actively surfaces Tier-1 research (`NBER`, `BIS`, `Fed`, `ECB`, `RBI`, `CEPR/VoxEU`, `ICRIER`, `Bruegel`, `RePEc`, `OpenAlex` OA journals) with high empirical density and minimal blogosphere overlap, set down verbatim in numbered lines.
4. **Creator-Respect & Non-Substitution:**
   Independent writers' words hang in the margins (`<= 240 chars` and `<= 15%` of post length; `<= 160 chars` with explicit lock badges on paywalled previews) and never solo a Sounding (`allow_solo_sounding` is restricted to Tier-1 public institutions). Long-form essays in *Opening Lines* are introduced strictly by the writer's own verbatim opening sentence (`<= 280 chars`) with zero AI summary replacement.
5. **Falsifiable Memory (*Tripwires* & *Running Threads*):**
   Every claim carries its own empirical exit condition (**Tripwire** + **Watching** dataset), stored in SQLite and re-checked as new evidence arrives. Routine corroboration folds silently into `corroborating_count`; real shifts append a `TWIST`, `MIND_CHANGED` (`prior_view → revised_view`), or `SURPRISE_TRIGGERED` node.

---

## 3. Native Formats (`v11` Glossed Page + Ocean Atlas)

1. **Glossed Leaf (Stream — Multi-Source Synthesis):**
   - **Thread Bar:** Governing question, recorded shift ticks, and what moved today.
   - **Left & Right Margins:** 100% substring-verified verbatim quotes with pedigree glyphs (Central Bank ■, Research/Analyst ◆, Independent ●, Essayist ○) and provenance badges (`PDF ✓`, `Paywall 🔒`, `Abstract`).
   - **Center (`Claim + Mechanism + Contextual Contrast + Figure + Tripwire`):**
     - `Claim` (1 adjudicated thesis sentence with `[idx]` citations)
     - `Mechanism` (2–3 plain-English sentences unpacking the causal plumbing and verified Wikipedia/Wikisource `[CTX]` origin history when load-bearing)
     - `Contextual Contrast` chosen strictly from `Headline / Context`, `Today / History`, `Surface / Depth`, `Gain / Cost`, `Promise / Practice`, `Claim / Catch`, or single-sided `[label, null]` with an honest open note, or omitted
     - `Figure Gloss` (`290px` zero-fill SVG plotted strictly from numbers literally present in the margin quotes; no honest figure → no figure)
     - `Tripwire` (`Holding` / `Strained` / `Tripped` + exit condition + monitored release)
   - **Footer:** Direct source links, `[CTX]` origin documents, OpenAlex intellectual lineage, and cross-family verified `Connected threads`.
2. **Unheard (Stream — Disproportionate Silence):**
   - Numbered verbatim facsimile lines from Tier-1 abstracts/speeches, paired with the independent-blog overlap meter, OpenAlex precursors, and a 1-sentence plain-English stakes note.
3. **Opening Lines (Stream — Slow Reads):**
   - Zero LLM prose: the writer's own verbatim opening sentence(s) (`<= 280 chars`), read time, and direct link.
4. **The Ocean (`atlas.html` — Field Guides, Running Threads & Connections Atlas):**
   - Force-settled network of Running Threads joined only where an adversarial two-family court (`Nemotron` Proposer vs. `MiniMax` Hostile Skeptic) verified concrete crossings, backed by OWID / World Bank Tufte scoreboards and unified hybrid search (`FTS5` + PDF page chunks + packed `float32` vectors + cross-encoder reranking).
