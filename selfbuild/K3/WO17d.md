# WO17d — Change one import
Edit only src/aeroforge/core/fc/inertial.py. For the import of rotate change the module
path aeroforge.core.sim6.model to aeroforge.core.fc.rotation. Keep all other lines identical.
No simulator imports. Sensor data only, never truth.
## Acceptance
- tests/selfbuild/test_wo17d.py, Ruff and strict mypy pass.
