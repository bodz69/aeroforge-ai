# WO28m — Take the waypoint radius from the parameters
Only edit src/aeroforge/core/fc/gate.py. In Gate.__init__, right after self.params = params, add: self.flight.accept = params.get("NAV_ACCEPT_RADIUS_M", self.flight.accept)
Everything else stays.
## Acceptance
- tests/selfbuild/test_wo28m.py and lint pass.
