# WO1d — Allocate rotor speeds

Edit only `src/aeroforge/core/fc/mixer.py`: ADD one function, keep `allocation_matrix` unchanged. It must use the
existing `allocation_matrix` (same file) and `invert` from `aeroforge.core.fc.linalg` (already written).

```python
def allocate(vehicle: dict, thrust: float, tx: float, ty: float, tz: float) -> list[float]: ...
```

Steps:
1. M = allocation_matrix(vehicle)   (4 rows × n columns); w = [thrust, tx, ty, tz].
2. G = M · Mᵀ (4×4): G[r][c] = Σ_i M[r][i] · M[c][i].
3. y = invert(G) · w   (4 numbers).
4. s_i = Σ_r M[r][i] · y[r]   for every rotor i (this is Mᵀ · y).
5. s_max = (vehicle["motor"]["max_rpm"] · 2π / 60)²; clip every s_i to the range [0, s_max].
6. Return the list s (length n).

## Acceptance
- allocation_matrix(vehicle) · allocate(vehicle, …) reproduces the requested (thrust, tx, ty, tz) within relative
  error 1e-6 for feasible requests, on both example vehicles.
- Every returned value is between 0 and s_max, also for impossible requests.
- `python tests/selfbuild/test_wo1_mixer.py` exits with status 0.
