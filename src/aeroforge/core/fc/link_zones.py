import math
from typing import Any


def read_zones(value: Any) -> list[tuple[float, float, float]] | None:
    """Read a list of zones and validate each entry.
    
    Validates that value is a list with at most 8 entries.
    Each entry must be a dict with exactly the keys "north_m", "east_m", "radius_m".
    Values must be int or float (not bool), finite, and radius must be > 0.
    
    Returns a list of tuples of floats or None if any input is invalid.
    """
    if not isinstance(value, list):
        return None
    
    if len(value) > 8:
        return None
    
    result = []
    for entry in value:
        if not isinstance(entry, dict):
            return None
        
        # Check for exactly the required keys
        if set(entry.keys()) != {"north_m", "east_m", "radius_m"}:
            return None
        
        north_m = entry["north_m"]
        east_m = entry["east_m"]
        radius_m = entry["radius_m"]
        
        # Check types are exactly int or float (not bool)
        if isinstance(north_m, bool) or isinstance(east_m, bool) or isinstance(radius_m, bool):
            return None
        
        # Check types are int or float
        if not isinstance(north_m, (int, float)) or not isinstance(east_m, (int, float)) or not isinstance(radius_m, (int, float)):
            return None
        
        # Check values are finite, using abs first to avoid OverflowError for very large integers
        if any(abs(v) > 10000 or not math.isfinite(v) for v in (north_m, east_m, radius_m)):
            return None
        
        # Check radius > 0
        if radius_m <= 0:
            return None
        
        result.append((float(north_m), float(east_m), float(radius_m)))
    
    return result
