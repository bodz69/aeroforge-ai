# WO1 — Motor mixer (SUPERSEDED: too large for the 9.7B model, split into WO1a–WO1d; its test is the WO1d exam)

Create the new file `src/aeroforge/core/fc/mixer.py` (and an empty `src/aeroforge/core/fc/__init__.py` if it does not
exist). Python 3.12, standard library only, full type hints. Do not edit any other file.

## Conventions (must match the simulator `aeroforge.core.sim6`)
- A vehicle is a dict loaded from `contracts/core/vehicles/*.json`. Fields used: `frame` ("quad_x" → n=4,
  "hexa_x" → n=6, "octa_x" → n=8), `arm_length_m` (L), `prop.k_thrust` (kt), `prop.k_torque` (kq),
  `motor.max_rpm`.
- Body frame FRD: x forward, y right, z down. Rotor j for j in 0..n/2-1 sits at angle a_j = (j + 0.5)·2π/n,
  position (L·cos a_j, L·sin a_j). Rotor j + n/2 sits exactly opposite: (−L·cos a_j, −L·sin a_j).
- Rotor i with squared speed s_i (rad²/s²) produces thrust kt·s_i along −z (upwards).
- Roll torque τx = Σ_i (−y_i)·kt·s_i, pitch torque τy = Σ_i (x_i)·kt·s_i (y_i, x_i = rotor position).
- Yaw torque τz = kq·(Σ_{i even} s_i − Σ_{i odd} s_i).
- Collective thrust T = kt·Σ_i s_i.

## Required API
- `allocation_matrix(vehicle: dict) -> list[list[float]]`: 4 rows (T, τx, τy, τz) × n columns, such that
  wrench = M · s.
- `allocate(vehicle: dict, thrust: float, tx: float, ty: float, tz: float) -> list[float]`: squared speeds s
  (length n) solving M·s = wrench with the minimum-norm solution (pseudo-inverse M^T (M M^T)^-1, compute the 4×4
  inverse yourself), then clip every s_i to [0, s_max] where s_max = (max_rpm·2π/60)².

## Acceptance
- `allocation_matrix` reproduces the simulator's thrust and torques for random rotor speeds on both example vehicles.
- `allocate` followed by `allocation_matrix` returns the requested wrench (relative error < 1e-6) for feasible requests.
- `allocate` never returns a negative value or a value above s_max.
- `python tests/selfbuild/test_wo1_mixer.py` exits with status 0.
