# WO3 — Body attitude error

Create only `src/aeroforge/core/fc/attitude.py`. Python 3.12, stdlib, full type hints.
Feedback must come from sensor estimates only, never simulator truth.
Use unit quaternions (w,x,y,z) rotating FRD body into NED as in sim6.

`attitude_error(estimate: tuple[float, float, float, float], target: tuple[float, float, float, float]) -> tuple[float, float, float]`

1. Conjugate the estimate by negating its vector part.
2. Multiply conjugated estimate on the left by target on the right (Hamilton product).
   For factors (a,u) and (b,v) the scalar is ab minus dot(u,v), vector is av + bu + cross(u,v).
3. Return the three vector components multiplied by −2 if the product scalar is negative, otherwise by +2.

Example estimate (1,0,0,0), target (−0.8,0,0,−0.6) gives scalar −0.8 and error (0,0,1.2).

## Acceptance
- Identity, sign equivalents away from 180 degrees, tiny angles and mixed axes pass.
- `python tests/selfbuild/test_wo3_attitude_error.py` exits 0.
