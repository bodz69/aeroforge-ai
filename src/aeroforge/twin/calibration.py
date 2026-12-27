"""Paired, zero-wind kinematics study for takeoff_navigate_rth_land.v1.

Only submit writes to the control plane. Timing errors are twin minus measured,
as a percentage of measured time. No battery estimate enters the comparison.
"""

import argparse
import csv
import json
import math
from collections.abc import Iterator
from contextlib import closing, contextmanager, nullcontext
from io import StringIO
from itertools import pairwise
from pathlib import Path
from random import Random
from statistics import fmean, median

from aeroforge.application.control_plane import ControlPlane
from aeroforge.application.tasks import TaskNotFound, TaskService
from aeroforge.application.uav_admission import admit
from aeroforge.application.uav_goal_guard import check_goal
from aeroforge.application.legacy_contract import _contract
from aeroforge.domain.task import ALLOWED_TRANSITIONS, TaskState
from aeroforge.infrastructure.artifacts.cas import FileSystemCAS
from aeroforge.infrastructure.db import connect
from aeroforge.infrastructure.db.tasks import SqliteTaskRepository
from aeroforge.research.taskbank import Row
from aeroforge.skills.geometry import Point, closed_path, distance
from aeroforge.skills.telemetry import telemetry_csv_from_flight
from aeroforge.twin import model, sim

# Fixed hypotheses, informed by tests/fixtures/uav/smoke-002, not PX4 settings.
TAKEOFF_MPS = 1.0
RTL_ALT_M = 30.0
RTL_CLIMB_MPS = 3.0
RTL_SPEED_MPS = 5.0
_ZERO_WIND = {"north_mps": 0, "east_mps": 0}
_BOOTSTRAPS = 2000


def _path(case: Row) -> list[Point]:
    if case.get("wind", _ZERO_WIND) != _ZERO_WIND:
        raise ValueError("Calibration requires zero wind")
    path = closed_path(case["inputs"])
    if not 3 <= len(path) <= 6 or any(a == b for a, b in pairwise(path)):
        raise ValueError("Expected 1–4 nonzero legs plus a nonzero automatic return")
    return path


def _validate(case: Row) -> None:
    admit(_contract("calibration", case["inputs"]))
    _path(case)


def build_cases(seed: int, n: int) -> list[Row]:
    """Cycle through four templates, varying scale, orientation, height and speed."""
    if n < 1:
        raise ValueError("Expected a positive case count")
    rng = Random(seed)
    cases = []
    for i in range(n):
        a, b = rng.randint(20, 36), rng.randint(18, 38)
        shape, offsets = (
            ("straight", [(3 * a, 0)]),
            ("L", [(2 * a, 0), (2 * a, b)]),
            ("zigzag", [(a, b), (2 * a, -b), (3 * a, b)]),
            ("detour", [(a, 0), (a, b), (2 * a, b), (3 * a, 0)]),
        )[i % 4]
        forward = rng.choice((1, -1, 1j, -1j))
        side = forward * rng.choice((1j, -1j))
        points = [x * forward + y * side for x, y in offsets]
        mission = {
            "takeoff_alt_m": rng.randint(6, 18), "cruise_speed_mps": rng.randint(4, 10),
            "home_tolerance_m": 2,
            "waypoints": [{"north_m": int(p.real), "east_m": int(p.imag)} for p in points],
        }
        case = {"case_id": f"cal-{seed}-{i:06d}", "shape": shape, "wind": _ZERO_WIND.copy(), "inputs": mission}
        _validate(case)
        cases.append(case)
    return cases


def _flight(start: Point, altitude: float, speed: float, targets: list[Row]) -> Iterator[Row]:
    # Zero draw disables depletion. Only position, time and mode leave this adapter.
    uav = {"north_m": start[0], "east_m": start[1], "alt_m": altitude, "cruise_airspeed_mps": speed,
           "mass_kg": 1, "payload_kg": 0, "power_w": 0, "battery_wh": 1, "soc_pct": 100}
    log = sim.simulate(targets, {"uav": uav, "wind": _ZERO_WIND})
    for row in csv.DictReader(StringIO(log)):
        yield {k: float(row[k]) for k in ("t_s", "north_m", "east_m", "alt_m")} | {"mode": row["mode"]}


