"""Acceptance test for self-build work order WO1 (motor mixer). Runs with plain python or pytest."""

import json
import math
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from aeroforge.core.sim6 import Sim  # noqa: E402
from aeroforge.core.vehicle import GRAVITY  # noqa: E402

VEHICLES = [json.loads(p.read_text()) for p in sorted((ROOT / "contracts/core/vehicles").glob("*.json"))]
N = {"quad_x": 4, "hexa_x": 6, "octa_x": 8}


def _sim_wrench(vehicle: dict, squared: list[float]) -> tuple[float, float, float, float]:
    """Thrust and torques as the simulator computes them (level, at rest, no drag)."""
    v = dict(vehicle)
    v.pop("aero", None)
    sim = Sim(v, position=(0.0, 0.0, -50.0), omega=[math.sqrt(s) for s in squared])
    d = sim._derivative(sim.state, tuple(0.5 for _ in squared))
    ix, iy, iz = sim.inertia
    thrust = sim.mass * (GRAVITY - d[5])
    return thrust, d[10] * ix, d[11] * iy, d[12] * iz


def _apply(matrix: list[list[float]], squared: list[float]) -> list[float]:
    return [sum(a * b for a, b in zip(row, squared, strict=True)) for row in matrix]


def test_matrix_matches_simulator() -> None:
    from aeroforge.core.fc.mixer import allocation_matrix

    rng = random.Random(1)
    for v in VEHICLES:
        m = allocation_matrix(v)
        assert len(m) == 4 and all(len(row) == N[v["frame"]] for row in m)
        for _ in range(20):
            squared = [rng.uniform(1e5, 9e5) for _ in range(N[v["frame"]])]
            expected = _sim_wrench(v, squared)
            got = _apply(m, squared)
            for e, g in zip(expected, got, strict=True):
                assert math.isclose(e, g, rel_tol=1e-6, abs_tol=1e-6), (v["id"], expected, got)


def test_allocate_round_trip_and_bounds() -> None:
    from aeroforge.core.fc.mixer import allocate, allocation_matrix

    rng = random.Random(2)
    for v in VEHICLES:
        m = allocation_matrix(v)
        weight = v["mass_kg"] * GRAVITY
        s_max = (v["motor"]["max_rpm"] * 2 * math.pi / 60) ** 2
        for _ in range(50):
            wrench = [rng.uniform(0.6, 1.4) * weight, rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3),
                      rng.uniform(-0.05, 0.05)]
            squared = allocate(v, *wrench)
            assert len(squared) == N[v["frame"]]
            assert all(0 <= s <= s_max for s in squared)
            got = _apply(m, squared)
            for w, g in zip(wrench, got, strict=True):
                assert math.isclose(w, g, rel_tol=1e-6, abs_tol=1e-6), (v["id"], wrench, got)
        for wrench in ([10 * weight, 0.0, 0.0, 0.0], [0.0, 5.0, 0.0, 0.0], [-weight, 0.0, 0.0, 0.0]):
            assert all(0 <= s <= s_max for s in allocate(v, *wrench))


if __name__ == "__main__":
    test_matrix_matches_simulator()
    test_allocate_round_trip_and_bounds()
    print("WO1 acceptance: PASS")
