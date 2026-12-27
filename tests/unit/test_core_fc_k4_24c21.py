import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_readiness():
    from aeroforge.core.fc.link_ready import ready
    from aeroforge.core.fc.mode_table import TRANSITIONS

    for mode in TRANSITIONS:
        for loaded in (True, False):
            for started in (True, False):
                assert ready(loaded, started, mode) is ((loaded, started, mode) == (True, False, "DISARMED"))


if __name__ == "__main__":
    test_readiness()