def twin_prediction(case: Row) -> Row:
    """Splice vertical climbs into two airborne sim runs. Only the return run lands."""
    path = _path(case)
    mission = case["inputs"]
    waypoints, alt = mission["waypoints"], mission["takeoff_alt_m"]
    track: list[Row] = []
    arrivals: list[float] = []

    def climb(point: Point, start: float, low: float, high: float, speed: float, mode: str) -> float:
        duration = (high - low) / speed
        # The next simulator run owns the top-of-climb sample.
        for i in range(math.ceil(duration / sim.DT)):
            t = i * sim.DT
            track.append({"t_s": start + t, "north_m": point[0], "east_m": point[1],
                          "alt_m": low + speed * t, "mode": mode})
        return start + duration

    takeoff = climb((0, 0), 0, 0, alt, TAKEOFF_MPS, "TAKEOFF")
    for p in _flight((0, 0), alt, mission["cruise_speed_mps"], waypoints):
        p["t_s"] += takeoff
        if model.point(p) == path[len(arrivals) + 1]:
            arrivals.append(p["t_s"])
        if p["mode"] == "LAND":
            break
        track.append(p)

    rtl = climb(path[-2], arrivals[-1], alt, RTL_ALT_M, RTL_CLIMB_MPS, "RTL_CLIMB")
    home = [{"north_m": 0, "east_m": 0}]
    for p in _flight(path[-2], RTL_ALT_M, RTL_SPEED_MPS, home):
        p["t_s"] += rtl
        if p["mode"] == "CRUISE":
            p["mode"] = "RTL"
        track.append(p)
    return {"takeoff_s": takeoff, "waypoint_arrivals_s": arrivals, "rtl_start_s": rtl,
            "home_arrival_s": next(p["t_s"] for p in track if p["mode"] == "LAND"),
            "total_s": track[-1]["t_s"], "track": track}


def _samples(data: str) -> list[Row]:
    rows: list[Row] = []
    try:
        for raw in csv.DictReader(StringIO(data), strict=True):
            p = {k: float(raw[k]) for k in ("t_s", "north_m", "east_m", "alt_m")}
            if not all(map(math.isfinite, p.values())) or (rows and p["t_s"] <= rows[-1]["t_s"]):
                raise ValueError("Expected finite positions and strictly increasing time")
            rows.append({**p, "mode": raw["mode"]})
    except (KeyError, TypeError, csv.Error) as exc:
        raise ValueError("Malformed flight telemetry CSV") from exc
    if not rows:
        raise ValueError("Empty flight telemetry")
    # Local NED origin need not coincide with the launch site.
    n, e = model.point(rows[0])
    for row in rows:
        row["north_m"] -= n
        row["east_m"] -= e
    return rows


def _timing(twin: float, px4: float) -> Row:
    return {"twin_s": twin, "px4_s": px4, "error_s": twin - px4, "error_pct": 100 * (twin - px4) / px4}


