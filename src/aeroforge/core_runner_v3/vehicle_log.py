"""On-board measurements and the two tables available to flight review."""

import csv
import math
from io import StringIO
from itertools import groupby

from aeroforge.application.core_admission import Row
from aeroforge.core.fc.memory import Memory
from aeroforge.core_runner.flight import Health
from aeroforge.domain.uav import canonical_contract_json as encode


def telemetry(
    state: Memory, health: Health, mode: str, age: float, voltage: float, current: float
) -> Row:
    n, e, d = state.p
    vx, vy, vz = state.v
    return dict(
        north=n,
        east=e,
        rel_alt=-d,
        vx=vx,
        vy=vy,
        vz=vz,
        voltage_v=voltage,
        current_a=current,
        battery=health.pct,
        sats=health.sats,
        fix=health.fix,
        gps=list(health.gps) if health.fix else None,
        link_age_s=age,
        armed=mode != "DISARMED",
        core_mode=mode,
        flight_mode="RETURN_TO_LAUNCH" if mode == "RTL" else mode,
    )


def tables(samples: list[Row], commands: list[tuple[float, Row]]) -> dict[str, bytes]:
    stream = StringIO()
    w = csv.writer(stream, lineterminator="\n")
    w.writerow(
        "t_s north_m east_m alt_m speed_mps battery_pct mode sats gps_error_m link_age_s".split()
    )
    if samples:
        width = max(1, math.ceil(samples[-1]["sim_s"] / 240))
        # Right-closed windows, including t=0 in the first one.
        for _, group in groupby(
            samples, key=lambda r: max(1, math.ceil(r["sim_s"] / width))
        ):
            rows = list(group)
            r = rows[-1]
            errors = [
                math.dist(x["gps"], (x["north"], x["east"]))
                for x in rows
                if x["fix"] and round(x["sim_s"] * 400) % 40 == 0
            ]
            w.writerow(
                [
                    r["sim_s"],
                    r["north"],
                    r["east"],
                    r["rel_alt"],
                    math.hypot(r["vx"], r["vy"]),
                    r["battery"],
                    r["core_mode"],
                    min(x["sats"] for x in rows),
                    max(errors, default=0.0),
                    max(x["link_age_s"] for x in rows),
                ]
            )
    cmd = StringIO()
    writer = csv.writer(cmd, lineterminator="\n")
    writer.writerow(["t_s", "command", "body"])
    for t, body in commands:
        writer.writerow([t, body["command"], encode(body).decode()])
    return {
        "vehicle_log.csv": stream.getvalue().encode(),
        "commands.csv": cmd.getvalue().encode(),
    }
