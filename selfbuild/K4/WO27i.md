# WO27i — Operator return around zones
Only edit src/aeroforge/core/fc/link_action.py. Import the ready function: from aeroforge.core.fc.go_home import go_home
go_home(g, position) prepares the return and gives "RTL", or "LAND" if every way home crosses a zone.
Inside the block 'if result == "accepted":' add as its first line: if command is "RTL", set command = go_home(g, position). All existing lines stay after it, so a return that is not possible becomes a normal LAND command.
## Acceptance
- tests/selfbuild/test_wo27i.py and lint pass.
