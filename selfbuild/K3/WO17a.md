# WO17a — Standalone sensor record
Create only src/aeroforge/core/fc/reading.py. Python 3.12, standard library only.
Define a frozen dataclass Reading with these fields in order:
t float, kind str, values tuple[float, ...], sats int or None default None, fix bool or None default None.
No extra functionality, comments, demo, or simulator imports.
## Acceptance
- tests/selfbuild/test_wo17a.py, Ruff and strict mypy pass.
