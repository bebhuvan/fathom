# Fathom R&D Blueprint: Curation Algorithms, Signals, Prompting & Model Races

## 1. Do We Need Custom Curation & Clustering Algorithms?

**Yes — and this is actually where 70% of your edge over a generic LLM wrapper comes from.**

If you throw 300 daily RSS posts, NBER abstracts, and RBI bulletins directly at a non-frontier LLM (`Nemotron`, `Llama`, `Qwen`, `DeepSeek`), three things go wrong immediately:
1. **You burn 5×–10× more RPM/tokens** summarizing fluff and duplicate wire rewrites.
2. **Small models have poor global context** — they don't know whether a "new" claim was actually published 6 months ago or whether 4 trusted blogs independently linked to the same obscure PDF.
3. **Clustering by LLM prompts is slow and inconsistent.** Deterministic IR + graph + embedding geometry handles grouping and retrieval in milliseconds, leaving LLMs to do what they're actually good at: **structured span extraction** and **rubric-constrained packet synthesis**.

Think of the architecture as: **Deterministic Signal & Graph Engine (60% of the intelligence) → Structured LLM Extraction (25%) → Packet Editorializer + Cross-Family Critic (15%).**

---

## 2. Seven Concrete Algorithms & Signals That Create Real Edge

### Signal 1: Source-Tier Pedigree & Half-Life Prior
Not all URLs enter with equal weight. Every source carries a prior:
- **Tier 1 (`WORKING_PAPER`, `CENTRAL_BANK`, `PRIMARY_FILING`):** NBER, BIS, RBI Bulletins, ECB, SEBI/DGFT, NIPFP, Kiel, IMF. High factual authority; **never** overridden by Tier-3 commentary volume.
- **Tier 2 (`THINK_TANK`, `ORIGINAL_REPORTING`):** VoxEU/CEPR, Bruegel, ICRIER, *The Core*, *SemiAnalysis*, *Apricitas*.
- **Tier 3 (`INDIE_SYNTHESIS`, `CURATED_BLOG`):** Your 174 `smallweb.blog` voices + missed Substacks. High *insight* prior, medium *factual-verification* prior.

### Signal 2: Outbound-Link Graph Convergence (The \$0 Twitter Replacement)
Every time you fetch your ~215 curated blogs + think tanks, extract **all outbound `href` links** inside the post body (stripping trackers/UTM params and resolving canonical URLs).
- **Signal:** Count distinct curated sources linking to the same external URL or same primary document ID (e.g., `w36037` or an RBI circular URL) within a **7-day decay window**, weighted by source diversity (e.g., 1 tech blog + 1 macro Substack + 1 India policy writer > 3 tech blogs in the same clique).
- **Why it works:** When 3+ independent thinkers in your hand-picked graph point at an obscure paper or court ruling, that's a high-IQ consensus sensor with zero X/Twitter API spend.

### Signal 3: Cross-Tier Resonance Score *(Fathom's Signature Signal)*
The magic of pairing **NBER/Kiel/ECB/RBI** with **Substacks/`smallweb.blog`**:
- Embed every Tier-1 working paper / central-bank bulletin (`input_type="passage"`) and every Tier-2/3 blog essay.
- Compute:
  $$\text{Resonance}(p, b) = \text{CosineSim}(v_p, v_b) \times \mathbb{I}[\text{tier}(p)=1 \land \text{tier}(b)\in\{2,3\}] \times \text{TemporalDecay}(\Delta t)$$
- Confirm top candidates with NVIDIA's cross-encoder **Reranker** (`ai.api.nvidia.com/v1/retrieval/nvidia/reranking`).
- **Result:** Automatically discovers *"this morning's Kiel/NBER trade paper directly tests the exact thesis Marginal Revolution and High Capacity debated three weeks ago"* — forming an instant **Evidence Packet** no single feed reader would ever assemble.

