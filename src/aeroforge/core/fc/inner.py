from aeroforge.core.fc.attitude import attitude_error as ae
from aeroforge.core.fc.attitude_p import attitude_p
from aeroforge.core.fc.memory import Memory
from aeroforge.core.fc.rate import rate_pid

def inner(
    s: Memory,
    desired: tuple[float, float, float, float],
    gyro: tuple[float, float, float],
    moments: tuple[float, float, float],
    dt: float,
) -> tuple[float, float, float]:
    p = s.params
    attitude_error_val = ae(s.q, desired)
    desired_rates = attitude_p(attitude_error_val, (p["ATT_ROLL_P"], p["ATT_PITCH_P"], p["ATT_YAW_P"]))

    torque_0, r_i_0 = rate_pid(
        desired_rates[0], gyro[0], s.previous[0], s.ri[0], dt,
        p["RATE_ROLL_P"] * moments[0], p["RATE_ROLL_I"] * moments[0], p["RATE_ROLL_D"] * moments[0], 0.1
    )
    torque_1, r_i_1 = rate_pid(
        desired_rates[1], gyro[1], s.previous[1], s.ri[1], dt,
        p["RATE_PITCH_P"] * moments[1], p["RATE_PITCH_I"] * moments[1], p["RATE_PITCH_D"] * moments[1], 0.1
    )
    torque_2, r_i_2 = rate_pid(
        desired_rates[2], gyro[2], s.previous[2], s.ri[2], dt,
        p["RATE_YAW_P"] * moments[2], p["RATE_YAW_I"] * moments[2], p["RATE_YAW_D"] * moments[2], 0.1
    )

    s.ri = [r_i_0, r_i_1, r_i_2]
    s.previous = gyro

    return (torque_0, torque_1, torque_2)
