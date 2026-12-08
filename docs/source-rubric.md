# Source Onboarding, Categorization & Governance Rubric (`data/sources.json`)

> **Mandatory guide for agents adding, auditing, or repairing sources in Fathom.** Every active source lives declaratively in [`data/sources.json`](../data/sources.json) (`schema_version = 2`), is validated by `fathom sources validate`, live-probed by `fathom sources probe`, and synced non-destructively into `data/fathom.db` via `fathom sources sync-db`.

---

## 1. Source Schema (`data/sources.json`)

Every entry in `data/sources.json["sources"]` has these required fields:

| Field | Allowed Values | Notes |
|---|---|---|
| `id` | Lowercase slug (`^[a-z0-9][a-z0-9-]*$`) | Permanent primary key in SQLite `sources.id` — never rename casually |
| `name` | Human-readable publication/author name | Shown in UI attribution and citations |
| `status` | `active` \| `degraded` \| `dormant` \| `retired` | Only `active` sources are fetched by `fathom ingest` |
| `status_reason` | String (required when not `active`) | Concise evidence for dormancy/retirement/degradation |
| `ingest_kind` | `rss` \| `openalex` \| `wp_json` \| `worldbank_okr_json` \| `worldbank_wds` \| `email_drop` | Transport adapter |
| `primary_speed` | `fast` \| `slow_read` \| `slow_research` \| `deep` \| `radar` | Must appear inside `eligible_speeds` |
| `eligible_speeds` | Non-empty list of `fast`, `slow_read`, `slow_research`, `deep`, `radar` | Governs which pipelines may select items from this source |
| `format_kind` | See §2 Matrix | Distinguishes wire news, essays, magazines, journals, preprints, briefs |
| `tier` | `1` \| `2` \| `3` | `1`: primary institution/journal/flagship wire; `2`: specialist desk/think tank/magazine; `3`: indie writer |
| `pedigree` | `CENTRAL_BANK` \| `PUBLIC_INSTITUTION` \| `STATISTICAL_AGENCY` \| `ACADEMIC_JOURNAL` \| `WORKING_PAPER` \| `THINK_TANK` \| `ANALYST_DESK` \| `NEWS_WIRE` \| `INDIE_BLOG` \| `INDIE_ESSAY` \| `MICROBLOG_RADAR` | Maps deterministically to the 5 `web/` `provenanceKind` tokens (`institution`, `research`, `analyst`, `writer`, `essayist`) |
| `region` | `india` \| `china-asia` \| `us-eu` \| `global` | Source's home geographic focus (orthogonal to subject domain) |
| `beat` | Canonical beat tag (`macro-econ`, `india-policy`, `law`, `ai-research`, etc.) | Mild prior for domain classification |
| `default_domain` | `EC` \| `GP` \| `AI` \| `EN` \| `SC` \| `HI` \| `SO` \| `VA` | Primary domain expectation (items are still classified per-item) |
| `feed_url` | `http(s)://...` or `openalex:<filter>` | Must be unique across all `active` sources |
| `openalex_filter` | OpenAlex `/works?filter=...` expression | Required when `ingest_kind == "openalex"` (omit `from_publication_date`; `openalex.py` applies a rolling 365-day window) |
| `per_page` | Integer (`5..12`) | Used for `openalex` sources |
| `site_url` | `http(s)://...` | Canonical publication homepage |
| `requires_proxy` | `true` \| `false` | `true` for Substack-hosted feeds routed through `SUBSTACK_PROXY_URL` |
| `expects_pdf` | `true` \| `false` | `true` ONLY when PDF download has been live-verified (`%PDF-`) |
| `known_paywall_mode` | `always_open` \| `freemium` \| `hard_paywall` \| `auto` | Honest access policy (`expects_pdf=true` cannot pair with `hard_paywall`) |
| `verified_at` | ISO date `YYYY-MM-DD` | Date the live feed (and PDF if `expects_pdf`) was verified |

---

## 2. Decision Matrix: Speed × Format × Pedigree × Tier

