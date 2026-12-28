# WO28s — Watch the fence
Only edit src/aeroforge/core/fc/monitor.py. Import the ready function: from aeroforge.core.fc.fence import breached
1. Give hazards one more argument at the end: g.params.get("FS_NAV_ERROR_M", 10.0)
2. Right after the line of bad_flags add: bad_flags["FENCE"] = breached(g.params, position)
Everything else stays. The existing lines then handle the key "FENCE" like the other faults.
## Acceptance
- tests/selfbuild/test_wo28s.py and lint pass.
