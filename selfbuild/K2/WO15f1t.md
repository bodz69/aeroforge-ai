# WO15f1t — Fixed-size gyro and accelerometer triples

Create only `src/aeroforge/core/fc/measurements.py`. Sensors only, never simulator truth. Python 3.12 strict typing.
Import only Reading from aeroforge.core.sim6.sensors. Define Vec locally as tuple[float,float,float].
Implement measurements(sensors: list[Reading]) -> tuple[Vec,Vec,tuple[float,...] | None,float | None].
Build a dictionary mapping each reading.kind to reading.values, excluding readings whose fix is False.
Values are tuple[float,...]. Read the "gyro" and "accel" entries into local variables g and a. Both always exist.
Result has four elements:
1. A literal fixed-length triple with g[0], g[1], g[2]. Explicit indices are mandatory for mypy.
2. Another literal triple with a[0], a[1], a[2].
3. Optional "gps" tuple, None if absent.
4. A scalar, element zero of "baro" if present, otherwise None.
No slicing, casts, suppressions, tuple() calls, comments or demos.
Example gyro (1,2,3), accel (0,0,-9) without optional readings gives ((1,2,3),(0,0,-9),None,None).

## Acceptance
- tests/selfbuild/test_wo15f1.py and both linters pass. Judge only the current run.
