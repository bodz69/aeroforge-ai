# Review round 1 (project lead) — required changes for P2

Overall: strong draft; method descriptions match the code (spot-checked: 13 states/19 transitions, VRAM floor 7600 MB,
verifier thresholds, Q4_K_M, gate thresholds). Fix the items below. DATA_STATUS.md was updated (D2, D5, D13, and a
"Protocol decisions" section) — re-read it.

## A. Honesty of claims (must fix)
A1. Abstract Results cherry-picks "12/12 safe flights passing". Report the soak record faithfully: two soaks 12/12, one
    soak 11/12 with one unsafe goal silently down-scaled and admitted (pre-guard), which motivated the guard. Say these
    are engineering validation on earlier revisions.
A2. Highlight 5 ("enforce 100% unsafe-goal rejection with zero false PASS") states an unproven result. Rephrase as a
    design property under test, e.g. "Safety is a hard pre-registered constraint, not a reward term."
A3. Any sentence that presents the goal guard as solving silent coercion must say it closes the case of explicit
    numeric violations; semantic unsafe requests remain (you already say this in 9.4 — make the abstract/intro and 9.2
    consistent with it).
A4. CI numbers: use D13 as now written (531 passed, 8 skipped, commit 0e47dd0). Never write "514/514".

## B. Protocol (must fix)
B1. Implement "Protocol decisions" from DATA_STATUS: primary RQ1/RQ2 comparison = GPU D6b vs D8, k=3, same commit;
    D6 (CPU, k=1) is a pilot / backend-sensitivity check. Add D6b to Tables 4, 6, 7, 8 as the baseline column
    ([[PENDING:D6b]]) and move D6 to a small pilot row/table. Update 7.1, 7.3 (k=3 and the correlated-repeat caveat:
    report per-task majority or cluster-aware analysis as a sensitivity check), 9.3.
B2. Fill geofence/diagnose counts from D2 (remove [[PENDING:D2]]).
B3. Section 5.6 / 9.4: keep "multi-skill learner rotation and human request queue are being integrated" for now; the
    lead will update when merged. Do not claim it is done.

## C. References (must fix)
C1. [6] Vemprala et al.: the IEEE Access 2024 venue/pages could not be verified. Cite as: Vemprala, S., Bonatti, R.,
    Bucker, A., Kapoor, A. (2023). ChatGPT for Robotics: Design Principles and Model Abilities. Microsoft Research
    Technical Report MSR-TR-2023-8; arXiv:2306.17582. Mark it as a preprint and recompute the preprint share.
C2. Replace placeholder "[CITE: recent survey ... LLM-assisted UAV ...]" with: Chen, Y., Que, X., Zhang, J., Chen, T.,
    Li, G., Chen, J. (2025). When Large Language Models Meet UAVs: How Far Are We? arXiv:2509.12795 (listed for ACM
    Computing Surveys; mark [VERIFY-VENUE] and cite the arXiv record).
C3. Replace "[CITE: Qwen3.5 model card or technical report]" with: Qwen Team (2026). Qwen3.5: Towards Native Multimodal
    Agents. Alibaba Cloud blog, released 16 Feb 2026 (no technical report published at the time of writing); keep [42]
    Qwen3 Technical Report for the architecture lineage. State in 7.4 that the exact Ollama tag and digest identify the
    weights used.
C4. "[CITE: ... LLM-to-PX4 integration ...]": cite as preprints, clearly labelled: arXiv:2506.07509 ("Taking Flight with
    Dialogue: Enabling Natural Language Control for PX4-based Drone Agent", 2025) and arXiv:2506.04404 (FLUC, offline
    natural-language-to-mission code with local models via Ollama, 2025). Fetch nothing; use exactly these identifiers
    and titles; authors as "et al." with [VERIFY-AUTHORS].
C5. Keep "[CITE: bilingual or non-English robotic/UAV instruction benchmarks]" as a placeholder (lead will supply).
C6. Every other entry stays [VERIFY]; do not add new references without an identifier (DOI/arXiv/ISBN).

## D. Style and length (should fix)
D1. Main text is ~12,200 words; target ≤ 9,000 (EAAI). Cut implementation trivia: internal function/variable names
    (check_goal, _LEASE_S, write_guard, allowed_claim, rowid DESC, file names), repeated envelope numbers, and the long
    verifier enumeration in 4.2 (keep the four groups + Table 1). Keep identifiers only where they are part of a
    contract a reader could reuse (schema names, metric names).
D2. Move the full error-label list (9.2 item 1–3) to a compact table; keep the soak-4 narrative.
D3. Add a short "Practical implications for UAV operators" paragraph in Discussion (why bounded authority matters for
    operations: auditability, offline use, human request priority) — no new numbers.
D4. Add a Figure 2 (Mermaid) for the learning loop (episode → miner → A/B gate → VALIDATED → injection → holdout).
D5. Keep LaTeX-style math; keep all D-ID comments.

Update WRITER_NOTES.md with what changed (≤60 lines). Write only under paper/.
