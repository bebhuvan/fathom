# Fathom Post-Op Context & Evidence-Backed Curation Audit (2026-12-04)

## 1. Strategic Context & Product Evolution (For Post-Op Record)

### Origin vs. What Fathom Morphed Into
- **Original spark (superseded):** Fathom began with the idea of building a *"Techmeme for India."* Early into exploration, it became clear that a pure regional news-wire clone is unnecessary—though specific Techmeme mechanics (tight same-story link clustering, zero-fluff 1-line factual deltas, outbound-link convergence) remain worth borrowing.
- **Current identity & North Star:** Fathom has evolved into an **eclectic, high-signal curation magazine / blog app**. Rather than chasing commodity breaking news, it curates across a wide intellectual range—macroeconomics, statecraft, AI/computing, energy, biology/science, history/law/institutions, demography, culture, and philosophy—foregrounding **underappreciated primary and independent voices**:
  - Individual domain blogs (`smallweb` cohort, technical/practitioner blogs)
  - Independent Substacks and essay magazines (*Works in Progress*, *Asimov Press*, *Aeon*, *Noema*, *Palladium*, etc.)
  - Working papers and preprints (`NBER`, `arXiv`, `RePEc`, `bioRxiv`, `OpenAlex` OA journals)
  - Think tanks and central bank research (`RBI`, `CSEP`, `ICRIER`, `CEEW`, `CEPR/VoxEU`, `Bruegel`, `BIS`, `Fed`, `ECB`)
