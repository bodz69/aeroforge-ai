import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def test_memory() -> None:
    from aeroforge.core.fc.memory import Memory

    a, b = Memory(), Memory()
    for state in a, b:
        assert state.q == (1, 0, 0, 0) and state.previous == (0, 0, 0)
        assert state.initialized is False
    vectors = (a.p, a.v, a.vi, a.ri, b.p, b.v, b.vi, b.ri)
    for i, vector in enumerate(vectors):
        assert vector == [0, 0, 0]
        vector[0] = i + 1
    assert [v[0] for v in vectors] == list(range(1, 9))


if __name__ == "__main__":
    test_memory()
