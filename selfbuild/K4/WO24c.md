# WO24c — Vehicle command gate
Only create src/aeroforge/core/fc/link_gate.py. Define class Commands with constructor (self, gate: Gate, inputs: dict[str, Any]) -> None. Store gate and inputs (prevalidated, immutable mission authorized by admission). Set self.loaded and self.started flags to False.
Define method apply(self, body: dict[str, Any], now: float, health: dict[str, Any], position: tuple[float,float,float]) -> str. Import Gate from aeroforge.core.fc.gate, action from aeroforge.core.fc.link_action. Use only estimates. Never change params.
- UPLOAD_MISSION only in DISARMED before loaded. Require exactly command and inputs and match authorized inputs by sorted JSON serialization (distinguish bool/int), else LINK_MISSION. Set loaded True on success.
- Other bodies require exactly one key command of type str. ARM requires loaded, DISARMED, not started. Call gate.arm(health) once. Its first ID MODE_ARMED means success, otherwise return first denial ID.
- START requires loaded and ARMED and not yet started. Set started True. Only this permits the caller to run the pilot.
- Only after START delegate HOLD, RTL, LAND to action(gate, command, now, position), returning its result.
- Success string accepted. Any unsupported command, wrong mode or other invalid request returns LINK_MODE without state change. No disarm command.
Keep the implementation concise. No main block, examples, tests, print or other I/O. Preserve all unrelated code. Use annotated signatures and no unused imports.
## Acceptance
- tests/selfbuild/test_wo24c.py, Ruff and strict mypy pass.
