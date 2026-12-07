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
