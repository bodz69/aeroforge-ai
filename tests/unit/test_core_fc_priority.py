import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_priority() -> None:
    from itertools import product
    from aeroforge.core.fc.priority import priority

    order = "NONE WARN HOLD RTL LAND".split()
    for a in order:
        assert priority(a, []) == a
        for b, c in product(order, repeat=2):
            items = [b, c]
            assert priority(a, items) == max((a, b, c), key=order.index)
            assert items == [b, c]
    for a, items in [("X", []), ("LAND", ["NEW"])]:
        try:
            priority(a, items)
        except ValueError:
            continue
        raise AssertionError("unknown action")


if __name__ == "__main__":
    test_priority()
