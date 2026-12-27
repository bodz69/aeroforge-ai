# AeroForge AI

AeroForge is a research system for UAV mission AI in simulation. A local language model (Qwen3.5-9B, 4-bit, served by
Ollama) proposes. Deterministic code admits and executes the proposals, and independent verifiers judge every result.
Nothing here flies a physical aircraft.

## Components

| Area | Path | What it is |
|---|---|---|
| Mission skills | `src/aeroforge/skills`, `contracts/skills`, `evals/` | Open-skill framework with 7 bilingual skills: plan, preflight, calc, geofence, diagnose, charge and delivery_route. Each skill has frozen dev and holdout banks. |
| Execution and verification | `src/aeroforge/core_runner`, `src/aeroforge/verification`, `policies/` | Admission, simulation runs, and verifiers that recompute results from recorded evidence. |
| Delivery digital twin | `src/aeroforge/twin` | Energy-aware multirotor twin used by the delivery skills. |
| AeroForge Core | `src/aeroforge/core` | Own flight stack without PX4. `params`/`vehicle` (K0), `sim6` 6-DoF simulator (K1), and `fc` flight controller written by AeroForge's own AI (K2 mission, K3 failsafes and pre-arm). See `docs/AEROFORGE_CORE_PLAN.md`. |
| Self-build | `selfbuild/`, `src/aeroforge/code.py` | Protocol for the local model to implement work orders against exams it cannot see. Rounds are recorded in `selfbuild/LEDGER.md`. |
| Learning (retired) | `src/aeroforge/learning` | Text-lesson learner, which made no weight updates. Retired 2026-12-22. See `docs/archive/TEXT_LESSONS.md`. |
| Weight fine-tuning | `scripts/t1`, `docs/protocols/finetune_t1.md` | Pre-registered QLoRA experiment T1 and its results. |
| API and dashboard | `src/aeroforge/api`, `ui/dist` | HTTP API and dashboards. Mission control is at `/aero/`. Reads are public; writes need a bearer token. |
| Papers | `paper/`, `paper2/` | Manuscripts. Every number is traced to `DATA_STATUS.md`. |

The v1 `uav_runner` is **RETIRED** and retained for the papers and historical K2/K3 evidence.
The v2 worker runs AeroForge Core on the same Linux host with libseccomp.so.2. See
[the K4 campaign](docs/K4_CAMPAIGN.md) for release and acceptance status.

## Results so far

- **Core K2:** Takeoff → Navigate → RTL → Land passes the independent verifier 20/20 for each vehicle (quad, hexa) with wind.
  See `docs/K2_CAMPAIGN.md`.
- **Core K3:** failsafes (link, battery, GPS, navigation) passed 338/338 cases. Pre-arm denials passed 16/16. Property tests ran
  10,000 random sequences. See `docs/K3_CAMPAIGN.md`.
- **Text lessons (retired):** over 48 h, 3/97 candidates passed the dev gate. They did not transfer to the frozen holdout
  (paper 1).
- **QLoRA T1:** Holm-significant gains on calc, geofence and diagnose, but fewer unsafe requests rejected on calc, charge
  and delivery_route. It was not promoted. See `docs/protocols/finetune_t1.md`.

## Development

Requires Python 3.12. `bash scripts/ci.sh` installs pinned tools in `.venv`, then runs ruff, mypy (strict),
import-linter and the test suite. Set `AEROFORGE_DATA_DIR` to override the data directory (default `./var`).
Self-build exams in `tests/selfbuild/` are excluded from CI on purpose.

Architecture decisions are in `ADR/`. A detailed architecture overview in Vietnamese is in `docs/KIEN_TRUC.md`.
The running log is in `STATUS.md`.
Call `aeroforge.logging.configure_logging()` at process startup to emit JSON logs to standard error.
