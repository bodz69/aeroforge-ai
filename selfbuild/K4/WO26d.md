# WO26d — Keep an operator hold
Only edit src/aeroforge/core/fc/guidance.py. Add one check as the very first statement of guidance: if g.hold is True and g.flight.mode == "HOLD" and g.action != "HOLD", return g.anchor. Nothing else happens in that case, the hold has no time limit. Leave all existing lines as they are: a protective hold (g.action == "HOLD") still lands after 6 s.
## Acceptance
- tests/selfbuild/test_wo26d.py and lint pass.
