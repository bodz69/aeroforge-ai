from aeroforge.core.fc.gate import Gate
from aeroforge.core.fc.reading import Reading
from aeroforge.core.params import default_params
from aeroforge.core_runner.flight import Health


def test_prearm_observations():
    pack = Health(200, 100)

    def check(link=True):
        return Gate([], 8, default_params()).arm(pack.arm_inputs(link))[0]

    assert check() == "ARM_GPS"
    for fix, sats, result in [(False, 12, "ARM_GPS"), (True, 7, "ARM_MIN_SATS"), (True, 8, "MODE_ARMED")]:
        pack.update([Reading(0.1, "gps", (1., 2.), sats, fix)], 0)
        assert check() == result
    assert check(False) == "ARM_LINK"
    pack.update([], 42)
    assert pack.pct == 29 and pack.gps == (1, 2)
    assert check() == "ARM_MIN_PCT"