def compare(case: Row, px4_telemetry_csv: str) -> Row:
    """Estimate ordered arrivals from the common 1 Hz CSV, without using twin times."""
    mission = case["inputs"]
    path, alt = _path(case), mission["takeoff_alt_m"]
    rows = _samples(px4_telemetry_csv)

    def first(mode: str, start: int) -> int:
        for i in range(start, len(rows)):
            if rows[i]["mode"] == mode:
                return i
        raise ValueError(f"Missing {mode} phase")

    launch = first("TAKEOFF", 0)
    rtl = first("RTL", launch + 1)
    landed = first("LANDED", rtl + 1)
    top = next((i for i in range(launch, rtl) if rows[i]["alt_m"] >= alt - .5), None)
    if top is None:
        raise ValueError("Takeoff altitude never reached")

    # Include the first RTL sample: downsampling can lose the final goto sample.
    # 3-D distance keeps the subsequent vertical climb out of the last approach.
    arrivals: list[int] = []
    previous = top
    for target in path[1:-1]:
        def miss(i: int) -> float:
            return math.hypot(math.dist(model.point(rows[i]), target), rows[i]["alt_m"] - alt)

        # Allow half a sample period of travel outside the runner's acceptance sphere.
        index = min(range(previous + 1, rtl + 1), key=miss, default=None)
        if index is None or miss(index) > 1.5 + mission["cruise_speed_mps"] / 2:
            raise ValueError(f"Cannot locate waypoint {len(arrivals) + 1} in the 1 Hz track")
        arrivals.append(index)
        previous = index

    # LAND can begin before the vehicle is horizontally over home.
    home = next((i for i in range(max(rtl, previous + 1), landed + 1)
                 if math.hypot(*model.point(rows[i])) <= mission["home_tolerance_m"]), None)
    if home is None:
        raise ValueError("Return never reached home")
    peak = max(p["alt_m"] for p in rows[previous:home + 1])
    departure = next(i for i in range(previous, home + 1) if rows[i]["alt_m"] >= peak - .5)
    if departure >= home:
        raise ValueError("Cannot resolve horizontal return")

    pred = twin_prediction(case)
    legs = []
    errors: list[float] = []
    starts = [top, *arrivals[:-1], departure]
    ends = [*arrivals, home]
    predicted_starts = [pred["takeoff_s"], *pred["waypoint_arrivals_s"][:-1], pred["rtl_start_s"]]
    predicted_ends = [*pred["waypoint_arrivals_s"], pred["home_arrival_s"]]
    origin = rows[launch]["t_s"]
    for j, ((a, b), start, end, t0, t1) in enumerate(
        zip(pairwise(path), starts, ends, predicted_starts, predicted_ends, strict=True)
    ):
        # Count a corner sample once. At 1 Hz it may already be on the next segment.
        if j and start == ends[j - 1]:
            errors[-1] = min(errors[-1], distance(a, b, rows[start]))
            start_sample = start + 1
        else:
            start_sample = start
        errors.extend(distance(a, b, p) for p in rows[start_sample:end + 1])
        legs.append({
            "target": "RTL" if end == home else f"waypoint_{j + 1}",
            **_timing(t1 - t0, rows[end]["t_s"] - rows[start]["t_s"]),
            "twin_arrival_s": t1, "px4_arrival_s": rows[end]["t_s"] - origin,
            "reach_error_m": math.dist(model.point(rows[end]), b),
        })
    return {
        "case_id": case["case_id"], "legs": legs, "total": _timing(pred["total_s"], rows[landed]["t_s"] - origin),
        "cross_track_rms_m": math.sqrt(fmean(x * x for x in errors)), "cross_track_max_m": max(errors),
        "waypoint_reach_error_m": [leg["reach_error_m"] for leg in legs[:-1]], "px4_rtl_peak_m": peak,
    }


def _percentile(ordered: list[float], p: float) -> float:
    offset = p * (len(ordered) - 1)
    low = int(offset)
    return ordered[low] + (offset - low) * (ordered[math.ceil(offset)] - ordered[low])


def _summary(groups: list[list[float]]) -> Row:
    """Resample whole missions, preserving dependence among legs of a flight."""
    def stats(sample: list[list[float]]) -> dict[str, float]:
        values = sorted(x for group in sample for x in group)
        return {"mean": fmean(values), "median": median(values), "p95": _percentile(values, .95)}

    rng = Random(0)
    draws = [stats(rng.choices(groups, k=len(groups))) for _ in range(_BOOTSTRAPS)]
    result = {}
    for key, value in stats(groups).items():
        ordered = sorted(draw[key] for draw in draws)
        result[key] = {"value": value, "ci95": [_percentile(ordered, p) for p in (.025, .975)]}
    return result


