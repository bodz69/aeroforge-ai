"""Step faults persist from t onward. GPS glitches affect one GPS sample."""

from dataclasses import dataclass

from .model import Vec


@dataclass(frozen=True)
class motor_fail:
    i: int
    t: float
    efficiency: float = 0.0


@dataclass(frozen=True)
class gps_loss:
    t0: float
    t1: float


@dataclass(frozen=True)
class gps_glitch:
    t: float
    offset_m: Vec


@dataclass(frozen=True)
class mag_bias:
    t: float
    vec: Vec


@dataclass(frozen=True)
class baro_drift:
    t: float
    rate: float


@dataclass(frozen=True)
class battery_sag:
    t: float
    extra_R0: float


@dataclass(frozen=True)
class wind_gust_step:
    t: float
    vec: Vec


type Fault = (
    motor_fail
    | gps_loss
    | gps_glitch
    | mag_bias
    | baro_drift
    | battery_sag
    | wind_gust_step
)


def start(f: Fault) -> float:
    return f.t0 if isinstance(f, gps_loss) else f.t


def active(f: Fault, t: float, previous: float) -> bool:
    if isinstance(f, gps_loss):
        return f.t0 <= t < f.t1
    if isinstance(f, gps_glitch):
        return previous < f.t <= t
    return f.t <= t
