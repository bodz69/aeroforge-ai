# WO25b — Straight leg velocity vector
Only create src/aeroforge/core/fc/track.py. Define Point = tuple[float, float] and a pure track(start: Point, end: Point, position: Point, cruise: float) -> Point. Horizontal north/east metres, estimated position only. Cruise positive. Use math.hypot.
Resolve the vector from position to end along the unit leg direction (start to end) and perpendicular to it. Along the leg command 0.55 times signed remaining metres, clamped to plus or minus cruise. Add the perpendicular error vector times 0.95 to correct cross-track drift. If start equals end instead use 0.55 times the full error vector. Finally if the resulting velocity length exceeds cruise shorten it uniformly to cruise. Return the two components. No simulator imports.
Keep the implementation concise. No main block, examples, tests, print or other I/O. Preserve all unrelated code. Use annotated signatures and no unused imports.
## Acceptance
- tests/selfbuild/test_wo25b.py, Ruff and strict mypy pass.
