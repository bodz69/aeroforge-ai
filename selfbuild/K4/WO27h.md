# WO27h — Protective return around zones
Only edit src/aeroforge/core/fc/escalate.py. Import the ready function: from aeroforge.core.fc.go_home import go_home
go_home(g, position) prepares the return and gives "RTL", or "LAND" if every way home crosses a zone.
Inside the block "if action != g.action:" add as its first line: if action is "RTL", set action = go_home(g, position). All existing lines stay after it.
## Acceptance
- tests/selfbuild/test_wo27h.py and lint pass.
