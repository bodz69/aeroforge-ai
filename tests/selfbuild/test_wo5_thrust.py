"""Check body thrust direction using sim6 conventions."""

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def test_thrust_setpoint() -> None:
    from aeroforge.core.fc.thrust import thrust_setpoint
    from aeroforge.core.sim6.model import rotate
    from aeroforge.core.vehicle import GRAVITY

    assert thrust_setpoint((0, 0, 0)) == ((1, 0, 0, 0), 0)
    vehicles = sorted((ROOT / "contracts/core/vehicles").glob("*.json"))
    assert vehicles
    for path in vehicles:
        weight = json.loads(path.read_text())["mass_kg"] * GRAVITY
        for force in [(0, 0, -weight), (3, 0, -4), (1, -2, -weight), (-2, 3, 0), (3e-13, 4e-13, -1e-13)]:
            q, thrust = thrust_setpoint(force)
            assert isinstance(q, tuple) and len(q) == 4 and q[0] > 0 and q[3] == 0
            assert math.isclose(math.hypot(*q), 1, rel_tol=1e-12)
            assert math.isclose(thrust, math.hypot(*force), rel_tol=1e-12)
            got = rotate(q, (0, 0, -thrust))
            assert math.dist(got, force) <= 1e-10 * thrust, (got, force)


if __name__ == "__main__":
    test_thrust_setpoint()
    print("WO5 acceptance: PASS")
