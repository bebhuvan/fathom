# Maximizing NVIDIA Build (`build.nvidia.com`) for Fathom

NVIDIA Build hosts **NVIDIA Inference Microservices (NIM)** across **LLMs/VLMs, Embeddings, Rerankers, Document Parsing, and Speech-to-Text (ASR)**. Because the API is OpenAI-compatible for text/embeddings and gRPC/REST for retrieval/ASR, it drops cleanly behind a model-agnostic router.

---

## 1. Platform Rules, Quotas & Practical Reality
- **Cost & Terms:** Free via the NVIDIA Developer Program (no credit card required). Intended strictly for **development, testing, and prototyping** (non-commercial). For production scale later, self-host NIM containers or route to paid serverless endpoints (DeepSeek, Sarvam, OpenRouter, etc.).
- **Rate Limits:** Free hosted endpoints enforce dynamic per-model throttling — typically around **40 Requests Per Minute (RPM)** depending on cluster traffic. There is no manual form to raise free-tier RPM.
- **How to extract 10× more value under 40 RPM:**
  1. **Client-side token bucket at 30 RPM** (or exponential backoff + jitter on `HTTP 429`).
  2. **Content-hash SQLite caching** keyed by `(content_hash, task, prompt_version, model)` so you never re-pay tokens on unchanged articles.
  3. **Use Embeddings + Reranker BEFORE calling any LLM:** Embed incoming abstracts/excerpts in batches (`1` API call = 20–50 texts!) and pre-filter/cluster deterministically. That alone cuts LLM calls by **~75–85%**.
  4. **Spread load across model families:** Rotate independent tasks (Extraction vs. Synthesis vs. Critic) across different hosted models (Nemotron, Llama, Qwen, DeepSeek, Mistral) and let `scripts/probe_nvidia.py` discover the exact live catalog in your account.

---

## 2. All Five Endpoint Surfaces on NVIDIA Build

### A. Model Discovery (Run First)
List every currently active model ID available to your `NVIDIA_API_KEY`:
```http
GET https://integrate.api.nvidia.com/v1/models
Authorization: Bearer $NVIDIA_API_KEY
```
*(Our `scripts/probe_nvidia.py` hits this endpoint and classifies everything live.)*

### B. Chat, Reasoning & Structured Extraction
- **Endpoint:** `POST https://integrate.api.nvidia.com/v1/chat/completions` (fully OpenAI SDK compatible with `base_url="https://integrate.api.nvidia.com/v1"`).
- **Structured Outputs:** Supports `response_format` with `json_schema` (or `{"type": "json_object"}` depending on the model backend). Always validate JSON client-side and fall back gracefully because smaller/older community checkpoints occasionally wrap JSON in markdown fences.
- **Model Families to Test in the Race:**
  - **NVIDIA Native:** `nvidia/nemotron-*` (e.g., Nemotron-3 Ultra / Super / Lightning checkpoints visible in `/v1/models`) — strong structured adherence and reasoning toggles.
  - **Open-Weight Reasoners:** DeepSeek, Qwen, Llama, and Mistral variants hosted on `integrate.api.nvidia.com`.
  - **Cross-Family Rule:** Never let the same model family both *write* and *critic-grade* an editorial packet. Pair e.g. DeepSeek/Qwen (Writer) with Nemotron/Llama (Critic).

### C. Embeddings (`integrate.api.nvidia.com/v1/embeddings`)
Crucial for **Information-Gain novelty scoring, hybrid clustering, and `Prev:` archive retrieval** without burning LLM tokens:
- **Endpoint:** `POST https://integrate.api.nvidia.com/v1/embeddings`
- **Important NVIDIA-specific parameter:** NeMo Retriever embedding models (like `nvidia/llama-nemotron-embed-1b-v2` or `NV-Embed-QA` family) distinguish `"input_type": "passage"` (when indexing documents/chunks) vs. `"input_type": "query"` (when searching). Always pass `input_type`!
- **Batching:** Send `input: [text1, text2, ..., text32]` in one request to burn only 1 RPM slot for 32 chunks.

