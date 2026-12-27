from aeroforge.core.fc.gate import Gate
from aeroforge.core.fc.modes import can_transition


def permit(g: Gate, command: str) -> str:
    """Determine permission status for a command based on Gate state and mode transition rules.

    Returns:
        "LINK_PROTECTED" if the gate is active or has a non-NONE action.
        "accepted" if the command is HOLD, RTL, or LAND and the mode transition is allowed.
        "LINK_MODE" otherwise.
    """
    # Check for active protection
    if g.active or g.action != "NONE":
        return "LINK_PROTECTED"

    # Only allow specific commands to be checked against mode transitions
    if command in ("HOLD", "RTL", "LAND"):
        if can_transition(g.flight.mode, command):
            return "accepted"

    return "LINK_MODE"

