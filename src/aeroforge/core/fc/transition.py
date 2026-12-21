from aeroforge.core.fc.modes import can_transition


def transition(mode: str, at_height: bool, finished: bool, at_home: bool, landed: bool) -> str:
    if mode == "ARMED":
        dest = "TAKEOFF"
    elif mode == "TAKEOFF":
        if at_height:
            dest = "MISSION"
        else:
            dest = "TAKEOFF"
    elif mode == "MISSION":
        if finished:
            dest = "HOLD"
        else:
            dest = "MISSION"
    elif mode == "HOLD":
        dest = "RTL"
    elif mode == "RTL":
        if at_home:
            dest = "LAND"
        else:
            dest = "RTL"
    elif mode == "LAND":
        if landed:
            dest = "DISARMED"
        else:
            dest = "LAND"
    elif mode == "DISARMED":
        dest = "DISARMED"
    else:
        dest = mode
    
    if dest != mode:
        if not can_transition(mode, dest):
            raise ValueError(f"Invalid transition from {mode} to {dest}")
    return dest