# Pry — Pipeline, Three-Speed Routing & Model Architecture

This document is the engineering reference for Pry's Python curation engine (`fathom/`), designed for daily unattended execution across three temporal speeds without crawler blocks, rate-limit crashes, or unread-paper hallucinations.

---

## 1. End-to-End Architecture

```mermaid
flowchart TD
    REG["Declarative Source Registry\ndata/sources.json (schema_version=2)"] -->|"validate & sync-db"| DB[("SQLite WAL\ndata/fathom.db")]
    subgraph Ingest["1. Ingest & PDF Waterfall (fathom/ingest/)"]
      RSS["RSS / Atom / WP-JSON / WB OKR DSpace 7\n(+ Substack Proxy & <article> Rescue)"] --> DB
      OA["OpenAlex OA Journals (365d window + Crossref fallback)"] --> DB
      EM["Cloudflare Email Dropzone (DMARC/DKIM)"] --> DB
      PDF["PDF Waterfall: Direct/DSpace -> OpenAlex -> Unpaywall\npdftotext -> PaddleOCR -> Super-VL"] --> DB
      SIEVE["2-Stage Access & Satire Classifier\n(Lightning-30B + Ising-31B / gemini-decision-1)"] --> DB
    end

    subgraph Routing["2. Three-Speed Routing (fathom/signals/)"]
      DB -->|"fast (72h + convergence)"| S1["Speed 1: What's new (stream.py)\nNews wires + institutional + converged dispatches"]
      DB -->|"slow_read (30d, arc/lindy)"| S2A["Speed 2A: Long reads (packets.py)\nOpening Lines + full-char read_minutes"]
      DB -->|"slow_research (preprint-gated)"| S2B["Speed 2B: Unheard research (packets.py)\nOA journals, WPs, think-tank & gov briefs"]
      DB -->|"deep (full-doc anchor)"| S3["Speed 3: Soundings (packets.py)\nCross-tier tension & solo institutional silence"]
    end

    subgraph Desk["3. Editor-in-Chief Gate, Living Memory & Export (fathom/desk/ & fathom/memory/)"]
      S1 & S2A & S2B & S3 --> EIC["MiniMax M3.1 Editor-in-Chief\nPre-composition Slate Selection"]
      EIC --> ANA["Pass 1: Beat Analyst + Origins [CTX] + OpenAlex Lineage"]
      ANA --> WRI["Pass 2: Nemotron-3-Ultra Writer"]
      WRI --> CRI["Pass 3: Epistemic Guard + MiniMax M3.1 Critic + Lead Order"]
      CRI -->|"READY only"| THR["Threads, Tripwires & Cross-Family Connection Court"]
      THR & EIC --> EXP["Atomic Export -> data/site_cache/*.json"]
    end
```

---

## 2. Three-Speed Routing Rules (`fathom/signals/` & `fathom/desk/`)

- **Speed 1 (`stream.py` — `fast`, "What's new · A minute"):**
  - 72-hour rolling window (`config.stream_window_hours`, falling back to `soundings_max_age_days` only if `< 12` vetted items exist).
  - Dual-axis Stage-1 scoring (`wire_significance` for fast-stream event consequence across AI, markets, politics/geopolitics, macro, science, history, and philosophy alongside `information_gain` for analytical depth).
  - Selects sources with `"fast"` in `eligible_speeds`, converged slow items, and high-merit Tier-1/2 open items (`eff_merit >= 1.95`), while keeping unconverged `format_kind == "preprint"` items gated out (`conv_hits >= 2`).
  - Uses tight entity-aware same-event clustering (`shared_url` or `cos >= 0.76` with entity/title overlap or `cos >= 0.62` with `>= 2` rare entities) so distinct stories in the same beat never collapse into one cluster and single-source scoops stay visible.
  - Merit-first slate selection via the Editor-in-Chief without artificial domain or wire-percentage quotas, and supports cross-speed co-presence (`edition_accession_id` bridges to Soundings).
- **Speed 2A (`packets.py` + `composer.py` — `slow_read`, "Long reads"):**
  - Selects open long-form essays and magazine features (`"slow_read"` in `eligible_speeds`, never `NEWS_WIRE` or `preprint`, `char_len >= 3,200`, low link density, `arc`/`lindy` half-life).
  - `compose_opening_line()` calculates `read_minutes = max(3, round(char_len / 1200))` from the item's full DB `char_len` rather than the truncated snippet.
- **Speed 2B (`packets.py` + `composer.py` — `slow_research`, "Research nobody covered"):**
  - Selects sources with `"slow_research"` in `eligible_speeds` across peer-reviewed OA journals, working papers, preprints, think-tank briefs, government briefs, central-bank research, and empirical reports.
  - **Preprint Gate:** `format_kind == "preprint"` (`arXiv`, `bioRxiv`, `medRxiv`) requires `OPEN_FULL_PDF`, `information_gain >= 1.85`, and is capped at `<= 2` items per edition.
  - `compose_unheard()` stamps `doc_kind` from `format_kind` (`Peer-reviewed journal`, `Working paper`, `Preprint (unreviewed)`, `Think-tank brief`, `Government brief`, `Central bank research`, `Empirical report`).
- **Speed 3 (`packets.py` + `composer.py` — `deep`, "All the way down"):**
  - Anchors must carry `"deep"` in `eligible_speeds` (pure `["fast"]` `news_wire` items may join as supporting context, never anchor or solo).
  - Unreviewed preprints never solo a `solo_primary_silence` packet.
