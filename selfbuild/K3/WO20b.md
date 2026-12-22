# WO20b — Debounce faults and emit catalogue edges
Create only src/aeroforge/core/fc/confirm.py. Python 3.12 strict typing. No demo, comments, extra functions or suppressions.
Use sensor inputs and estimates only. Never access simulator truth.
Import only Any from typing. Define confirm(now: float, bad: dict[str,bool], params: dict[str,Any],
since: dict[str,float], active: set[str]) -> list[str]. Mutate since and active in place.
For each key in bad in insertion order:
- When true, remember its first true timestamp in since without overwriting it. Delay seconds from
params key FS_<key>_DELAY_S, default zero. Once elapsed >= delay and key not in active, add key
to active and append message FS_<key>. No repeated messages.
- When false, forget the timestamp if present. Only if key was active remove it and append CLEAR_<key>.
Return the list of messages, empty if no edges. Example LINK true at t=1 with delay 3 becomes active at t=4.

## Acceptance
- tests/selfbuild/test_wo20b.py, Ruff and strict mypy pass.
