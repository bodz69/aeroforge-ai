# WO1b1 — One rotor contribution

Create only `src/aeroforge/core/fc/mixer.py`, Python 3.12, no dependencies. Implement only
`rotor_column(x: float, y: float, sign: int, kt: float, kq: float) -> tuple[float, float, float, float]`.
No vehicle loading. Return four coefficients in this order:
1. Thrust is kt.
2. Roll is minus y times kt.
3. Pitch is x times kt.
4. Yaw is sign times kq.

For (0.2, −0.3, −1, 1e-5, 2e-7) the result is (1e-5, 3e-6, 2e-6, −2e-7).

## Acceptance
- Preserve tiny coefficients and signs.
- `python tests/selfbuild/test_wo1b1_column.py` exits 0.
