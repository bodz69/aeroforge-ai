from aeroforge.core.fc.pulse import pulse
from aeroforge.core.fc.delay import delay


def confirm(
    now: float,
    bad: dict[str, bool],
    params: dict[str, float],
    since: dict[str, float],
    active: set[str]
) -> list[str]:
    results: list[str] = []
    for key in bad:
        d = delay(params, key)
        results.extend(pulse(key, bad[key], now, d, since, active))
    return results
