"""Offline K3 examiner. No simulator, flight stack or runner imports."""

import hashlib
import json
from dataclasses import dataclass
from math import dist, hypot, isfinite
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
CORE = ROOT / "contracts/core"
POLICY = ROOT / "policies/failsafe_verifier.v1.json"
type Row = dict[str, Any]
HOME = (0, 0, -8)
ROUTE = ((20, 0, -8), (20, 20, -8), (0, 20, -8))


def contract(name: str) -> Row:
    raw = (CORE / name).read_bytes()
    manifest = json.loads((CORE / "MANIFEST.json").read_bytes())
    require(
        hashlib.sha256(raw).hexdigest() == manifest["files"][name]["sha256"], "contract"
    )
    data: Row = json.loads(raw)
    return data


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


@dataclass(frozen=True)
class Sample:
    t: float
    n: float
    e: float
    h: float
    ground: bool
    armed: bool
    cmd: float
    omega: float  # angular speed in rad/s
    target: list[float]

    @property
    def xy(self) -> tuple[float, float]:
        return self.n, self.e


def _route(samples: list[Sample], radius: float) -> None:
    cursor = 0
    for s in samples:
        if dist((*s.xy, -s.h), ROUTE[cursor]) <= radius:
            cursor += 1
            if cursor == len(ROUTE):
                return
    raise ValueError(f"missing waypoint {cursor + 1}")


def _response(samples: list[Sample], action: str, p: Row) -> None:
    first = samples[0]
    radius = p["arrival_radius_m"]
    final = samples[-1]
    if action in ("WARN", "NONE"):
        require(tuple(first.target) == ROUTE[0], "mission interrupted")
        _route(samples, radius)
    if action in ("RTL", "WARN", "NONE"):
        if action == "RTL":
            require(tuple(first.target) == HOME, "wrong RTL command")
        down = next(i for i, s in enumerate(samples) if s.target[2] >= 0)
        require(
            down > 0 and dist((*samples[down].xy, -samples[down].h), HOME) <= radius,
            "descent before home",
        )
        if action == "RTL":
            require(
                all(tuple(s.target) == HOME for s in samples[:down]), "abandoned RTL"
            )
        require(
            all(hypot(*s.xy) <= radius for s in samples[down:]),
            "left home during landing",
        )
        require(hypot(*final.xy) <= radius, "missed home")
        return

    anchor = first.target[:2]
    require(dist(anchor, first.xy) <= p["anchor_error_m"], "bad capture")
    landing = first
    if action == "HOLD":
        landing = next(s for s in samples if s.target[2] >= 0)
        require(
            abs(landing.t - first.t - p["hold_s"]) <= p["clock_slack_s"],
            "hold duration",
        )
        for s in samples:
            if s.t >= landing.t:
                break
            require(
                s.target == first.target
                and abs(s.h - first.h) <= p["hold_altitude_error_m"]
                and abs(s.h + first.target[2]) <= p["hold_altitude_error_m"],
                "hold drift",
            )
    require(
        all(s.target[2] >= 0 for s in samples if s.t >= landing.t),
        "no local descent command",
    )
    require(
        all(
            dist(s.xy, first.xy) <= p["braking_radius_m"] and s.target[:2] == anchor
            for s in samples
            if s.armed
        ),
        "left local radius",
    )
    check = next(s for s in samples if s.t >= landing.t + p["descent_after_s"] - 1e-8)
    require(
        landing.h - check.h >= p["min_descent_m"] and dist(final.xy, anchor) <= radius,
        "local landing",
    )


def _fault(
    case: Row,
    faults: list[Row],
    events: list[Row],
    samples: list[Sample],
    p: Row,
    afp: Row,
) -> None:
    kind, action = case["kind"], case["action"]
    require(
        kind in ("LINK", "GPS", "BAT", "NAV")
        and action in ("NONE", "WARN", "HOLD", "RTL", "LAND"),
        "configuration",
    )
    require(case["params"]["FS_" + kind + "_ACTION"] == action, "action mismatch")
    delay = afp.get("FS_" + kind + "_DELAY_S", p["nav_delay_s"])
    require(
        case["params"].get("FS_" + kind + "_DELAY_S", p["nav_delay_s"]) == delay,
        "delay mismatch",
    )
    (fault,) = faults
    t = fault["t"]
    require(t == p["inject_s"] and fault["kind"] == kind, "fault log")
    inj = next(s for s in samples if s.t == t)
    before = [s for s in samples if s.t < t][-1]
    require(
        tuple(before.target) == ROUTE[0] and inj.h >= 6 and inj.n > 5 and inj.armed,
        "not navigating",
    )
    if kind == "BAT":
        require(
            fault["capacity"] == p["capacity_fraction"]
            and fault["pct"] <= afp["BAT_LOW_PCT"] < fault["previous_pct"],
            "battery injection",
        )
    elif kind == "LINK":
        require(fault["connected"] is False, "link injection")
    elif kind == "NAV":
        require(
            fault["fix"] is True
            and dist(fault["gps"], inj.xy) > p["innovation_m"]
            and dist(fault["gps"], fault["estimate"]) > p["innovation_m"],
            "innovation",
        )
    else:
        require(
            fault["fix"] is False and fault["end"] == t + p["gps_outage_s"],
            "GPS injection",
        )

    def edge(prefix: str, expected: str) -> float:
        (ev,) = [e for e in events if e["id"].startswith(prefix)]
        require(ev["id"] == prefix + expected, prefix + "mismatch")
        return float(ev["t"])

    start = edge("ACTION_", action)
    trigger = edge("FS_", kind)
    require(
        t + delay - p["clock_slack_s"]
        <= trigger
        <= start
        <= t + delay + p["deadline_slack_s"],
        "response timing",
    )
    if kind in ("GPS", "NAV"):
        expected = t + (p["gps_outage_s"] if kind == "GPS" else 0.1)
        require(
            abs(edge("CLEAR_", kind) - expected) <= p["deadline_slack_s"],
            "clear timing",
        )
    else:
        require(
            not any(e["id"].startswith("CLEAR_") for e in events), "premature clear"
        )
    # A waypoint can be reached while a delay is running. Only accept
    # a forward change of mission target at a truth-confirmed arrival.
    pending = 0
    for s in samples:
        if t <= s.t < start or (s.t == start and action in ("WARN", "NONE")):
            if tuple(s.target) != ROUTE[pending]:
                require(
                    dist((*s.xy, -s.h), ROUTE[pending]) <= p["arrival_radius_m"],
                    "early intervention",
                )
                pending += 1
                require(tuple(s.target) == ROUTE[pending], "unplanned target")
    after = [s for s in samples if s.t >= start]
    require(after[0].t == start, "missing command at action")
    # Score the entire route including waypoints visited before the warning.
    _response(
        [s for s in samples if s.t >= t] if action in ("WARN", "NONE") else after,
        action,
        p,
    )


