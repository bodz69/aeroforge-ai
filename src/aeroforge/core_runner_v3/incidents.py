"""Simulator-only incident scheduling along the active finite route segment."""

import math
from itertools import accumulate, pairwise
from random import Random

from aeroforge.application.core_admission import Row
from aeroforge.core.fc.reading import Reading
from aeroforge.skills.geometry import Point, closed_path, distance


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

        self.zone = self.place(inputs, zones) if self.kind == "NEW_ZONE" else None

    def place(self, inputs: Row, zones: list[Row]) -> Row:
        if len(zones) >= 8:
            raise ValueError("No zone slot available")
        lead = 46 + 3 * inputs["cruise_speed_mps"]
        for attempt in range(256):
            if attempt:
                self.seed += 1000
                self.fraction = Random(self.seed).uniform(0.25, 0.60)
            d = self.fraction * self.lengths[-1]
            i = next(
                (j for j, x in enumerate(self.lengths[1:]) if x > d), len(self.route)
            )
            if i >= len(self.route) - 2 or self.lengths[i + 1] - d < 1:
                continue
            here = self.interpolate(
                i, (d - self.lengths[i]) / (self.lengths[i + 1] - self.lengths[i])
            )
            for j in range(i, len(self.route) - 1):
                for part in (
                    [16]
                    if self.seed % 2
                    else sorted(range(1, 16), key=lambda k: abs(8 - k))
                ):
                    if (
                        self.lengths[j]
                        + part / 16 * (self.lengths[j + 1] - self.lengths[j])
                        < d + lead
                    ):
                        continue
                    centre = (
                        self.route[j + 1]
                        if part == 16
                        else self.interpolate(j, part / 16)
                    )
                    if math.hypot(*centre) < 25 or math.dist(here, centre) < lead:
                        continue
                    zone = dict(north_m=centre[0], east_m=centre[1], radius_m=12)
                    paths = (
                        [here, *via, (0.0, 0.0)]
                        for via in (
                            [],
                            self.route[1 : i + 1][::-1],
                            self.route[i + 1 : -1],
                        )
                    )
                    if any(
                        all(
                            distance(a, b, z) >= z["radius_m"] + 2
                            for a, b in pairwise(path)
                            for z in [*zones, zone]
                        )
                        for path in paths
                    ):
                        return zone
        raise ValueError("No eligible NEW_ZONE after 256 seeds")

    def interpolate(self, i: int, f: float) -> Point:
        a, b = self.route[i : i + 2]
        return a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1])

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
            self.record["zone"] = self.zone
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
