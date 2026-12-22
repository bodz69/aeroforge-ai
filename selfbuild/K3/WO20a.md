# WO20a — Sensor fault predicates
Create only src/aeroforge/core/fc/hazards.py. Python 3.12 strict typing. No demo, comments, extra functions or suppressions.
Use sensor inputs and estimates only. Never access simulator truth.
Import only hypot from math. Define hazards(link: bool, pct: float, fix: bool, gps: tuple[float,float],
position: tuple[float,float,float], low: float) -> dict[str,bool].
Return exactly four booleans keyed by LINK (link down), BAT (pct at or below low),
GPS (no fix), NAV (fix valid AND horizontal distance between gps and position strictly greater than 10 m).
Ignore position[2]. Example valid fix (6,8) and estimate (0,0,-20) is not inconsistent.

## Acceptance
- tests/selfbuild/test_wo20a.py, Ruff and strict mypy pass.
