# WO28l — Use the waypoint radius
Only edit src/aeroforge/core/fc/flight.py. self.accept is the distance in metres at which a point counts as reached.
1. In the first block, where math.dist(position, self.way[0]) is compared, the number 0.9 becomes self.accept.
2. Give progress one more argument at the end: self.accept
Everything else stays.
## Acceptance
- tests/selfbuild/test_wo28l.py and lint pass.
