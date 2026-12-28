# WO27e — Fly the way home
Only edit src/aeroforge/core/fc/flight.py. Add import math. Put this block at the very start of Flight.step and leave all existing lines after it as they are:
if self.mode is "RTL" and the list self.way is not empty:
  - if math.dist(position, self.way[0]) is at most 0.9, set self.way = self.way[1:]
  - if self.way is still not empty, return self.way[0], []
When the list is empty the existing lines fly home and land as before.
## Acceptance
- tests/selfbuild/test_wo27e.py and lint pass.
