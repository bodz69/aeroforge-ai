"""One atomic request/reply exchange. A stopped host clock cannot spend charge."""

import json
import math
import time
from collections.abc import Callable
from pathlib import Path

from aeroforge.application.core_admission import Row
from aeroforge.core_runner_v3.recording import publish


def exchange(
    out: Path, request: Row, cancelled: Callable[[], bool], limit: float = 180.0
) -> tuple[Row, float]:
    start = time.monotonic()
    publish(out / "request-1.json", request)
    path = out / "reply-1.json"
    while True:
        if cancelled():
            raise InterruptedError("Cancelled awaiting ground reply")
        elapsed = time.monotonic() - start
        if elapsed >= limit:
            reply = dict(latency_s=180, command="RTL", timeout=True)
            publish(path, reply)
            return reply, elapsed
        try:
            raw = path.read_bytes()
        except FileNotFoundError:
            time.sleep(min(0.05, limit - elapsed))
            continue
        try:
            result = json.loads(raw)
            if isinstance(result, dict):
                return result, elapsed
        except ValueError:
            pass
        return {}, elapsed


def delay_ticks(reply: Row) -> int:
    latency = reply.get("latency_s", -1)
    if type(latency) not in (float, int) or not 0 <= latency <= 180:
        return 72000
    return math.ceil(float(latency) * 400)
