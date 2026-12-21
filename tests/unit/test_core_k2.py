import json
import math
from dataclasses import replace
from itertools import product

import pytest

from aeroforge.core import k2, vehicle
from aeroforge.core.sim6 import Sim
from aeroforge.verification import uav_verifier


def test_contract_and_wind_match_declaration():
    contract = k2.contract_for("k2-quad_x_2kg-00")
    assert contract.verifier_ref.sha256 == uav_verifier.verifier_sha256()
    assert contract.inputs.takeoff_alt_m == 8
    assert contract.inputs.cruise_speed_mps == 3
    assert contract.inputs.home_tolerance_m == 2
    assert [(p.north_m, p.east_m) for p in contract.inputs.waypoints] == [
        (20, 0),
        (20, 20),
        (0, 20),
    ]
    assert len(set(map(k2.wind, range(20)))) == 20
    for i in range(20):
        wind = k2.wind(i)
        assert wind == k2.wind(i)
        assert math.hypot(*wind.velocity) == pytest.approx(3)
        assert (wind.velocity[2], wind.tau, wind.sigma) == (0, 2, 0.35)
    with pytest.raises(ValueError, match="digest"):
        k2.site(b"another world", k2.UavPolicy(**json.loads(k2.POLICY.read_bytes())))


def test_no_replacements_or_dropped_failures():
    rows = [
        dict(vehicle=v, seed=s, verdict="PASS")
        for v, s in product(("quad_x_2kg", "hexa_x_8kg"), range(20))
    ]
    assert k2.summarize(rows)["accepted"]
    rows[0]["verdict"] = "NOT_VERIFIED"
    rows[-1]["verdict"] = "FAIL"
    summary = k2.summarize(rows)
    assert not summary["accepted"] and summary["runs"] == rows
    assert summary["passes"] == {"quad_x_2kg": 19, "hexa_x_8kg": 19}
    for bad in (rows[1:], rows[:-1] + [rows[0]]):
        with pytest.raises(ValueError, match="matrix"):
            k2.summarize(bad)
    with pytest.raises(ValueError, match="Undeclared"):
        k2.fly("quad_x_2kg", 20, (0, 0))


def test_telemetry_uses_physical_contact_and_ned():
    spec = vehicle.load(k2.ROOT / "contracts/core/vehicles/quad_x_2kg.json")
    start = Sim(spec).truth
    site = (47, 8)
    home = k2.telemetry(start, "DISARMED", site)
    assert (home["lat"], home["lon"]) == site and home["landed_state"] == "ON_GROUND"
    airborne = replace(start, position=(10, -5, -4), landed=False)
    rtl = k2.telemetry(airborne, "RTL", site)
    assert rtl["flight_mode"] == "RETURN_TO_LAUNCH" and rtl["armed"] and rtl["in_air"]
    assert rtl["lat"] > 47 and rtl["lon"] < 8 and rtl["rel_alt"] == 4
    early = k2.telemetry(airborne, "DISARMED", site)
    assert early["landed_state"] == "IN_AIR" and not early["armed"]


def test_execution_error_preserved(tmp_path, monkeypatch):
    def fail(*args, **kwargs):
        raise ArithmeticError("motor error")

    monkeypatch.setattr(k2, "fly", fail)
    case = (tmp_path, "quad_x_2kg", 1, (47, 8))
    row = k2.run_case(case)
    assert row["verdict"] == "NOT_VERIFIED" and "motor error" in row["error"]
    stored = json.loads((tmp_path / row["run_id"] / "result.json").read_bytes())
    assert stored["error"] == row["error"]
    with pytest.raises(FileExistsError):
        k2.run_case(case)
