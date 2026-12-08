# Fathom UI Data Contracts (`data/site_cache/*.json`)

This document defines the JSON contracts emitted by the Python pipeline into `data/site_cache/` and validated at build time by the Astro public site (`web/src/data/schema.ts`).

---

## 1. Governed 8-Domain Taxonomy + Orthogonal Geography Lens

Subject domain and geography are strictly orthogonal: an RBI working paper is `catalogue_class: "EC"` (`Economy`) + `region_lens: "india"`.

| Code | Slug | Pipeline Name | Reader Name (`web/`) | Scope |
|---|---|---|---|---|
| `EC` | `macro-markets` | Macro & Markets | **Economy** | Central banks, inflation, sovereign debt, labor, trade balances, financial plumbing |
| `GP` | `geopolitics-statecraft` | Geopolitics & Statecraft | **Geopolitics** | Conflict, sanctions, export controls, maritime chokepoints, defense, diplomacy |
| `AI` | `ai-computing` | AI & Computing | **AI** | Frontier AI, semiconductors, cybersecurity, software systems, formal math proofs |
| `EN` | `energy-minerals` | Energy, Grid & Minerals | **Energy** | Power grids, critical minerals, solar/nuclear hardware, climate science, decarbonization |
| `SC` | `science-biology` | Science & Biology | **Science** | Life sciences, neuroscience, medicine, clinical studies, physics, chemistry |
| `HI` | `history-institutions` | History, Law & Institutions | **History** | Economic/military history, law, bureaucracy, courts, state capacity |
| `SO` | `society-demography` | Society & Demography | **Society** | Household surveys, longevity/retirement, fertility, migration, education, cities |
| `VA` | `varia` | Varia | **Other** | Open inquiry & cross-disciplinary essays (fallback when `domain_confidence < 0.45`) |

- **Orthogonal Geography (`region_lens` & `india_lens`):** `"india"` | `"china-asia"` | `"us-eu"` | `"global"`, plus boolean `india_lens`.
- **Zero-Bloat Emergence (`catalogue.emergent_domain_proposals`):** Models cannot invent tags during daily runs (`>= 8` items from `>= 3` sources, `cos >= 0.56`, `< 0.55` overlap, max `12` domains).

### Provenance Tokens (Strict 5-Value `web/` Enum Lock)
`provenance_kind` MUST always be one of the five values accepted by `web/src/data/schema.ts`:

| Source `pedigree` | `provenance_kind` | `provenance_wash` | `provenance_glyph` |
|---|---|---|---|
| `CENTRAL_BANK`, `STATISTICAL_AGENCY`, `PUBLIC_INSTITUTION` | `institution` | `institution` | `■` |
| `WORKING_PAPER`, `ACADEMIC_JOURNAL` | `research` | `research` | `▲` |
| `THINK_TANK`, `ANALYST_DESK`, `NEWS_WIRE` | `analyst` | `writer` | `◆` |
| `INDIE_BLOG` | `writer` | `writer` | `●` |
| `INDIE_ESSAY` | `essayist` | `writer` | `○` |

### Permanent Accession Grammar (`accession_ledger` in SQLite)
Each `edition_slug` (`edition-YYYY-MM-DD`) receives a permanent 3-digit issue/drawer number (`001`, `002`, ...):
- **Speed 3 — Stories (`soundings[]`):** `{DOMAIN}·{DRAWER}·{SEQ}` → e.g. `GP·001·01` (sub-locators `·q1`, `·p1`, `·tw`)
- **Speed 2B — Research nobody covered (`unheard[]`):** `{DRAWER}·R{SEQ}` → e.g. `003·R1`
- **Speed 2A — Long reads (`opening_lines[]`):** `{DRAWER}·L{SEQ}` → e.g. `003·L1`
- **Speed 1 — What's new (`stream.json -> entries[]`):** `{DOMAIN}·{DRAWER}·S{SEQ}` → e.g. `EC·003·S05`
- **Pulled before publishing (`catalogue.deaccessioned[]`):** `{DOMAIN}·{DRAWER}·X{SEQ}` → e.g. `AI·003·X1`

---

## 2. Three-Speed JSON Artifacts (`data/site_cache/`)

1. **`latest_edition.json` & `editions/edition-YYYY-MM-DD.json`:**
   - `edition_slug`, `generated_at`, `telemetry`, `catalogue`, `tripwire_ledger`, `thread_updates`
   - `soundings[]` (**Speed 3**): `READY`-only Glossed Leaves (`headline`, `claim`, `mechanism`, `body_markdown`, `contrast_pair`, `figures`, `tripwire`, `what_changes_the_story`, `receipts[]`, `origin_context[]`, `sources[]`, `running_thread`, `audit`).
   - `unheard[]` (**Speed 2B**): Primary research & policy briefs (`doc_kind`: `Peer-reviewed journal`, `Working paper`, `Preprint (unreviewed)`, `Think-tank brief`, `Government brief`, `Central bank research`, `Empirical report`, `pdf_url`, `pdf_page_count`, `max_blog_overlap`, `verbatim_excerpt`, `question`, `finding`, `why_it_matters`).
   - `opening_lines[]` (**Speed 2A**): Long-form essays & features (`read_minutes`, `has_paywall`, `opening_line`).
2. **`stream.json` (**Speed 1 — What's new · 72h window**):**
   - `edition_slug`, `updated_at`, `domain_breakdown`, `region_breakdown`, `badge_breakdown` (`CONVERGED`, `SILENT_PRIMARY`, `SIGNAL_DISPATCH`).
   - `entries[]`: `accession_id`, `catalogue_class`, `themes[]`, `cluster_badge`, `region_lens`, `delta_line`, `published_at`, `source_count`, `lead_link`, `related_links[]`, `thread_hook`.
3. **`threads.json`, `field_guides.json`, `connections.json` & `network.json`:**
   - `field_guides.json`: 9 Topics (*AI, Compute & State Power*, *Critical Minerals*, *The Grid, Climate & Industrial Transition*, *Chokepoints & Weaponized Networks*, *Sovereign Debt, Credit & Growth*, *India in the World Economy*, *Institutions, Law & State Capacity*, *Science, Math & Bio Inflections*, *Demography, Longevity & Human Capital*), each with `visuals[]` (`scoreboard` + `svg`).
   - `threads.json`: Ongoing Questions (`slug`, `guide_slug`, `question`, `story_so_far`, `status`, `started_at`, `updated_at`, `corroborating_count`, `visual`, `tripwires[]`, `nodes[]`).
   - `network.json`: Cross-topic causal graph (`nodes[]`, `edges[]` with `verb_label`, `reason_sentence`, `weight`, `last_crossed_at`, and resolved `receipts[]`).
4. **`needs_eye_queue.json`:** Held `NEEDS_EYE` drafts quarantined out of public editions and search.
