"""Independent sample clocks. GPS values are NED metres then m/s, baro is up."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from random import Random

from aeroforge.core.params import Row

from .faults import Fault, active, baro_drift, gps_glitch, gps_loss, mag_bias
from .model import Truth, Vec, rotate

FIELD_UT: Vec = (21.0, 0.0, 43.0)


@dataclass(frozen=True)
class Reading:
    t: float
    kind: str
    values: tuple[float, ...]
    sats: int | None = None
    fix: bool | None = None


class Sensors:
    def __init__(
        self,
        spec: Row,
        seed: int,
        bias: Mapping[str, Sequence[float]],
        faults: Sequence[Fault],
    ):
        self.rng = Random(seed)
        self.faults = faults
        self.queue: list[Reading] = []
        self.rates: dict[str, float] = {
            k: spec[k + "_hz"] for k in ("imu", "gps", "baro", "mag")
        }
        self.count = dict.fromkeys(self.rates, 0)
        noise = spec["noise"]
        # AVS specifies position noise only for GPS.
        self.sd: dict[str, tuple[float, ...]] = {
            "accel": (noise["accel_mps2"],) * 3,
            "gyro": (noise["gyro_radps"],) * 3,
            "gps": (noise["gps_m"],) * 3 + (0.0,) * 3,
            "baro": (noise["baro_m"],),
            "mag": (noise["mag_ut"],) * 3,
        }
        self.bias = {
            k: tuple(bias.get(k, (0.0,) * len(sd))) for k, sd in self.sd.items()
        }
        if bias.keys() - self.sd.keys() or any(
            len(self.bias[k]) != len(sd) for k, sd in self.sd.items()
        ):
            raise ValueError("Invalid sensor bias name or dimension")

    def emit(
        self, t: float, kind: str, values: Sequence[float], fix: bool | None = None
    ) -> None:
        measured = tuple(
            x + b + self.rng.gauss(0, s)
            for x, b, s in zip(values, self.bias[kind], self.sd[kind], strict=True)
        )
        self.queue.append(
            Reading(t, kind, measured, None if fix is None else (12 if fix else 0), fix)
        )

    def sample(self, old: Truth, new: Truth, force: Vec) -> None:
        # Interpolate kinematics for clocks that do not divide the integration rate.
        first = len(self.queue)
        for kind, hz in self.rates.items():
            while (t := (self.count[kind] + 1) / hz) <= new.t + 1e-12:
                previous = self.count[kind] / hz if self.count[kind] else -1.0
                self.count[kind] += 1
                u = (t - old.t) / (new.t - old.t)

                def interpolate(
                    a: Sequence[float], b: Sequence[float]
                ) -> tuple[float, ...]:
                    return tuple(x + u * (y - x) for x, y in zip(a, b))

                if kind == "imu":
                    self.emit(t, "accel", force)
                    self.emit(t, "gyro", interpolate(old.rates, new.rates))
                    continue
                if kind == "gps":
                    gps = list(
                        interpolate(
                            old.position + old.velocity, new.position + new.velocity
                        )
                    )
                    fix = True
                    for f in self.faults:
                        if active(f, t, previous):
                            if isinstance(f, gps_loss):
                                fix = False
                            elif isinstance(f, gps_glitch):
                                for i, x in enumerate(f.offset_m):
                                    gps[i] += x
                    self.emit(t, kind, gps, fix)
                elif kind == "baro":
                    drift = sum(
                        f.rate * max(0.0, t - f.t)
                        for f in self.faults
                        if isinstance(f, baro_drift)
                    )
                    self.emit(
                        t, kind, (drift - interpolate(old.position, new.position)[2],)
                    )
                else:
                    field = list(
                        interpolate(
                            rotate(old.attitude, FIELD_UT, inverse=True),
                            rotate(new.attitude, FIELD_UT, inverse=True),
                        )
                    )
                    for f in self.faults:
                        if isinstance(f, mag_bias) and t >= f.t:
                            for i, x in enumerate(f.vec):
                                field[i] += x
                    self.emit(t, kind, field)
        if len(self.queue) > first + 1:
            self.queue[first:] = sorted(self.queue[first:], key=lambda r: r.t)
