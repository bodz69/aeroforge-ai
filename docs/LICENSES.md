# Third-party license inventory (baseline v1, 2026-12-08)

| Component | Use | Version / pin | License | Source of evidence |
|---|---|---|---|---|
| Python stdlib | control plane runtime | 3.12.3 | PSF-2.0 | runtime dependencies list is empty (`pyproject.toml`) |
| pytest | dev/CI | 8.3.5 | MIT | installed package metadata |
| ruff | dev/CI | 0.11.13 | MIT | installed package metadata |
| mypy | dev/CI | 1.16.1 | MIT | installed package metadata |
| import-linter | dev/CI | 2.3 | BSD-2-Clause | installed package metadata |
| mavsdk (Python) | UAV runner on sim host | 3.17.2 | BSD-3-Clause (upstream repo) | pip metadata has empty License field — VERIFY against upstream LICENSE before release |
| PX4 SITL + Gazebo image | simulator | px4io/px4-sitl-gazebo@sha256:29a5a1b5… | PX4: BSD-3-Clause; Gazebo: Apache-2.0 | upstream projects; image contains many OS packages — run an SBOM scan before redistribution |
| qwen3-coder:30b | coder + reviewer model | digest 06c1097e… | Apache-2.0 | `ollama show --license` |
| qwen3.5:latest | general model | digest 6488c96f… | Apache-2.0 | `ollama show --license` |

Notes
- No third-party code is vendored in this repository. Remote UAV v1.0.1 code was read as reference only; nothing was copied wholesale (ADR-001).
- The image and model weights are pulled to the sim/model host and are not redistributed by this repo.
- Open items before any external release: confirm mavsdk license text, SBOM of the simulator image.
