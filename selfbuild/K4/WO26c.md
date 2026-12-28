# WO26c — Apply an operator command
Only edit src/aeroforge/core/fc/link_action.py. Keep the signature of action, the call of permit and the returned result. If the result is not "accepted" change nothing.
If it is "accepted":
- set g.anchor = position, g.started = now, g.flight.timer = 0.0 and g.flight.mode = command, as today
- set g.hold to True if command is "HOLD", else to False
- set g.action = "LAND" only if command is "LAND". For "HOLD" and "RTL" leave g.action as it is, so that a later command or a protective action can still take over.
## Acceptance
- tests/selfbuild/test_wo26c.py and lint pass.
