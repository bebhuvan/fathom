# Fathom `v0.1` — Multi-Modal Curation, Living Memory & NIM Architecture

This document is the engineering reference for Fathom's Python curation engine (`fathom/`), designed for daily unattended execution without crawler blocks, rate-limit crashes, or unread-paper hallucinations.

---

## 1. End-to-End Architecture

```mermaid
flowchart TD
    subgraph Ingest["1. Ingest & PDF Waterfall (fathom/ingest/)"]
      RSS["Direct & Substack Proxied RSS\n(smallweb-rss.pages.dev)"] --> DB[("SQLite WAL\ndata/fathom.db")]
      OA["OpenAlex Journals & OA Repos\n(MIT Int'l Security, IMF WP, JEP)"] --> DB
      PDF["PDF Waterfall: pdftotext -> PaddleOCR -> Super-VL"] --> DB
      SIEVE["2-Stage Access & Satire Classifier\n(Lightning-30B + Ising-31B / gemini-decision-1)"] --> DB
    end

    subgraph Memory["2. Enrichment & Running Threads (fathom/enrich/ & fathom/memory/)"]
      OWID["OWID CSV + World Bank API v2\n-> Cached Series & Inline Tufte SVGs"] --> DB
      DB --> PKT["Recency & Provenance Packet Assembler\n(Multi-Source Tension + Solo PDF Silence)"]
      PKT --> THR["Running Threads ('The Plot')\nOPENED | CORROBORATED (Silent Fold) | TWIST | MIND_CHANGED"]
    end

    subgraph Desk["3. Two-Pass Editorial Desk (fathom/desk/)"]
      PKT --> ANA["Pass 1: Beat Analyst\n(Anti-Frankenstein Split + Pull-Concepts)"]
      ANA -->|"0..2 terms"| CTX["Reranker-Gated Wikipedia Origin Notes + OpenAlex Trail"]
      ANA & CTX --> WRI["Pass 2: Positive-Tuned Writer (Nemotron-3-Ultra)\nDriven by data/golden_exemplars.json"]
      WRI --> CRI["Pass 3: Epistemic Guard + MiniMax M3.1 Cross-Family Critic"]
      CRI --> EXP["Atomic Verified Export -> data/site_cache/*.json"]
    end
```

---

## 2. Anti-Hallucination Epistemic Provenance (`fathom/models.py` & `fathom/guards/epistemic_guard.py`)

Every item in `data/fathom.db` carries a verified **`AccessState`**, **`EvidenceDepth`**, and **`UIBadgeIcon`**:

| `AccessState` | `EvidenceDepth` | `ui_icon` | How It Is Proven | Downstream Synthesis Rule |
|---|---|---|---|---|
| `OPEN_FULL_PDF` | `FULL_DOCUMENT` | `pdf-verified` | `%PDF-` header verified + `>= 400` chars extracted into `document_chunks` (`abstract`, `intro`, `findings`, `table_md`, `conclusion`). | Authorized to cite methodology, internal tables, sample scope, and appendix caveats. Eligible for solo *Disproportionate Silence* Soundings. |
| `OPEN_FULL_TEXT` | `FULL_DOCUMENT` | `open-article` | Model-calibrated complete HTML/RSS article or central-bank speech (`has_paywall = 0`). | Full synthesis permitted; indie essays capped at proportional quotes (`<= 240` chars & `<= 15%` of body). |
| `ABSTRACT_ONLY` | `ABSTRACT_LOCKED` | `abstract-only` | `expects_pdf = 1` (journal/working paper), but direct & OpenAlex OA locations returned `403`/closed access. | **Epistemic Lock:** Wrapped in `[ABSTRACT_ONLY — FULL PDF NOT INGESTED]`; cannot run solo; `audit_draft_epistemics()` rejects any mention of internal `Table X` / `Appendix` absent from the abstract. |
| `PAYWALLED_PREVIEW` | `PREVIEW_LOCKED` | `paywall-lock` | Model-calibrated subscriber cliff (`paywall_prob >= 0.58`) or known hard-paywall source (*The Ken*). | **Paywall Lock:** Renders lock icon; quotes capped at `<= 160` chars; cannot run solo; never extrapolates behind the cliff. |
| `STUB_OR_NOISE` | `METADATA_ONLY` | `none` | Central-bank auction/tender notice, bare event stub, or `is_satire = 1`. | Excluded from `items_fts` and prose synthesis; outbound links still counted for URL convergence. |

---

## 3. Running Threads (*"The Plot"*) & Pull-Based Context Enrichment

