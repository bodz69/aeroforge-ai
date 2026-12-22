import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def test_inertial_boundary() -> None:
    from aeroforge.core.fc import inertial, rotation

    assert inertial.rotate is rotation.rotate
    assert "sim6" not in Path(inertial.__file__).read_text()


if __name__ == "__main__":
    test_inertial_boundary()
