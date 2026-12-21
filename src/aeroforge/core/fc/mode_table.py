# Mode transitions

TRANSITIONS = {
    "DISARMED": ("ARMED",),
    "ARMED": ("DISARMED", "TAKEOFF",),
    "TAKEOFF": ("MISSION", "NAV", "HOLD", "LAND",),
    "MISSION": ("HOLD", "LAND",),
    "NAV": ("HOLD", "LAND",),
    "HOLD": ("MISSION", "NAV", "RTL", "LAND",),
    "RTL": ("LAND",),
    "LAND": ("DISARMED",),
}