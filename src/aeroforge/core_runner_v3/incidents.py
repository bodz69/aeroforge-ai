"""Simulator-only incident scheduling along the active finite route segment."""

import math
from itertools import accumulate, pairwise
from random import Random

from aeroforge.application.core_admission import Row
from aeroforge.core.fc.reading import Reading
from aeroforge.skills.geometry import Point, closed_path


class Incident:
    def __init__(self, inputs: Row, choice: Row | None, zones: list[Row]):
        self.route = closed_path(inputs)
        self.lengths = list(
            accumulate((math.dist(a, b) for a, b in pairwise(self.route)), initial=0.0)
        )
        self.record: Row = {}
        self.kind = choice["kind"] if choice else None
        self.seed = choice["seed"] if choice else 0
        self.rng = Random(self.seed)
        self.fraction = self.rng.uniform(0.25, 0.60)
        self.connected = True
        self.glitched = False

    def trigger(self, t: float, xy: Point, index: int) -> bool:
        if not self.kind or self.record or not self.lengths[-1]:
            return False
        a, b = self.route[index : index + 2]
        size = math.dist(a, b)
        along = (
            sum((x - u) * (v - u) for x, u, v in zip(xy, a, b)) / size if size else 0.0
        )
        progress = self.lengths[index] + max(0.0, min(size, along))
        if progress < self.fraction * self.lengths[-1]:
            return False
        self.record = dict(
            kind=self.kind, seed=self.seed, fraction=self.fraction, second=t
        )
        if self.kind == "GPS_GLITCH":
            angle = self.rng.random() * math.tau
            self.record["offset_m"] = [30 * math.cos(angle), 30 * math.sin(angle)]
        elif self.kind == "GPS_LOSS":
            self.record["end_s"] = t + 5
        elif self.kind == "LINK_LOSS":
            self.connected = False
        elif self.kind == "NEW_ZONE":
            raise ValueError("Airspace change requires a ground mailbox")
        return True

    def reading(self, r: Reading) -> Reading:
        if r.kind != "gps" or not self.record:
            return r
        if self.kind == "GPS_LOSS" and r.t < self.record["end_s"] - 1e-9:
            return Reading(r.t, "gps", r.values, 0, False)
        if self.kind == "GPS_GLITCH" and not self.glitched:
            self.glitched = True
            n, e = self.record["offset_m"]
            self.record.update(fix_s=r.t, original=list(r.values[:2]))
            return Reading(
                r.t,
                "gps",
                (r.values[0] + n, r.values[1] + e, *r.values[2:]),
                r.sats,
                r.fix,
            )
        return r
