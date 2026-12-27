# WO24d — AeroLink receiver and acknowledgments
Only create src/aeroforge/core/fc/link.py. Import decode from aeroforge.core.fc.link_decode, Commands from aeroforge.core.fc.link_gate, Any from typing.
Define class Link with constructor (self, commands: Commands) -> None. Store commands, last sequence initially -1 and heartbeat time initially absent. Method alive(self, now: float) -> bool is true only when a valid heartbeat has age within [0,1] simulated seconds.
Method receive(self, raw: bytes, now: float, health: dict[str, Any], position: tuple[float,float,float]) -> dict[str, Any] | None:
- decode(raw) returns frame dict or raises ValueError. Decode failure yields ACK body with seq -1 and result LINK_FRAME. Invalid frames must have no effects.
- For a decoded frame with seq <= last sequence, future sim_s, or age >1 s, return ACK body with its seq and result LINK_STALE without side effects.
- Consume fresh sequence even on command denial. On HEARTBEAT store sim_s as heartbeat time and return None.
- For COMMAND call commands.apply(frame body, now, health copy with LINK set to alive(now), position) once. Return ACK body with frame seq and result from apply. Use exactly keys seq and result. No simulator truth or I/O.
Store heartbeat time as float | None. Use the frame timestamp, never arrival time, for its age. Do not modify the caller health dict. Delayed and future heartbeats have separate exam cases.
Keep the implementation concise. No main block, examples, tests, print or other I/O. Preserve all unrelated code. Use annotated signatures and no unused imports.
## Acceptance
- tests/selfbuild/test_wo24d.py, Ruff and strict mypy pass.