- **Editorial blend ("Two Speeds + Context & Connections"):**
  1. **Here and now (*The Stream / Today's Log*):** A crisp, eclectic pulse of new empirical findings, policy moves, and sharp arguments happening right now.
  2. **Depth & nuance (*Soundings / Glossed Leaves, Unheard Research, Opening Lines*):** Multi-source synthesis where primary evidence and independent thinkers collide, paired with overlooked primary research and unspoiled long-form essays.
  3. **Context & Connections (*The Ocean*):** Situating stories in historical/institutional context (`[CTX]` origins, literature lineage) and surfacing genuine structural connections across topics over time.
- **Concurrent work note (2026-12-04):** Another session expanded the source cohort in `fathom/ingest/cohort.py` to **255 live sources** (`245` RSS feeds + `10` OpenAlex streams: `56` Tier-1, `59` Tier-2, `140` Tier-3 including `6` `MICROBLOG_RADAR`), all present in `data/fathom.db` (`3,693` ingested items).

---

## 2. Executive Assessment of the Current Curation Mechanism

### What Is Genuinely Strong (Keep)
1. **Epistemic provenance & creator-respect architecture (`fathom/guards/`):** Explicit `AccessState` contracts (`OPEN_FULL_PDF`, `OPEN_FULL_TEXT`, `ABSTRACT_ONLY`, `PAYWALLED_PREVIEW`, `STUB_OR_NOISE`), proportional indie quote caps (`<= 240` chars and `<= 15%` of body; `<= 160` chars on paywalled previews), and blocking solo Soundings on Tier-2/3 writers (`epistemic_guard.py:102-108`) are rare, principled guardrails.
2. **Cross-family adversarial verification (`fathom/desk/composer.py`, `fathom/memory/connections.py`):** Pairing an NVIDIA Nemotron writer/proposer against a MiniMax (`exclude_family`) critic/skeptic, combined with `audit_draft_epistemics` (`epistemic_guard.py:120`) and `web/src/data/collection.ts` build-time quarantine, prevents unread-abstract table hallucinations (`abstract_overreach`) and unverified quotes from shipping.
3. **Orthogonal taxonomy design (`fathom/catalogue.py`):** Separating `region_lens` (`india`, `china-asia`, `us-eu`, `global`) from the 8 subject domains (`EC`, `GP`, `AI`, `EN`, `SC`, `HI`, `SO`, `VA`) is the right conceptual model for an eclectic magazine with an India lens rather than an India-only silo.

### Where the Mechanism Breaks Down in Practice (Measured Against Live Data)
Auditing `data/fathom.db` and the three compiled editions in `data/site_cache/editions/` (`2026-11-28`, `2026-12-03`, `2026-12-04`) reveals a sharp gap between the R&D blueprint (`docs/algorithms-and-rubric.md`) and what the pipeline actually selects and publishes:

| Subsystem | Intended Behavior | Actual Measured Output (`2026-12-04`) | Primary Root Cause |
|---|---|---|---|
| **Edition Freshness** | Daily new insight signals (`Signal 4` novelty) | `4/5` Soundings from Dec 3 re-published on Dec 4; `pkt-96e54387fb` published in all 3 editions (`SO·001·02`, `SO·002·05`, `SO·003·06`) | `fathom/signals/packets.py` never excludes `published_leaves` or prior `accession_ledger` items |
| **The Stream (`stream.json`)** | Eclectic mix of blogs, Substacks, think tanks, papers | `20/26` working papers (`12` RePEc, `6` arXiv, `2` NBER), `2/26` RBI routine auctions, **`0/26` indie blogs or Substacks**; `23/26` single-source | `stream.py:184` slices `all_factual[:180]` by raw `published_ts DESC` with no per-source cap (`117/180` are working papers) + double Tier-1 boost (`+0.80`) |
| **Domain Classification** | 8 clear domains; `VA` (*Varia*) only as low-confidence escape valve | **`49.5%` (`509/1,028`)** of `decision_scores`, **`4/6` Soundings**, and `9/26` Stream items labeled `VA` | `GEMINI_API_KEY` is unset (`0` `gemini-decision-1` calls) and `packets.py:199` passes `max_live_calls=0`; fallback regex in `catalogue.py:118-162` misses `"AI"`, `"coding"`, `"emissions"`, `"recession"`, `"permitting"` |
| **Running Threads & Connections** | Living multi-month memory ("The Ocean") | **`0/6` Soundings** matched to a thread (`0/13` across all 3 editions); **`12/13` threads empty** (`0` nodes); **`1` connection** total | Bug in `edition_builder.py:270-274` drops `"centroid"` on re-match; 13 static threads in `field_guides_init.json` are too narrow for an eclectic magazine |
| **Outbound Convergence** | "$0 Twitter replacement" surfacing what indie writers link to | Finds `5–8`-blog convergences (`metr.org`, `anthropic.com`, `.pdf` reports), then **drops them on the floor** | `outbound_convergence` is unused by `packets.py`, lacks a recency window (surfaces 2017 Transformer paper & Wikipedia), and has `0` references in `web/src/` |
| **Opening Lines ("Long Reads")** | Unspoiled long-form essays | **`0/6` actual standalone essays** (picked `[AINews]` digest, YouTube/Spotify podcast header, illustration post, 4m news brief, 2013 crosspost, MR pointer) | `PROMO_OR_ROUNDUP_RE` (`decisions.py:29`) & `is_link_dump` (`char_len < 3500`) miss long digests, crossposts, pointer posts, and podcast transcripts |
| **Margin Quotes & Unheard** | Grounded verbatim quotes & overlooked research | `VA·003·02` quotes Noahpinion's pet rabbit dying; `003·R2` leaks raw prompt keys into `question`; `003·R3` prints *"The document does not state..."* | `_best_fallback_quote` (`composer.py:325`) blindly picks `sents[0]` with zero relevance check; `compose_unheard` accepts non-JSON / empty-PDF stubs |
| **Feed & PDF Ingestion** | Full text & verified PDFs across 255 sources | **`477/500` (`95.4%`)** Tier-1 paper items locked at `ABSTRACT_ONLY` (`443` never tried); **`14` feeds lose `80–100%`** to `STUB_OR_NOISE`; `11` feeds `HTTP 403` | Sequential `max_pdfs_per_run` cap in `orchestrator.py:360` starves `arXiv`/`bioRxiv`/`OpenAlex`; summary-only RSS (`owid`, `aeon`, `ecb-blog`, `bruegel`, `icrier`) lacks HTML fetch; `XKDR` (`8,374` avg chars) killed by `newsletter.*issue` regex |

---

## 3. Detailed Evidence Ledger

1. **Inter-edition repeats (`data/site_cache/editions/edition-2026-11-28.json`, `12-03.json`, `12-04.json`):**
   - `pkt-96e54387fb` (*"Regret Nudges Move Retirement Advice Only for Those Who Underestimate Longevity"*) shipped as `SO·001·02`, `SO·002·05`, and `SO·003·06`.
   - `pkt-df16064a8b`, `pkt-62d338ee03`, and `pkt-b0e6176b55` shipped identically in both `12-03` (`002`) and `12-04` (`003`), and `pkt-1ccccdea5f` (`12-03`) re-ran as `pkt-340da3f646` (`12-04`) over the same two working papers.
   - `e9121512c90ed9d4` (*eLife* lysine acetylation) shipped as `001·R2`, `002·R1`, and `003·R1`.
2. **Packet coherence & crosspost inflation (`fathom/signals/packets.py:359`, `edition-2026-12-04.json`):**
   - Across `8` composed packets (`6` `READY` + `2` `HELD` in `needs_eye_queue.json`), Beat Analyst had to discard `13 / 27` (`48.1%`) companion items because `packets.py:359` admits companions via `if logit > -3.8 or c_val >= 0.41` (an `OR` gate where broad topic cosine overrides negative cross-encoder rerank scores).
   - `VA·003·01` grouped `sw-simonwillison` (*"Three LLM inflection points in twelve months"*) with `sw-braddelong` (*"CROSSPOST: SIMON WILLISON: Three LLM Inflection Points..."*), mistaking a literal crosspost for independent corroboration.
   - `EC·003·03` lost `3` of `4` sources in Beat Analyst (`kept=1, dropped=3`) and shipped a single RBI speech as a multi-source Sounding; `5 / 6` Soundings in `12-04` collapsed into one-sided `[label, null]` contrast boxes.
3. **Fallback quote & Unheard defects (`edition-2026-12-04.json`):**
   - `VA·003·02` (`RECEIPT [2]`, Noahpinion): `'This Thanksgiving weekend, I unfortunately suffered a great loss…my sweet rabbit Giggles passed away at the age of 10, due to an ear infection.'` (`composer.py:759` -> `_best_fallback_quote` -> `sents[0]`). `RECEIPT [1]` truncated mid-phrase at `'modernizes planning, permitting, and'`.
   - `Unheard 003·R2`: `question` contains raw newline-delimited prompt keys (`\n\nfinding: ...\n\nwhy_it_matters: ...\n\nverbatim_quote: `).
   - `Unheard 003·R3`: `finding` reads `'The document does not state the reserve movement in the provided text.'`
4. **Silent source attrition (`data/fathom.db`):**
   - `100%` of ingested items marked `STUB_OR_NOISE` for `ecb-blog` (`16/16`), `owid` (`13/13`), `icrier` (`11/11`), `bruegel` (`10/10`), `rbi-bulletin` (`10/10`), `aeon` (`21/21`), `sub-asteriskmag` (`16/16`), `sub-theken` (`14/14`), and `sw-xkdr` (`15/15`, killed by `access_classifier.py:43` `newsletter\s*[-–#]?\s*issue\s*\d+` despite `8,374` avg chars); `80–94%` lost for `fred-blog` (`15/16`), `fed-speeches` (`14/15`), `ceew-india` (`11/12`), `sub-chartbook` (`19/21`), `atlanta-fed` (`12/15`).
   - `11` feeds return `HTTP 403` (`boe-underground`, `terencetao`, `metropolitanreview`, `sub-semianalysis`, `acoup`, `cryptographyengineering`, `pedestrianobservations`, `schneier`, `sub-scholarsstage`, `sw-seanheelan`, `sw-surfingcomplexity`), `10` of which currently have `requires_proxy = 0`.

---

## 4. Prioritized Evidence-Based Recommendations

1. **P0 — Enforce Inter-Edition Novelty & De-Duplication (`fathom/signals/packets.py`, `fathom/signals/stream.py`):**
   - Exclude any `item_id` or `packet_id` already recorded in `published_leaves` or `accession_ledger` (`SOUNDING`, `UNHEARD`, `OPENING_LINE`), plus apply a rolling vector novelty penalty (`1 - max_cos_against_published_leaves_90d`) and crosspost/near-duplicate filter (`cosine >= 0.88` or `CROSSPOST:` title prefix).
2. **P0 — Rebalance `stream.json` Around Source Diversity & Outbound Convergence (`fathom/signals/stream.py`):**
   - Cap pre-selection per feed *and* per feed family (`repec-nep-*`, `arxiv-*`, `rbi-*`) before slicing candidates so Tier-1 preprint firehoses cannot crowd out `140` Tier-3 blogs and `59` Tier-2 desks.
   - Remove the double Tier-1 score bonus in Stream and introduce explicit provenance mix targets (e.g., converged multi-blog clusters, sharp indie/Substack dispatches, think tanks, and top primary papers) while blocking routine central-bank liquidity/underwriting auctions (`LAF`, `Variable Rate Repo`, `Underwriting Auction`) in `access_classifier.py`.
3. **P0 — Turn Outbound Link Convergence Into a First-Class Packet & Discovery Engine (`fathom/signals/packets.py`):**
   - Filter `compute_outbound_convergence` to links cited by recent posts (`<= 7–10` days), deduplicate `cited_by` by `source_id`, exclude reference/encyclopedia URLs (`wikipedia.org` / evergreen classics), and feed top converged external URLs directly into `assemble_edition_candidates` so 4–8 curated blogs debating the same report automatically form a Packet (and optionally fetch the converged target PDF/HTML). Surface `outbound_convergence` in `web/` as well.
4. **P0 — Fix Quote Fallback, Unheard Validation, and `Opening Lines` Essay Gate (`fathom/desk/composer.py`, `fathom/llm/decisions.py`):**
   - Replace `sents[0]` in `_best_fallback_quote` with sentence selection ranked by lexical/reranker overlap against `claim` (and strip trailing conjunctions on word-boundary snaps).
   - Validate `compose_unheard` fields (reject multi-key string bleed and `"does not state"` empty-text refusals).
   - Tighten `Opening Lines` to genuine essays (`char_len >= 3500`, low outbound-link density per 1k chars, exclude `\[ainews\]|crosspost|year in illustration|podcast|transcript|listen and watch`, and prefer `"lindy"` / `"arc"` half-life over `"pulse"` news briefs).
5. **P1 — Fix Domain Classification & `DecisionJudge` (`fathom/llm/decisions.py`, `fathom/catalogue.py`):**
   - Either configure `GEMINI_API_KEY` (and pass `router` with non-zero `max_live_calls` in `packets.py:198-199`) or classify candidates via embedding cosine against canonical domain descriptions / batched `fast_sieve` NIM calls instead of brittle 20-word regexes, and expand `_DOMAIN_PATTERNS` + beat mappings (`state-capacity -> HI`, standalone `AI`, `emissions/warming -> EN`, `recession -> EC`).
6. **P1 — Repair Running Threads & Add Emergent Thread Creation (`fathom/pipeline/edition_builder.py`, `fathom/memory/threads.py`):**
   - Fix `edition_builder.py:270-274` to recompute and pass `"centroid"` from surviving sources on re-match.
   - Add controlled **Emergent Thread Proposal** (mirroring `discover_emergent_varia_clusters`) when 3+ packets/clusters recur over 14–30 days outside existing threads, so *The Ocean* grows organically with Fathom's eclectic scope.
7. **P1 — Switch PDF Waterfall to Lazy Candidate-First Resolution & Rescue Summary-Only Feeds (`fathom/pipeline/orchestrator.py`, `fathom/ingest/`):**
   - Resolve PDFs lazily on top-ranked candidate packets and `Unheard` finalists (rather than burning `max_pdfs_per_run` sequentially during RSS ingest and stranding `arxiv`/`biorxiv`/`OpenAlex` at `ABSTRACT_ONLY`).
   - Add clean article HTML extraction for open summary-only RSS sources (`owid`, `aeon`, `asteriskmag`, `ecb-blog`, `fred-blog`, `fed-speeches`, `bruegel`, `icrier`, `ceew-india`), fix the `XKDR` regex false positive in `access_classifier.py:43`, and enable proxy routing on WAF-blocked feeds (`acoup`, `pedestrianobservations`, `schneier`, `terencetao`, `boe-underground`).
8. **P2 — Tighten Packet Companion Gate (`fathom/signals/packets.py:359`):**
   - Change `if logit > -3.8 or c_val >= 0.41` to require cross-encoder agreement (`logit > -2.5` or calibrated pair check), and if Beat Analyst prunes a multi-source packet down to 1 source (`kept == 1`), demote it to `Unheard` / `Stream` unless it qualifies as a true `solo_primary_silence` piece.


---

## 5. Verified Post-Overhaul Outcomes (2026-12-04 Live Run)

All recommendations above were implemented, regression-tested, and verified end-to-end against the expanded **332-source** roster (`281` + `51` Wave 2 open journals, working-paper feeds, tech/macro analysts, practitioner AI blogs, and India/South Asia voices) and the Astro public site (`pnpm verify`):

| Metric | Before Overhaul | After Overhaul (Verified Live) |
|---|---|---|
| **Healthy Sources** | `244 / 255` (`11` `HTTP 403`s; `26` new feeds un-ingested; `14` summary-stubbed) | **`332 / 332` (`100.0%` healthy, `0` failing feeds, `4,800` total items)** after TLS `http/1.1` ALPN fix, WP REST + HTML rescue, World Bank WDS JSON adapter, and Crossref ISSN fallback |
| **Inter-Edition Repeats** | `4/5` Dec 3 Soundings repeated on Dec 4; `pkt-96e54387fb` published 3× | **`0` repeated `packet_id`s and `0` repeated `item_id`s** across Soundings, Unheard, and Opening Lines |
| **Soundings Quality (`edition-2026-12-04`)** | `4/6` mislabeled `VA`; `48.1%` incoherent companion drop rate; `1/6` two-sided contrasts; `1/6` figures; pet-rabbit quote bug | **`6` READY Soundings** (`EC·003·01`, `EN·003·02`, `AI·003·03`, `GP·003·04`, `VA·003·05`, `EN·003·06`), **`0%` incoherent drops (`2/0` on all 6)**, **`4/6` two-sided contrasts**, **`3/6` verified SVG figures**, 100% claim-grounded quotes |
| **Overlooked Research (`Unheard`)** | `0–1` full PDFs (`23` total in DB); prompt-bleed & `"does not state"` refusals | **`12 / 12` backed by `OPEN_FULL_PDF`** (**`321` resolved PDFs** in DB across *NBER*, *BIS*, *Fed FEDS & IFDP*, *World Bank*, *JMLR*, *arXiv*, *RePEc NEP*, *PLOS*, *bioRxiv/medRxiv*, *OpenAlex*), zero boilerplate/refusal leaks |
| **Long Reads (`Opening Lines`)** | `0 / 6` standalone essays (picked `[AINews]` digest, YouTube header, crosspost) | **`8 / 8` genuine essays/analyses** (*Data For India*, *The Common Reader*, *Palladium*, *Z-Connect*, *Net Interest*, *Pedestrian Observations*, *Beyond Imitation*, *The Core*) |
| **Today's Log (`stream.json`)** | `20/26` working papers, `2/26` RBI auctions, `0/26` indie blogs/Substacks, `3` converged | **Balanced 26-entry wire** across Tier 1, Tier 2 (*Stratechery*, *Matt Levine*, *Verfassungsblog*, etc.), and Tier 3 indie writers, keyed by `cluster_id` with lexical alignment verification |
| **Ongoing Questions & Connections** | `0` Soundings matched to threads; `1` connection edge; `1` leaked held-back quarantine warning | **`3` Running Threads opened** in Edition 003, **`5` verified cross-question connections** across `9` Field Guides (`20` questions), **`0` quarantine warnings** |
| **Verification Suites** | — | Python offline suite: **`57` passed** (`unit` + `contract` + `stream/decisions`); `web` (`pnpm verify`): **`38/38` unit tests + `146/146` HTML/CSP/vocabulary output tests + `0` audit issues** |
