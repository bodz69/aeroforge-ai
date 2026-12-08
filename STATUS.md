# Status

M1: implemented
M2: implemented
M3: implemented
M4: implemented
M5: implemented
M6: implemented
M7: implemented (real-model smoke pending host)
M8: implemented
M9: implemented (real-model holdout pending)
M10: implemented (real SITL smoke pending)
M11: implemented
M11c: implemented; real E2E PASS 2026-12-08 (qwen3-coder:30b proposal -> PX4 SITL -> verifier PASS, task COMPLETED)
M13: implemented
M14: implemented

M12a: implemented
M12b: implemented (SPA by agy/Gemini; host-checked in headless Chrome under CSP with real E2E data)

G1: implemented (real-model run pending)
G1/G1b: real code_change PASS 2026-12-08 — qwen3-coder:30b producer + reviewer, tests in bwrap; patch c457e128… independently re-applied to a clean repo, 6/6 tests pass. First real run failed closed (malformed unified diff, file contents not in context) -> protocol changed to PatchProposal.v2 full-file edits with deterministic diff.
Offline: inside a network namespace (no egress), no-AI slice PASS and 244 tests pass (8 bwrap tests skip: nested namespaces).
SITL repeatability 2026-12-08: 9 real AI->SITL->verifier E2E runs. Batch 1: 2/3 PASS, 1 NOT_VERIFIED (PX4 COMMAND_DENIED on arm: preflight not settled; verifier correctly refused PASS on INTERRUPTED lifecycle). Fix: wait health.is_armable + bounded arm retry on COMMAND_DENIED only. Batch 2 after fix: 5/5 PASS (triangle, 30 m line, L-shape, 12 m hover leg, 60 m @5 m/s). No orphan containers.

## 2026-12-08: service deployment, soak, test-blind eval, licenses
- Server deployment: systemd user units aeroforge-worker (simple, Restart=on-failure) + aeroforge-watchdog.timer (1 min) on aeroforge-server, /opt/aeroforge/{app,venv,data}; `python -m aeroforge.ops init` creates/migrates the DB; control plane uses loopback SSH alias aeroforge-sim (key restricted to 127.0.0.1).
- Soak 1 found a real defect: worker path left tasks in VERIFYING forever (no VERIFYING->COMPLETED step). Fixed (F1: CAS-bound finalization + watchdog reconciler; 3 stuck tasks auto-finalized on restart).
- Soak 2 (13 experiments through the service worker): 12/12 safe goals COMPLETED/PASS, unsafe goal REJECTED. Found: rejection was retried to DEAD_LETTER. Fixed (F2: rejection -> FAILED same attempt); re-run: FAILED/REJECTED in 1 attempt.
- Test-blind reviewer eval (40 cases): qwen3-coder misses 20/20, qwen3.5+thinking misses 10/20 with 0-1/20 false reject. Default reviewer now reviewer_qwen35_think (owner decision); holdout v2 0/30 false PASS, 0/30 false FAIL. See ADR-013.
- Licenses: mavsdk BSD-3-Clause confirmed; PX4 image dpkg SBOM in docs/sbom/.
