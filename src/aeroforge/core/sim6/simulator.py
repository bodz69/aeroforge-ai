"""Fixed-step rigid body dynamics. Rotor zero is front-right, positive yaw
reaction. Indices increase clockwise viewed from above. Angles are radians.
"""

import math
from collections.abc import Mapping, Sequence
from random import Random

from aeroforge.core.params import Row, default_params
from aeroforge.core.vehicle import GRAVITY, MOTORS, validate

from .faults import (
    Fault,
    active,
    battery_sag,
    gps_loss,
    motor_fail,
    start,
    wind_gust_step,
)
from .model import ZERO, Pack, Quat, State, Truth, Vec, Wind, rotate
from .sensors import Reading, Sensors


def _unit(q: Sequence[float]) -> Quat:
    length = math.hypot(*q)
    if len(q) != 4 or not length or not math.isfinite(length):
        raise ValueError("Invalid attitude")
    return q[0] / length, q[1] / length, q[2] / length, q[3] / length


def _advance(y: State, k: State, h: float) -> State:
    return tuple(a + h * b for a, b in zip(y, k, strict=True))


class Sim:
    """Commands are normalized speeds. Zero stops a motor. A motor fault
    scales delivered thrust, reaction torque and shaft power at fixed speed.
    Dynamics use faults and wind held at the start of each step. Log events
    preserve exact scheduled times, including events between sample ticks.
    """

    def __init__(
        self,
        vehicle: Row,
        seed: int = 0,
        wind: Wind | Vec = Wind(),
        faults: Sequence[Fault] = (),
        dt: float = 1 / 400,
        *,
        position: Vec = ZERO,
        velocity: Vec = ZERO,
        attitude: Quat = (1.0, 0.0, 0.0, 0.0),
        rates: Vec = ZERO,
        omega: Sequence[float] | None = None,
        soc: float = 1.0,
        v1: float = 0.0,
        bias: Mapping[str, Sequence[float]] | None = None,
        r1: float = 0.01,
        c1: float = 2000.0,
    ):
        validate(vehicle)
        self.n = MOTORS[vehicle["frame"]]
        self.dt = dt
        self.tick = 0
        self.mass: float = vehicle["mass_kg"]
        inertia = vehicle["inertia_kgm2"]
        self.inertia: Vec = inertia["xx"], inertia["yy"], inertia["zz"]
        motor = vehicle["motor"]
        self.tau: float = motor["tau_s"]
        self.kv: float = motor["kv"] * math.tau / 60
        self.cap: float = motor["max_rpm"] * math.tau / 60
        self.spin_min: float = default_params()["MOT_SPIN_MIN"]
        self.kt: float = vehicle["prop"]["k_thrust"]
        self.kq: float = vehicle["prop"]["k_torque"]
        self.power_coeff = self.kq / motor.get("efficiency", 0.8)
        aero = vehicle.get("aero", {})
        self.linear: float = aero.get("cd_lin", 0.0)
        self.quad: float = aero.get("cd_quad", 0.0)
        self.pack = Pack(vehicle["battery"], r1, c1)
        self.wind = wind if isinstance(wind, Wind) else Wind(wind)
        if (
            not all(math.isfinite(x) and x > 0 for x in (dt, r1, c1, self.wind.tau))
            or not 0 <= soc <= 1
            or not 0 <= self.wind.sigma < math.inf
            or not all(
                math.isfinite(x)
                for x in (*position, *velocity, *rates, *self.wind.velocity, v1)
            )
        ):
            raise ValueError("Invalid integration, battery or wind parameters")
        self.rng = Random(f"wind:{seed}")
        self.decay = math.exp(-dt / self.wind.tau)
        self.scale = self.wind.sigma * math.sqrt(1 - self.decay**2)
        self.gust = ZERO
        self.faults = sorted(faults, key=start)
        for f in self.faults:
            if (
                not math.isfinite(start(f))
                or start(f) < 0
                or isinstance(f, motor_fail)
                and not (0 <= f.i < self.n and 0 <= f.efficiency <= 1)
                or isinstance(f, battery_sag)
                and not 0 <= f.extra_R0 < math.inf
                or isinstance(f, gps_loss)
                and not f.t1 > f.t0
            ):
                raise ValueError(f"Invalid fault {f}")
        self._sensors = Sensors(vehicle["sensors"], seed, bias or {}, self.faults)
        length = vehicle["arm_length_m"]
        angles = [(i + 0.5) * math.tau / self.n for i in range(self.n // 2)]
        # Opposite pairs cancel exactly at equal speed.
        self.arms = [(length * math.cos(a), length * math.sin(a)) for a in angles]
        speeds = (0.0,) * self.n if omega is None else tuple(omega)
        if (
            len(speeds) != self.n
            or any(not math.isfinite(w) or w < 0 for w in speeds)
            or position[2] > 0
        ):
            raise ValueError("Invalid initial speeds or below-ground position")
        self.state: State = (
            *position,
            *velocity,
            *_unit(attitude),
            *rates,
            soc,
            v1,
            *speeds,
        )
        self.log: list[Row] = []
        self._environment(0.0)
        self.truth = self._truth(0.0)

    def _environment(self, t: float) -> None:
        self.eff = [1.0] * self.n
        self.extra = 0.0
        wind = [a + b for a, b in zip(self.wind.velocity, self.gust)]
        for f in self.faults:
            if start(f) > t:
                break
            if isinstance(f, motor_fail):
                self.eff[f.i] = f.efficiency
            elif isinstance(f, battery_sag):
                self.extra += f.extra_R0
            elif isinstance(f, wind_gust_step):
                for i, x in enumerate(f.vec):
                    wind[i] += x
        self.air: Vec = wind[0], wind[1], wind[2]

    def _load(self, y: State) -> tuple[list[float], float, float]:
        squared = [e * w * w for e, w in zip(self.eff, y[15:])]
        power = self.power_coeff * sum(s * w for s, w in zip(squared, y[15:]))
        voltage, current = self.pack.load(y[13], y[14], power, self.extra)
        return squared, voltage, current

    def _truth(self, t: float) -> Truth:
        y = self.state
        squared, v, i = self._load(y)
        thrust = self.kt * sum(squared)
        landed = (
            y[2] == 0 and math.hypot(*y[3:6]) < 0.1 and thrust < self.mass * GRAVITY
        )
        return Truth(
            t,
            (y[0], y[1], y[2]),
            (y[3], y[4], y[5]),
            (y[6], y[7], y[8], y[9]),
            (y[10], y[11], y[12]),
            y[15:],
            y[13],
            y[14],
            v,
            i,
            thrust,
            landed,
            v < self.pack.empty,
        )

    def _derivative(self, state: State, cmd: State) -> State:
        # Layout: NED position, velocity, quaternion, body rates, SoC, V1, speeds.
        _, _, _, vn, ve, vd, w, x, y, z, p, q, r, soc, v1, *omega = state
        squared, v, i = self._load(state)
        half = self.n // 2
        tx = ty = 0.0
        for j, (dx, dy) in enumerate(self.arms):
            force = self.kt * (squared[j] - squared[j + half])
            tx -= dy * force
            ty += dx * force
        tz = self.kq * (sum(squared[::2]) - sum(squared[1::2]))
        ix, iy, iz = self.inertia
        att = _unit((w, x, y, z))
        wx, wy, wz = self.air
        forward, right, down = rotate(att, (vn - wx, ve - wy, vd - wz), inverse=True)
        fx, fy, fz = (
            -(self.linear + self.quad * abs(a)) * a / self.mass
            for a in (forward, right, down)
        )
        an, ae, ad = rotate(att, (fx, fy, fz - self.kt * sum(squared) / self.mass))
        limit = min(self.cap, self.kv * v) if soc > 0 else 0.0
        return (
            vn,
            ve,
            vd,
            an,
            ae,
            ad + GRAVITY,
            -0.5 * (x * p + y * q + z * r),
            0.5 * (w * p + y * r - z * q),
            0.5 * (w * q + z * p - x * r),
            0.5 * (w * r + x * q - y * p),
            (tx + (iy - iz) * q * r) / ix,
            (ty + (iz - ix) * r * p) / iy,
            (tz + (ix - iy) * p * q) / iz,
            -i / self.pack.capacity,
            (i - v1 / self.pack.r1) / self.pack.c1,
            *((limit * c - speed) / self.tau for c, speed in zip(cmd, omega)),
        )

    def step(self, cmd: Sequence[float]) -> Truth:
        if len(cmd) != self.n or any(not 0 <= c <= 1 for c in cmd):
            raise ValueError("Expected one normalized command per rotor")
        commands = tuple(max(c, self.spin_min) if c else 0.0 for c in cmd)
        old = self.truth
        y, h = self.state, self.dt
        k1 = self._derivative(y, commands)
        k2 = self._derivative(_advance(y, k1, h / 2), commands)
        k3 = self._derivative(_advance(y, k2, h / 2), commands)
        k4 = self._derivative(_advance(y, k3, h), commands)
        out = [
            a + h * (b + 2 * c + 2 * d + e) / 6
            for a, b, c, d, e in zip(y, k1, k2, k3, k4, strict=True)
        ]
        if out[2] >= 0 and out[5] >= 0:
            out[2:6] = [0.0] * 4
            if y[2] == 0:
                out[:2] = y[:2]
        out[2] = min(0.0, out[2])
        out[6:10] = _unit(out[6:10])
        out[13] = max(0.0, out[13])
        self.state = tuple(out)
        self.tick += 1
        t = self.tick * h
        if self.scale:
            gn, ge, gd = (
                self.decay * a + self.scale * self.rng.gauss(0, 1) for a in self.gust
            )
            self.gust = gn, ge, gd
        self._environment(t)
        self.truth = self._truth(t)
        # Mean specific force includes support and impact impulses.
        force = rotate(
            self.truth.attitude,
            ((out[3] - y[3]) / h, (out[4] - y[4]) / h, (out[5] - y[5]) / h - GRAVITY),
            inverse=True,
        )
        self._sensors.sample(old, self.truth, force)
        self._record(old.t if self.tick > 1 else -1.0)
        return self.truth

    def _record(self, previous: float) -> None:
        s = self.truth
        roll, pitch, yaw = s.euler
        n, e, d = s.position
        vn, ve, vd = s.velocity
        p, q, r = s.rates
        self.log.append(
            dict(
                t=s.t,
                n=n,
                e=e,
                d=d,
                vn=vn,
                ve=ve,
                vd=vd,
                roll=roll,
                pitch=pitch,
                yaw=yaw,
                p=p,
                q=q,
                r=r,
                **{f"omega_{j}": w for j, w in enumerate(s.omega)},
                V=s.voltage,
                I=s.current,
                SoC=s.soc,
                v1=s.v1,
                landed=s.landed,
                depleted=s.depleted,
                active_faults="|".join(
                    str(f) for f in self.faults if active(f, s.t, previous)
                ),
                events="|".join(
                    str(f) for f in self.faults if previous < start(f) <= s.t
                ),
            )
        )

    def sensors(self) -> list[Reading]:
        """Drain timestamped readings in chronological order."""
        result, self._sensors.queue = self._sensors.queue, []
        return result
