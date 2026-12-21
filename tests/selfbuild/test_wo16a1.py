import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def test_transition() -> None:
    from itertools import product
    from unittest.mock import patch

    from aeroforge.core.fc.transition import transition

    modes = ["ARMED", "TAKEOFF", "MISSION", "HOLD", "RTL", "LAND", "DISARMED"]
    for a, b, c, d in product([False, True], repeat=4):
        for i, advance in enumerate([True, a, b, True, c, d, False]):
            assert transition(modes[i], a, b, c, d) == modes[i + int(advance)]
    for source in modes[:-1]:
        with patch.dict("aeroforge.core.fc.mode_table.TRANSITIONS", {source: ()}):
            try:
                transition(source, True, True, True, True)
            except ValueError:
                continue
            raise AssertionError(f"transition denial ignored for {source}")


if __name__ == "__main__":
    test_transition()