### Signal 4: Information-Gain & Novelty Score (Anti-Rehash Filter)
Mainstream aggregators reward volume; Fathom rewards **delta**.
- Maintain a rolling 90-day vector index of previously published items/receipts.
- For a candidate document $d$, compute `novelty = 1 - max_cosine_sim(d, last_90_days)`.
- Combine with **Numeric & Artifact Density** (`numbers_with_units_per_1k_chars`, `primary_citations_count`, `named_entities`).
- **Result:** A 400-word blog rehashing yesterday's Bloomberg headline scores near `0.0` novelty and dies before costing an LLM generation call. A dense 3,000-word post introducing new customs/export figures scores high immediately.

### Signal 5: Hybrid Clustering & Thread Assignment (RRF → Reranker → Centroid)
To build **multi-source Packets** and attach beats to the **8–12 Active Threads** reliably:
1. **Candidate generation (Reciprocal Rank Fusion):** Combine three cheap signals:
   - `SQLite FTS5` BM25 lexical match (catches exact statutes, `Section 43B(h)`, `HBM3e`, `RBI circular` codes that embeddings blur).
   - `NVIDIA Embeddings` cosine top-K.
   - `Entity Jaccard` overlap (`RBI`, `DGFT`, `TSMC`, `EU CBAM`, etc.).
2. **Cross-encoder verification:** Pass top-10 candidates through NVIDIA Reranker (`logit > threshold`).
3. **Packet clustering:** Online single-pass centroid clustering within a 72-hour window (or HDBSCAN on weekly batches for emergent macro themes) — strictly capped at `2–6` distinct-perspective items per Packet.

### Signal 6: Diversity-Maximizing Packet Assembly (MMR + Role Slots)
When assembling a Packet for editorializing, **never** feed the model 4 articles saying the same thing. Use **Maximal Marginal Relevance (MMR)** plus **Role-Slot Filling**:
- Slot A: `PRIMARY_EVIDENCE` (NBER / Kiel / RBI / ECB / BIS / Filing)
- Slot B: `EMPIRICAL_REPORTING_OR_DATA` (*Apricitas*, *Data For India*, *The Core*)
- Slot C: `MECHANISM_OR_COUNTERPOINT` (Indie Substack / *smallweb.blog* voice with a differing angle or cross-domain parallel)
- Slot D: `ARCHIVE_MEMORY` (prior Fathom receipt from 30–365 days ago, if `rerank_logit` clears threshold)

A Packet is marked **`ready_for_desk`** only if it spans **at least 2 distinct source tiers or distinct domains/geographies**.

### Signal 7: Burst vs. Lindy Half-Life Classifier
Separate *what changed this week* from *essays that matter for 2 years*:
- **Burst score:** Rolling z-score of entity/topic frequency across the last 72h vs. 30-day baseline (flags acute inflections: tariffs, central bank moves, chip controls).
- **Lindy score:** Low urgency/news-hook dependency + high structural mechanism density + cross-archive citations (routes essays cleanly to the *Indie Long Reads* section without competing against breaking RBI notices).

---

## 3. What We Prompt Models For (Exact 3-Stage Rubric)

### Stage 1 — `extract_receipt` (High-volume free models: Nemotron / Llama / Qwen)
**Goal:** Turn raw text/chunks into verifiable, deterministic-checked JSON. Never ask for opinions here.
- Extract:
  1. `buried_lead_claim`: The sharpest non-obvious empirical finding or causal mechanism (especially deep in the body, not the intro fluff).
  2. `verbatim_receipt`: **Exact substring** copied verbatim from the input text backing that claim (verified in Python with normalized substring / `rapidfuzz` check — if not found, **discard**).
  3. `metrics`: `[{ "metric": str, "value": str, "unit_and_scope": str, "period": str }]`.
  4. `india_transmission`: Concrete causal link to India (supply chain, capital flows, regulation, benchmark) — **strictly `null` if none exists**.
  5. `half_life`: `"pulse" | "arc" | "lindy"`.

