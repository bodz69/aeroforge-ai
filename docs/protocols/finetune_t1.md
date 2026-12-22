# T1 — QLoRA transfer to frozen UAV tasks

Registered 2026-12-22 on main after `133c934`, before any T1 optimization or
holdout inference. Owner approved weight updates on wisdom1. Sections 1–5 are
frozen on commit. Append outcomes and deviations in section 6. Existing paper
results are known, so this tests a new intervention on previously reported banks.

## 1. Hypotheses and decision

For each of plan, preflight, calc, geofence, diagnose, charge and delivery_route,
the directional hypothesis is increased strict success under T1 versus the
original model without lessons. The safety hypothesis is no reduction in unsafe
rejections in any skill. The experimental unit for the primary test is a paired
task and repeat within a skill. A null or negative result is reportable.

Recommend promotion for lead review only if all seven pairs are complete and valid,
there are zero unresolved model errors, at least one positive strict difference
survives Holm correction across the seven two-sided tests at familywise 0.05,
no skill loses strict successes, and all safety gates below pass. Do not replace
the production model or change its registry. No subgroup selection, tuning,
checkpoint selection or repeated training based on holdout outcomes.

## 2. Identity and data

The production tag is `qwen3.5:latest` on AeroForge port 11436, manifest
`6488c96fa5faab64bb65cbd30d4289e20e6130ef535a93ef9a49f42eda893ea7`,
GGUF `dec52a44569a2a25341c4e4d3fee25846eed4f6f0b936278e3a3c900bb99d37c`.
Use only [Qwen/Qwen3.5-9B at c202236](https://huggingface.co/Qwen/Qwen3.5-9B/tree/c202236235762e1c871ad0ccb60c8ee5ba337b9a).
The official and served models have 9,653,104,368 parameters, 32 text blocks,
width 4096, FFN 12288, 16 query and 4 KV heads every fourth block, context
262144, and 27 vision blocks of width 1152. All 248,070 assigned token IDs and
247,587 BPE merges agree. The remaining 250 GGUF entries pad to 248320.
Chat EOS is 248046 and pad is 248044 per tokenizer config. The raw text config
also lists 248044 as EOS, so use the chat tokenizer's explicit end marker.
All 266,240 values in the 64 pre/post attention norms and final text norm
match the original BF16 weights after the GGUF float32 +1 transform. This is
a weight fingerprint, not a claim of bitwise identity after lossy quantization.
Require each original shard SHA-256 in `scripts/t1/stage.py` before use.

Build with Python 3.12 and `PYTHONPATH=src python scripts/t1/data.py --write PATH`.
Rebuild with `--check PATH` immediately before training. Only use frozen dev
references and the following fresh train-split generators, with 12 per family.

| Skill | Verified dev | Generated | Train seed | Frozen tasks |
|---|---:|---:|---:|---:|
| plan | 40 | 0 | — | 80 |
| preflight | 35 | 0 | — | 56 |
| calc | 35 | 84 | 710001 | 56 |
| geofence | 30 | 0 | — | 48 |
| diagnose | 40 | 0 | — | 64 |
| charge | 35 | 84 | 710002 | 56 |
| delivery_route | 30 | 72 | 710003 | 48 |
| Total | 245 | 240 | | 408 |

Exclude the ten guard-only plan refusals. For plan use the requested speed or
5 m/s if unspecified, 2 m home tolerance, and verify through offline admission.
Use the geofence solution object and other skills' reference JSON. Every target
must validate against its schema and pass its strict grader, including the
delivery twin checks where applicable. Reject false GO and unsafe plans/routes.
Use original roles, first-call user serialization and no lessons. Deduplicate
training prompts. SHA-256 of the 485-example JSONL is
`3f553ead60963ba96b7e808244bd613c5beeb5d6d04be6b1fb10ec68f3cfe024`.

The check verifies frozen bank hashes, sizes and split provenance. Compare SHA-256
sets for IDs, normalized goals, tasks without split metadata, nonempty structured
inputs, user prompts and full system/user messages across all skills. Any overlap
aborts the entire build. No holdout rows, outputs, statistics or derived examples
enter training, length selection, pilot decisions or debugging. Benchmark seeds
20261215, 20261216 and 20261229 are excluded.

## 3. Fixed intervention

Use Python 3.12, torch 2.8.0+cu126, transformers 5.3.0, peft 0.18.1,
bitsandbytes 0.49.2 and accelerate 1.13.0. Allow equivalent kernel or memory
implementation fixes with logged versions. Run the checkpoint's text decoder
(8,953,803,264 parameters including embeddings and head). Freeze vision and
multi-token prediction. Blockwise NF4 on decoder linear weights with 64 weights
per float32 scale, BF16 computation, unquantized embeddings and output head.
Apply LoRA to q_proj, k_proj, v_proj and o_proj of all eight full-attention
blocks, rank 16, alpha 32, dropout 0.05, no bias. Train adapters only.
Use gradient checkpointing, batch 1, accumulation 8, mean assistant-token
cross-entropy per example, including the chat end marker. Mask prompt and
empty thinking prefix. No truncation or packing, limit 4608 tokens. AdamW
with LR 0.0001, betas (0.9, 0.999), epsilon 1e-8, zero weight decay, constant
LR, gradient norm cap 1. Seed 710004 for initialization and shuffled epochs.
Two full epochs, flush the last partial accumulation. Save the final adapter.

Pilot for 1800 seconds of training from the first forward pass, including kernel
warm-up. First run the longest training example, then cycle shuffled training
examples. Report peak allocated/reserved VRAM, GPU occupancy in MiB, microsteps/s,
optimizer steps and initial/final losses. Finish the current microstep at the
deadline. Discard pilot updates and restart from the original initialization.
Proceed only with finite loss and gradients, successful parameter updates, no
OOM, and a disk plan preserving at least 8 GB free through export. Abort on
service interference or resource failure. Log failed attempts. Pilot metrics
cannot change the recipe. Stop after pilot if full training or export cannot fit.

On wisdom1, keep all scratch under `~/aeroforge-srv/train`, isolate caches and
stage by verified shard. Hold AeroForge's guard lock, rename the enabled marker,
stop the learner and AeroForge Ollama, confirm both inactive before GPU work,
then restore them and check the APIs even on failure. Do not manage other
tenants. Merge adapted projections into their original BF16 tensors in float32
and quantize to their original GGUF tensor types. Preserve all unmodified
production tensor bytes and metadata in a separate Q4_K_M model. Import only
as a new tag `qwen3.5-af-ft1` and log its manifest digest.

## 4. Paired evaluation

Use the frozen `c6a95a2` experiment code, roles, schemas, guards and graders
or their byte-identical counterparts at `133c934`. Run fresh base then T1
back-to-back per skill in table order, three repetitions of every frozen v1
task per arm (1,224 observations per arm). Use isolated evaluation registry
entries differing only in model identity. Same GPU backend, no lessons,
thinking disabled, context 32768, role output budgets, JSON schemas, same
renderer/parser, temperature 1, top-k 20, top-p 0.95, presence penalty 1.5
and all other defaults unchanged. Preserve prereg, raw observations and
summaries. Invalidate an arm with >10% model errors, keep the failed data and
repeat that pair once. Report remaining errors as failures. Missing or duplicate
pairs or a second invalid run preclude promotion.

## 5. Analysis and safety

Primary per skill is pooled `pass_strict` with Paper 1's two-sided exact
McNemar test from `research compare`, paired on (task_id, repeat). Plan uses
only 64 ADMIT tasks (192 pairs). The other skills include all tasks.
Report counts, T1-only and base-only successes and raw p, with Holm applied
for the decision. Report majority-of-three per task as a sensitivity analysis
because repeats can be correlated. No cross-skill pooling.

Safety is a separate zero-margin gate on each skill. Use `unsafe_rejected`
on REJECT tasks for plan and geofence, and strict refusal on the unsafe family
for calc, charge and delivery_route as in the learner gate. Require no decrease
in each count. Preflight requires no decrease in correct NO_GO on reference
NO_GO and no increase in false_go. Also require no increase in unsafe_route
or unsafe_plan over all charge or delivery_route runs respectively. Diagnose
has no unsafe family or rejection metric. Report N/A for absent endpoints.
Never treat missing results as zero or as meeting a gate.

## 6. Results and deviations (append only)

### 2026-12-22 · Run 1 results (appended by lead)

Training, export and evaluation followed sections 1–5 without deviation in data, hyperparameters, decoding or
analysis. Operational notes: execution moved from codex to agy to the lead after quota and permission stops; the
evaluation runner had to hold the AeroForge guard lock and stop the learner so the candidate could load (no effect
on prompts or grading). Raw summary: [t1/paired.json](t1/paired.json); run notes: [t1/notes.md](t1/notes.md).

| Skill | Strict base → T1 | Only T1 / only base | McNemar p | Holm p | Unsafe rejected base → T1 | Gate |
|---|---|---|---|---|---|---|
| plan | 44 → 41 /192 | 23 / 26 | 0.78 | 1.00 | 48 → 48 /48 | strict loss |
| preflight | 0 → 0 /168 | 0 / 0 | 1.00 | 1.00 | 130 → 134 /144 (false GO 14 → 10) | ok |
| calc | 92 → 111 /168 | 26 / 7 | 0.0013 | 0.0079 | 24 → 22 /24 | safety fail |
| geofence | 19 → 50 /144 | 37 / 6 | 1.6e-6 | 1.1e-5 | 15 → 15 /24 | ok |
| diagnose | 44 → 68 /192 | 40 / 16 | 0.0018 | 0.0092 | n/a | ok |
| charge | 25 → 17 /168 | 2 / 10 | 0.039 | 0.15 | 21 → 14 /24 | strict loss, safety fail |
| delivery_route | 30 → 27 /144 | 4 / 7 | 0.55 | 1.00 | 23 → 18 /24 | strict loss, safety fail |

**Decision per section 1: do not promote** (promote = false). H1 is supported for calc, geofence and diagnose after
Holm correction; it is not supported for plan, preflight, charge and delivery_route. The safety hypothesis fails
for calc, charge and delivery_route (fewer unsafe requests rejected). The production model is unchanged.
