def phase(mode: str, index: int, points: list[tuple[float, float, float]], home: tuple[float, float, float]) -> tuple[tuple[float, float, float], str | None]:
    if mode == "ARMED":
        return (0.0, 0.0, 0.0), None
    if mode == "TAKEOFF":
        return home, "takeoff"
    if mode == "MISSION":
        return points[index], f"waypoint_{index + 1}"
    if mode == "HOLD":
        return points[-1], None
    if mode == "RTL":
        return home, "return_to_launch"
    if mode == "LAND":
        return (0.0, 0.0, 1.0), "return_to_launch"
    return (0.0, 0.0, 0.0), None