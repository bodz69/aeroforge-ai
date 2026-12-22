# WO22a — Confirm and dispatch emergency actions
Create only src/aeroforge/core/fc/respond.py. Python 3.12 strict typing. No demo, comments, extra functions or suppressions.
Use sensor inputs and estimates only. Never access simulator truth.
Use these existing imports from aeroforge.core.fc: Gate from gate, confirm from confirm, priority from priority,
override from override. Define respond(g: Gate, now: float, position: tuple[float,float,float], bad: dict[str,bool]) -> list[str].
Call confirm(now, bad, g.params, g.since, g.active) to get a mutable list of message IDs. It updates g.active.
If any ID begins with FS_ (new fault), compute the strongest action with priority(g.action, requests)
where requests is the list of g.params["FS_"+key+"_ACTION"] for every key in g.active.
Append one ID ACTION_ followed by that strongest name to the messages.
Only when the strongest action differs from g.action:
- Save it in g.action, now in g.started and position in g.anchor.
- Update g.flight.mode using override(g.flight.mode, g.action). Reset g.flight.timer to 0.0.
Always return messages. Never downgrade on clear or recapture on equal priority.
Example NAV with LAND while in MISSION produces ["FS_NAV","ACTION_LAND"] and enters LAND.

## Acceptance
- tests/selfbuild/test_wo22a.py, Ruff and strict mypy pass.
