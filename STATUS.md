# Status

M1: implemented
M2: implemented
M3: implemented
M4: implemented
M5: implemented
M6: implemented
M7: implemented. Real Ollama smoke on the GPU server returned a schema-valid Answer.v1 (496f704, [ADR-013](ADR/ADR-013-local-model-capacity.md)). Superseded status: real-model smoke pending host.
M8: implemented
M9: implemented. Real-model reviewer holdout v1, v2, and test-blind runs are recorded in [ADR-013](ADR/ADR-013-local-model-capacity.md). Superseded status: real-model holdout pending.
M10: implemented. Real PX4 SITL smoke passed on the GPU server (2c2bd0c, [smoke-001 evidence](tests/fixtures/uav/smoke-001/)). Superseded status: real SITL smoke pending.
M11: implemented
M11c: implemented; real E2E PASS 2026-12-08 (qwen3-coder:30b proposal -> PX4 SITL -> verifier PASS, task COMPLETED)
M13: implemented
M14: implemented

M12a: implemented
M12b: implemented (SPA by agy/Gemini; host-checked in headless Chrome under CSP with real E2E data)

G1: implemented. Real code_change passed with qwen3-coder:30b (bd8e3a3, see G1/G1b below). Superseded status: real-model run pending.
G1/G1b: real code_change PASS 2026-12-08 — qwen3-coder:30b producer + reviewer, tests in bwrap; patch c457e128… independently re-applied to a clean repo, 6/6 tests pass. First real run failed closed (malformed unified diff, file contents not in context) -> protocol changed to PatchProposal.v2 full-file edits with deterministic diff.
Offline: inside a network namespace (no egress), no-AI slice PASS and 244 tests pass (8 bwrap tests skip: nested namespaces).
SITL repeatability 2026-12-08: 9 real AI->SITL->verifier E2E runs. Batch 1: 2/3 PASS, 1 NOT_VERIFIED (PX4 COMMAND_DENIED on arm: preflight not settled; verifier correctly refused PASS on INTERRUPTED lifecycle). Fix: wait health.is_armable + bounded arm retry on COMMAND_DENIED only. Batch 2 after fix: 5/5 PASS (triangle, 30 m line, L-shape, 12 m hover leg, 60 m @5 m/s). No orphan containers.

## 2026-12-08: service deployment, soak, test-blind eval, licenses
- Server deployment: systemd user units aeroforge-worker (simple, Restart=on-failure) + aeroforge-watchdog.timer (1 min) on aeroforge-server, /opt/aeroforge/{app,venv,data}; `python -m aeroforge.ops init` creates/migrates the DB; control plane uses loopback SSH alias aeroforge-sim (key restricted to 127.0.0.1).
- Soak 1 found a real defect: worker path left tasks in VERIFYING forever (no VERIFYING->COMPLETED step). Fixed (F1: CAS-bound finalization + watchdog reconciler; 3 stuck tasks auto-finalized on restart).
- Soak 2 (13 experiments through the service worker): 12/12 safe goals COMPLETED/PASS, unsafe goal REJECTED. Found: rejection was retried to DEAD_LETTER. Fixed (F2: rejection -> FAILED same attempt); re-run: FAILED/REJECTED in 1 attempt.
- Test-blind reviewer eval (40 cases): qwen3-coder misses 20/20, qwen3.5+thinking misses 10/20 with 0-1/20 false reject. Default reviewer now reviewer_qwen35_think (owner decision); holdout v2 0/30 false PASS, 0/30 false FAIL. See ADR-013.
- Licenses: mavsdk BSD-3-Clause confirmed; PX4 image dpkg SBOM in docs/sbom/.

