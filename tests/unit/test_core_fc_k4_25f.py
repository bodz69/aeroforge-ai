import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_measured_drag():
    import math

    from aeroforge.core.fc.drag import measured_drag
    from aeroforge.core.vehicle import GRAVITY

    level = (1., 0., 0., 0.)
    assert math.dist(measured_drag(level, (-1., 2., 0.5)), (-1., 2.)) < 1e-12
    for degrees in (-35, -10, 5, 30):
        half = math.radians(degrees) / 2
        sin, cos = math.sin(2 * half), math.cos(2 * half)
        # Pitch and roll. The body axis, then a unit vector perpendicular to it, both in NED.
        for q, axis, side in [((math.cos(half), 0., math.sin(half), 0.), (sin, 0., cos), (cos, 0., -sin)),
                              ((math.cos(half), math.sin(half), 0., 0.), (0., -sin, cos), (0., cos, sin))]:
            for thrust in (0., 9.81, 17.):
                for air in (0., 2.5, -4.):
                    force = [air * s - thrust * a for s, a in zip(side, axis)]
                    got = measured_drag(q, (force[0], force[1], force[2] + GRAVITY))
                    assert math.dist(got, (air * side[0], air * side[1])) < 1e-9


if __name__ == "__main__":
    test_measured_drag()
