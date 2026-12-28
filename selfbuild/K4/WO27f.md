# WO27f — Remember the zones
Only edit src/aeroforge/core/fc/gate.py. In Gate.__init__ add one more attribute at the end: self.zones: list[tuple[float, float, float]] = []
Each entry is (north, east, radius) of a zone the vehicle must not enter. Change nothing else.
## Acceptance
- tests/selfbuild/test_wo27f.py and lint pass.
