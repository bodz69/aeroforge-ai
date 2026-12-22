from typing import Any


def prearm(params: dict[str, Any], health: dict[str, Any]) -> list[str]:
    keys = "GPS HOME IMU MAG LINK BAT".split()
    denial_ids: list[str] = []

    for k in keys:
        required_key = f"ARM_REQUIRE_{k}"
        if params.get(required_key):
            is_healthy = health.get(k, False)
            if not is_healthy:
                denial_ids.append(f"ARM_{k}")

    if params.get("ARM_REQUIRE_GPS"):
        sats = health.get("SATS", -1)
        min_sats: int = params["ARM_MIN_SATS"]
        if sats < min_sats:
            denial_ids.append("ARM_MIN_SATS")

    if params.get("ARM_REQUIRE_BAT"):
        pct = health.get("PCT", -1)
        min_pct: int = params["ARM_MIN_PCT"]
        if pct < min_pct:
            denial_ids.append("ARM_MIN_PCT")

    return denial_ids
