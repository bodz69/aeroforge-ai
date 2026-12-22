from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Reading:
    """A frozen record of sensor readings."""
    t: float
    kind: str
    values: tuple[float, ...]
    sats: int | None = None
    fix: bool | None = None
