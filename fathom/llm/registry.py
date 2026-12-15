"""
Empirically verified NVIDIA Build & Google Decisions API model registry (verified 2026-12-08).

Centralizes:
  1. Per-family thinking/reasoning payload controls (so models never spin & truncate).
  2. Role-to-model routing + cross-family fallbacks.
  3. Explicit blocklist of EOL (410), unhosted (404), safety-broken (422), or stalling (40s) IDs.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ModelSpec:
    model_id: str
    family: str
    endpoint_url: str
    role: str
    extra_body: dict = field(default_factory=dict)
    supports_json_object: bool = True
    supports_vision: bool = False
    default_timeout_sec: int = 45


INTEGRATE_CHAT_URL = "https://integrate.api.nvidia.com/v1/chat/completions"
INTEGRATE_EMBED_URL = "https://integrate.api.nvidia.com/v1/embeddings"
AI_RERANK_URL = "https://ai.api.nvidia.com/v1/retrieval/nvidia/nemotron-3.5-rerank-8b/reranking"
AI_PADDLEOCR_URL = "https://ai.api.nvidia.com/v1/cv/baidu/paddleocr"
GEMINI_DECISIONS_URL = "https://generativelanguage.googleapis.com/v1beta/decisions"

VERIFIED_MODELS: dict[str, ModelSpec] = {
    # Fast high-volume Stage-1 batch classifier (0.41s probe; note: constrained json_object mode emits [null] on arrays, so use plain prompt JSON!)
    "bolt": ModelSpec(
        model_id="nvidia/nemotron-3.5-bolt-e4b",
        family="nvidia",
        endpoint_url=INTEGRATE_CHAT_URL,
        role="fast_sieve",
        extra_body={},
        supports_json_object=False,
        default_timeout_sec=25,
    ),
    # Dedicated 31B uncertainty & borderline paywall/grounding probability calibrator (0.84s probe)
    "ising_calibrator": ModelSpec(
        model_id="nvidia/ising-calibration-1.5-31b",
        family="nvidia-ising",
        endpoint_url=INTEGRATE_CHAT_URL,
        role="uncertainty_calibration",
        extra_body={"reasoning_effort": "low"},
        default_timeout_sec=35,
    ),
    # Fast Omni VLM for quick chart/table header inspection (1.89s on PDF page)
    "nano_omni_vl": ModelSpec(
        model_id="nvidia/nemotron-3-nano-omni-30b-a3b-reasoning",
        family="nvidia",
        endpoint_url=INTEGRATE_CHAT_URL,
        role="fast_vision",
        extra_body={"chat_template_kwargs": {"enable_thinking": False}},
        supports_vision=True,
        default_timeout_sec=35,
    ),
    # Workhorse structured extractor & dense PDF table -> Markdown VLM (0.58s text / 4.87s VLM)
    "super_vl": ModelSpec(
        model_id="nvidia/nemotron-3.5-super-vl-120b-a12b",
        family="nvidia",
        endpoint_url=INTEGRATE_CHAT_URL,
        role="extractor_and_table_vlm",
        extra_body={"chat_template_kwargs": {"enable_thinking": False}},
        supports_vision=True,
        default_timeout_sec=65,
    ),
    # Lead Editorial Writer (1.26s probe, 4/4 verbatim, top prose in blind tests)
    "ultra_writer": ModelSpec(
        model_id="nvidia/nemotron-3-ultra-550b-a55b",
        family="nvidia",
        endpoint_url=INTEGRATE_CHAT_URL,
        role="lead_writer",
        extra_body={"chat_template_kwargs": {"enable_thinking": False}},
        default_timeout_sec=75,
    ),
    # Cross-family Hostile Critic & Co-Writer (MiniMax family, 4.18s)
    "minimax_critic": ModelSpec(
        model_id="minimaxai/minimax-m3.1-flash",
        family="minimax",
        endpoint_url=INTEGRATE_CHAT_URL,
        role="cross_family_critic",
        extra_body={"reasoning_effort": "low"},
        default_timeout_sec=75,
    ),
    # Third independent family backup (Poolside family, 2.54s & rtok=0 with enable_thinking=False; reasoning_effort="low" burned 700-1089 tokens and truncated)
    "poolside_backup": ModelSpec(
        model_id="poolside/laguna-xs-2.1",
        family="poolside",
        endpoint_url=INTEGRATE_CHAT_URL,
        role="backup_writer_critic",
        extra_body={"chat_template_kwargs": {"enable_thinking": False}},
        default_timeout_sec=65,
    ),
    # Fourth independent family critic/backup (Thinking Machines, 0.41s-1.64s with reasoning_effort="low"; needs max_tokens >= 1200 to leave room after ~250 reasoning tokens)
    "inkling_critic": ModelSpec(
        model_id="thinkingmachines/inkling-2-mini",
        family="thinkingmachines",
        endpoint_url=INTEGRATE_CHAT_URL,
        role="cross_family_critic",
        extra_body={"reasoning_effort": "low"},
        default_timeout_sec=35,
    ),
    # Lightning 30B backup extractor (0.49s)
    "lightning": ModelSpec(
        model_id="nvidia/nemotron-3.5-lightning-30b-a3b",
        family="nvidia",
        endpoint_url=INTEGRATE_CHAT_URL,
        role="fast_extractor",
        extra_body={"chat_template_kwargs": {"enable_thinking": False}},
        default_timeout_sec=30,
    ),
}

EMBED_PRIMARY_MODEL = "nvidia/nemotron-3.5-embed-8b"
EMBED_FAST_FALLBACK = "nvidia/nemotron-3.5-embed-1b"
RERANK_PRIMARY_MODEL = "nvidia/nemotron-3.5-rerank-8b"

# Explicitly blocked based on live probes (2026-11-28 & 2026-12-08) so callers fail fast with clear context
RETIRED_OR_UNSTABLE_MODELS: dict[str, str] = {
    "nvidia/nemotron-parse": "HTTP 410 Gone (EOL 2026-11-16); use local pdftotext + PaddleOCR + super_vl",
    "nvidia/nemotron-3.5-parse": "HTTP 422 false-positive content-safety rejections on academic tables",
    "nvidia/nemoretriever-ocr-v1": "HTTP 410 Gone (EOL 2026-05-18); use baidu/paddleocr",
    "nvidia/nemoretriever-page-elements-v2": "HTTP 410 Gone (EOL 2026-08-25)",
    "nvidia/nemoretriever-page-elements-v3": "HTTP 410 Gone (EOL 2026-05-18)",
    "nvidia/nemoretriever-table-structure-v1": "HTTP 410 Gone (EOL 2026-05-18)",
    "nvidia/nemoretriever-graphic-elements-v1": "HTTP 410 Gone (EOL 2026-05-18)",
    "nvidia/llama-3.2-nemoretriever-1b-vlm-embed-v1": "HTTP 404 Function Not Found",
    "google/gemma-3-12b-it": "HTTP 404 Function Not Found on NVIDIA Build",
    "google/gemma-3-4b-it": "HTTP 404 Function Not Found on NVIDIA Build",
    "moonshotai/kimi-k3.1-pro": "enable_thinking=False disables reasoning and enables VLM/JSON, but endpoint suffers frequent HTTP 503 queue max_wait_ms overload and ~69s batch latency",
    "z-ai/glm-5.3-flash": "40s+ request timeouts on NVIDIA Build",
    "nvidia/riva-translate-4b-instruct-v2": "25s+ read timeouts on NVIDIA Build",
    "thinkingmachines/inkling-2-small": "Uncontrollable reasoning burn (142-187 reasoning_tokens even with enable_thinking=False), 35s-75s+ ReadTimeouts on nested JSON/batch/writer/critic/VLM, HTTP 422 on thinking_budget",
    "perplexity-ai/pplx-decider-v1.3": "HTTP 404 page not found on /v1/chat/completions and /v1/completions",
    "nvidia/cosmos-reason2-8b": "HTTP 404 Function Not Found on NVIDIA Build",
    "mistralai/mistral-large-4-1t-a52b": "HTTP 400 on reasoning_effort=none|minimal; 35s timeout on enable_thinking=False; burns max_tokens on reasoning",
    "stepfun-ai/step-5-preview": "35s+ ReadTimeouts across all thinking knobs (none/minimal/low/enable_thinking=False) on NVIDIA Build",
}

ROLE_FALLBACK_CHAINS: dict[str, list[str]] = {
    "fast_sieve": ["lightning", "super_vl", "bolt"],
    "batch_triage": ["super_vl", "minimax_critic", "lightning"],
    "uncertainty_calibration": ["ising_calibrator", "minimax_critic", "bolt"],
    "extractor": ["super_vl", "lightning", "minimax_critic"],
    "lead_writer": ["ultra_writer", "minimax_critic", "poolside_backup", "super_vl"],
    "cross_family_critic": ["minimax_critic", "poolside_backup", "inkling_critic", "ising_calibrator"],
    "fast_vision": ["nano_omni_vl", "super_vl"],
    "table_vision": ["super_vl", "nano_omni_vl"],
}


def resolve_spec(key_or_id: str) -> ModelSpec:
    if key_or_id in RETIRED_OR_UNSTABLE_MODELS:
        raise ValueError(f"Model {key_or_id} is blocked: {RETIRED_OR_UNSTABLE_MODELS[key_or_id]}")
    if key_or_id in VERIFIED_MODELS:
        return VERIFIED_MODELS[key_or_id]
    for spec in VERIFIED_MODELS.values():
        if spec.model_id == key_or_id:
            return spec
    raise KeyError(f"Unknown model key or ID: {key_or_id}")
