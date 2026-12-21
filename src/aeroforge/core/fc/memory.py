#!/usr/bin/env python3
"""Memory class for flight controller core.

This module provides a `Memory` class to hold per-controller state
using sensor feedback only. All data structures are mutable where intended,
or immutable as specified (quaternion tuple).
"""

from __future__ import annotations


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
    """

    def __init__(self) -> None:
        self.q: tuple[float, float, float, float] = (1.0, 0.0, 0.0, 0.0)
        self.previous: tuple[float, float, float] = (0.0, 0.0, 0.0)
        self.p: list[float] = [0.0, 0.0, 0.0]
        self.v: list[float] = [0.0, 0.0, 0.0]
        self.vi: list[float] = [0.0, 0.0, 0.0]
        self.ri: list[float] = [0.0, 0.0, 0.0]
        self.initialized: bool = False
