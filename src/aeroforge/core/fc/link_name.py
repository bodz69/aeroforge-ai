from typing import Any


def name(body: dict[str, Any]) -> str:
    command = body.get("command")
    if not isinstance(command, str):
        return ""
    if command == "UPLOAD_MISSION":
        return command
    valid_commands = ("ARM", "START", "HOLD", "RTL", "LAND")
    if len(body) == 1 and command in valid_commands:
        return command
    if command == "SET_ZONES" and set(body) == {"command", "zones"}:
        return command
    if command == "REROUTE" and set(body) == {"command", "waypoints"}:
        return command
    return ""
