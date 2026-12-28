from math import hypot


def hazards(
    link: bool,
    pct: float,
    fix: bool,
    gps: tuple[float, float],
    position: tuple[float, float, float],
    low: float,
    far: float = 10.0,
) -> dict[str, bool]:
    horiz_dist = hypot(position[0] - gps[0], position[1] - gps[1])
    link_fault = not link
    bat_fault = pct <= low
    gps_fault = not fix
    nav_fault = fix and horiz_dist > far
    return {
        "LINK": link_fault,
        "BAT": bat_fault,
        "GPS": gps_fault,
        "NAV": nav_fault,
    }
