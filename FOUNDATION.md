# Fathom — Architecture, Three-Speed Taxonomy & Curation Constitution

> **Read this first in any new session.** Fathom is an AI-first exploration and curation engine that ingests primary research, official institutions, think-tank and government briefs, independent writers, and high-signal news across **three temporal speeds** — without human bottlenecking, clickbait, or unread-document hallucinations.

---

## 1. Identity & The Three-Speed Taxonomy

News aggregators swim in the raging current of *now* with total amnesia: breaking items drown out deep analysis, primary working papers and peer-reviewed studies go unread, and multi-month policy or technological questions reset to zero every morning.

Fathom organizes curated intelligence into **three explicit temporal speeds** (mirrored 1:1 in the Astro public site and `data/site_cache/*.json`), backed by **Living Memory** (*Questions we follow* and *Connections*):

1. **Speed 1 — `fast` ("What's new · A minute" → `stream.json`):**
   - **What belongs here:** In-the-moment developments from curated general and beat news websites (`NEWS_WIRE`), fast central-bank and institutional releases, and sharp analyst/indie dispatches within a **72-hour rolling window** (gracefully widening to 7 days only when fewer than 12 vetted items exist).
   - **Mechanics:** Same-event / shared-URL clustering, primary-first link ordering (`■` Institution → `▲` Research → `◆` Analyst/News → `●`/`○` Indie), and 1-line zero-slop factual deltas (`cluster_id`-keyed).
   - **Guardrail:** Unreviewed preprints (`arXiv`, `bioRxiv`, `medRxiv`) do **not** enter Speed 1 solo — they surface there only when converged by `>= 2` non-preprint or radar sources.
2. **Speed 2 — `slow` ("Worth the time · Ten minutes"):**
   - **2A — Long reads (`slow_read` → `opening_lines`):** Medium and long-form essays, magazine features, and practitioner deep dives (`char_len >= 3,200`, `arc` or `lindy` half-life), introduced strictly by the writer's own verbatim opening sentence (`<= 280 chars`) and accurate `read_minutes` computed from full document length (`char_len / 1200`), with zero AI summary replacement.
   - **2B — Research nobody covered (`slow_research` → `unheard`):** Overlooked primary research across **peer-reviewed diamond/gold OA journals, institutional working papers, preprints, think-tank briefs, government/parliamentary briefs, central-bank research, and empirical reports**, ranked by empirical density and low blogosphere overlap (`max_blog_overlap`), with verified `%PDF-` extraction wherever available.
3. **Speed 3 — `deep` ("All the way down · Twenty minutes" → `soundings` + `threads` + `network`):**
   - **Glossed Leaves (`soundings`):** Multi-source synthesized stories where primary evidence, empirical reports, and independent thinkers collide — drafted by `Nemotron-3-Ultra` and audited by `MiniMax-M3.1-Flash` (cross-family hostile critic) with 100% substring-verified verbatim receipts, quote-verified SVG figures, null-default contextual contrasts, and a daily-checked falsifiable **Test** (*Tripwire*). Pure commodity news-wire items can join as `Headline / Context` evidence, never solo or anchor a Sounding.
   - **Living Memory (`threads.json` & `network.json`):** Multi-month **Ongoing Questions** (`OPENED` / silent `CORROBORATED` fold / `TWIST` / `MIND_CHANGED` / `SURPRISE_TRIGGERED`) connected only across edges proven by the 2-family Adversarial Connection Court.

---

## 2. Governed 8-Domain Taxonomy + Orthogonal Geography Lens

Subject domain and geography are strictly orthogonal: an RBI working paper is `EC` (`Economy`) + `region_lens="india"`, never forced to choose between "India" and "Economics".

| Code | Slug | Name | Scope |
|---|---|---|---|
| `EC` | `macro-markets` | **Economy** | Central banks, inflation, sovereign debt, labor, trade balances, financial plumbing |
| `GP` | `geopolitics-statecraft` | **Geopolitics** | Alliances, conflict, sanctions, export controls, maritime chokepoints, defense |
| `AI` | `ai-computing` | **AI & Computing** | Frontier models, semiconductors, cybersecurity, software systems, formal math proofs |
| `EN` | `energy-minerals` | **Energy & Minerals** | Power grids, critical minerals, solar/nuclear hardware, climate science, decarbonization |
| `SC` | `science-biology` | **Science** | Life sciences, neuroscience, medicine, physics, chemistry, peer-reviewed clinical studies |
| `HI` | `history-institutions` | **History & Institutions** | Economic/military history, law, courts, bureaucracy, procurement, state capacity |
| `SO` | `society-demography` | **Society** | Demography, household surveys, longevity/retirement, fertility, migration, education, cities |
| `VA` | `varia` | **Other** | Cross-disciplinary essays & open inquiry (automatic fallback when confidence `< 0.45`) |

