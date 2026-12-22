# T1 training and evaluation notes (lead, from wisdom1 logs 2026-12-22)

- Base: Qwen/Qwen3.5-9B @ c202236 (matches served qwen3.5 6488c96f…; shards SHA-256 checked), staged to NF4 4-bit (8.3 GB).
- Adapter: LoRA r=16, alpha=32, dropout 0.05 on q/k/v/o projections of the 8 full-attention blocks (every 4th of 32);
  3,932,160 trainable parameters (~0.04% of 9.65 B). AdamW lr 1e-4, 8-step accumulation, 2 epochs.
- Data: 485 examples (245 verified dev + 240 oracle-generated train-split), sha256 3f553ead…cfe024; holdout overlap 0.
- Pilot: 30 min, 405 steps, 0.22 steps/s, peak allocated 9.8 GB / reserved 11.1 GB VRAM (RTX 3060 12 GB), loss mean20 2.36 → 0.62.
- Full training: 2026-12-22 12:48 → 14:03 (4,456 s, 970 steps, 122 optimizer updates), loss mean20 ~1.5 → 0.52, no errors.
- Export: merged + Q4_K_M as new Ollama tag qwen3.5-af-ft1:latest, digest d9281be01b0f61346c97acfff864bd15d3727e844460ab8e0e60eaf2b09c47c8.
  Production tag qwen3.5:latest unchanged (6488c96f…).
- Paired evaluation: 2026-12-22 14:25 → 17:35 (~3 h 10 min), 7 skills, 408 frozen holdout tasks × 3 repeats = 1,224
  observations per arm, 0 model errors in both arms, every pair valid on first attempt.
- During training/eval the AeroForge AI service and learner were paused and restored automatically afterwards.
- Lead observation (hypothesis, not tested): the three skills whose unsafe-rejection dropped (calc, charge,
  delivery_route) are exactly the ones whose training data was dominated by oracle-generated solvable cases.
