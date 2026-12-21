from aeroforge.core.fc.flight_state import FlightState
from aeroforge.core.fc.phase import phase
from aeroforge.core.fc.progress import progress
from aeroforge.core.fc.edges import edges


class Flight(FlightState):
    def step(self, position: tuple[float, float, float], velocity: tuple[float, float, float], dt: float) -> tuple[tuple[float, float, float], list[tuple[str, str]]]:
        old_label = phase(self.mode, self.index, self.points, self.home)[1]
        landed = self.touchdown(position[2], velocity[2], dt)
        self.mode, self.index = progress(self.mode, self.index, self.points, position, self.home, landed)
        target, new_label = phase(self.mode, self.index, self.points, self.home)
        return target, edges(old_label, new_label)