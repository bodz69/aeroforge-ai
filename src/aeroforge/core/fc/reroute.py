from aeroforge.core.fc.gate import Gate


def reroute(g: Gate, route: list[tuple[float, float]]) -> str:
    """
    Replace waypoints left during an operator hold.

    Parameters
    ----------
    g : Gate
        The current gate state.
    route : list[tuple[float, float]]
        The new waypoints (north, east) to set.

    Returns
    -------
    str
        "LINK_PROTECTED" if action is HOLD, RTL, or LAND.
        "LINK_MODE" if hold is not True or mode is not HOLD.
        "accepted" if conditions are met and waypoints are updated.
    """
    # Case 1: Action is HOLD, RTL, or LAND -> return LINK_PROTECTED and change nothing
    if g.action in ("HOLD", "RTL", "LAND"):
        return "LINK_PROTECTED"

    # Case 2: hold is not True or flight.mode != "HOLD" -> return LINK_MODE and change nothing
    if g.hold is not True or g.flight.mode != "HOLD":
        return "LINK_MODE"

    # Case 3: Conditions met -> update state and return accepted
    g.flight.points = [(n, e, g.flight.home[2]) for (n, e) in route]
    g.flight.index = 0
    g.flight.way = []
    g.flight.mode = "MISSION"
    g.hold = False
    return "accepted"