1. **Running Threads (`fathom/memory/threads.py` & `data/field_guides_init.json`):**
   - Nested inside the 5 permanent **Field Guides** (*AI, Compute & State Power*, *Critical Minerals*, *The Grid & Industrial Transition*, *Chokepoints & Weaponized Networks*, *India in the World Economy*).
   - Each Thread is anchored by a **falsifiable question**, a plain-English `story_so_far`, and an empirical **Scoreboard + inline Tufte `<svg>`** from `indicators_cache`.
   - Incoming Soundings are classified into 4 strict state operations:
     - `CORROBORATED` (*Silent Fold*: increments `corroborating_count` without adding spine clutter),
     - `OPENED` (establishes baseline story & opening node),
     - `TWIST` (adds a Plot Twist node when a new constraint or surprise number lands),
     - `MIND_CHANGED` (records explicit `prior_view` → `revised_view` diff).
2. **Pull-Based Origin Context (`fathom/enrich/origins.py`):**
   - Pass 1 (`Beat Analyst`) identifies `0..2` technical terms or historical regimes *actually present* in the packet (`Mundell-Fleming trilemma`, `CBAM`, `Uncovered interest parity`).
   - Wikipedia summaries `< 150` chars are rejected, and candidates must clear `nemotron-3.5-rerank-8b` (`logit >= -3.2`) before entering `[CTX]`.
3. **Open Empirical Indicators (`fathom/enrich/indicators.py` & `data/indicators_catalog.json`):**
   - Pulls live CSVs from **Our World in Data** and JSON series from **World Bank Open Data API v2**, rendering zero-JS, dark/light CSS-variable-compatible `<svg>` charts.

---

## 4. Empirical Map of NVIDIA Build Models (`fathom/llm/registry.py`)

All endpoints run behind `NIMRouter`'s **28-RPM token bucket** and per-model circuit breaker:

| Role | Primary Verified Model | Latency | Fallback Chain & Notes |
|---|---|---|---|
| **Stage-1 Access/Paywall/Satire Sieve** | `nvidia/nemotron-3.5-lightning-30b-a3b` | `2.19s/batch` | `super_vl` → `bolt` (`bolt-e4b` uses `supports_json_object=False` because constrained JSON mode emits `[null]` on arrays; or `gemini-decision-1` when `GEMINI_API_KEY` is set) |
| **Borderline Paywall & Uncertainty Calibrator** | `nvidia/ising-calibration-1.5-31b` | `0.84–4.3s` | `minimax_critic` → `bolt` (`reasoning_effort: "low"`; resolves `0.25–0.80` borderline probabilities) |
| **Scanned PDF Page OCR** | `baidu/paddleocr` (`ai.api/v1/cv`) | `1.27s` | Reconstructs reading-order lines from bounding boxes; separate CV quota |
| **Fast Chart/Page Vision** | `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` | `1.89s` | `super_vl` (`enable_thinking: false`) |
| **Beat Analyst & Table -> Markdown VLM** | `nvidia/nemotron-3.5-super-vl-120b-a12b` | `0.58s` / `4.87s` | `lightning` → `minimax_critic` (`enable_thinking: false`) |
| **Embeddings (4096-d)** | `nvidia/nemotron-3.5-embed-8b` | `1.13s/batch` | `O(log N)` recursive batch bisection on `HTTP 422` safety false-positives |
| **Cross-Encoder Reranker** | `nvidia/nemotron-3.5-rerank-8b` | `0.41s` | Cosine similarity fallback if `422` |
| **Positive-Tuned Lead Writer** | `nvidia/nemotron-3-ultra-550b-a55b` | `1.26s` probe | `minimax_critic` → `poolside/laguna-xs-2.1` (conditioned via `data/golden_exemplars.json`) |
| **Cross-Family Hostile Critic** | `minimaxai/minimax-m3.1-flash` | `4.18s` | `poolside/laguna-xs-2.1` → `ising_calibrator` (excludes Writer's model family) |

---

## 5. CLI & Segmented Test Commands

```bash
# 1. Segmented Tests
.venv/bin/pytest -m unit                    # Fast offline unit tests (<1s, zero network)
.venv/bin/pytest -m contract                # Mocked failure/resilience contract tests (<1s)
.venv/bin/pytest -m live                    # Live NIM, proxy, PDF, OpenAlex, OWID/WB & edition E2E tests

# 2. Pipeline Operations
.venv/bin/fathom eval-access                # Benchmark model-calibrated paywall & satire classifier
.venv/bin/fathom enrich                     # Seed Field Guides/Running Threads & refresh OWID/WB series
.venv/bin/fathom ingest --max-pdfs 12       # Incremental RSS + proxy + OpenAlex + PDF/OCR waterfall
.venv/bin/fathom compose --max-packets 5    # Build Soundings, update Running Threads, export site_cache/
.venv/bin/fathom run-daily                  # Complete unattended daily run with hard verification gates
.venv/bin/fathom status                     # Inspect DB, provenance, threads, and indicator health
```
