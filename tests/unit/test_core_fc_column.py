"""Single rotor coefficients at physical scales."""

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def test_rotor_column() -> None:
    from aeroforge.core.fc.mixer import rotor_column

    vehicles = sorted((ROOT / "contracts/core/vehicles").glob("*.json"))
    assert vehicles
    for path in vehicles:
        v = json.loads(path.read_text())
        arm = v["arm_length_m"]
        kt = v["prop"]["k_thrust"]
        kq = v["prop"]["k_torque"]
        cases = [
            ((arm, 0, 1, kt, kq), (kt, 0, arm * kt, kq)),
            ((0, arm, -1, kt, kq), (kt, -arm * kt, 0, -kq)),
            ((-0.2, -0.3, 1, 1e-12, 2e-13), (1e-12, 3e-13, -2e-13, 2e-13)),
        ]
        for args, expected in cases:
            got = rotor_column(*args)
            assert isinstance(got, tuple)
            for value, want in zip(got, expected, strict=True):
                assert math.isclose(value, want, rel_tol=1e-10), (value, want)


if __name__ == "__main__":
    test_rotor_column()
    print("WO1b1 acceptance: PASS")