- **Canonical Editor-in-Chief Slate Selection (`fathom/desk/editor_persona.py`):**
  - Unifies `FATHOM_EDITORIAL_CHARTER`, Stage-1 `DecisionJudge` dual-axis rubric (`build_batch_judge_system_prompt()`), and pre-composition slate selection (`select_stream_clusters_with_editor`, `select_opening_lines_with_editor`, `select_unheard_with_editor`, `select_sounding_packets_with_editor`, plus `rank_final_soundings_with_editor`) through `cross_family_critic` (`minimaxai/minimax-m3.1-flash`, fallback Poolside) with un-hobbled `max_tokens=4096` and multi-batch stream evaluation (`<= 132` candidates).
  - Enforces exact candidate-ID validation (stripping hallucinated/duplicate IDs), zero forced padding of weak items, an automatic deterministic fallback if offline or if `0` valid IDs are returned, and zero-API deterministic fallback when `NVIDIA_API_KEY` is unset.

---

## 3. Anti-Hallucination Epistemic Provenance (`fathom/models.py` & `fathom/guards/`)

| `AccessState` | `EvidenceDepth` | `ui_icon` | How It Is Proven | Downstream Synthesis Rule |
|---|---|---|---|---|
| `OPEN_FULL_PDF` | `FULL_DOCUMENT` | `pdf-verified` | `%PDF-` header verified + `>= 400` chars extracted into `document_chunks` (`abstract`, `intro`, `findings`, `table_md`, `conclusion`). | Authorized to cite methodology, internal tables, sample scope, and appendix caveats. |
| `OPEN_FULL_TEXT` | `FULL_DOCUMENT` | `open-article` | Complete HTML/RSS article (`has_paywall = 0`), including longest-`<article>`/`<main>` rescue on open feeds. | Full synthesis permitted; indie quotes capped at `<= 240` chars & `<= 15%` of body. |
| `ABSTRACT_ONLY` | `ABSTRACT_LOCKED` | `abstract-only` | `expects_pdf = 1`, but direct, OpenAlex OA, DSpace 7, and Unpaywall locations failed or returned `403`. | Locked to abstract sentences; `audit_draft_epistemics()` rejects invented internal tables/appendices. |
| `PAYWALLED_PREVIEW` | `PREVIEW_LOCKED` | `paywall-lock` | Calibrated subscriber cliff (`paywall_prob >= 0.58`) or `hard_paywall` source. | Quotes capped at `<= 160` chars; cannot solo; never extrapolates behind the cliff. |
| `STUB_OR_NOISE` | `METADATA_ONLY` | `none` | Routine central-bank auction/tender notice, short stub, satire, or `MICROBLOG_RADAR`. | Excluded from `items_fts` and prose synthesis; radar outbound links still count toward convergence. |

---

## 4. Empirical Map of NVIDIA Build Models (`fathom/llm/registry.py`)

All endpoints run behind `NIMRouter`'s **28-RPM token bucket** and per-model circuit breaker:

| Role | Primary Verified Model | Latency | Fallback Chain & Notes |
|---|---|---|---|
| **Stage-1 Access/Paywall/Satire Sieve** | `nvidia/nemotron-3.5-lightning-30b-a3b` | `2.19s/batch` | `super_vl` → `bolt` (`gemini-decision-1` when `GEMINI_API_KEY` is set) |
| **Borderline Paywall & Uncertainty Calibrator** | `nvidia/ising-calibration-1.5-31b` | `0.84–4.3s` | `minimax_critic` → `bolt` (`reasoning_effort: "low"`) |
| **Scanned PDF Page OCR** | `baidu/paddleocr` (`ai.api/v1/cv`) | `1.27s` | Reconstructs reading-order lines for scanned pages |
| **Fast Chart/Page Vision** | `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` | `1.89s` | `super_vl` |
| **Beat Analyst & Table -> Markdown VLM** | `nvidia/nemotron-3.5-super-vl-120b-a12b` | `0.58s` / `4.87s` | `lightning` → `minimax_critic` |
| **Embeddings (4096-d)** | `nvidia/nemotron-3.5-embed-8b` | `1.13s/batch` | `O(log N)` bisection on `HTTP 422` |
| **Cross-Encoder Reranker** | `nvidia/nemotron-3.5-rerank-8b` | `0.41s` | Cosine fallback if `422` |
| **Positive-Tuned Lead Writer** | `nvidia/nemotron-3-ultra-550b-a55b` | `1.26s` | `minimax_critic` → `poolside/laguna-xs-2.1` |
| **Cross-Family Hostile Critic & EIC Ranker** | `minimaxai/minimax-m3.1-flash` | `4.18s` | `poolside/laguna-xs-2.1` → `ising_calibrator` |

---

## 5. CLI & Verification Commands

```bash
# Source Registry Governance (run before & after changing data/sources.json)
.venv/bin/fathom sources validate                # Enforce schema & rubric invariants
.venv/bin/fathom sources probe --id <id> --pdf   # Live-probe RSS/OpenAlex & %PDF- download
.venv/bin/fathom sources sync-db                 # Non-destructive sync to data/fathom.db
.venv/bin/fathom sources audit                   # Inspect zero-item, stale, stub, & 0-PDF sources

# Segmented Tests
.venv/bin/pytest -m unit                         # Offline unit tests (<1s, zero network)
.venv/bin/pytest -m contract                     # Mocked failure/resilience contract tests (<1s)
.venv/bin/pytest -m live                         # Live NIM, proxy, PDF, OpenAlex & E2E tests

# Pipeline Operations
.venv/bin/fathom ingest --max-pdfs 12            # Incremental ingest + PDF waterfall
.venv/bin/fathom enrich                          # Seed Field Guides/Threads & OWID/WB series
.venv/bin/fathom compose --max-packets 5         # Compile Three-Speed Edition & export site_cache/
.venv/bin/fathom stream --max-entries 80         # Fast Speed-1 refresh
.venv/bin/fathom verify --min-healthy 20         # Deterministic DB & provenance integrity gate
```
