# Fathom UI Data Contracts (Governed 8-Domain Taxonomy + `Stream` + `Network`)

This document defines the zero-collision JSON contracts emitted by the Python pipeline into `data/site_cache/` (copied to `site/data/` and served at `/api/*` via `fathom serve`). Frontend templates in `design/` can bind directly to these files without touching backend code.

---

## 1. Governed 8-Domain Taxonomy + Orthogonal Geography Lens

Subject domain and geography are **orthogonal** (never rival buckets): an RBI circular is `domain_code: "EC"` (`Macro & Markets`) + `region_lens: "india"`.

### Canonical Subject Domains (`domain_code`, `domain_slug`, `domain_name`, `palette_family`)
| Code | Slug | Name | `palette_family` | Scope |
| :--- | :--- | :--- | :--- | :--- |
| `EC` | `macro-markets` | **Macro & Markets** | `mint` | Central banks, inflation, sovereign debt, labor, trade balances, financial plumbing |
| `GP` | `geopolitics-statecraft` | **Geopolitics & Statecraft** | `lime` | Conflict, sanctions, export controls, maritime chokepoints, defense, diplomacy |
| `AI` | `ai-computing` | **AI & Computing** | `lilac` | Frontier AI, semiconductors, cybersecurity, software systems, formal math proofs |
| `EN` | `energy-minerals` | **Energy, Grid & Minerals** | `lime` | Power grids, critical minerals, solar/nuclear hardware, decarbonization |
| `SC` | `science-biology` | **Science & Biology** | `gold` | Life sciences, neuroscience, medicine, clinical translation, physics, chemistry |
| `HI` | `history-institutions` | **History, Law & Institutions** | `apricot` | Economic/military history, bureaucracy, courts, legal regimes, state capacity |
| `SO` | `society-demography` | **Society & Demography** | `apricot` | Household surveys, longevity/retirement, fertility, migration, education, cities |
| `VA` | `varia` | **Varia** | `slate` | Open inquiry & cross-disciplinary essays (automatic fallback when `domain_confidence < 0.45`) |

- **Orthogonal Geography (`region_lens` & `india_lens`):** `"india"` | `"china-asia"` | `"us-eu"` | `"global"`, plus boolean `india_lens`.
- **Zero-Bloat Emergence (`catalogue.emergent_domain_proposals`):** Models cannot invent tags during daily runs. Items landing in `VA` accumulate in SQLite and only propose a new canonical domain when `>= 8` items from `>= 3` sources form a tight semantic cluster (`cos >= 0.56`) with `< 0.55` overlap against existing domains (capped at `12` domains).

### Provenance Tokens (`provenance_kind`, `provenance_wash`, `provenance_glyph`)
| Pedigree | `provenance_kind` | `provenance_wash` | `provenance_glyph` |
| :--- | :--- | :--- | :--- |
| `CENTRAL_BANK`, `STATISTICAL_AGENCY`, `PUBLIC_INSTITUTION` | `institution` | `institution` | `■` |
| `WORKING_PAPER`, `ACADEMIC_JOURNAL` | `research` | `research` | `▲` |
| `THINK_TANK`, `ANALYST_DESK` | `analyst` | `writer` | `◆` |
| `INDIE_BLOG` | `writer` | `writer` | `●` |
| `INDIE_ESSAY` | `essayist` | `writer` | `○` |

### Permanent Accession Grammar (`accession_ledger` in SQLite)
Each `edition_slug` receives a permanent 3-digit **Drawer Number** (`001`, `002`, ...):
- **Edition Soundings (`soundings[]`):** `{DOMAIN}·{DRAWER}·{SEQ}` → e.g. `GP·001·01`, `SO·001·02` (sub-locators `·q1`, `·p1`, `·tw`)
- **Unheard Primary Research (`unheard[]`):** `001·R1`, `001·R2`
- **Opening Lines (`opening_lines[]`):** `001·L1`, `001·L2`
- **Stream Wire Entries (`stream.json -> entries[]`):** `HI·001·S01`, `SC·001·S03`, `EC·001·S05`
- **Deaccessioned / Held (`catalogue.deaccessioned[]`):** `AI·001·X1`

---

## 2. `data/site_cache/stream.json` (`GET /api/stream?domain=EC&region=india`)

Techmeme-style fast wire — zero AI summary paragraphs, ordered Primary-First inside each same-event cluster:
- Top-level breakdowns: `domain_breakdown` (`EC`, `GP`, `AI`, `EN`, `SC`, `HI`, `SO`, `VA`), `region_breakdown` (`india`, `china-asia`, `us-eu`, `global`), and `badge_breakdown` (`CONVERGED`, `SILENT_PRIMARY`, `SIGNAL_DISPATCH`).
- Per-entry fields: `accession_id`, `domain_code`, `domain_slug`, `domain_name`, `domain_confidence`, `secondary_domains`, `region_lens`, `india_lens`, `palette_family`, `cluster_badge`, `delta_line`, `lead_link`, `related_links`, `thread_hook`, `secondary_thread_hook`.

---

## 3. `data/site_cache/network.json` (`GET /api/network`)

Strictly earned cross-theme causal graph (every edge in `edges[]` passed the 2-family Adversarial Connection Court and carries resolved source `receipts[]`):
- `classes` (`EC`..`VA` metadata + `palette_family`), `domains[]` (6 Field Guides), `domain_bridges[]`, `nodes[]` (Running Threads with `domain_code`, `region_lens`, `stream_count`, `tripwire_alert`), `edges[]` (verified crossings with `verb_label`, `reason_sentence`, and `receipts[]`), and `story_bridges[]` (multi-domain items like `AI × SC`, `HI × GP`, `GP × EC`).
