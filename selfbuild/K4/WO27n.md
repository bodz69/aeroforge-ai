# WO27n — Handle the new commands
Only edit src/aeroforge/core/fc/link_gate.py. Import these ready names:
- from aeroforge.core.fc.link_route import read_route
- from aeroforge.core.fc.link_zones import read_zones
- from aeroforge.core.fc.reroute import reroute
In Commands.apply insert this before the line "if self.started:" and leave all other lines as they are:
1. If cmd_name is "SET_ZONES": if self.loaded is False return "LINK_MODE". zones = read_zones(body["zones"]). If zones is None return "LINK_MISSION". Set self.gate.zones = zones and return "accepted".
2. If cmd_name is "REROUTE": if self.started is False return "LINK_MODE". route = read_route(body["waypoints"]). If route is None return "LINK_MISSION". Return reroute(self.gate, route).
## Acceptance
- tests/selfbuild/test_wo27n.py and lint pass.
