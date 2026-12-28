from aeroforge.core.fc.flight import Flight
from aeroforge.core.fc.prearm import prearm
from typing import Any


class Gate:
    def __init__(
        self,
        points: list[tuple[float, float, float]],
        altitude: float,
        params: dict[str, Any]
    ) -> None:
        self.flight = Flight(points, altitude)
        self.params = params
        self.flight.accept = params.get("NAV_ACCEPT_RADIUS_M", self.flight.accept)
        self.since: dict[str, float] = {}
        self.active: set[str] = set()
        self.action: str = "NONE"
        self.anchor: tuple[float, float, float] = (0.0, 0.0, 0.0)
        self.started: float = 0.0
        self.hold: bool = False
        self.zones: list[tuple[float, float, float]] = []

    def arm(self, health: dict[str, Any]) -> list[str]:
        denials = prearm(self.params, health)
        if denials:
            return denials
        self.flight.arm()
        return ["MODE_ARMED"]
