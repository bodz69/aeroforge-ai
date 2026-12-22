# WO18a — Evaluate eight AFP arming checks
Create only src/aeroforge/core/fc/prearm.py. Python 3.12 strict typing. No demo, comments, extra functions or suppressions.
Use sensor inputs and estimates only. Never access simulator truth.
Import only Any from typing. Define prearm(params: dict[str, Any], health: dict[str, Any]) -> list[str].
Return all applicable denial IDs, empty list on success. Do not modify inputs.
First for each key GPS HOME IMU MAG LINK BAT in that order, if params["ARM_REQUIRE_"+key] is true
and health[key] is false, report the ID ARM_ followed by the key.
Then if GPS is required and health["SATS"] is below params["ARM_MIN_SATS"], report ARM_MIN_SATS.
Finally if BAT is required and health["PCT"] is below params["ARM_MIN_PCT"], report ARM_MIN_PCT.
Equality passes. Example only LINK missing and charge 20 below 30 gives ["ARM_LINK","ARM_MIN_PCT"].

Missing health data must deny. Treat absent boolean keys as False, absent SATS and PCT as -1.
Use health.get with these fail-closed defaults. Never assume missing telemetry healthy.

## Acceptance
- tests/selfbuild/test_wo18a.py, Ruff and strict mypy pass.