def _correction(results: list[Row]) -> Row | None:
    if len(results) < 2:
        return None
    cases = results.copy()
    Random(0).shuffle(cases)
    cut = len(cases) // 2
    train, test = cases[:cut], cases[cut:]
    # A single robust start/stop lag per goto. RTL uses a different controller.
    lag = max(0., median(-leg["error_s"] for c in train for leg in c["legs"][:-1]))
    held_out = [leg for c in test for leg in c["legs"][:-1]]

    def evaluate(delay: float) -> Row:
        return {
            "mae_s": fmean(abs(leg["error_s"] + delay) for leg in held_out),
            "mape_pct": fmean(100 * abs(leg["error_s"] + delay) / leg["px4_s"] for leg in held_out),
        }

    return {"add_seconds_per_outbound_leg": lag, "train_ids": [c["case_id"] for c in train],
            "evaluation_ids": [c["case_id"] for c in test],
            "evaluation_baseline": evaluate(0), "evaluation_corrected": evaluate(lag)}


def report(results: list[Row]) -> Row:
    if not results:
        raise ValueError("No comparable flights")
    if len({c["case_id"] for c in results}) != len(results):
        raise ValueError("Repeated calibration case")
    results = sorted(results, key=lambda c: c["case_id"])
    groups = [[leg["error_pct"] for leg in c["legs"]] for c in results]
    return {
        "battery_calibrated": False, "time_error_pct": "100 * (twin - PX4) / PX4",
        "n_cases": len(results), "n_legs": sum(map(len, groups)),
        "assumptions": {"wind": _ZERO_WIND.copy(), "takeoff_mps": TAKEOFF_MPS,
                        "rtl_alt_m": RTL_ALT_M, "rtl_climb_mps": RTL_CLIMB_MPS, "rtl_speed_mps": RTL_SPEED_MPS,
                        "descent_mps": 1, "instantaneous_speed_changes": True},
        "bootstrap": {"unit": "case", "seed": 0, "replicates": _BOOTSTRAPS},
        "aggregates": {
            "leg_time_error_pct": _summary(groups),
            "leg_time_absolute_error_pct": _summary([[abs(x) for x in group] for group in groups]),
            "cross_track_rms_m": _summary([[c["cross_track_rms_m"]] for c in results]),
        },
        "correction": _correction(results), "cases": results,
    }


@contextmanager
def _control(data_dir: Path) -> Iterator[ControlPlane]:
    database = data_dir / "state.sqlite3"
    if not database.exists():
        database = data_dir / "uav.sqlite3"
    if not database.is_file():
        raise ValueError(f"No server database in {data_dir}")
    with closing(connect(database)) as db:
        yield ControlPlane(db, TaskService(SqliteTaskRepository(db)), FileSystemCAS(data_dir))


def submit(control: ControlPlane, case: Row, profile: str = "coder_primary") -> str:
    """Use the same experiment command as plan+fly. The worker still plans and admits."""
    _validate(case)
    goal = ("Simulate takeoff, visit these exact offsets from home in order, then automatic RTL and landing. "
            "Use these exact mission inputs: " + json.dumps(case["inputs"], sort_keys=True))
    guard = check_goal(goal)
    if not guard.ok:
        raise ValueError(guard.detail)
    return control.enqueue_experiment(goal, profile, "twin-calibration")


def historical(control: ControlPlane) -> tuple[list[Row], list[Row]]:
    """Cases from completed, verified PX4 flights, using each admitted contract as the planned route."""
    cases, flights = [], []
    for item in control.experiments():
        if item["state"] != "COMPLETED":
            continue
        task_id = str(item["task_id"])
        info = control.experiment(task_id)
        contract = info.get("contract")
        if info.get("verdict") != "PASS" or not isinstance(contract, dict) or "inputs" not in contract:
            continue
        case = {"case_id": task_id, "shape": "historical", "wind": _ZERO_WIND.copy(), "inputs": contract["inputs"]}
        try:
            _validate(case)
        except (ValueError, KeyError):
            continue  # Outside the calibration envelope, e.g. a single zero-length leg.
        cases.append(case)
        flights.append({"case_id": task_id, "flight_task_id": task_id})
    return cases, flights


def _read(path: Path) -> dict[str, Row]:
    indexed = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        key = row["case_id"]
        if not isinstance(key, str) or not key or key in indexed:
            raise ValueError(f"Invalid or duplicate case_id {key!r} in {path}")
        indexed[key] = row
    if not indexed:
        raise ValueError(f"Empty manifest {path}")
    return indexed