### D. Cross-Encoder Rerankers (`ai.api.nvidia.com/v1/retrieval/...`)
Far better than raw cosine similarity for deciding whether an incoming RBI/Kiel/PIIE paper genuinely links to an archive essay or Active Thread:
- **Endpoint:** `POST https://ai.api.nvidia.com/v1/retrieval/nvidia/reranking` (or model-specific retrieval subpath shown on the model card, e.g., `nvidia/llama-3.2-nv-rerankqa-1b-v2` / `nvidia/llama-3.2-nemoretriever-500m-rerank-v2`).
- **Payload:**
```json
{
  "model": "nvidia/llama-3.2-nemoretriever-500m-rerank-v2",
  "query": {"text": "India electronics domestic value-add PLI imports"},
  "passages": [{"text": "..."}, {"text": "..."}],
  "truncate": "END"
}
```
- Returns `rankings: [{ "index": 0, "logit": 4.21 }, ...]` — sort by `logit` and threshold cleanly.

### E. Document / PDF Parsing (`Nemotron-Parse` & VLMs)
When PyMuPDF/pdfplumber hits ugly multi-column working-paper tables (NBER, RBI Bulletins, IMF statistical appendices):
- **Endpoint:** `POST https://ai.api.nvidia.com/v1/retrieval/nvidia/nemotron-3.5-parse/parse` (multipart image upload of a rendered PDF page, or check the active Nemotron Parse model card in `build.nvidia.com` for exact path/payload).
- **Use selectively:** Parse 95% of PDFs locally with `PyMuPDF`/`pdfplumber` (zero latency, zero quota), and route **only dense table pages or chart pages** to Nemotron-Parse / a VLM.

### F. Free ASR / Transcription (`Parakeet` & `Canary` on NVCF gRPC)
NVIDIA hosts **Riva / Parakeet / Canary** speech models via **NVIDIA Cloud Functions (NVCF) gRPC** — meaning you can transcribe podcasts and YouTube audio for free during prototyping!
- **Endpoint:** `grpc.nvcf.nvidia.com:443` (SSL gRPC)
- **Required gRPC Metadata:**
  - `("authorization", f"Bearer {NVIDIA_API_KEY}")`
  - `("function-id", "<MODEL_FUNCTION_ID_UUID>")` *(each Parakeet/Canary card on `build.nvidia.com` displays its specific `function-id` UUID)*
- **Client options:**
  1. Official Python SDK: `pip install nvidia-riva-client` (`riva.client.ASRService` / `riva-asr` CLI scripts).
  2. Unified wrapper: `pip install 'litellm[stt-nvidia-riva]'` (`model="nvidia_riva/nvidia/parakeet-ctc-1_1b-asr"`, `api_base="grpc.nvcf.nvidia.com:443"`, `nvcf_function_id=...`).
- **Practical tip for Phase 2 (Audio/Podcasts):** Pre-slice long podcasts with `ffmpeg` into 16 kHz mono WAV chunks (e.g., 5–10 min windows) before streaming/recognizing, and **store word/segment timestamps** so every Fathom audio receipt links cleanly to `[mm:ss]`.
- *(See `scripts/test_nvidia_asr.py` for a ready-to-run starter script.)*

---

## 3. NVIDIA Build Skills & AI Blueprints (`build.nvidia.com/skills` & `/blueprints`)

### A. NVIDIA Build Skills (`build.nvidia.com/skills`)
NVIDIA publishes official, portable agent skill packs (synchronized on GitHub and usable in coding agents) with exact NIM API conventions:
- **`rag-blueprint` & `rag-eval`:** Reference recipes for hybrid dense + sparse retrieval, cross-encoder reranking, and quantitative grounding/relevance evaluation — directly adaptable to Fathom's 50-item golden taste & grounding harness.
- **`data-designer`:** Useful later if you synthesize negative/counter-example test cases for your `extract_receipt` or `Premise Breakage` evaluators.
- **Speech / Nemotron Voice skills:** Canonical Riva/Parakeet gRPC & NVCF wiring for Phase 2 podcast ingestion.

