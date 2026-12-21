# WO1b2 — Assemble the four rows

Edit only `src/aeroforge/core/fc/mixer.py`. Preserve rotor_column logic. Correct its docstring to describe x,y from body origin in metres, sign as yaw spin sign, kt as thrust and kq as torque per squared angular speed. Add only
`allocation_matrix(vehicle: dict[str, Any]) -> list[list[float]]` (Any from typing).
1. Map vehicle["frame"] quad_x, hexa_x, octa_x to n of 4, 6, 8 respectively.
2. From aeroforge.core.fc.geometry use rotor_positions(n, vehicle["arm_length_m"]) and spin_signs(n).
3. For each rotor i obtain its four coefficients from the existing rotor_column(x, y, sign, kt, kq),
   using position i, sign i and vehicle["prop"]["k_thrust"], vehicle["prop"]["k_torque"].
4. Place coefficient r of rotor i at row r, column i. Return exactly FOUR rows, each of length n.
   Row 0 contains all thrusts, row 1 all rolls, row 2 all pitches, row 3 all yaws.

Example quad_x, arm length sqrt(2), kt=2, kq=0.1. First rotor (1,1) contributes (2,−2,2,0.1).
Rows are [2,2,2,2], [−2,−2,2,2], [2,−2,−2,2], [0.1,−0.1,0.1,−0.1].

## Acceptance
- The hexa_x result has four rows of six entries. All outputs agree with sim6.
- `python tests/selfbuild/test_wo1b_matrix.py` exits 0.
