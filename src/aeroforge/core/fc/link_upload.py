import json
from typing import Any


def upload(body: dict[str, Any], inputs: dict[str, Any], loaded: bool, mode: str) -> str:
    if loaded or mode != "DISARMED":
        return "LINK_MODE"
    if set(body.keys()) != {"command", "inputs"}:
        return "LINK_MISSION"
    if json.dumps(body["inputs"], sort_keys=True) == json.dumps(inputs, sort_keys=True):
        return "accepted"
    return "LINK_MISSION"
