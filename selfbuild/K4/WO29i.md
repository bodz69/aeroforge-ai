# WO29i — The pilot reports the speed
Only edit src/aeroforge/core/fc/pilot.py. The function monitor is ready: its last parameter is already velocity. Leave monitor.py as it is.
In fly_step give monitor one more argument at the end: velocity. Everything else stays.
## Acceptance
- tests/selfbuild/test_wo29i.py and lint pass.
