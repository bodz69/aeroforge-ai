from aeroforge.core.fc.gate import Gate
from aeroforge.core.fc.priority import priority
from aeroforge.core.fc.override import override
from aeroforge.core.fc.go_home import go_home


def escalate(
    g: Gate,
    now: float,
    position: tuple[float, float, float]
) -> str:
    actions = [
        g.params[f"FS_{k}_ACTION"] for k in g.active if f"FS_{k}_ACTION" in g.params
    ]
    action = priority(g.action, actions)

    if action != g.action:
        if action == "RTL":
            action = go_home(g, position)
        g.action = action
        g.anchor = position
        g.started = now
        g.flight.timer = 0.0
        g.flight.mode = override(g.flight.mode, action)

    return f"ACTION_{action}"
