from aeroforge.core.fc.gate import Gate
from aeroforge.core.fc.link_name import name
from aeroforge.core.fc.link_upload import upload
from aeroforge.core.fc.link_arm import arm
from aeroforge.core.fc.link_action import action
from aeroforge.core.fc.link_route import read_route
from aeroforge.core.fc.link_zones import read_zones
from aeroforge.core.fc.reroute import reroute
from typing import Any


class Commands:
    def __init__(self, gate: Gate, inputs: dict[str, Any]) -> None:
        self.gate = gate
        self.inputs = inputs
        self.loaded = False
        self.started = False

    def apply(self, body: dict[str, Any], now: float, health: dict[str, Any], position: tuple[float, float, float], velocity: tuple[float, float, float] = (0.0, 0.0, 0.0)) -> str:
        cmd_name = name(body)
        
        if not cmd_name:
            return "LINK_MODE"
        
        if cmd_name == "SET_ZONES":
            if not self.loaded:
                return "LINK_MODE"
            zones = read_zones(body["zones"])
            if zones is None:
                return "LINK_MISSION"
            self.gate.zones = zones
            return "accepted"
        
        if cmd_name == "REROUTE":
            if not self.started:
                return "LINK_MODE"
            route = read_route(body["waypoints"])
            if route is None:
                return "LINK_MISSION"
            return reroute(self.gate, route)
        
        if cmd_name == "UPLOAD_MISSION":
            result = upload(body, self.inputs, self.loaded, self.gate.flight.mode)
            if result == "accepted":
                self.loaded = True
            return result
        
        if cmd_name == "ARM":
            return arm(self.gate, health, self.loaded, self.started)
        
        if cmd_name == "START":
            if self.loaded and not self.started and self.gate.flight.mode == "ARMED":
                self.started = True
                return "accepted"
            return "LINK_MODE"
        
        if self.started:
            return action(self.gate, cmd_name, now, position, velocity)
        
        return "LINK_MODE"
