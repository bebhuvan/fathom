# Fathom — Architecture, Prose Pipeline & V1 Readiness (`v1.0-rc1`)

> **Read this first in any new session.** This document records Fathom's Stream + Ocean product architecture, live-verified V1 prose pipeline, anti-hallucination & creator-respect guarantees, source ingestion lanes, and adversarial audit hardening.

---

## 1. The Thesis: "The Stream & The Ocean"

News aggregators swim in the raging current of *now* with total amnesia: yesterday's headline vanishes, multi-month policy battles reset to zero every morning, primary working papers go unread, and deep essays are drowned out by hot takes.

Fathom pairs **two speeds on one calm typographic canvas (`v11` — The Glossed Page)**:
- **The Stream (`site/index.html`):** Today's high-friction developments synthesized into **Glossed Leaves** (center synthesis framed by the writers' own verbatim words in the margins, honest contextual contrasts, quote-verified SVG figures, and falsifiable **Tripwires**), alongside **Unheard** (verbatim primary research with minimal blog coverage) and **Opening Lines** (long essays introduced strictly in the authors' own opening sentences).
- **The Ocean (`site/atlas.html`):** Compounding **Field Guides**, **Running Threads** (`OPENED` / silent `CORROBORATED` fold / `TWIST` / `MIND_CHANGED` recording `prior_view → revised_view`), stateful **Tripwire Re-Evaluation**, an **Adversarial Cross-Thread Connections Atlas**, and unified **Hybrid Ocean + Stream Search**.

---

## 2. V1 Prose & Memory Pipeline Architecture

1. **Multi-Lane Sanctioned Ingestion (`fathom/ingest/`):**
   - **Institutional & Open Science:** 19 Tier-1 feeds (`NBER`, `RBI`, `Fed FEDS Notes`, `NY Fed Liberty Street`, `ECB`, `CEPR/VoxEU`, `BIS`, `Bruegel`, `ICRIER`, `RePEc NEP-DEV/INT/CBA/MON/ENE`) + `Cloudflare Engineering & Radar` + 6 `OpenAlex` journal streams (*MIT International Security*, *IMF WP*, *JEP*, *Brookings Papers on Economic Activity*, *Energy Policy*, *eLife*).
   - **Independent Craft:** Curated `smallweb.blog` analytical writers + all **40 zero-overlap Substacks** (`Chartbook`, `Apricitas`, `The Overshoot`, `Net Interest`, `The Diff`, `ChinaTalk`, `Pekingnology`, `SemiAnalysis`, `Works in Progress`, `Statecraft`, `Asimov Press`, `Asterisk`, `The Core`, `Capitalmind`, etc.) fetched politely via `ETag`/`If-Modified-Since` (`304 Not Modified`) and split-lane `SUBSTACK_PROXY_URL` batching.
   - **Bluesky & Mastodon Link Radar (`data/radar_accounts.json`):** Native `.rss` / `/rss` feeds from primary researchers ingested strictly as `MICROBLOG_RADAR` — excluded from `items_fts` and prose synthesis, used purely to surface converged outbound PDFs/charts early.
   - **WAF-Gated Think Tanks (`workers/email_ingest/worker.js` + `fathom/ingest/email_drop.py`):** DMARC/DKIM-authenticated Cloudflare Email Routing Worker turning newsletter alerts from `PIIE`, `AEI`, `Brookings`, `Carnegie India`, `CSIS`, and `MERICS` into clean `email-*` JSON drops without touching WAFs or CAPTCHAs.
   - **3-Tier PDF Waterfall (`pdf_waterfall.py`):** `%PDF-` magic-header validation across Direct Institutional → OpenAlex OA → Unpaywall REST API (`v2`), extracted via local `pdftotext -layout` (`25ms`) → `baidu/paddleocr` for scanned pages → selective finalist `nemotron-3.5-super-vl-120b-a12b` Markdown table transcription.
2. **Epistemic Provenance & Creator-Respect Guards (`fathom/guards/`):**
   - Every item carries an enforced `EpistemicContract` (`OPEN_FULL_PDF`, `OPEN_FULL_TEXT`, `ABSTRACT_ONLY`, `PAYWALLED_PREVIEW`, `STUB_OR_NOISE`).
   - Deterministic Substack paywall-cliff rules + `nemotron-3.5-bolt-e4b` + `ising-calibration-1.5-31b` (and optional `gemini-decision-1`) stamp accurate `paywall-lock` / `pdf-verified` / `abstract-only` icons.
   - **Hard Creator-Respect Rules:** Tier-2/3 independent writers **cannot** solo a Sounding (`allow_solo_sounding=False`), quotes are capped at `<= 240 chars` and `<= 15%` of article length (`<= 160 chars` on paywalled previews), and `Opening Lines` uses zero AI summarization.
3. **4-Pass Glossed-Leaf Desk (`fathom/desk/composer.py`):**
   - **Pass 1 (Beat Analyst & Modality Quarantine):** `nemotron-3.5-super-vl` prunes unrelated Frankenstein sources, quarantines `SPECULATIVE_OR_RUMOR` items, selects an honest contrast lens from the 6-pair menu (`Headline/Context`, `Today/History`, `Surface/Depth`, `Gain/Cost`, `Promise/Practice`, `Claim/Catch`, single-sided `[label, null]`, or `null`), and extracts `0..2` concepts to unpack.
   - **Pass 2 (Pull-Based Situating):** Queries Wikipedia REST + English Wikisource primary treaties/acts (`origins.py`, gated by `nemotron-3.5-rerank-8b` `logit >= -3.2`) and OpenAlex `referenced_works` (`literature.py`).
   - **Pass 3 (Lead Writer):** `nemotron-3-ultra-550b-a55b` (guided by positive exemplars in `data/golden_exemplars.json`) drafts `claim`, `mechanism`, `contrast_pair`, `figures`, `tripwire` (`condition` + `watching`), and verbatim `receipts`.
   - **Pass 4 (Epistemic/Figure Verifier + Hostile Cross-Family Critic):** `audit_draft_epistemics` checks `[1, 3]` multi-citations, blocks unread `ABSTRACT_ONLY` table/regression hallucinations, and verifies 100% substring fidelity; `verify_and_render_figure` drops any figure whose numbers are not literally in the margin quote; `minimaxai/minimax-m3.1-flash` audits factual precision, downgrades forced contrast pairs, and evaluates `tripwire` as a forward-looking falsifier. Only `READY` (`PASS` + 0 violations) Leaves ship to `latest_edition.json`; `NEEDS_EYE` drafts hold in `needs_eye_queue.json`.
4. **Living Memory, Tripwires, Earned Connections & Hybrid Search:**
   - **Tripwires (`threads.py`):** Re-checked against new thread evidence (`HOLDING` → `STRAINED` → `TRIPPED` + `SURPRISE_TRIGGERED` node).
   - **Connection Court (`connections.py`):** Cross-family Proposer (`Nemotron`) vs. Hostile Skeptic (`MiniMax`) adjudicates candidate thread crossings; Atlas edge weight = count of independent verified crossings.
   - **Hybrid Search (`search/engine.py`):** Injection-safe `FTS5` (with exact positional `bm25()` column weights across `items_fts`, `document_chunks_fts` PDF pages, `thread_nodes_fts`, and `published_leaves_fts`) + packed IEEE-754 `float32` vector cosine (`nemotron-3.5-embed-8b`) + RRF + `nemotron-3.5-rerank-8b`.

---

## 3. Adversarial Audit Hardening Log (2026-11-28)

All 18 findings from the independent hostile security, epistemic, and data-pipeline audit were resolved and locked down with regression tests:
- **C1 (1996 OpenAlex Title Collision):** Disabled `expects_pdf` on `bis-speeches`, restricted title-fallback OA lookups to `WORKING_PAPER`/`ACADEMIC_JOURNAL`, stripped stopwords, required `>= 0.80` recall / `>= 0.65` Jaccard, and enforced `abs(pub_year_diff) <= 2`. Purged the contaminated 1996 Brookings chunks from `bis-speeches` in `data/fathom.db`.
- **C2 (PDF Text Truncation on Re-Ingest):** `_upsert_item_and_chunks` now reconstructs `document_chunks` on subsequent re-ingests without synthetic `[ABSTRACT p.1]` tags, and repaired existing `OPEN_FULL_PDF` rows in `data/fathom.db`.
- **C3 (`READY`-Only Promotion & Unconditional Triage):** `edition_builder.py` gates thread/tripwire/crossing mutations and `latest_edition.json` strictly to `READY` leaves (quarantining `NEEDS_EYE` in `needs_eye_queue.json`), and `triage.py` writes `edition["soundings"] = approved` unconditionally even when `[]`.
- **C4 (Email DMARC Auth, UTF-8 MIME & SSRF Guard):** Added `fathom/ingest/net_guard.py` blocking private/loopback/link-local/metadata IPs across direct requests and HTTP redirects; enforced `dmarc=pass`/aligned `dkim=pass` + UTF-8 byte-array QP/base64 decoding in `workers/email_ingest/worker.js`; enforced `email-*` `source_id` namespacing in `email_drop.py`.
- **H1–H6 & M1–M5:** Re-classified all custom-domain Substack `"Read more"` cliffs in `fathom.db` as `PAYWALLED_PREVIEW` (`paywall-lock`); blocked solo indie Soundings (`H2`); hardened `[1, 3]` citation parsing, non-`…` fallback quotes, and polish-failover `writer_spec` tracking (`H3`); hardened `figures.py` sign/Euro-comma/`NaN`/year checks (`H4`); fixed positional `bm25()` `UNINDEXED` weights and per-PDF chunk RRF deduplication (`H5`); added legacy `body_markdown` fallback + `DOMParser` SVG sanitization in `renderer.py` (`H6`, `M5`); made `packet_id`, `thread_nodes`, and `thread_crossings` content-deterministic (`M1`); fixed `indicators.py` TTL comparison (`M2`), thread centroid invalidation (`M3`), and read-only SQLite + shared rate-limiter hardening in `server.py` (`M4`).
