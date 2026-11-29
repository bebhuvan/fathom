# Google AI Studio Decisions API (`gemini-decision-1`) for Fathom

The **Decisions API** (`POST https://generativelanguage.googleapis.com/v1beta/decisions`) is built specifically for **calibrated binary (`noul`), categorical (`choice`), and rubric (`score`) evaluations** — returning calibrated probabilities (`0.01`–`0.99`) and confidence scores with **0 output tokens** (`total_output_tokens = 0`).

---

## 1. Why It Fits Fathom's Curation Funnel
Traditional "ask an LLM to rate 1–10" is uncalibrated noise. `gemini-decision-1` solves three specific bottlenecks in Fathom:
1. **Stage-1 Sieve (`noul` + `choice` + `score` in 1 call):** Evaluate every incoming RSS post or working paper once on `is_primary_or_original`, `has_india_transmission`, `half_life` (`pulse` / `arc` / `lindy`), and `information_gain` (`0–3`). You pay shared input tokens once regardless of question count (up to **1,000 questions per request**, **262,144 input token window**, **0 output tokens**).
2. **Confidence-Gated Triage:** Use `confidence` to automate obvious approvals/rejections (`>= 0.85`) and route only borderline items (`0.55–0.84`) to your 10-minute human review queue.
3. **Multimodal & Cross-Family Critic:** Supports **Text, PDF, Image, Audio, and Video** directly on input, making it an ideal **independent Critic** (Google family) grading drafts written by NVIDIA Nemotron / MiniMax / Mistral models!

**Pricing (as documented):**
- **Free Tier:** Free of charge (note: Google AI Studio Free Tier inputs may be used to improve products per terms).
- **Paid Tier:** **\$0.10 per 1M input tokens** (0 output tokens; Batch API and context caching are not supported).

---

## 2. Exact API Usage (`v1beta` Required)

### Python (`google-genai >= 3.5.0`)
```python
from google import genai

client = genai.Client(http_options={"api_version": "v1beta"})

result = client.decisions.create(
    model="gemini-decision-1",
    input="Article or PDF content here...",
    questions={
        "is_primary_or_original": {
            "type": "noul",
            "instructions": "Does this item present primary data or original empirical research?",
            "criteria": {
                "true_description": "Working paper, central bank bulletin, or primary empirical data.",
                "false_description": "PR fluff or superficial rewrite.",
            },
        },
        "half_life": {
            "type": "choice",
            "instructions": "What is the useful analytical shelf-life?",
            "criteria": {
                "pulse": "48-hour breaking development.",
                "arc": "Multi-week/month unfolding trajectory.",
                "lindy": "Durable structural insight valid for 1+ years.",
            },
        },
        "information_gain": {
            "type": "score",
            "instructions": "Rate empirical information density.",
            "criteria": [
                "Rehash or PR fluff",
                "Minor new framing",
                "Strong new empirical numbers or mechanism",
                "Major primary data or structural inflection",
            ],
        },
    },
)

print(result.answers["is_primary_or_original"].noul)
print(result.answers["half_life"].choice, result.answers["half_life"].probabilities)
print(result.answers["information_gain"].score)
```

### Zero-Dependency Starter Script
See [scripts/test_decisions_api.py](../scripts/test_decisions_api.py), which hits `https://generativelanguage.googleapis.com/v1beta/decisions` directly via Python stdlib once `GEMINI_API_KEY` is added to `.env`:

```bash
cd /home/bebhuvan/Documents/fathom
python3 scripts/test_decisions_api.py --mode both
```

---

## 3. Live Benchmark Results (Verified 2026-11-28)

Tested live against `data/sample_packets/packet_01_trade_india.json` and the 4 drafts from `runs/race_results.md` (`total_output_tokens = 0` on every call):

### A. Stage-1 Curate Sieve (`0.39s–0.68s`, ~580–627 input tokens / item)
| Source | `is_primary_or_original` | `has_india_transmission` | `half_life` | `information_gain` |
|---|---|---|---|---|
| `[1]` Kiel Institute Working Paper | **`0.983`** | `0.895` | `lindy` (`0.871`) | **`2.33 / 3.00`** |
| `[2]` RBI Monthly Bulletin | **`0.981`** | **`0.974`** | `arc` (`0.625`) | `1.60 / 3.00` |
| `[3]` CEPR / VoxEU *(general RVC)* | `0.870` | **`0.087`** *(correctly low)* | `lindy` (`0.860`) | `1.47 / 3.00` |
| `[4]` Smallweb Indie Essay | `0.692` | **`0.973`** | `lindy` (`0.643`) | `1.35 / 3.00` |

### B. Calibrated Cross-Family Critic & 4-Way Pairwise Ranking (`0.36s–0.60s`, `0` output tokens)
| Draft Model | `all_numbers_grounded` | `zero_ai_slop` | `editorial_quality` | 4-Way Choice Prob |
|---|---|---|---|---|
| **`nvidia/nemotron-3-ultra-550b-a55b`** | `0.707` | `0.924` | **`2.809 / 3.00`** | **`0.391`** *(1st)* |
| **`minimaxai/minimax-m3.1-flash`** | **`0.765`** | **`0.957`** | `2.715 / 3.00` | `0.309` *(2nd)* |
| **`poolside/laguna-xs-2.1`** | `0.558` | `0.800` | `2.446 / 3.00` | `0.180` *(3rd)* |
| **`nvidia/nemotron-3.5-super-vl-120b-a12b`** | **`0.395`** *(caught 24-mo India leap)* | `0.921` | `2.723 / 3.00` | `0.120` *(4th)* |

**Takeaway:** `gemini-decision-1` independently flagged the exact same scope-overreach (`grounded = 0.395`) on `nemotron-3.5-super-vl-120b-a12b` that `minimax-m3.1-flash` caught in prose — in **0.42s** with **0 output tokens**. Using **NVIDIA Nemotron / MiniMax / Poolside** for extraction + synthesis and **`gemini-decision-1`** for calibrated Stage-1 sieving, pairwise ranking, and fast grounding gating is an ideal zero/low-cost stack.
