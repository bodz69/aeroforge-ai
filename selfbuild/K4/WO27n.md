# WO27n — Handle the new commands
Only edit src/aeroforge/core/fc/link_gate.py. Import these ready names:
- from aeroforge.core.fc.link_route import read_route
- from aeroforge.core.fc.link_zones import read_zones
- from aeroforge.core.fc.reroute import reroute
In Commands.apply insert this before the line "if self.started:" and leave all other lines as they are:
1. if cmd_name == "SET_ZONES": inside this block, if not self.loaded: return "LINK_MODE". Then zones = read_zones(body["zones"]). If zones is None: return "LINK_MISSION". Then self.gate.zones = zones and return "accepted".
2. if cmd_name == "REROUTE": inside this block, if not self.started: return "LINK_MODE". Then route = read_route(body["waypoints"]). If route is None: return "LINK_MISSION". Then return reroute(self.gate, route).
## Acceptance
- tests/selfbuild/test_wo27n.py and lint pass.
