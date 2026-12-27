from typing import Any

from aeroforge.core.fc.link_wire import wire
from aeroforge.core.fc.link_numbers import numbers


def decode(raw: bytes) -> dict[str, Any]:
    """Decode a wire-encoded frame.

    Validates that the parsed dict has the required keys, numeric types,
    allowed type string, and dict body. Raises ValueError on any violation.
    """
    d = wire(raw)
    keys = {"version", "seq", "sim_s", "type", "body", "crc32"}
    if set(d.keys()) != keys:
        raise ValueError("wrong keys")
    if not numbers(d["version"], d["seq"], d["sim_s"]):
        raise ValueError("numbers must be True")
    t = d["type"]
    if not isinstance(t, str):
        raise ValueError("type must be str")
    if t not in ("HEARTBEAT", "COMMAND"):
        raise ValueError("type must be HEARTBEAT or COMMAND")
    b = d["body"]
    if not isinstance(b, dict):
        raise ValueError("body must be dict")
    if t == "HEARTBEAT" and b:
        raise ValueError("body must be empty for HEARTBEAT")
    return d

