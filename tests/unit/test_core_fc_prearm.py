import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_prearm() -> None:
    from aeroforge.core.fc.prearm import prearm

    keys = "GPS HOME IMU MAG LINK BAT".split()
    p = {"ARM_REQUIRE_" + k: True for k in keys}
    p.update(ARM_MIN_SATS=9, ARM_MIN_PCT=41)
    h = dict.fromkeys(keys, True)
    h.update(SATS=9, PCT=41)
    assert prearm(p, h) == []
    for k in keys:
        bad = h | {k: False}
        assert prearm(p, bad) == ["ARM_" + k]
        assert prearm(p | {"ARM_REQUIRE_" + k: False}, bad) == []
    weak = h | dict(SATS=8, PCT=40.9)
    assert prearm(p, weak) == ["ARM_MIN_SATS", "ARM_MIN_PCT"]
    assert prearm(p | dict(ARM_REQUIRE_GPS=False, ARM_REQUIRE_BAT=False), weak) == []
    assert prearm(p, weak | dict.fromkeys(keys, False)) == [
        "ARM_" + k for k in keys
    ] + ["ARM_MIN_SATS", "ARM_MIN_PCT"]

    for k in [*keys, "SATS", "PCT"]:
        incomplete = h.copy()
        del incomplete[k]
        assert prearm(p, incomplete) == ["ARM_" + (k if k in keys else "MIN_" + k)]
    assert len(prearm(p, {})) == 8


if __name__ == "__main__":
    test_prearm()