### B. NVIDIA AI Blueprints (`build.nvidia.com/blueprints` & `github.com/NVIDIA-AI-Blueprints`)
Do **not** deploy heavy enterprise Docker stacks (Milvus/Elasticsearch/LangGraph pods) on Day 1 for a solo-edited site — instead, **cherry-pick three architectural ideas**:
1. **RAG Pipeline Blueprint:** Multimodal PDF parsing (isolating dense tables/charts via `nemotron-3.5-parse` while keeping normal text local via PyMuPDF) + two-stage **Embed → Rerank** gating before any LLM sees the document.
2. **Deep Researcher Agent Blueprint:** Separates the *Planner/Researcher* pass (gathering receipts and counter-evidence across sources) from the *Writer* pass — mirroring Fathom's `Receipt Extraction → Packet Editorializer → Cross-Family Critic` split.
3. **PDF-to-Podcast Blueprint:** Uses Docling + Nemotron + TTS to turn dense research PDFs into audio briefings — a natural Phase 2/3 feature if you ever add a 5-minute weekly audio digest of top NBER/RBI/Kiel papers.

---

## 4. Live Catalog, Retrieval Benchmark & Operational Gotchas (Verified 2026-11-28)

Live probing against `https://integrate.api.nvidia.com/v1/models` with your key returned **30 listed models** (saved in `data/nvidia_models_live.json`):
- **Chat / Reasoning (14):** `nvidia/nemotron-3.5-bolt-e4b`, `nvidia/nemotron-3.5-lightning-30b-a3b`, `nvidia/nemotron-3.5-super-vl-120b-a12b`, `nvidia/nemotron-3-ultra-550b-a55b`, `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning`, `mistralai/mistral-large-4-1t-a52b`, `moonshotai/kimi-k3.1-pro`, `z-ai/glm-5.3-flash`, `minimaxai/minimax-m3.1-flash`, `stepfun-ai/step-5-preview`, `google/gemma-3-12b-it`, `google/gemma-3-4b-it`, `nvidia/ising-calibration-1.5-31b`, `poolside/laguna-xs-2.1`.
- **Embeddings (8):** `nvidia/nemotron-3.5-embed-8b`, `nvidia/nemotron-3.5-embed-1b`, `nvidia/llama-3.2-nemoretriever-1b-vlm-embed-v1`, `nvidia/llama-3.2-nv-embedqa-1b-v1`, `nvidia/nv-embedqa-mistral-7b-v2`, `nvidia/embed-qa-4`, `nvidia/nvclip`, `snowflake/arctic-embed-l`.
- **Translation / NER / Guardrails / Vision:** `nvidia/riva-translate-4b-instruct-v2`, `fastino/gliner2-pii`, `nvidia/cosmos-reason2-8b`, plus `nemoguard` / `content-safety` models.

