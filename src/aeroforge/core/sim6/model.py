"""SI units. Quaternion (w,x,y,z) rotates FRD body vectors into NED."""

import math
from dataclasses import dataclass

from aeroforge.core.params import Row, cell_voltages, ocv_curve

type Vec = tuple[float, float, float]
type Quat = tuple[float, float, float, float]
type State = tuple[float, ...]
ZERO: Vec = (0.0, 0.0, 0.0)


@dataclass(frozen=True)
class Wind:
    velocity: Vec = ZERO
    tau: float = 2.0
    sigma: float = 0.0


@dataclass(frozen=True)
class Truth:
    t: float
    position: Vec
    velocity: Vec
    attitude: Quat
    rates: Vec
    omega: tuple[float, ...]
    soc: float
    v1: float
    voltage: float
    current: float
    thrust: float
    landed: bool
    depleted: bool

    @property
    def euler(self) -> Vec:
        w, x, y, z = self.attitude
        return (
            math.atan2(2 * (w * x + y * z), 1 - 2 * (x * x + y * y)),
            math.asin(max(-1.0, min(1.0, 2 * (w * y - z * x)))),
            math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z)),
        )


def rotate(q: Quat, v: Vec, *, inverse: bool = False) -> Vec:
    w, x, y, z = q
    if inverse:
        w = -w
    a, b, c = v
    i, j, k = 2 * (y * c - z * b), 2 * (z * a - x * c), 2 * (x * b - y * a)
    return (
        a + w * i + y * k - z * j,
        b + w * j + z * i - x * k,
        c + w * k + x * j - y * i,
    )


class Pack:
    """Pack-level Thevenin parameters in ohms and farads."""

    def __init__(self, battery: Row, r1: float, c1: float):
        self.r0: float = battery["r_internal_ohm"]
        self.r1, self.c1 = r1, c1
        self.capacity: float = battery["capacity_mah"] * 3.6
        self.cells: int = battery["cells"]
        chemistry = battery["chemistry"]
        self.empty = self.cells * cell_voltages(chemistry)["empty_v"]
        self.curve = ocv_curve(chemistry)

    def ocv(self, soc: float) -> float:
        x, y = self.curve[0]
        for s, v in self.curve[1:]:
            if soc <= s:
                return self.cells * (y + (v - y) * max(0.0, soc - x) / (s - x))
            x, y = s, v
        return self.cells * y

    def load(
        self, soc: float, v1: float, power: float, extra: float
    ) -> tuple[float, float]:
        # High-voltage root of V² - (OCV - V1)V + R P = 0.
        # Beyond maximum deliverable power limit current at the fold.
        source = self.ocv(soc) - v1
        if source <= 0:
            return 0.0, 0.0
        resistance = self.r0 + extra
        discriminant = source * source - 4 * resistance * power
        if discriminant < 0:
            return source / 2, source / (2 * resistance)
        voltage = (source + math.sqrt(discriminant)) / 2
        return voltage, power / voltage
