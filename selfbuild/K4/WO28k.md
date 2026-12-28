# WO28k — The flight knows its waypoint radius
Only edit src/aeroforge/core/fc/flight_state.py. In FlightState.__init__ add one more attribute at the end: self.accept = 0.9
It is the distance in metres at which a waypoint counts as reached. Change nothing else.
## Acceptance
- tests/selfbuild/test_wo28k.py and lint pass.