### Stage 2 — `editorialize_packet` (Best reasoning model from your Race)
**Goal:** Synthesize a 3–5 source Evidence Packet into a sharp, disclosed ~100–140 word **Desk Note** following a rigid 4-move structure:
1. **The Shift (1–2 sentences):** State the concrete point up front. Zero throat-clearing.
2. **The Tension & Mechanism (2–3 sentences):** Show where the sources reinforce, complicate, or contradict each other, citing `[1]`, `[2]`, `[3]` inline on every factual claim.
3. **The Non-Obvious Transmission (1 sentence):** Second-order consequence (e.g., how a Kiel/PIIE finding hits Indian intermediate goods or EU rules) grounded strictly in the packet.
4. **What Breaks This View (1 sentence):** Specific limitation or upcoming metric that would falsify/flip the takeaway.

**Hard Banned-Slop List (enforced deterministically in Python + Critic):**
`underscores`, `delve`, `tapestry`, `navigating`, `pivotal`, `double-edged sword`, `only time will tell`, `in an increasingly`, `landscape`, `testament to`, `paradigm shift`, `game-changer`, `amidst growing`, `sheds light on`, `raises important questions`.

### Stage 3 — `critic_grade` (Cross-Family Hostile Copy-Editor)
Must come from a **different model family** than Stage 2:
- Checks 5 binary gates:
  1. `all_numbers_grounded` (every stat/claim traces to `[1]..[N]`)
  2. `true_multi_source_synthesis` (uses >= 2 distinct packet sources, not a rewrite of `[1]`)
  3. `zero_ai_slop` (passes tone check, no hype/platitudes)
  4. `explicit_uncertainty_present` (states concrete blind spot / falsifier)
  5. `disclosure_compatible` (never claims first-hand reporting)
- Outputs `{ "verdict": "PASS" | "REVISE" | "REJECT", "defects": [...], "surgical_fix": "..." }`. One revision loop max; if it still fails, publish the Packet as a clean link-and-receipt cluster without prose.

---

## 4. Running the Model Race & "Fine-Tuning" Without Burning GPU Clusters

You asked: *"how do we get the models to fine-tune and figure out how best to get the high-quality synthesis signals curation we need?"*

Before training LoRA weights (which locks you to one checkpoint and breaks model-agnosticism), follow this **3-rung optimization ladder**:

1. **Rung 1 — Automated Model Race (`scripts/race_models.py`):**
   Run the exact same 10–20 real Evidence Packets across 4–6 NVIDIA Build models (e.g., Nemotron Ultra/Super, DeepSeek, Qwen, Llama, Mistral) and score every model objectively on:
   - **JSON schema validity %**
   - **Verbatim receipt exact-match rate %** (hallucination check)
   - **Citation coverage & slop-word count**
   - **Latency + blind human taste rating** (you pick A vs. B without knowing which model wrote it).
2. **Rung 2 — Golden Taste Calibration (Beats Weight Fine-Tuning):**
   Save every edit/approve/kill decision you make in the first 30 days into a **50-example Golden Set** (`input packet -> your preferred receipt + your 1-sentence reason for approving/killing`). Injecting the **3 nearest-neighbor golden examples** (retrieved via NVIDIA embeddings!) into the prompt gives a free 70B/Nemotron model **80% of the benefit of fine-tuning while remaining 100% model-agnostic** when NVIDIA swaps models.
3. **Rung 3 — Prompt/Rubric Optimization (DSPy / MIPROv2) or Distillation (Only at Month 4+):**
   Once you have 200+ golden decisions, run automated prompt optimization (e.g., DSPy) against your exact deterministic metrics — or distill your best frontier/DeepSeek outputs into a small self-hosted Nemotron/Qwen LoRA *only if* you later move off hosted free endpoints.
