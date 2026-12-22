from aeroforge.core.fc.gate import Gate
from aeroforge.core.fc.confirm import confirm
from aeroforge.core.fc.escalate import escalate
from aeroforge.core.fc.triggered import triggered

def respond(g: Gate, now: float, position: tuple[float,float,float], bad: dict[str,bool]) -> list[str]:
    messages = confirm(now, bad, g.params, g.since, g.active)
    if triggered(messages):
        messages.append(escalate(g, now, position))
    return messages