| What You Are Adding | `pedigree` | `tier` | `format_kind` | `primary_speed` | `eligible_speeds` | `expects_pdf` |
|---|---|---|---|---|---|---|
| **General / World / Macro News Wire** (BBC, Guardian, Hindu, Indian Express, CNBC, DW) | `NEWS_WIRE` | `1` or `2` | `news_wire` | `fast` | `["fast"]` | `false` |
| **Specialist Beat News** (Ars Technica, Register, LWN, Phys.org, Heatmap, Defense One, Politico EU) | `NEWS_WIRE` | `1` or `2` | `beat_news` | `fast` | `["fast"]` or `["fast", "deep"]` | `false` |
| **Routine Central-Bank / Regulatory Notices** (RBI press/notifications/bulletin) | `CENTRAL_BANK` | `1` | `institutional_notice` | `fast` | `["fast"]` | `false` |
| **Central-Bank / Statistical Research & Speeches** (FEDS Notes, Liberty St, SF Fed Economic Letter, BoE Underground, ECB Blog, BIS Speeches) | `CENTRAL_BANK` / `PUBLIC_INSTITUTION` | `1` | `central_bank_research` | `fast` or `slow_research` | `["fast", "slow_research", "deep"]` | `true` if verified `%PDF-`, else `false` |
| **Peer-Reviewed Diamond/Gold OA Journal** (PNAS, eLife, PLOS, JMLR, JAIR, TMLR, PRX, Cambridge OA, Springer OA, Nature Clim Change/Hum Behav, BMJ) | `ACADEMIC_JOURNAL` | `1` | `peer_reviewed_journal` | `slow_research` | `["slow_research", "deep"]` (add `"fast"` if high-frequency policy/med) | `true` (only if `%PDF-` verified!) |
| **Institutional Working Paper** (NBER, BIS WP, Fed FEDS/IFDP, ECB WP, BoE WP, World Bank OKR, IMF WP, RePEc NEP) | `WORKING_PAPER` | `1` | `working_paper` | `slow_research` | `["slow_research", "deep"]` | `true` if verified `%PDF-`, else `false` |
| **Preprint Server** (`arXiv`, `bioRxiv`, `medRxiv`) | `WORKING_PAPER` | `1` | `preprint` | `slow_research` | `["slow_research", "deep"]` (**NEVER `fast`**) | `true` |
| **Government / Parliamentary Brief** (EveryCRSReport, official open policy briefs) | `PUBLIC_INSTITUTION` | `1` | `gov_policy_brief` | `slow_research` | `["fast", "slow_research", "deep"]` | `true` if verified `%PDF-` |
| **Think-Tank Brief / Empirical Report** (RAND, ICRIER, CEEW, CSEP, Bruegel, VoxEU, Ember, OWID) | `THINK_TANK` / `PUBLIC_INSTITUTION` | `1` or `2` | `think_tank_brief` / `empirical_report` | `slow_research` | `["fast", "slow_research", "deep"]` | `true` if verified `%PDF-`, else `false` |
| **Specialist Analyst Desk / Newsletter** (Stratechery, Apricitas, SemiAnalysis, Chartbook, Matt Levine, Carbon Brief, Medianama) | `ANALYST_DESK` | `2` | `analyst_dispatch` | `fast` or `slow_read` | `["fast", "slow_read", "deep"]` (`["fast", "deep"]` if `hard_paywall`) | `false` |
| **Intellectual Magazine** (Works in Progress, Asimov Press, Aeon, Noema, Palladium, Quanta, Atlantic, Economist) | `INDIE_ESSAY` or `ANALYST_DESK` | `2` | `magazine_feature` | `slow_read` (`fast` if `hard_paywall`) | `["fast", "slow_read", "deep"]` (`["fast", "deep"]` if `hard_paywall`) | `false` |
| **Independent Essayist / Practitioner Blog** | `INDIE_ESSAY` or `INDIE_BLOG` | `2` or `3` | `long_essay` or `analyst_dispatch` | `slow_read` | `["fast", "slow_read", "deep"]` | `false` |
| **Link Radar** (Bluesky / Mastodon / HN / Techmeme) | `MICROBLOG_RADAR` | `3` | `radar` | `radar` | `["radar"]` | `false` |

### Hard Invariants Enforced by `validate_source_registry()`
- `MICROBLOG_RADAR` must exclusively use speed `radar` and format `radar`.
- `NEWS_WIRE` cannot appear in `slow_read` or `slow_research`, and cannot set `expects_pdf = true`.
- `preprint` cannot list `fast` in `eligible_speeds`.
- `expects_pdf = true` is forbidden when `known_paywall_mode == "hard_paywall"`.
- Every `pedigree` must resolve via `provenance_for_pedigree()` to one of the 5 `web/src/data/schema.ts` values (`institution`, `research`, `analyst`, `writer`, `essayist`).

---

## 3. Admission Bar, Red Lines & Open-PDF Verification

