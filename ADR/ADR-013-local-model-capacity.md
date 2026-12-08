# ADR-013 Local model capacity

## Context

The current host has an NVIDIA GeForce RTX 3050 with 4 GB of VRAM and 15 GB of system RAM.

## Decision

Use local GGUF models with up to 4 billion parameters at Q4 quantization, served by Ollama or llama.cpp. Defer the master spec model shortlist.

## Change condition

Revisit the shortlist after a host hardware upgrade.

## Update 2026-12-08
GPU server connected (2x RTX 3060 12 GB, 31 GB RAM) via Tailscale; ssh alias `aeroforge-server`.
Model serving runs there (Ollama 0.32.13), reached by SSH tunnel; `AEROFORGE_OLLAMA_URL` selects it.
Registry pins `qwen3.5:latest` digest 6488c96f…; real smoke passed (Answer.v1 schema-valid, ~1.2 s).
Thinking-capable models need `"thinking": false` for structured output, otherwise thinking consumes
`num_predict` and content is empty (observed). Shortlist candidate qwen3-coder:30b (Q4) to benchmark.

## Reviewer model selection (2026-12-08, measured)
Holdout authored independently by Gemini 4 Neon via Antigravity (evals/holdout/, validated mechanically: 20/20 cases consistent).
| Profile | Dev false PASS | Dev false FAIL | Holdout false PASS | Holdout false FAIL |
|---|---|---|---|---|
| reviewer_qwen35 (qwen3.5 9.7B Q4) | 0/5 | 0/5 | 1/10 | 0/10 |
| coder_qwen3_30b (qwen3-coder 30B-A3B Q4) | 0/5 | 0/5 | 0/10 | 0/10 |
Decision: reviewer = coder_qwen3_30b. qwen3.5 misses the ≤1% reviewer false-PASS target. System PASS still
requires deterministic tests, so system-level false PASS stayed 0 in both. Sample is small (n=10); widen before release.
Citation holdout: recall@10 1.000 (20/20), citation correctness 1.000 (181/181).

## Reviewer holdout v2 (2026-12-08, measured)
+60 cases authored by Gemini 4 Neon High via agy, mechanically validated (0 invalid). Combined holdout (40 defective / 40 clean):
coder_qwen3_30b false PASS 0/40, false FAIL 0/40; reviewer_qwen35 false PASS 1/40, false FAIL 1/40. Decision unchanged.
Caveat: in these cases deterministic tests expose every defect and the reviewer sees test evidence, so this measures
"reviewer never contradicts evidence", not detection of defects the tests miss. Next eval: test-blind seeded defects.

## Update 2026-12-08: test-blind eval, reviewer switched to qwen3.5 with thinking

Test-blind holdout (evals/holdout/review_blind_v1.jsonl, 40 cases by agy/Gemini, mechanically validated:
visible tests pass for every case, defects only in hidden oracle vectors):

| Reviewer | Missed defects | False reject | Invalid |
|---|---|---|---|
| coder_qwen3_30b | 20/20 | 0/20 | 0/40 |
| coder_qwen3_30b, strict per-criterion prompt | 0/20 | 20/20 | 0/40 |
| reviewer_qwen35 (no thinking) | 20/20 | 0/20 | 0/40 |
| reviewer_qwen35_think | 10/20 | 0-1/20 | 2-4/40 |

Holdout v2 (tests visible) for reviewer_qwen35_think: false PASS 0/30, false FAIL 0/30.
Decision (owner request): default reviewer = reviewer_qwen35_think. Invalid output is never PASS.
Caveat: the reviewer still misses about half of the defects that tests do not catch; deterministic tests
remain the primary gate. Thinking calls are slower; one 180 s deadline timeout was seen while another
project's model shared the GPU.

## Update 2026-12-08: single-GPU footprint (owner decision)
The GPU server is shared; another project held ~19.5 GB VRAM and qwen3-coder:30b (17.3 GB weights, ~20 GB
VRAM, needs both GPUs) could not load. Default producer is now coder_primary (qwen3.5, 6.1 GB, ~8-9 GB VRAM)
for UAV proposals and code_change; reviewer stays reviewer_qwen35_think. AeroForge then fits one 12 GB GPU.
coder_qwen3_30b stays in the registry as an option. Quality re-measurement with qwen3.5 as producer: see STATUS.
