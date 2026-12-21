# WO14b — Unused strict typing suppression

Edit only `src/aeroforge/core/fc/attitude_p.py`.
Mypy reports an unused ignore comment in main() at line 59.
Limit the edit to that comment. Preserve every executable statement, including
both __name__ checks and the final call to main(). Keep all other lines unchanged.
Feedback remains sensor-derived only, never simulator truth.
Example error (0.1, -0.2, 0.3) and gains (4,5,2) still yield (0.4,-1,0.6).

## Acceptance
- tests/unit/test_core_fc_attitude_p.py passes and the demo prints the same output.
- Ruff and mypy --strict report no errors in attitude_p.py.