### Admission Criteria
- **Signal-over-volume:** Prefer publications that ship primary measurements, legal/policy texts, peer-reviewed empirical work, or mechanistic analysis over commentary churn.
- **No clickbait or SEO mills:** Reject content farms, generic press-release wires, celebrity/market-ticker noise, and ad-choked aggregators.
- **Honest paywall tagging:** Never label a subscriber-gated newsletter `always_open`; use `auto` for Substacks with mixed free/paid posts, `freemium` for metered outlets, and `hard_paywall` for FT/Economist/Atlantic/New Yorker/LRB/Harpers/Foreign Affairs.
- **Never bypass WAFs, CAPTCHAs, or paywalls:** If a target returns HTTP 403/Cloudflare challenge/proof-of-work:
  1. First check whether the publisher provides an official **OpenAlex OA stream** (`issn:... ,is_oa:true`) or **RePEc NEP** feed (`https://nep.repec.org/`).
  2. For WAF-gated think tanks (`PIIE`, `AEI`, `Brookings`, `Carnegie India`, `CSIS`), route their email newsletters through the DMARC/DKIM-authenticated Cloudflare Email Routing Worker (`workers/email_ingest/worker.js` -> `fathom/ingest/email_drop.py`).
  3. Otherwise **drop the candidate** — never scrape around blocks.

### Open-PDF Journal Verification Checklist
Before setting `expects_pdf: true` on any journal, working-paper series, or brief:
1. Confirm the feed or OpenAlex query returns `HTTP 200` with recent works (within the past 12 months unless explicitly low-frequency flagship).
2. Run `fathom sources probe --id <id> --pdf` and confirm at least one recent item downloads a genuine `%PDF-` payload (`len >= 256` and `pdftotext -layout` extracts `>= 400` chars).
3. If the publisher exposes `<meta name="citation_pdf_url">` or a deterministic PDF URL pattern, verify `fathom/ingest/pdf_waterfall.py` handles it cleanly without picking up site-wide footer/policy PDFs.
4. If OpenAlex returns abstracts cleanly (`>= 600` chars) but publisher PDFs return `403` (e.g. `oa-imf-wp`, `oa-energy-policy`, `oa-mit-isec`), set `expects_pdf: false` so items stay honest `OPEN_FULL_TEXT`/`ABSTRACT_ONLY` without wasting PDF retries.

---

## 4. arXiv & Preprints Policy

`arXiv` (`cs.AI+cs.CL+cs.LG`, `econ.GN+econ.EM+q-fin.EC`, `math.NT+math.LO+physics.soc-ph`, `stat.ML+stat.AP`), `bioRxiv`, and `medRxiv` remain active under `format_kind = "preprint"`, `primary_speed = "slow_research"`, `eligible_speeds = ["slow_research", "deep"]` with three strict pipeline gates:
1. **Speed 1 (`stream.json`):** Preprints never appear solo; they enter only when converged by `>= 2` independent non-preprint or radar sources.
2. **Speed 2B (`unheard`):** Preprints require verified `OPEN_FULL_PDF`, `information_gain >= 1.85`, are capped at `<= 2` per edition, and carry `doc_kind = "Preprint (unreviewed)"`.
3. **Speed 3 (`soundings`):** Preprints never solo a `solo_primary_silence` Sounding.

---

## 5. Degradation, Dormancy & Retirement Lifecycle

Run `fathom sources audit` regularly to inspect operational health in `data/fathom.db`:
- **Never `DELETE` a row from SQLite `sources`** that has historical `items` (violates foreign-key integrity and permanent citations). Change `status` in `data/sources.json` and run `fathom sources sync-db`.
- **`active` → `degraded`:** Temporary 403/timeout, `>= 60%` `STUB_OR_NOISE`, or `expects_pdf=1` yielding `0` PDFs. Diagnose feed URL / HTML `<article>` rescue / PDF rule before retiring.
- **`dormant`:** Valid publication with no new posts for `> 180` days (kept out of active fetches; can be re-activated if it resumes).
- **`retired`:** Discontinued (`distill`), moved to Patreon/paywall-only (`sw-maxread`), empty shell (`sub-arvindsubramanian`), or permanently inaccessible stubs (`thebaffler`).

---

## 6. Mandatory Workflow for Future Agents Adding or Editing Sources

1. **Edit `data/sources.json`** following the schema (§1) and Speed × Format matrix (§2).
2. **Validate the registry rubric:**
   ```bash
   .venv/bin/fathom sources validate
   ```
3. **Live-probe every added or modified source** (with `--pdf` whenever `expects_pdf: true`):
   ```bash
   .venv/bin/fathom sources probe --id <id1>,<id2> --pdf
   ```
   *Do not commit any `active` source that fails `fathom sources probe`!*
4. **Sync SQLite and run tests:**
   ```bash
   .venv/bin/fathom sources sync-db
   .venv/bin/pytest -q -m "unit or contract"
   ```