def _compare_files(cases: dict[str, Row], path: Path, data_dir: Path | None) -> Row:
    flights = _read(path)
    if cases.keys() != flights.keys():
        raise ValueError(f"Unmatched case IDs: {sorted(cases.keys() ^ flights.keys())}")
    results, excluded = [], []
    with _control(data_dir) if data_dir else nullcontext() as control:
        for key, case in cases.items():
            flight = flights[key]
            if ("flight_task_id" in flight) == ("telemetry_csv" in flight):
                raise ValueError(f"{key}: expected exactly one of flight_task_id or telemetry_csv")
            if "flight_task_id" in flight:
                if control is None:
                    raise ValueError("Flight task IDs require --data-dir")
                task_id = flight["flight_task_id"]
                info = control.experiment(task_id)
                if ALLOWED_TRANSITIONS[TaskState(str(info["state"]))]:
                    raise ValueError(f"{key}: task {task_id} still {info['state']}")
                contract = info["contract"]
                if info["verdict"] != "PASS" or info["state"] != "COMPLETED":
                    excluded.append({**flight, "reason": info["verdict"] or info["admission"] or info["state"]})
                    continue
                if not isinstance(contract, dict) or contract.get("inputs") != case["inputs"]:
                    excluded.append({**flight, "reason": "admitted inputs differ from case"})
                    continue
                data = telemetry_csv_from_flight(control.db, control.cas, task_id)
            else:
                data = (path.parent / flight["telemetry_csv"]).read_text(encoding="utf-8")
            try:
                results.append({**case, **flight, **compare(case, data)})
            except ValueError as exc:
                if "flight_task_id" not in flight:
                    raise ValueError(f"{key}: {exc}") from exc
                # Recorded server flights may predate the current telemetry; list them instead of aborting the study.
                excluded.append({**flight, "reason": f"telemetry not comparable: {exc}"})
    if not results:
        raise ValueError(f"No comparable flights: {excluded}")
    return {**report(results), "excluded": excluded}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    plan = commands.add_parser("plan")
    plan.add_argument("--seed", type=int, required=True)
    plan.add_argument("--n", type=int, required=True)
    enqueue = commands.add_parser("submit")
    enqueue.add_argument("--profile", default="coder_primary")
    past = commands.add_parser("historical")
    past.add_argument("--data-dir", type=Path, required=True)
    past.add_argument("--cases-out", type=Path, required=True)
    past.add_argument("--flights-out", type=Path, required=True)
    compare_cmd = commands.add_parser("compare")
    compare_cmd.add_argument("--flights", type=Path, required=True)
    for command in (plan, enqueue, compare_cmd):
        command.add_argument("--out", type=Path, required=True)
        if command is not plan:
            command.add_argument("--cases", type=Path, required=True)
            command.add_argument("--data-dir", type=Path, required=command is enqueue)
    args = parser.parse_args(argv)
    try:
        if args.command == "plan":
            rows = build_cases(args.seed, args.n)
            args.out.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
            return
        if args.command == "historical":
            with _control(args.data_dir) as control:
                found, flights = historical(control)
            if not found:
                raise ValueError("No completed PASS flights inside the calibration envelope")
            for path, rows in ((args.cases_out, found), (args.flights_out, flights)):
                path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
            print(json.dumps({"cases": len(found)}))
            return
        cases = _read(args.cases)
        for case in cases.values():
            _validate(case)
        if args.command == "submit":
            # Never overwrite an earlier mapping. Preserve each ID even if later submissions fail.
            with _control(args.data_dir) as control, args.out.open("x", encoding="utf-8") as output:
                for key, case in cases.items():
                    task_id = submit(control, case, args.profile)
                    print(json.dumps({"case_id": key, "flight_task_id": task_id}), file=output, flush=True)
        else:
            study = _compare_files(cases, args.flights, args.data_dir)
            args.out.write_text(json.dumps(study, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    except (ValueError, OSError, KeyError, TaskNotFound) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
