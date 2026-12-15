import csv
from io import StringIO
from itertools import pairwise

import pytest

from aeroforge.twin import model, sim
from aeroforge.twin.verify import verify


@pytest.fixture
def inputs():
    return {
        "uav": {"north_m": 0, "east_m": 0, "alt_m": 8.3, "battery_wh": 60, "soc_pct": 80,
                "reserve_pct": 20, "mass_kg": 4, "payload_kg": 1, "power_w": 240, "cruise_airspeed_mps": 10},
        "wind": {"north_mps": -2, "east_mps": 0},
        "stations": [{"north_m": 51, "east_m": 17, "id": "A", "available": True},
                     {"north_m": 12, "east_m": 6, "id": "B", "available": True}],
        "zones": [],
    }


ROUTE = [{"north_m": 51, "east_m": 0}, {"north_m": 51, "east_m": 17}]


def test_energy_and_clipped_steps(inputs):
    log = sim.simulate(ROUTE, inputs)
    assert log.splitlines()[0] == "t_s,north_m,east_m,alt_m,soc_wh,soc_pct,mode,ground_speed_mps"
    rows = list(csv.DictReader(StringIO(log)))
    assert {r["mode"] for r in rows} == {"CRUISE", "LAND", "LANDED"}
    assert all(0 < float(b["t_s"]) - float(a["t_s"]) <= .5 for a, b in pairwise(rows))
    assert all(0 <= float(r["north_m"]) <= 51 and 0 <= float(r["east_m"]) <= 17 for r in rows)
    assert any(float(r["t_s"]) == 51 / 8 and float(r["north_m"]) == 51 for r in rows)
    assert float(rows[-1]["alt_m"]) == 0
    used = float(rows[0]["soc_wh"]) - float(rows[-1]["soc_wh"])
    assert used == pytest.approx(model.route_energy(ROUTE, inputs), rel=.005)
    assert verify(log, inputs, "A")["verdict"] == "PASS"


def test_csv_only_checks(inputs):
    log = sim.simulate(ROUTE, inputs)
    lines = log.splitlines()
    gap = "\n".join([lines[0], lines[1], *lines[4:]])
    zone = {"north_m": 24, "east_m": 0, "radius_m": 5}
    for data, text, target, name in (
        (inputs, gap, "A", "time"),
        (inputs, log, "B", "landed"),
        (inputs, log, "missing", "available"),
        ({**inputs, "zones": [zone]}, log, "A", "zones"),
        ({**inputs, "uav": {**inputs["uav"], "reserve_pct": 79}}, log, "A", "reserve"),
        (inputs, log.replace("CRUISE", "DEPLETED", 1), "A", "no_depletion"),
        (inputs, log.replace("0.0,", "nan,", 1), "A", "telemetry"),
    ):
        result = verify(text, data, target)
        assert result["verdict"] == "FAIL"
        assert name in {c["name"] for c in result["checks"] if not c["ok"]}
    inputs["stations"][0]["available"] = False
    assert verify(log, inputs, "A")["verdict"] == "FAIL"


def test_depletion_and_robustness(inputs):
    disturbed = sim.simulate(ROUTE, inputs, sim.Disturbance(42, 1, .05))
    assert disturbed == sim.simulate(ROUTE, inputs, sim.Disturbance(42))
    assert disturbed != sim.simulate(ROUTE, inputs, sim.Disturbance(43))
    assert sim.simulate(ROUTE, inputs, sim.Disturbance(3, 0, 0)) == sim.simulate(ROUTE, inputs)
    assert sim.robustness(ROUTE, inputs, n=5, seed=8) == 1
    inputs["uav"]["soc_pct"] = .01
    log = sim.simulate(ROUTE, inputs)
    last = list(csv.DictReader(StringIO(log)))[-1]
    assert last["mode"] == "DEPLETED" and float(last["soc_wh"]) == 0
    assert verify(log, inputs, "A")["verdict"] == "FAIL"
    assert sim.robustness(ROUTE, inputs, n=5, seed=8) == 0


def test_exact_reserve_is_inclusive(inputs):
    inputs["uav"].update(power_w=360, payload_kg=0, alt_m=10, battery_wh=10, soc_pct=40)
    inputs["stations"][0].update(north_m=80, east_m=0)
    log = sim.simulate([inputs["stations"][0]], inputs)
    assert verify(log, inputs, "A")["verdict"] == "PASS"