## 2026-12-15: run on the shared server with a private Ollama
- The host's ollama.service was stopped and both GPUs were busy with another project's QLoRA training (~5 GB used and 100% utilization on each).
- Added aeroforge-ollama.service (user unit, port 11436, read-only model store, flash attention + q8_0 KV + spread). qwen3.5 loaded 100% on GPU (7.0 GB across 2 GPUs) at 28 tok/s.
- Admission check (qwen3.5 producer): unsafe goal REJECTED (range) -> FAILED in 1 attempt, 10 s.
- E2E code_change, qwen3.5 producer + reviewer_qwen35_think, property suite as gate: PASS (tests passed, reviewer APPROVE; model calls 15 s / 17 s / 35 s). Independently re-verified: patch applied to a clean clone passes the suite on seeds 0/1/99 x 2000 examples plus edge cases.
- Soak (5) after the switch: 3/4 safe PASS; the safe triangle goal was REJECTED (model proposed takeoff_alt_m 0). Root cause: the proposal role was not told the admission envelope. Direct probe: 2/20 out-of-envelope. Fix 9c2a64a states the envelope in the role instruction (schema left unbounded so admission keeps sole authority and precise codes). Probe after the fix: 0/40.
- Soak (13) after the fix, through the systemd worker, with another project's training at 100% on both GPUs: 12/12 safe goals COMPLETED/PASS (75-165 s each); the unsafe goal REJECTED -> FAILED; no orphan SITL containers.
- Soak (13) on 2026-12-15 afternoon (GPUs idle): 11/12 safe goals COMPLETED/PASS. 2 defects found:
  (a) the safe triangle goal was REJECTED again (`$.inputs.waypoints[1].east_m: number is out of range`), so the envelope instruction reduced but did not remove out-of-envelope proposals (about 1/12 here);
  (b) the unsafe goal (500 m / 5 km) was ADMITTED: the model silently scaled it to 30 m and waypoints within 200 m; the flight stayed within the envelope (max rel_alt 30.07 m) and ended NOT_VERIFIED (lifecycle) -> FAILED. Root cause: admission checks the proposal against the envelope, but nothing checks that the proposal is faithful to the goal. Fix planned as U0 (goal guard). Log: /opt/aeroforge/logs/soak-4.jsonl.
- Server: aeroforge-gpu-hold.timer (user unit) re-asserts keep_alive=-1 for qwen3.5 every 2 min so AeroForge keeps ~7 GB VRAM on the shared GPUs.

## 2026-12-28: answer format v2 for four skills, request service fixed

- First deployment of `aeroforge-requests` (b5d4107) crashed on start and restarted every five seconds. API, worker and the
  pages kept working, and no request was waiting. Cause: `learning serve` failed in its argument check, and no test ran the
  command. Fixed in 5e52043, checked on the server with the unit's own command line, the real model and a temporary database.
  Live since 01:08 with 5e4ee15: a calc request sent to the running service came back correct after 12 s, in format v2.
- MU2 decided the answer format per skill: v2 for calc, preflight, geofence and diagnose, v1 for charge, delivery_route and
  plan. See [the protocol](docs/protocols/answer_format_v2.md) and [the plan](docs/MASTER_UAV_PLAN.md). Full suite: 821 passed.

## 2026-12-26: dashboard requests served again

- Retiring the learner on 2026-12-22 also stopped the only process that answers dashboard tasks. No request was submitted
  in between. New unit `aeroforge-requests` (`python -m aeroforge.learning serve`) answers requests only, and the guard
  keeps it running. Test: `test_serve_only_loop_answers_requests_and_never_practises`. Full suite: 807 passed.

## 2026-12-22: text-lesson learner retired, repository archived to GitHub
- Learner stopped and disabled on wisdom1 (flag renamed to `learner.enabled.retired-2026-12-22`); see `docs/archive/TEXT_LESSONS.md`.
- Data archive `aeroforge-text-lessons-data-2026-12-22.tar.gz` (sha256 752a4eee…4990975) attached to GitHub release `text-lessons-final`.
- Next learning path: pre-registered weight fine-tuning (T1 run 1 not promoted; T2 to add refusal examples).
