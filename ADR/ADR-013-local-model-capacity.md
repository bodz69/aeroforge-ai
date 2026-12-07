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
