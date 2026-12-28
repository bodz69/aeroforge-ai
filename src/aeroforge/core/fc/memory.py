#!/usr/bin/env python3
"""Memory class for flight controller core.

This module provides a `Memory` class to hold per-controller state
using sensor feedback only. All data structures are mutable where intended,
or immutable as specified (quaternion tuple).
"""

from __future__ import annotations
from typing import Any
from aeroforge.core.params import default_params


class Memory:
    """Container for flight controller memory state.

Attributes:
        q: Identity quaternion (1, 0, 0, 0).
        previous: Gyro history (0, 0, 0) as a tuple.
        p: NED position list.
        v: Velocity list.
        vi: Velocity integral list.
        ri: Body rate integral list.
        initialized: Initialization flag, initially False.
        cruise_mps: Cruise speed in m/s (historical K2/K3 caller).
        leg_start: Horizontal planned start point.
        leg_end: Horizontal planned end point.
        drag: Estimated horizontal acceleration caused by air drag in m/s², north then east.
        params: Parameters of the core by name.
    """

    def __init__(self) -> None:
        self.q: tuple[float, float, float, float] = (1.0, 0.0, 0.0, 0.0)
        self.previous: tuple[float, float, float] = (0.0, 0.0, 0.0)
        self.p: list[float] = [0.0, 0.0, 0.0]
        self.v: list[float] = [0.0, 0.0, 0.0]
        self.vi: list[float] = [0.0, 0.0, 0.0]
        self.ri: list[float] = [0.0, 0.0, 0.0]
        self.initialized: bool = False
        self.cruise_mps: float | None = None
        self.leg_start: tuple[float, float] = (0.0, 0.0)
        self.leg_end: tuple[float, float] = (0.0, 0.0)
        self.drag: list[float] = [0.0, 0.0]
        self.params: dict[str, Any] = default_params()
