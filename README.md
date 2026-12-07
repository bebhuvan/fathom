# Fathom

**Curation with memory, context, and taste** — pairing underappreciated primary research (`NBER`, `BIS`, `Fed`, `ECB`, `RBI`, `CEPR/VoxEU`, `Bruegel`, `ICRIER`, `RePEc`, `OpenAlex` OA journals) with 40 curated Substacks and `smallweb.blog`, compiled into **The Glossed Page** (`site/index.html`) and **The Ocean & Connections Atlas** (`site/atlas.html`).

> **Architecture & full handoff context:** Read [FOUNDATION.md](FOUNDATION.md) and [docs/editorial-constitution.md](docs/editorial-constitution.md).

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

# 1. Run full daily pipeline (incremental 304/proxy/OpenAlex/PDF/Unpaywall ingest -> verify -> enrich -> compose -> render site/)
.venv/bin/python -m fathom.cli.main run-daily

# 2. Or run stages individually:
.venv/bin/python -m fathom.cli.main ingest --max-pdfs 12
.venv/bin/python -m fathom.cli.main enrich
.venv/bin/python -m fathom.cli.main compose --max-packets 5 --max-papers 4 --max-indies 4
.venv/bin/python -m fathom.cli.main verify --min-healthy 20

# 3. Search across Ocean Threads, Glossed Leaves, and deep PDF pages (<15ms lexical or live semantic+reranked):
.venv/bin/python -m fathom.cli.main search "Mundell-Fleming rupee" --lexical-only
.venv/bin/python -m fathom.cli.main search "semiconductor export controls" --tier 1

# 4. Editor-in-Chief 10-minute triage (review READY + held NEEDS_EYE drafts & borderline thread crossings):
.venv/bin/python -m fathom.cli.main triage --include-held

# 5. Serve compiled Glossed Page + Ocean Atlas + live /api/search locally at http://127.0.0.1:8780
.venv/bin/python -m fathom.cli.main serve --port 8780

# 6. Run deterministic offline unit + contract test suite
.venv/bin/pytest -v
```

## 3. Repository Map

- `fathom/ingest/` — Tolerant RSS/Atom/RDF fetcher with `ETag`/`304` caching (`rss.py`), V1 cohort + Bluesky/Mastodon link radar (`cohort.py`), 3-tier PDF + OpenAlex + Unpaywall + `super-vl` table waterfall (`pdf_waterfall.py`), email-drop ingestor (`email_drop.py`), and SSRF/redirect guard (`net_guard.py`).
- `fathom/guards/` — `v2` paywall/cliff/satire classifier (`access_classifier.py`) and epistemic/creator-respect verifier (`epistemic_guard.py`).
- `fathom/enrich/` — Pull-based Wikipedia + Wikisource origin context (`origins.py`), OpenAlex intellectual lineage (`literature.py`), OWID + World Bank Tufte SVGs (`indicators.py`), and quote-verified figure renderer (`figures.py`).
- `fathom/desk/composer.py` — 4-pass Glossed-Leaf composer (`nemotron-3-ultra` Writer + `minimax-m3.1-flash` Hostile Cross-Family Critic), verbatim `Unheard` facsimiles, and zero-LLM `Opening Lines`.
- `fathom/memory/` — Stateful Running Threads & Tripwire evaluator (`threads.py`) + Adversarial Cross-Family Connection Court (`connections.py`).
- `fathom/search/engine.py` — 3-way hybrid Ocean + Stream search (`FTS5` + `document_chunks_fts` PDF page hits + packed `float32` vectors + `nemotron-3.5-rerank-8b`).
- `fathom/site/` — Self-contained `v11` static compiler (`renderer.py`) and hardened local server (`server.py`).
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
