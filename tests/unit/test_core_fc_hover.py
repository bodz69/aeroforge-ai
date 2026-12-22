"""Closed-loop hover with noisy sim6 sensors and a displaced start."""

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def test_hover() -> None:
    from aeroforge.core.fc.controller import Controller
    from aeroforge.core.fc.hover import hover_force
    from aeroforge.core.sim6 import Sim
    from aeroforge.core.k2 import adapt
    from aeroforge.core.vehicle import GRAVITY

    assert hover_force((1, -2, 3), 2, 10) == (2, -4, -14)
    small = hover_force((1e-6, -1e-13, -0.123456), 2.5, GRAVITY)
    for value, want in zip(small, (2.5e-6, -2.5e-13, -2.5 * (GRAVITY + 0.123456)), strict=True):
        assert math.isclose(value, want, rel_tol=1e-12), (value, want)
    paths = sorted((ROOT / "contracts/core/vehicles").glob("*.json"))
    assert len(paths) >= 2
    for path in paths:
        vehicle = json.loads(path.read_text())
        n = {"quad_x": 4, "hexa_x": 6, "octa_x": 8}[vehicle["frame"]]
        speed = math.sqrt(vehicle["mass_kg"] * GRAVITY / (n * vehicle["prop"]["k_thrust"]))
        sim = Sim(vehicle, seed=17, position=(1, -1, -8), omega=[speed] * n)
        cmd = [speed * 60 / (math.tau * vehicle["motor"]["max_rpm"])] * n
        errors = []
        controller = Controller(vehicle)
        for tick in range(4800):
            truth = sim.step(cmd)
            cmd = controller.step(adapt(sim.sensors()), (0, 0, -10), sim.dt)
            assert all(0 <= c <= 1 for c in cmd)
            error = math.dist(truth.position, (0, 0, -10))
            assert error < 4, (path, tick, error)
            if tick >= 3600:
                errors.append((error, math.hypot(*truth.velocity)))
        print(path.stem, max(errors), max(v for _, v in errors))
        assert max(e for e, _ in errors) < 1.0
        assert max(v for _, v in errors) < 0.55


if __name__ == "__main__":
    test_hover()
    print("WO13 acceptance: PASS")