- **Orthogonal Geography (`region_lens`):** `"india"` | `"china-asia"` | `"us-eu"` | `"global"`, plus boolean `india_lens`.
- **Zero-Bloat Emergence (`discover_emergent_varia_clusters`):** Models cannot invent ad-hoc tags during daily runs; `VA` items only propose a new canonical domain at `>= 8` items across `>= 3` sources (`cos >= 0.56`, `< 0.55` overlap, capped at 12 domains).

---

## 3. Declarative Source Architecture & arXiv/Preprint Policy

- **Single Source of Truth (`data/sources.json`):** All curated RSS/Atom feeds, OpenAlex OA journals, WordPress REST JSON feeds, World Bank OKR DSpace 7 working papers, and Bluesky/Mastodon/HN/Techmeme link-radar feeds live in `data/sources.json` (`schema_version = 2`), synchronized non-destructively into `data/fathom.db` (`fathom sources sync-db`) and governed by [docs/source-rubric.md](docs/source-rubric.md).
- **arXiv & Preprints Policy (`format_kind = "preprint"`):** Unreviewed preprints (`arXiv`, `bioRxiv`, `medRxiv`) are retained for early frontier discovery but **strictly gated**:
  - Excluded from Speed 1 (`stream.json`) unless converged by `>= 2` non-preprint/radar sources.
  - Excluded from solo `solo_primary_silence` Soundings in Speed 3.
  - In Speed 2B (`unheard`), preprints require verified `OPEN_FULL_PDF`, `information_gain >= 1.85`, are capped at `<= 2` per edition, and are explicitly labeled `Preprint (unreviewed)` — ensuring peer-reviewed OA journals, institutional working papers, think-tank briefs, and government reports lead Speed 2B.

---

## 4. Epistemic Provenance, PDF Waterfall & Creator-Respect Invariants

1. **Sanctioned Multi-Lane Ingest (`fathom/ingest/`):**
   - Direct/proxied RSS/Atom (`ETag`/`304`), WordPress REST JSON (`wp_json`), World Bank OKR DSpace 7 JSON (`worldbank_okr_json`), OpenAlex OA (`openalex` with 365-day rolling window and Crossref fallback), and DMARC/DKIM-authenticated Cloudflare Email Routing (`email_drop`) for WAF-gated think tanks (`PIIE`, `AEI`, `Brookings`, `CSIS`). Never bypasses WAFs, CAPTCHAs, or paywalls.
   - **3-Tier PDF Waterfall (`pdf_waterfall.py`):** `%PDF-` magic-header validation across Direct Institutional / DSpace 7 bitstreams → OpenAlex OA → Unpaywall REST API (`v2`), parsed via `pdftotext -layout` → `baidu/paddleocr` → finalist `nemotron-3.5-super-vl-120b-a12b` Markdown tables.
2. **Enforced `EpistemicContract` (`fathom/models.py`, `fathom/guards/`):**
   - Every item carries `OPEN_FULL_PDF`, `OPEN_FULL_TEXT`, `ABSTRACT_ONLY`, `PAYWALLED_PREVIEW`, or `STUB_OR_NOISE`.
   - `audit_draft_epistemics` blocks unread-abstract `Table X`/`Appendix` hallucinations (`abstract_overreach`), enforces 100% substring fidelity on quotes, and `web/src/data/collection.ts` quarantines any held-back (`NEEDS_EYE`) material at build time.
   - **Creator Respect:** Tier-2/3 writers never solo a Sounding; quotes are capped at `<= 240 chars` and `<= 15%` of body (`<= 160 chars` on paywalled previews); *Long reads* use zero AI summarization.
3. **Canonical Editor-in-Chief Gate (`fathom/desk/editor_persona.py`):**
   - `MiniMax-M3.1-Flash` (`cross_family_critic`) embodies one shared editorial charter (`FATHOM_EDITORIAL_CHARTER`) across Stage-1 scoring, pre-composition slate selection for all three speeds (`stream`, `opening_lines`, `unheard`, `soundings_packets`), and post-composition homepage lead ordering, cutting PR churn, redundant wire rewrites, and incremental noise before `Nemotron-3-Ultra` drafts.
