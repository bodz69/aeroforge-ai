# Third-party license inventory (baseline v1, 2026-12-08)

| Component | Use | Version / pin | License | Source of evidence |
|---|---|---|---|---|
| Python stdlib | control plane runtime | 3.12.3 | PSF-2.0 | runtime dependencies list is empty (`pyproject.toml`) |
| pytest | dev/CI | 8.3.5 | MIT | installed package metadata |
| ruff | dev/CI | 0.11.13 | MIT | installed package metadata |
| mypy | dev/CI | 1.16.1 | MIT | installed package metadata |
| import-linter | dev/CI | 2.3 | BSD-2-Clause | installed package metadata |
| mavsdk (Python) | UAV runner on sim host | 3.17.2 | BSD-3-Clause | Confirmed 2026-12-08 from the installed dist-info LICENSE.txt (Copyright (c) 2020, MAVSDK Development Team; 3-clause text). Classifier: BSD License. Bundled mavsdk_server binary is MAVSDK C++ (BSD-3-Clause). Runtime deps on sim host: grpcio 1.86.0 (Apache-2.0), protobuf 7.36.2 (BSD-3-Clause), typing_extensions 4.16.0 (PSF-2.0) |
| PX4 SITL + Gazebo image | simulator | px4io/px4-sitl-gazebo@sha256:29a5a1b5… | PX4: BSD-3-Clause; Gazebo: Apache-2.0 | Package SBOM: docs/sbom/px4-sitl-gazebo.dpkg.tsv (954 dpkg packages, Ubuntu 24.04.4, Gazebo Harmonic). Image is pulled, not redistributed by AeroForge; per-package licenses are in the image's /usr/share/doc/*/copyright |
| PX4 parameter metadata + status-text catalog | ground truth for configurator skills (contracts/px4/) | extracted from px4io/px4-sitl-gazebo@sha256:29a5a1b5… (PX4 v1.18.0-beta1-660-g61907962c9) | BSD-3-Clause | parameters.json.xz copied verbatim from /opt/px4-gazebo/etc/extras/; statustext list = `strings` of /opt/px4-gazebo/bin/px4 filtered to user-facing messages (2026-12-22) |
| qwen3-coder:30b | coder + reviewer model | digest 06c1097e… | Apache-2.0 | `ollama show --license` |
| qwen3.5:latest | general model | digest 6488c96f… | Apache-2.0 | `ollama show --license` |

Notes
- No third-party code is vendored in this repository. Remote UAV v1.0.1 code was read as reference only; nothing was copied wholesale (ADR-001).
- The image and model weights are pulled to the sim/model host and are not redistributed by this repo.
- Closed 2026-12-08: mavsdk license text confirmed; simulator image SBOM recorded. Redistributing the image itself would require a per-package license review (not done; not needed for pull-only use).
