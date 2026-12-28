import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_drag_memory():
    from aeroforge.core.fc.memory import Memory

    a, b = Memory(), Memory()
    assert a.drag == [0., 0.]
    a.drag[1] = 3.
    zero = [0., 0., 0.]
    assert {k: v for k, v in vars(b).items() if k != "params"} == dict(q=(1., 0., 0., 0.), previous=(0., 0., 0.), p=zero, v=zero, vi=zero, ri=zero, initialized=False,
                                                                        cruise_mps=None, leg_start=(0., 0.), leg_end=(0., 0.), drag=[0., 0.])


if __name__ == "__main__":
    test_drag_memory()
