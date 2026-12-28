import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_respond_stop():
    from aeroforge.core.fc.gate import Gate
    from aeroforge.core.fc.respond import respond
    from aeroforge.core.params import default_params

    here, stop = (30., 0., -9.), (36., 0., -9.)
    for more, anchor in [((), here), ((None,), here), ((stop,), stop)]:
        g = Gate([(60., 0., -9.)], 9., {**default_params(), "FS_BAT_DELAY_S": 0.})
        g.flight.mode = "MISSION"
        assert respond(g, 1., here, {"BAT": False}, *more) == [] and g.anchor == (0., 0., 0.)
        assert respond(g, 2., here, {"BAT": True}, *more) == ["FS_BAT", "ACTION_LAND"]
        assert g.anchor == anchor and g.flight.mode == "LAND"


if __name__ == "__main__":
    test_respond_stop()
