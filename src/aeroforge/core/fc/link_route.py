import math
from typing import Any


def read_route(value: Any) -> list[tuple[float, float]] | None:
    if not isinstance(value, list):
        return None
    if len(value) < 1 or len(value) > 5:
        return None
    result = []
    for w in value:
        if not isinstance(w, dict):
            return None
        keys = set(w.keys())
        if keys != {"north_m", "east_m"}:
            return None
        x = w["north_m"]
        y = w["east_m"]
        if not isinstance(x, (int, float)) or isinstance(x, bool):
            return None
        if not isinstance(y, (int, float)) or isinstance(y, bool):
            return None
        if abs(x) > 200 or not math.isfinite(x):
            return None
        if abs(y) > 200 or not math.isfinite(y):
            return None
        result.append((float(x), float(y)))
    return result
