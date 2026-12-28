import math
from typing import Any


def breached(params: dict[str, Any], position: tuple[float, float, float]) -> bool:
    """Check if the vehicle is outside the fenced area.

    Args:
        params: Dictionary of parameters.
        position: Tuple of (north, east, down) relative to home.

    Returns:
        True if outside the fence, False otherwise.
    """
    if params.get("GF_ENABLE", False) is not True:
        return False
    if math.hypot(position[0], position[1]) > params["GF_RADIUS_M"] or -position[2] > params["GF_CEILING_M"]:
        return True
    return False
