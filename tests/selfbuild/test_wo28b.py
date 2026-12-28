import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_inner_params():
    import math

    from aeroforge.core.fc.attitude import attitude_error
    from aeroforge.core.fc.inner import inner
    from aeroforge.core.fc.memory import Memory
    from aeroforge.core.fc.rate import rate_pid

    want, moments = (0.99, 0.1, -0.05, 0.08), (0.04, 0.05, 0.09)
    new = dict(ATT_ROLL_P=3., ATT_PITCH_P=5., ATT_YAW_P=1.5, RATE_ROLL_P=9., RATE_PITCH_P=14., RATE_YAW_P=7., RATE_ROLL_I=2., RATE_PITCH_I=3.,
               RATE_YAW_I=4., RATE_ROLL_D=0.02, RATE_PITCH_D=0.03, RATE_YAW_D=0.05)
    old = dict(ATT_ROLL_P=4., ATT_PITCH_P=4., ATT_YAW_P=2., RATE_ROLL_P=12., RATE_PITCH_P=12., RATE_YAW_P=12., RATE_ROLL_I=1., RATE_PITCH_I=1.,
               RATE_YAW_I=1., RATE_ROLL_D=0., RATE_PITCH_D=0., RATE_YAW_D=0.)
    for gains in (old, new):
        s = Memory()
        if gains is new:
            s.params = {**s.params, **new}
        integral, before = [0.] * 3, (0., 0., 0.)
        for gyro in ((0.2, 0., -0.1), (-0.4, 0.1, 0.7), (0.3, 0.3, 0.3)):
            error = attitude_error(s.q, want)
            torque = []
            for i, axis in enumerate(("ROLL", "PITCH", "YAW")):
                kp, ki, kd = (gains[f"RATE_{axis}_{k}"] * moments[i] for k in "PID")
                t, integral[i] = rate_pid(error[i] * gains[f"ATT_{axis}_P"], gyro[i], before[i], integral[i], 0.01, kp, ki, kd, 0.1)
                torque.append(t)
            got = inner(s, want, gyro, moments, 0.01)
            before = gyro
            assert math.dist(got, torque) < 1e-12 and math.dist(s.ri, integral) < 1e-12 and s.previous == gyro


if __name__ == "__main__":
    test_inner_params()
