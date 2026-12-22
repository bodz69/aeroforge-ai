EMERGENCY: dict[str, tuple[str, ...]] = {
    "TAKEOFF": ("HOLD", "RTL", "LAND"),
    "MISSION": ("HOLD", "RTL", "LAND"),
    "NAV": ("HOLD", "RTL", "LAND"),
    "HOLD": ("HOLD", "RTL", "LAND"),
    "RTL": ("HOLD", "RTL", "LAND"),
    "LAND": ("HOLD", "RTL", "LAND"),
}


def override(mode: str, action: str) -> str:
    destinations = EMERGENCY.get(mode)
    if destinations is not None and action in destinations:
        return action
    return mode