# WO17c — Repoint three imports
Edit ONLY the Reading import in each of these three existing files:
src/aeroforge/core/fc/controller.py
src/aeroforge/core/fc/frame.py
src/aeroforge/core/fc/measurements.py
In all three change the module path aeroforge.core.sim6.sensors to aeroforge.core.fc.reading.
Keep the imported name Reading. All other lines must remain identical, including functions.
Sensor input only, no truth. Do not add files.
## Acceptance
- tests/selfbuild/test_wo17c.py, Ruff and strict mypy pass.
