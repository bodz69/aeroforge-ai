import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def test_motors() -> None:
    import json
    import math

    from aeroforge.core.fc.mixer import allocate
    from aeroforge.core.fc.motors import motors

    for path in (ROOT / "contracts/core/vehicles").glob("*.json"):
        vehicle = json.loads(path.read_bytes())
        cap = vehicle["motor"]["max_rpm"] * math.tau / 60
        for thrust in (0, 12, 75, 1e6):
            torque = (0.15, -0.08, 0.007)
            commands = motors(vehicle, thrust, torque)
            assert isinstance(commands, list) and all(0 <= c <= 1 for c in commands)
            want = allocate(vehicle, thrust, *torque)
            assert math.dist([(c * cap) ** 2 for c in commands], want) < 1e-8


if __name__ == "__main__":
    test_motors()
