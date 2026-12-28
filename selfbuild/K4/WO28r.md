# WO28r — Is the vehicle outside the fence
Only create src/aeroforge/core/fc/fence.py. No examples or I/O. Import math and: from typing import Any
Define breached(params: dict[str, Any], position: tuple[float, float, float]) -> bool. position is (north, east, down) relative to home, so the height is -position[2].
1. If params.get("GF_ENABLE", False) is not True return False.
2. Return True if math.hypot(position[0], position[1]) > params["GF_RADIUS_M"] or -position[2] > params["GF_CEILING_M"], otherwise False.
## Acceptance
- tests/selfbuild/test_wo28r.py and lint pass.
