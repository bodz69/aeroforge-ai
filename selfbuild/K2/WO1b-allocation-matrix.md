# WO1b — Allocation matrix

Edit only `src/aeroforge/core/fc/mixer.py` (create it). Python 3.12, standard library only, type hints. It must use
the existing functions `rotor_positions` and `spin_signs` from `aeroforge.core.fc.geometry` (already written; do not
change that file).

Write exactly one public function:

```python
def allocation_matrix(vehicle: dict) -> list[list[float]]: ...
```

Inputs from the vehicle dict: `vehicle["frame"]` ("quad_x" → n = 4, "hexa_x" → n = 6, "octa_x" → n = 8),
`vehicle["arm_length_m"]`, `vehicle["prop"]["k_thrust"]` (kt), `vehicle["prop"]["k_torque"]` (kq).

With (x_i, y_i) = rotor_positions(n, arm_length_m)[i] and sign_i = spin_signs(n)[i], return 4 rows of n numbers:
- row 0 (thrust):  kt
- row 1 (roll):    −y_i * kt
- row 2 (pitch):    x_i * kt
- row 3 (yaw):     sign_i * kq

## Acceptance
- For random rotor speeds the matrix gives the same thrust and torques as the simulator `aeroforge.core.sim6`, on
  both example vehicles in `contracts/core/vehicles/`.
- `python tests/selfbuild/test_wo1b_matrix.py` exits with status 0.
