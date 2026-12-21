# Self-build ledger

| Date | Work order | Attempts | Sandbox tests | AI reviewer | Lead review | Merged | Notes |
|---|---|---|---|---|---|---|---|
| 2026-12-22 | K0 params, K1 sim6 | — | — | — | done | yes | written by codex (external), before the self-build rule |
| 2026-12-22 | WO1 mixer (whole) | 1 round, 3 model calls | FAIL (NameError) | REJECT | too large: undefined table, rotors not paired opposite, yaw sign flipped, garbled pseudo-inverse | no | split into WO1a–WO1d; first run was single-round (no feedback loop yet) |
| 2026-12-22 | WO1a | 1 | FAIL | REJECT | confirmed | no | Interleaved opposite rotors instead of placing them half a turn apart in the list. |
| 2026-12-22 | WO1a | 2 | PASS | APPROVE | accepted | yes | Corrected indexing. Local exam, Ruff and strict mypy passed. |
