from aeroforge.core.fc.mission import advance_waypoint
from aeroforge.core.fc.arrival import arrival
from aeroforge.core.fc.transition import transition

def progress(
    mode: str,
    index: int,
    points: list[tuple[float, float, float]],
    position: tuple[float, float, float],
    home: tuple[float, float, float],
    landed: bool,
    radius: float = 0.9
) -> tuple[str, int]:
    if mode == "MISSION":
        new_index = advance_waypoint(points, index, position, radius)
    else:
        new_index = index

    at_height, at_home = arrival(position, home)

    finished = new_index == len(points)

    result_mode = transition(mode, at_height, finished, at_home, landed)

    return (result_mode, new_index)