### Verified Live Retrieval Performance (`scripts/probe_retrieval.py`)
- **Embeddings (`nvidia/nemotron-3.5-embed-8b`):** Returned **4096-dim** vectors in `1.13s` (4-passage batch) and `0.33s` (query).
- **Reranker (`nvidia/nemotron-3.5-rerank-8b`):** Live at `https://ai.api.nvidia.com/v1/retrieval/nvidia/nemotron-3.5-rerank-8b/reranking` — scored and re-ordered all 4 packet sources in **`0.41s`** (note: `/v1/models` doesn't list rerankers, so call `ai.api.nvidia.com/v1/retrieval/...` directly).

### Four Crucial Gotchas Discovered in Live Testing (Plus `Palimpsest V2` Recipes)
1. **Per-family thinking controls are mandatory:**
   - **Nemotron-3 / 3.5 reasoning models** (`super-vl`, `ultra`, `nano-omni`, `lightning`): pass `"chat_template_kwargs": {"enable_thinking": false}` (plain payload for `nemotron-3.5-bolt-e4b`).
   - **MiniMax (`minimaxai/minimax-m3.1-flash`), Poolside (`poolside/laguna-xs-2.1`), StepFun (`stepfun-ai/step-5-preview`), Mistral (`mistralai/mistral-large-4-1t-a52b`), Ising (`nvidia/ising-calibration-1.5-31b`):** pass `"reasoning_effort": "low"`. Without this, MiniMax and Poolside spin inside `reasoning_content` and truncate.
2. **Never ask thinking NIMs for exact word-count bands:** Asking `"95-140 words"` caused models to burn thousands of tokens counting words inside `reasoning_content`. Use `"5-6 sentences"` instead.
3. **`/v1/models` can list unhosted or stalled IDs:** `google/gemma-3-12b-it` and `google/gemma-3-4b-it` returned `HTTP 404` (`Function Not Found`); `moonshotai/kimi-k3.1-pro` and `z-ai/glm-5.3-flash` timed out at `40s` on NVIDIA Build. Always smoke-test with `scripts/probe_diversity.py`.
4. **Always isolate pipeline stages:** Never couple Extraction, Editorial, and Critic in one failure domain — skip or fallback gracefully if a cross-family Critic times out.

---

## 5. Full 14-Model Compatibility Matrix (`data/nvidia_diversity_matrix.json`)

| Model | Family | Recipe | Probe Latency | JSON Valid | Status |
|---|---|---|---|---|---|
| `nvidia/nemotron-3.5-bolt-e4b` | NVIDIA | `plain` | `0.41s` | `True` | **Working** |
| `nvidia/nemotron-3.5-lightning-30b-a3b` | NVIDIA | `enable_thinking: false` | `0.49s` | `True` | **Working** |
| `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` | NVIDIA | `enable_thinking: false` | `0.49s` | `True` | **Working** |
| `nvidia/nemotron-3.5-super-vl-120b-a12b` | NVIDIA | `enable_thinking: false` | `0.58s` | `True` | **Working** |
| `nvidia/nemotron-3-ultra-550b-a55b` | NVIDIA | `enable_thinking: false` | `1.26s` | `True` | **Working** |
| `nvidia/ising-calibration-1.5-31b` | NVIDIA | `reasoning_effort: "low"` | `0.84s` | `True` | **Working** |
| `minimaxai/minimax-m3.1-flash` | MiniMax | `reasoning_effort: "low"` | `4.18s` | `True` | **Working** |
| `poolside/laguna-xs-2.1` | Poolside | `reasoning_effort: "low"` | `4.68s` | `True` | **Working** |
| `stepfun-ai/step-5-preview` | StepFun | `reasoning_effort: "low"` | `8.04s` | `True` | **Working (slow on long prompts)** |
| `mistralai/mistral-large-4-1t-a52b` | Mistral | `reasoning_effort: "low"` | `38.48s` | `True` | **Partial (fails/stalls on long packets)** |
| `moonshotai/kimi-k3.1-pro` | Moonshot | — | `40.05s` timeout | — | Timeout |
| `z-ai/glm-5.3-flash` | Z.AI | — | `40.06s` timeout | — | Timeout |
| `google/gemma-3-12b-it` / `4b-it` | Google | — | `0.11–0.13s` | — | HTTP 404 (Not Found) |

---

## 6. Live Cross-Family Model Race Leaderboard (`runs/race_results.md`, Packet `pkt-2026-11-trade-india-01`)

| Model | Extract JSON & Verbatim | Editorial (Words / Cites / Slop) | Cross-Family Critic Verdict | Recommended Fathom Role |
|---|---|---|---|---|
| **`nvidia/nemotron-3-ultra-550b-a55b`** | `True` / **`4/4`** (`8.42s`) | `194w` / `[1,2,3,4]` / `0 slop` (`8.10s`) | **`PASS`** by `minimax-m3.1-flash` (`4.22s`) | **Lead Editorial Writer** |
| **`minimaxai/minimax-m3.1-flash`** | `True` / **`4/4`** (`8.35s`) | `255w` / `[1,2,3,4]` / `0 slop` (`10.36s`) | **`PASS`** by `nemotron-3.5-super` (`6.58s`) | **Cross-Family Critic & Co-Writer** *(caught a real ungrounded 24-month India leap in `nemotron-3.5-super`'s draft!)* |
| **`poolside/laguna-xs-2.1`** | `True` / **`4/4`** (`9.33s`) | `208w` / `[1,2,3,4]` / `0 slop` (`6.26s`) | **`PASS`** by `nemotron-3.5-super` (`0.85s`) | **Third Independent Family** (diverse backup writer/critic) |
| **`nvidia/nemotron-3.5-super-vl-120b-a12b`** | `True` / **`4/4`** (`4.97s`) | `175w` / `[1,2,3,4]` / `0 slop` (`2.65s`) | **`REVISE`** by `minimax-m3.1-flash` (`6.14s`, flagged subtle India/RVC leap) | **Fast Primary Extractor & Critic** |
| **`nvidia/nemotron-3.5-bolt-e4b`** *(prior run)* | `True` / **`4/4`** (`4.34s`) | `96w` / `[1,2,3,4]` / `0 slop` (`1.74s`) | — | **Ultra-fast High-Volume Sieve** |
| **`stepfun-ai/step-5-preview`** | `True` / **`4/4`** (`73.54s`) | `53w` truncated (`66.81s`) | **`REJECT`** by `nemotron-3.5-super` (`1.73s`) | Skip for long packets |
| **`mistralai/mistral-large-4-1t-a52b`** | `False` (`71.44s`) | `0w` (`34.71s`) | Skipped | Skip for long packets |

---

## 7. Live PDF Parse & Parakeet ASR Benchmarks (Verified 2026-11-28)

### A. Do We Need Parse / VLM for PDFs? (`runs/parse_test_results.md`)
Tested on **NBER Working Paper `w30000` Page 40** (*Appendix Table 1*, numeric multi-column table):
- **Local `pdftotext -layout`:** **`0.024s`** (`1,867` chars) — preserved every decimal, negative sign, and column alignment cleanly with zero API cost.
- **`nvidia/nemotron-parse`:** Returned `HTTP 410` (`reached end of life on 2026-11-16`); `ai.api.nvidia.com/.../nemotron-3.5-parse/parse` rejected the legacy `</s><s><predict_bbox>` control tokens (`HTTP 422`).
- **`nvidia/nemotron-3.5-super-vl-120b-a12b` (VLM):** **`4.87s`** (`3,510` chars) — produced a clean Markdown table preserving every cell, decimal, and negative percentage.

**Practical PDF Pipeline Rule for Fathom:**
- **90% of NBER, BIS, ECB, RBI, NIPFP PDFs are born-digital:** Extract them locally with `pdftotext -layout` or `PyMuPDF` (`~24 ms/page`, zero 40-RPM consumption).
- **Route selectively to `nvidia/nemotron-3.5-super-vl-120b-a12b` (`~4.9s/page`)** ONLY when:
  1. A page yields `< 200` extracted chars (scanned Indian gazettes / court orders / old reports), OR
  2. A page contains charts/figures or scrambled multi-column tables (`table` keyword + erratic column spacing) that need Markdown reconstruction before feeding the Extraction step.

### B. Free Parakeet ASR via NVCF gRPC (`runs/asr_test_results.md`)
Tested on a real 15-second 16kHz mono PCM WAV clip from *Macro Musings* (Claudio Borio / BIS):
- **Working Function ID (`parakeet-ctc-1.1b-asr`):** `1598d209-5e27-4d3c-8079-4751568b1081` at `grpc.nvcf.nvidia.com:443`
  - **Latency:** **`1.53s`** (10× faster than real-time!)
  - **Output:** Clean punctuation, proper nouns (*"Czech National Bank"*, *"Claudio"*), and **word-level timestamps** (`Celebrates(0.00s-0.64s)`, `We've(3.84s-4.16s)`).
- **Note on `d8dd4e9b-fbf5-4fb0-9dba-8cf436c8d965` (`parakeet-ctc-0.6b-asr`):** Returned `INVALID_ARGUMENT` on `offline_recognize` (`sample_rate=0; type=offline`); use **`1598d209-5e27-4d3c-8079-4751568b1081`** for offline podcast chunk transcription.
- **Note on `riva.client.Auth` (`nvidia-riva-client==2.28.0`):** Do not pass `ssl_cert=None`; pass `use_ssl=True, uri="grpc.nvcf.nvidia.com:443", metadata_args=[...]` (fixed in `scripts/test_nvidia_asr.py`).

