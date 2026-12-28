import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_escalate_stop():
    from aeroforge.core.fc.escalate import escalate
    from aeroforge.core.fc.gate import Gate
    from aeroforge.core.params import default_params

    here, stop = (30., 0., -9.), (36., 0., -9.)
    for more in ((), (None,), (stop,)):
        for key, action in [("LINK", "RTL"), ("BAT", "LAND"), ("GPS", "HOLD")]:
            g = Gate([(60., 0., -9.)], 9., default_params())
            g.flight.mode, g.flight.timer = "MISSION", 0.3
            g.active = {key}
            assert escalate(g, 7., here, *more) == f"ACTION_{action}"
            assert (g.action, g.flight.mode, g.started, g.flight.timer) == (action, action, 7., 0.)
            assert g.anchor == (stop if more == (stop,) else here)
            assert g.flight.way == ([(36., 0., -9.)] if more == (stop,) and action == "RTL" else [])
            assert escalate(g, 8., (1., 2., -3.), (4., 5., -6.)) == f"ACTION_{action}" and g.started == 7., "the same action does not start again"
            assert g.anchor == (stop if more == (stop,) else here)


if __name__ == "__main__":
    test_escalate_stop()
