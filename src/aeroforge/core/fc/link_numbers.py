import math
from typing import Any


def numbers(version: Any, seq: Any, sim_s: Any) -> bool:
    """Check numeric header predicate constraints.

    Returns True if and only if:
    - version is exactly int and equals 1
    - seq is exactly int and is >= 0
    - sim_s is exactly int or float, is nonnegative, and if float, is finite.
    """
    # Check version: must be exactly int and value 1
    if type(version) is not int:
        return False
    if version != 1:
        return False

    # Check seq: must be exactly int and value >= 0
    if type(seq) is not int:
        return False
    if seq < 0:
        return False

    # Check sim_s: must be int or float, nonnegative, and if float, finite
    if type(sim_s) is int:
        if sim_s < 0:
            return False
    elif type(sim_s) is float:
        if sim_s < 0:
            return False
        if not math.isfinite(sim_s):
            return False
    else:
        return False

    return True
