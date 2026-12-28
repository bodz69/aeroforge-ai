from aeroforge.core.fc.gate import Gate

# Define allowed flight modes for each command.
ALLOWED = {
    "HOLD": {"TAKEOFF", "MISSION", "NAV"},
    "RTL": {"TAKEOFF", "MISSION", "NAV", "HOLD"},
    "LAND": {"TAKEOFF", "MISSION", "NAV", "HOLD", "RTL"},
}


def permit(g: Gate, command: str) -> str:
    """Determine permission status for a command based on Gate state and mode transition rules.

    Returns:
        "LINK_PROTECTED" if the gate is active or has a non-NONE action that is protective.
        "accepted" if the command is allowed by the flight mode.
        "LINK_MODE" otherwise.
    """
    # Check for protective actions running (HOLD, RTL, LAND)
    if g.action in {"HOLD", "RTL", "LAND"} and command != "LAND":
        return "LINK_PROTECTED"

    # Check allowed modes for the command
    if command in ALLOWED and g.flight.mode in ALLOWED[command]:
        return "accepted"

    return "LINK_MODE"
