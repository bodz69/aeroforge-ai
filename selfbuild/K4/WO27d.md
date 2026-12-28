# WO27d — Remember the way home
Only edit src/aeroforge/core/fc/flight_state.py. In FlightState.__init__ add one more attribute at the end: self.way: list[tuple[float, float, float]] = []
It holds the points still to pass during a return before home itself. Change nothing else.
## Acceptance
- tests/selfbuild/test_wo27d.py and lint pass.
