# Pry

**India and the world, read at the source.**

**[Read the live paper](https://pry.bebhuvan.com)** · **[Atom / RSS Feed](https://pry.bebhuvan.com/feed.xml)** · **[A love letter to RSS](https://pry.bebhuvan.com/rss/)** · **[Design & Decisions](DECISIONS.md)**

Pry is an open-source, AI-assisted exploration and curation engine paired with a fast, zero-tracking static newspaper. Every day it reads hundreds of primary sources — central banks, peer-reviewed open-access journals, working-paper servers, think tanks, beat reporters, and independent writers — and organizes them across **three temporal speeds**:

1. **What's new (*A minute* — `stream.json`):** A rolling 72-hour wire of fast developments across news wires, institutions, and converged analyst dispatches.
2. **Worth the time (*Ten minutes* — `opening_lines` & `unheard`):** Unspoiled long reads introduced by the writer's own opening line, paired with overlooked peer-reviewed papers, working papers, and policy reports (`%PDF-`-verified).
3. **Our stories (*Twenty minutes* — `soundings` & *Questions we follow*):** Multi-source synthesized stories with verbatim receipts, verified charts, and falsifiable tests (*"what would prove us wrong"*) tracked across multi-month ongoing questions.

---

## Editorial & Technical Commitments

- **Every quote is verified verbatim** against the ingested source before a story can publish.
- **Cross-family adversarial review:** Stories are drafted by one model family and challenged by another before passing the `READY` gate.
- **Creator-respecting by construction:** Paywalled articles are never scraped around; writers are always named and linked; long reads open with the author's own words.
- **Static, offline-ready, zero tracking:** The public site in [`web/`](web/README.md) is plain static HTML built with Astro, with strict CSP headers, a network-first offline service worker, and an open Atom feed at [`/feed.xml`](https://pry.bebhuvan.com/feed.xml).

> **Deep context:** See [FOUNDATION.md](FOUNDATION.md), [docs/editorial-constitution.md](docs/editorial-constitution.md), [docs/source-rubric.md](docs/source-rubric.md), and [DECISIONS.md](DECISIONS.md).

---

## Quick Start

### 1. Configure environment

Copy `.env.example` to `.env` (`chmod 600 .env`) and add your API keys:

```dotenv
NVIDIA_API_KEY=nvapi-your-key-here
# Optional: calibrated 0-output-token probabilities via Google AI Studio
GEMINI_API_KEY=your-google-ai-studio-key
# Optional: custom Substack Cloudflare Worker proxy
SUBSTACK_PROXY_URL=https://smallweb-rss.pages.dev/api/fetch-rss
# Optional: Cloudflare Email Routing Worker pull endpoint for WAF-gated think tanks
FATHOM_EMAIL_WORKER_URL=
FATHOM_INGEST_TOKEN=
```

### 2. Run the curation pipeline (`fathom`)

Requires Python 3.12+ and `poppler-utils` (`pdftotext`):

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"

# Manage & verify the declarative source registry (data/sources.json)
.venv/bin/fathom sources validate
.venv/bin/fathom sources audit
.venv/bin/fathom sources sync-db

# Run the full pipeline (ingest -> verify -> enrich -> compose -> export)
.venv/bin/fathom run-daily

# Or run individual stages
.venv/bin/fathom ingest --max-pdfs 40
.venv/bin/fathom enrich
.venv/bin/fathom compose --max-packets 7 --max-papers 12 --max-indies 8 --max-stream 26
.venv/bin/fathom stream --max-entries 26
.venv/bin/fathom verify --min-healthy 20

# Hybrid search (FTS5 + PDF chunks + vectors)
.venv/bin/fathom search "Mundell-Fleming rupee" --lexical-only

# Deterministic offline unit & contract test suite
.venv/bin/pytest -v -m "unit or contract"
```

### 3. Build & verify the public site (`web/`)

The public website is a static Astro build reading verified JSON snapshots from `data/site_cache/`. Tool versions are pinned in [`web/mise.toml`](web/mise.toml).

```bash
cd web
pnpm install --frozen-lockfile
pnpm dev      # live preview at http://localhost:4321
pnpm verify   # Prettier, astro check, unit tests, astro build, 223 output checks, pnpm audit
```

---

## Automated Refresh & Deployment

Production runs fully automated via GitHub Actions + Cloudflare R2 + Cloudflare Workers Static Assets:

- **Full editions:** Twice daily (`06:00` and `18:00 IST`) via [`.github/workflows/daily-pipeline.yml`](.github/workflows/daily-pipeline.yml) using distinct `--slot am` / `--slot pm` edition slugs so permanent story URLs are never overwritten.
- **Fast stream refreshes:** Three times daily (`10:00`, `14:00`, `22:00 IST`) refreshing Speed 1 (`stream.json` + `network.json`).
- **State persistence:** Compressed SQLite memory (`fathom.db.zst`) plus dated daily backups are synced to Cloudflare R2; verified `data/site_cache/` snapshots are committed to `main`, checked with `pnpm verify`, and deployed to Cloudflare Workers.
- **Site pushes:** Any push to `main` is verified and deployed via [`.github/workflows/site.yml`](.github/workflows/site.yml).

---

## Repository Map

- `data/sources.json` — Declarative `schema_version=2` source registry across all three speeds, formats, and 8 domains.
- `fathom/ingest/` — Registry loader/validator (`cohort.py`), tolerant RSS/Atom/WP-JSON/WB-OKR fetcher (`rss.py`), OpenAlex OA client (`openalex.py`), 3-tier PDF waterfall (`pdf_waterfall.py`), email-drop ingestor (`email_drop.py`), and SSRF guard (`net_guard.py`).
- `fathom/guards/` — Paywall/cliff/satire classifier (`access_classifier.py`) and epistemic/creator-respect verifier (`epistemic_guard.py`).
- `fathom/signals/` — Speed 1 wire compiler (`stream.py`) and Speed 2/3 packet/research/essay assembler (`packets.py`).
- `fathom/enrich/` — Wikipedia + Wikisource origin context (`origins.py`), OpenAlex lineage (`literature.py`), OWID + World Bank SVGs (`indicators.py`), and quote-verified figures (`figures.py`).
- `fathom/desk/` — Editor-in-Chief persona (`editor_persona.py`) and 4-pass Glossed-Leaf composer, `Unheard` research briefs, and zero-LLM `Opening Lines` (`composer.py`).
- `fathom/memory/` — Stateful Running Threads & Tripwires (`threads.py`) + Adversarial Connection Court (`connections.py`).
- `fathom/search/engine.py` — 3-way hybrid search (`FTS5` + PDF chunks + `float32` vectors + cross-encoder reranking).
- `web/` — Astro static site, design rules ([`web/DESIGN.md`](web/DESIGN.md)), output contract suite, and Cloudflare Workers config ([`web/wrangler.jsonc`](web/wrangler.jsonc)).
- `workers/email_ingest/` — DMARC/DKIM-verified Cloudflare Email Routing → R2 JSON Worker for WAF-gated think tanks.

---

## Licence

- **Code:** [MIT License](LICENSE) — fork, remix, and build your own curation engine freely.
- **Pry's own words and data:** [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
- **Quoted and linked material** stays with its original authors and publishers.

See [LICENSE](LICENSE) and [DECISIONS.md](DECISIONS.md) #32 for full details.
