# WO17b — Rotate specific force
Create only src/aeroforge/core/fc/rotation.py. Python 3.12 strict types. No imports, demos or comments.
Define rotate(q: tuple[float,float,float,float], v: tuple[float,float,float]) -> tuple[float,float,float].
Rotate body to NED by unit quaternion q in w,x,y,z order. For v=(a,b,c), compute (i,j,k) as twice
the cross product of (x,y,z) with v. Return v plus w times (i,j,k) plus the cross product of (x,y,z)
with (i,j,k). Use scalar arithmetic. Example (0,0,0,1) sends (1,2,3) to (-1,-2,3).
Only sensor data, never simulator truth.
## Acceptance
- tests/selfbuild/test_wo17b.py, Ruff and strict mypy pass.
