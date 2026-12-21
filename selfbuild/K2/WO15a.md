# WO15a — Per-controller memory

Create only `src/aeroforge/core/fc/memory.py`. Python 3.12, strict type hints, stdlib only. No demo.
Define class Memory with a no-argument constructor. Use only sensor feedback, never simulator truth.
Each instance starts with these writable attributes:
- q is a four-float tuple, identity quaternion (1,0,0,0). previous is a three-float tuple of zeros for gyro.
- p, v, vi and ri are four independent lists of three floats each, all zero.
  They hold NED position, velocity, velocity integral and body rate integral respectively.
- initialized is a bool initially False. No other features.
Example: changing p[0] to 1 leaves v and another instance's p all zero.

## Acceptance
- tests/selfbuild/test_wo15a.py, Ruff and strict mypy pass.
