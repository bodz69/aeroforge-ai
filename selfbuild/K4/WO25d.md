# WO25d — Wire straight legs into outer
Only change src/aeroforge/core/fc/outer.py. Import steer from aeroforge.core.fc.steer. In outer when s.cruise_mps is not None use steer(s, (target[0],target[1]), (acceleration[0],acceleration[1]), dt) for north and east accelerations. Otherwise retain existing two horizontal demand calls for historical callers. Always keep existing down demand and thrust mapping. Do not change the signature. Sensor estimates only.
Keep the implementation concise. No main block, examples, tests, print or other I/O. Preserve all unrelated code. Use annotated signatures and no unused imports.
## Acceptance
- tests/selfbuild/test_wo25d.py, Ruff and strict mypy pass.
