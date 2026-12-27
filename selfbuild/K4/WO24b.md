# WO24b — Safe action requests
Only create src/aeroforge/core/fc/link_action.py. Define action(g: Gate, command: str, now: float, position: tuple[float,float,float]) -> str. Import Gate from aeroforge.core.fc.gate and can_transition from aeroforge.core.fc.modes.
This handles only HOLD, RTL and LAND (no other command). If g.active is nonempty or g.action is not NONE return LINK_PROTECTED. Refuse unsupported commands or transitions not permitted by can_transition(g.flight.mode,command) with LINK_MODE. Never change state on refusal. On success set g.anchor to estimated position, g.started to now, g.flight.timer to zero, g.flight.mode and g.action both to command, and return accepted (lowercase string). This latches the request for existing K3 guidance and escalation. No truth or simulator imports.
Keep the implementation concise. No main block, examples, tests, print or other I/O. Preserve all unrelated code. Use annotated signatures and no unused imports.
## Acceptance
- tests/selfbuild/test_wo24b.py, Ruff and strict mypy pass.
