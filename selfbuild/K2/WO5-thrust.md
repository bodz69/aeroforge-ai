# WO5 — Thrust vector to attitude and collective

Create only `src/aeroforge/core/fc/thrust.py`. Python 3.12, math only, no demo.
Use only sensor-derived feedback, never simulator truth. Input is commanded NED force in newtons
for upright flight (down component ≤ 0). Choose shortest tilt from level without extra heading rotation.

`thrust_setpoint(force: tuple[float, float, float]) -> tuple[tuple[float, float, float, float], float]`

1. Collective T is the Euclidean length of force. For zero force return identity quaternion and zero.
2. Desired body down axis d is negative force divided by T.
3. Shortest rotation from NED down to d has scalar w = sqrt((1 + d_z)/2).
   Its vector part is the cross product of NED down with d divided by 2w, i.e. (−d_y, d_x, 0)/(2w).
4. Return ((w,x,y,z), T), the FRD-to-NED unit attitude and collective.

Example force (3,0,−4) gives T=5, d=(−0.6,0,0.8), w=sqrt(0.9), y≈−0.316227766 and x=z=0.

## Acceptance
- Rotating body thrust (0,0,−T) into NED recovers the input, including tiny forces.
- `python tests/selfbuild/test_wo5_thrust.py` exits 0.
