# WO29d — The place where the vehicle can stop
Only create src/aeroforge/core/fc/stop_point.py. No examples or I/O. Import math. Define Point = tuple[float, float, float]
Define stop_point(position: Point, velocity: Point, brake: float) -> Point | None. Both points are (north, east, down). brake is a deceleration in m/s².
1. speed = math.hypot(velocity[0], velocity[1])
2. If speed <= 3.5 return None. The vehicle is slow enough to stop where it is.
3. k = speed / (2.0 * brake)
4. Return (position[0] + k * velocity[0], position[1] + k * velocity[1], position[2])
## Acceptance
- tests/selfbuild/test_wo29d.py and lint pass.
