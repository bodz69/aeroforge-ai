# ADR-013 Local model capacity

## Context

The current host has an NVIDIA GeForce RTX 3050 with 4 GB of VRAM and 15 GB of system RAM.

## Decision

Use local GGUF models with up to 4 billion parameters at Q4 quantization, served by Ollama or llama.cpp. Defer the master spec model shortlist.

## Change condition

Revisit the shortlist after a host hardware upgrade.
