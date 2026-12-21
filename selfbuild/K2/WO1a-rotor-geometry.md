# WO1a — Rotor geometry

Create `src/aeroforge/core/fc/__init__.py` (empty) and `src/aeroforge/core/fc/geometry.py`. Python 3.12, standard
library only (`math`), type hints. Do not edit any other file.

Write exactly these two functions:

```python
def rotor_positions(n: int, arm_length: float) -> list[tuple[float, float]]: ...
def spin_signs(n: int) -> list[int]: ...
```

`rotor_positions(n, L)` returns n points (x, y). For j = 0 .. n/2 − 1:
- angle a = (j + 0.5) * 2 * math.pi / n
- point j = (L * cos(a), L * sin(a))
- point j + n/2 = (−L * cos(a), −L * sin(a))   (the opposite point)

Example: n = 4, L = 1 → [(0.7071, 0.7071), (−0.7071, 0.7071), (−0.7071, −0.7071), (0.7071, −0.7071)].

`spin_signs(n)` returns +1 for even index and −1 for odd index. Example: n = 4 → [1, −1, 1, −1].

## Acceptance
- `rotor_positions(4, 1.0)` equals the example above (tolerance 1e-9) and works for n = 6 and n = 8.
- `spin_signs(6)` is [1, −1, 1, −1, 1, −1].
- `python tests/selfbuild/test_wo1a_geometry.py` exits with status 0.
