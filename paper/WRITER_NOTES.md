# Writer Notes — Task P2 Revision (`paper/manuscript.md`, `paper/references.md`)

## Summary of R1 Review Revisions Applied
- **A1 (Abstract/Conclusion honesty):** Replaced cherry-picked "12/12" with the full D5 soak record on earlier revisions (two 12/12 safe PASS soaks; pre-guard Soak 4 at 11/12 safe PASS with one unsafe goal silently down-scaled and admitted, staying in envelope and ending `NOT_VERIFIED` -> `FAILED`, motivating the guard).
- **A2 (Highlight 5):** Rephrased as a design property under test: *"Safety is a hard pre-registered constraint, not a reward term."*
- **A3 (Silent coercion scope):** Aligned Abstract, §1, §1.2, §2.2, §8.1, §9.2, §9.5, and §10: the goal guard closes explicit numeric and waypoint-count violations, while purely semantic unsafe requests remain a defence-in-depth concern.
- **A4 (CI numbers):** Replaced all `514` references with D13 (`531 passed, 8 skipped` at commit `0e47dd0`, bubblewrap caveat).
- **B1 (Same-backend GPU protocol):** Updated §1.1, §7.1, §7.3, §8.2–§8.5, and §9.4 so GPU `D6b` vs. `D8` ($k=3$, same commit, Ollama default non-zero temperature) is the primary RQ1/RQ2 comparison, with per-task majority-vote and cluster-aware sensitivity checks for repeat correlation. Added `[[PENDING:D6b]]` to Tables 4, 7, 8, and 9; moved CPU `D6` ($k=1$, `H20261215-1`) to pilot Table 5 and a pilot row in Table 8.
- **B2 (D2 counts filled):** Populated `geofence` (6 families, 30 dev, 48 holdout, `7eb7116f…`) and `diagnose` (8 families, 40 dev, 64 holdout, `1f512bfe…`) from D2 in §6.2 and Table 9; removed all `[[PENDING:D2]]`.
- **B3 (Multi-skill status):** Kept §5.5 and §9.5 stating multi-skill learner rotation and human request queue are being integrated (not claimed done).
- **C1–C6 (References):** Updated `[6]` Vemprala et al. to MSR-TR-2023-8 / `arXiv:2306.17582` (preprint/tech report); added `[43]` Chen et al. (`arXiv:2509.12795`, `[VERIFY-VENUE]`), `[44]` Qwen Team (2026 blog, paired with `[42]` Qwen3; §7.4 states Ollama tag + digest identify exact weights), and preprints `[45]` (`arXiv:2506.07509`) and `[46]` (`arXiv:2506.04404`, FLUC) with `"et al."` and `[VERIFY-AUTHORS]`. Retained `[CITE: bilingual or non-English robotic/UAV instruction benchmarks]` (§2.4) and `[VERIFY]` on all other entries. Recomputed shares: 37/46 (80.4%) peer-reviewed/archival; 9/46 (19.6%) non-peer-reviewed (8 preprints/tech reports = 17.4% + 1 release blog = 2.2%).
- **D1–D5 (Length, figures, tables, style):** Cut ~33% by removing internal function/variable/file names, repeated envelope bounds, redundant loop pseudocode, and verbose verifier bullets (keeping 4 groups + Table 1). Added Figure 2 (Mermaid learning loop), moved §9.2 error labels to Table 10 (keeping Soak-4 narrative), added §9.3 "Practical Implications for UAV Operators" (auditability, offline use, human request priority; no new numbers), and preserved all LaTeX math and `<!-- Dx -->` comments.

## Table & Section Renumbering (R1 -> P2)
- Tables 1–4 unchanged in role (Table 4 now `D6b` vs. `D8`, $k=3$).
- New **Table 5:** CPU pilot (`D6`, $k=1$) vs. GPU baseline (`D6b`, $k=3$) backend-sensitivity check.
- R1 Tables 5–8 -> **Tables 6–9** (gate summary, disaggregated GPU holdout, safety accounting incl. `D6` pilot row, 5-skill baselines).
- New **Table 10 (§9.2):** Compact deterministic failure taxonomy.
- §5.5–§5.6 merged to §5.5 (loop pseudocode replaced by Figure 2; Algorithm 1 is paired A/B gate).
- Added §9.3 Practical Implications; R1 §9.3–§9.5 -> **§9.4–§9.6**.

## Word Count & Placeholders Remaining
- **Estimated main text word count:** ~7,030 words (§1–§10 incl. tables/math/figures), ~7,460 words (Title/Abstract through Conclusion), ~8,150 raw whitespace tokens across the 65,080-byte file — comfortably below the 9,000-word EAAI target.
- **Data/citation placeholders:** `[[PENDING:D6]]`, `[[PENDING:D6b]]`, `[[PENDING:D7]]`, `[[PENDING:D8]]`, `[[PENDING:D9]]`, `[[PENDING:D10]]`, `[[PENDING:REPOSITORY_URL]]`, `[[AUTHOR]]`, and 1 remaining `[CITE: bilingual or non-English robotic/UAV instruction benchmarks]` (§2.4).
- **Validated D-IDs cited:** `D1`, `D2`, `D3`, `D4`, `D5`, `D6` (metadata only), `D11`, `D12`, `D13`.

## Open Items for Lead Before Submission
1. Populate `[[PENDING:D6]]`, `[[PENDING:D6b]]`, `[[PENDING:D7]]`–`[[PENDING:D10]]` once GPU/CPU campaigns finish; update §5.5/§9.5 if multi-skill rotation merges before submission.
2. Supply the remaining bilingual/non-English UAV benchmark citation (§2.4), verify `[VERIFY]`/`[VERIFY-VENUE]`/`[VERIFY-AUTHORS]` entries in `paper/references.md`, and note the 19.6% non-peer-reviewed share if journal policy requires trimming preprints.
3. Replace `[[AUTHOR]]` and `[[PENDING:REPOSITORY_URL]]`; re-run CI on final submission commit to refresh D13.