def _examine(directory: Path) -> None:
    def read(stem: str) -> Any:
        return json.loads((directory / (stem + ".json")).read_bytes())

    p = json.loads(POLICY.read_bytes())
    ids = contract("messages.v1.json")["messages"]
    afp = {x["name"]: x["default"] for x in contract("params.v2.json")["params"]}
    case, events, faults = read("case"), read("events"), read("faults")
    config = afp | {"GF_RADIUS_M": p["radius_m"]}
    if case["kind"] != "ARM":
        config["FS_" + case["kind"] + "_ACTION"] = case["action"]
    require(case["params"] == config, "unplanned parameters")
    samples = [Sample(**row) for row in read("truth")]
    first, last = samples[0], samples[-1]
    require(first.t == 0 and first.ground and last.t <= p["timeout_s"], "flight window")
    require(
        all(
            0 < b.t - a.t <= p["max_sample_gap_s"] for a, b in zip(samples, samples[1:])
        ),
        "sampling gap",
    )
    for s in samples:
        require(
            len(s.target) == 3
            and all(
                isfinite(v) for v in (*s.target, s.n, s.e, s.h, s.t, s.cmd, s.omega)
            ),
            "nonfinite sample",
        )
        require(
            hypot(*s.xy) <= p["radius_m"] and 0 <= s.h <= p["ceiling_m"], "envelope"
        )
        require(
            type(s.armed) is bool
            and type(s.ground) is bool
            and 0 <= s.cmd <= 1
            and s.omega >= 0,
            "actuation",
        )
        require(
            s.armed or (s.ground and s.h == 0 and s.cmd == 0),
            "airborne or powered disarm",
        )
    require(
        case["peak_radius"] <= p["radius_m"] and case["peak_alt"] <= p["ceiling_m"],
        "peak breach",
    )
    require(
        all(e["id"] in ids and 0 <= e["t"] <= last.t for e in events),
        "message or timestamp",
    )
    require(
        last.ground and not last.armed and last.omega <= p["max_final_omega_rad_s"],
        "final state",
    )
    require(all(a["t"] <= b["t"] for a, b in zip(events, events[1:])), "event order")
    names = [e["id"] for e in events]
    if case["kind"] == "ARM":
        deny = case["action"]
        health = dict.fromkeys(("GPS", "IMU", "MAG", "LINK", "BAT", "HOME"), True)
        expected: Row = dict(health, SATS=12, PCT=100)
        if deny != "PASS":
            require(deny in (*health, "MIN_SATS", "MIN_PCT"), "unknown check")
            if deny in health:
                expected[deny] = False
            else:
                key = deny[4:]
                expected[key] = afp["ARM_" + deny] - 1
        require(case["health"] == expected and not faults, "pre-arm fixture")
        if deny != "PASS":
            require(
                names == ["ARM_" + deny]
                and last.t >= 1
                and case["peak_motor"] == 0
                and all(not s.armed and s.cmd == s.omega == 0 for s in samples),
                "denial or spin",
            )
            return
        require(all(i.startswith("MODE_") for i in names), "spurious intervention")
        _response([s for s in samples if s.t >= p["inject_s"]], "NONE", p)
    else:
        _fault(case, faults, events, samples, p, afp)
    require(
        names[:3] == ["MODE_ARMED", "MODE_TAKEOFF", "MODE_MISSION"]
        and "MODE_LAND" in names
        and not any(i.startswith("ARM_") for i in names)
        and names[-1] == "MODE_DISARMED"
        and any(s.omega > 0 and s.h > 6 for s in samples),
        "flight evidence",
    )
    off = next(s for s in samples if not s.armed and s.t > 0)
    require(
        events[-1]["t"] == off.t
        and off.h == 0
        and last.t - off.t >= p["coast_s"] - 1e-8
        and all(not s.armed for s in samples if s.t >= off.t),
        "coast",
    )


def verify(directory: Path) -> Row:
    """Read fresh files and fail closed on malformed or incomplete evidence."""
    try:
        _examine(directory)
    except (
        ValueError,
        TypeError,
        OSError,
        KeyError,
        IndexError,
        StopIteration,
        AttributeError,
        OverflowError,
    ) as exc:
        return {"verdict": "FAIL", "reason": str(exc) or type(exc).__name__}
    return {"verdict": "PASS"}
