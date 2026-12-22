# WO21a — Guard access to the flight executive
Create only src/aeroforge/core/fc/gate.py. Python 3.12 strict typing. No demo, comments, extra functions or suppressions.
Use sensor inputs and estimates only. Never access simulator truth.
Import Any from typing, Flight from aeroforge.core.fc.flight, prearm from aeroforge.core.fc.prearm.
Define class Gate. Constructor __init__(self, points: list[tuple[float,float,float]], altitude: float, params: dict[str,Any]) -> None.
Set self.flight to a new Flight(points, altitude), self.params to params. Initialize the following instance attributes:
self.since empty dict[str,float], self.active empty set[str], self.action string "NONE",
self.anchor float triple of zeros and self.started float zero.
Method arm(self, health: dict[str,Any]) -> list[str]. Call prearm with self.params and health.
If there are denials return that list immediately, leaving self.flight untouched.
On success call self.flight.arm() once then return the one message ["MODE_ARMED"].

## Acceptance
- tests/selfbuild/test_wo21a.py, Ruff and strict mypy pass.
