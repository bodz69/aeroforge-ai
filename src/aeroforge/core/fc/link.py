from __future__ import annotations

from typing import Any

from aeroforge.core.fc.link_decode import decode
from aeroforge.core.fc.link_gate import Commands


class Link:
    def __init__(self, commands: Commands) -> None:
        self.commands = commands
        self.last_seq: int = -1
        self.heartbeat_s: float | None = None

    def alive(self, now: float) -> bool:
        if self.heartbeat_s is None:
            return False
        return 0 <= now - self.heartbeat_s <= 1

    def receive(self, raw: bytes, now: float, health: dict[str, Any], position: tuple[float, float, float], velocity: tuple[float, float, float] = (0.0, 0.0, 0.0)) -> dict[str, Any] | None:
        try:
            frame = decode(raw)
        except ValueError:
            return {"seq": -1, "result": "LINK_FRAME"}

        if frame["seq"] <= self.last_seq or frame["sim_s"] > now or now - frame["sim_s"] > 1:
            return {"seq": frame["seq"], "result": "LINK_STALE"}

        self.last_seq = frame["seq"]

        if frame["type"] == "HEARTBEAT":
            self.heartbeat_s = frame["sim_s"]
            return None

        copy = {**health, "LINK": self.alive(now)}
        return {"seq": frame["seq"], "result": self.commands.apply(frame["body"], now, copy, position, velocity)}
