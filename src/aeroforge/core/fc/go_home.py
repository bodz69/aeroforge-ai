from aeroforge.core.fc.gate import Gate
from aeroforge.core.fc.way_home import way_home


def go_home(g: Gate, position: tuple[float, float, float], stop: tuple[float, float, float] | None = None) -> str:
    start = position if stop is None else stop
    corners = [(p[0], p[1]) for p in g.flight.points]
    way = way_home((start[0], start[1]), corners, g.flight.index, g.zones, g.params.get("NAV_ZONE_MARGIN_M", 1.0))
    if way is None:
        return "LAND"
    g.flight.way = [(n, e, g.flight.home[2]) for n, e in way]
    if stop is not None:
        g.flight.way.insert(0, (stop[0], stop[1], g.flight.home[2]))
    return "RTL"
