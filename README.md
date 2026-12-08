# Fathom

**AI-first exploration and curation across three temporal speeds** — ingesting high-signal general and beat news, primary research (peer-reviewed open-access journals, working papers, think-tank and government briefs), central banks, and independent writers into:

1. **What's new (*A minute* — `stream.json`):** 72-hour clustered pulse of fast developments across news wires, institutions, and converged analyst dispatches.
2. **Worth the time (*Ten minutes* — `opening_lines` & `unheard`):** Unspoiled long reads introduced by the writer's own opening line, paired with overlooked peer-reviewed papers, working papers, and policy reports (`%PDF-`-verified).
3. **All the way down (*Twenty minutes* — `soundings` & *Questions we follow*):** Multi-source synthesized stories with verbatim receipts, verified charts, and daily-checked falsifiable tests across multi-month ongoing questions.

> **Architecture & governance context:** Read [FOUNDATION.md](FOUNDATION.md), [docs/source-rubric.md](docs/source-rubric.md), and [docs/editorial-constitution.md](docs/editorial-constitution.md).

## 1. Setup

Configure `/home/bebhuvan/Documents/fathom/.env` (`chmod 600`):

```dotenv
NVIDIA_API_KEY=nvapi-your-key-here
# Optional: calibrated 0-output-token probabilities via Google AI Studio
GEMINI_API_KEY=your-google-ai-studio-key
# Optional: custom Substack Cloudflare Worker proxy (defaults to smallweb-rss.pages.dev/api/fetch-rss)
SUBSTACK_PROXY_URL=https://smallweb-rss.pages.dev/api/fetch-rss
# Optional: Cloudflare Email Routing Worker pull endpoint for WAF-gated think tanks (PIIE, AEI, Brookings)
FATHOM_EMAIL_WORKER_URL=
FATHOM_INGEST_TOKEN=
```

## 2. Core CLI Workflow (`fathom`)

```bash
cd /home/bebhuvan/Documents/fathom

# 1. Manage & verify the declarative source registry (data/sources.json)
.venv/bin/fathom sources validate
.venv/bin/fathom sources audit
.venv/bin/fathom sources probe --id bbc-world,nyu-law-review --pdf
.venv/bin/fathom sources sync-db

# 2. Run full daily pipeline (incremental ingest -> verify -> enrich -> compose -> render)
.venv/bin/python -m fathom.cli.main run-daily

# 3. Or run stages individually:
.venv/bin/python -m fathom.cli.main ingest --max-pdfs 12
.venv/bin/python -m fathom.cli.main enrich
.venv/bin/python -m fathom.cli.main compose --max-packets 5 --max-papers 12 --max-indies 8 --max-stream 26
.venv/bin/python -m fathom.cli.main stream --max-entries 26
.venv/bin/python -m fathom.cli.main verify --min-healthy 20

# 4. Search across Ocean Threads, Glossed Leaves, and deep PDF pages:
.venv/bin/python -m fathom.cli.main search "Mundell-Fleming rupee" --lexical-only

# 5. Editor-in-Chief triage & local preview:
.venv/bin/python -m fathom.cli.main triage --include-held
.venv/bin/python -m fathom.cli.main serve --port 8780

# 6. Run deterministic offline unit + contract test suite
.venv/bin/pytest -v -m "unit or contract"
```

## 3. Repository Map

- `data/sources.json` — Declarative `schema_version=2` source registry across all three speeds, formats, and 8 domains.
- `fathom/ingest/` — Registry loader/validator (`cohort.py`), tolerant RSS/Atom/WP-JSON/WB-OKR fetcher (`rss.py`), OpenAlex OA client (`openalex.py`), 3-tier PDF waterfall (`pdf_waterfall.py`), email-drop ingestor (`email_drop.py`), and SSRF guard (`net_guard.py`).
- `fathom/guards/` — Paywall/cliff/satire classifier (`access_classifier.py`) and epistemic/creator-respect verifier (`epistemic_guard.py`).
- `fathom/signals/` — Speed 1 wire compiler (`stream.py`) and Speed 2/3 packet/research/essay assembler (`packets.py`).
- `fathom/enrich/` — Wikipedia + Wikisource origin context (`origins.py`), OpenAlex lineage (`literature.py`), OWID + World Bank SVGs (`indicators.py`), and quote-verified figures (`figures.py`).
- `fathom/desk/composer.py` — 4-pass Glossed-Leaf composer, `Unheard` research briefs, and zero-LLM `Opening Lines`.
- `fathom/memory/` — Stateful Running Threads & Tripwires (`threads.py`) + Adversarial Connection Court (`connections.py`).
- `fathom/search/engine.py` — 3-way hybrid search (`FTS5` + PDF chunks + `float32` vectors + cross-encoder reranking).
- `workers/email_ingest/` — DMARC/DKIM-verified Cloudflare Email Routing → R2 JSON Worker for WAF-gated think tanks.

## 4. Public site (`web/`)

The public website is built separately from the pipeline's output in `data/site_cache/`: an Astro
static site in [`web/`](web/README.md), with its design rules in [`web/DESIGN.md`](web/DESIGN.md) and
the reasons behind it in [`DECISIONS.md`](DECISIONS.md). `site/` is the pipeline's older built-in
renderer and is left as it is for now.

```bash
cd web && pnpm install --frozen-lockfile && pnpm verify
```

## Licence

Code: MIT. Fathom's own words and data: CC BY-SA 4.0. Material Fathom quotes or links to stays
with its original authors and publishers. Details in [LICENSE](LICENSE) and DECISIONS.md #32.
