from aeroforge.core.fc.flight_state import FlightState
from aeroforge.core.fc.phase import phase
from aeroforge.core.fc.progress import progress
from aeroforge.core.fc.edges import edges
import math


class Flight(FlightState):
    def step(self, position: tuple[float, float, float], velocity: tuple[float, float, float], dt: float) -> tuple[tuple[float, float, float], list[tuple[str, str]]]:
        if self.mode == "RTL" and self.way:
            if math.dist(position, self.way[0]) <= self.accept:
                self.way = self.way[1:]
            if self.way:
                return self.way[0], []
        old_label = phase(self.mode, self.index, self.points, self.home)[1]
        landed = self.touchdown(position[2], velocity[2], dt)
        self.mode, self.index = progress(self.mode, self.index, self.points, position, self.home, landed, self.accept)
        target, new_label = phase(self.mode, self.index, self.points, self.home)
        return target, edges(old_label, new_label)
