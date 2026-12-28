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
                0.5504671979409921,
                0.7014280862628796,
                0.8860372812647701,
                0.9429398407079463,
                0.836748659398346,
                0.63803418044198,
            ],
            [
                0.5503839793049226,
                0.7014511105419249,
                0.8861465407751468,
                0.9430623453250796,
                0.8368126739988235,
                0.637991708502393,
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
                0.602656526289857,
                0.7428985092850157,
                0.7889634338455199,
                0.658604580554351,
            ],
            [
                0.6026475045388164,
                0.7429663393436133,
                0.7890433799866903,
                0.6586155850190869,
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
        assert c.state.initialized and 0.07 < c.state.p[0] < 0.08
        assert not Controller(vehicle).state.initialized


if __name__ == "__main__":
    test_controller()
