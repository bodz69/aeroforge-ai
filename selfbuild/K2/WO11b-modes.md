# WO11b — Mode permission lookup

Create only `src/aeroforge/core/fc/modes.py`. Python 3.12. Feedback must use sensors only, never simulator truth.
1. Import and re-export TRANSITIONS under its own name from aeroforge.core.fc.mode_table. Do not redefine it.
2. Implement `can_transition(source: str, destination: str) -> bool`.
3. Look up the tuple for source, defaulting to empty for unknown sources.
4. Return whether destination belongs to that tuple. Example RTL has 1 destination, LAND,
   so RTL to LAND returns True and RTL to DISARMED returns False.

## Acceptance
- Only the imported table determines permission.
- `python tests/selfbuild/test_wo11_modes.py` exits 0.
