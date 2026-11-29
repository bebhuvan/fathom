# Pipeline changes agreed in design review (28 Nov 2026) — COMPLETED & VERIFIED

All four items are implemented, tested under unit + contract + live runs, and hardened after an independent adversarial security/epistemic review:

1. **[DONE] Contextual contrast instead of Signal ⟷ Drag (`fathom/desk/composer.py`).**
   - Enforces the fixed 6-pair menu (`Headline / Context`, `Today / History`, `Surface / Depth`, `Gain / Cost`, `Promise / Practice`, `Claim / Catch`), single-sided open frames (`[label, null]` with an honest `open_note`), or `null`.
   - Cross-family Critic sets `pair_forced: true` when an opposition is artificial, automatically downgrading it to single-sided rather than publishing forced symmetry.
   - Updated `docs/editorial-constitution.md` and `FOUNDATION.md`.
2. **[DONE] Figure-ready numbers (`fathom/enrich/figures.py`).**
   - Strictly verifies every plotted number (preserving +/- signs, stripping citation brackets & year labels, protecting European decimals, and blocking `NaN`/`Inf`) against the verified verbatim margin quote of `source_idx`.
   - Renders uniform `290px` zero-fill SVGs (`trend`, `bar_compare`, `range`); if any number lacks verbatim quote backing, returns `None` ("No honest figure, no figure").
3. **[DONE] Tripwire status (`fathom/memory/threads.py`, `tripwires` table).**
   - Persists every Glossed Leaf's falsifier (`condition_text`, `watching_metric`) and re-evaluates active `HOLDING`/`STRAINED` tripwires whenever new evidence arrives on the same Running Thread (`HOLDING` / `STRAINED` / `TRIPPED`, recording `triggered_by_item_id` and logging a public `SURPRISE_TRIGGERED` node on trip).
4. **[DONE] Connections between threads (`fathom/memory/connections.py`, `thread_crossings` table).**
   - Candidate thread pairs proposed by multi-thread packet similarity or shared citations undergo an **Adversarial Cross-Family Tie Court** (`nemotron-3.5-super-vl` Proposer vs. `minimax-m3.1-flash` Hostile Skeptic).
   - Deduplicated by canonical source-item evidence (`thread_a < thread_b`) so edge strength in `site/atlas.html` and `Connected threads` equals the count of independent verified crossings over time.
