import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def test_controller() -> None:
    import json
    import math

    from aeroforge.core.fc.controller import Controller
    from aeroforge.core.sim6 import Reading
    from aeroforge.core.vehicle import GRAVITY

    for name, outputs in {
        "hexa_x_8kg": [
            [
                0.7047011952194157,
                0.7047011952194157,
                0.7047011952194157,
                0.7047011952194157,
                0.7047011952194157,
                0.7047011952194157,
            ],
            [
                0.5501327852283188,
                0.7007051127792838,
                0.8857697280312624,
                0.9433169103891664,
                0.8375590843243247,
                0.6386743017474975,
            ],
            [
                0.5500493488993011,
                0.7007277400674129,
                0.8858788508738659,
                0.9434395749997875,
                0.8376235145937232,
                0.6386322724970324,
            ],
        ],
        "quad_x_2kg": [
            [
                0.6407709024351002,
                0.6407709024351002,
                0.6407709024351002,
                0.6407709024351002,
            ],
            [
                0.6024580274387269,
                0.742709557672624,
                0.7892947894875268,
                0.6590329676725256,
            ],
            [
                0.6024488983749459,
                0.7427772895847078,
                0.7893748919139122,
                0.659044227054969,
            ],
        ],
    }.items():
        vehicle = json.loads(
            (ROOT / f"contracts/core/vehicles/{name}.json").read_bytes()
        )
        c = Controller(vehicle)
        imu = [
            Reading(0, "gyro", (0.0, 0.0, 0.0)),
            Reading(0, "accel", (0.0, 0.0, -GRAVITY)),
        ]
        gps = (4, -1, 0, -1, 0.3, 0)
        for extra, output in zip(
            (
                [],
                [Reading(0, "baro", (7,)), Reading(0, "gps", gps, fix=True)],
                [Reading(0, "gps", gps, fix=False)],
            ),
            outputs,
            strict=True,
        ):
            cmd = c.step(imu + extra, (20, 3, -8), 0.0025)
            assert math.dist(cmd, output) < 1e-10, (cmd, output)
        assert c.state.initialized and 0.19 < c.state.p[0] < 0.2
        assert not Controller(vehicle).state.initialized


if __name__ == "__main__":
    test_controller()
