from aeroforge.core.fc.modes import can_transition


class FlightState:
    def __init__(self, points: list[tuple[float, float, float]], altitude: float) -> None:
        self.points = points
        self.home = (0.0, 0.0, -altitude)
        self.mode = "DISARMED"
        self.index = 0
        self.timer = 0.0
        self.way: list[tuple[float, float, float]] = []
        self.accept = 0.9

    def arm(self) -> None:
        if can_transition(self.mode, "ARMED") is False:
            raise ValueError
        self.mode = "ARMED"

    def touchdown(self, down: float, speed: float, dt: float) -> bool:
        if self.mode == "LAND" and down >= -0.20 and abs(speed) <= 0.18:
            self.timer += dt
            return self.timer >= 0.5
        self.timer = 0.0
        return False
