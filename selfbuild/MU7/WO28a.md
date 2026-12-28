# WO28a — Brake on an interrupted leg

Only edit src/aeroforge/core/fc/steer.py and, if necessary, src/aeroforge/core/fc/inner.py.

In a windy 6.74 m/s mission, switching to the current position for a protective LAND carries the quad 4.62 m before it can stop. Switching to RTL cuts the return corner by 4.66 m. Handle a sudden target change during fast horizontal flight. Brake along the incoming leg before accelerating across it. Keep using the on-board estimate, the measured drag and the vehicle limits. Preserve normal tracking and the K2/K3 controller. Do not use case data, mission-specific constants, simulator state or advance knowledge of the fault. Keep all interfaces and deadlines.

## Acceptance
- tests/selfbuild/test_wo28a.py passes on both vehicles. The local stop stays within 4 m of capture and the return stays within 2 m of the admitted route or the chosen way home. Keep the K3 timings, altitude, speed, landing and clearance checks.
- tests/unit/test_core_fc_k4_25c3.py and lint pass.
- After acceptance the lead releases the core, refreshes the policy pins and repeats the K2, K3, K4 and MU7a matrices.
